#!/usr/bin/env python3
"""
validate_tasks.py - deterministic pre-approval checks for the tasks.md of a feature.

The Tasks phase is mandatory in every scope: every feature has a tasks.md (even
with a single task) before the Execute. A missing tasks.md is a usage error (2).

Turns the pre-approval checks (task granularity, diagram-vs-definition
cross-check, test co-location, spec -> tasks traceability) into a checkable
pass/fail, run BEFORE the tasks are presented for approval. Standard library only.
Works on the markdown artifacts (tasks.md + the spec.md next to it), so it is
stack-agnostic and tool-agnostic.

What it checks (heuristic markdown inspection, not a full parser):
  ERROR  - a required section is missing
  ERROR  - no task (### T1: ...) in the file - the Tasks phase is mandatory
  ERROR  - Test Coverage Matrix without any real row (only template placeholders)
  ERROR  - Gate Check Commands without the Quick/Full/Build levels with a filled-in command
  ERROR  - a task lacks the `Tests`, `Gate` or `Requirement` field
  ERROR  - `Gate` outside check|quick|full|build, or still a placeholder
  ERROR  - inline spec (`**Spec**: inline - ...`: Small scope or the compact flow) without the header
           `**Decisions**:` (`**Decisões**:`) - the development decisions taken in the Specify, or `none - <reason>` -,
           or with it still a placeholder; approved tasks (older than the field) get a WARN
  WARN   - Gate Check Commands without the Check row (end of phase falls back to the full Build) or Sensor
  WARN   - Quick that runs the whole suite (`./...`, runner without a slice, same as Full) or turns off
           the test cache (`-count=1`): the per-task gate must be a slice ({changed...})
  ERROR  - `Requirement` cites an ID that does not exist in the spec; spec requirement without
           any task (spec -> tasks traceability) - when spec.md exists
  ERROR  - a task depends on a task in a LATER phase (dependencies only point backwards)
  ERROR  - an edge of the Execution Plan diagram without a matching `Depends on`
           (and vice versa) when both sides can be parsed, within the same phase
  ERROR  - (--checkpoint) the header is not approved: **Status** other than
           Approved / In Progress / Done, or **Approved by** / **Date** empty
           (**Aprovado por** / **Data** in a Portuguese artifact)
  ERROR  - (--checkpoint) **Approved by** / **Advance mode** (**Aprovado por** / **Modo de avanço**) record
           automatic advance without the user's literal request quoted, or justify the approval with
           "non-interactive session", "assumption", "nobody to ask" (approval.py: the user's approval is never presumed)
  ERROR  - (--checkpoint, without --no-chain) the gate of the previous phase fails:
           validate_spec --checkpoint and, when the Plan ran, validate_plan --checkpoint
  WARN   - the `Where` of a task cites several files (granularity signal -> split it)
  WARN   - (with --root in a git repository) the `Where` marks a file as existing - "(modify)",
           "(update)", "(existing)", "(modificar)", "(alterar)", "(existente)" - and it does not exist in the
           repository, or the partial path matches more than one file (code graph, code_graph.py); a file
           without the mark that does not exist is a new file. INFO with the existing files, the new ones
           and the dependents (blast radius)
  WARN   - a task says `Tests: none` (confirm that the test coverage matrix agrees)
  WARN   - the diagram could not be parsed with confidence (cross-check skipped)
  WARN   - spec.md missing next to the tasks.md (traceability not cross-checked)
  ERROR  - `## Acceptance Scenarios` present and broken: no real row and no `N/A - <reason>`; a scenario without
           an ID `CT-NN`, with a repeated ID, without a `Kind` among api | ui | manual (manual carries its reason:
           `manual - <why it cannot be automated>`), without an expected result, citing a task that does not exist
           or a requirement that is not in the spec
  ERROR  - `## Acceptance Scenarios` missing while the acceptance tests stage applies to this repository (the
           company of --company has a tests file with an entry for it) and the tasks are still a Draft, or with
           --require-scenarios. Already approved tasks (older than the stage) get a WARN; without the stage, nothing
  WARN   - a requirement of the spec without any scenario and not listed in `**Not covered**: <ID> - <reason>`
  ERROR  - `## Pre-PR Coverage` broken: a step among Lint | Typecheck | Build | Tests without its row, still a
           placeholder, `n/a` without a reason, or covered by a fragment that is not part of the Build command of
           the Gate Check Commands (the Build that runs on the commit that is published is the local CI: whatever
           the pull request's CI runs, it runs)
  ERROR  - `## Pre-PR Coverage` missing while the tasks are a Draft, or with --require-ci-parity; approved tasks
           (older than the section) get a WARN; the compact flow (`Profile: quick`) does not need it
  WARN   - (--jev) through the JEV of the company of --company: task possibly with more than one delivery
           (p of "atomic" below the threshold) and `Tests: none` in a layer that normally requires
           tests (domain, route, repository) - ERROR with --strict-jev; INFO in shadow mode;
           JEV unavailable = INFO and nothing changes (it is never a gate)

--commits mode (resume: reconcile the tasks.md with the git history, without the chained
gates and without the structural checks above). The commit message does not cite the
task; the link is the `**Hash**` field the orchestrator writes in the task right after the
commit. Prints a table `Task | Done in tasks.md | Hash | In HEAD` - done =
all the `Done when` boxes checked; in HEAD = the hash is an ancestor of HEAD in --root.
Then it lists the commits of HEAD (`git log --no-merges`, up to 500, limited to
`--since=<header date>` when the **Date** / **Data** header is YYYY-MM-DD) that no task records
and that touch files of the `Where` of a task still without a hash: they are the commit of a session
interrupted between the commit and the note, with the likely task next to it. Commits unrelated
to the `Where` of any task appear only as information. The fix commits
of the Validation stage, recorded in the '## Fixes' / '## Correções' table of final-validation.md, count
as recorded.
  1  - done task without a hash, hash outside HEAD, hash of a task NOT done, or
       unrecorded commit that touches files of a task
  2  - --root is not a git repository, or the tasks.md has no task

Usage:
  python3 <jarvis-root>/scripts/validate_tasks.py [target] [--root DIR] [--project NAME] [--base DIR]
                                                [--checkpoint] [--no-chain] [--strict] [--commits]

  target        Path to a tasks.md, a feature directory, a task ID or the Plan/ directory.
                Omitted -> auto-detects the only feature in <base>/<Project>/Plan/.
  --checkpoint  Requires the user's approval recorded in the header (entry gate of the Execute)
                and chains the gates of the previous phases (spec and, if the Plan ran, plan).
  --no-chain    With --checkpoint, does NOT run the gates of the previous phases (for tests/debugging).
  --strict      Treats warnings as errors.
  --require-cycle  A tasks.md without `**Cycle**: tdd` in the header fails instead of warning (jarvis-sdlc:
                the tasks.md is always generated by the run, never older than the cycle).
  --commits    Only the task <-> commit table (the task's '**Hash**' in the git of --root) for the resume;
                does not run the chained gates. See "--commits mode" above.
  --require-scenarios  A tasks.md without `## Acceptance Scenarios` fails, whatever its status (jarvis-sdlc, when the
                acceptance tests stage applies to the repository).
  --require-ci-parity  A tasks.md without `## Pre-PR Coverage` fails, whatever its status (jarvis-sdlc).
  --jev         Granularity and code layer of each task through the JEV (jev_decide.task_check). WARN.
  --strict-jev  With --jev, the JEV findings become ERROR (never in shadow mode).

Exit codes: 0 passed, 1 errors found (or warnings with --strict, or a chained
            gate failed; with --commits, task and history out of sync),
            2 usage error.
"""

import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402
from approval import check_approval  # noqa: E402

# Force UTF-8 output (the Windows console defaults to cp1252 and corrupts accented characters).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

REQUIRED_SECTIONS = ["Test Coverage Matrix", "Gate Check Commands", "Execution Plan", "Task Breakdown"]
TASK_RE = re.compile(r"^#{2,4}\s+(T\d+)\s*:", re.IGNORECASE)
EDGE_RE = re.compile(r"\bT\d+\b")
FILE_HINT_RE = re.compile(r"[\w./-]+\.\w{1,6}\b")
REQ_ID_TOKEN_RE = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")
APPROVED_STATUS = {"approved", "aprovado", "in progress", "em andamento", "done", "concluído", "concluido"}
UNFILLED_RE = re.compile(r"^\[.*\]$|\|")
PLACEHOLDER_RE = re.compile(r"^\s*\[.+\]\s*$")
GATE_VALUES = {"check", "quick", "full", "build"}
# Quick without a slice: Go's `./...` package, or a runner called without a path, filter or {changed...} placeholder.
WHOLE_SUITE_RE = re.compile(r"\./\.\.\.(?=\s|$)|\b(?:vitest run|jest|pytest|dotnet test|cargo test|(?:npm|pnpm|yarn)(?: run)? test[\w:-]*)\s*(?:&&|$)")
# --commits: box '- [ ]'/'- [x]' in the task body and '**Hash**: abc1234' written after the commit.
# The commit message does not cite the task: the task -> commit link lives only in the tasks.md.
BOX_RE = re.compile(r"^\s*-\s*\[([ xX])\]")
HASH_RE = re.compile(r"^\*{0,2}Hash\*{0,2}\s*:\s*`?([0-9a-fA-F]{7,40})`?\s*$", re.IGNORECASE)
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
# Acceptance scenarios (the stage that runs the feature after the Validation): one row per scenario, mapped to the
# requirement it proves and to the task that delivers it. The names are English in both structures.
SCENARIOS_SECTION = "Acceptance Scenarios"
PRE_PR_SECTION = "Pre-PR Coverage"
# step -> how its row may be written
PRE_PR_STEPS = (("Lint", r"lint"), ("Typecheck", r"type[\s-]?check(?:ing)?|types?"), ("Build", r"build"),
                ("Tests", r"tests?"))
PRE_PR_NA_RE = re.compile(r"^n/?a\b\s*(?:[-:\u2013\u2014]\s*(?P<reason>.*))?$", re.IGNORECASE)
SCENARIO_COLUMNS = ("id", "scenario", "requirement", "task", "kind", "expected result")
SCENARIO_ID_RE = re.compile(r"^CT-\d+$", re.IGNORECASE)
SCENARIO_KINDS = ("api", "ui", "manual")
QUICK_PROFILES = ("quick", "compact", "compacto")   # same values as validate_state.QUICK_PROFILE_VALUES
SCENARIOS_NA_RE = re.compile(r"^N/A\s*[-:]\s*\S.{5,}", re.IGNORECASE)
NOT_COVERED_RE = re.compile(r"^\*{0,2}Not covered\*{0,2}\s*:\s*(.*)$", re.IGNORECASE)
COMMITS_MAX = 500
# Fix commits of the Validation stage: recorded in the '## Correções' / '## Fixes' section of final-validation.md
# (the approved tasks.md does not get new tasks). They count as recorded commits.
CORRECTIONS_DOC = "final-validation.md"  # the former validacao-final.md is still read
CORRECTIONS_SECTION_RE = re.compile(r"^##\s+(?:Corre[çc][õo]es|Fixes)\b", re.IGNORECASE)
CORRECTIONS_KIND = "final-validation"
CORRECTION_HASH_RE = re.compile(r"`([0-9a-fA-F]{7,40})`")


def _git(root, *argv):
    try:
        out = subprocess.run(
            ["git", "-C", root] + list(argv),
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip()


def _tnum(tid):
    return int(tid[1:])


def read_tasks(path):
    """Lines of the tasks.md with the canonical structure names (`Approved by` -> `Aprovado por`...), in memory only.

    values=False: the cell contents and the text after the labels stay as they are - the commands of the
    Gate Check Commands table and the task fields are never rewritten."""
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return al.canon(text, "tasks", values=False).splitlines()


def correction_hashes(task_dir):
    """Hashes (lowercase) of the '## Fixes' / '## Correções' table of the latest version of the feature's final-validation.md, or []."""
    path = jp.latest(task_dir, CORRECTIONS_DOC)
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = al.canon(f.read(), CORRECTIONS_KIND, values=False).splitlines()
    hashes, inside = [], False
    for ln in lines:
        s = ln.strip()
        if s.startswith("## "):
            inside = bool(CORRECTIONS_SECTION_RE.match(s))
            continue
        if inside and s.startswith("|"):
            hashes += [h.lower() for h in CORRECTION_HASH_RE.findall(s)]
    return hashes


def parse_task_boxes(lines):
    """task_id -> [checked, unchecked]: the '- [x]'/'- [ ]' boxes in the body of each task.

    The body goes from the '### T<N>:' heading to the next heading (of a task or of a section);
    in the template, these boxes are the task's `Done when`.
    """
    boxes = {}
    current = None
    for ln in lines:
        s = ln.strip()
        m = TASK_RE.match(s)
        if m:
            current = m.group(1).upper()
            boxes.setdefault(current, [0, 0])
            continue
        if re.match(r"^#{1,4}\s+\S", s):
            current = None
            continue
        if current is None:
            continue
        bm = BOX_RE.match(ln)
        if bm:
            boxes[current][0 if bm.group(1).lower() == "x" else 1] += 1
    return boxes


def where_files(where):
    """File paths cited in the `Where` of a task, with normalized slashes."""
    return {f.replace("\\", "/").lstrip("./") for f in FILE_HINT_RE.findall(where or "")}


def _touches(changed, files):
    """Did the commit touch any file of the Where? Accepts a Where with a partial path (suffix)."""
    return any(c == f or c.endswith("/" + f) or f.endswith("/" + c) for c in changed for f in files)


def is_in_head(root, sha):
    out = subprocess.run(["git", "-C", root, "merge-base", "--is-ancestor", sha, "HEAD"],
                         capture_output=True, text=True, timeout=15)
    return out.returncode == 0


def recent_commits(root, since=None):
    """[(short hash, full hash, subject, changed files)] of HEAD, without merges, most recent first.

    Up to COMMITS_MAX commits; with `since` (YYYY-MM-DD), only commits from that date on.
    Returns None when git log fails (e.g. repository without commits).
    """
    argv = ["log", "--no-merges", "--format=%x01%h%x00%H%x00%s", "--name-only", f"--max-count={COMMITS_MAX}"]
    if since:
        # Git reads a date without a time as "that day at the current time"; anchor it at midnight.
        argv.append(f"--since={since} 00:00:00")
    out = _git(root, *argv, "HEAD", "--")
    if out is None:
        return None
    commits = []
    for chunk in out.split("\x01"):
        if not chunk.strip():
            continue
        head, _, rest = chunk.partition("\n")
        parts = head.split("\x00")
        if len(parts) < 3:
            continue
        files = {ln.strip().replace("\\", "/") for ln in rest.splitlines() if ln.strip()}
        commits.append((parts[0], parts[1].lower(), parts[2], files))
    return commits


def report_commits(tasks_path, root):
    """--commits: task <-> commit table for the resume. Returns the exit code (0/1/2)."""
    root = os.path.abspath(root)
    if _git(root, "rev-parse", "--show-toplevel") is None:
        print(f"validate_tasks: {root} is not a git repository - --commits needs the history (pass --root).", file=sys.stderr)
        return 2
    lines = read_tasks(tasks_path)
    tasks = parse_tasks(lines)
    if not tasks:
        print("validate_tasks: no task (### T1: ...) parsed in the tasks.md - nothing to reconcile.", file=sys.stderr)
        return 2
    boxes = parse_task_boxes(lines)
    dm = DATE_RE.search(header_field(lines, "Data") or "")
    since = dm.group(0) if dm else None
    commits = recent_commits(root, since)
    if commits is None:
        print(f"  WARN  'git log HEAD' failed in {root} (repository without commits?) - no commit found")
        commits = []

    rows, done_without, not_in_head, hash_not_done = [], [], [], []
    for tid, t in tasks.items():
        checked, unchecked = boxes.get(tid, [0, 0])
        done = checked > 0 and unchecked == 0
        if done:
            status = "yes"
        elif checked + unchecked == 0:
            status = "no (no boxes)"
        else:
            status = f"no ({unchecked} open box(es))"
        sha = t.get("hash")
        in_head = "-"
        if sha:
            in_head = "yes" if is_in_head(root, sha) else "NO"
            if in_head == "NO":
                not_in_head.append(tid)
            if not done:
                hash_not_done.append(tid)
        elif done:
            done_without.append(tid)
        rows.append((tid, status, sha[:9] if sha else "-", in_head))

    recorded = [t["hash"] for t in tasks.values() if t.get("hash")] + correction_hashes(os.path.dirname(tasks_path))
    open_tasks = {tid: where_files(t["where"]) for tid, t in tasks.items() if not t.get("hash")}
    orphans, unrelated = [], []
    for short, full, subject, files in commits:
        if any(full.startswith(h) for h in recorded):
            continue
        likely = [tid for tid, wf in open_tasks.items() if wf and _touches(files, wf)]
        (orphans if likely else unrelated).append((short, subject, likely))

    scope = f"git log HEAD in {root}, up to {COMMITS_MAX} commits" + (f", since {since} (header **{al.both('Data', 'tasks')}**)" if since else "")
    print(f"validate_tasks --commits: {tasks_path}\n  {scope}\n")
    w0 = max(len(r[0]) for r in rows + [("Task",)])
    w1 = max(len(r[1]) for r in rows + [("", "Done in tasks.md")])
    print(f"| {'Task':<{w0}} | {'Done in tasks.md':<{w1}} | Hash      | In HEAD |")
    print(f"| {'-' * w0} | {'-' * w1} | --------- | ------- |")
    for tid, status, sha, in_head in rows:
        print(f"| {tid:<{w0}} | {status:<{w1}} | {sha:<9} | {in_head:<7} |")
    if orphans:
        print("\nCommits without a recorded task that touch files of the Where (write the **Hash** in the task and check it):")
        for short, subject, likely in orphans:
            print(f"  {short} {subject} -> likely {', '.join(likely)}")
    if unrelated:
        print(f"\n  INFO  {len(unrelated)} commit(s) in the period unrelated to the Where of any task (e.g. {unrelated[0][0]} {unrelated[0][1]})")

    problems = []
    if done_without:
        problems.append(f"{len(done_without)} done task(s) without **Hash** ({', '.join(done_without)})")
    if not_in_head:
        problems.append(f"{len(not_in_head)} hash(es) outside HEAD ({', '.join(not_in_head)})")
    if hash_not_done:
        problems.append(f"{len(hash_not_done)} task(s) with a hash and open boxes ({', '.join(hash_not_done)})")
    if orphans:
        problems.append(f"{len(orphans)} commit(s) without a recorded task")
    if problems:
        print(f"\nvalidate_tasks: {'; '.join(problems)} - reconcile the tasks.md with the history before resuming")
        return 1
    print("\nvalidate_tasks: tasks.md and commit history in sync")
    return 0


def header_field(lines, name):
    """Value of the first line '**Name**: value' outside the task bodies.

    The template puts the 'Execution Protocol' section before the block of fields, so
    the header is not simply 'before the first ##'. Looks for the first
    occurrence up to the start of the Task Breakdown (the task bodies have their own
    fields, but none with these names).
    """
    for ln in lines:
        s = ln.strip()
        if re.match(r"^##\s+Task Breakdown\b", s):
            break
        m = re.match(r"^\*\*" + re.escape(name) + r"\*\*\s*:\s*(.*)$", s, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def check_checkpoint(lines, errors):
    """Entry gate of the Execute: the tasks were approved by the user."""
    status = header_field(lines, "Status")
    if status is None:
        errors.append("checkpoint: line '**Status**:' missing in the header")
    elif status.strip("` ").lower() not in APPROVED_STATUS:
        errors.append(f"checkpoint: **Status** = '{status}' - the tasks must be approved by the user (Approved) before the Execute")
    for name in ("Aprovado por", "Data"):
        value = header_field(lines, name)
        if not value or UNFILLED_RE.search(value):
            errors.append(f"checkpoint: '**{al.both(name, 'tasks')}**:' missing or not filled in in the header")
    # Checkable approval: in automatic mode, only with the user's literal request quoted; never presumed.
    for name, kw in (("Aprovado por", {}), ("Modo de avanço", {"require_authorized": False})):
        value = header_field(lines, name)
        if value and not UNFILLED_RE.search(value):
            errors.extend(f"checkpoint: {p}" for p in check_approval(value, name, **kw))


def resolve_tasks(target, plan_dir):
    if target:
        if os.path.isfile(target):
            return target
        if os.path.isdir(target):
            if jp.has_doc(target, "tasks.md"):
                return jp.latest(target, "tasks.md")  # latest version (tasks_vN.md)
            return _autodetect(target)
        # Not a path: treat it as a feature name in <base>/<Project>/Plan/<name>/
        if jp.has_doc(os.path.join(plan_dir, target), "tasks.md"):
            return jp.latest(os.path.join(plan_dir, target), "tasks.md")
        return None
    return _autodetect(plan_dir)


def _autodetect(base):
    if not base or not os.path.isdir(base):
        return None
    features = [d for d in sorted(os.listdir(base)) if jp.has_doc(os.path.join(base, d), "tasks.md")]
    if len(features) == 1:
        return jp.latest(os.path.join(base, features[0]), "tasks.md")
    if len(features) == 0:
        return None
    print(
        "validate_tasks: several tasks.md found; pass one explicitly:\n  "
        + "\n  ".join(os.path.join(base, f, "tasks.md") for f in features),
        file=sys.stderr,
    )
    raise SystemExit(2)


def section_present(lines, name):
    return any(re.match(r"^#{1,4}\s+" + re.escape(name) + r"\b", ln.strip()) for ln in lines)


def section_slice(lines, name):
    """(start, end) of the body of a section '## name' (up to the next level 1-2 heading), or None."""
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^#{1,2}\s+" + re.escape(name) + r"\b", ln.strip()):
            start = i + 1
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start, len(lines)):
        if re.match(r"^#{1,2}\s+\S", lines[j].strip()):
            end = j
            break
    return (start, end)


def parse_tasks(lines):
    """Returns a dict: task_id -> {'deps', 'tests', 'gate', 'where', 'req'}."""
    tasks = {}
    current = None
    for ln in lines:
        m = TASK_RE.match(ln.strip())
        if m:
            current = m.group(1).upper()
            tasks[current] = {"deps": set(), "tests": None, "gate": None, "where": "", "req": None, "hash": None}
            continue
        if current is None:
            continue
        stripped = ln.strip()
        dm = re.match(r"^\*{0,2}Depends on\*{0,2}\s*:\s*(.*)$", stripped, re.IGNORECASE)
        if dm:
            body = dm.group(1)
            if "none" not in body.lower():
                for e in EDGE_RE.findall(body.upper()):
                    tasks[current]["deps"].add(e)
        wm = re.match(r"^\*{0,2}Where\*{0,2}\s*:\s*(.*)$", stripped, re.IGNORECASE)
        if wm:
            tasks[current]["where"] = wm.group(1)
        tm = re.match(r"^\*{0,2}Tests\*{0,2}\s*:\s*(.*)$", stripped, re.IGNORECASE)
        if tm:
            tasks[current]["tests"] = tm.group(1).strip()
        gm = re.match(r"^\*{0,2}Gate\*{0,2}\s*:\s*(.*)$", stripped, re.IGNORECASE)
        if gm:
            tasks[current]["gate"] = gm.group(1).strip()
        rm = re.match(r"^\*{0,2}Requirement\*{0,2}\s*:\s*(.*)$", stripped, re.IGNORECASE)
        if rm:
            tasks[current]["req"] = rm.group(1).strip()
        hm = HASH_RE.match(stripped)
        if hm:
            tasks[current]["hash"] = hm.group(1).lower()
    return tasks


def parse_task_bodies(lines):
    """task_id -> {'title', 'text'}: the title of the heading '### T<N>: title' and the body up to the next heading."""
    bodies = {}
    current = None
    for ln in lines:
        s = ln.strip()
        m = TASK_RE.match(s)
        if m:
            current = m.group(1).upper()
            bodies[current] = {"title": s.split(":", 1)[1].strip() if ":" in s else s, "lines": []}
            continue
        if re.match(r"^#{1,4}\s+\S", s):
            current = None
            continue
        if current is not None:
            bodies[current]["lines"].append(ln)
    return {tid: {"title": b["title"], "text": "\n".join(b["lines"]).strip()} for tid, b in bodies.items()}


LAYERS_NEEDING_TESTS = {"domain", "route", "repository"}


def check_tasks_jev(lines, tasks, company, strict_jev=False, config=None, args=None, explicit=True):
    """Granularity and layer per task through the JEV. Returns (errors, warnings, infos). It is never a gate."""
    import jev
    import jev_decide
    errors, warnings, infos = [], [], []
    bodies = parse_task_bodies(lines)
    items = [{"id": tid, "title": bodies.get(tid, {}).get("title", ""), "where": t["where"],
              "text": bodies.get(tid, {}).get("text", "")} for tid, t in tasks.items()]
    if not items:
        return errors, warnings, ["jev: no task to evaluate"]
    try:
        cfg = jev.resolve(company, False, config)
        result = jev_decide.task_check(cfg, items)
    except jev.JevUnavailable as e:
        # Implicit (--jev not given: it runs whenever the company's JEV is enabled): disabled = silence, not a line.
        return errors, warnings, ([f"jev unavailable ({e}) - granularity/layer check skipped"] if explicit else [])
    threshold = jev_decide.thresholds_for("task-check", cfg)["act"]
    sink = errors if (strict_jev and not cfg["shadow"]) else warnings
    flagged = 0
    layers = []
    for tid, t in tasks.items():
        r = result.get(tid, {})
        p = r.get("atomic_p")
        layer, lconf = r.get("layer"), r.get("layer_confidence") or 0.0
        if layer:
            layers.append(f"{tid} {layer} ({lconf:.2f})")
        msgs = []
        if p is not None and p < threshold:
            msgs.append(f"{tid}: jev - possibly more than one delivery (p atomic={p:.2f}, threshold {threshold:.2f}) - consider splitting")
        tests_none = (t["tests"] or "").lower().startswith("none")
        if tests_none and layer in LAYERS_NEEDING_TESTS and lconf >= 0.5:
            msgs.append(f"{tid}: jev - layer '{layer}' (confidence {lconf:.2f}) normally requires tests, but the task says `Tests: none` - check the Test Coverage Matrix")
        for msg in msgs:
            flagged += 1
            if cfg["shadow"]:
                infos.append("jev (shadow) " + msg)
            else:
                sink.append(msg)
    infos.append(f"jev: {len(items)} task(s) evaluated by the model {cfg['model']}, {flagged} finding(s)"
                 + (" - shadow mode: record only" if cfg["shadow"] else "") + (f"; layers: {', '.join(layers)}" if layers else ""))
    jev.record_calls(args, cfg, "task-check", "shadow" if cfg["shadow"] else ("act" if flagged else "ok"),
                     answer=f"{flagged}/{len(items)}")
    return errors, warnings, infos


def parse_phase_membership(lines):
    """Maps task_id -> phase index, read ONLY from the Execution Plan section.

    Inside '## Execution Plan', each '### Phase N' block lists the tasks of the
    phase (in the fenced diagram or in bullets); every T-ID cited in the block belongs
    to that phase. The Task Breakdown section and the execution map stay out - that was
    the bug that assigned the last phase to all the tasks.
    """
    sl = section_slice(lines, "Execution Plan")
    if sl is None:
        return {}
    membership = {}
    phase_idx = None
    for ln in lines[sl[0]:sl[1]]:
        s = ln.strip()
        pm = re.match(r"^#{2,4}\s+Phase\s+(\d+)", s, re.IGNORECASE)
        if pm:
            phase_idx = int(pm.group(1))
            continue
        if phase_idx is None:
            continue
        for tid in EDGE_RE.findall(s.upper()):
            membership.setdefault(tid, phase_idx)
    return membership


def parse_diagram_edges(lines):
    """Parses arrow chains 'Tx -> Ty' / 'Tx → Ty' in the fenced blocks of the
    Execution Plan section (only of it: the arrows of the execution map stand for
    execution order, not dependency). Returns (edges:set[(src,dst)], parsed:bool)."""
    sl = section_slice(lines, "Execution Plan")
    if sl is None:
        return set(), False
    edges = set()
    in_fence = False
    found_any_arrow = False
    for ln in lines[sl[0]:sl[1]]:
        if ln.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            continue
        norm = ln.replace("→", "->").replace("─▶", "->").replace("──", "-")
        if "->" not in norm:
            continue
        segments = re.split(r"->", norm)
        seq = []
        for seg in segments:
            ids = EDGE_RE.findall(seg.upper())
            seq.append(ids[-1] if ids else None)
        for a, b in zip(seq, seq[1:]):
            if a and b:
                edges.add((a, b))
                found_any_arrow = True
    return edges, found_any_arrow


def check_matrix(lines, errors):
    """Test Coverage Matrix with at least one real row (no placeholders)."""
    sl = section_slice(lines, "Test Coverage Matrix")
    if sl is None:
        return  # the missing section is already an error in REQUIRED_SECTIONS
    rows = [ln.strip() for ln in lines[sl[0]:sl[1]] if ln.strip().startswith("|")]
    data = [r for r in rows[2:] if not re.match(r"^\|[\s:|-]+\|$", r.replace(" ", ""))]
    real = [r for r in data if "[" not in r]
    if not real:
        errors.append(
            "Test Coverage Matrix without any real row - generate the matrix from the repository "
            "(step 1.5 of references/tasks.md); placeholders '[...]' do not count"
        )


def check_gate_commands(lines, errors, warnings=None):
    """Gate Check Commands with Quick, Full and Build filled in (no placeholder); Check and Sensor are
    recommended (warning), and a Quick that runs the whole suite becomes a warning."""
    sl = section_slice(lines, "Gate Check Commands")
    if sl is None:
        return
    warnings = warnings if warnings is not None else []
    body = lines[sl[0]:sl[1]]
    commands = {}
    for level in ("Quick", "Full", "Build", "Check", "Sensor"):
        required = level in ("Quick", "Full", "Build")
        row = next((ln for ln in body if re.match(rf"^\|\s*{level}\b", ln.strip(), re.IGNORECASE)), None)
        if row is None:
            if required:
                errors.append(f"Gate Check Commands has no row for level {level}")
            elif level == "Check":
                warnings.append("Gate Check Commands has no Check row (compile/typecheck + lint, no tests) - "
                                "end of phase and a task without tests will run the full Build")
            else:
                warnings.append("Gate Check Commands has no Sensor row (command with {tests}) - "
                                "the Verifier runs the runner directly on the test, with no record in the gate-log")
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", row.strip().strip("|"))]
        command = cells[2].strip("`").strip() if len(cells) >= 3 else ""
        if not command or command.startswith("["):
            (errors if required else warnings).append(
                f"Gate Check Commands: level {level} without a real command (still a placeholder)"
                + (" - the Execute and the Verifier depend on it" if required else ""))
            continue
        commands[level] = command
    quick = commands.get("Quick")
    if quick and "{changed" not in quick and "{affected" not in quick:
        if quick in (commands.get("Full"), commands.get("Build")) or WHOLE_SUITE_RE.search(quick):
            warnings.append("Gate Check Commands: the Quick runs the whole suite - slice it by the task's files "
                            "({changed:<ext>} / {affected_tests:<ext>} / {changed_dirs:<ext>}; references/tasks.md › Gate Check Commands)")
    if quick and re.search(r"-count=1\b", quick):
        warnings.append("Gate Check Commands: `-count=1` in the Quick turns off Go's test cache - keep it only in the Build")
    sensor = commands.get("Sensor")
    if sensor and "{tests}" not in sensor:
        warnings.append("Gate Check Commands: the Sensor row does not use {tests} - each mutation would run the whole command")


def _cells(row):
    return [c.strip() for c in re.split(r"(?<!\\)\|", row.strip().strip("|"))]


def _plain_command(text):
    return re.sub(r"\s+", " ", text.replace("\\|", "|").replace("`", "")).strip()


def gate_command(lines, level):
    """The command of one level of the Gate Check Commands (backticks and `\\|` undone), or None."""
    sl = section_slice(lines, "Gate Check Commands")
    if sl is None:
        return None
    for ln in lines[sl[0]:sl[1]]:
        if re.match(rf"^\|\s*{level}\b", ln.strip(), re.IGNORECASE):
            cells = _cells(ln)
            return _plain_command(cells[2]) if len(cells) >= 3 else None
    return None


def check_pre_pr(lines, mode, errors, warnings):
    """`## Pre-PR Coverage`: each step the project's CI runs on a pull request - lint, typecheck, build, tests - is a
    fragment of the Build command (or `n/a - <reason>`). The Build runs once, on the commit that is published
    (validate_state.py ties it to HEAD), so a step that is not in it is a step nobody ran before the pull request.

    mode: 'required' (missing section = error), 'expected' (missing = warning: tasks approved before the section
    existed) or 'optional' (the compact flow). A section that is present is always checked."""
    sl = section_slice(lines, PRE_PR_SECTION)
    hint = ("add `## Pre-PR Coverage` with one row per step - Lint, Typecheck, Build, Tests - and, in `Covered by`, the "
            "part of the Build command that runs it, or `n/a - <reason>` (references/tasks.md › Pre-PR Coverage)")
    if sl is None:
        if mode == "required":
            errors.append(f"required section missing: ## {PRE_PR_SECTION} - {hint}")
        elif mode == "expected":
            warnings.append(f"## {PRE_PR_SECTION} missing - {hint} (ignore if this tasks.md is older than the section)")
        return
    body = [ln.strip() for ln in lines[sl[0]:sl[1]] if ln.strip().startswith("|")]
    build = gate_command(lines, "Build")
    for step, pattern in PRE_PR_STEPS:
        row = next((ln for ln in body if re.match(rf"^\|\s*(?:{pattern})\s*\|", ln, re.IGNORECASE)), None)
        if row is None:
            errors.append(f"{PRE_PR_SECTION}: no row for {step} - {hint}")
            continue
        cells = _cells(row)
        covered = _plain_command(cells[1]) if len(cells) >= 2 else ""
        if not covered or covered.startswith("["):
            errors.append(f"{PRE_PR_SECTION}: {step} still a placeholder - write the part of the Build command that runs it, "
                          "or `n/a - <reason>`")
            continue
        na = PRE_PR_NA_RE.match(covered)
        if na:
            if len((na.group("reason") or "").strip()) < 4:
                errors.append(f"{PRE_PR_SECTION}: {step} is `n/a` without a reason - say why the project has no {step.lower()} "
                              "(`n/a - <reason>`)")
            continue
        if build and covered not in build:
            errors.append(f"{PRE_PR_SECTION}: {step} is covered by `{covered}`, which is not part of the Build command "
                          f"(`{build[:90]}`) - the Build is what runs on the commit that is published: put the step in it")


def pre_pr_mode(lines, args):
    """'required' | 'expected' | 'optional' for check_pre_pr (see there)."""
    if getattr(args, "require_ci_parity", False):
        return "required"
    profile = (header_field(lines, "Perfil") or "").strip().lower().split(" ")[0].strip("*`")
    if profile in QUICK_PROFILES:
        return "optional"
    status = (header_field(lines, "Status") or "").strip("` ").lower()
    return "expected" if status in APPROVED_STATUS else "required"


def parse_scenarios(lines):
    """Acceptance scenarios of the tasks.md: None when the section is missing; otherwise
    {'na': reason | None, 'rows': [{id, scenario, requirement, task, kind, expected}], 'not_covered': {IDs},
     'columns': missing column names}. Template placeholders (`[...]`) are not rows."""
    sl = section_slice(lines, SCENARIOS_SECTION)
    if sl is None:
        return None
    body = [ln.strip() for ln in lines[sl[0]:sl[1]]]
    out = {"na": None, "rows": [], "not_covered": set(), "columns": []}
    for ln in body:
        plain = ln.lstrip("> ").strip()
        if SCENARIOS_NA_RE.match(plain):
            out["na"] = plain
        m = NOT_COVERED_RE.match(plain)
        if m:
            out["not_covered"] |= set(REQ_ID_TOKEN_RE.findall(m.group(1).upper()))
    table = [ln for ln in body if ln.startswith("|")]
    if not table:
        return out
    header = [c.strip().strip("*`").lower() for c in re.split(r"(?<!\\)\|", table[0].strip("|"))]
    out["columns"] = [c for c in SCENARIO_COLUMNS if c not in header]
    if out["columns"]:
        return out
    pos = {c: header.index(c) for c in SCENARIO_COLUMNS}
    for row in table[1:]:
        if re.match(r"^\|[\s:|-]+\|$", row.replace(" ", "")):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", row.strip("|"))]
        cells += [""] * (len(header) - len(cells))
        if cells[pos["id"]].startswith("["):
            continue  # template placeholder
        out["rows"].append({"id": cells[pos["id"]].strip("*`"), "scenario": cells[pos["scenario"]],
                            "requirement": cells[pos["requirement"]], "task": cells[pos["task"]],
                            "kind": cells[pos["kind"]].strip("*`"), "expected": cells[pos["expected result"]]})
    return out


def check_scenarios(lines, tasks, spec_ids, inline_spec, mode, errors, warnings):
    """`## Acceptance Scenarios`: what the acceptance tests stage runs after the Validation.

    mode: 'required' (missing section = error), 'expected' (missing = warning: tasks approved before the stage
    existed) or 'optional' (missing = nothing: the stage does not apply to the repository). A section that is
    present is always checked."""
    sc = parse_scenarios(lines)
    hint = ("add `## Acceptance Scenarios` (one row per scenario: ID CT-NN, requirement, task, kind api | ui | manual, "
            "expected result - references/tasks.md), or `N/A - <reason>` in it when nothing of the feature can be observed from outside")
    if sc is None:
        if mode == "required":
            errors.append(f"required section missing: ## {SCENARIOS_SECTION} - the acceptance tests stage runs for this repository; {hint}")
        elif mode == "expected":
            warnings.append(f"## {SCENARIOS_SECTION} missing - the acceptance tests stage will have to derive the scenarios; "
                            f"{hint} (ignore if this tasks.md is older than the stage)")
        return
    if sc["columns"]:
        errors.append(f"{SCENARIOS_SECTION}: column(s) missing in the table: {', '.join(sc['columns'])} "
                      f"(expected: ID | Scenario | Requirement | Task | Kind | Expected result)")
        return
    if not sc["rows"]:
        if not sc["na"]:
            errors.append(f"{SCENARIOS_SECTION} without any real row - list the scenarios or write `N/A - <reason>`; "
                          "placeholders '[...]' do not count")
        return
    seen = set()
    covered = set()
    for row in sc["rows"]:
        sid = row["id"].upper()
        label = sid or "(no ID)"
        if not SCENARIO_ID_RE.match(sid):
            errors.append(f"{SCENARIOS_SECTION}: ID '{row['id']}' invalid (expected CT-NN, e.g. CT-01)")
        elif sid in seen:
            errors.append(f"{SCENARIOS_SECTION}: {sid} repeated - each scenario has its own ID")
        seen.add(sid)
        if not row["scenario"] or row["scenario"].startswith("["):
            errors.append(f"{label}: `Scenario` empty - say the behavior the scenario verifies")
        if not row["expected"] or row["expected"].startswith("["):
            errors.append(f"{label}: `Expected result` empty - without it the scenario cannot pass or fail")
        kind = row["kind"].strip().lower()
        base = re.split(r"[\s:(-]", kind, maxsplit=1)[0]
        if base not in SCENARIO_KINDS:
            errors.append(f"{label}: `Kind` = '{row['kind']}' invalid (expected api | ui | manual)")
        elif base == "manual" and not re.search(r"manual\s*[-:(]\s*\S{3,}", kind):
            errors.append(f"{label}: `Kind: manual` without the reason - write `manual - <why it cannot be automated>`")
        refs = set(EDGE_RE.findall(row["task"].upper()))
        if not refs:
            errors.append(f"{label}: `Task` empty - name the task(s) that deliver the scenario (e.g. T4)")
        for t in sorted(refs - set(tasks), key=_tnum):
            errors.append(f"{label}: `Task` cites {t}, which is not in the Task Breakdown")
        reqs = {r for r in REQ_ID_TOKEN_RE.findall(row["requirement"].upper())
                if not SCENARIO_ID_RE.match(r) and not r.startswith("CLR-")}
        if not reqs and not (inline_spec and "inline" in row["requirement"].lower()):
            errors.append(f"{label}: `Requirement` empty - every scenario proves a requirement of the spec"
                          + (" (with an inline spec, use `inline`)" if inline_spec else ""))
        if spec_ids:
            unknown = sorted(reqs - spec_ids)
            if unknown:
                errors.append(f"{label}: `Requirement` cites ID(s) that do not exist in the spec: {', '.join(unknown)}")
            covered |= reqs & spec_ids
    if spec_ids:
        missing = sorted(spec_ids - covered - sc["not_covered"])
        if missing:
            warnings.append(f"{SCENARIOS_SECTION}: requirement(s) without a scenario: {', '.join(missing)} - add a scenario or "
                            "list them in `**Not covered**: <ID> - <reason>`")


def acceptance_applies(args):
    """True when the acceptance tests stage runs for the repository of --root: the company of --company has a tests
    file, turned on, with an entry for it. Any doubt (no company, file missing or invalid) = False: never a gate
    by accident."""
    company = getattr(args, "company", None)
    if not company:
        return False
    try:
        import acceptance_config as ac
        import jarvis_company as jc
        t = jc.resolve(company, getattr(args, "config", None))["tests"]
        if not t or not t["enabled"] or not t["exists"]:
            return False
        root = os.path.abspath(getattr(args, "root", ".") or ".")
        top = _git(root, "rev-parse", "--show-toplevel") or root
        return ac.find_project(ac.load(t["path"]), os.path.basename(os.path.normpath(top.strip()))) is not None
    except Exception:
        return False


def scenarios_mode(lines, args):
    """'required' | 'expected' | 'optional' for check_scenarios (see there)."""
    if getattr(args, "require_scenarios", False):
        return "required"
    profile = (header_field(lines, "Perfil") or "").strip().lower().split(" ")[0].strip("*`")
    if profile in QUICK_PROFILES or not acceptance_applies(args):
        return "optional"   # the compact flow only runs the scenarios it chose to write
    status = (header_field(lines, "Status") or "").strip("` ").lower()
    return "expected" if status in APPROVED_STATUS else "required"


def load_spec_ids(feature_dir):
    """Requirement IDs of the spec next to the tasks.md, or None when there is no spec.md."""
    spec = jp.latest(feature_dir, "spec.md")
    if not os.path.isfile(spec):
        return None
    from validate_spec import check_spec  # noqa: E402 (late import, avoids the cost when unused)
    _, _, info = check_spec(al.read(spec, "spec").splitlines())
    return info["req_ids"]


def check_decisions(lines, errors, warnings):
    """An inline spec has no clarify.md: its development decisions (scope boundary, new dependency, existing tests
    in conflict, contract change, data migration, how to test) live in the `**Decisions**` header, so the Execute
    applies them instead of stopping to ask (references/specify.md › Development Decisions)."""
    value = header_field(lines, "Decisões")
    status = (header_field(lines, "Status") or "").strip("` ").lower()
    if value is None:
        msg = ("header `**Decisions**:` missing - an inline spec records there the development decisions taken in the "
               "Specify (`topic: decision · topic: decision`, or `none - <reason>`), as in the template")
        if status in APPROVED_STATUS:
            warnings.append(msg + " (approved before the field existed)")
        else:
            errors.append(msg)
    elif not value.strip() or PLACEHOLDER_RE.match(value) or value.strip().startswith(("<", "[")):
        errors.append(f"`Decisions` = '{value}' is a placeholder - write the decisions, or `none - <reason>`")


def check(tasks_path, require_cycle=False, scenarios="optional", pre_pr="optional"):
    lines = read_tasks(tasks_path)
    errors, warnings = [], []

    for name in REQUIRED_SECTIONS:
        if not section_present(lines, name):
            errors.append(f"required section missing: ## {name}")

    tasks = parse_tasks(lines)
    if not tasks:
        errors.append("no task (### T1: ...) parsed - the Tasks phase is mandatory and the tasks.md needs at least one task")
        return errors, warnings

    check_matrix(lines, errors)
    check_gate_commands(lines, errors, warnings)
    check_pre_pr(lines, pre_pr, errors, warnings)

    cycle = header_field(lines, "Ciclo")
    if cycle is None and require_cycle:
        errors.append("header `**Cycle**: tdd` missing - this flow requires it (tests first, seen failing, then the "
                      "implementation): add `**Cycle**: tdd` to the header, as in the template")
    elif cycle is None:
        warnings.append("header `**Cycle**: tdd` missing - without it the gates do not require the red run of each task "
                        "(tests seen failing before the implementation); add it unless this tasks.md is older than the cycle")
    elif not cycle.strip().strip("*`").lower().startswith("tdd"):
        errors.append(f"`Cycle` = '{cycle}' invalid (expected `tdd`: tests first, seen failing, then the implementation)")

    # Field presence + granularity signal.
    spec_header = (header_field(lines, "Spec") or "").lower()
    inline_spec = spec_header.startswith("inline") or " inline" in spec_header
    if inline_spec:
        check_decisions(lines, errors, warnings)
    for tid, t in tasks.items():
        if t["tests"] is None:
            errors.append(f"{tid}: field `Tests` missing")
        elif t["tests"].lower().startswith("none"):
            warnings.append(f"{tid}: Tests: none - confirm that the Test Coverage Matrix says 'none' for this layer")
        if t["gate"] is None:
            errors.append(f"{tid}: field `Gate` missing")
        elif "[" in t["gate"] or t["gate"].strip().lower() not in GATE_VALUES:
            errors.append(f"{tid}: `Gate` = '{t['gate']}' invalid (expected check | quick | full | build, from the Gate Check Commands)")
        if t["req"] is None or PLACEHOLDER_RE.match(t["req"] or ""):
            if not inline_spec:
                errors.append(f"{tid}: field `Requirement` missing or a placeholder - every task traces a requirement of the spec (with an inline spec, use `Requirement: inline`)")
        files = FILE_HINT_RE.findall(t["where"])
        if len(set(files)) > 1:
            warnings.append(f"{tid}: `Where` cites several files {sorted(set(files))} - granularity signal, consider splitting")

    # Spec -> tasks traceability (when there is a spec.md next to it).
    spec_ids = None
    if not inline_spec:
        spec_ids = load_spec_ids(os.path.dirname(os.path.abspath(tasks_path)))
        if spec_ids is None:
            warnings.append("spec.md missing next to the tasks.md - spec -> tasks traceability not cross-checked")
        elif spec_ids:
            covered = set()
            for tid, t in tasks.items():
                refs = set(REQ_ID_TOKEN_RE.findall((t["req"] or "").upper()))
                refs = {r for r in refs if not r.startswith("CLR-") and not re.match(r"^T\d+$", r)}
                unknown = sorted(refs - spec_ids)
                if unknown:
                    errors.append(f"{tid}: `Requirement` cites ID(s) that do not exist in the spec: {', '.join(unknown)}")
                covered |= refs & spec_ids
            missing = sorted(spec_ids - covered)
            if missing:
                errors.append("spec requirements without any task (broken traceability): " + ", ".join(missing))

    check_scenarios(lines, tasks, spec_ids, inline_spec, scenarios, errors, warnings)

    # Dependency on a later phase.
    membership = parse_phase_membership(lines)
    for tid, t in tasks.items():
        p_here = membership.get(tid)
        if p_here is None:
            continue
        for dep in t["deps"]:
            p_dep = membership.get(dep)
            if p_dep is not None and p_dep > p_here:
                errors.append(f"{tid} (phase {p_here}) depends on {dep} (phase {p_dep}) - dependencies must point backwards or to the same phase")

    # Diagram vs definition cross-check (best effort, only in the Execution Plan).
    edges, parsed = parse_diagram_edges(lines)
    if not parsed:
        warnings.append("arrows of the Execution Plan diagram not parsed with confidence - diagram/definition cross-check skipped (check by hand)")
    else:
        def intra_phase(a, b):
            # Parity applies only within a phase. A backward dependency
            # between phases is validated by the later-phase check above and does not need
            # an arrow in the diagram; the diagrams are drawn per phase, so edges between
            # phases are out of scope here.
            pa, pb = membership.get(a), membership.get(b)
            if pa is None or pb is None:
                return True  # unknown phase -> keep the parity as best effort
            return pa == pb

        dep_edges = set()
        for tid, t in tasks.items():
            for dep in t["deps"]:
                dep_edges.add((dep, tid))  # the arrow points dep -> task
        only_in_diagram = {(a, b) for (a, b) in (edges - dep_edges) if intra_phase(a, b)}
        only_in_defs = {(a, b) for (a, b) in (dep_edges - edges) if intra_phase(a, b)}
        for a, b in sorted(only_in_diagram):
            if a in tasks and b in tasks:
                errors.append(f"the diagram shows {a} -> {b}, but {b} has no matching `Depends on: {a}`")
        for a, b in sorted(only_in_defs):
            if a in tasks and b in tasks:
                errors.append(f"{b} declares `Depends on: {a}`, but the diagram has no arrow {a} -> {b}")

    return errors, warnings


EXISTING_MARK_RE = re.compile(r"\((?:modificar|alterar|editar|existente|modify|update|existing)\b", re.IGNORECASE)


def check_where(tasks, args):
    """Checks the `Where` of the tasks against the repository, through the code graph. Only runs when --root is a
    git repository with indexable code; any failure of the graph = nothing to say (it is never a gate).
    Returns (warnings, infos)."""
    warnings, infos = [], []
    root = os.path.abspath(getattr(args, "root", ".") or ".")
    if _git(root, "rev-parse", "--show-toplevel") is None:
        return warnings, infos
    try:
        import code_graph
        graph = code_graph.open_graph(root, code_graph.store_for(args))
    except Exception:
        return warnings, infos
    if not graph.files:
        return warnings, infos
    existing, new = set(), set()
    for tid, t in tasks.items():
        marked = bool(EXISTING_MARK_RE.search(t["where"] or ""))
        for f in sorted(where_files(t["where"])):
            if os.path.splitext(f)[1].lower() not in code_graph.LANG_BY_EXT:
                continue
            hits = graph.match(f)
            if len(hits) > 1:
                warnings.append(f"{tid}: `Where` = {f} matches {len(hits)} files ({', '.join(hits[:3])}...) - use the full path")
            elif hits or os.path.isfile(os.path.join(root, f)):
                existing.update(hits or [f])
            elif marked:
                warnings.append(f"{tid}: `Where` marks {f} as existing, but the file does not exist in the repository - check the path "
                                f"(code_graph.py search {os.path.splitext(os.path.basename(f))[0]})")
            else:
                new.add(f)
    if existing or new:
        reach = graph.dependents(sorted(existing), 2)
        dependents = sum(1 for f in reach if not graph.files[f]["t"])
        infos.append(f"Where: {len(existing)} existing file(s), {len(new)} new; {dependents} dependent(s) up to 2 levels "
                     f"(code graph) - `--files-touched {len(existing) + len(new)}` in jev_decide.py scope")
    return warnings, infos


def chain_passthrough(args, jev=True):
    """Arguments the chained gates inherit: the company (its JEV block, its language) and, for the gates that consult
    the JEV, --no-jev."""
    argv = []
    if getattr(args, "company", None):
        argv += ["--company", args.company]
    if jev and getattr(args, "jev", None) is False:
        argv.append("--no-jev")
    if getattr(args, "config", None):
        argv += ["--config", args.config]
    return argv


def chain_gates(tasks_path, args):
    """Chains the gates of the previous phases (entry gate of the Execute).

    - Inline spec: satisfied by the confirmation in the chat (nothing to run).
    - Otherwise: validate_spec --checkpoint must pass.
    - **Plan**: N/A -> Plan skipped with confirmation (nothing to run); otherwise
      validate_plan --checkpoint must pass.
    Returns the number of chained gates that failed.
    """
    lines = read_tasks(tasks_path)
    feature_dir = os.path.dirname(os.path.abspath(tasks_path))
    failures = 0

    spec_header = (header_field(lines, "Spec") or "").lower()
    inline_spec = spec_header.startswith("inline") or " inline" in spec_header
    if inline_spec:
        print("  CHAIN inline spec - Specify gate satisfied by the confirmation in the chat")
    else:
        print(f"\n--- chained gate: validate_spec --checkpoint ({feature_dir}) ---")
        import validate_spec
        rc = validate_spec.main([feature_dir, "--checkpoint"] + chain_passthrough(args))
        if rc != 0:
            failures += 1
            print("  CHAIN ERROR the Specify gate (validate_spec --checkpoint) failed - the Execute does not start without it")

    plan_header = header_field(lines, "Plan") or ""
    plan_na = plan_header.strip().lower().startswith("n/a")
    plan_path = jp.latest(feature_dir, "plan.md")
    if plan_na:
        if os.path.isfile(plan_path):
            print("  CHAIN WARN header **Plan** says N/A, but there is a plan.md - check which one holds")
        else:
            print("  CHAIN Plan skipped with the user's confirmation (header **Plan**: N/A)")
    elif not plan_header and not os.path.isfile(plan_path):
        failures += 1
        print("  CHAIN ERROR header '**Plan**:' missing and no plan.md - record 'N/A - Plan skipped with the user's confirmation: <reason>' or run the Plan")
    else:
        print(f"\n--- chained gate: validate_plan --checkpoint ({feature_dir}) ---")
        import validate_plan
        rc = validate_plan.main([feature_dir, "--checkpoint"] + chain_passthrough(args, jev=False))
        if rc != 0:
            failures += 1
            print("  CHAIN ERROR the Plan gate (validate_plan --checkpoint) failed - the Tasks does not close without it")

    return failures


def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_tasks.py", description="Pre-approval checks for the tasks.md of a feature.")
    p.add_argument("target", nargs="?", default=None)
    jp.add_arguments(p)
    p.add_argument("--checkpoint", action="store_true", help="requires the user's approval recorded in the tasks.md header and chains the previous gates")
    p.add_argument("--no-chain", action="store_true", help="with --checkpoint, does not run the gates of the previous phases")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--require-cycle", action="store_true",
                   help="a tasks.md without `**Cycle**: tdd` in the header fails (default: warning - it may be older than the cycle)")
    p.add_argument("--require-scenarios", action="store_true",
                   help="a tasks.md without `## Acceptance Scenarios` fails, whatever its status (default: only while it is a Draft and "
                        "the acceptance tests stage applies to the repository)")
    p.add_argument("--require-ci-parity", action="store_true",
                   help="a tasks.md without `## Pre-PR Coverage` fails, whatever its status (default: only while it is a Draft)")
    p.add_argument("--commits", action="store_true", help="only the task <-> commit table (the '**Hash**' of each task checked in the git of --root) for the resume; does not run the chained gates")
    p.add_argument("--jev", dest="jev", action="store_true", default=None, help="granularity and code layer of each task through the JEV (TypeSafe) of the company of --company (WARN). Default: on whenever that JEV is enabled; --no-jev turns it off")
    p.add_argument("--no-jev", dest="jev", action="store_false", help="does not consult the JEV in this run")
    p.add_argument("--strict-jev", action="store_true", help="the JEV findings become ERROR (never in shadow mode)")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    plan_dir = None if args.target and os.path.exists(args.target) else jp.from_args(args, "validate_tasks").plan
    tasks_path = resolve_tasks(args.target, plan_dir)
    if not tasks_path:
        print("validate_tasks: could not locate a tasks.md. The Tasks phase is mandatory: generate the tasks.md before the Execute (references/tasks.md). Pass a path or the task ID, and check JARVIS_ARTIFACTS_DIR / --project.", file=sys.stderr)
        return 2

    if args.commits:
        return report_commits(tasks_path, args.root)

    task_lines0 = read_tasks(tasks_path)
    errors, warnings = check(tasks_path, require_cycle=args.require_cycle, scenarios=scenarios_mode(task_lines0, args),
                             pre_pr=pre_pr_mode(task_lines0, args))
    infos = []
    if not errors:
        ww, wi = check_where(parse_tasks(read_tasks(tasks_path)), args)
        warnings += ww
        infos += wi
    # None = implicit: only the company's block (--company), never the root one (a run without a company sends nothing
    # to the API); True = --jev (root block fallback as before); False = --no-jev
    if (args.jev is True or (args.jev is None and getattr(args, "company", None))) and not args.commits:
        with open(tasks_path, "r", encoding="utf-8") as f:
            task_lines = f.read().splitlines()
        je, jw, ji = check_tasks_jev(task_lines, parse_tasks(task_lines), getattr(args, "company", None),
                                     args.strict_jev, args.config, args, explicit=bool(args.jev))
        errors += je
        warnings += jw
        infos += ji
    chained_failures = 0
    if args.checkpoint:
        check_checkpoint(read_tasks(tasks_path), errors)
        if not args.no_chain:
            chained_failures = chain_gates(tasks_path, args)

    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")
    for i in infos:
        print(f"  INFO  {i}")
    fail = errors or chained_failures or (warnings and args.strict)
    print(f"\nvalidate_tasks: {len(errors)} error(s), {len(warnings)} warning(s), {chained_failures} chained gate(s) failed in {tasks_path}")
    return 1 if fail else 0


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("validate_tasks", main))
