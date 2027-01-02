#!/usr/bin/env python3
"""
atlassian_compat.py - the compatibility layer between Jarvis IA and the REST APIs of Jira and Confluence.

Each company may be on a different deployment and API version:

  Jira        Cloud                REST v3 (ADF texts), search by POST /rest/api/3/search/jql (nextPageToken); Basic
                                   auth with the e-mail and an API token.
              Server / Data Center REST v2 only (texts in wiki markup), search by /rest/api/2/search (startAt); Bearer
                                   auth with a personal access token (Basic with user and password as the alternative).
  Confluence  Cloud                <site>/wiki/api/v2 for pages, spaces, children and the list of attachments; the
                                   upload of an attachment is still v1 (POST to create, POST .../{id}/data to version).
              Server / Data Center v1 only, <base>/rest/api, under the site's own context path (none, /confluence, ...).

This module decides, per company, which one applies (the *capabilities*), and the clients - jira_client.py,
publish_docs.py and, by the same rules, setups/jira/jira.ps1 - build their paths, bodies and authentication from it.

Resolution of the capabilities, first that answers:
  1. the override of the company (`companies[].jira`: deployment, jira_api, confluence_api, confluence_base_url, auth;
     null or "auto" = automatic);
  2. the host: *.atlassian.net / *.jira.com is Cloud, with no network call (a configuration written before this module
     behaves exactly as before);
  3. the cache (below), while it is fresh;
  4. detection: Jira GET /rest/api/2/serverInfo (answers on Cloud and on Data Center, with deploymentType and
     versionNumbers); Confluence GET <base>/api/v2/spaces?limit=1, then the v1 under the configured or detected
     context path.
A route that answers 404 (not a "resource not found") or 410 makes the client detect again and retry once.

Cache: `~/.jarvis/cache/atlassian.json` (the JARVIS_ATLASSIAN_CACHE variable points elsewhere), keyed by the base URL,
valid for 24 hours. It holds only what was detected - deployment, versions, the search and attachment routes -, never
a token, a password, an e-mail or a user name.

Usage:
  python3 <jarvis-root>/scripts/atlassian_compat.py caps --company <id> [--refresh] [--json]
  python3 <jarvis-root>/scripts/atlassian_compat.py wiki <file.md>      # Markdown as Jira wiki markup (inspection)
  python3 <jarvis-root>/scripts/atlassian_compat.py adf <file.md>       # Markdown as ADF (inspection)

Exit code: 0 ok · 2 configuration · 3 the site did not answer or could not be detected.
Standard library only.
"""

import argparse
import base64
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 30
CACHE_ENV = "JARVIS_ATLASSIAN_CACHE"
CACHE_TTL = 24 * 3600
CACHE_FILE = os.path.join(os.path.expanduser("~"), ".jarvis", "cache", "atlassian.json")
CLOUD_HOST_RE = re.compile(r"(^|\.)(atlassian\.net|jira\.com|jira-dev\.com|atlassian-us-gov-mod\.net|atlassian-us-gov\.net)$", re.I)
UI_SUFFIX_RE = re.compile(r"/(browse|secure|projects|issues|jira/software|display|pages|spaces|wiki/spaces|dashboard)(/|\.|$).*$", re.I)
CONFLUENCE_CONTEXTS = ("", "/confluence", "/wiki")

DEPLOYMENTS = ("auto", "cloud", "server")
JIRA_APIS = ("auto", "3", "2")
CONFLUENCE_APIS = ("auto", "v2", "v1")
AUTHS = ("auto", "basic", "bearer")
SETTING_KEYS = ("deployment", "jira_api", "confluence_api", "confluence_base_url", "auth")


class AtlassianError(Exception):
    def __init__(self, message, code=3):
        super().__init__(message)
        self.code = code


class HttpFailure(AtlassianError):
    """An HTTP error answer: status, the start of the body and whether the route itself is missing."""

    def __init__(self, status, body, method, url):
        self.status, self.body, self.method, self.url = status, body or "", method, url
        super().__init__(f"HTTP {status} on {method} {url}", 3)

    @property
    def route_gone(self):
        return route_gone(self.status, self.body)


# --------------------------------------------------------------------------- hosts and settings

def host_of(url):
    return (urllib.parse.urlparse(str(url or "").strip()).hostname or "").lower()


def is_cloud_host(url):
    return bool(CLOUD_HOST_RE.search(host_of(url)))


def normalize_base_url(value):
    """The base URL of a site as the clients use it: scheme + host, plus the context path of a self-hosted site
    (`https://jira.acme.com/jira`). A Cloud site is always only its host; a URL copied from a page of the site loses
    the page part (`/browse/...`, `/display/...`, `/wiki/spaces/...`)."""
    v = str(value or "").strip().rstrip("/")
    if not v:
        return ""
    if not re.search(r"[./:]", v):
        v = f"{v}.atlassian.net"
    if not re.match(r"^https?://", v, re.I):
        v = f"https://{v}"
    parts = urllib.parse.urlsplit(v)
    root = f"{parts.scheme.lower()}://{parts.netloc}"
    if is_cloud_host(v):
        return root
    path = UI_SUFFIX_RE.sub("", parts.path or "").rstrip("/")
    return root + path


def _choice(value, options, default="auto"):
    s = str(value if value is not None else "").strip().lower()
    if s in ("data center", "datacenter", "data-center", "dc", "server/dc"):
        s = "server"
    s = s.lstrip("v") if options is JIRA_APIS else s
    if options is CONFLUENCE_APIS and s in ("1", "2"):
        s = "v" + s
    return s if s in options else default


def settings_of(block=None):
    """The compatibility settings of a company, from its `jira` block (raw or normalized by jarvis_company): every
    field optional, "auto" when absent, null or unknown. Idempotent: normalized settings come back the same."""
    b = block if isinstance(block, dict) else {}
    return {
        "deployment": _choice(b.get("deployment"), DEPLOYMENTS),
        "jira_api": _choice(b.get("jira_api"), JIRA_APIS),
        "confluence_api": _choice(b.get("confluence_api"), CONFLUENCE_APIS),
        "confluence_base_url": normalize_base_url(b.get("confluence_base_url")) if b.get("confluence_base_url") else "",
        "auth": _choice(b.get("auth"), AUTHS),
    }


def default_auth(base_url, settings=None):
    """basic | bearer before any detection: the override, else Basic on Cloud (e-mail + API token) and Bearer (personal
    access token) on a self-hosted site."""
    s = settings_of(settings)
    if s["auth"] != "auto":
        return s["auth"]
    if s["deployment"] == "server":
        return "bearer"
    if s["deployment"] == "cloud" or is_cloud_host(base_url):
        return "basic"
    return "bearer"


def needs_email(base_url, settings=None):
    """True when the credentials of the site need the e-mail (or user name): Basic auth."""
    return default_auth(base_url, settings) == "basic"


def auth_header(kind, user, token):
    if kind == "bearer":
        return f"Bearer {token}"
    return "Basic " + base64.b64encode(f"{user or ''}:{token}".encode("utf-8")).decode("ascii")


# --------------------------------------------------------------------------- HTTP

def route_gone(status, body):
    """True when an error answer says the ROUTE is missing (an API version removed or never present), not the
    resource: 410 always; 404 when the body is not a JSON error of the API (an HTML page, empty, or "null for uri")."""
    if status == 410:
        return True
    if status != 404:
        return False
    text = (body or "").strip()
    if not text:
        return False
    if "null for uri" in text.lower():
        return True
    try:
        data = json.loads(text)
    except ValueError:
        return True  # an HTML page of the server: no REST resource answered
    if isinstance(data, dict):
        if data.get("errorMessages") or data.get("errors") or data.get("message") or data.get("statusCode"):
            return False
        return True
    return False


def send(opener, method, url, headers=None, data=None, timeout=TIMEOUT):
    """The body of the answer (bytes). An error answer -> HttpFailure; no answer -> AtlassianError."""
    req = urllib.request.Request(url, data=data, method=method)
    for name, value in (headers or {}).items():
        req.add_header(name, value)
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")[:600]
        except Exception:
            pass
        finally:
            try:
                e.close()
            except Exception:
                pass
        raise HttpFailure(e.code, body, method, _strip_query(url))
    except (urllib.error.URLError, OSError) as e:
        raise AtlassianError(f"no answer on {method} {_strip_query(url)}: {getattr(e, 'reason', e)}")


def _strip_query(url):
    return str(url).split("?", 1)[0]


def _json(raw):
    try:
        return json.loads(raw.decode("utf-8")) if raw and raw.strip() else None
    except (ValueError, UnicodeDecodeError):
        return None


# --------------------------------------------------------------------------- cache

def cache_path():
    return os.environ.get(CACHE_ENV) or CACHE_FILE


def _cache_load():
    try:
        with open(cache_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _cache_key(kind, base_url):
    return f"{kind}|{normalize_base_url(base_url).lower()}"


SAFE_FIELDS = {"deployment", "api", "search", "version", "base", "attach", "auth", "at", "source"}


def cache_get(kind, base_url, now=None):
    entry = (_cache_load().get("entries") or {}).get(_cache_key(kind, base_url))
    if not isinstance(entry, dict):
        return None
    if (now or time.time()) - float(entry.get("at") or 0) > CACHE_TTL:
        return None
    return entry


def cache_put(kind, base_url, caps, now=None):
    """Writes the detected capabilities (only the fields of SAFE_FIELDS - never a secret). Best effort: a cache that
    cannot be written is not an error."""
    entry = {k: v for k, v in caps.items() if k in SAFE_FIELDS}
    entry["at"] = int(now or time.time())
    data = _cache_load()
    data.setdefault("entries", {})[_cache_key(kind, base_url)] = entry
    data["version"] = 1
    path = cache_path()
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".atlassian-", dir=os.path.dirname(path) or ".")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        os.replace(tmp, path)
    except OSError:
        pass


def cache_drop(kind, base_url):
    data = _cache_load()
    if (data.get("entries") or {}).pop(_cache_key(kind, base_url), None) is not None:
        cache_put_all(data)


def cache_put_all(data):
    path = cache_path()
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
    except OSError:
        pass


# --------------------------------------------------------------------------- Jira capabilities

def probe_jira(base_url, user=None, token=None, opener=None, auth=None):
    """{deployment, version} from /rest/api/2/serverInfo: anonymous first, with the credentials when the site asks."""
    url = normalize_base_url(base_url) + "/rest/api/2/serverInfo"
    attempts = [{}]
    if token:
        attempts.append({"Authorization": auth_header(auth or default_auth(base_url), user, token)})
    last = None
    for extra in attempts:
        try:
            info = _json(send(opener, "GET", url, dict({"Accept": "application/json"}, **extra))) or {}
        except HttpFailure as e:
            last = e
            if e.status in (401, 403):
                continue
            raise AtlassianError(f"could not detect the Jira of {normalize_base_url(base_url)} (serverInfo answered "
                                 f"HTTP {e.status})")
        kind = str(info.get("deploymentType") or "").strip().lower()
        if not kind:
            raise AtlassianError(f"could not detect the Jira of {normalize_base_url(base_url)} (serverInfo without "
                                 f"deploymentType: is it a Jira site?)")
        return {"deployment": "cloud" if kind == "cloud" else "server",
                "version": [int(n) for n in info.get("versionNumbers") or [] if str(n).isdigit()]}
    raise AtlassianError(f"could not detect the Jira of {normalize_base_url(base_url)} (serverInfo answered HTTP "
                         f"{getattr(last, 'status', '?')})")


def jira_caps(base_url, settings=None, user=None, token=None, opener=None, refresh=False, cache=True):
    """The capabilities of a Jira site: {deployment, api, search, auth, version, source}.

    Cloud host with no override and no refresh: decided without the network (api 3, search jql, Basic) - the
    behavior of every configuration written before this module. refresh=True ignores the cache and detects."""
    s = settings_of(settings)
    base = normalize_base_url(base_url)
    detected, source = None, None
    if s["deployment"] != "auto":
        detected, source = {"deployment": s["deployment"]}, "override"
        cached = cache_get("jira", base) if cache and not refresh else None
        if cached and cached.get("deployment") == s["deployment"]:
            detected = dict(cached)  # keeps what was learned on this deployment (a search route, an auth kind)
    elif not refresh and is_cloud_host(base):
        detected, source = {"deployment": "cloud"}, "host"
        cached = cache_get("jira", base) if cache else None
        if cached and cached.get("deployment") == "cloud":
            detected = dict(cached)  # keeps what was learned (a search route that fell back)
    elif not refresh and cache:
        cached = cache_get("jira", base)
        if cached:
            detected, source = dict(cached), "cache"
    if detected is None:
        detected = probe_jira(base, user, token, opener, auth=s["auth"] if s["auth"] != "auto" else None)
        source = "probe"
        detected["search"] = "jql" if detected["deployment"] == "cloud" else "legacy"
        if cache:
            cache_put("jira", base, dict(detected, source="probe"))
    cloud = detected["deployment"] == "cloud"
    api = s["jira_api"] if s["jira_api"] != "auto" else (detected.get("api") or ("3" if cloud else "2"))
    search = detected.get("search") or ("jql" if cloud and api == "3" else "legacy")
    if not cloud or api != "3":
        search = "legacy"
    auth = s["auth"] if s["auth"] != "auto" else (detected.get("auth") or ("basic" if cloud else "bearer"))
    return {"deployment": detected["deployment"], "api": str(api), "search": search, "auth": auth,
            "version": detected.get("version") or [], "source": source}


def remember_jira(base_url, **learned):
    """Records what a client learned by falling back (a search route, an auth kind) for the next runs."""
    base = normalize_base_url(base_url)
    entry = dict(cache_get("jira", base) or {"deployment": "cloud" if is_cloud_host(base) else "server"})
    entry.update({k: v for k, v in learned.items() if k in SAFE_FIELDS})
    cache_put("jira", base, entry)


# --------------------------------------------------------------------------- Confluence capabilities

def site_of(base_url):
    """The Atlassian Cloud site of a URL: no trailing slash, no /wiki."""
    site = (base_url or "").strip().rstrip("/")
    return site[:-5] if site.endswith("/wiki") else site


def _confluence_candidates(jira_base_url, s):
    if s["confluence_base_url"]:
        given = s["confluence_base_url"]
        return [given] + ([given + "/wiki"] if is_cloud_host(given) and not given.endswith("/wiki") else [])
    base = normalize_base_url(jira_base_url)
    if is_cloud_host(base):
        return [base + "/wiki"]
    return [base + c for c in CONFLUENCE_CONTEXTS]


def probe_confluence(jira_base_url, settings=None, user=None, token=None, opener=None):
    """{deployment, api, base} by asking the site: the v2 first, then the v1 under each candidate context path."""
    s = settings_of(settings)
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = auth_header(default_auth(s["confluence_base_url"] or jira_base_url, s), user, token)
    errors = []
    for base in _confluence_candidates(jira_base_url, s):
        base = base.rstrip("/")
        cloud = s["deployment"] == "cloud" or (s["deployment"] == "auto" and is_cloud_host(base))
        routes = []
        if s["confluence_api"] in ("auto", "v2"):
            routes.append(("v2", base + "/api/v2/spaces?limit=1"))
        if s["confluence_api"] in ("auto", "v1"):
            routes.append(("v1", base + "/rest/api/space?limit=1"))
        for api, url in routes:
            try:
                data = _json(send(opener, "GET", url, headers))
            except HttpFailure as e:
                errors.append(f"{api} {_strip_query(url)}: HTTP {e.status}")
                if e.status in (401, 403):
                    raise AtlassianError(f"Confluence refused the credentials of the company on {_strip_query(url)} "
                                         f"(HTTP {e.status})")
                continue
            except AtlassianError as e:
                errors.append(str(e))
                break
            if isinstance(data, dict) and "results" in data:
                return {"deployment": "cloud" if cloud else "server", "api": api, "base": base}
            errors.append(f"{api} {_strip_query(url)}: not a Confluence answer")
    raise AtlassianError("could not detect the Confluence of the company (" + "; ".join(errors[-4:]) + ")"
                         " - set `confluence_base_url` in the company's `jira` block")


def confluence_caps(jira_base_url, settings=None, user=None, token=None, opener=None, refresh=False, cache=True):
    """The capabilities of the company's Confluence: {deployment, api, base, auth, source}.

    Cloud: base <site>/wiki and the v2, assumed without the network (the client falls back to the v1 when a v2 route
    is missing). Self-hosted: the cache, else detection of the base (context path) and of the v1."""
    s = settings_of(settings)
    first = _confluence_candidates(jira_base_url, s)[0].rstrip("/")
    cloud = s["deployment"] == "cloud" or (s["deployment"] == "auto" and is_cloud_host(first))
    detected, source = None, None
    key = s["confluence_base_url"] or normalize_base_url(jira_base_url)
    if not refresh and cache:
        cached = cache_get("confluence", key)
        if cached and cached.get("base"):
            detected, source = dict(cached), "cache"
    if detected is None and cloud and not refresh:
        detected, source = {"deployment": "cloud", "api": "v2", "base": first}, "host"
    if detected is None and not cloud and s["confluence_base_url"] and s["confluence_api"] != "auto" and not refresh:
        detected, source = {"deployment": "server", "api": s["confluence_api"], "base": first}, "override"
    if detected is None:
        detected = probe_confluence(jira_base_url, s, user, token, opener)
        source = "probe"
        if cache:
            cache_put("confluence", key, dict(detected, source="probe"))
    if s["deployment"] != "auto":
        detected["deployment"] = s["deployment"]
    api = s["confluence_api"] if s["confluence_api"] != "auto" else detected.get("api") or "v1"
    if detected["deployment"] != "cloud" and s["confluence_api"] == "auto":
        api = "v1"  # Server / Data Center has only the v1
    auth = s["auth"] if s["auth"] != "auto" else ("basic" if detected["deployment"] == "cloud" else "bearer")
    return {"deployment": detected["deployment"], "api": api, "base": detected["base"].rstrip("/"), "auth": auth,
            "attach": detected.get("attach") or ("post" if detected["deployment"] == "cloud" else "put"),
            "source": source}


def remember_confluence(jira_base_url, settings, caps):
    s = settings_of(settings)
    cache_put("confluence", s["confluence_base_url"] or normalize_base_url(jira_base_url), dict(caps))


def forget(kind, key):
    cache_drop(kind, normalize_base_url(key))


# --------------------------------------------------------------------------- texts: Markdown -> ADF / wiki markup

_FENCE = re.compile(r"^\s*(```+|~~~+)\s*([\w+#.-]*)\s*$")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
_HR = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_INLINE = re.compile(r"(`+)(.+?)\1|\*\*(.+?)\*\*|__(.+?)__|\[([^\]]+)\]\(([^)\s]+)\)")


def _cells(line):
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") else s
    return [c.strip() for c in s.split("|")]


def _adf_inline(text):
    """Text nodes of one line: `code`, **bold** and [links](url) become marks; the rest stays plain text."""
    nodes, pos = [], 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            nodes.append({"type": "text", "text": text[pos:m.start()]})
        if m.group(2) is not None:
            nodes.append({"type": "text", "text": m.group(2).strip(), "marks": [{"type": "code"}]})
        elif m.group(3) is not None or m.group(4) is not None:
            nodes.append({"type": "text", "text": m.group(3) or m.group(4), "marks": [{"type": "strong"}]})
        else:
            nodes.append({"type": "text", "text": m.group(5), "marks": [{"type": "link", "attrs": {"href": m.group(6)}}]})
        pos = m.end()
    if pos < len(text):
        nodes.append({"type": "text", "text": text[pos:]})
    return [n for n in nodes if n.get("text")]


def markdown_to_adf(text):
    """Markdown (headings, lists, code blocks, tables, quotes, rules, paragraphs with line breaks; inline code, bold
    and links) as an ADF document - the description of a v3 card."""
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    content, para, i, n = [], [], 0, len(lines)

    def flush():
        if para:
            nodes = []
            for k, ln in enumerate(para):
                if k:
                    nodes.append({"type": "hardBreak"})
                nodes.extend(_adf_inline(ln))
            content.append({"type": "paragraph", "content": nodes})
            para.clear()

    while i < n:
        ln = lines[i]
        fm = _FENCE.match(ln)
        if fm:
            flush()
            body, i = [], i + 1
            while i < n and not lines[i].strip().startswith(fm.group(1)[:3]):
                body.append(lines[i])
                i += 1
            node = {"type": "codeBlock", "content": [{"type": "text", "text": "\n".join(body)}] if body else []}
            if fm.group(2):
                node["attrs"] = {"language": fm.group(2)}
            content.append(node)
            i += 1
            continue
        if not ln.strip():
            flush()
            i += 1
            continue
        hm = _HEADING.match(ln)
        if hm:
            flush()
            content.append({"type": "heading", "attrs": {"level": len(hm.group(1))}, "content": _adf_inline(hm.group(2))})
            i += 1
            continue
        if _HR.match(ln):
            flush()
            content.append({"type": "rule"})
            i += 1
            continue
        if ln.lstrip().startswith("|") and i + 1 < n and _TABLE_SEP.match(lines[i + 1]):
            flush()
            rows = [("tableHeader", _cells(ln))]
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                rows.append(("tableCell", _cells(lines[i])))
                i += 1
            content.append({"type": "table", "content": [
                {"type": "tableRow", "content": [{"type": kind, "content": [{"type": "paragraph", "content": _adf_inline(c)}]}
                                                 for c in cells]} for kind, cells in rows]})
            continue
        lm = _LIST.match(ln)
        if lm:
            flush()
            ordered = lm.group(2)[0].isdigit()
            items = []
            while i < n:
                m = _LIST.match(lines[i])
                if not m or m.group(2)[0].isdigit() != ordered:
                    break
                items.append({"type": "listItem", "content": [{"type": "paragraph", "content": _adf_inline(m.group(3))}]})
                i += 1
            content.append({"type": "orderedList" if ordered else "bulletList", "content": items})
            continue
        if ln.lstrip().startswith(">"):
            flush()
            quote = []
            while i < n and lines[i].lstrip().startswith(">"):
                quote.append(lines[i].lstrip()[1:].strip())
                i += 1
            content.append({"type": "blockquote", "content": [{"type": "paragraph", "content": _adf_inline(q)} for q in quote if q]})
            continue
        para.append(ln)
        i += 1
    flush()
    return {"type": "doc", "version": 1, "content": content or [{"type": "paragraph", "content": []}]}


def _wiki_inline(text):
    def one(m):
        if m.group(2) is not None:
            return "{{" + m.group(2).strip() + "}}"
        if m.group(3) is not None or m.group(4) is not None:
            return "*" + (m.group(3) or m.group(4)) + "*"
        return f"[{m.group(5)}|{m.group(6)}]"
    return _INLINE.sub(one, text)


def markdown_to_wiki(text):
    """Markdown as Jira wiki markup - the description and comments of a v2 card (Server / Data Center)."""
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    out, i, n = [], 0, len(lines)
    while i < n:
        ln = lines[i]
        fm = _FENCE.match(ln)
        if fm:
            body, i = [], i + 1
            while i < n and not lines[i].strip().startswith(fm.group(1)[:3]):
                body.append(lines[i])
                i += 1
            tag = "{code:" + fm.group(2) + "}" if fm.group(2) else "{noformat}"
            out += [tag] + body + ["{code}" if fm.group(2) else "{noformat}"]
            i += 1
            continue
        hm = _HEADING.match(ln)
        if hm:
            out.append(f"h{len(hm.group(1))}. {_wiki_inline(hm.group(2))}")
        elif _HR.match(ln) and ln.strip():
            out.append("----")
        elif ln.lstrip().startswith("|") and i + 1 < n and _TABLE_SEP.match(lines[i + 1]):
            out.append("||" + "||".join(_wiki_inline(c) for c in _cells(ln)) + "||")
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                out.append("|" + "|".join(_wiki_inline(c) or " " for c in _cells(lines[i])) + "|")
                i += 1
            continue
        elif _LIST.match(ln):
            m = _LIST.match(ln)
            depth = len(m.group(1).replace("\t", "    ")) // 2 + 1
            out.append(("#" if m.group(2)[0].isdigit() else "*") * depth + " " + _wiki_inline(m.group(3)))
        elif ln.lstrip().startswith(">"):
            out.append("bq. " + _wiki_inline(ln.lstrip()[1:].strip()))
        else:
            out.append(_wiki_inline(ln))
        i += 1
    return "\n".join(out).strip("\n")


# --------------------------------------------------------------------------- CLI

def company_context(company_id, config=None):
    """(jira block of the company, token) - ONLY the credentials of that company."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import jarvis_company
    try:
        c = jarvis_company.resolve(company_id, config)
    except jarvis_company.ConfigError as e:
        raise AtlassianError(str(e), 2)
    j = c["jira"]
    if not j["base_url"]:
        raise AtlassianError(f"company '{c['id']}' without an Atlassian site (`jira.base_url`)", 2)
    return j, c.get("_token") or ""


def main(argv=None):
    p = argparse.ArgumentParser(prog="atlassian_compat.py", description="Capabilities of the Atlassian sites of a company.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("caps", help="deployment, API versions and authentication of the company's Jira and Confluence")
    c.add_argument("--company", required=True)
    c.add_argument("--config", default=None, help=argparse.SUPPRESS)
    c.add_argument("--refresh", action="store_true", help="ignore the cache and the host rule: ask the sites")
    c.add_argument("--product", choices=("jira", "confluence", "both"), default="both")
    c.add_argument("--json", action="store_true")
    for name in ("wiki", "adf"):
        s = sub.add_parser(name)
        s.add_argument("file")
    args = p.parse_args(argv)
    try:
        if args.cmd in ("wiki", "adf"):
            with open(args.file, encoding="utf-8-sig") as f:
                text = f.read()
            print(markdown_to_wiki(text) if args.cmd == "wiki" else json.dumps(markdown_to_adf(text), ensure_ascii=False, indent=2))
            return 0
        j, token = company_context(args.company, args.config)
        s = settings_of(j)
        out = {"company": args.company, "site": j["base_url"], "settings": s}
        if args.product in ("jira", "both"):
            out["jira"] = jira_caps(j["base_url"], s, j.get("email"), token, refresh=args.refresh)
        if args.product in ("confluence", "both"):
            try:
                out["confluence"] = confluence_caps(j["base_url"], s, j.get("email"), token, refresh=args.refresh)
            except AtlassianError as e:
                out["confluence"] = {"error": str(e)}
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            print(f"company {args.company} · site {j['base_url']}")
            if "jira" in out:
                jc = out["jira"]
                ver = ".".join(str(v) for v in jc["version"]) or "-"
                print(f"  jira        {jc['deployment']} · REST v{jc['api']} · search {jc['search']} · auth {jc['auth']}"
                      f" · version {ver} · from {jc['source']}")
            if "confluence" in out:
                cc = out["confluence"]
                if "error" in cc:
                    print(f"  confluence  {cc['error']}")
                else:
                    print(f"  confluence  {cc['deployment']} · {cc['api']} · base {cc['base']} · auth {cc['auth']}"
                          f" · attachments {cc['attach']} · from {cc['source']}")
            print(f"  cache       {cache_path()}")
        return 0
    except AtlassianError as e:
        print(f"atlassian_compat: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
