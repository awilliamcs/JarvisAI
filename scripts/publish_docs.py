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

Base path (--parent) for Confluence, any of:
  https://<site>.atlassian.net/wiki/spaces/<KEY>/pages/<id>/<title>   the page under which the topic is created
  https://<site>.atlassian.net/wiki/spaces/<KEY>[/overview]           the home page of the space
  <KEY>                                                               the home page of the space
  <KEY>/<Page title>[/<Subpage title>...]                             a path of titles (--create-path creates the missing ones)

Usage:
  publish_docs.py local <as-is|to-be> [--allow-draft] --root <repo> [--company <id>]
  publish_docs.py confluence <as-is|to-be> --parent "<base path>" [--title "<topic>"] [--create-path] [--allow-draft]
                  [--dry-run] --root <repo> --company <id>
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


# =========================================================================== Confluence REST (v1)

class Confluence:
    def __init__(self, base_url, email, token, opener=None):
        self.site = base_url.rstrip("/")
        if self.site.endswith("/wiki"):
            self.site = self.site[:-5]
        self.api = self.site + "/wiki/rest/api"
        self.auth = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode()
        self.opener = opener or urllib.request.urlopen

    def _req(self, method, path, params=None, body=None, headers=None, raw=None):
        url = self.api + path + ("?" + urllib.parse.urlencode(params) if params else "")
        h = {"Authorization": self.auth, "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
        if raw is not None:
            data = raw
        h.update(headers or {})
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with self.opener(req, timeout=TIMEOUT) as r:
                txt = r.read().decode("utf-8", "replace")
                return json.loads(txt) if txt.strip() else {}
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            if e.code == 404:
                return None
            hint = {401: "e-mail/token of the company rejected - check the `jira` block of the company (python setups/setup.py --company <id>)",
                    403: "the account has no permission on this space/page"}.get(e.code, "")
            raise PublishError(f"Confluence {method} {path}: HTTP {e.code} {hint} {detail}".strip())
        except urllib.error.URLError as e:
            raise PublishError(f"Confluence unreachable ({self.site}): {e.reason}")

    def page(self, page_id):
        return self._req("GET", f"/content/{page_id}", {"expand": "version,space,ancestors"})

    def find(self, space, title):
        r = self._req("GET", "/content", {"spaceKey": space, "title": title, "type": "page", "expand": "version,ancestors"})
        res = (r or {}).get("results") or []
        return res[0] if res else None

    def children(self, page_id):
        r = self._req("GET", f"/content/{page_id}/child/page", {"limit": 250, "expand": "version"})
        return (r or {}).get("results") or []

    def space_home(self, space):
        r = self._req("GET", f"/space/{space}", {"expand": "homepage"})
        if not r:
            raise PublishError(f"Confluence space `{space}` not found or without access")
        return ((r.get("homepage") or {}).get("id")), r.get("key") or space

    def create(self, space, title, storage, parent_id=None):
        body = {"type": "page", "title": title, "space": {"key": space},
                "body": {"storage": {"value": storage, "representation": "storage"}}}
        if parent_id:
            body["ancestors"] = [{"id": str(parent_id)}]
        return self._req("POST", "/content", body=body)

    def update(self, page, title, storage, parent_id=None):
        body = {"id": page["id"], "type": "page", "title": title, "version": {"number": int(page["version"]["number"]) + 1},
                "body": {"storage": {"value": storage, "representation": "storage"}}}
        if parent_id:
            body["ancestors"] = [{"id": str(parent_id)}]
        return self._req("PUT", f"/content/{page['id']}", body=body)

    def attach(self, page_id, path):
        """Creates or updates the attachment (same file name = new version of the attachment)."""
        boundary = "jarvis" + uuid.uuid4().hex
        name = os.path.basename(path)
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            content = f.read()
        parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                 f"Content-Type: {ctype}\r\n\r\n".encode() + content + b"\r\n",
                 f"--{boundary}\r\nContent-Disposition: form-data; name=\"minorEdit\"\r\n\r\ntrue\r\n".encode(),
                 f"--{boundary}--\r\n".encode()]
        return self._req("PUT", f"/content/{page_id}/child/attachment", raw=b"".join(parts),
                         headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "X-Atlassian-Token": "nocheck"})

    def url(self, page):
        webui = ((page or {}).get("_links") or {}).get("webui")
        return self.site + "/wiki" + webui if webui else f"{self.site}/wiki/pages/viewpage.action?pageId={(page or {}).get('id')}"


PAGE_URL_RE = re.compile(r"/wiki/spaces/([^/]+)(?:/pages/(\d+))?", re.I)
PAGEID_RE = re.compile(r"[?&]pageId=(\d+)")


def parse_parent(parent):
    """(space key or None, page id or None, [titles]) of the base path given by the user."""
    p = (parent or "").strip()
    if not p:
        raise PublishError("base path missing: --parent <page URL | SPACE | SPACE/Title/...>")
    if re.match(r"^https?://", p, re.I):
        m = PAGE_URL_RE.search(p)
        pid = PAGEID_RE.search(p)
        if m:
            return urllib.parse.unquote(m.group(1)), m.group(2) or (pid.group(1) if pid else None), []
        if pid:
            return None, pid.group(1), []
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


def _company_credentials(company):
    if not company:
        raise PublishError("--company is required to publish to Confluence (the credentials are the company's)")
    import jarvis_company
    try:
        c = jarvis_company.resolve(company)
    except jarvis_company.ConfigError as e:
        raise PublishError(str(e))
    j = c["jira"]
    if not (j["base_url"] and j["email"] and c.get("_token")):
        raise PublishError(f"company `{company}` without Atlassian credentials (base_url, e-mail, token) - "
                           f"python setups/setup.py --company {company}, or publish through the Atlassian MCP")
    return j["base_url"], j["email"], c["_token"]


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


def publish_confluence(dp, mode, parent, title=None, create_path=False, allow_draft=False, dry_run=False, company=None,
                       client=None, log=print):
    docs, drafts = publishable(dp, mode, allow_draft)
    if not docs:
        raise PublishError(f"nothing to publish in {mode}" + (f" (drafts not approved: {', '.join(drafts)})" if drafts else ""))
    if client is None:
        base_url, email, token = _company_credentials(company)
        client = Confluence(base_url, email, token)
    cf = client
    lang = dp.language
    space, parent_id = resolve_parent(cf, parent, create_path, dry_run=dry_run, log=log)  # read-only in dry-run
    record = _read_publish(dp, mode)
    site_key = f"{cf.site}|{space}"
    rec = record.setdefault("confluence", {}).setdefault(site_key, {})
    rec["parent"] = parent
    topic = title or f"{dp.project} - {jd.topic_title(mode, lang)}"
    log(f"Confluence {cf.site} · space {space} · topic `{topic}`")
    topic_storage, _ = to_storage(index_md(dp, mode, docs, lang, links=False))
    tp = _ensure_page(cf, rec, "topic", space, topic, topic_storage, parent_id, [], dry_run, log)
    rec["topic"] = tp
    mt = jd.mode_title(mode, lang)
    svc_pages = {}
    results = []
    for pkg, svc, path in docs:
        parent_for = tp.get("id")
        if svc:
            if svc not in svc_pages:
                st = f"{dp.project} - {mt} - {svc}"
                svc_pages[svc] = _ensure_page(cf, rec, f"service:{jd.service_slug(svc)}", space, st,
                                              f"<p>{'Serviço' if jd.is_pt(lang) else 'Service'} {html.escape(svc)}</p>",
                                              tp.get("id"), [], dry_run, log)
                rec[f"service:{jd.service_slug(svc)}"] = svc_pages[svc]
            parent_for = svc_pages[svc].get("id")
        ptitle = f"{dp.project} - {mt} - " + (f"{svc} - " if svc else "") + jd.title(pkg, lang)
        storage, attachments = to_storage(jd.read(path), os.path.dirname(path))
        key = jd.source_key(pkg, svc)
        r = _ensure_page(cf, rec, key, space, ptitle, storage, parent_for, attachments, dry_run, log)
        rec[key] = r
        results.append((pkg, svc, r))
    if not dry_run:
        rec["published_at"] = jd._now()
        _write_publish(dp, mode, record)
    return tp, results, drafts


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
    sp = sub.add_parser("convert")
    sp.add_argument("file")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "convert":
            storage, attachments = to_storage(jd.read(args.file), os.path.dirname(os.path.abspath(args.file)))
            print(storage)
            for a in attachments:
                print(f"<!-- attachment: {a} -->")
            return 0
        dp = jd.resolve(args.root, args.company, args.project, args.language)
        if args.cmd == "local":
            dest, docs, drafts = publish_local(dp, args.mode, args.allow_draft)
            print(f"published {len(docs)} document(s) to {dest} (index.md)")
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
        if args.cmd in ("local", "confluence") and not getattr(args, "dry_run", False) and settings["repo_copy"]["enabled"]:
            dest, n = jd.copy_to_repo(dp, args.mode, settings["repo_copy"]["path"])
            print(f"repository copy (docs.repo_copy): {n} document(s) in {dest} (not committed)")
        return 0
    except (PublishError, jd.DocsError, jp.PathError) as e:
        print(f"publish_docs: {e}", file=sys.stderr)
        return 1 if isinstance(e, PublishError) else 2


if __name__ == "__main__":
    sys.exit(main())
