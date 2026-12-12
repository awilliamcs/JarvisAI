#!/usr/bin/env python3
"""
check_eol.py - line ending (LF/CRLF) of the CHANGED files, before spending a gate on them.

A file written with the wrong line ending (CRLF in an LF repository, or the reverse) breaks the
lint/format in the most expensive gate and forces build, tests and verifiers to run again. This script
looks only at the files that changed (git status) - never the whole repository - and costs milliseconds.
Standard library only.

It is not an extra step of the flow: `run_gate.py` calls it before each gate (and normalizes what
is wrong) and `check_commit.py` calls it on the staged files before each commit. Running it by hand
is only for checking or fixing outside a gate.

Expected line ending of each file, in this order:
  1. `.gitattributes` (`eol=lf` / `eol=crlf`); `-text` and binaries are ignored;
  2. file already versioned: the line ending it has in HEAD - not in the index, which after
     `git add` already carries the new version (with `core.autocrlf=true`, an LF file in the
     repository is CRLF in the working tree);
  3. new file: `end_of_line` of the root `.editorconfig`; without it, the dominant line ending
     of the versioned files with the same extension (same folder first, then the repository);
  4. no reference at all: only a mixed line ending is a problem (the file's dominant one wins).

Usage:
  python3 <jarvis-root>/scripts/check_eol.py [--root <repo>] [--staged] [--fix] [file ...]

  --staged   Only the staged files (what goes into the commit).
  --fix      Normalizes the files with a problem to the expected line ending.

Exit codes: 0 all fine (or all fixed with --fix), 1 there is a file with the wrong line
            ending, 2 usage error. Outside a git repository: 0, nothing checked.
"""

import argparse
import os
import re
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

CHUNK = 100
EOL_LINE_RE = re.compile(r"^i/(\S*)\s+w/(\S*)\s+attr/([^\t]*)\t(.*)$", re.S)
NAMES = {"lf": "LF", "crlf": "CRLF", "mixed": "mixed"}


def git(root, *args):
    """Output (text) of a git command in `root`; None when git fails or does not exist."""
    try:
        p = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "replace")


def toplevel(root):
    out = git(root, "rev-parse", "--show-toplevel")
    return os.path.normpath(out.strip()) if out and out.strip() else None


def changed_paths(top, staged=False):
    """Changed files (relative to the repository root), without the deleted ones: the staged files, or everything
    `git status` shows (modified, added and untracked files that are not in .gitignore)."""
    if staged:
        out = git(top, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
        return [p for p in (out or "").split("\0") if p]
    out = git(top, "status", "--porcelain", "-z", "--untracked-files=all")
    paths, skip = [], False
    for entry in (out or "").split("\0"):
        if skip:  # second field of a rename/copy: the source path
            skip = False
            continue
        if len(entry) < 4:
            continue
        xy, path = entry[:2], entry[3:]
        if "R" in xy or "C" in xy:
            skip = True
        if os.path.isfile(os.path.join(top, path)):
            paths.append(path)
    return paths


def eol_info(top, paths):
    """{path: (index, working tree, attributes)} from `git ls-files --eol`."""
    info = {}
    for i in range(0, len(paths), CHUNK):
        out = git(top, "ls-files", "--eol", "-z", "--cached", "--others", "--", *paths[i:i + CHUNK])
        for entry in (out or "").split("\0"):
            m = EOL_LINE_RE.match(entry)
            if m:
                info.setdefault(m.group(4), (m.group(1), m.group(2), m.group(3).strip()))
    return info


def _blob_eol(data):
    """Line ending of a content, in the terms of `git ls-files --eol`: lf, crlf, mixed, none or -text."""
    if b"\0" in data[:8000]:
        return "-text"
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    if crlf and lf:
        return "mixed"
    return "crlf" if crlf else "lf" if lf else "none"


def head_eols(top, paths):
    """{path: line ending of the HEAD version}; a file that does not exist in HEAD (new) is left out."""
    names = [p for p in paths if "\n" not in p]
    try:
        proc = subprocess.run(["git", "cat-file", "--batch"], cwd=top, capture_output=True, timeout=60,
                              input="".join(f"HEAD:{p}\n" for p in names).encode("utf-8"))
    except (OSError, subprocess.SubprocessError):
        return {}
    out, pos, found = proc.stdout, 0, {}
    for path in names:
        end = out.find(b"\n", pos)
        if end < 0:
            break
        header = out[pos:end].split()
        pos = end + 1
        if len(header) == 3 and header[1] in (b"blob", b"tree", b"commit", b"tag"):
            size = int(header[2])
            if header[1] == b"blob":
                found[path] = _blob_eol(out[pos:pos + size])
            pos += size + 1
    return found


def editorconfig_eol(top, path):
    """`end_of_line` of the root .editorconfig for the file (sections `[*]`, `[*.ext]` and `[*.{a,b}]`)."""
    try:
        with open(os.path.join(top, ".editorconfig"), encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    found, applies = None, False
    for ln in lines:
        ln = ln.strip()
        if not ln or ln[0] in "#;":
            continue
        sec = re.match(r"^\[(.+)\]$", ln)
        if sec:
            glob = sec.group(1).strip().lower()
            m = re.match(r"^\*\.(?:\{([^}]+)\}|(\w+))$", glob)
            exts = [e.strip() for e in (m.group(1) or m.group(2)).split(",")] if m else []
            applies = glob == "*" or ext in exts
            continue
        kv = re.match(r"^end_of_line\s*=\s*(\w+)", ln, re.I)
        if kv and applies and kv.group(1).lower() in ("lf", "crlf"):
            found = kv.group(1).lower()
    return found


def _worktree_eol(index, attr, autocrlf):
    """Line ending a versioned file has in the working tree, from what is in the repository (`index`:
    the line ending of the blob) and from the configuration."""
    if "eol=lf" in attr:
        return "lf"
    if "eol=crlf" in attr:
        return "crlf"
    if index == "lf":
        return "crlf" if autocrlf == "true" else "lf"
    return index if index == "crlf" else None


class Scanner:
    def __init__(self, top):
        self.top = top
        self.autocrlf = (git(top, "config", "--get", "core.autocrlf") or "").strip().lower()
        self._siblings = {}

    def _dominant(self, pathspec):
        if pathspec not in self._siblings:
            out = git(self.top, "ls-files", "--eol", "-z", "--cached", "--", pathspec) or ""
            count = {"lf": 0, "crlf": 0}
            for entry in out.split("\0"):
                m = EOL_LINE_RE.match(entry)
                if not m or "-text" in m.group(3) or m.group(2).startswith("-"):
                    continue
                e = _worktree_eol(m.group(1), m.group(3), self.autocrlf)
                if e:
                    count[e] += 1
            best = max(count, key=count.get)
            self._siblings[pathspec] = best if count[best] and count["lf"] != count["crlf"] else None
        return self._siblings[pathspec]

    def expected(self, path, index, attr):
        """Expected line ending in the working tree, or None (no opinion / do not check). `index` is the line
        ending of the HEAD version ('' = new file)."""
        if "-text" in attr or index.startswith("-") or index == "mixed":
            return None  # binary, or it was already mixed before this change: not part of this delivery
        if index in ("lf", "crlf") or "eol=" in attr:
            return _worktree_eol(index, attr, self.autocrlf)
        ec = editorconfig_eol(self.top, path)
        if ec:
            return ec
        ext = os.path.splitext(path)[1]
        if not ext:
            return None
        folder = os.path.dirname(path)
        return self._dominant(f"{folder}/*{ext}" if folder else f"*{ext}") or self._dominant(f"*{ext}")


def _own_dominant(full):
    try:
        with open(full, "rb") as f:
            data = f.read()
    except OSError:
        return None
    crlf = data.count(b"\r\n")
    return "crlf" if crlf > data.count(b"\n") - crlf else "lf"


def scan(root, staged=False, only=None):
    """Changed files with the wrong line ending: [{'path', 'full', 'found', 'expected'}], paths relative
    to the repository root. Empty list outside a git repository or with no changed file."""
    top = toplevel(root)
    if not top:
        return []
    if only:
        paths = [os.path.relpath(os.path.abspath(os.path.join(root, p)), top).replace("\\", "/") for p in only]
    else:
        paths = changed_paths(top, staged)
    if not paths:
        return []
    scanner, problems, heads = Scanner(top), [], head_eols(top, paths)
    for path, (_, work, attr) in sorted(eol_info(top, paths).items()):
        index = heads.get(path, "")
        if work not in ("lf", "crlf", "mixed"):
            continue  # binary (-text), no line break (none) or missing file
        full = os.path.join(top, path)
        want = scanner.expected(path, index, attr)
        if want is None and work == "mixed" and index != "mixed" and "-text" not in attr:
            want = _own_dominant(full)
        if want and work != want:
            problems.append({"path": path, "full": full, "found": work, "expected": want})
    return problems


def fix(problem):
    """Normalizes the file to the expected line ending. False when the file is binary or unreadable."""
    try:
        with open(problem["full"], "rb") as f:
            data = f.read()
        if b"\0" in data:
            return False
        data = data.replace(b"\r\n", b"\n")
        if problem["expected"] == "crlf":
            data = data.replace(b"\n", b"\r\n")
        with open(problem["full"], "wb") as f:
            f.write(data)
    except OSError:
        return False
    return True


def describe(problem):
    return f"{problem['path']}: {NAMES[problem['found']]}, expected {NAMES[problem['expected']]}"


def scan_and_fix(root, staged=False, only=None):
    """(fixed, pending) after normalizing whatever can be normalized."""
    fixed, pending = [], []
    for pr in scan(root, staged, only):
        (fixed if fix(pr) else pending).append(pr)
    return fixed, pending


def main(argv=None):
    p = argparse.ArgumentParser(prog="check_eol.py", description="Checks the line ending (LF/CRLF) of the changed files.")
    p.add_argument("files", nargs="*", help="files to check (default: the changed ones according to git status)")
    p.add_argument("--root", default=".", help="repository directory (default: current directory)")
    p.add_argument("--staged", action="store_true", help="only the staged files")
    p.add_argument("--fix", action="store_true", help="normalizes the files with a problem")
    args = p.parse_args(argv)

    if not toplevel(args.root):
        print("check_eol: OK (outside a git repository - nothing checked)")
        return 0
    if args.fix:
        fixed, pending = scan_and_fix(args.root, args.staged, args.files)
        for pr in fixed:
            print(f"  FIXED {describe(pr)}")
    else:
        fixed, pending = [], scan(args.root, args.staged, args.files)
    for pr in pending:
        print(f"  ERROR {describe(pr)}")
    if pending:
        hint = "binary or unreadable file" if args.fix else "run again with --fix"
        print(f"check_eol: FAIL - {len(pending)} file(s) with the wrong line ending ({hint})")
        return 1
    extra = f" - {len(fixed)} file(s) normalized" + (" (`git add` them again)" if args.staged else "") if fixed else ""
    print(f"check_eol: OK{extra}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
