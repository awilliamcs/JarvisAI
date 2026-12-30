#!/usr/bin/env python3
"""
ci_status.py - the CI of the published commit, read from the forge, before a person is asked to review the pull request.

The Build of the flow runs on the developer's machine (or the runner of the flow); the project's CI runs on the forge,
in its own environment. This script reads what the forge says about the commit that was published (push.json, written
by push_feature.py) - the check runs (GitHub Actions and any app) and the commit statuses (other CI services) - so that a
pull request is never handed to a person while its CI is red.

  wait <KEY>    reads the checks of the published commit and waits until every one of them finished, up to
                `ci.timeout_s`. Checks that never appear within `ci.appear_s` mean the repository runs no CI for that
                commit (common when the CI only runs on pull requests: the unattended flow opens the pull request as a
                draft first, so that its checks run). `result=GREEN | RED | PENDING | NONE`
  status <KEY>  the same, one read, without waiting.
  ready <KEY>   the open pull request of the card's branch, when it is a draft, is marked ready for review
                (`result=READY | ALREADY | NO_PR`). Never merges, never approves.

The failed checks are printed (name, conclusion, link, the summary of the check and up to 5 annotations - file:line and
message - each) and written, with the verdict, to <artifacts>/Plan/<KEY>/ci-status.json: the fix of a red CI starts there.

Configuration (`companies[].ci`, every field optional):
  enabled     null/true = the unattended flow checks the CI before handing the pull request over; false = it does not
  timeout_s   how long `wait` waits for the checks to finish (null = 1800)
  interval_s  seconds between two reads (null = 30)
  appear_s    how long `wait` waits for the first check to appear before answering NONE (null = 180)
  required    true = a commit without any check stops the flow for a person (null = false: the repository has no CI)
  max_rounds  fix rounds of a red CI in the unattended flow before a person decides (null = 2)
  ignore      names of checks that do not count (fnmatch patterns, e.g. ["codecov/*"])

Token: only the company's - `pr.token` (or `sdlc.pr.token`, or the company's `github.token`), JARVIS_GITHUB_TOKEN_<ID> -
and GITHUB_TOKEN / GH_TOKEN only on a CI runner; never the GitHub CLI's login, which may be another account
(pr_settings.py). Marking the pull request ready is a write: the account is checked first (open_pr.verify_account). Reading checks needs read access to the repository's checks and statuses.

Forge: GitHub (github.com and GitHub Enterprise). Another forge: `result=UNSUPPORTED`.

Usage:
  python3 <jarvis-root>/scripts/ci_status.py wait   <KEY> --company <id> --root <repository> [--sha SHA] [--timeout S]
  python3 <jarvis-root>/scripts/ci_status.py status <KEY> --company <id> --root <repository> [--sha SHA]
  python3 <jarvis-root>/scripts/ci_status.py ready  <KEY> --company <id> --root <repository>

Exit code: 0 GREEN, READY, ALREADY, NO_PR, DISABLED · 1 RED · 4 PENDING · 5 NONE · 3 cannot proceed (NO_TOKEN, UNSUPPORTED,
FAILED) · 2 configuration. Standard library only.
"""

import argparse
import datetime
import fnmatch
import json
import os
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import github_api  # noqa: E402
from github_api import api_base, parse_remote  # noqa: E402
from push_feature import git, pick_remote  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

DEFAULTS = {"enabled": True, "timeout_s": 1800, "interval_s": 30, "appear_s": 180, "required": False, "max_rounds": 2,
            "ignore": []}
RED_CONCLUSIONS = ("failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale")
RED_STATES = ("failure", "error")
EXIT = {"GREEN": 0, "READY": 0, "ALREADY": 0, "NO_PR": 0, "DISABLED": 0, "RED": 1, "PENDING": 4, "NONE": 5,
        "NO_TOKEN": 3, "UNSUPPORTED": 3, "FAILED": 3}
MAX_FAILURES = 10
MAX_ANNOTATIONS = 5
STATUS_FILE = "ci-status.json"


class CiError(Exception):
    def __init__(self, result, message):
        super().__init__(message)
        self.result = result


def settings(block):
    """The `ci` block of the company with the defaults filled in."""
    raw = block if isinstance(block, dict) else {}
    out = dict(DEFAULTS)
    if raw.get("enabled") is False:
        out["enabled"] = False
    if raw.get("required") is True:
        out["required"] = True
    for key in ("timeout_s", "interval_s", "appear_s", "max_rounds"):
        try:
            value = int(raw.get(key)) if raw.get(key) is not None else None
        except (TypeError, ValueError):
            value = None
        if value is not None and value >= (1 if key == "max_rounds" else 0):
            out[key] = value
    ignore = raw.get("ignore")
    out["ignore"] = [str(x) for x in ignore if str(x).strip()] if isinstance(ignore, list) else []
    return out


def token_for(sdlc_block, company_id, host=None, env=None, run=None):
    """Token of the forge: the company's one of the pull request (open_pr.token_source). Never the GitHub CLI's login -
    whoever is logged in there may be another account (pr_settings.py). `host` and `run` are kept for old callers."""
    import open_pr
    return open_pr.token_source(sdlc_block or {}, company_id, env)[0]


class Forge:
    def __init__(self, host, owner, repo, token, opener=None, source=None, block=None):
        self.host, self.owner, self.repo, self.token, self.opener = host, owner, repo, token, opener
        self.source, self.block = source, block or {}
        self.base = api_base(host)

    def get(self, path):
        try:
            return github_api.request(self.base, self.token, "GET", f"/repos/{self.owner}/{self.repo}{path}", None, self.opener)
        except github_api.GitHubApiError as e:
            raise CiError("FAILED", f"the forge {e}".replace(f"/repos/{self.owner}/{self.repo}", "", 1))

    def graphql(self, query, variables):
        try:
            return github_api.graphql(self.host, self.token, query, variables, self.opener)
        except github_api.GitHubApiError as e:
            raise CiError("FAILED", f"the forge {e}")


def github_remote(root):
    """(host, owner, repo) of the repository's remote when it is a GitHub one; None otherwise."""
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, branch, None)
    parsed = parse_remote(git(root, "remote", "get-url", remote)[1]) if remote else None
    return parsed if parsed and "github" in parsed[0] else None


def forge_for(root, sdlc_block, company_id, env=None, opener=None, run=subprocess.run):
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, branch, None)
    parsed = parse_remote(git(root, "remote", "get-url", remote)[1]) if remote else None
    if not parsed:
        raise CiError("UNSUPPORTED", "the repository has no remote in a form this script knows")
    host, owner, repo = parsed
    if "github" not in host and not opener:
        raise CiError("UNSUPPORTED", f"the forge of {host} is not supported (GitHub only)")
    import open_pr
    token, source = open_pr.token_source(sdlc_block or {}, company_id, env)
    if not token:
        raise CiError("NO_TOKEN", "no token to read the checks (pr.token, JARVIS_GITHUB_TOKEN_<ID>, or GITHUB_TOKEN on a "
                                  "CI runner)")
    try:
        open_pr.check_owner(sdlc_block or {}, owner)
    except open_pr.PrError as e:
        raise CiError(e.result, str(e))
    return Forge(host, owner, repo, token, opener, source, sdlc_block), branch


# --------------------------------------------------------------------------- reading the checks

def read_checks(forge, sha, ignore=()):
    """Every check of the commit: [{kind, id, name, state, conclusion, url, title, summary}], state pending | success |
    failure | neutral. Check runs are the latest of each name (GitHub's default filter); statuses the latest of each
    context. Names matching `ignore` are left out."""
    items = []
    page = 1
    while page <= 10:
        data = forge.get(f"/commits/{sha}/check-runs?per_page=100&page={page}") or {}
        runs = data.get("check_runs") or []
        for r in runs:
            status, conclusion = r.get("status"), r.get("conclusion")
            if status != "completed":
                state = "pending"
            elif conclusion in RED_CONCLUSIONS:
                state = "failure"
            elif conclusion == "success":
                state = "success"
            else:
                state = "neutral"   # neutral, skipped
            output = r.get("output") or {}
            items.append({"kind": "check", "id": r.get("id"), "name": r.get("name") or "?", "state": state,
                          "conclusion": conclusion or status, "url": r.get("html_url") or r.get("details_url"),
                          "title": output.get("title"), "summary": output.get("summary"),
                          "annotations_count": output.get("annotations_count") or 0})
        if len(runs) < 100:
            break
        page += 1
    combined = forge.get(f"/commits/{sha}/status") or {}
    for st in combined.get("statuses") or []:
        state = st.get("state")
        items.append({"kind": "status", "id": None, "name": st.get("context") or "?",
                      "state": "failure" if state in RED_STATES else ("success" if state == "success" else "pending"),
                      "conclusion": state, "url": st.get("target_url"), "title": None, "summary": st.get("description")})
    return [i for i in items if not any(fnmatch.fnmatch(i["name"], pat) for pat in ignore)]


def verdict(items):
    """GREEN (every check finished and none failed), RED (every check finished, at least one failed), PENDING or NONE."""
    if not items:
        return "NONE"
    if any(i["state"] == "pending" for i in items):
        return "PENDING"
    return "RED" if any(i["state"] == "failure" for i in items) else "GREEN"


def add_annotations(forge, items):
    """The file:line messages of the failed check runs (the first MAX_FAILURES, up to MAX_ANNOTATIONS each)."""
    for item in [i for i in items if i["state"] == "failure" and i["kind"] == "check"][:MAX_FAILURES]:
        if not item.get("annotations_count") or not item.get("id"):
            continue
        try:
            notes = forge.get(f"/check-runs/{item['id']}/annotations?per_page={MAX_ANNOTATIONS}") or []
        except CiError:
            continue
        item["annotations"] = [{"path": n.get("path"), "line": n.get("start_line"), "level": n.get("annotation_level"),
                                "message": (n.get("message") or "")[:300]} for n in notes[:MAX_ANNOTATIONS]]
    return items


def wait(forge, sha, cfg, sleep=time.sleep, now=time.monotonic, log=print):
    """Reads until every check finished (GREEN / RED), no check appeared within appear_s (NONE) or timeout_s passed
    (PENDING). Returns (verdict, items)."""
    start = now()
    while True:
        items = read_checks(forge, sha, cfg["ignore"])
        found = verdict(items)
        elapsed = now() - start
        if found in ("GREEN", "RED"):
            return found, items
        if found == "NONE" and elapsed >= cfg["appear_s"]:
            return found, items
        if found == "PENDING" and elapsed >= cfg["timeout_s"]:
            return found, items
        if found == "PENDING":
            running = sum(1 for i in items if i["state"] == "pending")
            log(f"ci_status: {running} of {len(items)} check(s) still running on {sha[:12]} ({int(elapsed)}s)")
        sleep(cfg["interval_s"])


def describe(items):
    """Lines of the failed checks, for the output and for the fix of a red CI."""
    lines = []
    for i in [i for i in items if i["state"] == "failure"][:MAX_FAILURES]:
        lines.append(f"  RED   {i['name']} ({i['conclusion']})" + (f" {i['url']}" if i.get("url") else ""))
        text = " - ".join(x for x in (i.get("title"), i.get("summary")) if x)
        if text:
            lines.append("        " + " ".join(text.split())[:400])
        for n in i.get("annotations") or []:
            where = f"{n.get('path')}:{n.get('line')}" if n.get("path") else "?"
            lines.append(f"        {where} {n.get('message')}")
    return lines


def _plan_dir(args):
    import jarvis_paths as jp
    try:
        return jp.from_args(args, "ci_status").task(args.key)
    except (jp.PathError, SystemExit):
        return None


def _save(plan_dir, data):
    if not plan_dir or not os.path.isdir(plan_dir):
        return
    try:
        import file_lock
        file_lock.atomic_write(os.path.join(plan_dir, STATUS_FILE), json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_status(plan_dir):
    """The ci-status.json of a feature; None when there is none."""
    try:
        with open(os.path.join(plan_dir, STATUS_FILE), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


# --------------------------------------------------------------------------- ready for review

READY_MUTATION = ("mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) "
                  "{ pullRequest { number isDraft } } }")


def always_draft(block, default_base=None):
    """Target branches whose pull request stays a draft (`draft: true` of a target of the pull request agent, or
    `pr.draft: true`). A target without a base is the remote's default branch: `default_base`. Returns (bases, unknown):
    unknown = a target that stays a draft has no base and the default branch is not known."""
    pr = (block or {}).get("pr") if isinstance((block or {}).get("pr"), dict) else {}
    bases, unknown = set(), False
    for t in pr.get("targets") or []:
        if isinstance(t, dict) and t.get("draft") is True:
            base = str(t.get("base") or "").strip() or default_base
            if base:
                bases.add(base)
            else:
                unknown = True
    return bases, unknown


def mark_ready(forge, branch, default_base=None, marked=None):
    """Marks ready for review every open pull request of the branch that is a draft, except the targets that stay a draft
    (always_draft; `default_base` = the remote's default branch, for a target without a base). READY (at least one marked
    now), ALREADY (none was a draft, or only the ones that stay one) or NO_PR. Returns (result, url of the first pull
    request); `marked` (a list) receives the addresses of the pull requests marked now."""
    query = urllib.parse.urlencode({"head": f"{forge.owner}:{branch}", "state": "open"})
    found = forge.get(f"/pulls?{query}") or []
    if not found:
        return "NO_PR", None
    keep, unknown = always_draft(forge.block, default_base)
    if unknown:   # a pull request that must stay a draft cannot be told apart: none is marked
        print("  WARN  a target stays a draft but its branch is not known (no base, and the remote's default branch could "
              "not be read): no pull request was marked ready")
        return "ALREADY", found[0].get("html_url")
    pending = [pr for pr in found if pr.get("draft") and ((pr.get("base") or {}).get("ref") not in keep)]
    if not pending:
        return "ALREADY", found[0].get("html_url")
    if any(not pr.get("node_id") for pr in pending):
        raise CiError("FAILED", "the forge did not give the id of the pull request")
    import open_pr
    try:   # a write on the forge: only with the company's account (pr_settings.py)
        open_pr.verify_account(forge.host, forge.owner, forge.repo, forge.token, forge.source, forge.block, forge.opener)
    except open_pr.PrError as e:
        raise CiError(e.result, str(e))
    for pr in pending:
        forge.graphql(READY_MUTATION, {"id": pr["node_id"]})
        if marked is not None:
            marked.append(pr.get("html_url"))
    return "READY", pending[0].get("html_url")


# --------------------------------------------------------------------------- CLI

def finish(result, **fields):
    extra = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
    print(f"result={result}" + (f" {extra}" if extra else ""))
    return EXIT.get(result, 3)


def main(argv=None, opener=None, sleep=time.sleep, now=time.monotonic, env=None, run=subprocess.run):
    import card_ready
    import jarvis_company
    import jarvis_paths as jp
    import push_feature
    p = argparse.ArgumentParser(prog="ci_status.py", description="CI of the published commit, read from the forge.")
    p.add_argument("action", choices=("wait", "status", "ready"))
    p.add_argument("key")
    p.add_argument("--sha", default=None, help="commit to read (default: the one push_feature.py published, else HEAD)")
    p.add_argument("--timeout", type=int, default=None, help="overrides ci.timeout_s")
    jp.add_arguments(p)
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if not args.company:
        print("ci_status: --company is required", file=sys.stderr)
        return 2
    if args.config:
        os.environ[jarvis_company.ENV_CONFIG] = os.path.abspath(args.config)
    try:
        _, cfg_file, _ = jarvis_company.load(args.config)
        company = jarvis_company.resolve(args.company, args.config)
    except jarvis_company.ConfigError as e:
        print(f"ci_status: {e}", file=sys.stderr)
        return 2
    cfg = settings(card_ready.company_block(cfg_file, company["id"], "ci"))
    if args.timeout is not None:
        cfg["timeout_s"] = max(0, args.timeout)
    root = os.path.abspath(args.root)
    try:
        import pr_settings
        forge, branch = forge_for(root, pr_settings.effective_block(cfg_file, company["id"]), company["id"], env, opener, run)
        if args.action == "ready":
            remote, _ = pick_remote(root, branch, None)
            marked = []
            result, url = mark_ready(forge, branch, push_feature.remote_default_branch(root, remote) if remote else None, marked)
            plan_dir = _plan_dir(args)
            if marked and plan_dir:
                import open_pr
                open_pr.mark_prs_ready(plan_dir, marked)
            return finish(result, url=url)
        plan_dir = _plan_dir(args)
        pushed = push_feature.read_push(plan_dir) if plan_dir else None
        sha = args.sha or (pushed or {}).get("sha") or git(root, "rev-parse", "HEAD")[1]
        if not args.sha and not pushed:
            print("  WARN  no push.json for this feature: reading the checks of HEAD")
        if args.action == "wait":
            found, items = wait(forge, sha, cfg, sleep, now)
        else:
            items = read_checks(forge, sha, cfg["ignore"])
            found = verdict(items)
        if found == "RED":
            add_annotations(forge, items)
        failed = [i for i in items if i["state"] == "failure"]
        _save(plan_dir, {"sha": sha, "verdict": found, "ts": datetime.datetime.now().isoformat(timespec="seconds"),
                         "checks": items})
        for line in describe(items):
            print(line)
        if found == "NONE":
            print(f"  no check on {sha[:12]}: the repository runs no CI for this commit"
                  + (" (or only on pull requests: open it as a draft first)" if args.action == "wait" else ""))
        elif found == "PENDING":
            running = [i["name"] for i in items if i["state"] == "pending"]
            print(f"  still running: {', '.join(running[:8])}")
        return finish(found, sha=sha[:12], checks=len(items), failed=len(failed) or None)
    except CiError as e:
        print(f"ci_status: {e}", file=sys.stderr)
        return finish(e.result)


if __name__ == "__main__":
    raise SystemExit(main())
