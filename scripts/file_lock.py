#!/usr/bin/env python3
"""
file_lock.py - lock and atomic write for the files that several runs share.

Several features of the same project can run at the same time (a person in jarvis-dev, the
unattended jarvis-sdlc with another card, a second worktree), and they write to the same
files of the project in the artifacts directory: lessons.json and the decisions of state.md.
Without a lock, two writes read the same state and the second erases the first; without an
atomic write, a run that dies in the middle leaves half a JSON behind.

  with locked(path):            # <path>.lock, created with O_EXCL; a stale one is taken over
      data = read(path)
      ...
      atomic_write(path, text)  # temporary file in the same folder + os.replace

The lock covers the runs of one machine and of one shared folder. Runs on different machines
(each with its own clone of the artifacts repository) meet in git instead: artifacts_sync.py
installs the merge drivers that join the two sides (lessons.py merge-driver, state_memory.py
merge-driver).

Standard library only.
"""

import contextlib
import os
import time

DEFAULT_TIMEOUT_S = 30.0
STALE_S = 120.0     # a lock older than this belongs to a run that died while holding it
POLL_S = 0.05


class LockTimeout(RuntimeError):
    """The lock was held by another run for longer than the timeout."""


def lock_path(path):
    return path + ".lock"


def _try_create(lpath):
    try:
        fd = os.open(lpath, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        f.write(f"{os.getpid()} {int(time.time())}\n")
    return True


def _age(lpath):
    try:
        return time.time() - os.path.getmtime(lpath)
    except OSError:
        return None


@contextlib.contextmanager
def locked(path, timeout=DEFAULT_TIMEOUT_S, stale=STALE_S, sleep=time.sleep):
    """Holds <path>.lock while the block runs. A lock older than `stale` seconds is taken over;
    waiting longer than `timeout` raises LockTimeout."""
    lpath = lock_path(path)
    folder = os.path.dirname(os.path.abspath(lpath))
    os.makedirs(folder, exist_ok=True)
    deadline = time.time() + timeout
    while not _try_create(lpath):
        age = _age(lpath)
        if age is not None and age > stale:
            with contextlib.suppress(OSError):
                os.remove(lpath)
            continue
        if time.time() >= deadline:
            raise LockTimeout(f"{lpath} held by another run for more than {timeout:.0f}s")
        sleep(POLL_S)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.remove(lpath)


def atomic_write(path, text, encoding="utf-8"):
    """Writes text to path through a temporary file in the same folder, then os.replace: a reader
    sees the old file or the new one, never half of it. LF line endings."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding=encoding, newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # Windows: a reader holding the file open for a moment
            if attempt == 4:
                with contextlib.suppress(OSError):
                    os.remove(tmp)
                raise
            time.sleep(0.1 * (attempt + 1))
