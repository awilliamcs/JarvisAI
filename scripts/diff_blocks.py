#!/usr/bin/env python3
"""
diff_blocks.py - splits the diff of a range into blocks that fit in one tool output.

A Bash output above ~30k characters does not reach the agent: Claude Code saves it to a file,
shows a 2KB preview, and the agent then rereads that file in pieces - the diff is paid twice and
the review loses the thread. Reviewers (feature-code-reviewer, Verifier, business-validator) still
read the WHOLE diff; this script only cuts it into blocks of whole files below a limit, in the
order of `git diff`, so that each block arrives in one piece. A file larger than the limit gets a
block of its own, split at hunk boundaries ('@@'), with the file header repeated in each part.

The content of a block is exactly the output of `git diff` (no summary, no filter, no RTK).

Usage:
  python3 <jarvis-root>/scripts/diff_blocks.py <range> [--root DIR] [--max-chars N] [--show N] [-- <pathspec>...]

  <range>       What `git diff` receives: a range (abc123^..HEAD), a commit, or two revisions.
  --root        Repository (default: current directory).
  --max-chars   Limit per block (default 24000, below the ~30k cut of the agent's output).
  --show N      Prints block N (1-based) - the raw diff of its files. Without it, prints the plan:
                the command that shows a block and one line per block with its files and size.
  -- <paths>    Optional pathspec, passed to `git diff` as is.

Exit codes: 0 ok (also an empty diff), 1 git failed, 2 usage error (block out of range).
"""

import argparse
import re
import shlex
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_MAX = 24000
FILE_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")


def git_diff(root, rev, paths):
    cmd = ["git", "-C", root, "diff", "--no-color", "--no-ext-diff"] + rev + (["--"] + paths if paths else [])
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)
    if out.returncode != 0:
        return None, out.stderr.strip()
    return out.stdout, ""


def split_files(text):
    """[(path, chunk)] - one chunk per 'diff --git' section, in the order of the diff."""
    files, cur, name = [], [], None
    for line in text.splitlines(keepends=True):
        m = FILE_RE.match(line.rstrip("\n"))
        if m:
            if cur:
                files.append((name, "".join(cur)))
            cur, name = [line], m.group(2)
        else:
            cur.append(line)
    if cur:
        files.append((name or "?", "".join(cur)))
    return files


def split_big(chunk, limit):
    """Parts of a file chunk larger than the limit: cut at '@@' when possible, header repeated."""
    lines = chunk.splitlines(keepends=True)
    head_end = next((i for i, ln in enumerate(lines) if ln.startswith("@@")), len(lines))
    header, body = "".join(lines[:head_end]), lines[head_end:]
    room = max(limit - len(header), 1000)
    hunks = []
    for ln in body:
        if ln.startswith("@@") or not hunks:
            hunks.append([])
        hunks[-1].append(ln)
    # A hunk larger than the room is cut at line boundaries (the only case that breaks a hunk).
    pieces = []
    for h in hunks:
        if sum(len(ln) for ln in h) <= room:
            pieces.append(h)
            continue
        cur, size = [], 0
        for ln in h:
            if cur and size + len(ln) > room:
                pieces.append(cur)
                cur, size = [], 0
            cur.append(ln)
            size += len(ln)
        pieces.append(cur)
    parts, cur, size = [], [], 0
    for piece in pieces:
        psize = sum(len(ln) for ln in piece)
        if cur and size + psize > room:
            parts.append(header + "".join(cur))
            cur, size = [], 0
        cur.extend(piece)
        size += psize
    if cur or not parts:
        parts.append(header + "".join(cur))
    return parts


def plan(files, limit):
    """[(label, [paths], content)] - whole files grouped up to the limit; big files split in parts."""
    blocks, cur, size = [], [], 0

    def close():
        nonlocal cur, size
        if cur:
            blocks.append(("", [p for p, _ in cur], "".join(c for _, c in cur)))
        cur, size = [], 0

    for path, chunk in files:
        if len(chunk) > limit:
            close()
            parts = split_big(chunk, limit)
            for i, part in enumerate(parts, 1):
                blocks.append((f"part {i}/{len(parts)} of a large file", [path], part))
            continue
        if size + len(chunk) > limit:
            close()
        cur.append((path, chunk))
        size += len(chunk)
    close()
    return blocks


def command(rev, root, n, paths, limit):
    parts = ["python3", "<jarvis-root>/scripts/diff_blocks.py"] + [shlex.quote(r) for r in rev]
    if root != ".":
        parts += ["--root", shlex.quote(root)]
    if limit != DEFAULT_MAX:
        parts += ["--max-chars", str(limit)]
    parts += ["--show", str(n)]
    if paths:
        parts += ["--"] + [shlex.quote(p) for p in paths]
    return " ".join(parts)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    paths = []
    if "--" in argv:
        i = argv.index("--")
        argv, paths = argv[:i], argv[i + 1:]
    p = argparse.ArgumentParser(prog="diff_blocks.py", description="Splits the diff of a range into blocks that fit in one tool output (whole diff, no summary).")
    p.add_argument("rev", nargs="+", help="range or revisions for git diff (e.g. abc123^..HEAD)")
    p.add_argument("--root", default=".", help="repository (default: current directory)")
    p.add_argument("--max-chars", type=int, default=DEFAULT_MAX, help=f"limit per block (default {DEFAULT_MAX})")
    p.add_argument("--show", type=int, default=None, help="prints block N (1-based)")
    args = p.parse_args(argv)
    limit = max(args.max_chars, 2000)

    text, err = git_diff(args.root, args.rev, paths)
    if text is None:
        print(f"diff_blocks: git diff failed: {err}", file=sys.stderr)
        return 1
    blocks = plan(split_files(text), limit) if text else []

    if args.show is not None:
        if not 1 <= args.show <= len(blocks):
            print(f"diff_blocks: block {args.show} does not exist (the diff has {len(blocks)} block(s))", file=sys.stderr)
            return 2
        sys.stdout.write(blocks[args.show - 1][2])
        return 0

    rng = " ".join(args.rev)
    nfiles = len({p for _, ps, _ in blocks for p in ps})
    total = sum(len(c) for _, _, c in blocks)
    print(f"diff_blocks: {rng} · {nfiles} file(s) · {total:,} chars · {len(blocks)} block(s) of up to {limit:,} chars")
    if not blocks:
        print("(empty diff)")
        return 0
    if len(blocks) == 1:
        print(f"Fits in one output: `git diff {rng}{' -- ' + ' '.join(paths) if paths else ''}` or the command of block 1.")
    print(f"Read every block, in order: {command(args.rev, args.root, 'N', paths, limit)}")
    for n, (label, ps, content) in enumerate(blocks, 1):
        extra = f" · {label}" if label else ""
        shown = ", ".join(ps[:8]) + (f" (+{len(ps) - 8})" if len(ps) > 8 else "")
        print(f"block {n}/{len(blocks)} · {len(ps)} file(s) · {len(content):,} chars{extra}: {shown}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
