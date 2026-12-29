#!/usr/bin/env python3
"""
open_pr.py - the branch and the pull request of one card in jarvis-sdlc.

  branch <KEY>   before the development: puts the repository on the card's own branch (created from the remote's
                 default branch, or checked out when it already exists). Development never happens on a protected
                 branch, so `push_feature.py` can publish without asking.
  open <KEY>     after the Delivery: opens the pull request of the card's branch with the text of `pull-request.md`
                 (first heading = title, the rest = description). A pull request already open for the branch is
                 updated instead of duplicated. Only from the commit push_feature.py published (push.json). With the
                 CI check on (`companies[].ci.enabled`, the default), it is opened as a draft: ci_status.py marks it
                 ready for review when the checks of that commit are green.
  worktree <KEY> with `sdlc.worktree.enabled`: the card's branch in a worktree of its own, outside the repository
                 (`<dir>/<KEY>`), so several cards run on one machine and the main checkout is never switched.
  worktree-remove <KEY>  after the card is closed: removes its worktree when nothing is uncommitted (the branch stays).

It never merges, never approves and never pushes: the review of the pull request is a person's.

Configuration (`companies[].sdlc`):
  branch      name of the card's branch; `{key}` is the card (null = feature/{key})
  pr.enabled  null/true = opens the pull request; false = skips this step (`result=DISABLED`)
  pr.base     target branch (null = the remote's default branch)
  pr.draft    true = opens as a draft (null = false)
  worktree.enabled  true = one worktree per card (null = the repository itself is put on the card's branch)
  worktree.dir      folder of the worktrees; relative = from the parent of the repository (null = <repository>-worktrees)
  pr.token    token of the forge; without it, the variable JARVIS_GITHUB_TOKEN_<ID> of the company and then the
              GITHUB_TOKEN / GH_TOKEN the runner gives to the repository being built

Forge: GitHub (github.com and GitHub Enterprise), through the REST API. Another forge exits with `result=UNSUPPORTED`.

Usage:
  python3 <jarvis-root>/scripts/open_pr.py branch <KEY> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/open_pr.py open   <KEY> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/open_pr.py worktree <KEY> --company <id> --root <repository>

Exit code: 0 ok (`result=CREATED|EXISTING|MAIN|OPENED|UPDATED|DISABLED|REMOVED|KEPT|NONE`) · 3 cannot proceed (`DIRTY`, `NO_TOKEN`,
`UNSUPPORTED`, `NO_TEXT`, `NOT_PUSHED`, `FAILED`) · 2 configuration.
"""

import argparse
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import github_api  # noqa: E402
from github_api import REMOTE_RE, api_base, parse_remote  # noqa: E402,F401  (kept importable from here)
from push_feature import git, is_protected, pick_remote, remote_default_branch  # noqa: E402

DEFAULT_BRANCH = "feature/{key}"
TIMEOUT = github_api.TIMEOUT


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


# --------------------------------------------------------------------------- #
# One worktree per card (sdlc.worktree.enabled): cards in parallel on one machine
# --------------------------------------------------------------------------- #

def worktree_settings(block):
    """{"enabled": bool, "dir": str | None} of `companies[].sdlc.worktree` (true alone also turns it on)."""
    raw = block.get("worktree")
    if raw is True:
        return {"enabled": True, "dir": None}
    raw = raw if isinstance(raw, dict) else {}
    folder = str(raw.get("dir") or "").strip() or None
    return {"enabled": raw.get("enabled") is True, "dir": folder}


def worktree_on(block):
    return worktree_settings(block)["enabled"]


def _main_checkout(root):
    import jarvis_paths as jp
    return jp.repo_root(root) or os.path.abspath(root)


def _real(path):
    """The path as the file system names it: realpath also expands a Windows short name (C:\\Users\\RUNNER~1), which
    git never prints - abspath alone would see two names of one folder as two folders."""
    return os.path.normcase(os.path.normpath(os.path.realpath(path)))


def _same(a, b):
    return _real(a) == _real(b)


def _inside(path, folder):
    path, folder = _real(path), _real(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def worktree_path(root, block, key):
    """Folder of the card's worktree: <dir>/<key>, where dir defaults to `<parent of the repository>/<repository>-worktrees`.
    A relative `dir` is taken from the parent of the repository. Never inside the repository: the main checkout would
    see every card's tree as untracked files."""
    main = _main_checkout(root)
    parent, name = os.path.dirname(main), os.path.basename(os.path.normpath(main))
    folder = worktree_settings(block)["dir"] or f"{name}-worktrees"
    folder = os.path.abspath(os.path.join(parent, os.path.expanduser(folder)))
    if _inside(folder, main):
        raise PrError("FAILED", f"sdlc.worktree.dir ({folder}) is inside the repository: put the worktrees outside it")
    slug = re.sub(r"[^\w.-]", "-", str(key)).strip("-") or "card"
    return os.path.join(folder, slug)


def _worktrees(main):
    """{path: branch} of the worktrees of the repository (`git worktree list --porcelain`)."""
    rc, out, _ = git(main, "worktree", "list", "--porcelain")
    found, path = {}, None
    for line in (out.splitlines() if rc == 0 else []):
        if line.startswith("worktree "):
            path = line[len("worktree "):].strip()
            found[path] = None
        elif line.startswith("branch ") and path:
            found[path] = line[len("branch "):].strip().replace("refs/heads/", "", 1)
    return found


def ensure_worktree(root, block, key):
    """Puts the card's branch in a worktree of its own. Returns (CREATED | EXISTING | MAIN, path, branch).

    MAIN: the branch is already checked out in the main checkout (a run before the worktrees were turned on); the card
    goes on there instead of failing - git refuses one branch in two trees. The main checkout's own state is never
    touched, so it does not need to be clean."""
    name = branch_name(block, key)
    main = _main_checkout(root)
    path = worktree_path(main, block, key)
    trees = _worktrees(main)
    for tree, branch in trees.items():
        if branch != name:
            continue
        if _same(tree, path):
            return "EXISTING", path, name
        if _same(tree, main):
            return "MAIN", main, name
        raise PrError("FAILED", f"the branch '{name}' is checked out in another worktree ({tree}): remove it or set "
                                f"sdlc.worktree.dir to that folder's parent")
    if os.path.exists(path) and os.listdir(path):
        raise PrError("FAILED", f"{path} exists and is not the worktree of '{name}': move it away")
    git(main, "worktree", "prune")
    head = git(main, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(main, head, None)
    if remote:
        git(main, "fetch", "--quiet", remote, timeout=120)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if git(main, "rev-parse", "--verify", "--quiet", "refs/heads/" + name)[0] == 0:
        rc, _, err = git(main, "worktree", "add", path, name, timeout=300)
        result = "EXISTING"
    elif remote and git(main, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{name}")[0] == 0:
        rc, _, err = git(main, "worktree", "add", "--track", "-b", name, path, f"{remote}/{name}", timeout=300)
        result = "EXISTING"
    else:
        base = remote_default_branch(main, remote) if remote else None
        rc, _, err = git(main, "worktree", "add", "--no-track", "-b", name, path, f"{remote}/{base}" if base else "HEAD",
                         timeout=300)
        result = "CREATED"
    if rc != 0:
        raise PrError("FAILED", f"could not create the worktree of '{name}' in {path}: {err}")
    return result, path, name


def remove_worktree(root, block, key):
    """After the card is closed: removes its worktree when it has nothing uncommitted (the branch stays).
    Returns REMOVED, KEPT (uncommitted changes - a person looks) or NONE."""
    main = _main_checkout(root)
    path = worktree_path(main, block, key)
    if not any(_same(tree, path) for tree in _worktrees(main)):
        return "NONE"
    if git(path, "status", "--porcelain")[1]:
        return "KEPT"
    rc, _, err = git(main, "worktree", "remove", path, timeout=120)
    if rc != 0:
        raise PrError("FAILED", f"could not remove the worktree {path}: {err}")
    git(main, "worktree", "prune")
    return "REMOVED"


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
        self._open = opener

    def request(self, method, path, body=None):
        try:
            return github_api.request(self.base, self._token, method, f"/repos/{self.owner}/{self.repo}{path}", body, self._open)
        except github_api.GitHubApiError as e:
            raise PrError("FAILED", f"the forge {e}".replace(f"/repos/{self.owner}/{self.repo}", "", 1))

    def open_or_update(self, head, base, title, body, draft=False, details=None):
        """(OPENED | UPDATED, url). One pull request per branch: an open one is updated. `details`, when given, is filled
        with what the CI check needs: number, head_sha, node_id, draft."""
        query = urllib.parse.urlencode({"head": f"{self.owner}:{head}", "state": "open"})
        existing = self.request("GET", f"/pulls?{query}") or []
        if existing:
            number = existing[0]["number"]
            updated = self.request("PATCH", f"/pulls/{number}", {"title": title, "body": body}) or existing[0]
            _details(details, updated, existing[0])
            return "UPDATED", updated.get("html_url") or existing[0].get("html_url")
        created = self.request("POST", "/pulls", {"title": title, "head": head, "base": base, "body": body, "draft": bool(draft)})
        _details(details, created or {}, {})
        return "OPENED", (created or {}).get("html_url")


def _details(target, pr, fallback):
    if target is None:
        return
    pick = lambda key: pr.get(key) if pr.get(key) is not None else fallback.get(key)  # noqa: E731
    head = pick("head") if isinstance(pick("head"), dict) else {}
    target.update(number=pick("number"), head_sha=head.get("sha"), node_id=pick("node_id"), draft=pick("draft"),
                  url=pick("html_url"))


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


def open_pr(root, block, company_id, key, text, opener=None, env=None, pushed=None, draft=None, details=None):
    """Opens (or updates) the pull request of the card's branch. Returns (result, url).

    pushed: the push.json of the feature (push_feature.py) - the pull request is only opened from the commit that was
    validated and published: HEAD must still be that commit, and the pull request's head must be it too.
    draft: True/False overrides `sdlc.pr.draft` (the CI check opens it as a draft and marks it ready when the checks
    are green). details: filled with number, head_sha, node_id, draft and url."""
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
    local = git(root, "rev-parse", "HEAD")[1]
    if pushed and pushed.get("sha") and pushed["sha"] != local:
        raise PrError("NOT_PUSHED", f"HEAD ({local[:12]}) is not the commit that was validated and published "
                                    f"({pushed['sha'][:12]}): run the Validation and the push again")
    token = token_for(block, company_id, env)
    if not token:
        raise PrError("NO_TOKEN", "no token to open the pull request (sdlc.pr.token, JARVIS_GITHUB_TOKEN_<ID> or GITHUB_TOKEN)")
    info = {} if details is None else details
    as_draft = pr.get("draft") is True if draft is None else bool(draft)
    result = GitHub(host, owner, repo, token, opener).open_or_update(head, base, title, body, as_draft, info)
    if pushed and info.get("head_sha") and info["head_sha"] != pushed.get("sha"):
        raise PrError("FAILED", f"the pull request's head is {info['head_sha'][:12]}, not the validated commit "
                                f"{pushed['sha'][:12]}: someone moved the branch - a person decides")
    return result


def main(argv=None):
    import card_ready
    import jarvis_company
    import jarvis_paths as jp
    p = argparse.ArgumentParser(prog="open_pr.py", description="Branch and pull request of one card in jarvis-sdlc.")
    p.add_argument("action", choices=("branch", "open", "worktree", "worktree-remove"))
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
        if args.action == "worktree":
            result, path, name = ensure_worktree(root, block, args.key)
            print(f"result={result} branch={name} path={path}")
            return 0
        if args.action == "worktree-remove":
            print(f"result={remove_worktree(root, block, args.key)}")
            return 0
        path = jp.from_args(args, "open_pr").doc(args.key, "pull-request")
        text = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
        import push_feature
        paths = jp.from_args(args, "open_pr")
        pushed = push_feature.read_push(paths.task(args.key))
        # with the CI check on, the pull request is born a draft: its checks run, and it is marked ready for review only
        # when they are green (ci_status.py ready) - a person never gets a pull request whose CI is red
        import ci_status
        ci_on = ci_status.settings(card_ready.company_block(cfg, company["id"], "ci"))["enabled"]
        details = {}
        result, url = open_pr(root, block, company["id"], args.key, text, pushed=pushed,
                              draft=True if ci_on and ci_status.github_remote(root) else None, details=details)
        extra = "".join(f" {k}={details[k]}" for k in ("number", "head_sha", "draft") if details.get(k) is not None)
        print(f"result={result}" + (f" url={url}" if url else "") + extra)
        return 0
    except PrError as e:
        print(f"open_pr: {e}", file=sys.stderr)
        print(f"result={e.result}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
