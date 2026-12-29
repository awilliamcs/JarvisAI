#!/usr/bin/env python3
"""
validate_acceptance.py - gate of the acceptance tests: the push only happens with the scenarios passing on HEAD.

Runs chained by push_feature.py, after the Validation gate. It never starts a project and never runs a scenario: it
reads what run_acceptance.py left in <artefatos>/Resume/<ID_Task>/acceptance_vN/ and decides.

The stage does not apply (`result=SKIP`, exit 0) when:
  - there is no company, the company has no tests file turned on, or the file has no entry for this repository;
  - the tasks.md has no `## Acceptance Scenarios` section, the section says `N/A - <reason>`, or every scenario
    is `manual`;
  - the project cannot run here yet: protected environment, a target or a suite that is not supported yet, or - with
    --unattended - an authentication that needs a person at the keyboard.
Any doubt about the configuration is a SKIP with the reason: never a gate by accident.

When it applies, the gate is green only with:
  - the latest run reported (`results.json` written by `run_acceptance.py report`) with verdict PASS;
  - that report produced on the current HEAD (a commit after it = the scenarios run again);
  - nothing of the run left up (`run_acceptance.py down`).

A person may decide to publish without it - never the flow by itself:
  --waive "<reason>"   Records the decision for the current HEAD (Resume/<ID_Task>/acceptance-waiver.json) and passes.
                       A later commit invalidates it.

Usage:
  python3 <jarvis-root>/scripts/validate_acceptance.py <ID_Task | directory Plan/<ID_Task>> [--waive "<reason>"]
                                                     [--unattended] [--root DIR] [--company ID] [--project NAME] [--base DIR]

The last line is always `result=<PASS|SKIP|WAIVED|MISSING|STALE|FAIL|INCOMPLETE|STACK_UP> ...`.
Exit codes: 0 PASS / SKIP / WAIVED, 1 the scenarios did not pass on HEAD, 2 usage error.
"""

import argparse
import contextlib
import datetime
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jarvis_company as jc  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import run_acceptance as ra  # noqa: E402
import validate_tasks as vt  # noqa: E402
from push_feature import git  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

PROG = "validate_acceptance"
WAIVER_FILE = "acceptance-waiver.json"


def finish(code, result, **fields):
    extra = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
    print(f"result={result}" + (f" {extra}" if extra else ""))
    return code


def locate(args):
    """(task, Plan/<ID_Task>, Resume/<ID_Task>) from the ID_Task or from the Plan/<ID_Task> directory."""
    if os.path.isdir(args.target):
        plan_dir = os.path.abspath(args.target)
        task = os.path.basename(plan_dir)
        return task, plan_dir, os.path.join(os.path.dirname(os.path.dirname(plan_dir)), jp.RESUME, task)
    paths = jp.from_args(args, PROG)
    return args.target, paths.task(args.target), paths.resume_task(args.target)


def skip_reason(args, plan_dir, top):
    """Why the stage does not apply to this feature; '' when it does."""
    company = (args.company or os.environ.get(jp.ENV_COMPANY, "")).strip()
    if not company:
        return "no company"
    args.company = company
    if not vt.acceptance_applies(args):
        return f"the company {company} has no tests file turned on with an entry for this repository"
    tasks = jp.latest(plan_dir, "tasks.md")
    if not os.path.isfile(tasks):
        return "no tasks.md"
    sc = vt.parse_scenarios(vt.read_tasks(tasks))
    if sc is None:
        return f"the tasks.md has no `## {vt.SCENARIOS_SECTION}` section"
    if not sc["rows"]:
        return sc["na"] or f"`## {vt.SCENARIOS_SECTION}` has no scenario"
    if all(row["kind"].strip().lower().startswith("manual") for row in sc["rows"]):
        return "every scenario is manual"
    try:
        profile, _warnings, _file = ra.resolve_profile(args, jc.resolve(company), top, machine=False)
    except ra.Stop as e:
        return f"the tests file cannot be used: {e.message.strip() or e.result}"
    except jc.ConfigError as e:
        return str(e)
    blocked = ra.blockers(profile, args.unattended)
    return "; ".join(blocked)


def read_waiver(resume_dir, head):
    try:
        data = ra.read_json(os.path.join(resume_dir, WAIVER_FILE))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("commit") == head and str(data.get("reason") or "").strip() else None


def state(target, root, company=None, project=None, base=None, group=None):
    """State of the acceptance tests of a feature on the current HEAD, without printing - for the scripts that report it
    (the delivery package, the gate of the PR text). `target` is the ID_Task or the Plan/<ID_Task> directory.

    {"result": PASS|SKIP|WAIVED|MISSING|STALE|FAIL|INCOMPLETE|STACK_UP|UNKNOWN, "reason": why it did not run (SKIP,
    WAIVED), "messages": the lines of the gate, "results": the results.json of the run (PASS, FAIL, INCOMPLETE)}."""
    argv = [target, "--root", root]
    for flag, value in (("company", company), ("project", project), ("base", base), ("group", group)):
        if value:
            argv += [f"--{flag}", value]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            main(argv)
    except SystemExit:
        pass
    lines = [ln.strip() for ln in buf.getvalue().splitlines() if ln.strip()]
    last = next((ln for ln in reversed(lines) if ln.startswith("result=")), "")
    result = last[len("result="):].split()[0] if last else "UNKNOWN"
    messages = [ln for ln in lines if not ln.startswith("result=")]
    out = {"result": result, "reason": "", "messages": messages, "results": None}
    if result in ("SKIP", "WAIVED") and messages:
        out["reason"] = messages[-1].split(": ", 1)[-1]
    m = re.search(r"\brun_dir=(.+)$", last)
    if m:
        try:
            data = ra.read_json(os.path.join(m.group(1).strip(), ra.RESULTS_FILE))
            out["results"] = data if isinstance(data, dict) else None
        except (OSError, ValueError):
            pass
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_acceptance.py", description="Gate of the acceptance tests: the scenarios of the feature passed on the current HEAD.")
    p.add_argument("target", help="Task ID (Jira key or slug) or the Plan/<ID_Task> directory")
    p.add_argument("--waive", default=None, metavar="REASON", help="Records the person's decision to publish without the acceptance tests, for the current HEAD")
    p.add_argument("--unattended", action="store_true", help="No person at the keyboard (unattended flow)")
    jp.add_arguments(p)
    args = p.parse_args(argv)
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f"{PROG}: project repository not found: {args.root}", file=sys.stderr)
        return 2
    try:
        task, plan_dir, resume_dir = locate(args)
    except jp.PathError as e:
        print(f"{PROG}: invalid task ID: {e}", file=sys.stderr)
        return 2
    top = jp._git_toplevel(root) or root

    reason = skip_reason(args, plan_dir, top)
    if reason:
        print(f"  acceptance tests not run for {task}: {reason}")
        return finish(0, "SKIP")

    head = git(top, "rev-parse", "HEAD")[1]
    if args.waive is not None:
        text = args.waive.strip()
        if len(text) < 10:
            print(f"{PROG}: --waive needs the reason of the decision (who decided and why)", file=sys.stderr)
            return 2
        os.makedirs(resume_dir, exist_ok=True)
        ra.write_json(os.path.join(resume_dir, WAIVER_FILE),
                      {"task": task, "commit": head, "reason": text, "at": datetime.datetime.now().isoformat(timespec="seconds")})
    waiver = read_waiver(resume_dir, head)

    run_dir = ra.latest_run(resume_dir)
    state = ra.load_run(run_dir) if run_dir else {}
    if state.get("status") == "up":
        print(f"  ERROR the projects of the run are still up - run `run_acceptance.py down {task}` (it stops only what the run started)")
        return finish(1, "STACK_UP", run_dir=run_dir)
    if waiver:
        print(f"  WARN  acceptance tests waived for {head[:10]}: {waiver['reason']}")
        return finish(0, "WAIVED", commit=head[:10])

    hint = (f"run the stage (run_acceptance.py prepare / up, the acceptance-tester, report, down) or, with the user's decision, "
            f"`validate_acceptance.py {task} --waive \"<reason>\"`")
    results = None
    if run_dir:
        try:
            results = ra.read_json(os.path.join(run_dir, ra.RESULTS_FILE))
        except (OSError, ValueError):
            results = None
    if not isinstance(results, dict) or results.get("verdict") not in ("PASS", "FAIL", "INCOMPLETE"):
        print(f"  ERROR the feature has acceptance scenarios and no reported run - {hint}")
        return finish(1, "MISSING")
    tot = results.get("totals") or {}
    line = (f"round {results.get('round')} · {tot.get('passed', 0)} passed · {tot.get('failed', 0)} failed · "
            f"{tot.get('not_run', 0)} not executed · {tot.get('manual', 0)} manual")
    if results.get("commit") != head:
        print(f"  ERROR the acceptance tests ran on {str(results.get('commit'))[:10]} and HEAD is {head[:10]} - the scenarios "
              f"run again on what is going to be published ({hint})")
        return finish(1, "STALE", run_dir=run_dir)
    if results["verdict"] != "PASS":
        for s in results.get("scenarios") or []:
            if s.get("status") in ("failed", "not-run"):
                print(f"  ERROR {s.get('id')} {s.get('status')}: {s.get('obtained') or s.get('notes') or ''}"[:300])
        print(f"  ERROR acceptance tests {results['verdict']} ({line}) - a scenario that fails blocks the push: fix and run "
              "again, or ask the user")
        return finish(1, results["verdict"], run_dir=run_dir)
    print(f"  acceptance tests PASS on {head[:10]} ({line})")
    return finish(0, "PASS", run_dir=run_dir)


if __name__ == "__main__":
    raise SystemExit(main())
