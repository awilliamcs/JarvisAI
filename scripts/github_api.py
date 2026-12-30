#!/usr/bin/env python3
"""
github_api.py - the GitHub REST requests shared by the scripts of Jarvis IA (standard library only).

`open_pr.py` (the pull request of a card), `ci_status.py` and `github_issues_client.py` (the card itself, when the
company plans in GitHub Issues) call the same API in the same way: one place for the address of the API (github.com or
GitHub Enterprise), the headers, the parsing of a git remote and the reading of an error.

The token travels only over https and only to the host it was sent to: an address that is not https is refused before
any request, and a redirect to another host or to http is refused instead of followed (urllib would carry the
Authorization header along). Every error message goes through `redact()`, so a token pasted in a reference or echoed
back by a server never reaches a log, a prompt or a card.

Not a command: imported by the scripts.
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 30
API_VERSION = "2022-11-28"
REMOTE_RE = re.compile(r"^(?:https?://(?:[^@/]+@)?|ssh://git@|git@)(?P<host>[^/:]+)[/:](?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$")
# What is masked in a message: the user:password@ of a URL, the value of a sensitive query parameter, a GitHub token.
USERINFO_RE = re.compile(r"(?P<scheme>[a-z][a-z0-9+.-]*://)[^/@\s]+@", re.I)
SECRET_PARAM_RE = re.compile(r"(?P<name>[?&](?:access_token|token|key|api_key|apikey|sig|signature|code|password|secret|client_secret)=)[^&#\s]*", re.I)
TOKEN_RE = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,})")
MASK = "***"


class GitHubApiError(Exception):
    """A refused or unanswered request. `status` is the HTTP status (None = no answer); `detail` the start of the body;
    `rate_limited` = GitHub refused it because the rate limit was reached."""

    def __init__(self, message, status=None, detail="", rate_limited=False):
        super().__init__(redact(message))
        self.status, self.detail, self.rate_limited = status, redact(detail), rate_limited


def redact(text):
    """The text with the credentials of URLs, the sensitive query parameters and GitHub tokens masked."""
    s = USERINFO_RE.sub(lambda m: m.group("scheme") + MASK + "@", str(text or ""))
    s = SECRET_PARAM_RE.sub(lambda m: m.group("name") + MASK, s)
    return TOKEN_RE.sub(MASK, s)


def require_https(url):
    """Raises GitHubApiError when the address is not https (the token would travel in clear text)."""
    if urllib.parse.urlsplit(str(url or "").strip()).scheme.lower() != "https":
        raise GitHubApiError(f"refused: the address of the GitHub API must be https (got '{url}')")


class RedirectRefused(urllib.error.URLError):
    pass


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to the same host over https; anything else is refused, never followed."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(urllib.parse.urljoin(req.full_url, newurl))
        if new.scheme.lower() != "https" or (new.hostname or "").lower() != (old.hostname or "").lower():
            fp.close()
            raise RedirectRefused(f"GitHub redirected {old.hostname}{old.path} to {new.scheme}://{new.hostname}: a "
                                  "redirect to another host or to http is not followed (the token would go along)")
        return super().redirect_request(req, fp, code, msg, headers, urllib.parse.urlunsplit(new))


_OPENER = urllib.request.build_opener(_SameHostRedirect())


def parse_remote(url):
    """(host, owner, repo) of a git remote URL; None when it is not in a known form."""
    m = REMOTE_RE.match(str(url or "").strip())
    return (m.group("host").lower(), m.group("owner"), m.group("repo")) if m else None


def api_base(host):
    """Address of the REST API of a GitHub host: api.github.com, or <host>/api/v3 for GitHub Enterprise Server."""
    return "https://api.github.com" if host == "github.com" else f"https://{host}/api/v3"


def _rate_limited(status, headers, detail):
    if status not in (403, 429):
        return False
    remaining = str((headers or {}).get("X-RateLimit-Remaining") or (headers or {}).get("x-ratelimit-remaining") or "").strip()
    return remaining == "0" or status == 429 or "rate limit" in (detail or "").lower()


def request(base, token, method, path, body=None, opener=None, timeout=TIMEOUT):
    """JSON answer of one request to `<base><path>` (None for an empty body). Raises GitHubApiError."""
    require_https(base)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", API_VERSION)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with (opener or _OPENER.open)(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        finally:
            e.close()
        raise GitHubApiError(f"answered {e.code} on {method} {path}: {detail}".rstrip(": "), e.code, detail,
                             _rate_limited(e.code, getattr(e, "headers", None), detail))
    except RedirectRefused as e:
        raise GitHubApiError(f"refused on {method} {path}: {e.reason}")
    except (urllib.error.URLError, OSError) as e:
        raise GitHubApiError(f"did not answer on {method} {path}: {e}")
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError:
        raise GitHubApiError(f"unexpected answer on {method} {path}")


def graphql_url(host):
    """Address of the GraphQL API of a GitHub host (some operations - marking a pull request ready - exist only there)."""
    return "https://api.github.com/graphql" if host == "github.com" else f"https://{host}/api/graphql"


def graphql_url_for(api_base):
    """GraphQL address next to a REST address: api.github.com -> /graphql; <host>/api/v3 (Enterprise) -> <host>/api/graphql."""
    base = str(api_base or "").strip().rstrip("/")
    if base.lower().endswith("/api/v3"):
        return base[:-len("/v3")] + "/graphql"
    return base + "/graphql"


def graphql(host, token, query, variables=None, opener=None, timeout=TIMEOUT, url=None):
    """`data` of one GraphQL request. Raises GitHubApiError, also when GitHub answers with `errors` (their `type`s, such
    as INSUFFICIENT_SCOPES or NOT_FOUND, go in `detail`). `url` overrides the address derived from `host`."""
    url = url or graphql_url(host)
    answer = request(url, token, "POST", "", {"query": query, "variables": variables or {}}, opener, timeout) or {}
    if answer.get("errors"):
        detail = "; ".join(" ".join(filter(None, (str(e.get("type") or ""), str(e.get("message") or e))))
                           for e in answer["errors"] if isinstance(e, dict))[:300]
        raise GitHubApiError(f"answered with errors on GraphQL: {detail}", None, detail)
    return answer.get("data") or {}
