#!/usr/bin/env python3
"""
task_memory.py - the diary of one feature: what each stage did, on which tool and model, and how it ended.

The session belongs to the task, not to the tool. In jarvis-sdlc every stage is a fresh session, and two stages of
the same card may run on different tools (Claude Code for the plan, Codex for the execute, another for the review).
None of them remembers the previous one; the diary is what they share. One line per stage attempt:

  <artifacts>/<Project>/Plan/<ID_Task>/diary.jsonl     append-only (merged by union in the artifacts repository)

  {"at", "run", "stage", "attempt", "tool", "provider", "model", "credential", "outcome", "summary", "feedback", "seconds"}
  (provider: the model's vendor when it is not the tool's own - DeepSeek runs on the claude tool)

jarvis-sdlc writes it itself after every attempt (sdlc_run.py, from the tool's stage.json and the gates) and puts the
brief of it in the prompt of the next stage - and, on a new attempt, what stopped the previous one. A person in
jarvis-dev can add a note by hand (`note`). The diary holds what happened, never a secret: the credential is its
name in the pool, the summary is the stage's own paragraph.

Usage:
  python3 <jarvis-root>/scripts/task_memory.py note <ID_Task> --stage <stage> --summary "<what happened>"
        [--outcome done|failed|needs_input|skipped|note] [--tool T] [--model M] [--company ID] [--root DIR] [...]
  python3 <jarvis-root>/scripts/task_memory.py show <ID_Task> [--json] [...]
  python3 <jarvis-root>/scripts/task_memory.py brief <ID_Task> [--max-chars N] [...]

  note   appends one line (the run, stage and attempt of a jarvis-sdlc session come from its environment when the
         options leave them out).
  show   every line, oldest first.
  brief  the compact form given to the next stage: one line per attempt, the newest last, cut from the oldest
         side to --max-chars (default 4000).

Exit codes: 0 ok, 2 usage error.
"""

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jarvis_paths as jp  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

DIARY_FILE = "diary.jsonl"
OUTCOMES = ("done", "failed", "needs_input", "skipped", "retry", "note")
SUMMARY_CHARS = 600     # one stage's paragraph in the diary
FEEDBACK_CHARS = 400    # what stopped an attempt, as kept in the diary
DEFAULT_BRIEF_CHARS = 4000


def diary_path(task_dir):
    return os.path.join(task_dir, DIARY_FILE)


def _cut(text, limit):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def append(task_dir, stage, outcome, summary="", tool=None, model=None, credential=None, run=None, attempt=None,
           feedback=None, seconds=None, at=None, provider=None):
    """Appends one line to the feature's diary and returns it. One write of one line: safe with parallel writers."""
    ident = jp.run_identity()
    record = {
        "at": at or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run": run or ident.get("run") or None,
        "stage": stage,
        "attempt": int(attempt or ident.get("attempt") or 1),
        "tool": tool or None,
        "provider": provider or tool or None,
        "model": model or None,
        "credential": credential or None,
        "outcome": outcome if outcome in OUTCOMES else "note",
        "summary": _cut(summary, SUMMARY_CHARS),
    }
    if feedback:
        record["feedback"] = _cut(feedback, FEEDBACK_CHARS)
    if seconds is not None:
        record["seconds"] = seconds
    os.makedirs(task_dir, exist_ok=True)
    with open(diary_path(task_dir), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read(task_dir):
    path = diary_path(task_dir)
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(rec, dict):
                out.append(rec)
    out.sort(key=lambda r: str(r.get("at") or ""))  # a union merge may interleave two runners' lines
    return out


def line_of(rec):
    tool, provider = rec.get("tool"), rec.get("provider")
    runner = f"{provider} on {tool}" if provider and tool and provider != tool else (provider or tool)
    who = "/".join(x for x in (runner, rec.get("model")) if x) or "?"
    head = f"{str(rec.get('at') or '')[:16].replace('T', ' ')} {rec.get('stage')} #{rec.get('attempt') or 1} [{who}] {rec.get('outcome')}"
    text = rec.get("summary") or ""
    if rec.get("feedback"):
        text = (text + " | stopped by: " if text else "stopped by: ") + rec["feedback"]
    return f"- {head}: {text}" if text else f"- {head}"


def brief(task_dir, max_chars=DEFAULT_BRIEF_CHARS):
    """One line per attempt, newest last, cut from the oldest side to max_chars ('' when there is no diary)."""
    lines = [line_of(r) for r in read(task_dir)]
    kept, size = [], 0
    for line in reversed(lines):
        if size + len(line) + 1 > max_chars and kept:
            break
        kept.append(line)
        size += len(line) + 1
    dropped = len(lines) - len(kept)
    out = list(reversed(kept))
    if dropped:
        out.insert(0, f"- ({dropped} older line(s) left out; `task_memory.py show` has them all)")
    return "\n".join(out)


def cmd_note(paths, args):
    rec = append(paths.task(args.task), args.stage, args.outcome, args.summary, tool=args.tool, model=args.model)
    print(line_of(rec))
    return 0


def cmd_show(paths, args):
    rows = read(paths.task(args.task))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    elif rows:
        print("\n".join(line_of(r) for r in rows))
    else:
        print(f"(no diary for {args.task})")
    return 0


def cmd_brief(paths, args):
    print(brief(paths.task(args.task), args.max_chars) or f"(no diary for {args.task})")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="task_memory.py", description="Diary of one feature across stages and tools.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("note", help="Appends one line")
    sp.add_argument("task")
    sp.add_argument("--stage", required=True)
    sp.add_argument("--summary", required=True)
    sp.add_argument("--outcome", default="note", choices=OUTCOMES)
    sp.add_argument("--tool", default=None)
    sp.add_argument("--model", default=None)
    jp.add_arguments(sp)
    sp.set_defaults(fn=cmd_note)
    sp = sub.add_parser("show", help="Every line")
    sp.add_argument("task")
    sp.add_argument("--json", action="store_true")
    jp.add_arguments(sp)
    sp.set_defaults(fn=cmd_show)
    sp = sub.add_parser("brief", help="Compact form for the next stage")
    sp.add_argument("task")
    sp.add_argument("--max-chars", type=int, default=DEFAULT_BRIEF_CHARS)
    jp.add_arguments(sp)
    sp.set_defaults(fn=cmd_brief)
    args = p.parse_args(argv)
    return args.fn(jp.from_args(args, "task_memory"), args)


if __name__ == "__main__":
    raise SystemExit(main())
