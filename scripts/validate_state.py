#!/usr/bin/env python3
"""
validate_state.py - deterministic completion gate of a feature (validates validation.md).

The strongest invariant of the skill is "the Verifier is always on, it never has to
be requested; Execute is not done until validation.md reports PASS". That is prose
the model has to remember. This script turns it into a verifiable pass/fail that the
closing step runs automatically, so that declaring a feature done without a real
Verifier report fails loudly instead of going unnoticed.

Structural names are cited here in English; the report may use either form (English or
Portuguese: '**Verdict**' / '**Veredito**', '**Diff range**' / '**Intervalo do diff**'...).

What it checks (heuristic markdown inspection, not a full parser):
  ERROR  - tasks.md missing (the Tasks phase is mandatory in every scope)
  ERROR  - tasks.md still has an unchecked '- [ ]' box (task not done)
  ERROR  - validation.md missing
  ERROR  - canonical line '**Verdict**: PASS|FAIL' missing or still a placeholder
  ERROR  - verdict FAIL (route the gaps to fix tasks)
  ERROR  - verdict PASS but the report contains ❌ / GAP (inconsistent report)
  ERROR  - verdict PASS with no mutation recorded in the Discrimination Sensor,
           or with a surviving mutant
  ERROR  - verdict PASS with failures in the Gate Check ('N failed' with N > 0)
  ERROR  - verdict PASS without real file:line evidence (the template example and
           addresses like 127.0.0.1:8765 do not count)
  ERROR  - evidence cites a file that does not exist in the repository (--root)
  ERROR  - file:line evidence (table rows outside the Discrimination Sensor) cites a
           line that does not exist, or no line in N-2..N+2 contains an assertion (expect,
           assert, Assert, require., should, toBe, Equal, toEqual, .Is(, Should() nor the
           start of the expression cited after the ' - ' (e.g. `tests/x.spec.ts:42` - `expect(a).toBe(b)`)
  ERROR  - '**Diff range**' missing/placeholder, or it does not end at the current HEAD
           (an old PASS is not valid after new commits)
  ERROR  - task '### T<N>:' of tasks.md without '**Hash**', or with a hash that is not a commit
           of the diff range (git log <range>) - every finished task has its commit
  ERROR  - gate-log.jsonl (written by run_gate.py in Plan/<ID_Task>/): the last record
           has exit != 0, or its tests_total dropped against the highest previous tests_total
           of the same level without allow_decrease ('test count dropped (M → N)'), or its
           tests_skipped rose against the lowest previous one ('skipped tests rose (M → N)'), or it
           lists tests of the base of the branch that are gone or skipped (tests_gone /
           tests_skipped_new) without allow_decrease
  ERROR  - no gate of the closing level (build; quick profile: quick, full or build) passed on the code of
           HEAD: the `content` of gate-log.jsonl (the git tree the command ran on) is compared with the
           tree of HEAD - the commit that is published must be the one that was built and tested (a log
           whose records carry no `content`, written by an older run_gate.py, only warns)
  ERROR  - tasks.md with '**Cycle**: tdd' and a task whose `Tests` is not `none` without a red run in
           gate-log.jsonl (level red, result PASS: the tests failed before the implementation) and
           without a gate recorded with --no-red "<reason>"
  ERROR  - dirty repository tree (git status --porcelain not empty): sensor mutation not
           reverted or artifact written inside the repository (--allow-dirty -> WARN)
  ERROR  - nothing was checked (Plan/ directory empty or missing)
  WARN   - commit of the range that no task records in '**Hash**' (the fix commits of the
           Validation stage count as recorded by the '## Fixes' table of final-validation.md)
  WARN   - commit message of the range that cites a task or the spec (check_commit.spec_refs)
  WARN   - diff range not resolved: task <-> commit cross-check skipped
  WARN   - gate-log.jsonl missing/empty (gates not recorded by run_gate.py), with an
           unreadable line, or with the last record of a level other than 'build'
  WARN   - tasks.md without '**Cycle**: tdd' in the header (older than the red -> green cycle): the red
           run of each task is not required
  WARN   - validation.md has a signal (⚠️, 'Spec precision gap', SPEC_DEVIATION, 'Survived',
           ❌, GAP) but <artifacts>/lessons.json does not exist or has no lesson whose
           `features` field mentions the feature (run lessons.py add)
  WARN   - --root is not a git repository (evidence, tree and commits not checked)

Profile of the feature. The tasks.md header may declare '**Profile**: quick' ('**Perfil**: compacto'
in a Portuguese artifact): the compact flow (Specify -> Tasks -> Execute -> Validation, run by the
`/jarvis quick` lane of the jarvis skill), which has no Verifier. In that profile validation.md is
not required (when it exists, it is checked as usual); the completion is proven by the task <-> commit
cross-check over the range `<hash of the first task>^..HEAD`, the gate log (last real gate green, at
any level above `check`) and the clean tree. `--profile quick|full` overrides the header.

Works on the markdown artifacts in <JARVIS_ARTIFACTS_DIR>/<Project>/Plan/ (the project's
<artifacts> - where lessons.json and lessons.md live - is the parent of Plan/) and, for
the git checks (HEAD, clean tree, content of the evidence files, commits per task), on
the repository in --root, with the tree already committed. No dependencies. Meant to be
invoked by the skill as the closing gate of Execute - it is not a manual step.

Usage:
  python3 <jarvis-root>/scripts/validate_state.py [feature] [--root DIR] [--project NAME] [--base DIR]
                                                [--allow-dirty] [--profile full|quick]

  --allow-dirty  Downgrades the dirty tree from ERROR to WARN (occasional use; the normal
                 gate runs with everything committed).
  --profile      Overrides the profile of the tasks.md header (default: the header, else full).

  python3 <jarvis-root>/scripts/validate_state.py --reuse-digest <previous validation.md>

  --reuse-digest Prints only what a re-verification reuses from a previous report - the header
                 (verdict, diff range, verification), the acceptance criteria table, the sensor,
                 the edge cases, the gate numbers and the fix plans - and exits 0. Task completion,
                 UAT, code quality, traceability and summary are re-derived in every run and are
                 left out. Same lines as the report (English or Portuguese structure), no rewriting.

Exit codes: 0 ok, 1 the feature has no real PASS report (or nothing was
            checked), 2 usage error.
"""

import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jarvis_paths as jp  # noqa: E402
import artifact_labels as al  # noqa: E402
import check_commit  # noqa: E402
import git_tree as gt  # noqa: E402
import validate_tasks  # noqa: E402

# Forces UTF-8 output (the Windows console defaults to cp1252 and corrupts accents).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# A file:line citation: a path whose extension starts with a letter, followed by :<line>.
# The alphabetic extension is required so that addresses (127.0.0.1:8765) are not taken as evidence.
EVIDENCE_RE = re.compile(r"(?P<path>[\w][\w./\\-]*\.[A-Za-z][A-Za-z0-9]{0,7}):(?P<line>\d+)")
# Evidence that is the template example, not a real citation.
TEMPLATE_EVIDENCE_RE = re.compile(r"^(path/to/|caminho/do/|src/service\.ts$|src/handler\.ts$)")
# Assertion expression cited right after 'file:line' in the same table row:
# '`tests/x.spec.ts:42` - `expect(a).toBe(b)`' (in backticks) or 'tests/x.py:12 - assert a == b' (text up to the '|').
EVIDENCE_EXPR_RE = re.compile(r"^`?\s*-\s*(?:`(?P<code>[^`]+)`|(?P<plain>[^|`]+))")
# An assertion token in a test line (several stacks: jest/vitest, pytest, go, .NET, cypress...).
ASSERT_TOKEN_RE = re.compile(r"expect|assert|Assert|require\.|should|toBe|Equal|toEqual|\.Is\(|Should\(")
VERDICT_RE = re.compile(r"^\s*\*\*Veredito\*\*\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
RANGE_HEADER_RE = re.compile(r"^\s*\*\*Intervalo do diff\*\*\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
FAILED_COUNT_RE = re.compile(r"(\d+)\s+(?:falh(?:aram|ou)|failed\b)", re.IGNORECASE)
SURVIVED_RE = re.compile(r"sobreviveu|survived", re.IGNORECASE)
KILLED_RE = re.compile(r"\bmorto\b|\bkilled\b", re.IGNORECASE)
PLACEHOLDER_VALUE_RE = re.compile(r"^\[.*\]$")
# Signal in validation.md that requires a recorded lesson (references/lessons.md).
LESSON_SIGNAL_RE = re.compile(r"⚠|Lacuna de precisão|Spec[ -]precision gap|SPEC_DEVIATION|Sobreviveu|Survived|❌|\bGAP\b")
GATE_LOG_FILE = "gate-log.jsonl"   # written by run_gate.py in Plan/<ID_Task>/
NOT_A_GATE = ("sensor", "red", "merged")  # runs recorded in the gate-log that do not close a feature: the command is
#                                          expected to fail (sensor, red), or it ran on the merge with the base (merged)
LESSONS_FILE = "lessons.json"      # written by lessons.py in <artifacts>/ (parent of Plan/)
# Structural names cited in the messages, in both forms (English / Portuguese).
VERDICT_NAME = al.both("Veredito", "validation")
RANGE_NAME = al.both("Intervalo do diff", "validation")
FIXES_NAME = al.both("Correções", "final-validation")
PROFILE_NAME = al.both("Perfil", "tasks")
PROFILES = ("full", "quick")
# Values of the '**Profile**' header that mean the compact flow (English and Portuguese artifacts).
QUICK_PROFILE_VALUES = {"quick", "compact", "compacto"}


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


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


def _is_git_repo(root):
    return _git(root, "rev-parse", "--show-toplevel") is not None


def _feature_dirs(base):
    if not base or not os.path.isdir(base):
        return []
    return [d for d in sorted(os.listdir(base)) if os.path.isdir(os.path.join(base, d))]


def _verdict(text):
    """Returns ('pass'|'fail'|'unfilled'|None, line) of the canonical '**Veredito**:' line."""
    m = VERDICT_RE.search(text)
    if not m:
        return None, None
    value = m.group(1).strip()
    has_pass = re.search(r"\bPASS\b", value) is not None
    has_fail = re.search(r"\bFAIL\b", value) is not None
    if PLACEHOLDER_VALUE_RE.match(value) or (has_pass and has_fail):
        return "unfilled", value
    if has_pass:
        return "pass", value
    if has_fail:
        return "fail", value
    return "unfilled", value


def _section(text, title):
    """Body of a '## title' section (up to the next level 1-2 heading), or ''."""
    m = re.search(rf"^#{{1,3}}\s+{re.escape(title)}\b.*$", text, re.IGNORECASE | re.MULTILINE)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = re.search(r"^#{1,2}\s+\S", rest, re.MULTILINE)
    return rest[: nxt.start()] if nxt else rest


def _evidence_paths(text):
    """Real file:line citations (the template example excluded)."""
    paths = []
    for m in EVIDENCE_RE.finditer(text):
        p = m.group("path").replace("\\", "/")
        if TEMPLATE_EVIDENCE_RE.match(p) or "[" in p:
            continue
        paths.append(p)
    return paths


def _evidence_cites(text):
    """file:line citations of the evidence tables: [(path, line, expression)].

    Only table rows ('|') outside the Discrimination Sensor section - the sensor's File:line
    points to the mutated line of the code, not to an assertion. The expression is what comes
    after the ' - ' in the same cell (in backticks, or text up to the next '|'), or ''.
    """
    sensor = _section(text, "Discrimination Sensor") or _section(text, "Sensor")
    hay = text.replace(sensor, "") if sensor else text
    cites = []
    for ln in hay.splitlines():
        if not ln.strip().startswith("|"):
            continue
        for m in EVIDENCE_RE.finditer(ln):
            p = m.group("path").replace("\\", "/")
            if TEMPLATE_EVIDENCE_RE.match(p) or "[" in p:
                continue
            em = EVIDENCE_EXPR_RE.match(ln[m.end():])
            expr = ((em.group("code") or em.group("plain") or "") if em else "").strip()
            cites.append((p, int(m.group("line")), expr))
    return cites


def _check_evidence_content(cites, top, errors, name):
    """The cited line exists and there is an assertion (or the cited expression) in N-2..N+2."""
    seen = set()
    found = []
    for path, line, expr in cites:
        if (path, line) in seen:
            continue
        seen.add((path, line))
        full = os.path.join(top, path)
        if not os.path.isfile(full):
            continue  # a missing file is already an error in _check_feature
        try:
            lines = _read(full).splitlines()
        except OSError:
            continue
        if line < 1 or line > len(lines):
            found.append(f"{name}: evidence {path}:{line} cites a line that does not exist (the file has {len(lines)} line(s)) - invalid citation")
            continue
        lo, hi = max(1, line - 2), min(len(lines), line + 2)
        window = lines[lo - 1:hi]
        head = expr[:30].strip()
        if not any(ASSERT_TOKEN_RE.search(w) or (head and head in w) for w in window):
            found.append(
                f"{name}: evidence {path}:{line} contains no assertion (no expect/assert/should/toBe/Equal"
                f"{' nor the cited expression' if head else ''} in {path}:{lo}-{hi}) - cite the line of the test assertion"
            )
    errors.extend(found[:5])
    if len(found) > 5:
        errors.append(f"{name}: +{len(found) - 5} evidence citation(s) without assertion or with a line that does not exist (omitted)")


def _parse_log(out):
    """(hash, message) pairs from the output of 'git log --format=%H%x00%B%x00'."""
    return re.findall(r"([0-9a-f]{4,40})\x00(.*?)\x00", out, re.S)


def _tnum(tid):
    return int(tid[1:])


def _check_task_commits(fdir, root, rng, errors, warnings, name):
    """Every task '### T<N>:' of tasks.md has the '**Hash**' of a commit of the range; the messages cite neither task nor spec."""
    tasks = jp.latest(fdir, "tasks.md")
    if not os.path.exists(tasks):
        return  # its absence is already an error in _check_tasks_done
    parsed = validate_tasks.parse_tasks(al.canon(_read(tasks), "tasks", values=False).splitlines())
    if not rng:
        warnings.append(f"{name}: diff range not resolved - task <-> commit cross-check (the task's '**Hash**') skipped")
        return
    log = _git(root, "log", "--format=%H%x00%B%x00", rng, "--")
    if log is None:
        warnings.append(f"{name}: 'git log {rng}' failed in {root} - task <-> commit cross-check skipped")
        return
    commits = _parse_log(log)
    shas = [sha.lower() for sha, _ in commits]
    for tid in sorted(parsed, key=_tnum):
        h = parsed[tid].get("hash")
        if not h:
            errors.append(f"{name}: task {tid} without the commit '**Hash**' in tasks.md - record the hash right after the commit")
        elif not any(s.startswith(h) for s in shas):
            errors.append(f"{name}: the '**Hash**' {h} of task {tid} is not a commit of the range {rng}")
    # Fix commits of the Validation stage are recorded in final-validation.md, not in tasks.md.
    recorded = [t["hash"] for t in parsed.values() if t.get("hash")] + validate_tasks.correction_hashes(fdir)
    for sha, body in commits:
        if not any(sha.lower().startswith(h) for h in recorded):
            warnings.append(f"{name}: commit {sha[:9]} of the range is not recorded in any task ('**Hash**') nor in the {FIXES_NAME} of final-validation.md")
        refs, _ = check_commit.spec_refs(body)
        for r in refs:
            warnings.append(f"{name}: message of commit {sha[:9]}: {r}")


def _lesson_mentions(lesson, feature):
    """The lesson cites the feature in the `features` field (list, the lessons.py format) or `feature`."""
    values = []
    for key in ("features", "feature"):
        v = lesson.get(key)
        if isinstance(v, str):
            values.append(v)
        elif isinstance(v, list):
            values += [x for x in v if isinstance(x, str)]
    pat = re.compile(r"(?<![\w-])" + re.escape(feature) + r"(?![\w-])", re.IGNORECASE)
    return any(pat.search(v) for v in values)


def _check_lessons(text, project_dir, warnings, name):
    """Signal in the report -> a lesson recorded for the feature in <artifacts>/lessons.json (WARN only)."""
    signals = [ln.strip() for ln in text.splitlines() if LESSON_SIGNAL_RE.search(ln)]
    if not signals:
        return
    hint = f"validation.md has a signal but no lesson recorded for {name} (run lessons.py add)"
    detail = f"{len(signals)} line(s) with a signal, e.g. '{signals[0][:60]}'"
    store = os.path.join(project_dir, LESSONS_FILE)
    if not os.path.isfile(store):
        warnings.append(f"{name}: {hint} - {LESSONS_FILE} missing in {project_dir}; {detail}")
        return
    try:
        data = json.loads(_read(store))
    except ValueError:
        warnings.append(f"{name}: {hint} - {store} is not valid JSON; {detail}")
        return
    lessons = data.get("lessons", []) if isinstance(data, dict) else []
    if not any(_lesson_mentions(l, name) for l in lessons if isinstance(l, dict)):
        warnings.append(f"{name}: {hint} - {detail}")


def _count(value):
    """tests_total as an int, or None (null, bool or unexpected type)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _check_gate_at_head(records, root, errors, warnings, name, profile="full"):
    """A gate of the closing level passed on the code of HEAD: some record's `content` (the git tree the command ran on)
    is the tree of HEAD. The last record alone proves nothing about HEAD - a fix committed after the Build, or a Build
    run before the last commit with other files around, leaves a green log over code that was never built."""
    if root is None or not _is_git_repo(root):
        return
    target = gt.head_tree(root)
    if not target:
        return
    if not any(r.get("content") for r in records):
        warnings.append(f"{name}: {GATE_LOG_FILE} records no code tree (`content`, older run_gate.py) - the gate on the "
                        "commit that is published is not checked")
        return
    levels = ("quick", "full", "build") if profile == "quick" else ("build",)
    for r in records:
        if r.get("content") == target and r.get("exit") == 0 and r.get("result", "PASS") == "PASS" and r.get("level") in levels:
            return
    head = (_git(root, "rev-parse", "--short=9", "HEAD") or "?").strip()
    errors.append(
        f"{name}: no {' / '.join(levels)} gate passed on the code of HEAD ({head}) - the commit that is published must be "
        f"the one that was built and tested: run run_gate.py {name} --level {levels[-1]} on HEAD"
    )


def _check_gate_log(fdir, errors, warnings, name, profile="full", root=None):
    """gate-log.jsonl (run_gate.py): last gate passed, at build level (quick profile: quick, full or build), with no drop
    in the test count, no rise in the skipped tests and no test of the base gone or skipped; and a gate of that level
    passed on the code of HEAD."""
    path = os.path.join(fdir, GATE_LOG_FILE)
    if not os.path.isfile(path):
        warnings.append(f"{name}: {GATE_LOG_FILE} missing - gates not recorded by run_gate.py")
        return
    records, bad = [], 0
    for ln in _read(path).splitlines():
        if not ln.strip():
            continue
        try:
            rec = json.loads(ln)
        except ValueError:
            rec = None
        if isinstance(rec, dict):
            records.append(rec)
        else:
            bad += 1
    if bad:
        warnings.append(f"{name}: {GATE_LOG_FILE} has {bad} unreadable line(s) (invalid JSON) - ignored")
    _check_red(fdir, records, errors, warnings, name)
    # The runs of the mutation sensor and the red runs (tests seen failing before the implementation) also go to the
    # log (level=sensor / level=red), but they are not gates: there the command is expected to FAIL. The closing
    # looks at the last real gate.
    records = [r for r in records if r.get("level") not in NOT_A_GATE]
    if not records:
        warnings.append(f"{name}: {GATE_LOG_FILE} empty - gates not recorded by run_gate.py")
        return
    last = records[-1]
    level = last.get("level")
    if last.get("exit") != 0:
        errors.append(
            f"{name}: last recorded gate failed (exit {last.get('exit')}, level {level}, "
            f"command '{str(last.get('command', ''))[:60]}') - run the gate until it passes before closing"
        )
    _check_gate_at_head(records, root, errors, warnings, name, profile)
    if profile == "quick":
        if level not in ("quick", "full", "build"):
            warnings.append(f"{name}: last recorded gate is '{level}' - the quick profile closes with a quick, full or build gate (tests run) last")
    elif level != "build":
        warnings.append(f"{name}: last recorded gate is '{level}', not 'build' - the closing requires the build gate last")
    total = _count(last.get("tests_total"))
    if total is not None and not last.get("allow_decrease"):
        # Same baseline as run_gate.py (previous_max): only the same level, and a record with
        # allow_decrease resets the baseline - the ones before it no longer count.
        best = None
        for r in records[:-1]:
            prev = _count(r.get("tests_total"))
            if r.get("level") != level or prev is None or r.get("scoped"):
                continue  # scoped run ({changed...}): each task runs a different set of tests
            best = prev if (r.get("allow_decrease") or best is None) else max(best, prev)
        if best is not None and total < best:
            errors.append(
                f"{name}: test count dropped ({best} → {total}) in the '{level}' gate - tests removed or "
                "skipped without justification (run run_gate.py --allow-decrease \"<reason>\" if the drop is intentional)"
            )
    skipped = _count(last.get("tests_skipped"))
    if skipped is not None and total is not None and last.get("exit") == 0 and not last.get("allow_decrease"):
        # Same baseline as run_gate.py (previous_min_skipped): same level, no slice, only runs whose command
        # passed, reset by an allow_decrease.
        fewest = None
        for r in records[:-1]:
            prev = _count(r.get("tests_skipped"))
            if (r.get("level") != level or prev is None or _count(r.get("tests_total")) is None
                    or r.get("scoped") or r.get("exit") != 0):
                continue
            fewest = prev if (r.get("allow_decrease") or fewest is None) else min(fewest, prev)
        if fewest is not None and skipped > fewest:
            errors.append(
                f"{name}: skipped tests rose ({fewest} → {skipped}) in the '{level}' gate - a test turned into a "
                "skip without justification (run run_gate.py --allow-decrease \"<reason>\" if it is intentional)"
            )
    lost = [x for key in ("tests_gone", "tests_skipped_new") for x in (last.get(key) or []) if isinstance(x, str)]
    if lost and not last.get("allow_decrease"):
        shown = ", ".join(lost[:3]) + (f" and {len(lost) - 3} more" if len(lost) > 3 else "")
        errors.append(
            f"{name}: {len(lost)} test(s) that existed at the base of the branch are gone or skipped in the '{level}' "
            f"gate ({shown}) - restore them (or run run_gate.py --allow-decrease \"<reason>\" if the task asks for the change)"
        )


def _check_red(fdir, records, errors, warnings, name):
    """Test first: with '**Cycle**: tdd' in the tasks.md header, every task whose `Tests` is not `none` has a red run
    recorded (run_gate.py --level red, tests failing before the implementation) or a gate with --no-red "<reason>"."""
    tasks = jp.latest(fdir, "tasks.md")
    if not os.path.exists(tasks):
        return
    lines = al.canon(_read(tasks), "tasks", values=False).splitlines()
    cycle = (validate_tasks.header_field(lines, "Ciclo") or "").strip().strip("*`").lower()
    if not cycle.startswith("tdd"):
        warnings.append(f"{name}: tasks.md without '**Cycle**: tdd' in the header (older than the red -> green cycle) - "
                        "the red run of each task is not required")
        return
    with_red, waived = set(), set()
    for r in records:
        task = str(r.get("task") or "").upper()
        if r.get("level") == "red" and r.get("result") == "PASS":
            with_red.add(task)
        elif r.get("no_red"):
            waived.add(task)
    parsed = validate_tasks.parse_tasks(lines)
    missing = []
    for tid in sorted(parsed, key=_tnum):
        tests = (parsed[tid].get("tests") or "").strip().strip("*`[").lower()
        if tests and not tests.startswith(("none", "nenhum", "n/a")) and tid not in with_red and tid not in waived:
            missing.append(tid)
    if missing:
        errors.append(
            f"{name}: {len(missing)} task(s) with tests and no red run in {GATE_LOG_FILE} ({', '.join(missing)}) - the tests "
            "come first and are seen failing before the implementation (run_gate.py --level red --task T[N] --tests "
            "\"<files>\"); a task that cannot have a red records the reason on its gate (--no-red \"<reason>\")"
        )


def _check_clean_tree(root, allow_dirty, errors, warnings):
    """The tree in --root is committed (git status --porcelain empty)."""
    if not _is_git_repo(root):
        return
    status = _git(root, "status", "--porcelain")
    if status is None:
        warnings.append(f"could not run 'git status' in {root} - tree not checked")
        return
    paths = []
    for ln in status.splitlines():
        parts = ln.strip().split(None, 1)
        if parts:
            paths.append(parts[-1])
    if not paths:
        return
    sample = ", ".join(paths[:5]) + (f" (+{len(paths) - 5})" if len(paths) > 5 else "")
    msg = (
        f"dirty tree in {root}: sensor mutation not reverted or artifact written inside the repository - "
        f"{len(paths)} path(s): {sample}"
    )
    (warnings if allow_dirty else errors).append(msg + (" (--allow-dirty)" if allow_dirty else " - commit or revert before the gate"))


def _project_dir(fdir):
    """The project's <artifacts> (parent of Plan/): where lessons.json and lessons.md live."""
    return os.path.dirname(os.path.dirname(os.path.abspath(fdir)))


def _check_sensor(text, errors, name):
    """Discrimination Sensor: at least one mutation recorded and zero survivors."""
    body = _section(text, "Discrimination Sensor") or _section(text, "Sensor")
    if not body:
        errors.append(f"{name}: section 'Discrimination Sensor' missing from validation.md - the sensor is mandatory")
        return
    rows = [ln for ln in body.splitlines() if ln.strip().startswith("|")]
    data = [r for r in rows if KILLED_RE.search(r) or SURVIVED_RE.search(r)]
    if not data:
        errors.append(
            f"{name}: Discrimination Sensor with no mutation recorded ({al.both('Morto', 'validation')} or "
            f"{al.both('Sobreviveu', 'validation')}) - PASS requires >= 1 killed mutation"
        )
        return
    survivors = [r for r in data if SURVIVED_RE.search(r)]
    if survivors:
        errors.append(f"{name}: Discrimination Sensor with {len(survivors)} surviving mutant(s) - create fix tasks; PASS requires zero survivors")


def _check_gate(text, errors, name):
    body = _section(text, "Gate Check") or _section(text, "Gate")
    hay = body or text
    for m in FAILED_COUNT_RE.finditer(hay):
        if int(m.group(1)) > 0:
            errors.append(f"{name}: Gate Check reports {m.group(1)} failing test(s) - inconsistent PASS")
            return


def _check_diff_range(text, root, errors, warnings, name):
    """Validates the '**Intervalo do diff**'. Returns the range (a..b) when resolved in git, otherwise None."""
    m = RANGE_HEADER_RE.search(text)
    value = m.group(1).strip().strip("`") if m else ""
    if not value or PLACEHOLDER_VALUE_RE.match(value):
        errors.append(f"{name}: '**{RANGE_NAME}**' missing or placeholder - record the verified commit range (e.g. abc123^..HEAD)")
        return None
    rm = re.match(r"^(?P<a>[^.\s]+)\.\.\.?(?P<b>[^.\s]+)$", value)
    if not rm:
        warnings.append(f"{name}: diff range '{value}' is not in the a..b format - HEAD not checked")
        return None
    end = rm.group("b")
    if not _is_git_repo(root):
        warnings.append(f"{name}: {root} is not a git repository - diff range not cross-checked with HEAD")
        return None
    head = _git(root, "rev-parse", "HEAD")
    end_sha = _git(root, "rev-parse", end)
    if head is None or end_sha is None:
        warnings.append(f"{name}: could not resolve '{end}' or HEAD in {root} - diff range not checked")
        return None
    if head != end_sha:
        errors.append(
            f"{name}: the diff range ends at '{end}' ({end_sha[:9]}), but the current HEAD is {head[:9]} - "
            "there are commits after the validation; run the Verifier again (an old PASS is not valid)"
        )
    return value


def feature_profile(fdir):
    """Profile declared in the tasks.md header: 'quick' (compact flow, no Verifier) or 'full' (default)."""
    tasks = jp.latest(fdir, "tasks.md")
    if not os.path.exists(tasks):
        return "full"
    lines = al.canon(_read(tasks), "tasks", values=False).splitlines()
    value = (validate_tasks.header_field(lines, "Perfil") or "").strip().lower()
    return "quick" if value.split(" ")[0].strip("*`") in QUICK_PROFILE_VALUES else "full"


def _quick_range(fdir, root, errors, warnings, name):
    """Diff range of a quick-profile feature: '<hash of the first task>^..HEAD' (there is no validation.md to read it from)."""
    tasks = jp.latest(fdir, "tasks.md")
    if not os.path.exists(tasks):
        return None
    parsed = validate_tasks.parse_tasks(al.canon(_read(tasks), "tasks", values=False).splitlines())
    hashes = [parsed[t].get("hash") for t in sorted(parsed, key=_tnum) if parsed[t].get("hash")]
    if not hashes:
        errors.append(f"{name}: quick profile - no task of tasks.md records a commit '**Hash**'; without it the completion gate has no diff range to check")
        return None
    if not _is_git_repo(root):
        warnings.append(f"{name}: {root} is not a git repository - diff range of the quick profile not resolved")
        return None
    first = _git(root, "rev-parse", "--verify", "--quiet", hashes[0] + "^{commit}")
    if not first:
        errors.append(f"{name}: the '**Hash**' {hashes[0]} of the first task is not a commit of {root}")
        return None
    return f"{first}^..HEAD"


def _check_tasks_done(fdir, errors, name):
    tasks = jp.latest(fdir, "tasks.md")
    if not os.path.exists(tasks):
        errors.append(
            f"{name}: no tasks.md - the Tasks phase is mandatory in every scope; "
            f"the feature cannot be completed without the approved tasks (references/tasks.md)."
        )
        return
    body = _read(tasks)
    unchecked = re.findall(r"^\s*-\s*\[\s\]\s*(.*)$", body, re.MULTILINE)
    if unchecked:
        sample = "; ".join(u[:50] for u in unchecked[:3])
        errors.append(f"{name}: tasks.md has {len(unchecked)} unchecked '- [ ]' box(es) ({sample}...) - finish the tasks before the completion gate")


def _check_feature(fdir, name, root, profile=None):
    """Returns (errors, warnings) of a feature. `profile` overrides the one of the tasks.md header."""
    errors, warnings = [], []
    _check_tasks_done(fdir, errors, name)
    profile = profile or feature_profile(fdir)

    vpath = jp.latest(fdir, "validation.md")
    if profile == "quick" and not os.path.exists(vpath):
        # Compact flow: there is no Verifier. Completion = every task committed in the range, last gate green, clean tree.
        rng = _quick_range(fdir, root, errors, warnings, name)
        _check_task_commits(fdir, root, rng, errors, warnings, name)
        _check_gate_log(fdir, errors, warnings, name, profile, root)
        return errors, warnings
    if not os.path.exists(vpath):
        errors.append(
            f"{name}: no validation.md - Execute is not done until the Verifier "
            f"writes it (author != verifier). Trigger the validation before marking it as done."
        )
        return errors, warnings

    # Structure in English or in Portuguese: the names are read in the canonical form, in memory. values=False keeps
    # the table cells as they are - the path of a file:line evidence cannot be rewritten.
    text = al.canon(_read(vpath), "validation", values=False)
    verdict, raw = _verdict(text)
    if verdict is None:
        errors.append(f"{name}: validation.md without the canonical line '**{VERDICT_NAME}**: PASS|FAIL' (see the template in references/validate.md)")
        return errors, warnings
    if verdict == "unfilled":
        errors.append(f"{name}: the '**{VERDICT_NAME}**' of validation.md is still a placeholder ('{raw}') - not filled in")
        return errors, warnings
    if verdict == "fail":
        errors.append(f"{name}: the verdict of validation.md is FAIL - route the ranked gaps to fix tasks and verify again (the feature is not done)")
        return errors, warnings

    # PASS verdict: the report has to be consistent with it.
    bad_marks = [ln.strip()[:70] for ln in text.splitlines() if "❌" in ln or re.search(r"\bGAP\b", ln)]
    if bad_marks:
        errors.append(
            f"{name}: verdict PASS but the report contains {len(bad_marks)} line(s) with ❌/GAP "
            f"(e.g. '{bad_marks[0]}') - inconsistent report: either the verdict is FAIL, or the gaps were fixed and the report has to be rewritten"
        )

    _check_sensor(text, errors, name)
    _check_gate(text, errors, name)
    rng = _check_diff_range(text, root, errors, warnings, name)

    evidence = _evidence_paths(text)
    if not evidence:
        errors.append(f"{name}: validation.md is PASS but cites no real file:line evidence - evidence-or-zero not satisfied (the template example does not count)")
    elif _is_git_repo(root):
        top = _git(root, "rev-parse", "--show-toplevel")
        missing = sorted({p for p in evidence if not os.path.exists(os.path.join(top, p))})
        for p in missing[:5]:
            errors.append(f"{name}: evidence cites '{p}', which does not exist in {top} - invalid citation")
        _check_evidence_content(_evidence_cites(text), top, errors, name)
    else:
        warnings.append(f"{name}: {root} is not a git repository - existence of the evidence files not checked")

    _check_task_commits(fdir, root, rng, errors, warnings, name)
    _check_gate_log(fdir, errors, warnings, name, profile, root)
    _check_lessons(text, _project_dir(fdir), warnings, name)

    return errors, warnings


# Sections of a previous report that a re-verification reuses (canonical Portuguese titles - prefix match).
REUSE_SECTIONS = ("Critérios de aceite ancorados na spec", "Discrimination Sensor", "Sensor", "Casos de borda",
                  "Gate Check", "Planos de correção")


def reuse_digest(path):
    """Lines of a previous validation.md that a re-verification reuses (validate.md › Re-verification).

    The header up to the first '## ', and the sections of REUSE_SECTIONS, with the lines of the file
    as they are. Section titles are recognized in English or Portuguese (al.canon keeps the line count).
    """
    original = _read(path).splitlines()
    canon = al.canon("\n".join(original), "validation", values=False).splitlines()
    out, keep, in_header, in_comment = [], False, True, False
    kept, skipped = [], []
    for raw, line in zip(original, canon):
        stripped = line.strip()
        if re.match(r"^#{1,2}\s+\S", stripped) and not stripped.startswith("# "):
            in_header = False
            title = re.sub(r"^#+\s+", "", stripped)
            keep = any(title.lower().startswith(t.lower()) for t in REUSE_SECTIONS)
            (kept if keep else skipped).append(raw.strip().lstrip("#").strip())
        if in_header:
            if stripped.startswith("<!--"):
                in_comment = True
            # Header: the title and the '**Label**:' lines; the narrative paragraph is not reused.
            if not in_comment and (stripped.startswith("# ") or stripped.startswith("**")):
                out.append(raw)
            if in_comment and stripped.endswith("-->"):
                in_comment = False
            continue
        if keep and stripped != "---":
            out.append(raw)
    out.append("")
    out.append(f"reuse-digest: {len(out) - 1} of {len(original)} lines · reused sections: {', '.join(kept) or 'none'} · "
               f"left out (re-derived in this run): {', '.join(skipped) or 'none'}")
    return "\n".join(out)


def _resolve(plan_dir, feature):
    """Returns the list [(dir, name)] to check. Raises SystemExit(2) on invalid usage."""
    if feature and os.path.isdir(feature):
        fdir = os.path.abspath(feature)
        return [(fdir, os.path.basename(fdir.rstrip("/\\")))]
    if feature:
        fdir = os.path.join(plan_dir, feature)
        if not os.path.isdir(fdir):
            print(f"validate_state: feature not found: {feature}", file=sys.stderr)
            raise SystemExit(2)
        return [(fdir, feature)]
    dirs = _feature_dirs(plan_dir)
    return [(os.path.join(plan_dir, d), d) for d in dirs]


def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_state.py", description="Deterministic completion gate: a finished feature must have a real and consistent PASS validation report.")
    p.add_argument("feature", nargs="?", default=None, help="Directory or task ID in Plan/ (default: checks every feature of Plan/)")
    jp.add_arguments(p)
    p.add_argument("--allow-dirty", action="store_true", help="downgrades the dirty repository tree (git status --porcelain not empty) from ERROR to WARN")
    p.add_argument("--profile", "--perfil", dest="profile", default=None, choices=PROFILES, help="overrides the '**Profile**' of the tasks.md header: quick = compact flow, no Verifier (default: the header, else full)")
    p.add_argument("--reuse-digest", metavar="REPORT", default=None, help="prints only what a re-verification reuses from a previous validation.md (header, criteria, sensor, edge cases, gate, fix plans) and exits")
    args = p.parse_args(argv)

    if args.reuse_digest:
        if not os.path.isfile(args.reuse_digest):
            print(f"validate_state: report not found: {args.reuse_digest}", file=sys.stderr)
            return 2
        print(reuse_digest(args.reuse_digest))
        return 0

    plan_dir = None
    if not (args.feature and os.path.isdir(args.feature)):
        plan_dir = jp.from_args(args, "validate_state").plan
    targets = _resolve(plan_dir, args.feature)

    if not targets:
        print(f"validate_state: nothing checked - no feature in {plan_dir or '(unknown)'}. "
              "A gate that checked nothing approves nothing: check the task ID and JARVIS_ARTIFACTS_DIR / --project.")
        return 1

    all_errors, all_warnings = [], []
    root = os.path.abspath(args.root)
    for fdir, name in targets:
        e, w = _check_feature(fdir, name, root, args.profile)
        all_errors += e
        all_warnings += w
    _check_clean_tree(root, args.allow_dirty, all_errors, all_warnings)

    for w in all_warnings:
        print(f"  WARN  {w}")
    for e in all_errors:
        print(f"  ERROR {e}")
    n = len(all_errors)
    checked = ", ".join(name for _, name in targets)
    print(f"\nvalidate_state: {n} error(s), {len(all_warnings)} warning(s) in [{checked}]")
    return 1 if n else 0


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("validate_state", main))
