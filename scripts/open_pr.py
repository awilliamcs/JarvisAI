#!/usr/bin/env python3
"""
open_pr.py - the branch and the pull request of one card in jarvis-sdlc, and the pull request of a jarvis-dev feature.

  branch <KEY>   before the development: puts the repository on the card's own branch (created from the remote's
                 default branch, or checked out when it already exists). Development never happens on a protected
                 branch, so `push_feature.py` can publish without asking.
  open <KEY>     after the Delivery: opens one pull request per target of the card's branch (the targets of the
                 company's pull request agent, else `pr.base` - pr_settings.py) with the text of `pull-request.md`
                 (first heading = title - or the target's title template -, the rest = description), with the target's
                 labels and reviewers. A pull request already open for the branch and target is updated instead of
                 duplicated. A target with `draft: true` stays a draft. Only from the commit push_feature.py published (push.json). With the
                 CI check on (`companies[].ci.enabled`, the default), it is opened as a draft: ci_status.py marks it
                 ready for review when the checks of that commit are green. The pull requests go to
                 <artifacts>/Plan/<KEY>/pull-requests.json (base, url, number, draft), read by the dashboard.
                 --draft opens it as a draft whatever the configuration (jarvis-sdlc, when the run left something open).
                 The decisions the unattended development took by itself (`decisions_log.py --by autonomous`) go at the
                 end of the description, in a section of their own (autonomous_decisions.py), rewritten on every open.
  check <KEY>    whether the flow opens the pull request: `result=ON bases=<targets> [agent=<name>]`, or `result=OFF
                 reason=...` (pr.enabled = false, no remote, a forge other than GitHub). A broken pull request agent
                 exits with AGENT_INVALID. jarvis-dev asks it before the Entrega: ON makes pull-request.md mandatory.
  worktree <KEY> with worktrees on: the card's branch in a worktree of its own, outside the repository
                 (`<dir>/<KEY>`), so several cards run on one machine and the main checkout is never switched. A new
                 worktree gets the company's `worktree.copy` files and runs its `worktree.setup`.
  worktree-remove <KEY>  after the card is closed: removes its worktree when nothing is uncommitted (the branch stays).

It never merges, never approves, never turns on auto-merge and never pushes (git_guard.py R1): the review and the merge
of the pull request are a person's.

Configuration (`companies[].sdlc`):
  branch      name of the card's branch; `{key}` is the card (null = feature/{key})
  pr.enabled  null/true = opens the pull request; false = skips this step (`result=DISABLED`)
  pr.base     target branch (null = the remote's default branch)
  pr.draft    true = opens as a draft (null = false)
  worktree.enabled  true = one worktree per card; false = the repository itself is put on the card's branch; null =
                    the company's `worktree.enabled` (on by default), except under a CI runner (CI / GITHUB_ACTIONS
                    set), whose checkout is already the card's alone
  worktree.dir      folder of the worktrees; relative = from the parent of the repository (null = the company's
                    `worktree.dir`, else <repository>-worktrees)
  pr.token    token of the forge; without it, the variable JARVIS_GITHUB_TOKEN_<ID> of the company and, only on a CI
              runner, the GITHUB_TOKEN / GH_TOKEN the runner gives to the repository being built
  (the company's `pr` block holds the same keys and wins over `sdlc.pr` - pr_settings.py)

Forge: GitHub (github.com and GitHub Enterprise), through the REST API. Another forge exits with `result=UNSUPPORTED`.

Usage:
  python3 <jarvis-root>/scripts/open_pr.py branch <KEY> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/open_pr.py open   <KEY> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/open_pr.py check  <KEY> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/open_pr.py worktree <KEY> --company <id> --root <repository>

Account: before writing on the forge, the repository's owner must be one of `pr.owners` (when set) and the token's login
`pr.account` (when set; without it, the token must be able to push to the repository) - else `result=WRONG_ACCOUNT`.
The token is only the company's (pr_settings.py); GITHUB_TOKEN / GH_TOKEN only on a CI runner.

Exit code: 0 ok (`result=CREATED|EXISTING|MAIN|OPENED|UPDATED|DISABLED|REMOVED|KEPT|NONE|ON|OFF`) · 3 cannot proceed (`DIRTY`, `NO_TOKEN`,
`UNSUPPORTED`, `NO_TEXT`, `NOT_PUSHED`, `WRONG_ACCOUNT`, `AGENT_INVALID`, `FAILED`) · 2 configuration.
"""

import argparse
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import git_guard  # noqa: E402
import github_api  # noqa: E402
import worktree  # noqa: E402
from github_api import REMOTE_RE, api_base, parse_remote  # noqa: E402,F401  (kept importable from here)
from push_feature import git, is_protected, pick_remote, remote_default_branch  # noqa: E402

DEFAULT_BRANCH = "feature/{key}"
TIMEOUT = github_api.TIMEOUT


class PrError(Exception):
    def __init__(self, result, message):
        super().__init__(message)
        self.result = result


def agent_check(block):
    """The company's pull request agent must be usable when it is configured (pr_settings.py): PrError AGENT_INVALID."""
    import pr_settings
    errors = pr_settings.agent_errors(block)
    if errors:
        raise PrError("AGENT_INVALID", "the company's pull request agent cannot be used: " + "; ".join(errors))


def branch_name(block, key):
    agent_check(block)
    pattern = str(block.get("branch") or "").strip() or DEFAULT_BRANCH
    name = pattern.replace("{key}", key)
    if "{key}" not in pattern:
        raise PrError("FAILED", f"sdlc.branch = '{pattern}' has no {{key}}: every card needs its own branch")
    if git(".", "check-ref-format", "--branch", name)[0] != 0:
        raise PrError("FAILED", f"'{name}' is not a valid branch name (sdlc.branch)")
    if git_guard.is_forbidden(name):
        raise PrError("FAILED", git_guard.forbidden_message(name))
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

CI_ENV = ("CI", "GITHUB_ACTIONS", "TF_BUILD", "GITLAB_CI", "BUILDKITE", "JENKINS_URL")


def under_ci(env=None):
    """True on a CI runner: its checkout belongs to one card, a worktree would only cost a second checkout."""
    env = os.environ if env is None else env
    return any(str(env.get(name) or "").strip().lower() not in ("", "0", "false", "no") for name in CI_ENV)


def worktree_settings(block, company=None, env=None):
    """{"enabled", "dir", "copy", "setup"} of the card's worktree. `companies[].sdlc.worktree` decides when it says true or
    false (true alone also turns it on); null inherits the company's `worktree` block (`company`: its raw value, {} when
    missing - on by default), except under a CI runner. Without `company` (not given), null means off."""
    raw = block.get("worktree")
    own = raw if isinstance(raw, dict) else {}
    inherited = worktree.settings(company) if company is not None else {}
    if isinstance(raw, bool):
        enabled = raw
    elif isinstance(own.get("enabled"), bool):
        enabled = own["enabled"]
    else:
        enabled = bool(inherited.get("enabled")) and not under_ci(env)
    folder = str(own.get("dir") or "").strip() or inherited.get("dir")
    return {"enabled": enabled, "dir": folder, "copy": inherited.get("copy") or [], "setup": inherited.get("setup")}


def worktree_on(block, company=None, env=None):
    return worktree_settings(block, company, env)["enabled"]


def _main_checkout(root):
    return worktree.main_checkout(root)


def _real(path):
    return worktree.real(path)


def _same(a, b):
    return worktree.same(a, b)


def _inside(path, folder):
    return worktree.inside(path, folder)


def worktree_path(root, block, key, company=None):
    """Folder of the card's worktree: <dir>/<key>, where dir defaults to `<parent of the repository>/<repository>-worktrees`
    (worktree.path_for)."""
    try:
        return worktree.path_for(root, worktree_settings(block, company)["dir"], key, "sdlc.worktree.dir")
    except worktree.WorktreeError as e:
        raise PrError(e.result, str(e))


def _worktrees(main):
    return worktree.listing(main)


def ensure_worktree(root, block, key, company=None, log=None):
    """Puts the card's branch in a worktree of its own. Returns (CREATED | EXISTING | MAIN, path, branch) (worktree.ensure:
    a new branch starts from the remote's default branch; MAIN = the branch is already in the main checkout). A new
    worktree is prepared with the company's copy/setup; a branch with no commits of its own is brought up to its base
    (worktree.catch_up), so a card planned days before its development starts from a fresh base."""
    log = log or (lambda text: print(text, file=sys.stderr))
    cfg = worktree_settings(block, company)
    try:
        result, path, branch = worktree.ensure(root, key, branch_name(block, key), cfg["dir"],
                                               setting_name="sdlc.worktree.dir")
    except worktree.WorktreeError as e:
        raise PrError(e.result, str(e))
    if result == "CREATED":
        for w in worktree.prepare(path, worktree.main_checkout(root), cfg, log):
            log(f"  WARN  {w}")
    elif result == "EXISTING":
        pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
        base_ref = worktree.base_ref_for(path, str(pr.get("base") or "").strip() or None)
        if base_ref:
            worktree.fetch_base(path, base_ref)
            if worktree.catch_up(path, base_ref) == "UPDATED":
                log(f"  the branch {branch} had no commits of its own: brought up to {base_ref}")
    return result, path, branch


def remove_worktree(root, block, key, company=None):
    """After the card is closed: removes its worktree when it has nothing uncommitted (the branch stays).
    Returns REMOVED, KEPT (uncommitted changes - a person looks) or NONE."""
    try:
        return worktree.remove(root, key, worktree_settings(block, company)["dir"], "sdlc.worktree.dir")
    except worktree.WorktreeError as e:
        raise PrError(e.result, str(e))


def split_text(text):
    """(title, body) of pull-request.md: the first heading is the title, the rest the description. The frontmatter of the
    file (created_at, updated_at, task) is the flow's metadata and never goes to the forge."""
    text = re.sub(r"\A\ufeff?\s*---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", "", text.replace("\r\n", "\n"), count=1, flags=re.S)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.strip():
            if line.lstrip().startswith("#"):
                return line.lstrip("# \t").strip(), "\n".join(lines[i + 1:]).strip()
            break
    return "", text.strip()


def token_source(block, company_id, env=None):
    """(token, source) of the forge. Only the company's token - `pr.token` (also the company's `github.token`,
    pr_settings.py) or JARVIS_GITHUB_TOKEN_<ID> -, and the generic GITHUB_TOKEN / GH_TOKEN only on a CI runner, where it
    is the runner's token for the repository being built. Never another company's, never the GitHub CLI's login: a token
    of the wrong account would act on the company's repository in someone else's name. source: file | company-variable |
    runner | None."""
    env = os.environ if env is None else env
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    own = "JARVIS_GITHUB_TOKEN_" + re.sub(r"[^A-Z0-9]", "_", str(company_id).upper())
    if str(pr.get("token") or "").strip():
        return str(pr["token"]).strip(), "file"
    if str(env.get(own) or "").strip():
        return str(env[own]).strip(), "company-variable"
    if under_ci(env):
        for name in ("GITHUB_TOKEN", "GH_TOKEN"):
            if str(env.get(name) or "").strip():
                return str(env[name]).strip(), "runner"
    return "", None


def token_for(block, company_id, env=None):
    return token_source(block, company_id, env)[0]


def check_owner(block, owner):
    """Account rule: the repository's owner must be one of the company's (`pr.owners`), when set."""
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    import pr_settings
    owners = pr_settings.owners_list(pr.get("owners"))
    if owners and str(owner or "").lower() not in owners:
        raise PrError("WRONG_ACCOUNT", f"the repository belongs to '{owner}', not to one of the company's owners "
                                       f"({', '.join(owners)} - pr.owners): wrong remote or wrong company")


def verify_account(host, owner, repo, token, source, block, opener=None):
    """Before writing on the forge: the repository's owner is the company's (pr.owners) and the token is of the
    company's account - its login is `pr.account`, or, with no account configured, it can push to the repository. The
    runner's token (source runner) belongs to the repository being built and is not checked further. Returns the login
    (None for the runner's token); PrError WRONG_ACCOUNT otherwise."""
    check_owner(block, owner)
    if source == "runner":
        return None
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    base = api_base(host)
    try:
        user = github_api.request(base, token, "GET", "/user", None, opener) or {}
    except github_api.GitHubApiError as e:
        raise PrError("WRONG_ACCOUNT", f"could not tell whose token this is (GET /user: {e}): the flow does not write on "
                                       "the forge with an account it cannot identify")
    login = str(user.get("login") or "")
    expected = str(pr.get("account") or "").strip()
    if expected:
        if login.lower() != expected.lower():
            raise PrError("WRONG_ACCOUNT", f"the token belongs to '{login or '?'}', not to the company's account "
                                           f"'{expected}' (pr.account): set the company's own token")
        return login
    try:
        data = github_api.request(base, token, "GET", f"/repos/{owner}/{repo}", None, opener) or {}
    except github_api.GitHubApiError as e:
        raise PrError("WRONG_ACCOUNT", f"the account '{login or '?'}' cannot read {owner}/{repo} ({e}): wrong token")
    perms = data.get("permissions") if isinstance(data.get("permissions"), dict) else None
    if perms is not None and not (perms.get("push") or perms.get("admin") or perms.get("maintain")):
        raise PrError("WRONG_ACCOUNT", f"the account '{login or '?'}' cannot push to {owner}/{repo}: wrong token "
                                       "(set pr.account to name the company's account)")
    return login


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
        """(OPENED | UPDATED, url). One pull request per branch and target: an open one is updated. `details`, when given,
        is filled with what the CI check needs: number, head_sha, node_id, draft."""
        query = urllib.parse.urlencode({"head": f"{self.owner}:{head}", "base": base, "state": "open"})
        existing = self.request("GET", f"/pulls?{query}") or []
        if existing:
            number = existing[0]["number"]
            updated = self.request("PATCH", f"/pulls/{number}", {"title": title, "body": body}) or existing[0]
            _details(details, updated, existing[0])
            return "UPDATED", updated.get("html_url") or existing[0].get("html_url")
        created = self.request("POST", "/pulls", {"title": title, "head": head, "base": base, "body": body, "draft": bool(draft)})
        _details(details, created or {}, {})
        return "OPENED", (created or {}).get("html_url")


    def decorate(self, number, labels=(), reviewers=(), team_reviewers=()):
        """Labels and reviewers of one pull request. Returns the warnings: a label or a reviewer the forge refuses (a
        reviewer who is the author, a team the token cannot see) never undoes the pull request."""
        warnings = []
        if labels:
            try:
                self.request("POST", f"/issues/{number}/labels", {"labels": list(labels)})
            except PrError as e:
                warnings.append(f"labels {', '.join(labels)} not applied: {e}")
        if reviewers or team_reviewers:
            try:
                self.request("POST", f"/pulls/{number}/requested_reviewers",
                             {"reviewers": list(reviewers), "team_reviewers": list(team_reviewers)})
            except PrError as e:
                warnings.append(f"reviewers not requested: {e}")
        return warnings


def _details(target, pr, fallback):
    if target is None:
        return
    pick = lambda key: pr.get(key) if pr.get(key) is not None else fallback.get(key)  # noqa: E731
    head = pick("head") if isinstance(pick("head"), dict) else {}
    target.update(number=pick("number"), head_sha=head.get("sha"), node_id=pick("node_id"), draft=pick("draft"),
                  url=pick("html_url"))


# Every comment the flow publishes on a pull request carries this marker: pr_feedback.py reads the people's comments
# and leaves Jarvis's own out, which the author cannot tell (the token may be the account of the person who ran it).
COMMENT_MARKER = "<!-- jarvis:comment -->"


def with_marker(text):
    text = str(text or "")
    return text if COMMENT_MARKER in text else f"{COMMENT_MARKER}\n{text}"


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
    token, source = token_source(block, company_id, env)
    if not token:
        raise PrError("NO_TOKEN", "no token to comment on the pull request (pr.token, JARVIS_GITHUB_TOKEN_<ID>, or "
                                  "GITHUB_TOKEN on a CI runner)")
    verify_account(parsed[0], parsed[1], parsed[2], token, source, block, opener)
    hub = GitHub(parsed[0], parsed[1], parsed[2], token, opener)
    query = urllib.parse.urlencode({"head": f"{parsed[1]}:{head}", "state": "open"})
    existing = hub.request("GET", f"/pulls?{query}") or []
    if not existing:
        return "NO_PR"
    hub.request("POST", f"/issues/{existing[0]['number']}/comments", {"body": with_marker(text)})
    return "COMMENTED"


def merged_prs(root, block, company_id, opener=None, env=None):
    """URLs of the pull requests of the current branch that are merged (git_guard.py R1: the flow never merges one, so a
    merged one after an agent stage means a tool did it). [] when there is none; PrError when the forge cannot be read."""
    head = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, head, None)
    parsed = parse_remote(git(root, "remote", "get-url", remote)[1]) if remote else None
    if not parsed:
        raise PrError("UNSUPPORTED", "the repository has no remote in a form this script knows")
    token = token_for(block, company_id, env)
    if not token:
        raise PrError("NO_TOKEN", "no token to read the pull requests")
    hub = GitHub(parsed[0], parsed[1], parsed[2], token, opener)
    query = urllib.parse.urlencode({"head": f"{parsed[1]}:{head}", "state": "closed"})
    return [p.get("html_url") or str(p.get("number")) for p in (hub.request("GET", f"/pulls?{query}") or [])
            if p.get("merged_at")]


def render_title(template, title, key, base):
    """The title of one target: its template ({title}, {key}, {base}) or the heading of pull-request.md."""
    if not template:
        return title
    return template.replace("{title}", title).replace("{key}", str(key or "")).replace("{base}", str(base or ""))


def wanted(root, block):
    """(True, "") when the flow opens the pull request of the feature: `pr.enabled` is not false and the repository has a
    GitHub remote. (False, reason) otherwise - another forge is left out, the push and the documents stay. A broken
    pull request agent raises PrError AGENT_INVALID: it never silently turns the pull request off."""
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    if pr.get("enabled") is False:
        return False, "pr.enabled = false in the company's configuration"
    agent_check(block)
    head = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, head, None)
    if not remote:
        return False, "the repository has no remote"
    parsed = parse_remote(git(root, "remote", "get-url", remote)[1])
    if not parsed or "github" not in parsed[0]:
        return False, f"the forge of {parsed[0] if parsed else 'the remote'} is not supported (GitHub only)"
    return True, ""


def wanted_for(company_id, root, config=None):
    """wanted() for a company, loading its configuration: (on, reason, block). Raises PrError AGENT_INVALID; a
    configuration that cannot be read counts as off (the gates that call this have their own configuration check)."""
    import jarvis_company
    import pr_settings
    try:
        _, cfg, _ = jarvis_company.load(config)
        company = jarvis_company.resolve(company_id, config)
    except jarvis_company.ConfigError as e:
        return False, f"configuration: {e}", {}
    block = pr_settings.effective_block(cfg, company["id"])
    on, reason = wanted(os.path.abspath(root), block)
    return on, reason, block


PRS_FILE = "pull-requests.json"


def write_prs(plan_dir, key, found):
    """<artifacts>/Plan/<ID_Task>/pull-requests.json: the pull requests the flow opened or updated, for the dashboard
    and the closing message. Never a reason to fail."""
    import datetime
    import json
    try:
        import file_lock
        rows = [{k: p.get(k) for k in ("base", "url", "number", "draft", "always_draft", "result")} for p in found]
        data = {"key": key, "ts": datetime.datetime.now().isoformat(timespec="seconds"), "pull_requests": rows}
        os.makedirs(plan_dir, exist_ok=True)
        file_lock.atomic_write(os.path.join(plan_dir, PRS_FILE), json.dumps(data, indent=2) + "\n")
    except Exception:  # noqa: BLE001
        pass


def mark_prs_ready(plan_dir, urls):
    """The pull requests of `urls` were marked ready for review (ci_status.py ready): `draft` = false in
    pull-requests.json, so the dashboard does not keep showing them as drafts. Never a reason to fail."""
    import json
    path = os.path.join(plan_dir, PRS_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        rows = data.get("pull_requests") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return
        for row in rows:
            if isinstance(row, dict) and row.get("url") in set(urls):
                row["draft"] = False
        import file_lock
        file_lock.atomic_write(path, json.dumps(data, indent=2) + "\n")
    except Exception:  # noqa: BLE001
        pass


def read_prs(plan_dir):
    """The pull requests recorded by write_prs ([{base, url, number, draft, always_draft, result}]); [] when none."""
    import json
    try:
        with open(os.path.join(plan_dir, PRS_FILE), encoding="utf-8") as f:
            rows = json.load(f).get("pull_requests")
    except (OSError, ValueError, AttributeError):
        return []
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def open_pr(root, block, company_id, key, text, opener=None, env=None, pushed=None, draft=None, details=None):
    """The first target of open_all, as (result, url), with `details` of that pull request - for the callers that know a
    single pull request."""
    found = open_all(root, block, company_id, key, text, opener, env, pushed, draft)
    if not found:
        return "DISABLED", None
    if details is not None:
        details.update({k: v for k, v in found[0].items() if k in ("number", "head_sha", "node_id", "draft", "url", "account")})
    return found[0]["result"], found[0]["url"]


def open_all(root, block, company_id, key, text, opener=None, env=None, pushed=None, draft=None):
    """Opens (or updates) one pull request per target of the card's branch (pr_settings.py: the targets of the company's
    pull request agent, else `pr.base`). Returns [{base, result, url, number, head_sha, node_id, draft, account,
    warnings}] in the order of the targets; [] when the pull request is turned off.

    pushed: the push.json of the feature (push_feature.py) - the pull request is only opened from the commit that was
    validated and published: HEAD must still be that commit, and the pull request's head must be it too.
    draft: True/False overrides `sdlc.pr.draft` (the CI check opens it as a draft and marks it ready when the checks
    are green). details: filled with number, head_sha, node_id, draft and url."""
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    if pr.get("enabled") is False:
        return []
    agent_check(block)
    title, body = split_text(text or "")
    if not title or not body:
        raise PrError("NO_TEXT", "pull-request.md has no title (first heading) or no description: the Delivery did not generate it")
    head = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, head, None)
    if not remote:
        raise PrError("UNSUPPORTED", "the repository has no remote to open a pull request on")
    default = remote_default_branch(root, remote)
    import pr_settings
    targets = pr.get("targets") or pr_settings.default_targets(pr)
    bases = [str(t.get("base") or "").strip() or default for t in targets]
    if not all(bases):
        raise PrError("FAILED", "could not tell the target branch: fill in pr.base (or the targets of the pull request agent)")
    if head in bases or is_protected(head, default) or git_guard.is_forbidden(head):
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
    token, source = token_source(block, company_id, env)
    if not token:
        raise PrError("NO_TOKEN", "no token to open the pull request (pr.token, JARVIS_GITHUB_TOKEN_<ID>, or GITHUB_TOKEN "
                                  "on a CI runner)")
    account = verify_account(host, owner, repo, token, source, block, opener)
    hub = GitHub(host, owner, repo, token, opener)
    found = []
    for target, base in zip(targets, bases):
        # draft: the target's own (true = always, false = never); else the caller's (the CI check opens it as a draft
        # and marks it ready when the checks are green); else pr.draft
        if target.get("draft") is not None:
            as_draft = bool(target["draft"])
        else:
            as_draft = pr.get("draft") is True if draft is None else bool(draft)
        info = {}
        result, url = hub.open_or_update(head, base, render_title(target.get("title"), title, key, base), body, as_draft, info)
        if pushed and info.get("head_sha") and info["head_sha"] != pushed.get("sha"):
            raise PrError("FAILED", f"the pull request's head is {info['head_sha'][:12]}, not the validated commit "
                                    f"{pushed['sha'][:12]}: someone moved the branch - a person decides")
        warnings = hub.decorate(info.get("number"), target.get("labels") or [], target.get("reviewers") or [],
                                target.get("team_reviewers") or []) if info.get("number") else []
        found.append(dict(info, base=base, result=result, url=url, account=account, warnings=warnings,
                          always_draft=target.get("draft") is True))
    return found


def main(argv=None):
    import card_ready
    import jarvis_company
    import jarvis_paths as jp
    p = argparse.ArgumentParser(prog="open_pr.py", description="Branch and pull request of one card in jarvis-sdlc.")
    p.add_argument("action", choices=("branch", "open", "check", "worktree", "worktree-remove"))
    p.add_argument("key")
    jp.add_arguments(p)
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    p.add_argument("--draft", action="store_true",
                   help="open: the pull request is opened as a draft whatever the configuration (something was left open)")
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
    import pr_settings
    block = pr_settings.effective_block(cfg, company["id"])
    trees = card_ready.company_block(cfg, company["id"], "worktree")
    root = os.path.abspath(args.root)
    try:
        if args.action == "branch":
            result, name = ensure_branch(root, block, args.key)
            print(f"result={result} branch={name}")
            return 0
        if args.action == "worktree":
            result, path, name = ensure_worktree(root, block, args.key, trees)
            print(f"result={result} branch={name} path={path}")
            return 0
        if args.action == "worktree-remove":
            print(f"result={remove_worktree(root, block, args.key, trees)}")
            return 0
        if args.action == "check":
            on, reason = wanted(root, block)
            if not on:
                print(f"result=OFF reason={reason}")
                return 0
            pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
            bases = [str(t.get("base") or "").strip() or "(default branch)" for t in pr.get("targets") or [{}]]
            agent = (pr.get("agent") or {}).get("name")
            print(f"result=ON bases={','.join(bases)}" + (f" agent={agent}" if agent else ""))
            return 0
        path = jp.from_args(args, "open_pr").doc(args.key, "pull-request")
        text = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
        import push_feature
        paths = jp.from_args(args, "open_pr")
        # the decisions the unattended development took by itself go at the end of the description, built from the
        # question log, never by an LLM (jarvis-sdlc, run decisions autonomous); none -> the text is as it was written
        import autonomous_decisions
        found_decisions = autonomous_decisions.entries(paths.task(args.key))
        if found_decisions or autonomous_decisions.START in text:
            text = autonomous_decisions.with_section(text, found_decisions, jp.resolve_language(args.company, None))
        pushed = push_feature.read_push(paths.task(args.key))
        # with the CI check on, the pull request is born a draft: its checks run, and it is marked ready for review only
        # when they are green (ci_status.py ready) - a person never gets a pull request whose CI is red
        import ci_status
        ci_on = ci_status.settings(card_ready.company_block(cfg, company["id"], "ci"))["enabled"]
        found = open_all(root, block, company["id"], args.key, text, pushed=pushed,
                         draft=True if args.draft or (ci_on and ci_status.github_remote(root)) else None)
        if not found:
            print("result=DISABLED")
            return 0
        write_prs(paths.task(args.key), args.key, found)
        for pr_ in found:
            print(f"  {pr_['result'].lower()}: {pr_['base']} <- {pr_.get('url') or '?'}"
                  + (" (draft)" if pr_.get("draft") else "") + (" (always a draft)" if pr_.get("always_draft") else ""))
            for w in pr_["warnings"]:
                print(f"  WARN  {w}")
        first = found[0]
        result = "OPENED" if any(p["result"] == "OPENED" for p in found) else "UPDATED"
        extra = "".join(f" {k}={first[k]}" for k in ("number", "head_sha", "draft", "account") if first.get(k) is not None)
        urls = ",".join(p["url"] for p in found if p.get("url"))
        print(f"result={result}" + (f" url={first['url']}" if first.get("url") else "") + extra
              + (f" urls={urls} count={len(found)}" if len(found) > 1 else ""))
        return 0
    except PrError as e:
        print(f"open_pr: {e}", file=sys.stderr)
        print(f"result={e.result}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
