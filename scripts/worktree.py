#!/usr/bin/env python3
"""
worktree.py - one worktree per feature, and a lock per working folder, so that sessions and tasks running at the same
time on one machine never share a working tree.

Two sessions in one folder share the index, the working tree and HEAD: the `{changed}` slice of one gate picks up the
other's files, a commit takes the other's stage, a mutation of the Verifier's sensor dirties the other's tree and the
push refuses an unclean tree. A worktree gives each feature its own folder and its own branch, over one repository.

  ensure <ID>   the feature's branch in a worktree of its own, outside the repository (`<dir>/<ID>`), created from the
                base when it does not exist; reused when it does. Takes the folder's lock for the feature. Prints the
                folder: every command of the feature runs there from now on (`--root <path>`).
                `result=CREATED | EXISTING | MAIN | DISABLED path=<folder> branch=<branch>`
                  MAIN      the branch is already checked out in the main checkout (a feature started before the
                            worktrees): it goes on there
                  DISABLED  `worktree.enabled = false`: the feature runs in --root itself (the lock still applies)
  remove <ID>   removes the feature's worktree when nothing in it is uncommitted (the branch stays) and frees its lock.
                `result=REMOVED | KEPT | NONE`
  lock <ID>     takes (or refreshes) the lock of --root for the feature. `result=LOCKED | BUSY`
  unlock <ID>   frees the lock of --root when it belongs to the feature (`--force`: whatever feature holds it).
                `result=UNLOCKED | NONE | BUSY`
  status        who holds the lock of --root. `result=FREE | LOCKED feature=<ID> since=<ts>`

The lock is a file in the git directory of the working folder (`.git/jarvis-feature.lock`, or the linked worktree's
own git directory): never versioned, never seen by `git status`, one per folder. run_gate.py takes it on the feature's
first gate and refreshes it on every gate; run_gate.py, check_commit.py and push_feature.py refuse to work for another
feature in a folder whose lock is held; push_feature.py frees it once the feature is published. A lock nobody refreshed
for LOCK_STALE_HOURS hours (JARVIS_LOCK_STALE_HOURS) belongs to a session that is gone and is taken over.

Configuration (`companies[].worktree`, every field optional - also read by jarvis-sdlc when `sdlc.worktree` is null):
  enabled  null/true = one worktree per feature (the default); false = the feature runs in the repository itself
  dir      folder of the worktrees, outside the repository; relative = from the repository's parent
           (null = <repository>-worktrees)
  branch   name of the feature's branch, with `{key}` (null = feature/{key})

Usage:
  python3 <jarvis-root>/scripts/worktree.py ensure <ID_Task> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/worktree.py remove <ID_Task> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/worktree.py lock|unlock <ID_Task> --root <folder> [--force]
  python3 <jarvis-root>/scripts/worktree.py status --root <folder>

Exit code: 0 ok · 3 cannot proceed (BUSY, FAILED, DIRTY) · 2 configuration. Standard library only.
"""

import argparse
import datetime
import json
import os
import re
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from push_feature import git, is_protected, pick_remote, remote_default_branch  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_BRANCH = "feature/{key}"
LOCK_FILE = "jarvis-feature.lock"
LOCK_STALE_HOURS = 12
ENV_STALE = "JARVIS_LOCK_STALE_HOURS"


class WorktreeError(Exception):
    def __init__(self, result, message):
        super().__init__(message)
        self.result = result


# --------------------------------------------------------------------------- settings and paths

def settings(block):
    """The `worktree` block of the company: {"enabled", "dir", "branch"} (true/false alone sets `enabled`)."""
    if isinstance(block, bool):
        block = {"enabled": block}
    raw = block if isinstance(block, dict) else {}
    folder = str(raw.get("dir") or "").strip() or None
    pattern = str(raw.get("branch") or "").strip() or DEFAULT_BRANCH
    return {"enabled": raw.get("enabled") is not False, "dir": folder, "branch": pattern}


def branch_name(pattern, key):
    pattern = str(pattern or "").strip() or DEFAULT_BRANCH
    if "{key}" not in pattern:
        raise WorktreeError("FAILED", f"the branch pattern '{pattern}' has no {{key}}: every feature needs its own branch")
    name = pattern.replace("{key}", str(key))
    if git(".", "check-ref-format", "--branch", name)[0] != 0:
        raise WorktreeError("FAILED", f"'{name}' is not a valid branch name")
    return name


def real(path):
    """The path as the file system names it: realpath also expands a Windows short name (C:\\Users\\RUNNER~1), which
    git never prints - abspath alone would see two names of one folder as two folders."""
    return os.path.normcase(os.path.normpath(os.path.realpath(path)))


def same(a, b):
    return real(a) == real(b)


def inside(path, folder):
    path, folder = real(path), real(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def main_checkout(root):
    import jarvis_paths as jp
    return jp.repo_root(root) or os.path.abspath(root)


def path_for(root, folder_setting, key, setting_name="worktree.dir"):
    """Folder of a feature's worktree: <dir>/<key>, where dir defaults to `<parent of the repository>/<repository>-worktrees`.
    A relative `dir` is taken from the parent of the repository. Never inside the repository: the main checkout would
    see every feature's tree as untracked files."""
    main = main_checkout(root)
    parent, name = os.path.dirname(main), os.path.basename(os.path.normpath(main))
    folder = os.path.abspath(os.path.join(parent, os.path.expanduser(folder_setting or f"{name}-worktrees")))
    if inside(folder, main):
        raise WorktreeError("FAILED", f"{setting_name} ({folder}) is inside the repository: put the worktrees outside it")
    slug = re.sub(r"[^\w.-]", "-", str(key)).strip("-") or "feature"
    return os.path.join(folder, slug)


def listing(main):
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


def _default_start(main, remote):
    base = remote_default_branch(main, remote) if remote else None
    return f"{remote}/{base}" if base else "HEAD"


def interactive_start(main, remote):
    """Where a new feature branch starts in an interactive session: the branch the main checkout is on, when it is a
    base branch (main, develop, release/*...) - its remote copy when there is one, fresher than the local -; the
    remote's default branch otherwise (the main checkout is on another feature: never start from it)."""
    current = git(main, "rev-parse", "--abbrev-ref", "HEAD")[1]
    default = remote_default_branch(main, remote) if remote else None
    if current and current != "HEAD" and is_protected(current, default):
        if remote and git(main, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{current}")[0] == 0:
            return f"{remote}/{current}"
        return current
    return _default_start(main, remote)


def ensure(root, key, branch, folder_setting=None, start=None, setting_name="worktree.dir"):
    """Puts the feature's branch in a worktree of its own. Returns (CREATED | EXISTING | MAIN, path, branch).

    start: where a new branch starts (None = the remote's default branch, else HEAD); a callable gets (main, remote).
    MAIN: the branch is already checked out in the main checkout (a run before the worktrees were turned on); the
    feature goes on there instead of failing - git refuses one branch in two trees. The main checkout's own state is
    never touched, so it does not need to be clean."""
    main = main_checkout(root)
    path = path_for(main, folder_setting, key, setting_name)
    for tree, name in listing(main).items():
        if name != branch:
            continue
        if same(tree, path):
            return "EXISTING", path, branch
        if same(tree, main):
            return "MAIN", main, branch
        raise WorktreeError("FAILED", f"the branch '{branch}' is checked out in another worktree ({tree}): remove it or set "
                                      f"{setting_name} to that folder's parent")
    if os.path.exists(path) and os.listdir(path):
        raise WorktreeError("FAILED", f"{path} exists and is not the worktree of '{branch}': move it away")
    git(main, "worktree", "prune")
    head = git(main, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(main, head, None)
    if remote:
        git(main, "fetch", "--quiet", remote, timeout=120)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if git(main, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch)[0] == 0:
        rc, _, err = git(main, "worktree", "add", path, branch, timeout=300)
        result = "EXISTING"
    elif remote and git(main, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{branch}")[0] == 0:
        rc, _, err = git(main, "worktree", "add", "--track", "-b", branch, path, f"{remote}/{branch}", timeout=300)
        result = "EXISTING"
    else:
        point = start(main, remote) if callable(start) else (start or _default_start(main, remote))
        rc, _, err = git(main, "worktree", "add", "--no-track", "-b", branch, path, point, timeout=300)
        result = "CREATED"
    if rc != 0:
        raise WorktreeError("FAILED", f"could not create the worktree of '{branch}' in {path}: {err}")
    return result, path, branch


def remove(root, key, folder_setting=None, setting_name="worktree.dir"):
    """Removes a feature's worktree when it has nothing uncommitted (the branch stays).
    Returns REMOVED, KEPT (uncommitted changes - a person looks) or NONE."""
    main = main_checkout(root)
    path = path_for(main, folder_setting, key, setting_name)
    if not any(same(tree, path) for tree in listing(main)):
        return "NONE"
    if git(path, "status", "--porcelain")[1]:
        return "KEPT"
    rc, _, err = git(main, "worktree", "remove", path, timeout=120)
    if rc != 0:
        raise WorktreeError("FAILED", f"could not remove the worktree {path}: {err}")
    git(main, "worktree", "prune")
    return "REMOVED"


# --------------------------------------------------------------------------- the lock of a working folder

def _now():
    return datetime.datetime.now().replace(microsecond=0)


def lock_path(root):
    """The lock file of the working folder (in its own git directory); None outside git."""
    rc, out, _ = git(root, "rev-parse", "--git-dir")
    if rc != 0 or not out:
        return None
    gdir = out if os.path.isabs(out) else os.path.join(root, out)
    return os.path.join(gdir, LOCK_FILE)


def read_lock(root):
    """The lock of the folder ({feature, since, touched, host, pid}) or None."""
    path = lock_path(root)
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and data.get("feature") else None
    except (OSError, ValueError):
        return None


def _stale_hours():
    try:
        return float(os.environ.get(ENV_STALE) or LOCK_STALE_HOURS)
    except ValueError:
        return float(LOCK_STALE_HOURS)


def is_stale(lock, now=None):
    try:
        touched = datetime.datetime.fromisoformat(str(lock.get("touched") or lock.get("since")))
    except ValueError:
        return True
    return ((now or _now()) - touched).total_seconds() > _stale_hours() * 3600


def _same_feature(a, b):
    return str(a or "").strip().upper() == str(b or "").strip().upper()


def holder(root, feature):
    """The lock of the folder when another feature holds it (and it is not stale); None when the folder is free for
    `feature`."""
    lock = read_lock(root)
    if not lock or _same_feature(lock.get("feature"), feature) or is_stale(lock):
        return None
    return lock


def take(root, feature):
    """Takes or refreshes the lock for the feature. Raises WorktreeError(BUSY) when another feature holds it. Returns
    the previous lock when a stale one was taken over, else None."""
    path = lock_path(root)
    if not path:
        return None
    lock = read_lock(root)
    other = holder(root, feature)
    if other:
        raise WorktreeError("BUSY", busy_message(other, feature))
    stale = lock if lock and not _same_feature(lock.get("feature"), feature) else None
    now = _now().isoformat()
    own = lock if lock and not stale else None
    since = own.get("since") if own else now
    data = {"feature": str(own.get("feature")) if own else str(feature), "since": since, "touched": now, "host": socket.gethostname(), "pid": os.getpid()}
    import file_lock
    file_lock.atomic_write(path, json.dumps(data) + "\n")
    return stale


def release(root, feature, force=False):
    """UNLOCKED, NONE (no lock) or BUSY (another feature holds it and force is off)."""
    lock = read_lock(root)
    if not lock:
        return "NONE"
    if not force and not _same_feature(lock.get("feature"), feature):
        return "BUSY"
    try:
        os.remove(lock_path(root))
    except OSError:
        return "NONE"
    return "UNLOCKED"


def busy_message(lock, feature):
    return (f"this working folder is in use by feature {lock.get('feature')} (since {lock.get('since')}, last gate "
            f"{lock.get('touched')}, {lock.get('host')}): {feature} cannot share its tree. Work in the feature's own "
            f"worktree (worktree.py ensure {feature} --company <id> --root <repository>); if {lock.get('feature')} was "
            f"abandoned, free the folder with worktree.py unlock {lock.get('feature')} --root <folder>")


def guard(root, feature, take_it=True):
    """For the scripts that act on a folder for a feature (run_gate, check_commit, push_feature): None when the folder
    is free for it (taking or refreshing the lock when take_it), else the message of why not. Never raises."""
    try:
        if take_it:
            take(root, feature)
            return None
        other = holder(root, feature)
        return busy_message(other, feature) if other else None
    except WorktreeError as e:
        return str(e)
    except Exception:  # noqa: BLE001  (a lock that cannot be written never stops the work)
        return None


# --------------------------------------------------------------------------- CLI

def company_settings(company_id, config=None):
    import card_ready
    import jarvis_company
    _, cfg, _ = jarvis_company.load(config)
    company = jarvis_company.resolve(company_id, config)
    return settings(card_ready.company_block(cfg, company["id"], "worktree"))


def finish(code, result, **fields):
    extra = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
    print(f"result={result}" + (f" {extra}" if extra else ""))
    return code


def main(argv=None):
    import jarvis_company
    import jarvis_paths as jp
    p = argparse.ArgumentParser(prog="worktree.py", description="One worktree per feature and a lock per working folder.")
    p.add_argument("action", choices=("ensure", "remove", "lock", "unlock", "status"))
    p.add_argument("key", nargs="?", default=None)
    p.add_argument("--force", action="store_true", help="unlock: frees the lock whatever feature holds it")
    jp.add_arguments(p)
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    root = os.path.abspath(args.root)
    if args.action != "status" and not args.key:
        print(f"worktree.py: {args.action} needs the ID of the feature", file=sys.stderr)
        return 2
    if args.config:
        os.environ[jarvis_company.ENV_CONFIG] = os.path.abspath(args.config)
    try:
        if args.action == "status":
            lock = read_lock(root)
            if not lock:
                return finish(0, "FREE")
            return finish(0, "LOCKED", feature=lock.get("feature"), since=lock.get("since"), touched=lock.get("touched"),
                          stale="yes" if is_stale(lock) else None)
        if args.action == "lock":
            stale = take(root, args.key)
            if stale:
                print(f"  WARN  took over the stale lock of {stale.get('feature')} (last gate {stale.get('touched')})")
            return finish(0, "LOCKED", feature=args.key)
        if args.action == "unlock":
            result = release(root, args.key, args.force)
            if result == "BUSY":
                print(f"  {busy_message(read_lock(root), args.key)}")
                return finish(3, result)
            return finish(0, result)
        if not args.company:
            print("worktree.py: --company is required", file=sys.stderr)
            return 2
        try:
            cfg = company_settings(args.company, args.config)
        except jarvis_company.ConfigError as e:
            print(f"worktree.py: {e}", file=sys.stderr)
            return 2
        if args.action == "remove":
            # the lock lives in the worktree's own git directory: it goes away with the worktree
            return finish(0, remove(root, args.key, cfg["dir"]) if cfg["enabled"] else "NONE")
        if not cfg["enabled"]:
            stale = take(root, args.key)
            if stale:
                print(f"  WARN  took over the stale lock of {stale.get('feature')} (last gate {stale.get('touched')})")
            branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
            return finish(0, "DISABLED", path=root, branch=branch)
        result, path, branch = ensure(root, args.key, branch_name(cfg["branch"], args.key), cfg["dir"], interactive_start)
        stale = take(path, args.key)
        if stale:
            print(f"  WARN  took over the stale lock of {stale.get('feature')} (last gate {stale.get('touched')})")
        if result == "CREATED":
            print(f"  worktree of {args.key} created in {path} (branch {branch}): every command of the feature runs there now")
        return finish(0, result, path=path, branch=branch)
    except WorktreeError as e:
        print(f"worktree.py: {e}", file=sys.stderr)
        return finish(3, e.result)


if __name__ == "__main__":
    raise SystemExit(main())
