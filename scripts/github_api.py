#!/usr/bin/env python3
"""
github_api.py - the GitHub REST requests shared by the scripts of Jarvis IA (standard library only).

`open_pr.py` (the pull request of a card) and `github_issues_client.py` (the card itself, when the company plans in
GitHub Issues) call the same API in the same way: one place for the address of the API (github.com or GitHub
Enterprise), the headers, the parsing of a git remote and the reading of an error.

Not a command: imported by the scripts.
"""

import json
import re
import urllib.error
import urllib.request

TIMEOUT = 30
API_VERSION = "2022-11-28"
REMOTE_RE = re.compile(r"^(?:https?://(?:[^@/]+@)?|ssh://git@|git@)(?P<host>[^/:]+)[/:](?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$")


class GitHubApiError(Exception):
    """A refused or unanswered request. `status` is the HTTP status (None = no answer); `detail` the start of the body;
    `rate_limited` = GitHub refused it because the rate limit was reached."""

    def __init__(self, message, status=None, detail="", rate_limited=False):
        super().__init__(message)
        self.status, self.detail, self.rate_limited = status, detail, rate_limited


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
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", API_VERSION)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as resp:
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


def graphql(host, token, query, variables=None, opener=None, timeout=TIMEOUT):
    """`data` of one GraphQL request. Raises GitHubApiError, also when GitHub answers with `errors`."""
    url = graphql_url(host)
    answer = request(url, token, "POST", "", {"query": query, "variables": variables or {}}, opener, timeout) or {}
    if answer.get("errors"):
        detail = "; ".join(str(e.get("message") or e) for e in answer["errors"] if isinstance(e, dict))[:300]
        raise GitHubApiError(f"answered with errors on GraphQL: {detail}", None, detail)
    return answer.get("data") or {}
