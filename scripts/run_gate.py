#!/usr/bin/env python3
"""
run_gate.py - runs the gate (Check / Quick / Full / Build / Sensor / Red) of a feature and records the result.

The tasks.md of every feature has the table `## Gate Check Commands` (Gate Level |
When to Use | Command). This script reads the command of the requested level, runs it
through the shell at the repository root, parses the test count from the output and
appends ONE JSON line to <artifacts>/Plan/<ID_Task>/gate-log.jsonl. That way the
Execute, the Verifier and the statistics have a checkable record of each gate,
instead of trusting that the model ran (and read) the tests. Standard library only.

How it works:
  1. Locates <artifacts>/Plan/<ID_Task>/tasks.md (same resolution as validate_tasks:
     the task ID, or a path to the tasks.md / feature directory).
  2. Takes the `Command` of the row whose `Gate Level` matches --level (case-insensitive;
     backticks around the command are removed; `\\|` becomes `|`).
  3. Runs the command with shell=True, cwd=--root, timing it; shows the last ~40 lines when the command fails and the last 8 when it passes
     of the combined output (stdout + stderr) and the exit code.
  4. Counts the tests from the OUTPUT (not from the command): pytest, jest, vitest, go test,
     dotnet test and cargo test; unknown runner -> null counts.
  5. Writes the record to gate-log.jsonl:
       {"ts", "feature", "level", "command", "exit", "tests_total", "tests_passed",
        "tests_failed", "tests_skipped", "runner", "duration_s", "task", "allow_decrease", "head", "tree", "content"}
     `content` is the git tree of the code the command ran on (git_tree.content_tree: what a commit of everything
     would record). validate_state.py and push_feature.py compare it with the tree of HEAD: the commit that is
     published must be the one that passed the Build, not an earlier one.

Count rule (deleted or skipped tests do not go unnoticed): before writing, the script
reads the previous records OF THE SAME LEVEL and compares the current tests_total
with the highest one seen so far. If it dropped, it prints
  ERROR test count dropped (M -> N) - tests deleted/skipped? use --allow-decrease "<reason>" if intentional
and exits with 1 EVEN IF the command passed (the record is written anyway).
With --allow-decrease "<reason>", the reason is recorded, the gate does not fail because of it and
the count of that record becomes the new baseline: the records before an
allow-decrease are ignored in the following comparisons.

Two more rules close what the count does not see - a test that stopped running while the total stays
the same (a skipped test is still counted; a deleted test replaced by another keeps the total):

  Skipped rule: with the same baseline of the count rule (same level, no slice, reset by an
  allow-decrease) and only among the runs whose command passed, tests_skipped is compared with the
  LOWEST one seen so far. If it rose, it prints
    ERROR skipped tests rose (M -> N) - a test turned into a skip? use --allow-decrease "<reason>" if intentional
  and exits with 1.

  Name rule: the test files changed since the base of the branch (merge-base of HEAD with the default
  branch of the remote; --base-ref forces another ref) are read at the base and now, statically
  (tests_inventory.py - nothing runs at the base). A test that existed at the base and is gone, or that
  gained a skip marker, fails the gate with the list `<path>::<test>`, at the quick, full and build
  levels - with a slice too, and even when no command ran (a deleted test file leaves nothing in the
  scope). --allow-decrease "<reason>" accepts the names of that run: they go to `tests_ack` and the
  following runs do not point them out again. Without a base (not a git repository, no default branch)
  the rule does not apply and the gate says so.

The last line printed always has this format (for the statistics hook to read):
  run_gate: level=<l> exit=<n> tests=<total|n/d> passed=<p|n/d> failed=<f|n/d> runner=<r> result=<PASS|FAIL|n/d> log=<path>
`result` is the gate verdict (the same as the script's exit code). The statistics read it from the output because the
exit code is lost when the output is piped (`| tail`) or when the gate runs in the background. Even so, do not
pipe the gate: the output is already short and the exit code is what tells the flow to stop.

What avoids rework (none of this changes what the gate checks):
  - Line ending: before running, the CHANGED files with the wrong LF/CRLF are normalized
    (check_eol.py; only the ones in `git status`, milliseconds). `--no-eol` turns it off.
  - Cache per tree: each record carries `tree` (HEAD + local changes). If there is already a PASS
    of the same level and command - or a Build - for the SAME tree, the gate does not run again: it writes a
    `cached` record and exits with 0. `--no-cache` forces the run (flaky test, external service).
  - Timeout: the command is killed (with its children) when it exceeds the level's limit and the gate fails with
    exit 124. Defaults in DEFAULT_TIMEOUT; `--timeout <s>` or JARVIS_GATE_TIMEOUT change it (0 = no limit).
  - Scope: `{changed}`, `{changed:ts,tsx}`, `{changed_dirs}` and `{changed_dirs:go}` in the command become
    the files (or the `./dir` folders) changed and not yet committed - with a clean tree, the ones of the
    last commit. A segment between `&&` whose placeholder ends up empty is skipped. `scoped` record: its
    test count does not enter the count rule (each task runs a different slice).
    `{affected_tests}`, `{affected_tests:ts,tsx}` and `{affected_test_dirs:go}` become the TESTS the code
    graph (code_graph.py) reaches from the changed files: the test itself, the ones in the same package,
    the ones that import the file (up to 2 levels) and the same-name neighbors. More than 60 tests become
    their folders. Without a graph (language outside the index), only the tests among the changed files count.
  - Parallel: parts separated by ` +++ ` run at the same time; the first one that fails brings down the others.
  - Check level (compile/typecheck + lint, no tests): without the Check row in tasks.md, it falls back to Build.
  - Sensor level (Verifier mutations): runs the Sensor row with `{tests}` = --tests; the exit code
    is the command's (≠ 0 = the tests caught the mutation) and `result=n/d` - it is not a gate verdict.

Merged level (what the pull request's CI builds). `--level merged` runs the Build row in a throwaway worktree that holds
HEAD merged with the base of the pull request (--base-ref, default the remote's default branch, fetched first), prepared
with the company's `worktree.copy` / `worktree.setup`. The record carries `merged_base` (the base commit) and the
`content` of the merge; it is not a closing gate and enters no count rule. A merge that does not apply exits with 1
(`result=FAIL`, conflict). push_feature.py runs it when `companies[].ci.merged_build` is true and the base moved.

Test first (red -> green). The Red level is the proof that the tests of a task were written and seen failing
BEFORE the implementation:
  - `--level red --task T3 --tests "<new test files>"` runs the Red row of the table - or, without one, the Sensor
    row - with `{tests}` = --tests. The verdict is INVERTED: the command failing is `result=PASS` (exit 0 of the
    script); the command passing is `result=FAIL` (the tests pass without the implementation: they prove nothing).
    The record carries `red`: "tests" (the runner counted failing tests) or "error" (it failed without a failing
    test in the count - compilation or collection; it only counts when the missing symbol is one the task creates).
    No cache, no count rule, no name rule.
  - A tasks.md whose header says `**Cycle**: tdd` (`**Ciclo**: tdd`) makes the green gate demand it: quick, full or
    build with `--task T3`, on a task whose `Tests` is not `none`, fails before running when the gate-log has no
    Red PASS for T3. `--no-red "<reason>"` records why the task has no red (a refactoring that changes no
    behavior, a test for behavior that already existed) and lets the gate run. A tasks.md without the header is
    older than the cycle: nothing is demanded.

Usage:
  python3 <jarvis-root>/scripts/run_gate.py <ID_Task> --level check|quick|full|build|sensor|red [--task T3]
                                          [--stage execute|verifier|validation] [--tests "<files>"]
                                          [--allow-decrease "<reason>"] [--no-red "<reason>"] [--base-ref REF] [--timeout S]
                                          [--no-cache] [--no-eol] [--dry-run]
                                          [--company <id>] [--root <repo>] [--project NAME] [--base DIR]

  --level           Level of the Gate Check Commands table.
  --task            Task (e.g. T3) this gate refers to; it only goes to the record.
  --stage           Stage that ran the gate (default: execute with --task, verifier on sensor); it only goes to the record.
  --tests           Test files/filter that cover the mutation (sensor level) or the new tests of the task
                    (red level); becomes `{tests}`.
  --no-red          Reason why the task has no red run (refactoring, behavior that already existed); recorded.
  --allow-decrease  Reason why, in this run, the test count may drop, the skipped tests may rise or a test of
                    the base may be gone or skipped.
  --base-ref        Ref the test names are compared with (default: the default branch of the remote).
  --timeout         Limit in seconds (0 = no limit).
  --no-cache        Runs even with a PASS recorded for the same tree.
  --no-eol          Does not check or normalize the line ending of the changed files.
  --dry-run         Shows the resolved command; does not run or write.

Exit codes: 0 gate passed, 1 command exited with an error (timeout = exit 124 in the record),
            test count dropped, skipped tests rose or a test of the base is gone or skipped, 2 usage
            error (tasks.md/table/level missing, base not configured, --base-ref that is not a ref, or the working
            folder is in use by another feature - worktree.py).
            On the sensor level: the exit code of the command itself.
            On the red level: 0 when the tests failed (red seen), 1 when they passed or the command timed out.
            A green gate of a task with tests and no red recorded (tasks.md with `Cycle: tdd`): 1, nothing runs.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_eol  # noqa: E402
import git_tree  # noqa: E402
import worktree  # noqa: E402
import jarvis_paths as jp  # noqa: E402
from validate_tasks import header_field, parse_tasks, resolve_tasks, section_slice  # noqa: E402 (pure functions only)

# Force UTF-8 output (the Windows console defaults to cp1252 and corrupts accented characters).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

LEVELS = ("check", "quick", "full", "build", "sensor", "red", "merged")
STAGES = ("execute", "verifier", "validation", "push")
DEFAULT_TIMEOUT = {"check": 900, "quick": 900, "full": 1800, "build": 2700, "sensor": 900, "red": 900}  # seconds
ENV_TIMEOUT = "JARVIS_GATE_TIMEOUT"
TIMEOUT_EXIT = 124
PARALLEL_SEP = " +++ "
UNCOUNTED_LEVELS = ("check", "sensor", "red", "merged")  # no test count, skipped or name rule
TESTS_ARG_LEVELS = ("sensor", "red")  # the command takes {tests} from --tests; never cached
RED_DEMANDED_LEVELS = ("quick", "full", "build")  # green gates of a task: they demand its red (Cycle: tdd)
CYCLE_LABELS = ("Cycle", "Ciclo")
MAX_NAMES_SHOWN = 20  # test names listed in the output (the record keeps all of them)
PLACEHOLDER_RE = re.compile(r"\{(changed|changed_dirs|affected_tests|affected_test_dirs)(?::([\w.,]+))?\}")
AFFECTED_RE = re.compile(r"\{affected_test")
MAX_INLINE_TESTS = 60  # above this {affected_tests} becomes the tests' directories (short command line)
LOG_NAME = "gate-log.jsonl"
TAIL_LINES = 40       # output shown when the command fails: the failures are what the next step reads
TAIL_LINES_PASS = 8   # command passed: the summary of the runner is enough - the rest would only fill the context
RUNNERS = ("pytest", "jest", "vitest", "go", "dotnet", "cargo", "unknown")

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
# jest: "Tests:       1 failed, 2 skipped, 5 passed, 8 total" | vitest: "      Tests  1 failed | 5 passed (6)"
JS_SUMMARY_RE = re.compile(r"^\s*Tests(:|\s{2,})\s*(.+)$")
JS_TOKEN_RE = re.compile(r"(\d+)\s+(passed|failed|skipped|todo|total|pending)\b")
JS_PAREN_TOTAL_RE = re.compile(r"\((\d+)\)\s*$")
# pytest: "===== 3 passed, 1 skipped, 2 errors in 0.12s =====" / "collected 5 items" / "no tests ran"
PY_TOKEN_RE = re.compile(r"\b(\d+)\s+(passed|failed|skipped|errors?)\b")
PY_COLLECTED_RE = re.compile(r"\bcollected\s+(\d+)\s+items?\b")
PY_NO_TESTS_RE = re.compile(r"\bno tests ran\b")
# go test -v: "--- PASS: TestX (0.00s)" (subtests come indented) | without -v: "ok  \tpkg\t0.01s" / "PASS"
GO_RESULT_RE = re.compile(r"^\s*--- (PASS|FAIL|SKIP): ", re.MULTILINE)
GO_PKG_RE = re.compile(r"^(ok|FAIL|\?)\s+\S+\s+(\[no test files\]|[\d.]+s|\(cached\))", re.MULTILINE)
GO_JSON_RE = re.compile(r'^\s*\{"Time":.*"Action":\s*"', re.MULTILINE)
# dotnet test (vstest): "Passed!  - Failed:     0, Passed:    42, Skipped:     0, Total:    42, Duration: ..."
DOTNET_LINE_RE = re.compile(r"Failed:\s*(\d+),\s*Passed:\s*(\d+),\s*Skipped:\s*(\d+),\s*Total:\s*(\d+)")
# dotnet test (old format, one field per line): "Total tests: 42" / "Passed: 42" / "Failed: 0" / "Skipped: 0"
DOTNET_TOTAL_RE = re.compile(r"^\s*Total tests:\s*(\d+)", re.MULTILINE)
DOTNET_FIELD_RE = re.compile(r"^\s*(Passed|Failed|Skipped):\s*(\d+)\s*$", re.MULTILINE)
# dotnet test (Microsoft.Testing.Platform): "Test summary: total: 42, failed: 0, succeeded: 42, skipped: 0, ..."
DOTNET_MTP_RE = re.compile(r"total:\s*(\d+),\s*failed:\s*(\d+),\s*succeeded:\s*(\d+),\s*skipped:\s*(\d+)")
# cargo test: "test result: ok. 42 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.5s"
CARGO_RE = re.compile(r"test result: \w+\.\s*(\d+) passed;\s*(\d+) failed;\s*(\d+) ignored")


# --------------------------------------------------------------------------- tasks.md

def _clean_cell(cell):
    cell = cell.strip().replace("\\|", "|")
    if len(cell) >= 2 and cell[0] == "`" and cell[-1] == "`":
        cell = cell[1:-1]
    return cell.strip()


def _split_row(row):
    body = row.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [_clean_cell(c) for c in CELL_SPLIT_RE.split(body)]


def parse_gate_table(lines):
    """Table '## Gate Check Commands' -> {level (lowercase): command}. None when the section does not exist."""
    sl = section_slice(lines, "Gate Check Commands")
    if sl is None:
        return None
    rows = [ln for ln in lines[sl[0]:sl[1]] if ln.strip().startswith("|")]
    if not rows:
        return {}
    header = [c.lower() for c in _split_row(rows[0])]
    cmd_idx = next((i for i, h in enumerate(header) if "command" in h or "comando" in h), 2)
    lvl_idx = next((i for i, h in enumerate(header) if "level" in h or "nível" in h or "nivel" in h), 0)
    table = {}
    for row in rows[1:]:
        if re.match(r"^\|[\s:|-]+\|$", row.strip().replace(" ", "")):
            continue  # separator row
        cells = _split_row(row)
        if len(cells) <= max(cmd_idx, lvl_idx):
            continue
        level = cells[lvl_idx].strip("*_ ").lower()
        if level and level not in table:
            table[level] = cells[cmd_idx]
    return table


def gate_command(tasks_path, level):
    """(command, effective level) of the level in tasks.md. Raises ValueError with the usage message when there is none.

    Without the Check row (tasks.md older than the level), the gate falls back to Build - and is recorded as build."""
    with open(tasks_path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    table = parse_gate_table(lines)
    if table is None:
        raise ValueError(f"section '## Gate Check Commands' missing in {tasks_path}")
    level = level.lower()
    command = table.get(level, "")
    if not command and level == "red":
        command = table.get("sensor", "")  # the runner only on {tests}: the same command the sensor uses
    if not command and level == "check" and table.get("build"):
        level, command = "build", table["build"]
    if level == "merged":
        command = table.get("build", "")  # the Build, on the merge of HEAD with the base
    if not command:
        hint = " - add the Sensor row (command with {tests}) or run the runner directly on the test" if level in TESTS_ARG_LEVELS else ""
        raise ValueError(f"Gate Check Commands has no row for level {level.capitalize()} in {tasks_path} "
                         f"(levels found: {', '.join(sorted(table)) or 'none'}){hint}")
    if command.strip().startswith("[") and command.strip().endswith("]"):
        raise ValueError(f"Gate Check Commands: level {level.capitalize()} is still a placeholder ({command}) - fill in the tasks.md")
    return command, level


def tdd_cycle(lines):
    """True when the tasks.md header declares the red -> green cycle ('**Cycle**: tdd' / '**Ciclo**: tdd')."""
    for label in CYCLE_LABELS:
        value = header_field(lines, label)
        if value is not None:
            return value.strip().strip("*`").lower().startswith("tdd")
    return False


def task_has_tests(lines, task):
    """Does the task's `Tests` field ask for tests? None when the task is not in the tasks.md."""
    t = parse_tasks(lines).get((task or "").upper())
    if t is None:
        return None
    tests = (t.get("tests") or "").strip().strip("*`[").lower()
    return bool(tests) and not tests.startswith(("none", "nenhum", "n/a"))


def red_seen(records, task):
    """Record of a Red run of the task whose tests failed (result PASS). None when there is none."""
    task = (task or "").upper()
    for r in reversed(records):
        if r.get("level") == "red" and str(r.get("task") or "").upper() == task and r.get("result") == "PASS":
            return r
    return None


# --------------------------------------------------------------------------- git: tree and changed files

def _git(root, *args, text=True):
    try:
        p = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "replace") if text else p.stdout


def tree_state(root):
    """(short HEAD, fingerprint of the tree) - the tree is HEAD plus the local changes (diff and untracked
    files). (None, None) outside a git repository or with no commit."""
    head = _git(root, "rev-parse", "HEAD")
    diff = _git(root, "diff", "HEAD", "--binary", text=False)
    others = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    top = _git(root, "rev-parse", "--show-toplevel")
    if not head or diff is None or others is None or not top:
        return None, None
    h = hashlib.sha1(head.strip().encode() + b"\0" + diff)
    top = top.strip()
    for path in sorted(x for x in others.split("\0") if x):
        h.update(b"\0" + path.encode("utf-8", "replace") + b"\0")
        try:
            with open(os.path.join(top, path), "rb") as f:
                h.update(hashlib.sha1(f.read()).digest())
        except OSError:
            h.update(b"?")
    return head.strip()[:12], h.hexdigest()[:20]


def changed_files(root):
    """Files changed and not yet committed, relative to `root` (with a clean tree: the ones of the last commit)."""
    top = check_eol.toplevel(root)
    if not top:
        return []
    paths = check_eol.changed_paths(top)
    if not paths:
        out = _git(top, "diff", "--name-only", "--diff-filter=ACMR", "-z", "HEAD~1", "HEAD") or ""
        paths = [x for x in out.split("\0") if x and os.path.isfile(os.path.join(top, x))]
    rel = []
    # git answers with the long form of the path and `root` may come in another form of the same folder (the short 8.3
    # name of a temporary folder on Windows, a link): resolve both, or every file would look outside `root`
    top, base = os.path.realpath(top), os.path.realpath(root)
    for path in paths:
        try:
            r = os.path.relpath(os.path.join(top, path), base).replace("\\", "/")
        except ValueError:  # another drive: not under `root`
            continue
        if not r.startswith(".."):
            rel.append(r)
    return sorted(set(rel))


def _quote(path):
    return f'"{path}"' if re.search(r"\s", path) else path


def affected_tests(root, files, store=None):
    """Tests reached by the changed files, through the code graph (code_graph.py). Without a graph (language outside
    the index, error), falls back to the tests that are among the changed files themselves. Returns (tests, warning)."""
    try:
        import code_graph
        tests, why = code_graph.affected_tests(root, files, store)
    except Exception as e:  # the gate never fails because of the graph
        tests, why = None, f"{type(e).__name__}: {e}"
    if tests is None:
        try:
            import code_graph
            tests = [f for f in files if code_graph.is_test(f)]
        except Exception:
            tests = []
        return tests, f"code graph unavailable ({why}) - using only the tests among the changed files"
    return tests, None


def expand_placeholders(command, files, tests=None):
    """Replaces {changed[:ext,...]} and {changed_dirs[:ext,...]} with the changed files, and {affected_tests[:ext,...]} and
    {affected_test_dirs[:ext,...]} with the tests the code graph reaches from them (`tests`). With more than
    MAX_INLINE_TESTS tests, {affected_tests} becomes their directories. A segment between `&&` whose placeholder ends up
    empty is skipped. Returns (command, had a placeholder)."""
    if not PLACEHOLDER_RE.search(command):
        return command, False

    def value(m):
        exts = {e.strip().lstrip(".").lower() for e in (m.group(2) or "").split(",") if e.strip()}
        affected = m.group(1).startswith("affected")
        sel = [f for f in ((tests or []) if affected else files) if not exts or os.path.splitext(f)[1].lstrip(".").lower() in exts]
        if m.group(1) in ("changed_dirs", "affected_test_dirs") or (m.group(1) == "affected_tests" and len(sel) > MAX_INLINE_TESTS):
            sel = sorted({"./" + os.path.dirname(f) if os.path.dirname(f) else "." for f in sel})
        return " ".join(_quote(f) for f in sel)

    parts = []
    for part in command.split(PARALLEL_SEP):
        kept = []
        for seg in part.split("&&"):
            if any(not value(m) for m in PLACEHOLDER_RE.finditer(seg)):
                continue
            kept.append(PLACEHOLDER_RE.sub(value, seg).strip())
        if kept:
            parts.append(" && ".join(kept))
    return PARALLEL_SEP.join(parts), True


# --------------------------------------------------------------------------- test count

def _result(runner, total=None, passed=None, failed=None, skipped=None):
    return {"runner": runner, "total": total, "passed": passed, "failed": failed, "skipped": skipped}


def _parse_js(text):
    """jest ('Tests:' with commas) and vitest ('Tests' with bars and the total in parentheses)."""
    for ln in text.splitlines():
        m = JS_SUMMARY_RE.match(ln)
        if not m:
            continue
        rest = m.group(2)
        counts = {}
        for n, kind in JS_TOKEN_RE.findall(rest):
            counts[kind] = counts.get(kind, 0) + int(n)
        if not counts:
            continue
        runner = "jest" if m.group(1) == ":" else "vitest"
        total = counts.get("total")
        if total is None:
            pm = JS_PAREN_TOTAL_RE.search(rest)
            total = int(pm.group(1)) if pm else sum(counts.values())
        skipped = counts.get("skipped", 0) + counts.get("todo", 0) + counts.get("pending", 0)
        return _result(runner, total, counts.get("passed", 0), counts.get("failed", 0), skipped)
    return None


def _parse_cargo(text):
    hits = CARGO_RE.findall(text)
    if not hits:
        return None
    passed = sum(int(p) for p, _, _ in hits)
    failed = sum(int(f) for _, f, _ in hits)
    ignored = sum(int(i) for _, _, i in hits)
    return _result("cargo", passed + failed + ignored, passed, failed, ignored)


def _parse_dotnet(text):
    hits = DOTNET_LINE_RE.findall(text)
    if hits:
        failed = sum(int(h[0]) for h in hits)
        passed = sum(int(h[1]) for h in hits)
        skipped = sum(int(h[2]) for h in hits)
        total = sum(int(h[3]) for h in hits)
        return _result("dotnet", total, passed, failed, skipped)
    hits = DOTNET_MTP_RE.findall(text)
    if hits:
        total = sum(int(h[0]) for h in hits)
        failed = sum(int(h[1]) for h in hits)
        passed = sum(int(h[2]) for h in hits)
        skipped = sum(int(h[3]) for h in hits)
        return _result("dotnet", total, passed, failed, skipped)
    totals = DOTNET_TOTAL_RE.findall(text)
    if totals:
        fields = {"Passed": 0, "Failed": 0, "Skipped": 0}
        for name, n in DOTNET_FIELD_RE.findall(text):
            fields[name] += int(n)
        return _result("dotnet", sum(int(t) for t in totals), fields["Passed"], fields["Failed"], fields["Skipped"])
    return None


def _parse_go(text):
    if GO_JSON_RE.search(text):
        return _result("go")  # output of `go test -json`: count ignored
    results = GO_RESULT_RE.findall(text)
    if results:
        passed = results.count("PASS")
        failed = results.count("FAIL")
        skipped = results.count("SKIP")
        return _result("go", passed + failed + skipped, passed, failed, skipped)
    if GO_PKG_RE.search(text):
        return _result("go")  # without -v there are no per-test lines
    return None


def _parse_pytest(text):
    counts = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0}
    found = False
    for n, kind in PY_TOKEN_RE.findall(text):
        found = True
        counts["errors" if kind.startswith("error") else kind] += int(n)
    if found:
        total = counts["passed"] + counts["failed"] + counts["skipped"] + counts["errors"]
        return _result("pytest", total, counts["passed"], counts["failed"] + counts["errors"], counts["skipped"])
    m = PY_COLLECTED_RE.search(text)
    if m:
        return _result("pytest", int(m.group(1)))
    if PY_NO_TESTS_RE.search(text):
        return _result("pytest", 0, 0, 0, 0)
    return None


def parse_tests(output):
    """Test count from the command output: {'runner', 'total', 'passed', 'failed', 'skipped'}.

    Detects the runner from the output (not from the command). Counts are None when not
    recognized; runner 'unknown' when no format matches.
    """
    text = ANSI_RE.sub("", output or "")
    for parser in (_parse_js, _parse_cargo, _parse_dotnet, _parse_go, _parse_pytest):
        r = parser(text)
        if r:
            return r
    return _result("unknown")


# --------------------------------------------------------------------------- gate-log

def read_log(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def append_log(path, record):
    """Appends the record to the gate-log (which is not versioned: it is an append-only log), with the execution N in effect."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        _, ex = jp.current_execution()
        n = jp.execution_number(os.path.dirname(path), ex, create=False)
        if n is not None:
            record.setdefault("execucao", n)
    except Exception:  # noqa: BLE001 - the execution number is informative
        pass
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def previous_max(records, level):
    """Highest tests_total recorded for the level, starting from the last allow_decrease (which resets the baseline)."""
    best = None
    for r in records:
        if r.get("level") != level or r.get("tests_total") is None or r.get("scoped"):
            continue
        if r.get("allow_decrease"):
            best = r["tests_total"]
        else:
            best = r["tests_total"] if best is None else max(best, r["tests_total"])
    return best


def previous_min_skipped(records, level):
    """Lowest tests_skipped recorded for the level among the runs whose command passed, starting from the last
    allow_decrease (same baseline as previous_max). A run that failed does not count: a collection error
    reports no skipped test at all."""
    best = None
    for r in records:
        if (r.get("level") != level or r.get("tests_skipped") is None or r.get("tests_total") is None
                or r.get("scoped") or r.get("exit") != 0):
            continue
        if r.get("allow_decrease"):
            best = r["tests_skipped"]
        else:
            best = r["tests_skipped"] if best is None else min(best, r["tests_skipped"])
    return best


def check_names(root, base_ref, records):
    """Tests of the base of the branch that are gone or skipped now and were not accepted in a previous run.

    {"base", "base_ref", "gone", "skipped", "uncovered", "reason"}; `base` None = not compared."""
    try:
        import tests_inventory
        inv = tests_inventory.compare(root, base_ref)
    except Exception as e:  # noqa: BLE001 - the comparison never brings the gate down
        return {"base": None, "base_ref": base_ref, "gone": [], "skipped": [], "uncovered": [], "reason": f"comparison failed ({e})"}
    ack = set()
    for r in records:
        ack.update(r.get("tests_ack") or [])
    inv["gone"] = [x for x in inv["gone"] if x not in ack]
    inv["skipped"] = [x for x in inv["skipped"] if x not in ack]
    return inv


def report_names(names, allow):
    """Prints what the name rule found; True when it fails the gate."""
    if not names:
        return False
    if not names["base"]:
        print(f"  WARN  test names not compared with the base of the branch: {names['reason']}")
        return False
    if names["uncovered"]:
        print(f"  WARN  {len(names['uncovered'])} changed test file(s) in a language the name rule does not read "
              f"(e.g. {names['uncovered'][0]})")
    items = [("GONE", x) for x in names["gone"]] + [("SKIP", x) for x in names["skipped"]]
    if not items:
        return False
    where = f"{names['base']}, {names['base_ref']}"
    if allow:
        print(f"  WARN  {len(items)} test(s) of the base ({where}) gone or skipped - allowed: {allow}")
    else:
        print(f"  ERROR {len(items)} test(s) that existed at the base ({where}) are gone or skipped:")
    for kind, item in items[:MAX_NAMES_SHOWN]:
        print(f"    {kind}  {item}")
    if len(items) > MAX_NAMES_SHOWN:
        print(f"    ... and {len(items) - MAX_NAMES_SHOWN} more (all of them in the record)")
    if not allow:
        print('    restore them, or use --allow-decrease "<reason>" if the task really asks for the change')
    return not allow


def _fmt(n):
    return "n/d" if n is None else str(n)


# --------------------------------------------------------------------------- cache per tree

def cached_pass(records, level, command, tree):
    """Record of a gate that ALREADY passed on this same tree and covers the request: the same level with the same
    command, or a Build (build + lint + full suite) for the levels below it. None when there is none."""
    if not tree or level in TESTS_ARG_LEVELS:
        return None
    for r in reversed(records):
        if r.get("tree") != tree or r.get("exit") != 0 or r.get("result") != "PASS" or r.get("cached"):
            continue
        if (r.get("level") == level and r.get("command") == command) or (r.get("level") == "build" and level != "build"):
            return r
    return None


# --------------------------------------------------------------------------- execution

def resolve_timeout(arg, level):
    """Limit in seconds: --timeout, else JARVIS_GATE_TIMEOUT, else the level's default. None = no limit."""
    value = arg
    if value is None:
        try:
            value = float(os.environ[ENV_TIMEOUT])
        except (KeyError, ValueError):
            value = DEFAULT_TIMEOUT.get(level)
    return value if value and value > 0 else None


def _spawn(command, cwd):
    kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    return subprocess.Popen(command, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", **kwargs)


def _kill_tree(proc):
    """Kills the process and its children (only the shell would die, and the runner would stay alive holding the output)."""
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=30)
        else:
            import signal
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        try:
            proc.kill()
        except OSError:
            pass


def run(command, cwd, timeout=None):
    """Runs the command (parts separated by ` +++ ` in parallel). Returns (exit, output, duration, exceeded the limit).

    In parallel, the first part that fails brings down the others; on timeout, all are killed and the exit is 124."""
    parts = [c.strip() for c in command.split(PARALLEL_SEP) if c.strip()]
    started = time.monotonic()
    procs = [_spawn(c, cwd) for c in parts]
    results = [None] * len(parts)

    def collect(i):
        out, err = procs[i].communicate()
        out = out or ""
        if err:
            out += ("\n" if out and not out.endswith("\n") else "") + err
        results[i] = (procs[i].returncode, out)

    threads = [threading.Thread(target=collect, args=(i,), daemon=True) for i in range(len(parts))]
    for t in threads:
        t.start()
    timed_out, killed = False, set()
    while any(t.is_alive() for t in threads):
        time.sleep(0.03)
        if timeout and not timed_out and time.monotonic() - started > timeout:
            timed_out = True
            for proc in procs:
                _kill_tree(proc)
        if not timed_out and any(r is not None and r[0] != 0 for i, r in enumerate(results) if i not in killed):
            for i, proc in enumerate(procs):
                if results[i] is None and i not in killed:
                    killed.add(i)
                    _kill_tree(proc)
    for t in threads:
        t.join(5)
    duration = time.monotonic() - started
    results = [r if r is not None else (1, "") for r in results]
    if timed_out:
        code = TIMEOUT_EXIT
    else:
        code = next((r[0] for i, r in enumerate(results) if r[0] != 0 and i not in killed), 0)
    if len(parts) == 1:
        return code, results[0][1], duration, timed_out
    order = sorted(range(len(parts)), key=lambda i: (i not in killed, results[i][0] != 0))  # the one that failed goes last
    chunks = []
    for i in order:
        state = "interrupted" if i in killed else f"exit {results[i][0]}"
        # no command text in the header: the test counter would read a "2 passed" written in it
        chunks.append(f"=== [{i + 1}/{len(parts)}] ({state}) ===\n{results[i][1].rstrip()}")
    return code, "\n".join(chunks) + "\n", duration, timed_out


def _final(level, code, tests, result, log_path, extra=""):
    print(f"run_gate: level={level} exit={_fmt(code)} tests={_fmt(tests['total'])} passed={_fmt(tests['passed'])} "
          f"failed={_fmt(tests['failed'])} runner={tests['runner']} result={result} log={log_path}{extra}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="run_gate.py", description="Runs the gate (Check/Quick/Full/Build/Sensor/Red) of a feature and records the result in gate-log.jsonl.")
    p.add_argument("target", help="task ID (Plan/<ID_Task>/tasks.md) or path to the tasks.md / feature directory")
    p.add_argument("--level", required=True, type=str.lower, choices=LEVELS, help="level of the Gate Check Commands table")
    p.add_argument("--task", default=None, help="task the gate refers to (e.g. T3); it only goes to the record")
    p.add_argument("--stage", default=None, type=str.lower, choices=STAGES, help="stage that ran the gate; it only goes to the record")
    p.add_argument("--tests", default=None, metavar="FILES", help="test files/filter of the mutation (sensor level) or the new tests of the task (red level); becomes {tests}")
    p.add_argument("--no-red", default=None, metavar="REASON",
                   help="reason why the task has no red run (refactoring, behavior that already existed); it lets the green gate run")
    p.add_argument("--allow-decrease", default=None, metavar="REASON",
                   help="reason why the test count may drop, the skipped tests may rise or a test of the base may be gone or skipped in this run")
    p.add_argument("--base-ref", default=None, metavar="REF", help="ref the test names are compared with (default: the remote's default branch)")
    p.add_argument("--timeout", default=None, type=float, metavar="S", help="limit in seconds (0 = no limit; default per level)")
    p.add_argument("--no-cache", action="store_true", help="runs even with a PASS recorded for the same tree")
    p.add_argument("--no-eol", action="store_true", help="does not check or normalize the line ending of the changed files")
    p.add_argument("--dry-run", action="store_true", help="shows the resolved command; does not run or write")
    jp.add_arguments(p)
    args = p.parse_args(argv)

    plan_dir = None if os.path.exists(args.target) else jp.from_args(args, "run_gate").plan
    tasks_path = resolve_tasks(args.target, plan_dir)
    if not tasks_path:
        print(f"run_gate: could not locate the tasks.md of '{args.target}' (expected at {os.path.join(plan_dir or '<Plan>', args.target, 'tasks.md')}). "
              "Generate the tasks.md before the Execute and check JARVIS_ARTIFACTS_DIR / --project / --company.", file=sys.stderr)
        return 2
    tasks_path = os.path.abspath(tasks_path)
    feature_dir = os.path.dirname(tasks_path)
    feature = os.path.basename(feature_dir) if os.path.exists(args.target) else args.target
    log_path = os.path.join(feature_dir, LOG_NAME)

    try:
        template, level = gate_command(tasks_path, args.level)
    except ValueError as e:
        print(f"run_gate: {e}", file=sys.stderr)
        return 2
    if level != args.level:
        print(f"run_gate: tasks.md has no {args.level.capitalize()} row - using level {level}")
    sensor = level == "sensor"
    red = level == "red"
    if sensor or red:
        if "{tests}" in template and not args.tests:
            print(f'run_gate: the {level} level needs --tests "<files or filter>" (the command uses {{tests}})', file=sys.stderr)
            return 2
        template = template.replace("{tests}", args.tests or "")
    stage = args.stage or ("verifier" if sensor else "execute" if args.task else None)

    # Test first: the green gate of a task with tests demands the red run recorded before it (tasks.md with Cycle: tdd).
    no_red = None
    if args.task and level in RED_DEMANDED_LEVELS and not args.dry_run:
        with open(tasks_path, "r", encoding="utf-8") as f:
            task_lines = f.read().splitlines()
        if tdd_cycle(task_lines) and task_has_tests(task_lines, args.task) and not red_seen(read_log(log_path), args.task):
            if not args.no_red:
                print(f"  ERROR {args.task.upper()} has tests and no red run recorded - the tests come first and are seen failing "
                      f'before the implementation: run_gate.py {feature} --level red --task {args.task.upper()} --tests "<new test files>". '
                      'A task that cannot have a red (refactoring, behavior that already existed): --no-red "<reason>"')
                _final(level, None, _result("n/d"), "FAIL", log_path, " (no red)")
                return 1
            no_red = args.no_red
            print(f"  WARN  {args.task.upper()} runs without a red - allowed: {no_red}")

    root = os.path.abspath(args.root)
    none = _result("n/d")
    if not args.dry_run:
        # one feature per working folder: the first gate takes the folder's lock, every gate refreshes it, and a gate of
        # another feature in a folder whose lock is held is refused (worktree.py)
        busy = worktree.guard(root, feature)
        if busy:
            print(f"  ERROR {busy}")
            _final(level, None, none, "FAIL", log_path, " (folder in use)")
            return 2
    merged = level == "merged"
    merged_base = None
    run_root = root
    if merged and not args.dry_run:
        base_ref = args.base_ref or worktree.base_ref_for(root)
        if not base_ref:
            print("run_gate: the merged level needs a base: the repository has no remote (use --base-ref)", file=sys.stderr)
            return 2
        worktree.fetch_base(root, base_ref)
        merged_base = (_git(root, "rev-parse", base_ref) or "").strip() or None
        try:
            cfg = worktree.company_settings(args.company) if getattr(args, "company", None) else {}
        except Exception:  # noqa: BLE001
            cfg = {}
        try:
            run_root = worktree.merged_checkout(root, base_ref, cfg)
        except worktree.WorktreeError as e:
            print(f"  ERROR {e}")
            append_log(log_path, {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "feature": feature,
                                  "level": level, "command": template, "exit": 1, "result": "FAIL", "merged_base": merged_base,
                                  "conflict": e.result == "CONFLICT"})
            _final(level, 1, none, "FAIL", log_path, " (merge)")
            return 1
        print(f"run_gate: Build on HEAD merged with {base_ref} ({(merged_base or '?')[:12]}) in {run_root}")
    try:
        return _run_level(args, level, template, feature, log_path, tasks_path, root, run_root, none, sensor, red, no_red,
                          stage, merged_base)
    finally:
        if run_root != root:
            worktree.drop_checkout(root, run_root)


def _run_level(args, level, template, feature, log_path, tasks_path, root, run_root, none, sensor, red, no_red, stage,
               merged_base):
    merged = merged_base is not None or level == "merged"
    eol_fixed = []
    if not args.no_eol and not sensor and not merged and not args.dry_run:
        eol_fixed, eol_pending = check_eol.scan_and_fix(root)
        if eol_fixed:
            print(f"run_gate: line ending normalized in {len(eol_fixed)} changed file(s):")
            for pr in eol_fixed:
                print(f"  EOL   {check_eol.describe(pr)}")
        if eol_pending:
            for pr in eol_pending:
                print(f"  ERROR {check_eol.describe(pr)} (could not normalize)")
            _final(level, None, none, "FAIL", log_path, " (line ending)")
            return 1

    changed = changed_files(root) if PLACEHOLDER_RE.search(template) else []
    reached = None
    if AFFECTED_RE.search(template):
        try:
            import code_graph
            store = code_graph.store_for(args)
        except Exception:
            store = None
        reached, graph_warn = affected_tests(root, changed, store)
        if graph_warn:
            print(f"  WARN  {graph_warn}")
        print(f"run_gate: {len(reached)} test(s) reached by {len(changed)} changed file(s) (code graph)")
    command, scoped = expand_placeholders(template, changed, reached)
    print(f"run_gate: gate {level} of {feature} (cwd: {root})")
    print(f"  $ {command or '(nothing to run: no changed file in the scope of the command)'}")
    if args.dry_run:
        _final(level, None, none, "n/d", log_path, " (dry-run)")
        return 0

    head, tree = tree_state(root)
    content = git_tree.content_tree(run_root)
    records = read_log(log_path)
    base = {
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "feature": feature,
        "level": level,
        "command": command,
        "task": args.task or None,
        "stage": stage,
        "head": head,
        "tree": tree,
        "content": content,
        "scoped": scoped or None,
        "eol_fixed": len(eol_fixed) or None,
        "allow_decrease": args.allow_decrease or None,
        "no_red": no_red,
        "base_ref": args.base_ref or None,
    }
    if merged:
        base["merged_base"] = merged_base

    hit = None if (args.no_cache or merged) else cached_pass(records, level, command, tree)
    # Name rule: static, so it also applies to a slice and to a run with nothing in scope. A cache hit is the same
    # tree that already went through it.
    names = None if (hit or level in UNCOUNTED_LEVELS) else check_names(root, args.base_ref, records)
    if names and args.base_ref and not names["base"]:
        print(f"run_gate: {names['reason']}", file=sys.stderr)
        return 2
    name_fields = {}
    if names and names["base"]:
        found = names["gone"] + names["skipped"]
        name_fields = {"tests_base": names["base"], "tests_gone": names["gone"] or None,
                       "tests_skipped_new": names["skipped"] or None,
                       "tests_ack": (found or None) if args.allow_decrease else None}

    if hit or not command:
        same = bool(hit) and hit.get("level") == level
        tests = {"runner": (hit or {}).get("runner") or "n/d"}
        for k in ("total", "passed", "failed", "skipped"):
            tests[k] = hit.get(f"tests_{k}") if same else None
        record = dict(base, exit=0, tests_total=tests["total"], tests_passed=tests["passed"], tests_failed=tests["failed"],
                      tests_skipped=tests["skipped"], runner=tests["runner"], duration_s=0.0, result="PASS", **name_fields)
        if hit:
            record.update(cached=True, cached_from=hit.get("ts"))
            print(f"run_gate: tree {tree} already passed the {hit.get('level')} gate at {hit.get('ts')} "
                  f"({hit.get('duration_s')}s) - nothing changed since then, not run again (--no-cache forces it)")
        names_fail = report_names(names, args.allow_decrease)
        if names_fail:
            record["result"] = "FAIL"
        append_log(log_path, record)
        _final(level, 0, tests, record["result"], log_path, " (cache)" if hit else " (no files in scope)")
        return 1 if names_fail else 0

    timeout = resolve_timeout(args.timeout, level)
    code, output, duration, timed_out = run(command, run_root, timeout)
    tail = output.splitlines()[-(TAIL_LINES if code != 0 else TAIL_LINES_PASS):]
    if tail:
        print(f"--- output ({'last line' if len(tail) == 1 else f'last {len(tail)} lines'}) ---")
        for ln in tail:
            print(ln)
        print("--- end of output ---")
    print(f"exit code: {code} (duration: {duration:.1f}s)")

    tests = parse_tests(output)
    if tests["total"] is None:
        print(f"  tests: count not recognized (runner {tests['runner']})")
    else:
        print(f"  tests: total {tests['total']}, passed {_fmt(tests['passed'])}, failed {_fmt(tests['failed'])}, "
              f"skipped {_fmt(tests['skipped'])} (runner {tests['runner']})")

    if red:
        seen = code != 0 and not timed_out
        kind = ("tests" if tests["failed"] else "error") if seen else None
        result = "PASS" if seen else "FAIL"
        append_log(log_path, dict(base, exit=int(code), tests_total=tests["total"], tests_passed=tests["passed"],
                                  tests_failed=tests["failed"], tests_skipped=tests["skipped"], runner=tests["runner"],
                                  duration_s=round(duration, 3), result=result, red=kind, timeout=True if timed_out else None))
        if timed_out:
            print(f"  ERROR the red run exceeded the limit of {timeout:.0f}s and was interrupted - a hung command is not a red")
        elif not seen:
            print("  ERROR the new tests pass without the implementation - they do not prove the task: strengthen them, or, when the "
                  'behavior already existed, record it on the task\'s gate with --no-red "<reason>"')
        elif kind == "tests":
            print(f"  red: {tests['failed']} test(s) failed before the implementation - it counts when each failure is an assertion "
                  "or a symbol the task creates (a syntax, import or fixture error is not a red)")
            if tests["passed"]:
                print(f"  WARN  {tests['passed']} test(s) already pass before the implementation - shallow, or behavior that already existed?")
        else:
            print("  red: the command failed without a failing test in the count (compilation or collection?) - it counts only "
                  "when what is missing is a symbol the task creates; a syntax, import or fixture error is not a red")
        _final(level, code, tests, result, log_path)
        return 0 if seen else 1

    counted = not scoped and level not in UNCOUNTED_LEVELS
    previous = previous_max(records, level) if counted else None
    decreased = tests["total"] is not None and previous is not None and tests["total"] < previous
    fewest_skipped = previous_min_skipped(records, level) if counted else None
    skip_rose = (code == 0 and tests["skipped"] is not None and fewest_skipped is not None
                 and tests["skipped"] > fewest_skipped)
    names_bad = bool(names and names["base"] and (names["gone"] or names["skipped"]))
    fail = code != 0 or ((decreased or skip_rose or names_bad) and not args.allow_decrease)
    result = "n/d" if sensor else ("FAIL" if fail else "PASS")
    record = dict(base, exit=int(code), tests_total=tests["total"], tests_passed=tests["passed"],
                  tests_failed=tests["failed"], tests_skipped=tests["skipped"], runner=tests["runner"],
                  duration_s=round(duration, 3), result=result, timeout=True if timed_out else None, **name_fields)
    append_log(log_path, record)

    report_names(names, args.allow_decrease)
    if skip_rose:
        if args.allow_decrease:
            print(f"  WARN  skipped tests rose ({fewest_skipped} → {tests['skipped']}) - allowed: {args.allow_decrease}")
        else:
            print(f"  ERROR skipped tests rose ({fewest_skipped} → {tests['skipped']}) - a test turned into a skip? "
                  'use --allow-decrease "<reason>" if intentional')
    if decreased:
        if args.allow_decrease:
            print(f"  WARN  test count dropped ({previous} → {tests['total']}) - allowed: {args.allow_decrease}")
        else:
            print(f"  ERROR test count dropped ({previous} → {tests['total']}) - tests deleted/skipped? "
                  'use --allow-decrease "<reason>" if intentional')
    if timed_out:
        print(f"  ERROR the {level} gate exceeded the limit of {timeout:.0f}s and was interrupted - command stuck "
              f"(watch mode? waiting for input?) or limit too short: use --timeout <s> or {ENV_TIMEOUT}")
    elif code != 0 and not sensor:
        print(f"  ERROR the command of the {level} gate exited with code {code}")
    if sensor:
        print("  sensor: exit ≠ 0 only kills the mutant if the output shows an ASSERTION failure in the test that covers the snippet")

    _final(level, code, tests, result, log_path)
    return code if sensor else (1 if fail else 0)


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("run_gate", main))
