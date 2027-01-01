#!/usr/bin/env python3
"""
jira_client.py - Jira REST client in Python (Cloud and Server / Data Center), for the runners of jarvis-sdlc and for
the scripts that create or change cards.

`setups/jira/jira.ps1` stays the client of the interactive use (PowerShell). This one exists because the unattended
flow runs on Linux runners: read the card, read and write comments, list and apply transitions, and attach a file
(which neither the PowerShell client nor the Atlassian MCP does). The intake of the cards (sdlc_intake.py) also reads a
board - its columns and the cards in one of them -, the history of a card and the account of a user. It also creates,
changes, searches and links cards (a backlog of epics, tasks, labels and "Blocks" links).

The API version comes from atlassian_compat.py: Jira Cloud uses REST v3 (ADF texts, search by /search/jql); Server /
Data Center uses REST v2 (texts in wiki markup, search by /search) with a personal access token (Bearer). The override
of the company (`companies[].jira`: deployment, jira_api, auth) wins; a configuration without it behaves as before.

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
  python3 <jarvis-root>/scripts/jira_client.py --company <id> create --project <KEY> --summary "..." [--type Story]
                  [--description "..." | --description-file <md>] [--labels a,b] [--epic <KEY>] [--parent <KEY>]
                  [--fields-json '{...}'] [--json]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> update <KEY> [--summary "..."] [--description ... |
                  --description-file <md>] [--labels a,b] [--add-label x] [--remove-label y] [--epic <KEY>] [--fields-json '{...}']
  python3 <jarvis-root>/scripts/jira_client.py --company <id> search --jql "<JQL>" [--max 50] [--fields a,b] [--count] [--json]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> link <KEY-A> <KEY-B> [--type Blocks]
  python3 <jarvis-root>/scripts/jira_client.py --company <id> caps [--refresh] [--json]

  --marker   Keeps ONE comment per marker: the comment of this account that already carries the token is updated; without
             one, a new comment is created. The token must be part of the text.
  attach     A file whose name is already attached to the card is not sent again (result=ALREADY).
  board      The columns of the board, each with its statuses; with --column, the cards of the board in that column
             (and of --assignee, when given). The board is the URL copied from the browser, or its number.
  user       The account of a person: the Atlassian account id on Cloud, the user name on Server / Data Center - the
             value the intake compares (a display name can be changed by its owner; the account cannot).
  create / update  The description is Markdown: ADF on v3, wiki markup on v2. --epic puts the card under an epic
             (the `parent` field on Cloud; the "Epic Link" field of the site when Jira refuses it, and on Data Center).
  search     Cloud: POST /rest/api/3/search/jql (nextPageToken), falling back to /search (startAt) when the site answers
             404; Server / Data Center: /rest/api/2/search. --count prints only the number of cards.
  link       "A <type> B" as Jira shows it on A (`link NN-1 NN-2 --type Blocks` = NN-1 blocks NN-2). The link is read
             back after it is created; one that came out reversed is removed and created the other way (result=CORRECTED).
             A link that already exists is not created again (result=ALREADY).
  caps       The deployment, REST version, search route and authentication used for the company's Jira.

Exit code: 0 ok · 2 configuration · 3 Jira refused or did not answer · 4 transition not available.
"""

import argparse
import datetime
import functools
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

import atlassian_compat as ac  # noqa: E402

TIMEOUT = 30
UPLOAD_TIMEOUT = 180
PAGE = 50
BOARD_RE = re.compile(r"(?:/boards/|[?&]rapidView=)(\d+)")


class JiraError(Exception):
    def __init__(self, message, code=3, status=None):
        super().__init__(message)
        self.code = code
        self.status = status


class JiraRouteGone(JiraError):
    """The route itself is missing (404 that is not a "not found" of a resource, or 410): another API version answers."""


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
    """Display text of the mention a comment starts with (`@Jarvis Bot`), or '' when it starts with plain text (a v2
    comment is a string: no mention node)."""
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
    """Plain text of an Atlassian Document Format node (description and comments of the v3 API). A string - the
    wiki markup of the v2 API - comes back as it is."""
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


def _account(user):
    """The stable id of a person: the accountId on Cloud, the user name (or key) on Server / Data Center."""
    user = user or {}
    return user.get("accountId") or user.get("name") or user.get("key") or ""


def _compat(method):
    """Runs a public operation; when the route answered as missing (JiraRouteGone) and the deployment or version is
    automatic, detects the site again and, if that changed the version, runs the operation once more."""
    @functools.wraps(method)
    def run(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except JiraRouteGone as gone:
            if not self._redetect():
                raise gone
            return method(self, *args, **kwargs)
    return run


class Client:
    def __init__(self, base_url, email, token, opener=None, settings=None, caps=None):
        self.settings = ac.settings_of(settings)
        if not (base_url and token) or (not email and ac.needs_email(base_url, self.settings)):
            raise JiraError("Jira credentials incomplete (base_url, email and token of the company)", 2)
        self.base_url = ac.normalize_base_url(base_url)
        self._email, self._token = email or "", token
        self._open = opener or urllib.request.urlopen
        self._caps = dict(caps) if caps else None

    # -- capabilities -------------------------------------------------------- #

    @property
    def caps(self):
        if self._caps is None:
            try:
                self._caps = ac.jira_caps(self.base_url, self.settings, self._email, self._token, self._open)
            except ac.AtlassianError as e:
                raise JiraError(str(e), e.code)
        return self._caps

    @property
    def api(self):
        return f"/rest/api/{self.caps['api']}"

    @property
    def cloud(self):
        return self.caps["deployment"] == "cloud"

    def _redetect(self):
        """True when a fresh detection changed the deployment or the API version (the operation is worth a retry)."""
        if self.settings["deployment"] != "auto" and self.settings["jira_api"] != "auto":
            return False
        before = (self.caps["deployment"], self.caps["api"])
        try:
            fresh = ac.jira_caps(self.base_url, self.settings, self._email, self._token, self._open, refresh=True)
        except ac.AtlassianError:
            return False
        self._caps = fresh
        return (fresh["deployment"], fresh["api"]) != before

    def text(self, value, rich=False):
        """A text field of the card in the format of the API: ADF on v3, wiki markup (a string) on v2. rich=True reads
        the value as Markdown (headings, lists, code); otherwise each line is a paragraph."""
        if self.caps["api"] == "3":
            return ac.markdown_to_adf(value) if rich else to_adf(value)
        return ac.markdown_to_wiki(value) if rich else str(value)

    # -- transport ----------------------------------------------------------- #

    def request(self, method, path, body=None, raw_body=None, headers=None, timeout=TIMEOUT):
        data = json.dumps(body).encode("utf-8") if body is not None else raw_body
        req_headers = {"Accept": "application/json"}
        if body is not None:
            req_headers["Content-Type"] = "application/json"
        req_headers.update(headers or {})
        for attempt in (1, 2):
            req_headers["Authorization"] = ac.auth_header(self.caps["auth"], self._email, self._token)
            try:
                raw = ac.send(self._open, method, self.base_url + path, req_headers, data, timeout)
                break
            except ac.HttpFailure as e:
                if (e.status == 401 and attempt == 1 and self.caps["auth"] == "bearer" and self._email
                        and self.settings["auth"] == "auto"):
                    # a self-hosted site that takes user + password (Basic) instead of a personal access token
                    self._caps = dict(self.caps, auth="basic")
                    ac.remember_jira(self.base_url, auth="basic")
                    continue
                detail = e.body[:300]
                message = f"Jira answered {e.status} on {method} {path}: {detail}".rstrip(": ")
                if path.startswith("/rest/api/") and e.route_gone:
                    raise JiraRouteGone(message, 3, e.status)
                raise JiraError(message, 3, e.status)
            except ac.AtlassianError as e:
                raise JiraError(f"Jira did not answer on {method} {path}: {e}")
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise JiraError(f"unexpected answer from Jira on {method} {path}")

    @staticmethod
    def _key(key):
        return urllib.parse.quote(str(key).strip(), safe="")

    # -- the card -------------------------------------------------------------- #

    @_compat
    def get_issue(self, key):
        """The card reduced to what the flow uses."""
        raw = self.request("GET", f"{self.api}/issue/{self._key(key)}?fields=summary,status,issuetype,description,labels,assignee")
        f = (raw or {}).get("fields") or {}
        return {
            "key": (raw or {}).get("key") or key,
            "summary": f.get("summary") or "",
            "status": ((f.get("status") or {}).get("name")) or "",
            "type": ((f.get("issuetype") or {}).get("name")) or "",
            "labels": f.get("labels") or [],
            "assignee": ((f.get("assignee") or {}).get("displayName")) or "",
            "assignee_id": _account(f.get("assignee")),
            "status_id": str((f.get("status") or {}).get("id") or ""),
            "description": adf_text(f.get("description")).strip(),
            "url": f"{self.base_url}/browse/{(raw or {}).get('key') or key}",
        }

    @_compat
    def comments(self, key):
        out, start = [], 0
        while True:
            page = self.request("GET", f"{self.api}/issue/{self._key(key)}/comment?startAt={start}&maxResults=100&orderBy=created") or {}
            items = page.get("comments") or []
            for c in items:
                out.append({"id": c.get("id"), "author": ((c.get("author") or {}).get("displayName")) or "",
                            "author_id": _account(c.get("author")),
                            "created": c.get("created"), "text": adf_text(c.get("body")).strip(),
                            "lead_mention": _lead_mention(c.get("body"))})
            start += len(items)
            if not items or start >= int(page.get("total") or 0):
                return out

    @_compat
    def add_comment(self, key, text):
        created = self.request("POST", f"{self.api}/issue/{self._key(key)}/comment", {"body": self.text(text)}) or {}
        return created.get("id")

    @_compat
    def update_comment(self, key, comment_id, text):
        self.request("PUT", f"{self.api}/issue/{self._key(key)}/comment/{self._key(comment_id)}", {"body": self.text(text)})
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

    @_compat
    def attachments(self, key):
        raw = self.request("GET", f"{self.api}/issue/{self._key(key)}?fields=attachment") or {}
        return [{"id": a.get("id"), "filename": a.get("filename") or "", "size": a.get("size"), "created": a.get("created")}
                for a in ((raw.get("fields") or {}).get("attachment") or [])]

    @_compat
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
        created = self.request("POST", f"{self.api}/issue/{self._key(key)}/attachments", raw_body=body, timeout=UPLOAD_TIMEOUT,
                               headers={"X-Atlassian-Token": "no-check", "Content-Type": f"multipart/form-data; boundary={boundary}"})
        first = created[0] if isinstance(created, list) and created else {}
        return first.get("id"), "attached"

    @_compat
    def transitions(self, key):
        raw = self.request("GET", f"{self.api}/issue/{self._key(key)}/transitions") or {}
        return [{"id": t.get("id"), "name": t.get("name") or "", "to": ((t.get("to") or {}).get("name")) or ""}
                for t in raw.get("transitions") or []]

    @_compat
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
        self.request("POST", f"{self.api}/issue/{self._key(key)}/transitions", {"transition": {"id": match["id"]}})
        return "moved"

    # -- creating, changing, searching and linking cards ------------------------ #

    @_compat
    def fields(self):
        """Every field of the site: [{"id", "name", "schema", ...}]."""
        return self.request("GET", f"{self.api}/field") or []

    def epic_link_field(self):
        """Id of the "Epic Link" custom field (company-managed projects and Data Center), or None."""
        for f in self.fields():
            custom = str((f.get("schema") or {}).get("custom") or "")
            if custom.endswith(":gh-epic-link") or fold(f.get("name")) == "epic link":
                return f.get("id")
        return None

    def _send_with_epic(self, method, path, body, epic):
        """Sends a card body putting it under `epic`: the `parent` field on Cloud (team-managed projects and the current
        company-managed ones); when Jira refuses it (400), and on Server / Data Center, the "Epic Link" field."""
        if not epic:
            return self.request(method, path, body) or {}
        epic = str(epic).strip().upper()
        with_parent = dict(body, fields=dict(body.get("fields") or {}, parent={"key": epic}))
        if self.cloud:
            try:
                return self.request(method, path, with_parent) or {}
            except JiraError as e:
                if e.status != 400:
                    raise
                field = self.epic_link_field()
                if not field:
                    raise
        else:
            field = self.epic_link_field()
            if not field:
                return self.request(method, path, with_parent) or {}
        return self.request(method, path, dict(body, fields=dict(body.get("fields") or {}, **{field: epic}))) or {}

    def _card_fields(self, summary=None, description=None, labels=None, parent=None, extra=None):
        fields = {}
        if summary:
            fields["summary"] = summary
        if description:
            fields["description"] = self.text(description, rich=True)
        if labels is not None:
            fields["labels"] = [x for x in labels if x]
        if parent:
            fields["parent"] = {"key": str(parent).strip().upper()}
        fields.update(extra or {})
        return fields

    @_compat
    def create_issue(self, project, summary, issuetype="Story", description=None, labels=None, epic=None, parent=None,
                     fields=None):
        """Creates a card: {"key", "id", "url"}. The description is Markdown."""
        body = {"fields": dict(self._card_fields(summary, description, labels, parent, fields),
                               project={"key": str(project).strip().upper()}, issuetype={"name": issuetype})}
        created = self._send_with_epic("POST", f"{self.api}/issue", body, epic)
        key = created.get("key")
        return {"key": key, "id": created.get("id"), "url": f"{self.base_url}/browse/{key}"}

    @_compat
    def update_issue(self, key, summary=None, description=None, labels=None, add_labels=None, remove_labels=None,
                     epic=None, fields=None):
        """Changes a card; returns the names of what was sent. `labels` replaces the labels; add/remove keep the others."""
        body = {"fields": self._card_fields(summary, description, labels, None, fields)}
        ops = [{"add": x} for x in add_labels or [] if x] + [{"remove": x} for x in remove_labels or [] if x]
        if ops:
            body["update"] = {"labels": ops}
        if not body["fields"] and not ops and not epic:
            raise JiraError("nothing to update: give a summary, description, labels, epic or fields", 2)
        self._send_with_epic("PUT", f"{self.api}/issue/{self._key(key)}", body, epic)
        return sorted(set(body["fields"]) | ({"labels"} if ops else set()) | ({"epic"} if epic else set()))

    @staticmethod
    def _row(item):
        f = item.get("fields") or {}
        return {"key": item.get("key") or "", "summary": f.get("summary") or "",
                "status": ((f.get("status") or {}).get("name")) or "", "type": ((f.get("issuetype") or {}).get("name")) or "",
                "assignee": ((f.get("assignee") or {}).get("displayName")) or "", "labels": f.get("labels") or [],
                "parent": ((f.get("parent") or {}).get("key")) or ""}

    def _search_jql(self, jql, fields, limit):
        out, token = [], None
        while len(out) < limit:
            body = {"jql": jql, "maxResults": min(100, limit - len(out)), "fields": fields}
            if token:
                body["nextPageToken"] = token
            page = self.request("POST", f"{self.api}/search/jql", body) or {}
            items = page.get("issues") or []
            out += [self._row(i) for i in items]
            token = page.get("nextPageToken")
            if not items or not token or page.get("isLast"):
                break
        return out[:limit]

    def _search_legacy(self, jql, fields, limit):
        out, start = [], 0
        while len(out) < limit:
            page = self.request("POST", f"{self.api}/search", {"jql": jql, "startAt": start, "fields": fields,
                                                               "maxResults": min(100, limit - len(out))}) or {}
            items = page.get("issues") or []
            out += [self._row(i) for i in items]
            start += len(items)
            if not items or start >= int(page.get("total") or 0):
                break
        return out[:limit]

    @_compat
    def search(self, jql, fields=None, limit=50):
        """Cards of a JQL, in its order: [{"key", "summary", "status", "type", "assignee", "labels", "parent"}]."""
        fields = list(fields or ["summary", "status", "issuetype", "assignee", "labels", "parent"])
        if self.caps["search"] == "jql":
            try:
                return self._search_jql(jql, fields, limit)
            except JiraRouteGone:
                self._caps = dict(self.caps, search="legacy")
                ac.remember_jira(self.base_url, search="legacy")
        return self._search_legacy(jql, fields, limit)

    def _links(self, source, target, link_type):
        """{link id: "ok" | "reversed"} of the links of `link_type` between source and target, as Jira shows them on
        source: "ok" = source <outward> target (NN-1 blocks NN-2)."""
        raw = self.request("GET", f"{self.api}/issue/{self._key(source)}?fields=issuelinks") or {}
        found = {}
        for link in ((raw.get("fields") or {}).get("issuelinks") or []):
            t = link.get("type") or {}
            if fold(link_type) not in (fold(t.get("name")), fold(t.get("outward"))):
                continue
            if fold((link.get("outwardIssue") or {}).get("key")) == fold(target):
                found[str(link.get("id"))] = "ok"
            elif fold((link.get("inwardIssue") or {}).get("key")) == fold(target):
                found[str(link.get("id"))] = "reversed"
        return found

    def _post_link(self, inward, outward, link_type):
        self.request("POST", f"{self.api}/issueLink", {"type": {"name": link_type}, "inwardIssue": {"key": inward},
                                                       "outwardIssue": {"key": outward}})

    @_compat
    def link(self, source, target, link_type="Blocks"):
        """"source <type> target" as Jira shows it on source: (link id, "linked" | "already" | "corrected")."""
        source, target = str(source).strip().upper(), str(target).strip().upper()
        before = self._links(source, target, link_type)
        for lid, way in before.items():
            if way == "ok":
                return lid, "already"
        self._post_link(source, target, link_type)
        new = {k: v for k, v in self._links(source, target, link_type).items() if k not in before}
        for lid, way in new.items():
            if way == "ok":
                return lid, "linked"
        for lid, way in new.items():  # the site stored it the other way: remove only the link just created
            self.request("DELETE", f"{self.api}/issueLink/{self._key(lid)}")
            self._post_link(target, source, link_type)
            again = {k: v for k, v in self._links(source, target, link_type).items() if k not in before}
            for lid2, way2 in again.items():
                if way2 == "ok":
                    return lid2, "corrected"
        raise JiraError(f"the link {source} {link_type} {target} was not found on {source} after it was created", 3)

    # -- the board, the people and the history of a card (the intake) --------- #

    @_compat
    def myself(self):
        """The account of the company's token: {"id", "name"}."""
        raw = self.request("GET", f"{self.api}/myself") or {}
        return {"id": _account(raw), "name": raw.get("displayName") or ""}

    @_compat
    def resolve_user(self, value):
        """Account of a person: `me` (the account of the token), an e-mail or the account itself (the accountId on
        Cloud, the user name on Server / Data Center). An e-mail that Jira does not show (the privacy of the account) or
        that names more than one account -> JiraError code 2."""
        text = str(value or "").strip()
        if not text:
            raise JiraError("no user given", 2)
        if fold(text) == "me":
            return self.myself()["id"]
        if "@" not in text:
            return text
        param = "query" if self.cloud else "username"
        found = self.request("GET", f"{self.api}/user/search?{param}=" + urllib.parse.quote(text, safe="")) or []
        people = [u for u in found if isinstance(u, dict) and _account(u) and (u.get("accountType") or "atlassian") == "atlassian"]
        exact = [u for u in people if fold(u.get("emailAddress")) == fold(text)]
        chosen = exact or (people if len(people) == 1 else [])
        if len(chosen) != 1:
            raise JiraError(f"no single Jira account for '{text}' ({len(people)} found; Jira may hide the e-mail of an "
                            f"account): use the account id instead", 2)
        return _account(chosen[0])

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
                            "assignee_id": _account(f.get("assignee"))})
            start += len(items)
            if len(items) < PAGE:
                break
        return out[:limit]

    @staticmethod
    def _history(h):
        return {"id": str(h.get("id") or ""), "author": ((h.get("author") or {}).get("displayName")) or "",
                "author_id": _account(h.get("author")), "created": h.get("created"),
                "items": [{"field": i.get("field") or "", "from": i.get("fromString") or "", "to": i.get("toString") or ""}
                          for i in h.get("items") or []]}

    @_compat
    def changelog(self, key):
        """The history of a card, oldest first: [{"id", "author", "author_id", "created", "items": [{"field", "from", "to"}]}]."""
        if not self.cloud:  # Server / Data Center: the history comes with the card (expand=changelog)
            raw = self.request("GET", f"{self.api}/issue/{self._key(key)}?fields=summary&expand=changelog") or {}
            return [self._history(h) for h in ((raw.get("changelog") or {}).get("histories") or [])]
        out, start = [], 0
        while True:
            page = self.request("GET", f"{self.api}/issue/{self._key(key)}/changelog?startAt={start}&maxResults=100") or {}
            items = page.get("values") or []
            out += [self._history(h) for h in items]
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
    return Client(j["base_url"], j["email"], company["_token"], opener, settings=j)


def _split(values):
    out = []
    for v in values or []:
        out += [x.strip() for x in str(v).split(",") if x.strip()]
    return out


def _read_text(inline, path):
    if path:
        try:
            with open(path, encoding="utf-8-sig") as f:
                return f.read()
        except OSError as e:
            raise JiraError(f"could not read {path}: {e}", 2)
    return inline


def _fields_json(value):
    if not value:
        return None
    try:
        data = json.loads(value)
    except ValueError as e:
        raise JiraError(f"--fields-json is not valid JSON: {e}", 2)
    if not isinstance(data, dict):
        raise JiraError("--fields-json must be a JSON object", 2)
    return data


def main(argv=None):
    p = argparse.ArgumentParser(prog="jira_client.py", description="Jira client of Jarvis IA, Cloud and Data Center (credentials per company).")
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
    for name in ("create", "update"):
        s = sub.add_parser(name)
        if name == "create":
            s.add_argument("--project", required=True)
            s.add_argument("--summary", required=True)
            s.add_argument("--type", default="Story", help="issue type (Story, Task, Bug, Epic, Sub-task...)")
            s.add_argument("--parent", default=None, help="parent card (a sub-task's)")
            s.add_argument("--labels", action="append", default=None, help="comma-separated; repeatable")
            s.add_argument("--json", action="store_true")
        else:
            s.add_argument("key")
            s.add_argument("--summary", default=None)
            s.add_argument("--labels", action="append", default=None, help="replaces the labels (comma-separated)")
            s.add_argument("--add-label", action="append", default=None)
            s.add_argument("--remove-label", action="append", default=None)
        d = s.add_mutually_exclusive_group()
        d.add_argument("--description", default=None, help="Markdown")
        d.add_argument("--description-file", default=None, help="Markdown file")
        s.add_argument("--epic", default=None, help="key of the epic the card goes under")
        s.add_argument("--fields-json", default=None, help='other fields, as Jira takes them: {"customfield_10016": 5}')
    q = sub.add_parser("search")
    q.add_argument("--jql", required=True)
    q.add_argument("--max", type=int, default=50)
    q.add_argument("--fields", default=None, help="comma-separated field names")
    q.add_argument("--count", action="store_true", help="print only the number of cards")
    q.add_argument("--json", action="store_true")
    k = sub.add_parser("link")
    k.add_argument("source")
    k.add_argument("target")
    k.add_argument("--type", default="Blocks", help="link type name or its outward verb (default Blocks)")
    cp = sub.add_parser("caps")
    cp.add_argument("--refresh", action="store_true", help="detect again, ignoring the cache and the host rule")
    cp.add_argument("--json", action="store_true")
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
        elif args.cmd == "create":
            created = client.create_issue(args.project, args.summary, args.type,
                                          _read_text(args.description, args.description_file),
                                          _split(args.labels) if args.labels is not None else None,
                                          args.epic, args.parent, _fields_json(args.fields_json))
            if args.json:
                print(json.dumps(created, ensure_ascii=False, indent=2))
            else:
                print(f"result=CREATED key={created['key']} id={created['id']} url={created['url']}")
        elif args.cmd == "update":
            sent = client.update_issue(args.key, args.summary, _read_text(args.description, args.description_file),
                                       _split(args.labels) if args.labels is not None else None,
                                       _split(args.add_label), _split(args.remove_label), args.epic,
                                       _fields_json(args.fields_json))
            print(f"result=UPDATED key={args.key.upper()} fields={','.join(sent)}")
        elif args.cmd == "search":
            fields = _split([args.fields]) if args.fields else (["summary"] if args.count else None)
            items = client.search(args.jql, fields, max(1, args.max) if not args.count or args.max != 50 else 100000)
            if args.count:
                print(len(items))
            elif args.json:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            else:
                for item in items:
                    print(f"{item['key']} [{item['status']}] {item['type']} · {item['summary']}")
        elif args.cmd == "link":
            link_id, how = client.link(args.source, args.target, args.type)
            print(f"result={how.upper()} id={link_id} {args.source.upper()} {args.type} {args.target.upper()}")
        elif args.cmd == "caps":
            if args.refresh:
                client._caps = ac.jira_caps(client.base_url, client.settings, client._email, client._token, refresh=True)
            caps = dict(client.caps, site=client.base_url)
            if args.json:
                print(json.dumps(caps, ensure_ascii=False, indent=2))
            else:
                ver = ".".join(str(v) for v in caps["version"]) or "-"
                print(f"{caps['site']}: {caps['deployment']} · REST v{caps['api']} · search {caps['search']} · auth "
                      f"{caps['auth']} · version {ver} · from {caps['source']}")
        return 0
    except JiraError as e:
        print(f"jira_client: {e}", file=sys.stderr)
        return e.code
    except ac.AtlassianError as e:
        print(f"jira_client: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
