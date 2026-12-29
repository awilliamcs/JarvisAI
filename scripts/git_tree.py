#!/usr/bin/env python3
"""
git_tree.py - the git tree of the code a command ran on, so that a gate can be tied to the commit that is published.

A gate runs on the working tree, which is usually ahead of HEAD (a task runs its gate and only then commits). The
fingerprint run_gate.py keeps for its cache mixes HEAD with the diff, so the same code before and after its commit
gets two fingerprints. The tree id does not: `content_tree` is the id of the tree a `git add -A && git commit` would
record right now, and `head_tree` the id of the tree of HEAD. When the two are equal, the code is the same, byte for
byte, whatever the commits around it.

`content_tree` works on a copy of the index (GIT_INDEX_FILE), so the real index, the stage and the working tree are
never touched; the copy keeps the stat cache, so only the changed files are read. Files ignored by .gitignore are left
out, exactly as a commit would leave them out.

Not a command: imported by run_gate.py, validate_state.py, push_feature.py and open_pr.py. Standard library only.
"""

import os
import shutil
import subprocess
import tempfile


def _git(root, *args, env=None, timeout=120):
    try:
        p = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "replace").strip()


def head_tree(root):
    """Id of the tree of HEAD; None outside git or with no commit."""
    return _git(root, "rev-parse", "HEAD^{tree}") or None


def head_sha(root):
    """Full id of HEAD; None outside git or with no commit."""
    return _git(root, "rev-parse", "HEAD") or None


def content_tree(root):
    """Id of the tree of the working tree as a commit of everything would record it (tracked changes and untracked
    files that are not ignored). None outside git, or when git refuses."""
    top = _git(root, "rev-parse", "--show-toplevel")
    index = _git(root, "rev-parse", "--git-path", "index")
    if not top or not index:
        return None
    if not os.path.isabs(index):
        index = os.path.join(root, index)
    fd, tmp = tempfile.mkstemp(prefix="jarvis-index-")
    os.close(fd)
    try:
        env = dict(os.environ, GIT_INDEX_FILE=tmp)
        env.pop("GIT_DIR", None)
        env.pop("GIT_WORK_TREE", None)
        if os.path.isfile(index):
            # copy2 keeps the index's mtime: git compares it with the files' mtimes to find the "racily clean" entries
            # (changed in the same instant the index was written, same size). A copy with a new mtime would make git
            # trust their stat data and miss the change.
            shutil.copy2(index, tmp)
        else:  # a repository with no index yet: start from HEAD (or empty)
            os.remove(tmp)
            if head_tree(top) and _git(top, "read-tree", "HEAD", env=env) is None:
                return None
        if _git(top, "add", "-A", env=env) is None:
            return None
        return _git(top, "write-tree", env=env) or None
    finally:
        for path in (tmp, tmp + ".lock"):
            try:
                os.remove(path)
            except OSError:
                pass


def same_code_as_head(root, tree):
    """True when `tree` (a content_tree recorded earlier) is the tree of HEAD."""
    target = head_tree(root)
    return bool(tree) and bool(target) and tree == target
