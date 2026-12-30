#!/usr/bin/env python3
"""
jira_client.py - Jira Cloud REST client (v3) in Python, for the runners of jarvis-sdlc.

`setups/jira/jira.ps1` stays the client of the interactive use (PowerShell). This one exists because the unattended
flow runs on Linux runners and needs only a few operations: read the card, read and write comments, list and apply
transitions, and attach a file (which neither the PowerShell client nor the Atlassian MCP does). The intake of the
cards (sdlc_intake.py) also reads a board - its columns and the cards in one of them -, the history of a card and the
account of a user.

Credentials: ONLY the ones of the company given in --company (block `companies[].jira` of the configuration file, or
the JIRA_API_TOKEN_<ID> variable). There is no fallback to another company nor to generic variables: a card that
does not answer with the company's credentials is an error, never a reason to try others.

Usage:
  python3 <jarvis-root>/scripts/jira_client.py --company <id> get <KEY> [--json]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> comments <KEY> [--json]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> comment <KEY> (--text "..." | --file <path>) [--marker <token>]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> attachments <KEY> [--json]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> attach <KEY> --file <path> [--name <file name>]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> transitions <KEY>
  python3 <jarvis-root>/scripts/jira_client.py --company <id> transition <KEY> --to "<status or transition name>"
  python3 <jarvis-root>/scripts/jira_client.py --company <id> board <board URL or id> [--column "<name>"] [--assignee <who>] [--json]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> user <e-mail | account id | me>
  python3 <jarvis-root>/scripts/jira_client.py --company <id> changelog <KEY> [--json]

  --marker   Keeps ONE comment per marker: the comment of this account that already carries the token is updated; without
             one, a new comment is created. The token must be part of the text.
  attach     A file whose name is already attached to the card is not sent again (result=ALREADY).
  board      The columns of the board, each with its statuses; with --column, the cards of the board in that column
             (and of --assignee, when given). The board is the URL copied from the browser, or its number.
  user       The Atlassian account id of a person: the value the intake compares (a display name can be changed by its
             owner; the account id cannot).

Exit code: 0 ok · 2 configuration · 3 Jira refused or did not answer · 4 transition not available.
"""

import argparse
import base64
import datetime
import json
import mimetypes
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TIMEOUT = 30
UPLOAD_TIMEOUT = 180
PAGE = 50
BOARD_RE = re.compile(r"(?:/boards/|[?&]rapidView=)(\d+)")


class JiraError(Exception):
    def __init__(self, message, code=3):
        super().__init__(message)
        self.code = code


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", str(text or "")) if unicodedata.category(c) != "Mn").strip().lower()


def board_id(value):
    """Number of a board from its URL (`.../boards/12`, `...?rapidView=12`) or from the number itself; None when the
    value names no board."""
    text = str(value or "").strip()
    if text.isdigit():
        return int(text)
    match = BOARD_RE.search(text)
    return int(match.group(1)) if match else None


def parse_time(value):
    """A Jira timestamp (`2026-12-29T10:00:00.000-0300`) or an ISO one (`...Z`) as an aware datetime; None when it is
    not one."""
    text = str(value or "").strip()
    if not text:
        return None
    text = re.sub(r"Z$", "+0000", text)
    text = re.sub(r"([+-]\d{2}):(\d{2})$", r"\1\2", text)
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return datetime.datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _lead_mention(body):
    """Display text of the mention a comment starts with (`@Jarvis Bot`), or '' when it starts with plain text."""
    node = body
    while isinstance(node, dict) and node.get("type") != "mention":
        content = node.get("content")
        if node.get("type") == "text" and str(node.get("text") or "").strip():
            return ""
        node = next((c for c in content or [] if not (isinstance(c, dict) and c.get("type") == "text"
                                                      and not str(c.get("text") or "").strip())), None) \
            if isinstance(content, list) else None
    return str((node.get("attrs") or {}).get("text") or "") if isinstance(node, dict) else ""


def adf_text(node):
    """Plain text of an Atlassian Document Format node (description and comments of the v3 API)."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(adf_text(n) for n in node)
    if not isinstance(node, dict):
        return ""
    kind = node.get("type")
    if kind == "text":
        return node.get("text", "")
    if kind == "hardBreak":
        return "\n"
    if kind == "mention":
        return str((node.get("attrs") or {}).get("text") or "")
    if kind == "taskItem":
        mark = "[x]" if (node.get("attrs") or {}).get("state") == "DONE" else "[ ]"
        return f"- {mark} " + adf_text(node.get("content")).strip() + "\n"
    if kind == "listItem":
        return "- " + adf_text(node.get("content")).strip() + "\n"
    inner = adf_text(node.get("content"))
    if kind in ("paragraph", "heading", "blockquote", "codeBlock", "tableRow"):
        return inner + "\n"
    return inner


def to_adf(text):
    """Plain text as an ADF document: one paragraph per line."""
    content = []
    for line in str(text).replace("\r\n", "\n").split("\n"):
        content.append({"type": "paragraph", "content": [{"type": "text", "text": line}] if line else []})
    return {"type": "doc", "version": 1, "content": content}


class Client:
    def __init__(self, base_url, email, token, opener=None):
        if not (base_url and email and token):
            raise JiraError("Jira credentials incomplete (base_url, email and token of the company)", 2)
        self.base_url = base_url.rstrip("/")
        self._auth = "Basic " + base64.b64encode(f"{email}:{token}".encode("utf-8")).decode("ascii")
        self._open = opener or urllib.request.urlopen

    def request(self, method, path, body=None, raw_body=None, headers=None, timeout=TIMEOUT):
        data = json.dumps(body).encode("utf-8") if body is not None else raw_body
        req = urllib.request.Request(self.base_url + path, data=data, method=method)
        req.add_header("Authorization", self._auth)
        req.add_header("Accept", "application/json")
        if body is not None:
            req.add_header("Content-Type", "application/json")
        for name, value in (headers or {}).items():
            req.add_header(name, value)
        try:
            with self._open(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            finally:
                e.close()
            raise JiraError(f"Jira answered {e.code} on {method} {path}: {detail}".rstrip(": "))
        except (urllib.error.URLError, OSError) as e:
            raise JiraError(f"Jira did not answer on {method} {path}: {e}")
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            raise JiraError(f"unexpected answer from Jira on {method} {path}")

    @staticmethod
    def _key(key):
        return urllib.parse.quote(str(key).strip(), safe="")

    def get_issue(self, key):
        """The card reduced to what the flow uses."""
        raw = self.request("GET", f"/rest/api/3/issue/{self._key(key)}?fields=summary,status,issuetype,description,labels,assignee")
        f = (raw or {}).get("fields") or {}
        return {
            "key": (raw or {}).get("key") or key,
            "summary": f.get("summary") or "",
            "status": ((f.get("status") or {}).get("name")) or "",
            "type": ((f.get("issuetype") or {}).get("name")) or "",
            "labels": f.get("labels") or [],
            "assignee": ((f.get("assignee") or {}).get("displayName")) or "",
            "assignee_id": ((f.get("assignee") or {}).get("accountId")) or "",
            "status_id": str((f.get("status") or {}).get("id") or ""),
            "description": adf_text(f.get("description")).strip(),
            "url": f"{self.base_url}/browse/{(raw or {}).get('key') or key}",
        }

    def comments(self, key):
        out, start = [], 0
        while True:
            page = self.request("GET", f"/rest/api/3/issue/{self._key(key)}/comment?startAt={start}&maxResults=100&orderBy=created") or {}
            items = page.get("comments") or []
            for c in items:
                out.append({"id": c.get("id"), "author": ((c.get("author") or {}).get("displayName")) or "",
                            "author_id": ((c.get("author") or {}).get("accountId")) or "",
                            "created": c.get("created"), "text": adf_text(c.get("body")).strip(),
                            "lead_mention": _lead_mention(c.get("body"))})
            start += len(items)
            if not items or start >= int(page.get("total") or 0):
                return out

    def add_comment(self, key, text):
        created = self.request("POST", f"/rest/api/3/issue/{self._key(key)}/comment", {"body": to_adf(text)}) or {}
        return created.get("id")

    def update_comment(self, key, comment_id, text):
        self.request("PUT", f"/rest/api/3/issue/{self._key(key)}/comment/{self._key(comment_id)}", {"body": to_adf(text)})
        return comment_id

    def upsert_comment(self, key, text, marker):
        """Keeps one comment per marker: (id, "updated" | "created"). The latest comment that carries the marker is
        rewritten; when there is none, or Jira refuses the edit (the comment of another account), a new one is created."""
        if marker not in text:
            raise JiraError(f"the marker '{marker}' is not part of the comment text", 2)
        for c in reversed(self.comments(key)):
            if marker in c["text"]:
                try:
                    return self.update_comment(key, c["id"], text), "updated"
                except JiraError:
                    break
        return self.add_comment(key, text), "created"

    def attachments(self, key):
        raw = self.request("GET", f"/rest/api/3/issue/{self._key(key)}?fields=attachment") or {}
        return [{"id": a.get("id"), "filename": a.get("filename") or "", "size": a.get("size"), "created": a.get("created")}
                for a in ((raw.get("fields") or {}).get("attachment") or [])]

    def attach(self, key, path, name=None):
        """Attaches a file to the card: (id, "attached" | "already"). A file name the card already has is not sent again:
        Jira keeps both and most integrations cannot delete the copy."""
        name = name or os.path.basename(path)
        for a in self.attachments(key):
            if a["filename"] == name:
                return a["id"], "already"
        try:
            with open(path, "rb") as f:
                content = f.read()
        except OSError as e:
            raise JiraError(f"could not read the file to attach: {e}", 2)
        boundary = "----jarvis" + uuid.uuid4().hex
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        safe = name.replace('"', "").replace("\r", "").replace("\n", "")
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{safe}\"\r\n"
                f"Content-Type: {kind}\r\n\r\n").encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("ascii")
        created = self.request("POST", f"/rest/api/3/issue/{self._key(key)}/attachments", raw_body=body, timeout=UPLOAD_TIMEOUT,
                               headers={"X-Atlassian-Token": "no-check", "Content-Type": f"multipart/form-data; boundary={boundary}"})
        first = created[0] if isinstance(created, list) and created else {}
        return first.get("id"), "attached"

    def transitions(self, key):
        raw = self.request("GET", f"/rest/api/3/issue/{self._key(key)}/transitions") or {}
        return [{"id": t.get("id"), "name": t.get("name") or "", "to": ((t.get("to") or {}).get("name")) or ""}
                for t in raw.get("transitions") or []]

    def transition(self, key, target):
        """Moves the card to the status (or through the transition) named `target`. Already there = nothing to do.

        Returns "moved" or "already". Not available from the current status -> JiraError code 4.
        """
        if fold(self.get_issue(key)["status"]) == fold(target):
            return "already"
        options = self.transitions(key)
        match = next((t for t in options if fold(t["to"]) == fold(target)), None) or \
            next((t for t in options if fold(t["name"]) == fold(target)), None)
        if not match:
            names = ", ".join(sorted({t["to"] for t in options})) or "none"
            raise JiraError(f"no transition to '{target}' from the current status of {key} (available: {names})", 4)
        self.request("POST", f"/rest/api/3/issue/{self._key(key)}/transitions", {"transition": {"id": match["id"]}})
        return "moved"


    # -- the board, the people and the history of a card (the intake) --------- #

    def myself(self):
        """The account of the company's token: {"id", "name"}."""
        raw = self.request("GET", "/rest/api/3/myself") or {}
        return {"id": raw.get("accountId") or "", "name": raw.get("displayName") or ""}

    def resolve_user(self, value):
        """Account id of a person: `me` (the account of the token), an e-mail or the account id itself. An e-mail that
        Jira does not show (the privacy of the account) or that names more than one account -> JiraError code 2."""
        text = str(value or "").strip()
        if not text:
            raise JiraError("no user given", 2)
        if fold(text) == "me":
            return self.myself()["id"]
        if "@" not in text:
            return text
        found = self.request("GET", "/rest/api/3/user/search?query=" + urllib.parse.quote(text, safe="")) or []
        people = [u for u in found if isinstance(u, dict) and u.get("accountId") and (u.get("accountType") or "atlassian") == "atlassian"]
        exact = [u for u in people if fold(u.get("emailAddress")) == fold(text)]
        chosen = exact or (people if len(people) == 1 else [])
        if len(chosen) != 1:
            raise JiraError(f"no single Jira account for '{text}' ({len(people)} found; Jira may hide the e-mail of an "
                            f"account): use the account id instead", 2)
        return chosen[0]["accountId"]

    def board_columns(self, board):
        """The columns of a board, in order: [{"name", "statuses": [status id, ...]}]."""
        raw = self.request("GET", f"/rest/agile/1.0/board/{int(board)}/configuration") or {}
        return [{"name": c.get("name") or "", "statuses": [str(s.get("id")) for s in c.get("statuses") or [] if s.get("id")]}
                for c in ((raw.get("columnConfig") or {}).get("columns") or [])]

    def board_issues(self, board, jql=None, limit=200):
        """The cards of a board (its own filter applies) that match `jql`, in the board's order."""
        out, start = [], 0
        query = ("&jql=" + urllib.parse.quote(jql, safe="")) if jql else ""
        while len(out) < limit:
            page = self.request("GET", f"/rest/agile/1.0/board/{int(board)}/issue?fields=summary,status,assignee"
                                       f"&startAt={start}&maxResults={PAGE}{query}") or {}
            items = page.get("issues") or []
            for item in items:
                f = item.get("fields") or {}
                out.append({"key": item.get("key") or "", "summary": f.get("summary") or "",
                            "status": ((f.get("status") or {}).get("name")) or "",
                            "status_id": str((f.get("status") or {}).get("id") or ""),
                            "assignee": ((f.get("assignee") or {}).get("displayName")) or "",
                            "assignee_id": ((f.get("assignee") or {}).get("accountId")) or ""})
            start += len(items)
            if len(items) < PAGE:
                break
        return out[:limit]

    def changelog(self, key):
        """The history of a card, oldest first: [{"id", "author", "author_id", "created", "items": [{"field", "from", "to"}]}]."""
        out, start = [], 0
        while True:
            page = self.request("GET", f"/rest/api/3/issue/{self._key(key)}/changelog?startAt={start}&maxResults=100") or {}
            items = page.get("values") or []
            for h in items:
                out.append({"id": str(h.get("id") or ""), "author": ((h.get("author") or {}).get("displayName")) or "",
                            "author_id": ((h.get("author") or {}).get("accountId")) or "", "created": h.get("created"),
                            "items": [{"field": i.get("field") or "", "from": i.get("fromString") or "", "to": i.get("toString") or ""}
                                      for i in h.get("items") or []]})
            start += len(items)
            if not items or page.get("isLast") or start >= int(page.get("total") or 0):
                return out


def column_statuses(columns, name):
    """Status ids of the column called `name` (accents and case ignored). Unknown column -> JiraError code 2 with the
    names the board has."""
    for column in columns:
        if fold(column["name"]) == fold(name):
            return column["statuses"]
    raise JiraError(f"the board has no column '{name}' (columns: {', '.join(c['name'] for c in columns) or 'none'})", 2)


def column_jql(status_ids, assignee_id=None, extra=None, key=None):
    """JQL of the cards in the statuses of a column, of one assignee, plus the company's own filter."""
    if not status_ids:
        raise JiraError("the column has no status mapped on the board: no card can be in it", 2)
    parts = ["status in (" + ", ".join(str(int(s)) for s in status_ids) + ")"]
    if assignee_id:
        parts.append('assignee = "' + str(assignee_id).replace('"', "") + '"')
    if key:
        parts.append('key = "' + str(key).replace('"', "") + '"')
    if extra and str(extra).strip():
        parts.append("(" + str(extra).strip() + ")")
    return " AND ".join(parts)


def from_company(company_id, config=None, opener=None):
    """Client with the credentials of ONE company. Unknown company or incomplete Jira -> JiraError code 2."""
    import jarvis_company
    try:
        company = jarvis_company.resolve(company_id, config)
    except jarvis_company.ConfigError as e:
        raise JiraError(str(e), 2)
    j = company["jira"]
    if not j["enabled"]:
        raise JiraError(f"Jira is turned off for the company '{company['id']}'", 2)
    if not j["complete"]:
        raise JiraError(f"Jira incomplete for the company '{company['id']}' (base_url, email and token; the token may come "
                        f"from the {j['token_env']} variable)", 2)
    return Client(j["base_url"], j["email"], company["_token"], opener)


def main(argv=None):
    p = argparse.ArgumentParser(prog="jira_client.py", description="Jira Cloud client of jarvis-sdlc (credentials per company).")
    p.add_argument("--company", required=True, help="id of the company whose Jira is used")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("get", "comments", "transitions", "attachments"):
        s = sub.add_parser(name)
        s.add_argument("key")
        s.add_argument("--json", action="store_true")
    c = sub.add_parser("comment")
    c.add_argument("key")
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--file")
    c.add_argument("--marker", default=None)
    a = sub.add_parser("attach")
    a.add_argument("key")
    a.add_argument("--file", required=True)
    a.add_argument("--name", default=None)
    t = sub.add_parser("transition")
    t.add_argument("key")
    t.add_argument("--to", required=True)
    b = sub.add_parser("board")
    b.add_argument("board", help="URL of the board, or its number")
    b.add_argument("--column", default=None)
    b.add_argument("--assignee", default=None, help="e-mail, account id or `me`")
    b.add_argument("--json", action="store_true")
    u = sub.add_parser("user")
    u.add_argument("who", help="e-mail, account id or `me`")
    h = sub.add_parser("changelog")
    h.add_argument("key")
    h.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        client = from_company(args.company, args.config)
        if args.cmd == "get":
            issue = client.get_issue(args.key)
            if args.json:
                print(json.dumps(issue, ensure_ascii=False, indent=2))
            else:
                print(f"{issue['key']} [{issue['status']}] {issue['summary']}\n\n{issue['description']}")
        elif args.cmd == "comments":
            items = client.comments(args.key)
            if args.json:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            else:
                for item in items:
                    print(f"--- {item['author']} · {item['created']}\n{item['text']}\n")
        elif args.cmd == "transitions":
            items = client.transitions(args.key)
            if args.json:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            else:
                for item in items:
                    print(f"{item['name']} -> {item['to']}")
        elif args.cmd == "comment":
            text = args.text
            if args.file:
                with open(args.file, encoding="utf-8-sig") as f:
                    text = f.read()
            if args.marker:
                comment_id, how = client.upsert_comment(args.key, text, args.marker)
                print(f"result={'UPDATED' if how == 'updated' else 'COMMENTED'} id={comment_id}")
            else:
                print(f"result=COMMENTED id={client.add_comment(args.key, text)}")
        elif args.cmd == "attachments":
            items = client.attachments(args.key)
            if args.json:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            else:
                for item in items:
                    print(f"{item['filename']} ({item['size']} bytes) · {item['created']}")
        elif args.cmd == "attach":
            attachment_id, how = client.attach(args.key, args.file, args.name)
            print(f"result={how.upper()} id={attachment_id}")
        elif args.cmd == "transition":
            print(f"result={client.transition(args.key, args.to).upper()} status={args.to}")
        elif args.cmd == "board":
            number = board_id(args.board)
            if number is None:
                raise JiraError(f"'{args.board}' is not a board (its URL, or its number)", 2)
            columns = client.board_columns(number)
            if not args.column:
                if args.json:
                    print(json.dumps(columns, ensure_ascii=False, indent=2))
                else:
                    for column in columns:
                        print(f"{column['name']}: statuses {', '.join(column['statuses']) or 'none'}")
            else:
                who = client.resolve_user(args.assignee) if args.assignee else None
                items = client.board_issues(number, column_jql(column_statuses(columns, args.column), who))
                if args.json:
                    print(json.dumps(items, ensure_ascii=False, indent=2))
                else:
                    for item in items:
                        print(f"{item['key']} [{item['status']}] {item['assignee'] or '-'} · {item['summary']}")
        elif args.cmd == "user":
            print(client.resolve_user(args.who))
        elif args.cmd == "changelog":
            items = client.changelog(args.key)
            if args.json:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            else:
                for item in items:
                    for change in item["items"]:
                        print(f"{item['created']} {item['author']}: {change['field']} {change['from']} -> {change['to']}")
        return 0
    except JiraError as e:
        print(f"jira_client: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
