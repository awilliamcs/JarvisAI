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
  list          the worktrees of the repository of --root, one line each: folder, branch, lock holder, uncommitted
                changes and whether the branch is already in the base. `result=LISTED count=<n>`
  prune         `git worktree prune`, then removes the worktrees in the worktrees folder that are done: nothing
                uncommitted, the branch already in the base of the pull requests and no live lock (the branches stay).
                --dry-run only lists them. `result=PRUNED removed=<n>`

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
  copy     files that git does not carry and the project needs to run (`.env`, `.env.local`, `appsettings.Development.json`):
           glob patterns relative to the repository, copied from the main checkout into a new worktree (never
           overwriting); a new worktree has only what is versioned
  setup    command that prepares a new worktree (install the dependencies: `npm ci`, `uv sync`, `dotnet restore`), run in
           it right after it is created: a text, or {"<repository name>": "<command>", "*": "<default>"}. A setup that
           fails is a warning - the first gate shows what is missing

Usage:
  python3 <jarvis-root>/scripts/worktree.py ensure <ID_Task> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/worktree.py remove <ID_Task> --company <id> --root <repository>
  python3 <jarvis-root>/scripts/worktree.py lock|unlock <ID_Task> --root <folder> [--force]
  python3 <jarvis-root>/scripts/worktree.py status --root <folder>
  python3 <jarvis-root>/scripts/worktree.py list --root <repository>
  python3 <jarvis-root>/scripts/worktree.py prune --company <id> --root <repository> [--dry-run]

Exit code: 0 ok · 3 cannot proceed (BUSY, FAILED, DIRTY) · 2 configuration. Standard library only.
"""

import argparse
import datetime
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile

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
    """The `worktree` block of the company: {"enabled", "dir", "branch", "copy", "setup"} (true/false alone sets `enabled`)."""
    if isinstance(block, bool):
        block = {"enabled": block}
    raw = block if isinstance(block, dict) else {}
    folder = str(raw.get("dir") or "").strip() or None
    pattern = str(raw.get("branch") or "").strip() or DEFAULT_BRANCH
    copy = raw.get("copy")
    copy = [str(c).strip() for c in copy if str(c).strip()] if isinstance(copy, list) else []
    setup = raw.get("setup")
    setup = setup if isinstance(setup, dict) else (str(setup).strip() if isinstance(setup, str) and setup.strip() else None)
    return {"enabled": raw.get("enabled") is not False, "dir": folder, "branch": pattern, "copy": copy, "setup": setup}


def branch_name(pattern, key):
    pattern = str(pattern or "").strip() or DEFAULT_BRANCH
    if "{key}" not in pattern:
        raise WorktreeError("FAILED", f"the branch pattern '{pattern}' has no {{key}}: every feature needs its own branch")
    name = pattern.replace("{key}", str(key))
    if git(".", "check-ref-format", "--branch", name)[0] != 0:
        raise WorktreeError("FAILED", f"'{name}' is not a valid branch name")
    import git_guard
    if git_guard.is_forbidden(name):
        raise WorktreeError("FAILED", git_guard.forbidden_message(name))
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


# --------------------------------------------------------------------------- preparing a new worktree

SETUP_TIMEOUT = 1800


def setup_command(setup, repo_name):
    """The setup command for the repository: the text itself, or the dict's entry for the repository (else "*")."""
    if isinstance(setup, dict):
        value = setup.get(repo_name) or setup.get("*")
        return str(value).strip() if value else None
    return setup or None


def prepare(path, main, cfg, log=print):
    """A new worktree gets the files git does not carry (`copy`) and runs the `setup` command. Returns a list of
    warnings; never raises: a missing dependency shows up in the first gate anyway."""
    warnings = []
    for pattern in cfg.get("copy") or []:
        for source in glob.glob(os.path.join(main, pattern), recursive=True):
            if not os.path.isfile(source) or not inside(source, main):
                continue
            target = os.path.join(path, os.path.relpath(source, main))
            if os.path.exists(target):
                continue
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(source, target)
                log(f"  copied {os.path.relpath(source, main)} into the worktree")
            except OSError as e:
                warnings.append(f"could not copy {source}: {e}")
    command = setup_command(cfg.get("setup"), os.path.basename(os.path.normpath(main)))
    if command:
        log(f"  setup of the worktree: {command}")
        try:
            p = subprocess.run(command, shell=True, cwd=path, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=SETUP_TIMEOUT)
            if p.returncode != 0:
                tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-8:])
                warnings.append(f"the setup of the worktree exited with {p.returncode}:\n{tail}")
        except (OSError, subprocess.SubprocessError) as e:
            warnings.append(f"the setup of the worktree did not run: {e}")
    return warnings


# --------------------------------------------------------------------------- the merge with the base, in a throwaway tree

def base_ref_for(root, branch=None):
    """`<remote>/<branch>` of the base a pull request goes to: `branch` when given, else the remote's default branch.
    None without a remote."""
    head = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, head, None)
    if not remote:
        return None
    name = branch or remote_default_branch(root, remote)
    return f"{remote}/{name}" if name else None


def fetch_base(root, base_ref, timeout=120):
    remote, _, name = str(base_ref).partition("/")
    if remote and name:
        git(root, "fetch", "--quiet", remote, name, timeout=timeout)


def conflicts_with(root, base_ref):
    """("CLEAN" | "CONFLICT" | "UNKNOWN", [conflicted files] or the reason) of merging HEAD with base_ref, computed
    without touching any tree (`git merge-tree --write-tree`, git 2.38+)."""
    rc, out, err = git(root, "merge-tree", "--write-tree", "--name-only", "--no-messages", "HEAD", base_ref, timeout=120)
    if rc == 0:
        return "CLEAN", []
    if rc == 1:
        lines = [ln.strip() for ln in out.splitlines()[1:] if ln.strip()]
        return "CONFLICT", sorted(set(lines))
    return "UNKNOWN", [(err or out or f"exit {rc}").splitlines()[0][:200] if (err or out) else f"exit {rc}"]


def merged_checkout(root, base_ref, cfg=None, log=print):
    """A throwaway detached worktree with HEAD merged with base_ref - what the pull request's CI builds. Returns its
    folder; drop_checkout removes it. Raises WorktreeError(CONFLICT) when the merge does not apply."""
    folder = tempfile.mkdtemp(prefix="jarvis-merged-")
    rc, _, err = git(root, "worktree", "add", "--detach", folder, "HEAD", timeout=300)
    if rc != 0:
        shutil.rmtree(folder, ignore_errors=True)
        raise WorktreeError("FAILED", f"could not create the merge tree in {folder}: {err}")
    rc, out, err = git(folder, "-c", "user.name=jarvis", "-c", "user.email=jarvis@localhost", "merge", "--no-edit",
                       "--no-ff", "--quiet", base_ref, timeout=300)
    if rc != 0:
        drop_checkout(root, folder)
        raise WorktreeError("CONFLICT", f"HEAD does not merge cleanly with {base_ref}: {(err or out)[:300]}")
    for w in prepare(folder, main_checkout(root), cfg or {}, log):
        log(f"  WARN  {w}")
    return folder


def catch_up(path, base_ref):
    """Brings a branch that has no commits of its own up to its base (a card planned days before its development
    starts would otherwise be built on an old base). UPDATED, CURRENT, OWN_COMMITS (the branch has work: never
    touched), DIRTY (uncommitted changes) or NONE (no base)."""
    if not base_ref or git(path, "rev-parse", "--verify", "--quiet", base_ref)[0] != 0:
        return "NONE"
    if git(path, "status", "--porcelain")[1]:
        return "DIRTY"
    if git(path, "rev-list", "--count", f"{base_ref}..HEAD")[1] not in ("", "0"):
        return "OWN_COMMITS"
    if git(path, "rev-list", "--count", f"HEAD..{base_ref}")[1] in ("", "0"):
        return "CURRENT"
    rc, _, _ = git(path, "merge", "--ff-only", "--quiet", base_ref, timeout=300)
    return "UPDATED" if rc == 0 else "OWN_COMMITS"


def drop_checkout(root, folder):
    git(root, "worktree", "remove", "--force", folder, timeout=120)
    git(root, "worktree", "prune")
    shutil.rmtree(folder, ignore_errors=True)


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

# --------------------------------------------------------------------------- list and prune

def describe_trees(root):
    """[{path, branch, main, lock, dirty, merged}] of the worktrees of the repository of root."""
    main = main_checkout(root)
    base = base_ref_for(main)
    rows = []
    for path, branch in listing(main).items():
        exists = os.path.isdir(path)
        lock = read_lock(path) if exists else None
        merged = None
        if exists and branch and base:
            merged = git(main, "merge-base", "--is-ancestor", f"refs/heads/{branch}", base)[0] == 0
        rows.append({"path": path, "branch": branch, "main": same(path, main), "exists": exists, "lock": lock,
                     "dirty": bool(git(path, "status", "--porcelain")[1]) if exists else False, "merged": merged})
    return rows


def prunable(row, folder):
    """A worktree that is done: inside the worktrees folder, nothing uncommitted, its branch already in the base and no
    live lock. A worktree just created has its lock (ensure takes it), so it is never taken for a done one."""
    return (not row["main"] and row["exists"] and inside(row["path"], folder) and not row["dirty"]
            and row["merged"] is True and (not row["lock"] or is_stale(row["lock"])))


def prune(root, folder_setting=None, dry_run=False, log=print):
    main = main_checkout(root)
    git(main, "worktree", "prune")
    folder = os.path.dirname(path_for(main, folder_setting, "x"))
    removed = []
    for row in describe_trees(main):
        if not prunable(row, folder):
            continue
        if dry_run:
            log(f"  would remove {row['path']} ({row['branch']})")
            removed.append(row["path"])
            continue
        rc, _, err = git(main, "worktree", "remove", row["path"], timeout=120)
        if rc == 0:
            log(f"  removed {row['path']} ({row['branch']} stays)")
            removed.append(row["path"])
        else:
            log(f"  WARN  could not remove {row['path']}: {err}")
    git(main, "worktree", "prune")
    return removed


def company_settings(company_id, config=None):
    import card_ready
    import jarvis_company
    import pr_settings
    path, cfg, _ = jarvis_company.load(config)
    company = jarvis_company.resolve(company_id, config)
    found = settings(card_ready.company_block(cfg, company["id"], "worktree"))
    # the company's pull request agent decides the branch name, above worktree.branch (pr_settings.py); an agent that
    # cannot be read stops here - its rules win over the configuration, so the flow never falls back to it in silence
    agent = pr_settings.agent(cfg, company["id"], os.path.dirname(path))
    if agent and agent["errors"]:
        raise WorktreeError("AGENT_INVALID", "the company's pull request agent cannot be used: " + "; ".join(agent["errors"]))
    found["branch"] = pr_settings.branch_pattern(cfg, company["id"], found["branch"], os.path.dirname(path))
    return found


def finish(code, result, **fields):
    extra = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
    print(f"result={result}" + (f" {extra}" if extra else ""))
    return code


def main(argv=None):
    import jarvis_company
    import jarvis_paths as jp
    p = argparse.ArgumentParser(prog="worktree.py", description="One worktree per feature and a lock per working folder.")
    p.add_argument("action", choices=("ensure", "remove", "lock", "unlock", "status", "list", "prune"))
    p.add_argument("key", nargs="?", default=None)
    p.add_argument("--force", action="store_true", help="unlock: frees the lock whatever feature holds it")
    p.add_argument("--dry-run", action="store_true", help="prune: only lists the worktrees it would remove")
    jp.add_arguments(p)
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    root = os.path.abspath(args.root)
    if args.action not in ("status", "list", "prune") and not args.key:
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
        if args.action == "list":
            rows = describe_trees(root)
            for row in rows:
                lock = row["lock"]
                holder_text = (f"lock {lock.get('feature')}" + (" (stale)" if is_stale(lock) else "")) if lock else "free"
                state = "missing" if not row["exists"] else ("uncommitted changes" if row["dirty"] else "clean")
                merged = {True: "in the base", False: "not in the base", None: "base unknown"}[row["merged"]]
                print(f"  {'main' if row['main'] else 'tree'}  {row['path']}  {row['branch'] or '(detached)'}  {holder_text}  "
                      f"{state}  {merged}")
            return finish(0, "LISTED", count=len(rows))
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
        except WorktreeError as e:
            print(f"worktree.py: {e}", file=sys.stderr)
            return finish(3, e.result)
        if args.action == "prune":
            removed = prune(root, cfg["dir"], args.dry_run)
            return finish(0, "PRUNED", removed=len(removed), dry_run="yes" if args.dry_run else None)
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
        if result == "CREATED":
            for w in prepare(path, main_checkout(root), cfg):
                print(f"  WARN  {w}")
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
