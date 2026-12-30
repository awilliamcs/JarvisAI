#!/usr/bin/env python3
"""
push_feature.py - publishes the feature's commits to the remote, at the closing of the Validation stage.

Runs after `validate_validation.py` = 0 and before the Entrega question. It is the only `git push`
the flow does without asking for authorisation: the user authorised this step permanently
(force-push, opening the PR, deploy and any other remote operation still require an explicit
request). Standard library only.

What it does, in this order:

  1. Chains the Validation gate (validate_validation -> validate_state) and then the gate of the acceptance tests
     (validate_acceptance: the scenarios of the feature passed on HEAD, or the stage does not apply to this
     repository). Red = does not publish.
  2. Checks the repository: HEAD on a branch (not detached), clean working tree, and no other feature holding the
     lock of the working folder (worktree.py); the lock is freed once the feature is published.
  3. No remote configured: warns, `result=NO_REMOTE`, exits with 0 (nothing to publish).
  3b. The remote's owner is not one of the company's (`pr.owners`, pr_settings.py): does NOT publish,
     `result=WRONG_ACCOUNT`, exits with 6 - a remote of another organization is a wrong remote or a wrong company.
     Then git must sign in with the company's account (GitHub): on an https remote with the company's token, the token
     is checked (its login is `pr.account`, or it can push without one) and the push signs in with it, never with git's
     stored credentials; on an ssh remote with `pr.account`, the key must be greeted as that login (`ssh -T`). With
     `pr.account` set and no way to prove it (no company token, a login that cannot be read): WRONG_ACCOUNT, exit 6.
  4. main or master: NEVER publishes, `result=FORBIDDEN`, exits with 3 - not even with --allow-protected (a rule of
     Jarvis above any company agent or answer: git_guard.py). Another protected branch (develop, development,
     release/*, hotfix/* or the remote's default branch): does NOT publish, `result=PROTECTED`, exits with 3 - the
     orchestrator stops and asks; with the user's answer, it runs again with --allow-protected.
  5. The merge with the base of EACH pull request (`--base-branch`, else one per target of the company's pull request
     agent or `pr.base` - pr_settings.py -, else the remote's default branch; fetched first) is computed without touching any tree (`git merge-tree`): a conflict is
     `result=CONFLICT`, exits with 5, with the conflicted files - the orchestrator stops and asks (the flow never
     merges nor rebases on its own; `--allow-conflict` publishes anyway, only with the user's decision). With
     `companies[].ci.merged_build` true and the base ahead, the Build also runs on that merge
     (`run_gate.py --level merged`): red = `result=BLOCKED motivo=merged-build`.
     Nothing ahead of the remote: `result=UP_TO_DATE`, exits with 0.
  6. `git push [-u] <remote> <branch>` - always to the branch of the SAME name on the remote, never
     --force. Without an upstream, it uses -u; an upstream pointing to another branch is not changed.
     Failed (rejected, no credentials, no network, timeout): `result=REJECTED`, exits with 4 - the
     orchestrator stops and asks. It never retries with --force nor does pull/rebase on its own.
  7. Confirms on the remote (`git ls-remote`) that the branch points at the validated HEAD - also when there was
     nothing to publish: a branch that someone moved after the validation is `result=REMOTE_MOVED`, exits with 4.
     The published commit goes to <artifacts>/Plan/<ID_Task>/push.json ({sha, branch, remote, ts, verified}): the
     pull request (open_pr.py) and the CI check (ci_status.py) are tied to that commit.

Usage:
  python3 <jarvis-root>/scripts/push_feature.py <ID_Task | directory Plan/<ID_Task>>
                                              [--remote NAME] [--allow-protected] [--dry-run]
                                              [--no-chain] [--unattended] [--timeout S]
                                              [--root DIR] [--project NAME] [--company ID] [--base DIR]

  --remote           Target remote (default: the one of the branch's upstream; else `origin`; else the only remote).
  --allow-protected  Publishes even to a protected branch - only after the user authorises that branch. Never main/master.
  --dry-run          Shows what would be published and does not publish.
  --no-chain         Does not run the Validation gate nor the acceptance tests gate first (for tests; in the flow, never).
  --unattended       No person at the keyboard: passed on to the acceptance tests gate.

The last line is always `result=<PUSHED|UP_TO_DATE|NO_REMOTE|DRY_RUN|WRONG_ACCOUNT|FORBIDDEN|PROTECTED|REJECTED|REMOTE_MOVED|CONFLICT|BLOCKED> ...`.
Exit codes: 0 published / nothing to publish, 1 precondition not met, 2 usage error,
3 main/master (FORBIDDEN) or protected branch, 4 push failed or the remote branch is not at the validated commit, 5 conflict with the base,
6 the remote's owner, or the account git signs in with, is not the company's (WRONG_ACCOUNT).
"""

import argparse
import datetime
import fnmatch
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import git_guard  # noqa: E402
import jarvis_paths as jp  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

PROTECTED = ("main", "master", "develop", "development", "release/*", "hotfix/*")
DEFAULT_TIMEOUT = 180


def git(root, *argv, timeout=30, env_extra=None):
    """(exit code, stdout, stderr) of a git command in the repository; never asks for credentials on the terminal.
    env_extra: more environment for this command (the company's token of the push - _push_account)."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", **(env_extra or {}))
    try:
        out = subprocess.run(["git", "-C", root] + list(argv), capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout of {timeout}s"
    except OSError as e:
        return 127, "", str(e)
    return out.returncode, out.stdout.strip(), out.stderr.strip()


def is_protected(branch, remote_default=None):
    if remote_default and branch == remote_default:
        return True
    return any(fnmatch.fnmatch(branch, pat) for pat in PROTECTED)


def pick_remote(root, branch, wanted):
    """Target remote: --remote > the one of the branch's upstream > origin > the only remote. None = ambiguous."""
    remotes = [r for r in git(root, "remote")[1].splitlines() if r.strip()]
    if not remotes:
        return None, remotes
    if wanted:
        return (wanted if wanted in remotes else None), remotes
    rc, up, _ = git(root, "config", "--get", f"branch.{branch}.remote")
    if rc == 0 and up in remotes:
        return up, remotes
    if "origin" in remotes:
        return "origin", remotes
    return (remotes[0] if len(remotes) == 1 else None), remotes


def remote_default_branch(root, remote):
    rc, out, _ = git(root, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    return out.split("/", 1)[1] if rc == 0 and "/" in out else None


def finish(code, result, **fields):
    extra = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
    print(f"result={result}" + (f" {extra}" if extra else ""))
    return code


def _eval_candidates(args):
    """The signals this feature recorded (lessons of the Verifier and of the Validation) become candidates of eval
    cases of Jarvis itself, in the artifacts (evals_run.py capture). Never a reason to fail the push."""
    try:
        if os.path.isdir(args.target):
            return
        import evals_run
        new, _ = evals_run.capture_quietly(jp.from_args(args, "push_feature").project_dir, args.target,
                                           getattr(args, "company", None))
        if new:
            print(f"  eval candidates: {new} new signal(s) of this feature recorded (evals_run.py candidates)")
    except (Exception, SystemExit):  # noqa: BLE001
        pass


def remote_sha(root, remote, branch, timeout=60):
    """Commit the branch points at on the remote (`git ls-remote`): the id, "" when the branch is not there, None when
    the remote did not answer."""
    rc, out, _ = git(root, "ls-remote", remote, f"refs/heads/{branch}", timeout=timeout)
    if rc != 0:
        return None
    return out.split()[0] if out.strip() else ""


def _record_push(args, data):
    """<artifacts>/Plan/<ID_Task>/push.json: the commit that was published. Never a reason to fail the push."""
    try:
        if os.path.isdir(args.target):
            plan_dir = os.path.abspath(args.target)
        else:
            plan_dir = jp.from_args(args, "push_feature").task(args.target)
        if not os.path.isdir(plan_dir):
            return
        import file_lock
        data = dict(data, ts=datetime.datetime.now().isoformat(timespec="seconds"))
        file_lock.atomic_write(os.path.join(plan_dir, "push.json"), json.dumps(data, indent=2) + "\n")
    except (Exception, SystemExit):  # noqa: BLE001
        pass


def read_push(plan_dir):
    """The push.json of a feature ({sha, branch, remote, ts, verified}); None when there is none."""
    try:
        with open(os.path.join(plan_dir, "push.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and data.get("sha") else None
    except (OSError, ValueError):
        return None


def _confirm_remote(args, root, remote, branch, result, ahead=None):
    """Step 7: the remote branch is at the validated HEAD. Returns the exit of the script."""
    full = git(root, "rev-parse", "HEAD")[1]
    head = full[:12]
    there = remote_sha(root, remote, branch, timeout=min(args.timeout, 60))
    if there is None:
        print(f"  WARN  could not confirm `{remote}/{branch}` (no answer from the remote) - recorded as not verified")
    elif there != full:
        print(f"  ERROR `{remote}/{branch}` points at {there[:12] or '(nothing)'}, not at the validated HEAD {head} - "
              "someone moved the branch after the validation: stop and ask the user (never --force, never pull on your own)")
        return finish(4, "REMOTE_MOVED", branch=branch, remote=remote, head=head, remote_head=there[:12] or None)
    _record_push(args, {"sha": full, "branch": branch, "remote": remote, "verified": there is not None, "result": result})
    try:  # published: the working folder is free for another feature (a later fix round takes it again)
        import worktree
        worktree.release(root, os.path.basename(os.path.normpath(args.target)) if os.path.isdir(args.target) else args.target)
    except Exception:  # noqa: BLE001
        pass
    _eval_candidates(args)
    return finish(0, result, branch=branch, remote=remote, head=head, sha=full, commits=ahead)


def _company_blocks(args):
    """(sdlc block with the merged pr settings, ci block) of the company of --company; ({}, {}) without one."""
    if not getattr(args, "company", None):
        return {}, {}
    try:
        import card_ready
        import jarvis_company
        import pr_settings
        _, cfg, _ = jarvis_company.load(getattr(args, "config", None))
        company = jarvis_company.resolve(args.company, getattr(args, "config", None))
        return pr_settings.effective_block(cfg, company["id"]), card_ready.company_block(cfg, company["id"], "ci")
    except Exception:  # noqa: BLE001
        return {}, {}


def _wrong_owner(args, root, remote):
    """Account rule (pr_settings.py): the remote's owner must be one of the company's `pr.owners`, when set. The reason,
    or None."""
    sdlc, _ = _company_blocks(args)
    if not (sdlc.get("pr") or {}).get("owners"):
        return None
    try:
        import github_api
        import open_pr
        parsed = github_api.parse_remote(git(root, "remote", "get-url", remote)[1])
        if not parsed:
            return f"the address of `{remote}` is not in a form this script knows: its owner cannot be checked against pr.owners"
        open_pr.check_owner(sdlc, parsed[1])
    except Exception as e:  # noqa: BLE001 - PrError carries the reason
        return str(e)
    return None


SSH_LOGIN_RE = re.compile(r"\bHi ([A-Za-z0-9][A-Za-z0-9-]*)!")


def _ssh_target(url):
    """`user@host` of an SSH remote (`git@github.com:o/r.git` or `ssh://git@github.com/o/r.git`); None otherwise."""
    m = re.match(r"^ssh://([^/]+?)(?::\d+)?/", url) or re.match(r"^([^/@:\s]+@[^/:\s]+):", url)
    return m.group(1) if m else None


def _ssh_login(target, run=subprocess.run):
    """The login GitHub greets the SSH key of `target` with (`ssh -T`: "Hi <login>!"); None when it cannot be read."""
    try:
        out = run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", target], capture_output=True,
                  text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = SSH_LOGIN_RE.search((out.stderr or "") + "\n" + (out.stdout or ""))
    return m.group(1) if m else None


def _token_env(host, token, env=None):
    """Environment that makes `git push` sign in with the company's token and nothing else: the token as the
    Authorization header of the host - after an empty value, which drops a header already configured (a checkout's) -,
    git's credential helpers off (a refused token never falls back to another account). Through GIT_CONFIG_* - never on
    the command line, where other processes could read it."""
    import base64
    env = os.environ if env is None else env
    try:
        count = int(env.get("GIT_CONFIG_COUNT") or 0)
    except ValueError:
        count = 0
    basic = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
    entries = [(f"http.https://{host}/.extraheader", ""), (f"http.https://{host}/.extraheader", f"AUTHORIZATION: basic {basic}"),
               ("credential.helper", "")]
    out = {"GIT_CONFIG_COUNT": str(count + len(entries))}
    for i, (key, value) in enumerate(entries, start=count):
        out[f"GIT_CONFIG_KEY_{i}"] = key
        out[f"GIT_CONFIG_VALUE_{i}"] = value
    return out


def _push_account(args, root, remote, env=None, opener=None, run=subprocess.run):
    """Account rule of the push: git signs in with the company's account, or the push does not happen. GitHub only.
    Returns (git_env, error, note):
      - https remote with the company's token (pr_settings.py): the token is of the company's account
        (open_pr.verify_account - `pr.account`, or push permission without one), and the push signs in with it
        (git_env), never with git's stored credentials;
      - ssh remote with `pr.account`: the key must be greeted as that login (`ssh -T`);
      - `pr.account` set and no way to prove it (no token on https, a login that cannot be read on ssh) = error;
      - nothing to compare with (no account and no token) = a note: the push goes on, as before 2.19.1;
      - the runner's token on a CI runner: the checkout already signs in as the repository being built."""
    if not getattr(args, "company", None):
        return None, None, None
    sdlc, _ = _company_blocks(args)
    pr = sdlc.get("pr") if isinstance(sdlc.get("pr"), dict) else {}
    import github_api
    import open_pr
    url = git(root, "remote", "get-url", remote)[1]
    parsed = github_api.parse_remote(url)
    if not parsed or "github" not in parsed[0]:
        return None, None, None
    host, owner, repo = parsed
    account = str(pr.get("account") or "").strip()
    target = _ssh_target(url)
    if target:
        if not account:
            return None, None, "the account of the SSH key is not checked: set the company's pr.account"
        login = _ssh_login(target, run)
        if not login:
            return None, (f"could not tell which account the SSH key of {target} signs in as (ssh -T): the push does not "
                          f"run with an account it cannot identify - pr.account is '{account}'"), None
        if login.lower() != account.lower():
            return None, (f"the SSH key signs in as '{login}', not as the company's account '{account}' (pr.account): "
                          "use the company's key for this host"), None
        return None, None, None
    try:
        company_id = _company_id(args)
    except Exception:  # noqa: BLE001
        company_id = args.company
    token, source = open_pr.token_source(sdlc, company_id, env)
    if not token:
        if account:
            return None, (f"pr.account is '{account}' but the company has no GitHub token (pr.token, github.token or "
                          f"JARVIS_GITHUB_TOKEN_<ID>): the account git signs in with cannot be proven"), None
        return None, None, "the account git signs in with is not checked: set the company's pr.account and GitHub token"
    if source == "runner":
        return None, None, None
    try:
        open_pr.verify_account(host, owner, repo, token, source, sdlc, opener)
    except open_pr.PrError as e:
        return None, str(e), None
    return _token_env(host, token, env), None, None


def _company_id(args):
    import jarvis_company
    return jarvis_company.resolve(args.company, getattr(args, "config", None))["id"]


def _bases(args, sdlc):
    """Target branches of the pull requests (None = the remote's default branch): --base-branch, else one per target of the
    company's pull request agent or configuration (pr_settings.py), without repeats."""
    if args.base_branch:
        return [args.base_branch]
    pr = sdlc.get("pr") if isinstance(sdlc.get("pr"), dict) else {}
    found = []
    for t in pr.get("targets") or [{"base": str(pr.get("base") or "").strip() or None}]:
        base = (t.get("base") if isinstance(t, dict) else None) or None
        if base not in found:
            found.append(base)
    return found or [None]


def _check_base(args, root, remote):
    """Step 5: the branch merges with the base of EACH pull request (one per target) and, with ci.merged_build, the Build
    passes on each merge. None to go on, or the exit of the script."""
    sdlc, ci = _company_blocks(args)
    for base in _bases(args, sdlc):
        code = _check_one_base(args, root, base, ci)
        if code is not None:
            return code
    return None


def _check_one_base(args, root, base, ci):
    import worktree
    base_ref = worktree.base_ref_for(root, base)
    if not base_ref:
        return None
    worktree.fetch_base(root, base_ref, timeout=min(args.timeout, 120))
    if git(root, "rev-parse", "--verify", "--quiet", base_ref)[0] != 0:
        print(f"  WARN  base {base_ref} not found - conflict with the base not checked")
        return None
    status, detail = worktree.conflicts_with(root, base_ref)
    head = git(root, "rev-parse", "--short", "HEAD")[1]
    if status == "UNKNOWN":
        print(f"  WARN  conflict with {base_ref} not checked (git merge-tree: {detail[0] if detail else '?'}; git 2.38+ needed)")
    elif status == "CONFLICT" and not args.allow_conflict:
        shown = ", ".join(detail[:8]) + (f" and {len(detail) - 8} more" if len(detail) > 8 else "")
        print(f"  ERROR the branch conflicts with {base_ref} in {len(detail)} file(s): {shown} - the pull request could not be "
              "merged and its CI would not run on it. Stop and ask the user: bring the base into the branch (merge or "
              "rebase, a person's decision) and validate again, or publish as it is (--allow-conflict)")
        return finish(5, "CONFLICT", base=base_ref, files=len(detail), head=head)
    elif status == "CONFLICT":
        print(f"  WARN  the branch conflicts with {base_ref} ({len(detail)} file(s)) - published anyway (--allow-conflict)")
    behind = git(root, "rev-list", "--count", f"HEAD..{base_ref}")[1]
    if status == "CLEAN" and ci.get("merged_build") is True and behind not in ("", "0") and not args.no_chain:
        print(f"--- Build on the merge with {base_ref} ({behind} commit(s) of the base the branch does not have) ---")
        import run_gate
        argv = [args.target, "--level", "merged", "--stage", "push", "--root", root, "--base-ref", base_ref]
        for flag in ("company", "project", "base"):
            if getattr(args, flag, None):
                argv += [f"--{flag}", getattr(args, flag)]
        if run_gate.main(argv) != 0:
            print("  ERROR the Build fails on the merge with the base - the pull request's CI would fail: bring the base into "
                  "the branch and fix, or stop and ask the user")
            return finish(1, "BLOCKED", motivo="merged-build", base=base_ref)
    return None


def _plan_dir(args):
    if os.path.isdir(args.target):
        return os.path.abspath(args.target)
    paths = jp.from_args(args, "push_feature")
    try:
        return paths.task(args.target)
    except jp.PathError as e:
        print(f"push_feature: invalid task ID: {e}", file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    p = argparse.ArgumentParser(prog="push_feature.py", description="Publishes the feature's commits after the Validation is approved.")
    p.add_argument("target", help="Task ID (Jira key or slug) or the Plan/<ID_Task> directory")
    p.add_argument("--remote", default=None, help="Target remote (default: the upstream's, else origin)")
    p.add_argument("--allow-protected", action="store_true", help="Publishes to a protected branch (only with the user's authorisation for that branch; never main/master)")
    p.add_argument("--dry-run", action="store_true", help="Shows what would be published and does not publish")
    p.add_argument("--no-chain", action="store_true", help="Does not chain the Validation gate nor the acceptance tests gate")
    p.add_argument("--unattended", action="store_true", help="No person at the keyboard (passed on to the acceptance tests gate)")
    p.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help=f"Timeout of the git push in seconds (default: {DEFAULT_TIMEOUT})")
    p.add_argument("--base-branch", default=None, help="Base of the pull request the conflict check merges with (default: sdlc.pr.base, else the remote's default branch)")
    p.add_argument("--allow-conflict", action="store_true", help="Publishes even when the branch conflicts with the base - only with the user's decision")
    jp.add_arguments(p)
    args = p.parse_args(argv)
    root = os.path.abspath(args.root)

    if not args.no_chain:
        plan_dir = _plan_dir(args)
        print(f"--- chained gate: validate_validation ({plan_dir}) ---")
        import validate_validation
        if validate_validation.main([plan_dir, "--root", root]) != 0:
            print("  ERROR the Validation gate failed - the push only happens with the Validation approved")
            return finish(1, "BLOCKED", motivo="validation")
        print(f"--- chained gate: validate_acceptance ({plan_dir}) ---")
        import validate_acceptance
        chained = [plan_dir, "--root", root] + (["--unattended"] if args.unattended else [])
        for flag in ("company", "project", "base", "group"):
            if getattr(args, flag, None):
                chained += [f"--{flag}", getattr(args, flag)]
        if validate_acceptance.main(chained) != 0:
            print("  ERROR the acceptance tests gate failed - the push only happens with the scenarios passing on HEAD "
                  "(or with the user's decision recorded: validate_acceptance.py --waive)")
            return finish(1, "BLOCKED", motivo="acceptance")

    feature = os.path.basename(os.path.normpath(args.target)) if os.path.isdir(args.target) else args.target
    import worktree
    busy = worktree.guard(root, feature, take_it=False)
    if busy:
        print(f"  ERROR {busy}")
        return finish(1, "BLOCKED", motivo="folder-in-use")
    rc, branch, err = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if rc != 0:
        print(f"  ERROR {root} is not a usable git repository: {err}")
        return finish(1, "BLOCKED", motivo="repositorio")
    if branch == "HEAD":
        print("  ERROR detached HEAD - check out the feature branch before publishing")
        return finish(1, "BLOCKED", motivo="head-destacado")
    rc, dirty, _ = git(root, "status", "--porcelain")
    if rc != 0 or dirty:
        print("  ERROR working tree with uncommitted changes - the push publishes only what the Validation approved")
        return finish(1, "BLOCKED", motivo="arvore-suja")
    head = git(root, "rev-parse", "--short", "HEAD")[1]

    remote, remotes = pick_remote(root, branch, args.remote)
    if not remotes:
        print("  WARN  the repository has no remote configured - nothing to publish")
        _eval_candidates(args)
        return finish(0, "NO_REMOTE", branch=branch, head=head)
    if not remote:
        print(f"  ERROR remote {'`' + args.remote + '` does not exist' if args.remote else 'ambiguous'} (remotes: {', '.join(remotes)}) - pass --remote <name>")
        return finish(2, "BLOCKED", motivo="remoto")

    import pr_settings
    invalid = pr_settings.agent_errors(_company_blocks(args)[0])
    if invalid:
        print("  ERROR the company's pull request agent cannot be used: " + "; ".join(invalid) + " - its rules decide the "
              "targets of the pull request; fix the agent file and run again")
        return finish(1, "BLOCKED", motivo="pr-agent")
    wrong = _wrong_owner(args, root, remote)
    if wrong:
        print(f"  ERROR {wrong}")
        return finish(6, "WRONG_ACCOUNT", branch=branch, remote=remote, head=head)
    push_env, wrong, note = _push_account(args, root, remote)
    if wrong:
        print(f"  ERROR {wrong}")
        return finish(6, "WRONG_ACCOUNT", branch=branch, remote=remote, head=head)
    if note:
        print(f"  WARN  {note}")
    if git_guard.is_forbidden(branch):
        print(f"  ERROR {git_guard.forbidden_message(branch)} - --allow-protected does not apply")
        return finish(3, "FORBIDDEN", branch=branch, remote=remote, head=head)
    if is_protected(branch, remote_default_branch(root, remote)) and not args.allow_protected:
        print(f"  WARN  `{branch}` is a protected branch - a direct push to it needs the user's authorisation (--allow-protected)")
        return finish(3, "PROTECTED", branch=branch, remote=remote, head=head)

    code = _check_base(args, root, remote)
    if code is not None:
        return code

    # Commits ahead of the branch of the same name on the remote (by the local reference; no fetch).
    tracking = f"refs/remotes/{remote}/{branch}"
    has_tracking = git(root, "rev-parse", "--verify", "--quiet", tracking)[0] == 0
    if has_tracking:
        ahead = int(git(root, "rev-list", "--count", f"{tracking}..HEAD")[1] or 0)
        if ahead == 0:
            print(f"  nothing to publish: `{branch}` is already at `{remote}/{branch}`")
            return _confirm_remote(args, root, remote, branch, "UP_TO_DATE")
    else:
        ahead = None  # new branch on the remote

    upstream_remote = git(root, "config", "--get", f"branch.{branch}.remote")[1]
    cmd = ["push"] + ([] if upstream_remote else ["-u"]) + [remote, f"{branch}:{branch}"]
    label = f"{ahead} commit(s)" if ahead is not None else "new branch"
    if args.dry_run:
        print(f"  dry-run: git {' '.join(cmd)} ({label})")
        return finish(0, "DRY_RUN", branch=branch, remote=remote, head=head, commits=ahead)

    rc, out, err = git(root, *cmd, timeout=args.timeout, env_extra=push_env)
    if rc != 0:
        tail = "\n".join((err or out).splitlines()[-6:])
        print(f"  ERROR git {' '.join(cmd)} failed (exit {rc}):\n{tail}")
        print("  do not use --force nor pull/rebase on your own: stop and ask the user")
        return finish(4, "REJECTED", branch=branch, remote=remote, head=head)
    print(f"  published: `{branch}` -> `{remote}/{branch}` ({label}, HEAD {head})")
    return _confirm_remote(args, root, remote, branch, "PUSHED", ahead)


if __name__ == "__main__":
    raise SystemExit(main())
