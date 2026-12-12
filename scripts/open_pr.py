#!/usr/bin/env python3
"""
open_pr.py - the branch and the pull request of one card in jarvis-sdlc.

  branch <KEY>   before the development: puts the repository on the card's own branch (created from the remote's
                 default branch, or checked out when it already exists). Development never happens on a protected
                 branch, so `push_feature.py` can publish without asking.
  open <KEY>     after the Delivery: opens the pull request of the card's branch with the text of `pull-request.md`
                 (first heading = title, the rest = description). A pull request already open for the branch is
                 updated instead of duplicated.

It never merges, never approves and never pushes: the review of the pull request is a person's.

Configuration (`companies[].sdlc`):
  branch      name of the card's branch; `{key}` is the card (null = feature/{key})
  pr.enabled  null/true = opens the pull request; false = skips this step (`result=DISABLED`)
  pr.base     target branch (null = the remote's default branch)
  pr.draft    true = opens as a draft (null = false)
  pr.token    token of the forge; without it, the variable JARVIS_GITHUB_TOKEN_<ID> of the company and then the
              GITHUB_TOKEN / GH_TOKEN the runner gives to the repository being built

Forge: GitHub (github.com and GitHub Enterprise), through the REST API. Another forge exits with `result=UNSUPPORTED`.

Usage:
  python3 <jarvis-root>/scripts/open_pr.py branch <KEY> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/open_pr.py open   <KEY> --company <id> --root <repository>

Exit code: 0 ok (`result=CREATED|EXISTING|OPENED|UPDATED|DISABLED`) · 3 cannot proceed (`DIRTY`, `NO_TOKEN`,
`UNSUPPORTED`, `NO_TEXT`, `NOT_PUSHED`, `FAILED`) · 2 configuration.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from push_feature import git, is_protected, pick_remote, remote_default_branch  # noqa: E402

DEFAULT_BRANCH = "feature/{key}"
TIMEOUT = 30
REMOTE_RE = re.compile(r"^(?:https?://(?:[^@/]+@)?|ssh://git@|git@)(?P<host>[^/:]+)[/:](?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$")


class PrError(Exception):
    def __init__(self, result, message):
        super().__init__(message)
        self.result = result


def branch_name(block, key):
    pattern = str(block.get("branch") or "").strip() or DEFAULT_BRANCH
    name = pattern.replace("{key}", key)
    if "{key}" not in pattern:
        raise PrError("FAILED", f"sdlc.branch = '{pattern}' has no {{key}}: every card needs its own branch")
    if git(".", "check-ref-format", "--branch", name)[0] != 0:
        raise PrError("FAILED", f"'{name}' is not a valid branch name (sdlc.branch)")
    return name


def ensure_branch(root, block, key):
    """Puts the repository on the card's branch. Returns (CREATED | EXISTING, branch)."""
    name = branch_name(block, key)
    current = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    if current == name:
        return "EXISTING", name
    if git(root, "status", "--porcelain")[1]:
        raise PrError("DIRTY", f"the repository has uncommitted changes on '{current}': the card's branch is not created over them")
    remote, _ = pick_remote(root, current, None)
    if remote:
        git(root, "fetch", "--quiet", remote, timeout=120)
    if git(root, "rev-parse", "--verify", "--quiet", "refs/heads/" + name)[0] == 0:
        rc, _, err = git(root, "checkout", "--quiet", name)
    elif remote and git(root, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{name}")[0] == 0:
        rc, _, err = git(root, "checkout", "--quiet", "-b", name, "--track", f"{remote}/{name}")
    else:
        base = remote_default_branch(root, remote) if remote else None
        start = f"{remote}/{base}" if base else "HEAD"
        rc, _, err = git(root, "checkout", "--quiet", "-b", name, "--no-track", start)
        if rc == 0:
            return "CREATED", name
    if rc != 0:
        raise PrError("FAILED", f"could not switch to '{name}': {err}")
    return "EXISTING", name


def parse_remote(url):
    """(host, owner, repo) of a git remote URL; None when it is not in a known form."""
    m = REMOTE_RE.match(str(url or "").strip())
    return (m.group("host").lower(), m.group("owner"), m.group("repo")) if m else None


def api_base(host):
    return "https://api.github.com" if host == "github.com" else f"https://{host}/api/v3"


def split_text(text):
    """(title, body) of pull-request.md: the first heading is the title, the rest the description."""
    lines = text.replace("\r\n", "\n").split("\n")
    for i, line in enumerate(lines):
        if line.strip():
            if line.lstrip().startswith("#"):
                return line.lstrip("# \t").strip(), "\n".join(lines[i + 1:]).strip()
            break
    return "", text.strip()


def token_for(block, company_id, env=None):
    env = os.environ if env is None else env
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    own = "JARVIS_GITHUB_TOKEN_" + re.sub(r"[^A-Z0-9]", "_", str(company_id).upper())
    for value in (pr.get("token"), env.get(own), env.get("GITHUB_TOKEN"), env.get("GH_TOKEN")):
        if str(value or "").strip():
            return str(value).strip()
    return ""


class GitHub:
    def __init__(self, host, owner, repo, token, opener=None):
        self.base, self.owner, self.repo, self._token = api_base(host), owner, repo, token
        self._open = opener or urllib.request.urlopen

    def request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{self.base}/repos/{self.owner}/{self.repo}{path}", data=data, method=method)
        req.add_header("Authorization", "Bearer " + self._token)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with self._open(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                detail = ""
            finally:
                e.close()
            raise PrError("FAILED", f"the forge answered {e.code} on {method} {path}: {detail}".rstrip(": "))
        except (urllib.error.URLError, OSError) as e:
            raise PrError("FAILED", f"the forge did not answer on {method} {path}: {e}")
        return json.loads(raw.decode("utf-8")) if raw else None

    def open_or_update(self, head, base, title, body, draft=False):
        """(OPENED | UPDATED, url). One pull request per branch: an open one is updated."""
        query = urllib.parse.urlencode({"head": f"{self.owner}:{head}", "state": "open"})
        existing = self.request("GET", f"/pulls?{query}") or []
        if existing:
            number = existing[0]["number"]
            updated = self.request("PATCH", f"/pulls/{number}", {"title": title, "body": body}) or existing[0]
            return "UPDATED", updated.get("html_url") or existing[0].get("html_url")
        created = self.request("POST", "/pulls", {"title": title, "head": head, "base": base, "body": body, "draft": bool(draft)})
        return "OPENED", (created or {}).get("html_url")


def comment(root, block, company_id, text, opener=None, env=None):
    """Comments on the open pull request of the current branch. Returns COMMENTED, NO_PR or DISABLED."""
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    if pr.get("enabled") is False:
        return "DISABLED"
    head = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, head, None)
    parsed = parse_remote(git(root, "remote", "get-url", remote)[1]) if remote else None
    if not parsed:
        raise PrError("UNSUPPORTED", "the repository has no remote in a form this script knows")
    token = token_for(block, company_id, env)
    if not token:
        raise PrError("NO_TOKEN", "no token to comment on the pull request (sdlc.pr.token, JARVIS_GITHUB_TOKEN_<ID> or GITHUB_TOKEN)")
    hub = GitHub(parsed[0], parsed[1], parsed[2], token, opener)
    query = urllib.parse.urlencode({"head": f"{parsed[1]}:{head}", "state": "open"})
    existing = hub.request("GET", f"/pulls?{query}") or []
    if not existing:
        return "NO_PR"
    hub.request("POST", f"/issues/{existing[0]['number']}/comments", {"body": text})
    return "COMMENTED"


def open_pr(root, block, company_id, key, text, opener=None, env=None):
    """Opens (or updates) the pull request of the card's branch. Returns (result, url)."""
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    if pr.get("enabled") is False:
        return "DISABLED", None
    title, body = split_text(text or "")
    if not title or not body:
        raise PrError("NO_TEXT", "pull-request.md has no title (first heading) or no description: the Delivery did not generate it")
    head = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, head, None)
    if not remote:
        raise PrError("UNSUPPORTED", "the repository has no remote to open a pull request on")
    default = remote_default_branch(root, remote)
    base = str(pr.get("base") or "").strip() or default
    if not base:
        raise PrError("FAILED", "could not tell the target branch: fill in sdlc.pr.base")
    if head == base or is_protected(head, default):
        raise PrError("FAILED", f"the repository is on '{head}', not on the card's branch: there is nothing to open a pull request from")
    if git(root, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{head}")[0] != 0 or \
            git(root, "rev-list", "--count", f"{remote}/{head}..HEAD")[1] not in ("0", ""):
        raise PrError("NOT_PUSHED", f"'{head}' has commits that are not on {remote}: the push comes before the pull request")
    parsed = parse_remote(git(root, "remote", "get-url", remote)[1])
    if not parsed:
        raise PrError("UNSUPPORTED", "the remote's address is not in a form this script knows")
    host, owner, repo = parsed
    if "github" not in host and not opener:
        raise PrError("UNSUPPORTED", f"the forge of {host} is not supported (GitHub only)")
    token = token_for(block, company_id, env)
    if not token:
        raise PrError("NO_TOKEN", "no token to open the pull request (sdlc.pr.token, JARVIS_GITHUB_TOKEN_<ID> or GITHUB_TOKEN)")
    return GitHub(host, owner, repo, token, opener).open_or_update(head, base, title, body, pr.get("draft") is True)


def main(argv=None):
    import card_ready
    import jarvis_company
    import jarvis_paths as jp
    p = argparse.ArgumentParser(prog="open_pr.py", description="Branch and pull request of one card in jarvis-sdlc.")
    p.add_argument("action", choices=("branch", "open"))
    p.add_argument("key")
    jp.add_arguments(p)
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if not args.company:
        print("open_pr: --company is required", file=sys.stderr)
        return 2
    if args.config:
        os.environ[jarvis_company.ENV_CONFIG] = os.path.abspath(args.config)
    try:
        _, cfg, _ = jarvis_company.load(args.config)
        company = jarvis_company.resolve(args.company, args.config)
    except jarvis_company.ConfigError as e:
        print(f"open_pr: {e}", file=sys.stderr)
        return 2
    block = card_ready.sdlc_block(cfg, company["id"])
    root = os.path.abspath(args.root)
    try:
        if args.action == "branch":
            result, name = ensure_branch(root, block, args.key)
            print(f"result={result} branch={name}")
            return 0
        path = jp.from_args(args, "open_pr").doc(args.key, "pull-request")
        text = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
        result, url = open_pr(root, block, company["id"], args.key, text)
        print(f"result={result}" + (f" url={url}" if url else ""))
        return 0
    except PrError as e:
        print(f"open_pr: {e}", file=sys.stderr)
        print(f"result={e.result}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
