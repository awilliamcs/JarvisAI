#!/usr/bin/env python3
"""
git_guard.py - the rules of Jarvis IA that no company agent, configuration or answer overrides.

  R1  never merge a pull request, never approve one, never turn on auto-merge: the merge is always a person's.
  R2  never merge, commit or push straight into `main` or `master` - not even with the user's authorisation
      (`push_feature.py --allow-protected` does not reach them). A pull request whose target is main/master is fine:
      a person merges it.

Where they hold:
  - push_feature.py refuses main/master as the feature's branch (`result=FORBIDDEN`), worktree.py and open_pr.py refuse a
    branch pattern that resolves to them;
  - jarvis-sdlc takes a snapshot of main/master (the local branches and the remote-tracking ones a push updates) before
    each agent stage and fails the card when one of them moved to the card's work (`stop=main-moved`), and checks that
    the card's pull request was not merged by a stage (`stop=pr-merged`): the tools it drives have no hooks;
  - no script of Jarvis calls the merge, approval or auto-merge of a pull request (scripts/tests/test_merge_guard.py).

Standard library only.
"""

import os
import re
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


if __name__ == "__main__":
    print(__doc__)
