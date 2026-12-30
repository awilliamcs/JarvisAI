#!/usr/bin/env python3
"""
git_guard.py - the rules of Jarvis IA that no company agent, configuration or answer overrides.

  R1  never merge a pull request, never approve one, never turn on auto-merge: the merge is always a person's.
  R2  never merge, commit or push straight into `main` or `master` - not even with the user's authorisation
      (`push_feature.py --allow-protected` does not reach them). A pull request whose target is main/master is fine:
      a person merges it.

Where they hold:
  - the PreToolUse hook of the skills and agents (`git_guard.py hook`, next to the RTK one) denies the Bash/PowerShell
    command that breaks R1 or R2 - in Claude Code with a `deny` decision, in Codex (`hook codex`) with exit 2;
  - push_feature.py refuses main/master as the feature's branch (`result=FORBIDDEN`), worktree.py and open_pr.py refuse a
    branch pattern that resolves to them;
  - jarvis-sdlc takes a snapshot of main/master (the local branches and the remote-tracking ones a push updates) before
    each agent stage and fails the card when one of them moved to the card's work (`stop=main-moved`), and checks that
    the card's pull request was not merged by a stage (`stop=pr-merged`): the tools it drives have no hooks;
  - no script of Jarvis calls the merge, approval or auto-merge of a pull request (scripts/tests/test_merge_guard.py).

Standard library only.
"""

import json
import os
import re
import shlex
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

FORBIDDEN_BRANCHES = ("main", "master")


def _git(root, *argv, timeout=30):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        out = subprocess.run(["git", "-C", root] + list(argv), capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=timeout, env=env)
    except (subprocess.TimeoutExpired, OSError):
        return 1, ""
    return out.returncode, out.stdout.strip()


def short_name(ref):
    """`main` from `main`, `refs/heads/main`, `origin/main`, `refs/remotes/origin/main` or `+refs/heads/main`."""
    name = str(ref or "").strip().lstrip("+")
    for prefix in ("refs/heads/", "refs/remotes/"):
        if name.startswith(prefix):
            name = name[len(prefix):]
            if prefix == "refs/remotes/":
                name = name.partition("/")[2]
    return name


def is_forbidden(branch, remote_prefixed=False):
    """True when the branch is main or master (R2). remote_prefixed: `branch` may be `<remote>/<name>`."""
    name = short_name(branch)
    if remote_prefixed and "/" in name:
        name = name.partition("/")[2]
    return name.lower() in FORBIDDEN_BRANCHES


def forbidden_message(branch):
    return (f"`{branch}` is main/master: Jarvis never commits, merges nor pushes straight into it, with or without "
            "authorisation - the feature lives on a branch of its own and reaches main/master only through a pull "
            "request a person merges")


# --------------------------------------------------------------------------- snapshot of main/master (jarvis-sdlc)

def snapshot(root):
    """{ref: sha} of main/master in the repository: the local branches and the remote-tracking ones
    (`refs/remotes/<remote>/main|master`, which a `git push` to them updates). No network. {} outside a git repository."""
    if not root or _git(root, "rev-parse", "--git-dir")[0] != 0:
        return {}
    patterns = [f"refs/heads/{n}" for n in FORBIDDEN_BRANCHES] + [f"refs/remotes/*/{n}" for n in FORBIDDEN_BRANCHES]
    rc, out = _git(root, "for-each-ref", "--format=%(refname) %(objectname)", *patterns)
    found = {}
    for line in (out.splitlines() if rc == 0 else []):
        parts = line.split()
        if len(parts) == 2:
            found[parts[0]] = parts[1]
    return found


def _ancestor(root, a, b):
    """True when commit `a` is `b` or an ancestor of it."""
    return _git(root, "merge-base", "--is-ancestor", a, b)[0] == 0


def _carries_card(root, head, old, new):
    """True when main/master moved to a commit that carries the card's own work: the new commit is known here, the card's
    HEAD is in it, and the HEAD was not in the old one (it has commits of its own). A main that moved with other people's
    work (a pull in the main checkout, a colleague's merge on the remote) is not the card's doing."""
    if not head or not new or _git(root, "cat-file", "-e", f"{new}^{{commit}}")[0] != 0:
        return False
    return _ancestor(root, head, new) and not (old and _ancestor(root, head, old))


def moved(root, before):
    """[(ref, before, after)] of main/master that the card moved since `before` (snapshot): moved to a commit that carries
    the card's HEAD, or deleted."""
    if not before:
        return []
    after = snapshot(root)
    rc, head = _git(root, "rev-parse", "HEAD")
    head = head if rc == 0 else ""
    changes = []
    for ref, sha in sorted(before.items()):
        now = after.get(ref)
        if now == sha:
            continue
        if now is None or _carries_card(root, head, sha, now):
            changes.append((ref, sha, now))
    return changes


def describe(changes):
    return "; ".join(f"{ref}: {old[:12]} -> {(new or '(deleted)')[:12]}" for ref, old, new in changes)


# --------------------------------------------------------------------------- the hook: commands that break R1 or R2

# R1 - the merge, the approval and the auto-merge of a pull request, by any client
R1_PATTERNS = [
    (re.compile(r"\bgh\s+pr\s+merge\b"), "merges a pull request (gh pr merge)"),
    (re.compile(r"\bgh\s+pr\s+review\b[^|;&\n]*\s(--approve|-a)\b"), "approves a pull request (gh pr review --approve)"),
    (re.compile(r"/pulls/\d+/merge\b|/pulls/\{[^}]*\}/merge\b|/pulls/:\w+/merge\b"), "calls the merge endpoint of a pull request"),
    (re.compile(r"\b(mergePullRequest|enablePullRequestAutoMerge)\b"), "merges a pull request or turns on its auto-merge (GraphQL)"),
    (re.compile(r"\bauto_merge\b|--auto\b(?=[^|;&\n]*\bmerge\b)"), "turns on the auto-merge of a pull request"),
    (re.compile(r"[\"']?event[\"']?\s*[:=]\s*[\"']?APPROVE\b"), "approves a pull request (review event APPROVE)"),
    (re.compile(r"\bglab\s+mr\s+(merge|approve)\b"), "merges or approves a merge request (glab)"),
    (re.compile(r"\baz\s+repos\s+pr\s+(update|set-vote)\b[^|;&\n]*(--auto-complete|--status\s+completed|--vote\s+approve)"),
     "completes or approves a pull request (az repos)"),
]
# git subcommands that write into the branch that is checked out
WRITES_CURRENT = ("commit", "merge", "cherry-pick", "revert", "am")
SEPARATORS = re.compile(r"\s*(?:&&|\|\||;|\||\n)\s*")


def _current_branch(cwd):
    rc, out = _git(cwd or ".", "rev-parse", "--abbrev-ref", "HEAD", timeout=5)
    return out if rc == 0 and out and out != "HEAD" else None


def _split(segment):
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def _git_call(words):
    """(dir from -C or None, subcommand, its arguments) of a `git ...` call; None when the words are not one."""
    if not words:
        return None
    head = os.path.basename(words[0]).lower()
    if head not in ("git", "git.exe"):
        return None
    i, folder = 1, None
    while i < len(words) and words[i].startswith("-"):
        opt = words[i]
        if opt in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") and i + 1 < len(words):
            if opt == "-C":
                folder = words[i + 1] if folder is None or os.path.isabs(words[i + 1]) else os.path.join(folder, words[i + 1])
            i += 2
            continue
        i += 1
    if i >= len(words):
        return None
    return folder, words[i], words[i + 1:]


def _push_targets(args, current):
    """Branches a `git push` writes on the remote (short names); ["*"] for --all/--mirror."""
    if any(a in ("--all", "--mirror") for a in args):
        return ["*"]
    positional, deleting, skip = [], False, False
    for a in args:
        if skip:
            skip = False
            continue
        if a in ("-o", "--push-option", "--repo", "--receive-pack", "--exec"):
            skip = True
            continue
        if a in ("-d", "--delete"):
            deleting = True
            continue
        if a.startswith("-"):
            continue
        positional.append(a)
    refspecs = positional[1:]
    if not refspecs:
        return [current] if current else []
    targets = []
    for spec in refspecs:
        spec = spec.lstrip("+")
        if deleting or ":" not in spec:
            dst = spec
        else:
            dst = spec.split(":", 1)[1]
        if dst in ("HEAD", "@"):
            dst = current or dst
        targets.append(short_name(dst))
    return targets


def _switch_target(args):
    """Branch a `git checkout/switch` moves to (the new one with -b/-c/-B/-C), or None (files, `--`, nothing)."""
    if "--" in args:
        return None
    for i, a in enumerate(args):
        if a in ("-b", "-B", "-c", "-C", "--orphan") and i + 1 < len(args):
            return args[i + 1]
    positional = [a for a in args if not a.startswith("-")]
    return positional[0] if len(positional) == 1 else None


def check_command(command, cwd=None):
    """The reason the command breaks R1 or R2, or None. Only what is clear is denied: a command it cannot read passes."""
    text = str(command or "")
    for pattern, what in R1_PATTERNS:
        if pattern.search(text):
            return (f"Jarvis never {what}: the merge and the approval of a pull request are always a person's "
                    "(a rule above any company agent, configuration or answer)")
    folder, switched = cwd, None   # switched: the branch a `git checkout/switch` earlier in the same command moved to
    for segment in SEPARATORS.split(text):
        words = _split(segment.strip())
        if not words:
            continue
        if words[0].lower() in ("cd", "set-location", "sl", "pushd") and len(words) > 1:
            target = words[-1]
            folder = target if os.path.isabs(target) or not folder else os.path.join(folder, target)
            continue
        call = _git_call(words)
        if not call:
            continue
        sub_dir, sub, args = call
        where = sub_dir if sub_dir and (os.path.isabs(sub_dir) or not folder) else (os.path.join(folder, sub_dir) if sub_dir else folder)
        if sub in ("checkout", "switch"):
            target = _switch_target(args)
            if target:
                switched = target
            continue
        if sub in WRITES_CURRENT:
            if sub == "merge" and any(a in ("--abort", "--quit") for a in args):
                continue
            branch = switched or _current_branch(where)
            if branch and is_forbidden(branch):
                return f"`git {sub}` on {forbidden_message(branch)}"
        elif sub == "push":
            current = switched or _current_branch(where)
            for dst in _push_targets(args, current):
                if dst == "*" or is_forbidden(dst):
                    shown = "every branch (--all/--mirror)" if dst == "*" else dst
                    return f"`git push` to {shown}: " + forbidden_message(shown if dst != "*" else "main/master")
        elif sub == "branch" and any(a in ("-f", "--force", "-M", "-C") for a in args):
            if any(is_forbidden(a) for a in args if not a.startswith("-")):
                return "`git branch -f` over " + forbidden_message("main/master")
        elif sub == "update-ref":
            if any(is_forbidden(a) for a in args if a.startswith("refs/heads/")):
                return "`git update-ref` over " + forbidden_message("main/master")
    return None


def cmd_hook(tool="claude", stdin=None, out=None, err=None):
    """PreToolUse: denies the Bash/PowerShell command that breaks R1 or R2. Claude Code: a `deny` decision on stdout (exit
    0 - the command of the skill ends in `; true`). Codex: exit 2 with the reason on stderr. Anything it cannot read
    passes: the hook never gets in the way of a command it does not understand."""
    out, err = out or sys.stdout, err or sys.stderr
    try:
        if stdin is None:
            from stdin_text import read_stdin
            raw = read_stdin()
        else:
            raw = stdin
        payload = json.loads(raw or "{}")
        if not isinstance(payload, dict):
            return 0
        name = str(payload.get("tool_name") or "")
        if name not in ("Bash", "PowerShell", "shell", "local_shell", "exec_command"):
            return 0
        tool_input = payload.get("tool_input") or {}
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        if isinstance(command, list):
            command = " ".join(str(c) for c in command)
        reason = check_command(command, payload.get("cwd") or None)
    except Exception:  # noqa: BLE001
        return 0
    if not reason:
        return 0
    if tool == "codex":
        err.write(reason + "\n")
        return 2
    out.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
    return 0


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog="git_guard.py", description="The rules of Jarvis no agent overrides (R1, R2).")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("hook", help="PreToolUse of the skills and agents (payload on stdin); `hook codex` for Codex")
    sp.add_argument("tool", nargs="?", choices=["codex", "antigravity"], default=None)
    sp = sub.add_parser("check", help="prints the reason a command is denied (exit 1), or nothing (exit 0)")
    sp.add_argument("command")
    sp.add_argument("--cwd", default=None)
    args = p.parse_args(argv)
    if args.cmd == "hook":
        if args.tool == "antigravity":
            return 0
        return cmd_hook(args.tool or "claude")
    reason = check_command(args.command, args.cwd)
    if reason:
        print(reason)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
