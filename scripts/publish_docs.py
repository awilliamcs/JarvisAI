#!/usr/bin/env python3
"""
publish_docs.py - publishes the jarvis-docs documents: Local or Confluence. The publication is a repository for the
documentation, never part of it: the canonical documents stay in the documentation directory (jarvis_docs.py) and
are only copied/converted here.

  local       <docs>/<Project>/<mode>/published/: the latest version of each package without the _vN suffix, the
              assets and an index.md. With `docs.repo_copy.enabled`, also copies to the repository (never commits).
  confluence  a topic page under the base path the user gave, one subpage per package (and one page per service with
              its specification and runbook), the PNG diagrams and attached files as attachments of the page.
              Idempotent: publish.json remembers the page of each package - a republication updates the same page
              (new version) and skips the unchanged ones. Credentials: the Atlassian e-mail and token of the COMPANY
              (`jira` block of the configuration file - the same Atlassian site); never those of another company.
              This is the path through the REST API, in the version the company's site has (atlassian_compat.py):
              Confluence Cloud through /wiki/api/v2 (the v1 only for uploading attachments), Server / Data Center
              through the v1 under its context path, with a personal access token. When the tool of the session offers an Atlassian MCP on the
              company's site (documents/atlassian-access.md), the skill publishes through it instead:
  confluence-plan    what to publish through the MCP: plan.json with every page (title, parent, body as Markdown and
              as storage format, attachments, the page id already published, create / update / unchanged).
  confluence-record  writes the page ids the MCP returned to publish.json, with the same hashes the REST path uses -
              a later republication, through either path, updates the same pages.
  attach      uploads files as attachments of one page through the REST API (company credentials), for an MCP that
              cannot upload files.

Base path (--parent) for Confluence, any of:
  https://<site>.atlassian.net/wiki/spaces/<KEY>/pages/<id>/<title>   the page under which the topic is created
  https://<site>.atlassian.net/wiki/spaces/<KEY>[/overview]           the home page of the space (the key may be an alias)
  https://<host>[/<context>]/display/<KEY>/<Title>                     Server / Data Center: that page (by title)
  https://<host>[/<context>]/pages/viewpage.action?pageId=<id>         Server / Data Center: that page
  https://<host>[/<context>]/spaces/<KEY>/pages/<id>[/<title>]         Server / Data Center 8+: that page
  <KEY>                                                               the home page of the space
  <KEY>/<Page title>[/<Subpage title>...]                             a path of titles (--create-path creates the missing ones)

Usage:
  publish_docs.py local <as-is|to-be> [--allow-draft] --root <repo> [--company <id>]
  publish_docs.py confluence <as-is|to-be> --parent "<base path>" [--title "<topic>"] [--create-path] [--allow-draft]
                  [--dry-run] --root <repo> --company <id>
  publish_docs.py confluence-plan <as-is|to-be> --space <KEY> --parent-id <page id> [--site <URL>] [--parent "<base path>"]
                  [--title "<topic>"] [--allow-draft] [--out <dir>] --root <repo> [--company <id>]
  publish_docs.py confluence-record <as-is|to-be> --results <results.json> [--plan <plan.json>] --root <repo> [--company <id>]
  publish_docs.py attach --page-id <id> --company <id> <file>...
  publish_docs.py convert <file.md>          prints the Confluence storage format of one document (inspection)

Only approved documents are published (`jarvis_docs.py approve`); --allow-draft publishes drafts too, when the user
asks for it. Exit: 0 published, 1 nothing to publish / remote error, 2 usage or configuration error. Standard library only.
"""

import argparse
import base64
import hashlib
import html
import json
import mimetypes
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atlassian_compat as ac  # noqa: E402
import jarvis_docs as jd  # noqa: E402
import jarvis_paths as jp  # noqa: E402

PUBLISH_FILE = "publish.json"
TIMEOUT = 60


class PublishError(Exception):
    pass


# =========================================================================== Markdown -> Confluence storage format

CODE_SPAN_RE = re.compile(r"(`+)(.+?)\1")
IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
ITALIC_RE = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])")
STRIKE_RE = re.compile(r"~~(.+?)~~")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
HR_RE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
FENCE_RE = re.compile(r"^\s*(```+|~~~+)\s*([\w+#.-]*)\s*$")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
CONFLUENCE_LANGS = {"cs": "csharp", "c#": "csharp", "csharp": "csharp", "js": "javascript", "javascript": "javascript",
                    "ts": "javascript", "typescript": "javascript", "py": "python", "python": "python", "java": "java",
                    "sql": "sql", "json": "javascript", "yaml": "yaml", "yml": "yaml", "xml": "xml", "html": "html",
                    "bash": "bash", "sh": "bash", "shell": "bash", "powershell": "powershell", "ps1": "powershell",
                    "go": "go", "kotlin": "kotlin", "kt": "kotlin", "ruby": "ruby", "php": "php", "text": "text"}


def _esc(s):
    return html.escape(s, quote=True)


def _is_local(href):
    return not re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|/)", href, re.I)


class Converter:
    """Markdown (the subset the documents use) -> Confluence storage format (XHTML). Local images and links to
    local files become attachments of the page (collected in self.attachments: absolute paths)."""

    def __init__(self, base_dir=None):
        self.base_dir = base_dir
        self.attachments = []

    def _attach(self, href):
        href = urllib.parse.unquote(href.split("#", 1)[0].split("?", 1)[0])
        path = os.path.normpath(os.path.join(self.base_dir or ".", href.replace("/", os.sep)))
        if path not in self.attachments:
            self.attachments.append(path)
        return os.path.basename(path)

    def inline(self, text):
        slots = []

        def keep(xml):
            slots.append(xml)
            return f"\x00{len(slots) - 1}\x00"

        text = CODE_SPAN_RE.sub(lambda m: keep(f"<code>{_esc(m.group(2).strip())}</code>"), text)

        def img(m):
            alt, src = m.group(1), m.group(2)
            if _is_local(src):
                return keep(f'<ac:image ac:alt="{_esc(alt)}"><ri:attachment ri:filename="{_esc(self._attach(src))}" /></ac:image>')
            return keep(f'<ac:image ac:alt="{_esc(alt)}"><ri:url ri:value="{_esc(src)}" /></ac:image>')

        text = IMG_RE.sub(img, text)

        def link(m):
            label, href = m.group(1), m.group(2)
            if _is_local(href) and not href.lower().endswith(".md"):
                name = self._attach(href)
                return keep(f'<ac:link><ri:attachment ri:filename="{_esc(name)}" /><ac:plain-text-link-body>'
                            f'<![CDATA[{label}]]></ac:plain-text-link-body></ac:link>')
            if _is_local(href):  # a link to another package: plain text (the pages have other titles)
                return keep(f"<em>{_esc(label)}</em>")
            return keep(f'<a href="{_esc(href)}">{self.inline(label)}</a>')

        text = LINK_RE.sub(link, text)
        text = _esc(text)
        text = BOLD_RE.sub(lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", text)
        text = STRIKE_RE.sub(lambda m: f"<s>{m.group(1)}</s>", text)
        text = ITALIC_RE.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", text)
        return re.sub(r"\x00(\d+)\x00", lambda m: slots[int(m.group(1))], text)

    @staticmethod
    def _cells(line):
        s = line.strip()
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|") and not s.endswith("\\|"):
            s = s[:-1]
        cells, cur, i = [], "", 0
        while i < len(s):
            if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "|":
                cur += "|"
                i += 2
                continue
            if s[i] == "|":
                cells.append(cur.strip())
                cur = ""
            else:
                cur += s[i]
            i += 1
        cells.append(cur.strip())
        return cells

    def _code(self, lang, lines):
        body = "\n".join(lines).replace("]]>", "]]]]><![CDATA[>")
        lang = CONFLUENCE_LANGS.get(lang.lower(), "") if lang else ""
        param = f'<ac:parameter ac:name="language">{lang}</ac:parameter>' if lang else ""
        return (f'<ac:structured-macro ac:name="code" ac:schema-version="1">{param}'
                f"<ac:plain-text-body><![CDATA[{body}]]></ac:plain-text-body></ac:structured-macro>")

    def _list(self, items):
        """items: [(indent, ordered, text)] -> nested lists."""
        out, stack = [], []  # stack of (indent, tag)
        for indent, ordered, text in items:
            tag = "ol" if ordered else "ul"
            while stack and indent < stack[-1][0]:
                out.append(f"</li></{stack.pop()[1]}>")
            if stack and indent == stack[-1][0]:
                if stack[-1][1] != tag:
                    out.append(f"</li></{stack.pop()[1]}><{tag}><li>")
                    stack.append((indent, tag))
                else:
                    out.append("</li><li>")
            else:
                out.append(f"<{tag}><li>")
                stack.append((indent, tag))
            out.append(self.inline(text))
        while stack:
            out.append(f"</li></{stack.pop()[1]}>")
        return "".join(out)

    def convert(self, text):
        text = jd.FRONT_RE.sub("", text, count=1)
        text = COMMENT_RE.sub("", text)
        lines = text.replace("\r\n", "\n").split("\n")
        out, para, i, n = [], [], 0, len(lines)

        def flush():
            if para:
                joined = ""
                for k, ln in enumerate(para):
                    hard = ln.endswith("  ") or ln.endswith("\\")
                    piece = self.inline(ln.rstrip().rstrip("\\"))
                    joined += piece + ("<br />" if hard and k < len(para) - 1 else (" " if k < len(para) - 1 else ""))
                out.append(f"<p>{joined}</p>")
                para.clear()

        while i < n:
            ln = lines[i]
            fm = FENCE_RE.match(ln)
            if fm:
                flush()
                fence, lang, body = fm.group(1), fm.group(2), []
                i += 1
                while i < n and not lines[i].strip().startswith(fence[:3]):
                    body.append(lines[i])
                    i += 1
                out.append(self._code(lang, body))
                i += 1
                continue
            if not ln.strip():
                flush()
                i += 1
                continue
            hm = HEADING_RE.match(ln)
            if hm:
                flush()
                level = len(hm.group(1))
                out.append(f"<h{level}>{self.inline(hm.group(2))}</h{level}>")
                i += 1
                continue
            if HR_RE.match(ln):
                flush()
                out.append("<hr />")
                i += 1
                continue
            if ln.lstrip().startswith("|") and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1]):
                flush()
                head = self._cells(ln)
                rows = []
                i += 2
                while i < n and lines[i].strip().startswith("|"):
                    rows.append(self._cells(lines[i]))
                    i += 1
                xml = "<table><tbody><tr>" + "".join(f"<th>{self.inline(c)}</th>" for c in head) + "</tr>"
                for r in rows:
                    r = (r + [""] * len(head))[:max(len(head), len(r))]
                    xml += "<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in r) + "</tr>"
                out.append(xml + "</tbody></table>")
                continue
            if LIST_RE.match(ln):
                flush()
                items = []
                while i < n and (LIST_RE.match(lines[i]) or (lines[i].startswith("  ") and lines[i].strip() and items)):
                    m = LIST_RE.match(lines[i])
                    if m:
                        items.append((len(m.group(1).replace("\t", "    ")), m.group(2)[0].isdigit(), m.group(3)))
                    else:  # continuation of the previous item
                        ind, o, t = items[-1]
                        items[-1] = (ind, o, t + " " + lines[i].strip())
                    i += 1
                out.append(self._list(items))
                continue
            if ln.lstrip().startswith(">"):
                flush()
                quote = []
                while i < n and lines[i].lstrip().startswith(">"):
                    quote.append(lines[i].lstrip()[1:].lstrip())
                    i += 1
                out.append("<blockquote>" + "".join(f"<p>{self.inline(q)}</p>" for q in quote if q.strip()) + "</blockquote>")
                continue
            para.append(ln)
            i += 1
        flush()
        return "".join(out)


def to_storage(text, base_dir=None):
    """(storage XHTML, [attachment paths])."""
    c = Converter(base_dir)
    return c.convert(text), c.attachments


# =========================================================================== Confluence REST (v2 on Cloud, v1 on Server / Data Center)

site_of = ac.site_of


class _RouteGone(PublishError):
    """A route of the chosen API version is missing (404 that is not a "not found" of a resource, or 410)."""


def _compat(method):
    """Runs an operation; when its route answered as missing and the API is automatic, detects the Confluence again
    and, if that changed the API version, runs it once more."""
    def run(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except _RouteGone as gone:
            if not self._redetect():
                raise PublishError(str(gone))
            try:
                return method(self, *args, **kwargs)
            except _RouteGone as again:
                raise PublishError(str(again))
    run.__name__, run.__doc__ = method.__name__, method.__doc__
    return run


class Confluence:
    """The Confluence of a company, with the interface publish_confluence uses: page, find, children, space_home,
    create, update, attach and url. Every answer has the v1 shape (space.key, version.number, _links.webui), whatever
    API version answered. Cloud: v2 for pages, spaces, children and the list of attachments, the v1 only for the upload
    (POST; the PUT was removed); a Cloud site without the v2 falls back to the v1. Server / Data Center: the v1 under the
    site's context path, Bearer with a personal access token."""

    def __init__(self, base_url, email, token, opener=None, settings=None, caps=None):
        self.settings = ac.settings_of(settings)
        self._jira_base = base_url
        self._user, self._token = email or "", token
        self.opener = opener or urllib.request.urlopen
        self._caps = dict(caps) if caps else None
        self._space_keys, self._space_ids = {}, {}

    # -- capabilities -------------------------------------------------------- #

    @property
    def caps(self):
        if self._caps is None:
            try:
                self._caps = ac.confluence_caps(self._jira_base, self.settings, self._user, self._token, self.opener)
            except ac.AtlassianError as e:
                raise PublishError(str(e))
        return self._caps

    def _redetect(self):
        if self.settings["confluence_api"] != "auto":
            return False
        before = (self.caps["api"], self.caps["base"])
        try:
            fresh = ac.confluence_caps(self._jira_base, self.settings, self._user, self._token, self.opener, refresh=True)
        except ac.AtlassianError:
            return False
        self._caps = fresh
        return (fresh["api"], fresh["base"]) != before

    @property
    def cloud(self):
        return self.caps["deployment"] == "cloud"

    @property
    def base(self):
        """<site>/wiki on Cloud; the base with the context path on Server / Data Center."""
        return self.caps["base"]

    @property
    def site(self):
        """The key of the site in publish.json: the Cloud site without /wiki (as before), the base URL otherwise."""
        return site_of(self.base) if self.cloud else self.base

    @property
    def api(self):
        return self.base + "/rest/api"

    @property
    def v2(self):
        return self.base + "/api/v2"

    @property
    def auth(self):
        return ac.auth_header(self.caps["auth"], self._user, self._token)

    # -- transport ----------------------------------------------------------- #

    def _http(self, method, url, body=None, headers=None, raw=None, label=None):
        h = {"Authorization": self.auth, "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
        if raw is not None:
            data = raw
        h.update(headers or {})
        label = label or url
        try:
            txt = ac.send(self.opener, method, url, h, data, TIMEOUT).decode("utf-8", "replace")
            return json.loads(txt) if txt.strip() else {}
        except ac.HttpFailure as e:
            if e.route_gone:
                raise _RouteGone(f"Confluence {method} {label}: HTTP {e.status} (route missing in this API version) {e.body[:200]}".strip())
            if e.status == 404:
                return None
            hint = {401: "e-mail/token of the company rejected - check the `jira` block of the company (python setups/setup.py --company <id>)",
                    403: "the account has no permission on this space/page"}.get(e.status, "")
            raise PublishError(f"Confluence {method} {label}: HTTP {e.status} {hint} {e.body[:400]}".strip())
        except ac.AtlassianError as e:
            raise PublishError(f"Confluence unreachable ({self.base}): {e}")
        except ValueError:
            raise PublishError(f"Confluence {method} {label}: the answer is not JSON")

    def _req(self, method, path, params=None, body=None, headers=None, raw=None):
        """v1: <base>/rest/api<path>."""
        url = self.api + path + ("?" + urllib.parse.urlencode(params) if params else "")
        return self._http(method, url, body, headers, raw, label=path)

    def _v2req(self, method, path, params=None, body=None):
        url = self.v2 + path + ("?" + urllib.parse.urlencode(params) if params else "")
        return self._http(method, url, body, label="/api/v2" + path)

    @property
    def _on_v2(self):
        return self.caps["api"] == "v2"

    # -- v2 -> v1 shape ------------------------------------------------------- #

    def _space_key(self, space_id):
        if space_id and space_id not in self._space_keys:
            s = self._v2req("GET", f"/spaces/{space_id}") or {}
            self._space_keys[space_id] = s.get("key")
        return self._space_keys.get(space_id)

    def _space(self, key):
        """(id, key, homepage id) of a space by its key or its alias (the key in the URL may be an alias: ENG -> ENGINEERING)."""
        if key not in self._space_ids:
            r = self._v2req("GET", "/spaces", {"keys": key}) or {}
            res = r.get("results") or []
            if not res:
                raise PublishError(f"Confluence space `{key}` not found or without access")
            s = res[0]
            self._space_ids[key] = (s["id"], s.get("key") or key, s.get("homepageId"))
            self._space_keys[s["id"]] = s.get("key") or key
        return self._space_ids[key]

    def _v1like(self, page):
        if not page:
            return None
        page = dict(page)
        if "space" not in page and page.get("spaceId"):
            page["space"] = {"key": self._space_key(page.get("spaceId"))}
        return page

    # -- operations ----------------------------------------------------------- #

    @_compat
    def page(self, page_id):
        if self._on_v2:
            return self._v1like(self._v2req("GET", f"/pages/{page_id}"))
        return self._req("GET", f"/content/{page_id}", {"expand": "version,space,ancestors"})

    @_compat
    def find(self, space, title):
        if self._on_v2:
            r = self._v2req("GET", "/pages", {"space-id": self._space(space)[0], "title": title, "status": "current"}) or {}
            res = r.get("results") or []
            return self._v1like(res[0]) if res else None
        r = self._req("GET", "/content", {"spaceKey": space, "title": title, "type": "page", "expand": "version,ancestors"})
        res = (r or {}).get("results") or []
        return res[0] if res else None

    @_compat
    def children(self, page_id):
        if self._on_v2:
            r = self._v2req("GET", f"/pages/{page_id}/children", {"limit": 250}) or {}
            return r.get("results") or []
        r = self._req("GET", f"/content/{page_id}/child/page", {"limit": 250, "expand": "version"})
        return (r or {}).get("results") or []

    @_compat
    def space_home(self, space):
        """(homepage id, the space key the API uses)."""
        if self._on_v2:
            _, key, home = self._space(space)
            return home, key
        r = self._req("GET", f"/space/{space}", {"expand": "homepage"})
        if not r:
            raise PublishError(f"Confluence space `{space}` not found or without access")
        return ((r.get("homepage") or {}).get("id")), r.get("key") or space

    @_compat
    def create(self, space, title, storage, parent_id=None):
        if self._on_v2:
            body = {"spaceId": self._space(space)[0], "status": "current", "title": title,
                    "body": {"representation": "storage", "value": storage}}
            if parent_id:
                body["parentId"] = str(parent_id)
            return self._v1like(self._v2req("POST", "/pages", body=body))
        body = {"type": "page", "title": title, "space": {"key": space},
                "body": {"storage": {"value": storage, "representation": "storage"}}}
        if parent_id:
            body["ancestors"] = [{"id": str(parent_id)}]
        return self._req("POST", "/content", body=body)

    @_compat
    def update(self, page, title, storage, parent_id=None):
        version = {"number": int(page["version"]["number"]) + 1}
        if self._on_v2:
            body = {"id": page["id"], "status": "current", "title": title, "version": version,
                    "body": {"representation": "storage", "value": storage}}
            if parent_id:
                body["parentId"] = str(parent_id)
            return self._v1like(self._v2req("PUT", f"/pages/{page['id']}", body=body))
        body = {"id": page["id"], "type": "page", "title": title, "version": version,
                "body": {"storage": {"value": storage, "representation": "storage"}}}
        if parent_id:
            body["ancestors"] = [{"id": str(parent_id)}]
        return self._req("PUT", f"/content/{page['id']}", body=body)

    @staticmethod
    def _multipart(path):
        boundary = "jarvis" + uuid.uuid4().hex
        name = os.path.basename(path)
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            content = f.read()
        parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                 f"Content-Type: {ctype}\r\n\r\n".encode() + content + b"\r\n",
                 f"--{boundary}\r\nContent-Disposition: form-data; name=\"minorEdit\"\r\n\r\ntrue\r\n".encode(),
                 f"--{boundary}--\r\n".encode()]
        return b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}", "X-Atlassian-Token": "nocheck"}

    def _attachment_id(self, page_id, name):
        """Id (v1 form, without the `att` prefix) of the attachment of the page with this file name, or None."""
        if self._on_v2:
            r = self._v2req("GET", f"/pages/{page_id}/attachments", {"filename": name}) or {}
        else:
            r = self._req("GET", f"/content/{page_id}/child/attachment", {"filename": name}) or {}
        res = [a for a in r.get("results") or [] if a.get("title") in (None, name)]
        return str(res[0]["id"]).removeprefix("att") if res else None

    @_compat
    def _attach_post(self, page_id, path):
        raw, headers = self._multipart(path)
        existing = self._attachment_id(page_id, os.path.basename(path))
        if existing:
            return self._req("POST", f"/content/{page_id}/child/attachment/{existing}/data", raw=raw, headers=headers)
        return self._req("POST", f"/content/{page_id}/child/attachment", raw=raw, headers=headers)

    def attach(self, page_id, path):
        """Creates or updates the attachment (same file name = new version of the attachment). None when the page does
        not exist. Cloud: POST (create) or POST .../{id}/data (new version). Server / Data Center: PUT, which creates
        or versions in one call; a site that answers 405/410 to it gets the POST path."""
        if self.caps.get("attach") == "post" or self.cloud:
            return self._attach_post(page_id, path)
        raw, headers = self._multipart(path)
        try:
            return self._req("PUT", f"/content/{page_id}/child/attachment", raw=raw, headers=headers)
        except (_RouteGone, PublishError) as e:
            if not isinstance(e, _RouteGone) and "HTTP 405" not in str(e):
                raise
            self._caps = dict(self.caps, attach="post")
            ac.remember_confluence(self._jira_base, self.settings, self._caps)
            return self._attach_post(page_id, path)

    def url(self, page):
        webui = ((page or {}).get("_links") or {}).get("webui")
        return self.base + webui if webui else f"{self.base}/pages/viewpage.action?pageId={(page or {}).get('id')}"


PAGE_URL_RE = re.compile(r"/spaces/(?!viewspace\.action)([^/?#]+)(?:/pages/(\d+))?", re.I)
PAGEID_RE = re.compile(r"[?&]pageId=(\d+)")
DISPLAY_RE = re.compile(r"/display/([^/?#]+)(?:/([^?#]+))?", re.I)
SPACEKEY_RE = re.compile(r"viewspace\.action\?(?:[^#]*&)?key=([^&#]+)", re.I)


def parse_parent(parent):
    """(space key or None, page id or None, [titles]) of the base path given by the user. URLs of Cloud
    (/wiki/spaces/KEY/pages/ID) and of Server / Data Center (/display/KEY/Title, /pages/viewpage.action?pageId=ID,
    /spaces/KEY/pages/ID, /spaces/viewspace.action?key=KEY), under any context path."""
    p = (parent or "").strip()
    if not p:
        raise PublishError("base path missing: --parent <page URL | SPACE | SPACE/Title/...>")
    if re.match(r"^https?://", p, re.I):
        pid = PAGEID_RE.search(p)
        m = PAGE_URL_RE.search(p)
        if m:
            return urllib.parse.unquote(m.group(1)), m.group(2) or (pid.group(1) if pid else None), []
        if pid:
            return None, pid.group(1), []
        d = DISPLAY_RE.search(p)
        if d:
            title = urllib.parse.unquote_plus(d.group(2) or "").strip("/")
            return urllib.parse.unquote(d.group(1)), None, [title] if title else []
        k = SPACEKEY_RE.search(p)
        if k:
            return urllib.parse.unquote(k.group(1)), None, []
        raise PublishError(f"Confluence URL not recognized: {p} (use the URL of a page or of a space)")
    parts = [x.strip() for x in p.strip("/").split("/") if x.strip()]
    return parts[0], None, parts[1:]


def resolve_parent(cf, parent, create_path=False, dry_run=False, log=None):
    """(space key, parent page id) of the base path; with create_path, the missing titles of the path are created."""
    space, pid, titles = parse_parent(parent)
    if pid:
        page = cf.page(pid)
        if not page:
            raise PublishError(f"Confluence page {pid} not found or without access")
        return (page.get("space") or {}).get("key") or space, pid
    home, space = cf.space_home(space)
    cur = home
    for t in titles:
        found = next((c for c in (cf.children(cur) if cur else []) if c.get("title", "").strip().lower() == t.lower()), None)
        if not found:
            found = cf.find(space, t)
        if not found:
            if not create_path:
                raise PublishError(f"page `{t}` not found in {space} under the path - check the path or pass --create-path")
            if dry_run:
                if log:
                    log(f"  [dry-run] create path page `{t}`")
                return space, None
            found = cf.create(space, t, "<p></p>", cur)
        cur = found["id"]
    return space, cur


# =========================================================================== publication

def _hash(*parts):
    h = hashlib.sha1()
    for p in parts:
        h.update(p.encode("utf-8") if isinstance(p, str) else p)
    return h.hexdigest()


def _file_hash(path):
    return jd.sha1_file(path) or ""


def publishable(dp, mode, allow_draft):
    """([(pkg, service, path)], [skipped drafts])."""
    out, drafts = [], []
    for pkg, svc, path in jd.all_docs(dp, mode):
        st = jd.front_matter(jd.read(path)).get("status")
        if st == "approved" or allow_draft:
            out.append((pkg, svc, path))
        else:
            drafts.append(f"{svc + '/' if svc else ''}{pkg['id']}")
    return out, drafts


def index_md(dp, mode, docs, language, links=True):
    pt = jd.is_pt(language)
    out = [f"# {dp.project} - {jd.topic_title(mode, language)}", ""]
    out += ["| " + (" | ".join(["Pacote", "Documento", "Versão", "Status", "Atualizado em"] if pt
                              else ["Package", "Document", "Version", "Status", "Updated at"])) + " |",
            "| --- | --- | --- | --- | --- |"]
    for pkg, svc, path in docs:
        fm = jd.front_matter(jd.read(path))
        t = jd.title(pkg, language, svc)
        rel = (f"{jd.SERVICES_DIR}/{jd.service_slug(svc)}/" if svc else "") + jd.filename(pkg)
        v = jp.split_version(path)[1]
        out.append(f"| {pkg['id']} | {f'[{t}]({rel})' if links else t} | v{v} | {fm.get('status', '-')} | {fm.get('updated_at') or fm.get('generated_at') or '-'} |")
    return "\n".join(out) + "\n"


def publish_local(dp, mode, allow_draft=False):
    docs, drafts = publishable(dp, mode, allow_draft)
    if not docs:
        raise PublishError(f"nothing to publish in {mode}" + (f" (drafts not approved: {', '.join(drafts)})" if drafts else ""))
    dest = os.path.join(dp.mode_dir(mode), jd.PUBLISHED_DIR)
    if os.path.isdir(dest):
        shutil.rmtree(dest)  # generated folder: always the image of the latest approved versions
    for pkg, svc, path in docs:
        d = os.path.join(dest, jd.SERVICES_DIR, jd.service_slug(svc)) if svc else dest
        os.makedirs(d, exist_ok=True)
        shutil.copy2(path, os.path.join(d, jd.filename(pkg)))
        a = dp.assets(mode, svc)
        if os.path.isdir(a) and os.listdir(a):
            shutil.copytree(a, os.path.join(d, jd.ASSETS_DIR), dirs_exist_ok=True)
    with open(os.path.join(dest, "index.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(index_md(dp, mode, docs, dp.language))
    record = _read_publish(dp, mode)
    record["local"] = {"published_at": jd._now(), "dir": dest,
                       "documents": {jd.source_key(p, s): os.path.basename(path) for p, s, path in docs}}
    _write_publish(dp, mode, record)
    return dest, docs, drafts


def _read_publish(dp, mode):
    return jd._read_json(os.path.join(dp.mode_dir(mode), PUBLISH_FILE), {})


def _write_publish(dp, mode, data):
    jd._write_json(os.path.join(dp.mode_dir(mode), PUBLISH_FILE), data)


def _company_site_block(company):
    """(jira block of the company, token): the Atlassian site and credentials of ONE company."""
    if not company:
        raise PublishError("--company is required to publish to Confluence (the credentials are the company's)")
    import jarvis_company
    try:
        c = jarvis_company.resolve(company)
    except jarvis_company.ConfigError as e:
        raise PublishError(str(e))
    j = c["jira"]
    email_ok = j["email"] or not ac.needs_email(j["base_url"], j)
    if not (j["base_url"] and email_ok and c.get("_token")):
        raise PublishError(f"company `{company}` without Atlassian credentials (base_url, e-mail, token) - "
                           f"python setups/setup.py --company {company}, or publish through the Atlassian MCP of the tool")
    return j, c["_token"]


def _company_credentials(company):
    """(base_url, email, token) of the company's Atlassian site."""
    j, token = _company_site_block(company)
    return j["base_url"], j["email"], token


def company_client(company, opener=None):
    """The Confluence of the company, with its compatibility settings (deployment, confluence_api,
    confluence_base_url, auth)."""
    j, token = _company_site_block(company)
    return Confluence(j["base_url"], j["email"], token, opener, settings=j)


def _ensure_page(cf, rec, key, space, title, storage, parent_id, attachments, dry_run, log):
    """Creates or updates one page (+ attachments); returns the page record {id, title, hash, url}."""
    h = _hash(storage, title, str(parent_id), *[_file_hash(a) for a in attachments])
    old = rec.get(key)
    page = cf.page(old["id"]) if old and old.get("id") and not dry_run else None
    if page is None and not dry_run:
        page = cf.find(space, title)
    if dry_run:
        log(f"  [dry-run] {'update' if old else 'create'} `{title}`" + (f" + {len(attachments)} attachment(s)" if attachments else ""))
        return {"id": (old or {}).get("id"), "title": title, "hash": h}
    if page and old and old.get("hash") == h:
        log(f"  unchanged `{title}`")
        return dict(old, url=cf.url(page))
    if not page:
        page = cf.create(space, title, "<p></p>" if attachments else storage, parent_id)
        log(f"  created `{title}`")
        created = True
    else:
        created = False
    for a in attachments:
        if not os.path.isfile(a):
            raise PublishError(f"attachment not found: {a}")
        cf.attach(page["id"], a)
    if attachments or not created:
        page = cf.page(page["id"])
        page = cf.update(page, title, storage, parent_id)
        if not created:
            log(f"  updated `{title}` (version {page.get('version', {}).get('number', '?')})")
    return {"id": page["id"], "title": title, "hash": h, "url": cf.url(page)}


def confluence_pages(dp, mode, docs, title=None):
    """The pages of a publication, parents first: the topic, one page per service and one per document. `parent` is
    the key of the parent page (None = the base path). The REST path and the MCP plan share this list, so both
    produce the same titles, tree and hashes."""
    lang = dp.language
    mt = jd.mode_title(mode, lang)
    index = index_md(dp, mode, docs, lang, links=False)
    pages = [{"key": "topic", "title": title or f"{dp.project} - {jd.topic_title(mode, lang)}", "parent": None,
              "storage": to_storage(index)[0], "attachments": [], "markdown": index, "source": None, "pkg": None, "service": None}]
    seen = set()
    for pkg, svc, path in docs:
        parent = "topic"
        if svc:
            parent = f"service:{jd.service_slug(svc)}"
            if svc not in seen:
                seen.add(svc)
                label = "Serviço" if jd.is_pt(lang) else "Service"
                pages.append({"key": parent, "title": f"{dp.project} - {mt} - {svc}", "parent": "topic",
                              "storage": f"<p>{label} {html.escape(svc)}</p>", "attachments": [],
                              "markdown": f"{label} {svc}\n", "source": None, "pkg": None, "service": svc})
        storage, attachments = to_storage(jd.read(path), os.path.dirname(path))
        pages.append({"key": jd.source_key(pkg, svc), "title": f"{dp.project} - {mt} - " + (f"{svc} - " if svc else "") + jd.title(pkg, lang),
                      "parent": parent, "storage": storage, "attachments": attachments, "markdown": None, "source": path,
                      "pkg": pkg, "service": svc})
    return pages


def _page_hash(page, parent_id):
    return _hash(page["storage"], page["title"], str(parent_id), *[_file_hash(a) for a in page["attachments"]])


def publish_confluence(dp, mode, parent, title=None, create_path=False, allow_draft=False, dry_run=False, company=None,
                       client=None, log=print):
    docs, drafts = publishable(dp, mode, allow_draft)
    if not docs:
        raise PublishError(f"nothing to publish in {mode}" + (f" (drafts not approved: {', '.join(drafts)})" if drafts else ""))
    if client is None:
        client = company_client(company)
    cf = client
    space, parent_id = resolve_parent(cf, parent, create_path, dry_run=dry_run, log=log)  # read-only in dry-run
    record = _read_publish(dp, mode)
    site_key = f"{cf.site}|{space}"
    rec = record.setdefault("confluence", {}).setdefault(site_key, {})
    rec["parent"] = parent
    pages = confluence_pages(dp, mode, docs, title)
    log(f"Confluence {cf.site} · space {space} · topic `{pages[0]['title']}`")
    ids = {None: parent_id}
    results = []
    for page in pages:
        r = _ensure_page(cf, rec, page["key"], space, page["title"], page["storage"], ids[page["parent"]],
                         page["attachments"], dry_run, log)
        rec[page["key"]] = r
        ids[page["key"]] = r.get("id")
        if page["pkg"]:
            results.append((page["pkg"], page["service"], r))
    tp = rec["topic"]
    if not dry_run:
        rec["published_at"] = jd._now()
        rec["via"] = "api"
        _write_publish(dp, mode, record)
    return tp, results, drafts


# =========================================================================== publication through the tool's MCP

PLAN_DIR = ".confluence-plan"
PLAN_FILE = "plan.json"


def _company_site(company):
    if not company:
        return ""
    import jarvis_company
    try:
        return jarvis_company.resolve(company)["jira"]["base_url"] or ""
    except jarvis_company.ConfigError as e:
        raise PublishError(str(e))


def confluence_plan(dp, mode, space, parent_id, site=None, parent=None, title=None, allow_draft=False, company=None,
                    out=None):
    """Writes what the MCP has to publish (plan.json + one body file per page) and returns (plan path, plan, drafts).
    Nothing is sent: the script has no access to the MCP of the tool - the skill calls its tools following the plan
    and reports the page ids back to `confluence_record`."""
    docs, drafts = publishable(dp, mode, allow_draft)
    if not docs:
        raise PublishError(f"nothing to publish in {mode}" + (f" (drafts not approved: {', '.join(drafts)})" if drafts else ""))
    site = site_of(site or _company_site(company))
    if not site:
        raise PublishError("--site is required when the company has no Atlassian site configured (the site the MCP is connected to)")
    if not (space and parent_id):
        raise PublishError("--space and --parent-id are required: resolve the base path with the MCP first")
    rec = (_read_publish(dp, mode).get("confluence") or {}).get(f"{site}|{space}") or {}
    out = os.path.abspath(out or os.path.join(dp.mode_dir(mode), PLAN_DIR))
    if os.path.isdir(out):
        shutil.rmtree(out)  # generated folder: the bodies of this plan only
    os.makedirs(out)
    ids = {None: str(parent_id)}
    entries = []
    for n, page in enumerate(confluence_pages(dp, mode, docs, title)):
        old = rec.get(page["key"]) or {}
        pid = ids.get(page["parent"])
        # A page whose parent does not exist yet is new by definition; its hash is only known at record time.
        unchanged = bool(old.get("id") and pid and old.get("hash") == _page_hash(page, pid))
        ids[page["key"]] = old.get("id")
        stem = f"{n:02d}-" + re.sub(r"[^A-Za-z0-9._-]+", "-", page["key"]).strip("-")
        storage_file = os.path.join(out, stem + ".storage.xml")
        jd.write_text(storage_file, page["storage"])
        markdown_file = page["source"]
        if not markdown_file:
            markdown_file = os.path.join(out, stem + ".md")
            jd.write_text(markdown_file, page["markdown"])
        entries.append({"key": page["key"], "title": page["title"], "parent": page["parent"] or "base",
                        "action": "unchanged" if unchanged else ("update" if old.get("id") else "create"),
                        "page_id": old.get("id"), "markdown_file": markdown_file, "storage_file": storage_file,
                        "attachments": page["attachments"]})
    plan = {"mode": mode, "site": site, "space": space, "parent_id": str(parent_id), "parent": parent or "",
            "created_at": jd._now(), "pages": entries}
    path = os.path.join(out, PLAN_FILE)
    jd._write_json(path, plan)
    return path, plan, drafts


def confluence_record(dp, mode, results, plan_path=None):
    """Writes the pages the MCP created/updated to publish.json. `results` is {key: {"id", "url"}} (or {key: id}) for
    every page of the plan that was not `unchanged`. Returns (topic record, [missing keys])."""
    plan_path = plan_path or os.path.join(dp.mode_dir(mode), PLAN_DIR, PLAN_FILE)
    plan = jd._read_json(plan_path, None)
    if not plan or plan.get("mode") != mode:
        raise PublishError(f"plan not found for {mode}: {plan_path} (run confluence-plan first)")
    record = _read_publish(dp, mode)
    rec = record.setdefault("confluence", {}).setdefault(f"{plan['site']}|{plan['space']}", {})
    ids = {"base": plan["parent_id"]}
    missing, new = [], {}
    for e in plan["pages"]:
        res = results.get(e["key"])
        if not isinstance(res, dict):
            res = {"id": res} if res else {}
        old = rec.get(e["key"]) or {}
        pid = str(res.get("id") or "") or (old.get("id") if e["action"] == "unchanged" else "")
        if not pid:
            missing.append(e["key"])
            continue
        ids[e["key"]] = pid
        if not res.get("id"):
            continue  # unchanged and not touched: the record stays as it is
        parent_id = ids.get(e["parent"])
        if not parent_id:
            missing.append(e["key"])  # its parent was not published
            continue
        for a in e["attachments"]:
            if not os.path.isfile(a):
                raise PublishError(f"attachment not found: {a}")
        page = {"storage": jd.read(e["storage_file"]), "title": e["title"], "attachments": e["attachments"]}
        url = res.get("url") or old.get("url") or f"{plan['site']}/wiki/pages/viewpage.action?pageId={pid}"
        new[e["key"]] = {"id": pid, "title": e["title"], "hash": _page_hash(page, parent_id), "url": url}
    if missing:
        raise PublishError("no page id for: " + ", ".join(missing) + " - publish them and record again (nothing was written)")
    rec.update(new)
    if plan.get("parent"):
        rec["parent"] = plan["parent"]
    rec["published_at"] = jd._now()
    rec["via"] = "mcp"
    _write_publish(dp, mode, record)
    return rec.get("topic") or {}, new


def attach_files(page_id, files, company, client=None):
    """Attachments of one page through the REST API - the part an MCP without file upload cannot do."""
    for f in files:
        if not os.path.isfile(f):
            raise PublishError(f"attachment not found: {f}")
    if client is None:
        client = company_client(company)
    for f in files:
        if client.attach(page_id, f) is None:
            raise PublishError(f"Confluence page {page_id} not found or without access")
    return len(files)


# =========================================================================== CLI

def main(argv=None):
    ap = argparse.ArgumentParser(prog="publish_docs.py", description="Publishes the jarvis-docs documents (Local or Confluence).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("local", "confluence"):
        sp = sub.add_parser(name)
        sp.add_argument("mode", choices=jd.MODES)
        sp.add_argument("--allow-draft", action="store_true", help="publish documents not yet approved")
        sp.add_argument("--root", default=".")
        sp.add_argument("--company", default=None)
        sp.add_argument("--project", default=None)
        sp.add_argument("--language", default=None)
        if name == "confluence":
            sp.add_argument("--parent", required=True, help="base path: page URL, SPACE or SPACE/Title/...")
            sp.add_argument("--title", default=None, help="title of the topic page")
            sp.add_argument("--create-path", action="store_true", help="create the missing pages of a SPACE/Title path")
            sp.add_argument("--dry-run", action="store_true", help="show what would be published, without calling Confluence")
    for name in ("confluence-plan", "confluence-record"):
        sp = sub.add_parser(name)
        sp.add_argument("mode", choices=jd.MODES)
        sp.add_argument("--root", default=".")
        sp.add_argument("--company", default=None)
        sp.add_argument("--project", default=None)
        sp.add_argument("--language", default=None)
        if name == "confluence-plan":
            sp.add_argument("--space", required=True, help="key of the space the MCP resolved the base path to")
            sp.add_argument("--parent-id", required=True, help="id of the page the topic goes under (resolved with the MCP)")
            sp.add_argument("--site", default=None, help="Atlassian site of the MCP (default: the company's)")
            sp.add_argument("--parent", default=None, help="base path as the user gave it (suggested next time)")
            sp.add_argument("--title", default=None, help="title of the topic page")
            sp.add_argument("--allow-draft", action="store_true", help="publish documents not yet approved")
            sp.add_argument("--out", default=None, help="folder of the plan (default: <mode folder>/.confluence-plan)")
        else:
            sp.add_argument("--results", required=True, help='JSON file: {"<key>": {"id": "...", "url": "..."}}')
            sp.add_argument("--plan", default=None, help="plan.json (default: the one of the mode folder)")
    sp = sub.add_parser("attach")
    sp.add_argument("files", nargs="+")
    sp.add_argument("--page-id", required=True)
    sp.add_argument("--company", required=True)
    sp = sub.add_parser("convert")
    sp.add_argument("file")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "attach":
            n = attach_files(args.page_id, args.files, args.company)
            print(f"attached {n} file(s) to page {args.page_id}")
            return 0
        if args.cmd == "convert":
            storage, attachments = to_storage(jd.read(args.file), os.path.dirname(os.path.abspath(args.file)))
            print(storage)
            for a in attachments:
                print(f"<!-- attachment: {a} -->")
            return 0
        dp = jd.resolve(args.root, args.company, args.project, args.language)
        drafts = []
        if args.cmd == "local":
            dest, docs, drafts = publish_local(dp, args.mode, args.allow_draft)
            print(f"published {len(docs)} document(s) to {dest} (index.md)")
        elif args.cmd == "confluence-plan":
            path, plan, drafts = confluence_plan(dp, args.mode, args.space, args.parent_id, args.site, args.parent,
                                                 args.title, args.allow_draft, args.company, args.out)
            print(f"plan: {path}")
            print(f"site {plan['site']} · space {plan['space']} · under page {plan['parent_id']}")
            for e in plan["pages"]:
                extra = f" + {len(e['attachments'])} attachment(s)" if e["attachments"] else ""
                print(f"  {e['action']:<9} {e['key']:<24} `{e['title']}` (parent: {e['parent']}){extra}")
        elif args.cmd == "confluence-record":
            results = jd._read_json(args.results, None)
            if not isinstance(results, dict):
                raise PublishError(f"results file not found or not a JSON object: {args.results}")
            tp, new = confluence_record(dp, args.mode, results, args.plan)
            print(f"recorded {len(new)} page(s) in {PUBLISH_FILE}")
            print(f"topic: {tp.get('url')}")
        else:
            tp, results, drafts = publish_confluence(dp, args.mode, args.parent, args.title, args.create_path,
                                                     args.allow_draft, args.dry_run, args.company)
            if not args.dry_run:
                print(f"topic: {tp.get('url')}")
                for pkg, svc, r in results:
                    print(f"  {pkg['id']:<4} {(svc + '/' if svc else '') + pkg['slug']:<28} {r.get('url')}")
        if drafts:
            print(f"not published (drafts, not approved): {', '.join(drafts)}")
        settings = jd.docs_settings()
        if args.cmd in ("local", "confluence", "confluence-record") and not getattr(args, "dry_run", False) and settings["repo_copy"]["enabled"]:
            dest, n = jd.copy_to_repo(dp, args.mode, settings["repo_copy"]["path"])
            print(f"repository copy (docs.repo_copy): {n} document(s) in {dest} (not committed)")
        return 0
    except (PublishError, jd.DocsError, jp.PathError) as e:
        print(f"publish_docs: {e}", file=sys.stderr)
        return 1 if isinstance(e, PublishError) else 2


if __name__ == "__main__":
    sys.exit(main())
