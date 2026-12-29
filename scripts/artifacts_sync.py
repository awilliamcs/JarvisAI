#!/usr/bin/env python3
"""
artifacts_sync.py - carries the artifacts of jarvis-sdlc between runners through a git repository.

The artifacts live outside the code repository, in the company's artifacts directory. A runner starts empty, so the
spec approved in one execution must reach the execution that develops it. With `companies[].sdlc.artifacts_repo`
filled in, the company's artifacts directory is a clone of that repository:

  pull   before a command: clones the repository into the artifacts directory (first time) or brings what changed
  push   after a command: commits what the command wrote and publishes it; when another runner published first,
         rebases and tries again

Without `artifacts_repo` both do nothing (`result=NO_REPO`): the artifacts stay only on the machine.

Several runners write to the same project files at the same time (each card its own folder, but every card the
project's lessons.json and the decisions of state.md). The clone gets merge drivers for them in `.git/info/attributes`
and in its own config, so a rebase joins both sides instead of stopping on a conflict: lessons.json by the lesson key
(lessons.py merge-driver), state.md by the AD-NNN entries (state_memory.py merge-driver), the append-only logs
(`*.jsonl`) by union, and lessons.md - rendered from lessons.json - keeps the local side until the next write.

Never published: the statistics (`.stats/`), the lock of a card (`run.lock`), the write locks of shared files
(`*.lock`) and their temporary files, the backups of the company's ai-memory server (`.memory-backup/`), the credential locks of before 2.12
(`.sdlc-locks/`, left in old clones) and, of the acceptance tests of a card (`acceptance_vN/`), the evidence files, the suite and the logs
of the projects - only the plan, the results and the report travel. The repository carries specs, plans and reports of ONE company; use one repository per company.

Usage:
  python3 <jarvis-root>/scripts/artifacts_sync.py pull --company <id>
  python3 <jarvis-root>/scripts/artifacts_sync.py push --company <id> [--message "<text>"]

Exit code: 0 ok (`result=SYNCED|UP_TO_DATE|CLONED|NO_REPO`) · 1 could not sync (`result=FAILED`) · 2 configuration.
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

EXCLUDES = (":(exclude,glob)**/.stats/**", ":(exclude).stats", ":(exclude,glob)**/*.lock", ":(exclude,glob)**/.sdlc-locks/**",
            ":(exclude).sdlc-locks", ":(exclude,glob)**/*.tmp", ":(exclude,glob)**/.memory-backup/**", ":(exclude).memory-backup", ":(exclude,glob)**/acceptance_v*/evidence/**",
            ":(exclude,glob)**/acceptance_v*/suite/**", ":(exclude,glob)**/acceptance_v*/logs/**")
MERGE_ATTRIBUTES = (
    "lessons.json merge=jarvis-lessons",
    "lessons.md merge=jarvis-keep",
    "state.md merge=jarvis-state",
    "*.jsonl merge=union",
)
PUSH_TRIES = 3
TIMEOUT = 180


class SyncError(Exception):
    pass


def git(directory, *argv, timeout=TIMEOUT):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    cmd = ["git"] + (["-C", directory] if directory else []) + list(argv)
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout of {timeout}s"
    except OSError as e:
        return 127, "", str(e)
    return out.returncode, out.stdout.strip(), out.stderr.strip()


def _identity(directory):
    """Arguments that give the commit an author when the runner has none configured."""
    if git(directory, "config", "user.email")[0] == 0:
        return []
    return ["-c", "user.name=jarvis-sdlc", "-c", "user.email=jarvis-sdlc@localhost"]


def is_clone(directory):
    rc, top, _ = git(directory, "rev-parse", "--show-toplevel") if os.path.isdir(directory) else (1, "", "")
    if rc != 0 or not top:
        return False
    # git answers with the long form of the path; `directory` may come in another form of the same folder (on Windows,
    # the short 8.3 name of a temporary folder; anywhere, a link): compare the folders, not the text of the paths
    try:
        return os.path.samefile(top, directory)
    except OSError:
        return os.path.normcase(os.path.realpath(top)) == os.path.normcase(os.path.realpath(directory))


def _driver(script):
    """Command line of a merge driver: this Python and the script, forward slashes (git runs it through sh)."""
    py = sys.executable.replace("\\", "/")
    path = os.path.join(HERE, script).replace("\\", "/")
    return f'"{py}" "{path}" merge-driver %O %A %B'


def install_merge_drivers(directory):
    """Merge drivers of the shared files in the clone (its .git/info/attributes and config; nothing is committed).
    Idempotent; run before every pull and push, so a moved Jarvis or another Python is picked up."""
    rc, gitdir, _ = git(directory, "rev-parse", "--git-dir")
    if rc != 0:
        return
    gitdir = gitdir if os.path.isabs(gitdir) else os.path.join(directory, gitdir)
    info = os.path.join(gitdir, "info")
    os.makedirs(info, exist_ok=True)
    attributes = os.path.join(info, "attributes")
    lines = []
    if os.path.isfile(attributes):
        with open(attributes, encoding="utf-8") as f:
            lines = [ln.rstrip("\n") for ln in f]
    missing = [ln for ln in MERGE_ATTRIBUTES if ln not in lines]
    if missing:
        with open(attributes, "a", encoding="utf-8", newline="\n") as f:
            if lines and lines[-1].strip():
                f.write("\n")
            f.write("\n".join(missing) + "\n")
    git(directory, "config", "merge.jarvis-lessons.name", "Jarvis lessons.json")
    git(directory, "config", "merge.jarvis-lessons.driver", _driver("lessons.py"))
    git(directory, "config", "merge.jarvis-state.name", "Jarvis state.md decisions")
    git(directory, "config", "merge.jarvis-state.driver", _driver("state_memory.py"))
    git(directory, "config", "merge.jarvis-keep.name", "Jarvis rendered file: keep the local side")
    git(directory, "config", "merge.jarvis-keep.driver", "true")


def _has_upstream_commits(directory):
    return git(directory, "rev-parse", "--verify", "--quiet", "@{upstream}")[0] == 0


def pull(repo, directory):
    """Brings the artifacts. Returns NO_REPO, CLONED, SYNCED or UP_TO_DATE; SyncError when it cannot."""
    if not repo:
        return "NO_REPO"
    if not is_clone(directory):
        if os.path.isdir(directory) and os.listdir(directory):
            raise SyncError(f"{directory} has files but is not a clone of the artifacts repository: move them away or clone "
                            f"the repository there by hand (nothing was changed)")
        os.makedirs(os.path.dirname(os.path.abspath(directory)), exist_ok=True)
        rc, _, err = git(None, "clone", repo, directory)
        if rc != 0:
            raise SyncError(f"could not clone the artifacts repository: {err}")
        install_merge_drivers(directory)
        return "CLONED"
    install_merge_drivers(directory)
    rc, _, err = git(directory, "fetch", "--quiet")
    if rc != 0:
        raise SyncError(f"could not reach the artifacts repository: {err}")
    if not _has_upstream_commits(directory):
        return "UP_TO_DATE"  # empty repository, or a branch that was never published
    before = git(directory, "rev-parse", "HEAD")[1]
    rc, _, err = git(directory, *_identity(directory), "pull", "--rebase", "--autostash", "--quiet")
    if rc != 0:
        git(directory, "rebase", "--abort")
        raise SyncError(f"could not bring the artifacts (conflict with what another runner published?): {err}")
    return "UP_TO_DATE" if git(directory, "rev-parse", "HEAD")[1] == before else "SYNCED"


def push(repo, directory, message="jarvis-sdlc: artifacts"):
    """Publishes what changed. Returns NO_REPO, SYNCED or UP_TO_DATE; SyncError when it cannot."""
    if not repo:
        return "NO_REPO"
    if not is_clone(directory):
        raise SyncError(f"{directory} is not a clone of the artifacts repository: run `pull` first")
    install_merge_drivers(directory)
    rc, _, err = git(directory, "add", "-A", "--", ".", *EXCLUDES)
    if rc != 0:
        raise SyncError(f"could not stage the artifacts: {err}")
    committed = False
    if git(directory, "diff", "--cached", "--quiet")[0] != 0:
        rc, _, err = git(directory, *_identity(directory), "commit", "--quiet", "-m", message)
        if rc != 0:
            raise SyncError(f"could not commit the artifacts: {err}")
        committed = True
    branch = git(directory, "rev-parse", "--abbrev-ref", "HEAD")[1]
    ahead = committed or not _has_upstream_commits(directory) or git(directory, "rev-list", "--count", "@{upstream}..HEAD")[1] not in ("", "0")
    if not ahead or git(directory, "rev-parse", "--verify", "--quiet", "HEAD")[0] != 0:
        return "UP_TO_DATE"
    err = ""
    for _ in range(PUSH_TRIES):
        rc, _, err = git(directory, "push", "--quiet", "-u", "origin", branch)
        if rc == 0:
            return "SYNCED"
        rc, _, rebase_err = git(directory, *_identity(directory), "pull", "--rebase", "--quiet", "origin", branch)
        if rc != 0:
            git(directory, "rebase", "--abort")
            raise SyncError(f"another runner changed the same artifacts and the changes conflict: {rebase_err or err}")
    raise SyncError(f"could not publish the artifacts after {PUSH_TRIES} tries: {err}")


def repo_of(cfg, company_id):
    import card_ready
    return str(card_ready.sdlc_block(cfg, company_id).get("artifacts_repo") or "").strip()


def main(argv=None):
    import jarvis_company
    import jarvis_paths as jp
    p = argparse.ArgumentParser(prog="artifacts_sync.py", description="Carries the artifacts of jarvis-sdlc between runners.")
    p.add_argument("action", choices=("pull", "push"))
    jp.add_arguments(p)
    p.add_argument("--message", default="jarvis-sdlc: artifacts")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if not args.company:
        print("artifacts_sync: --company is required", file=sys.stderr)
        return 2
    if args.config:
        os.environ[jarvis_company.ENV_CONFIG] = os.path.abspath(args.config)
    try:
        _, cfg, _ = jarvis_company.load(args.config)
        jarvis_company.resolve(args.company, args.config)
    except jarvis_company.ConfigError as e:
        print(f"artifacts_sync: {e}", file=sys.stderr)
        return 2
    directory = jp.from_args(args, "artifacts_sync").base
    try:
        outcome = pull(repo_of(cfg, args.company), directory) if args.action == "pull" else \
            push(repo_of(cfg, args.company), directory, args.message)
    except SyncError as e:
        print(f"artifacts_sync: {e}", file=sys.stderr)
        print("result=FAILED")
        return 1
    print(f"result={outcome}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
