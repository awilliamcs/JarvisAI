#!/usr/bin/env python3
"""
run_acceptance.py - the deterministic half of the acceptance tests stage.

The stage runs after the Validation and before the push: the project and the projects it depends on are started with
the company's tests file (acceptance_config.py), the scenarios of `## Acceptance Scenarios` of the tasks.md are run
by the executor agent, and the result becomes evidence next to the delivery documents:

  <artefatos>/Resume/<ID_Task>/acceptance_vN/
    plan.json      what runs: scenarios, project profile, addresses, names of the variables of the secrets
    run.json       what was started on this machine (to stop exactly that) and the rounds already reported
    results.json   one entry per scenario: written by the executor, checked and completed by `report`
    report.html    self-contained report (images embedded), the file that goes to the card
    evidence/      one or more files per scenario, named after it (CT-01-*.png, CT-01-response.json)
    logs/          output of the projects' own commands (up, seed, down)

This script never runs a scenario and never reads a secret: it prepares, starts, stops and reports.

  prepare  Resolves the company's tests file for the repository of --root, checks the machine (repositories, env
           files, variables of the secrets) and the scenarios, creates the folder of this run and writes plan.json.
  up       Starts the dependencies in order and then the project: each one's `up` command, the wait for `ready`,
           then its `seed`. Anything fails: what was started is stopped.
  down     Stops, in reverse order, what `up` started - never a program this run did not start.
  report   Checks results.json against the plan (evidence-or-zero: a passed scenario without an evidence file is an
           error), masks secrets in the text evidence, writes the completed results.json and report.html.

Variables handed to the projects' commands, in order of precedence: the environment of the process, then `vars` of
the environment of the tests file. The env file (`env_file`) is only a path: it is exported as JARVIS_TEST_ENV_FILE
and replaces `{env_file}` in the commands; its content is never read here.

Usage:
  python3 <jarvis-root>/scripts/run_acceptance.py prepare <ID_Task> --company <id> [--root DIR] [--unattended]
  python3 <jarvis-root>/scripts/run_acceptance.py up      <ID_Task> --company <id> [--root DIR] [--reuse]
  python3 <jarvis-root>/scripts/run_acceptance.py down    <ID_Task> --company <id> [--root DIR]
  python3 <jarvis-root>/scripts/run_acceptance.py report  <ID_Task> --company <id> [--root DIR]

  --unattended  No person at the keyboard: an authentication that needs one (storage_state, manual) blocks the run.
  --reuse       A project that already answers on its `ready` address is used as it is (and is not stopped by `down`).
                Without it, that is an error: what answers there was not started with the test configuration.

The last line is always `result=<...>`.
  prepare: READY | SKIP (nothing to run here) | INVALID | BLOCKED
  up:      UP | FAILED
  down:    DOWN | PARTIAL
  report:  PASS | FAIL | INCOMPLETE | INVALID
Exit codes: 0 READY / UP / DOWN / PASS, 1 SKIP / FAILED / PARTIAL / FAIL / INCOMPLETE, 2 usage error,
3 tests file missing, 4 INVALID, 5 BLOCKED.
"""

import argparse
import base64
import datetime
import html
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acceptance_config as ac  # noqa: E402
import artifact_labels as al  # noqa: E402
import jarvis_company as jc  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import validate_tasks as vt  # noqa: E402
from push_feature import git  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

PROG = "run_acceptance"
RUN_PREFIX = "acceptance"
PLAN_FILE, RUN_FILE, RESULTS_FILE, REPORT_FILE = "plan.json", "run.json", "results.json", "report.html"
EVIDENCE_DIR, LOGS_DIR, SUITE_DIR = "evidence", "logs", "suite"
STATUSES = ("passed", "failed", "not-run")
SUPPORTED_TARGETS = ("local",)       # first batch: the project runs on this machine...
SUPPORTED_SUITES = ("generated",)    # ...and the scenarios are written for this run
READY_TIMEOUT, READY_STATUS, COMMAND_TIMEOUT = 120, 200, 600
IMAGE_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
TEXT_EXT = (".txt", ".json", ".log", ".md", ".har", ".xml", ".csv", ".http", ".yml", ".yaml")
MAX_IMAGE_BYTES, MAX_TEXT_CHARS, REPORT_WARN_BYTES = 5 * 1024 * 1024, 20000, 10 * 1024 * 1024
MASK = "***"
# header or field that carries a credential in an HTTP exchange saved as evidence: the value is always masked
CREDENTIAL_RE = re.compile(
    r"(?im)^(\s*[\"']?(?:authorization|proxy-authorization|cookie|set-cookie|x-api-key|api[-_]?key|x-auth-token)[\"']?\s*[:=]\s*)(.+)$")
TOOLS_DIR = os.path.join(os.path.expanduser("~"), ".config", "jarvis-acceptance")

LABELS = {
    "en": {"title": "Acceptance tests", "project": "Project", "environment": "Environment", "commit": "Commit",
           "date": "Date", "round": "Round", "verdict": "Result", "scenario": "Scenario", "requirement": "Requirement",
           "kind": "Kind", "expected": "Expected", "obtained": "Obtained", "status": "Status", "evidence": "Evidence",
           "notes": "Notes", "simulated": "simulated", "passed": "passed", "failed": "failed", "not-run": "not executed",
           "manual": "manual", "PASS": "passed", "FAIL": "failed", "INCOMPLETE": "incomplete", "none": "none",
           "truncated": "(truncated)", "too_large": "image too large to embed"},
    "pt": {"title": "Testes de aceitação", "project": "Projeto", "environment": "Ambiente", "commit": "Commit",
           "date": "Data", "round": "Rodada", "verdict": "Resultado", "scenario": "Cenário", "requirement": "Requisito",
           "kind": "Tipo", "expected": "Esperado", "obtained": "Obtido", "status": "Status", "evidence": "Evidência",
           "notes": "Observações", "simulated": "simulado", "passed": "passou", "failed": "falhou",
           "not-run": "não executado", "manual": "manual", "PASS": "aprovado", "FAIL": "reprovado",
           "INCOMPLETE": "incompleto", "none": "nenhuma", "truncated": "(truncado)",
           "too_large": "imagem grande demais para embutir"},
}


class Stop(Exception):
    """Ends a command with a result and an exit code."""

    def __init__(self, result, code, message=""):
        super().__init__(message)
        self.result, self.code, self.message = result, code, message


# --------------------------------------------------------------------------- #
# Files of the run
# --------------------------------------------------------------------------- #

def read_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def run_dirs(resume_dir):
    """[(N, path)] of the acceptance_vN folders of a feature, in ascending order."""
    out = []
    try:
        names = os.listdir(resume_dir)
    except OSError:
        return out
    for name in names:
        m = re.match(rf"^{RUN_PREFIX}_v(\d+)$", name)
        if m and os.path.isdir(os.path.join(resume_dir, name)):
            out.append((int(m.group(1)), os.path.join(resume_dir, name)))
    return sorted(out)


def latest_run(resume_dir):
    """Folder of the latest run that has a plan; None when the stage was never prepared."""
    for _n, path in reversed(run_dirs(resume_dir)):
        if os.path.isfile(os.path.join(path, PLAN_FILE)):
            return path
    return None


def new_run_dir(paths, task):
    """Folder of THIS execution of the flow (same N as the documents it writes); created."""
    _, ex = jp.current_execution(paths.project)
    n = jp.execution_number(paths.task(task), ex, sid=ex.split("#")[0],
                            floor=jp.existing_max_version(paths.project_dir, jp._sanitize(task)))
    path = os.path.join(paths.resume_task(task), f"{RUN_PREFIX}_v{n}")
    for sub in ("", EVIDENCE_DIR, LOGS_DIR):
        os.makedirs(os.path.join(path, sub), exist_ok=True)
    return path


def load_plan(paths, task):
    run_dir = latest_run(paths.resume_task(task))
    if not run_dir:
        raise Stop("INVALID", 4, f"no prepared run for {task} - run `run_acceptance.py prepare {task}` first")
    try:
        return run_dir, read_json(os.path.join(run_dir, PLAN_FILE))
    except (OSError, ValueError) as e:
        raise Stop("INVALID", 4, f"could not read {os.path.join(run_dir, PLAN_FILE)}: {e}")


def load_run(run_dir):
    try:
        data = read_json(os.path.join(run_dir, RUN_FILE))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


# --------------------------------------------------------------------------- #
# Secrets: never printed, never written
# --------------------------------------------------------------------------- #

def secret_values(plan, environ=None):
    """Values of the secrets of the plan that are set on this machine - only to mask them, never to show them."""
    environ = os.environ if environ is None else environ
    values = {str(environ.get(s.get("env") or "", "")) for s in plan.get("secrets") or []}
    return sorted((v for v in values if len(v.strip()) >= 4), key=len, reverse=True)


def mask(text, values):
    """`text` without the values of the secrets and without the value of any credential header."""
    for value in values:
        text = text.replace(value, MASK)
    return CREDENTIAL_RE.sub(lambda m: m.group(1) + MASK, text)


def mask_file(path, values):
    """Masks a text evidence file in place. True when something was masked."""
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
    except OSError:
        return False
    clean = mask(text, values)
    if clean == text:
        return False
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(clean)
    return True


def tail(path, values, lines=15):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return mask("".join(f.readlines()[-lines:]), values).rstrip()
    except OSError:
        return ""


# --------------------------------------------------------------------------- #
# prepare
# --------------------------------------------------------------------------- #

def company_of(args):
    ref = (args.company or os.environ.get(jp.ENV_COMPANY, "")).strip()
    if not ref:
        raise Stop("SKIP", 1, "no company (--company): the acceptance tests are configured per company")
    try:
        return jc.resolve(ref)
    except jc.ConfigError as e:
        raise Stop("INVALID", 4, str(e))


def resolve_profile(args, company, top, machine=True):
    """(profile, warnings, tests file) of the repository of --root. Raises Stop when the stage does not run or cannot
    run. machine=False leaves out what depends on this machine (repositories, env files, variables of the secrets)."""
    t = company["tests"]
    if not t or not t["enabled"]:
        raise Stop("SKIP", 1, "no tests file configured (`tests.file`)" if not t else "turned off (`tests.enabled: false`)")
    if not t["exists"]:
        raise Stop("INVALID", 3, f"tests file not found: {t['path']}")
    try:
        data = ac.load(t["path"])
    except ac.TestsConfigError as e:
        raise Stop("INVALID", 4, str(e))
    errors, warnings = ac.validate(data)
    profile = None
    if not errors:
        try:
            # the entry is found by the repository's name (the main checkout, also from a linked worktree); the project
            # starts from `top`, the checkout of the feature
            profile = ac.resolve_project(data, jp.detect_project(top), company_id=company["id"],
                                         projects_root=jc._projects_root(company), root=top,
                                         base_dir=os.path.dirname(t["path"]))
        except ac.TestsConfigError as e:
            errors.append(str(e))
    if errors:
        raise Stop("INVALID", 4, "\n".join(f"ERROR     {e}" for e in errors))
    if profile is None:
        raise Stop("SKIP", 1, f"the repository '{os.path.basename(top)}' has no entry in `projects` of {t['path']}")
    more_errors, more_warnings = ac.check_machine(profile) if machine else ([], [])
    if more_errors:
        raise Stop("INVALID", 4, "\n".join(f"ERROR     {e}" for e in more_errors))
    return profile, warnings + more_warnings, t["path"]


def read_scenarios(paths, task):
    """Scenarios of the feature's tasks.md (latest version). Raises Stop when there is nothing to run."""
    tasks_path = paths.doc(task, "tasks")
    if not os.path.isfile(tasks_path):
        raise Stop("INVALID", 4, f"tasks.md not found for {task} ({tasks_path})")
    sc = vt.parse_scenarios(vt.read_tasks(tasks_path))
    if sc is None:
        raise Stop("SKIP", 1, f"the tasks.md has no `## {vt.SCENARIOS_SECTION}` section")
    if sc["columns"]:
        raise Stop("INVALID", 4, f"`## {vt.SCENARIOS_SECTION}`: column(s) missing: {', '.join(sc['columns'])}")
    if not sc["rows"]:
        raise Stop("SKIP", 1, sc["na"] or f"`## {vt.SCENARIOS_SECTION}` has no scenario")
    rows = []
    for row in sc["rows"]:
        kind = row["kind"].strip().lower()
        base = re.split(r"[\s:(-]", kind, maxsplit=1)[0]
        rows.append(dict(row, id=row["id"].upper(), kind=base if base in vt.SCENARIO_KINDS else kind,
                         kind_note=row["kind"] if base == "manual" else ""))
    return tasks_path, rows


def blockers(profile, unattended):
    """Reasons that stop the run before anything starts (never a doubt about where the tests write)."""
    out = []
    env = profile.get("environment") or {}
    if env.get("protected"):
        out.append(f"the environment '{env.get('id')}' is protected: the scenarios write data and never run there")
    if profile.get("target") not in SUPPORTED_TARGETS:
        out.append(f"target `{profile.get('target')}` is not supported yet (supported: {', '.join(SUPPORTED_TARGETS)})")
    if profile.get("suite") not in SUPPORTED_SUITES:
        out.append(f"suite `{profile.get('suite')}` is not supported yet (supported: {', '.join(SUPPORTED_SUITES)})")
    if unattended and profile.get("interactive_auth"):
        out.append(f"the authentication `{(profile.get('auth') or {}).get('mode')}` needs a person at the keyboard")
    return out


def unit_state(folder):
    """Branch, commit and whether the working tree of a repository is dirty - what the evidence was produced from."""
    return {"branch": git(folder, "rev-parse", "--abbrev-ref", "HEAD")[1], "commit": git(folder, "rev-parse", "--short", "HEAD")[1],
            "dirty": bool(git(folder, "status", "--porcelain")[1])}


def cmd_prepare(args):
    company = company_of(args)
    top = jp._git_toplevel(os.path.abspath(args.root)) or os.path.abspath(args.root)
    profile, warnings, tests_file = resolve_profile(args, company, top)
    paths = jp.from_args(args, PROG)
    tasks_path, scenarios = read_scenarios(paths, args.task)
    blocked = blockers(profile, args.unattended)
    if blocked:
        raise Stop("BLOCKED", 5, "\n".join(f"BLOCKED   {b}" for b in blocked))

    kinds = profile.get("kinds") or []
    for sc in scenarios:
        if sc["kind"] in ac.KINDS and sc["kind"] not in kinds:
            warnings.append(f"{sc['id']}: kind `{sc['kind']}` is not among the kinds of the project ({', '.join(kinds)}) - "
                            "it is reported as not executed")
    for dep in profile.get("depends_on") or []:
        if unit_state(dep["dir"])["dirty"]:
            warnings.append(f"projects[{dep['id']}]: the working tree has uncommitted changes - it runs as it is on disk")

    run_dir = new_run_dir(paths, args.task)
    personal = profile.get("personal_data") or {}
    retention = int(profile.get("retention_days") or 0)
    plan = {
        "version": 1,
        "task": args.task,
        "company": company["id"],
        "language": jp.resolve_language(company["id"], None),
        "root": top,
        "commit": git(top, "rev-parse", "HEAD")[1],
        "branch": git(top, "rev-parse", "--abbrev-ref", "HEAD")[1],
        "prepared_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "unattended": bool(args.unattended),
        "tests_file": tests_file,
        "tasks": tasks_path,
        "run_dir": run_dir,
        "results": os.path.join(run_dir, RESULTS_FILE),
        "report": os.path.join(run_dir, REPORT_FILE),
        "evidence_dir": os.path.join(run_dir, EVIDENCE_DIR),
        "suite_dir": os.path.join(run_dir, SUITE_DIR),
        "tools_dir": TOOLS_DIR,
        "timeout_s": int(profile.get("timeout_s") or ac.DEFAULTS["timeout_s"]),
        "delete_by": (datetime.date.today() + datetime.timedelta(days=retention)).isoformat() if retention else None,
        "publish": dict(profile.get("publish") or {},
                        evidence_allowed=personal.get("env_has_real") is False or personal.get("tracker_allows") is True),
        "secrets": [{"name": s["name"], "env": s["env"]} for s in profile.get("secrets") or []],
        "project": {k: profile.get(k) for k in ("id", "repo", "dir", "target", "suite", "kinds", "base_url", "api_url",
                                                 "auth", "env_file", "up", "down", "ready", "seed", "mask_selectors")},
        "environment": profile.get("environment"),
        "depends_on": profile.get("depends_on") or [],
        "accounts": profile.get("accounts") or [],
        "data": profile.get("data") or [],
        "recipes": profile.get("recipes") or [],
        "rules": profile.get("rules") or [],
        "scenarios": scenarios,
    }
    write_json(os.path.join(run_dir, PLAN_FILE), plan)

    counts = {k: sum(1 for s in scenarios if s["kind"] == k) for k in vt.SCENARIO_KINDS}
    print(f"plan       {os.path.join(run_dir, PLAN_FILE)}")
    print(f"project    {profile['id']} ({profile['dir']}) · environment {plan['environment']['id']} · target {profile['target']}")
    print(f"starts     {' -> '.join([d['id'] for d in plan['depends_on']] + [profile['id']])}")
    print(f"scenarios  {len(scenarios)} ({', '.join(f'{n} {k}' for k, n in counts.items() if n)})")
    print("secrets    " + (", ".join(s["env"] for s in plan["secrets"]) or "none") + " (set; values never shown)")
    for w in warnings:
        print(f"WARNING    {w}")
    print(f"result=READY run_dir={run_dir}")
    return 0


# --------------------------------------------------------------------------- #
# up / down
# --------------------------------------------------------------------------- #

def units(plan):
    """What starts, in order: the dependencies, then the project itself."""
    project = plan["project"]
    own = dict(project, vars=(plan.get("environment") or {}).get("vars") or {})
    return list(plan.get("depends_on") or []) + [own]


def unit_env(unit, environ=None):
    """Environment of a project's commands: the process wins, then `vars` of the environment of the tests file."""
    env = dict(os.environ if environ is None else environ)
    for key, value in (unit.get("vars") or {}).items():
        env.setdefault(str(key), "" if value is None else str(value))
    path = env_file_path(unit)
    if path:
        env["JARVIS_TEST_ENV_FILE"] = path
    return env


def env_file_path(unit):
    value = unit.get("env_file")
    if not value:
        return ""
    path = os.path.expanduser(value)
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(unit.get("dir") or "", path))


def command_of(unit, field):
    """The project's own command, with `{env_file}` replaced by the path of its env file."""
    cmd = unit.get(field)
    if not cmd or not isinstance(cmd, str):
        return ""
    path = env_file_path(unit)
    return cmd.replace("{env_file}", f'"{path}"' if path else "")


def probe(url, status=READY_STATUS, timeout=5):
    """True when `url` answers with the expected status."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as r:
            return r.status == status
    except urllib.error.HTTPError as e:
        return e.code == status
    except (OSError, ValueError):
        return False


def process_stamp(pid):
    """Start time of a process, as the system tells it ('' when it is gone): tells a process from another one that
    got the same number later."""
    try:
        if os.name == "nt":
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                   f"(Get-Process -Id {int(pid)} -ErrorAction Stop).StartTime.ToFileTimeUtc()"]
        else:
            cmd = ["ps", "-p", str(int(pid)), "-o", "lstart="]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def kill_tree(pid):
    """Stops a process this run started, with its children."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True, timeout=30)
        else:
            os.killpg(int(pid), signal.SIGTERM)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass


def spawn(cmd, cwd, env, log_path):
    """Starts a project's command detached from this script, with its output in a log file."""
    log = open(log_path, "ab")
    kwargs = {"cwd": cwd, "env": env, "stdout": log, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL, "shell": True}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    try:
        return subprocess.Popen(cmd, **kwargs)
    finally:
        log.close()


def run_to_end(cmd, cwd, env, log_path, timeout=COMMAND_TIMEOUT):
    """Exit code of a command that must finish (seed, down); 124 on timeout."""
    with open(log_path, "ab") as log:
        try:
            return subprocess.run(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                  shell=True, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            return 124
        except OSError:
            return 127


def wait_ready(unit, proc, sleep=time.sleep, clock=time.monotonic):
    """'' when the project answers on its `ready` address in time; otherwise the reason."""
    ready = unit.get("ready") if isinstance(unit.get("ready"), dict) else {}
    url = ready.get("url")
    if not url:
        code = proc.wait() if proc else 0
        return "" if code == 0 else f"`up` ended with exit code {code}"
    status, limit = int(ready.get("status") or READY_STATUS), int(ready.get("timeout_s") or READY_TIMEOUT)
    deadline = clock() + limit
    while True:
        if probe(url, status):
            return ""
        code = proc.poll() if proc else None
        if code not in (None, 0):
            return f"`up` ended with exit code {code} before {url} answered"
        if clock() >= deadline:
            return f"{url} did not answer {status} in {limit}s"
        sleep(2)


def start_unit(unit, run_dir, reuse, values):
    """Starts one project. Returns its record for run.json; raises Stop('FAILED') with what it left behind."""
    ident, folder = unit["id"], unit["dir"]
    log_path = os.path.join(run_dir, LOGS_DIR, f"{ident}.log")
    record = dict(unit_state(folder), id=ident, dir=folder, log=log_path, pid=None, stamp="", reused=False,
                  down=command_of(unit, "down"), env_file=unit.get("env_file"), vars=unit.get("vars") or {})
    ready = unit.get("ready") if isinstance(unit.get("ready"), dict) else {}
    if ready.get("url") and probe(ready["url"], int(ready.get("status") or READY_STATUS)):
        if not reuse:
            raise Stop("FAILED", 1, f"projects[{ident}]: {ready['url']} already answers before `up` - what runs there was "
                                    "not started with the test configuration. Stop it, or pass --reuse to use it as it is")
        record["reused"] = True
        print(f"reused     {ident} (already answering on {ready['url']})")
        return record
    env = unit_env(unit)
    cmd = command_of(unit, "up")
    proc = spawn(cmd, folder, env, log_path) if cmd else None
    if proc:
        record["pid"], record["stamp"] = proc.pid, process_stamp(proc.pid)
    reason = wait_ready(unit, proc)
    if not reason and unit.get("seed"):
        code = run_to_end(command_of(unit, "seed"), folder, env, log_path)
        reason = "" if code == 0 else f"`seed` ended with exit code {code}"
    if proc and proc.poll() is not None:
        record["pid"], record["stamp"] = None, ""   # the command ended by itself (it started a daemon): nothing to stop by pid
    if reason:
        failure = Stop("FAILED", 1, f"projects[{ident}]: {reason}\nlog        {log_path}\n{tail(log_path, values)}")
        failure.record = record
        raise failure
    print(f"up         {ident} ({record['branch']} @ {record['commit']})")
    return record


def stop_unit(record, run_dir):
    """Stops one project `up` started. True when its `down` command (if any) ended with 0."""
    if record.get("reused"):
        return True
    ok = True
    if record.get("down"):
        ok = run_to_end(record["down"], record["dir"], unit_env(record), record.get("log") or os.path.join(run_dir, LOGS_DIR, f"{record['id']}.log")) == 0
    pid = record.get("pid")
    if pid:
        stamp = process_stamp(pid)
        if stamp and stamp == record.get("stamp"):
            kill_tree(pid)
        elif stamp:
            print(f"WARNING    {record['id']}: process {pid} is not the one this run started - left alone")
    print(("down       " if ok else "WARNING    `down` failed: ") + record["id"])
    return ok


def cmd_up(args):
    paths = jp.from_args(args, PROG)
    run_dir, plan = load_plan(paths, args.task)
    state = load_run(run_dir)
    if state.get("status") == "up":
        raise Stop("FAILED", 1, f"the stack of this run is already up - run `run_acceptance.py down {args.task}` first")
    values = secret_values(plan)
    started = []
    try:
        for unit in units(plan):
            started.append(start_unit(unit, run_dir, args.reuse, values))
    except Stop as e:
        if getattr(e, "record", None):
            started.append(e.record)
        for record in reversed(started):
            stop_unit(record, run_dir)
        write_json(os.path.join(run_dir, RUN_FILE), dict(state, status="failed", started=[]))
        raise
    write_json(os.path.join(run_dir, RUN_FILE), dict(state, status="up", started=started,
                                                    up_at=datetime.datetime.now().isoformat(timespec="seconds")))
    print(f"result=UP run_dir={run_dir}")
    return 0


def cmd_down(args):
    paths = jp.from_args(args, PROG)
    run_dir, _plan = load_plan(paths, args.task)
    state = load_run(run_dir)
    started = state.get("started") or []
    if not started:
        print("nothing started by this run")
    ok = all([stop_unit(record, run_dir) for record in reversed(started)])
    write_json(os.path.join(run_dir, RUN_FILE), dict(state, status="down", started=[]))
    print(f"result={'DOWN' if ok else 'PARTIAL'} run_dir={run_dir}")
    return 0 if ok else 1


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #

def inside(path, folder):
    path, folder = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return path == folder or path.startswith(folder + os.sep)


def check_results(plan, raw, run_dir):
    """(scenarios completed with the plan, errors) of what the executor wrote."""
    errors, by_id = [], {}
    entries = raw.get("scenarios") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        return [], [f"{RESULTS_FILE}: expected an object with the list `scenarios`"]
    planned = {s["id"]: s for s in plan["scenarios"]}
    for i, entry in enumerate(entries):
        ident = str(entry.get("id") or "").strip().upper() if isinstance(entry, dict) else ""
        if ident not in planned:
            errors.append(f"scenarios[{i}]: `{ident or '?'}` is not a scenario of the plan ({', '.join(planned)})")
        elif ident in by_id:
            errors.append(f"{ident}: reported twice")
        else:
            by_id[ident] = entry
    out = []
    for ident, sc in planned.items():
        entry = by_id.get(ident) or {}
        manual = sc["kind"] == "manual"
        status = str(entry.get("status") or "").strip().lower() or ("manual" if manual else "not-run")
        if status not in STATUSES + (("manual",) if manual else ()):
            errors.append(f"{ident}.status: expected one of {', '.join(STATUSES)}, found `{status}`")
        obtained, notes = str(entry.get("obtained") or "").strip(), str(entry.get("notes") or "").strip()
        if not entry and not manual:
            notes = "no result reported"
        if manual and not notes:
            notes = sc.get("kind_note") or ""
        evidence = entry.get("evidence") or []
        if not isinstance(evidence, list) or any(not isinstance(e, str) for e in evidence):
            errors.append(f"{ident}.evidence: a list of file paths was expected")
            evidence = []
        files = []
        for rel in evidence:
            path = os.path.normpath(rel if os.path.isabs(rel) else os.path.join(run_dir, rel))
            if not inside(path, run_dir):
                errors.append(f"{ident}.evidence: {rel} is outside the folder of the run")
            elif not os.path.isfile(path):
                errors.append(f"{ident}.evidence: file not found ({rel})")
            else:
                files.append(os.path.relpath(path, run_dir).replace("\\", "/"))
        if status == "passed" and not files:
            errors.append(f"{ident}: passed without an evidence file - a scenario only passes with what proves it")
        if status in ("passed", "failed") and not obtained:
            errors.append(f"{ident}.obtained: is missing (what the system actually did)")
        if status == "not-run" and entry and not notes:
            errors.append(f"{ident}.notes: is missing (why the scenario was not executed)")
        out.append({"id": ident, "scenario": sc["scenario"], "requirement": sc["requirement"], "task": sc["task"],
                    "kind": sc["kind"], "expected": sc["expected"], "status": status, "obtained": obtained,
                    "evidence": files, "simulated": entry.get("simulated") is True, "notes": notes})
    return out, errors


def verdict_of(scenarios):
    if any(s["status"] == "failed" for s in scenarios):
        return "FAIL"
    if any(s["status"] == "not-run" for s in scenarios):
        return "INCOMPLETE"
    return "PASS"


def totals_of(scenarios):
    return {key: sum(1 for s in scenarios if s["status"] == status)
            for key, status in (("passed", "passed"), ("failed", "failed"), ("not_run", "not-run"), ("manual", "manual"))}


def evidence_html(run_dir, rel, values, t):
    path = os.path.join(run_dir, rel)
    name, ext = html.escape(os.path.basename(rel)), os.path.splitext(rel)[1].lower()
    if ext in IMAGE_EXT:
        if os.path.getsize(path) > MAX_IMAGE_BYTES:
            return f"<p class='file'>{name} - {t['too_large']}</p>"
        with open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode("ascii")
        return f"<figure><img alt='{name}' src='data:{IMAGE_EXT[ext]};base64,{data}'><figcaption>{name}</figcaption></figure>"
    if ext in TEXT_EXT:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = mask(f.read(MAX_TEXT_CHARS + 1), values)
        cut = len(text) > MAX_TEXT_CHARS
        return (f"<details><summary>{name}</summary><pre>{html.escape(text[:MAX_TEXT_CHARS])}"
                f"{' ' + t['truncated'] if cut else ''}</pre></details>")
    return f"<p class='file'>{name}</p>"


CSS = """
body{font:14px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#1f2328;margin:0;background:#f6f8fa}
main{max-width:1040px;margin:0 auto;padding:24px}
h1{font-size:22px;margin:0 0 4px} h2{font-size:16px;margin:0 0 8px}
.meta{color:#57606a;margin:0 0 16px} .meta span{margin-right:16px;white-space:nowrap}
.totals{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 20px}
.pill{border-radius:999px;padding:2px 12px;font-weight:600;font-size:12px;border:1px solid transparent}
.passed,.PASS{background:#dafbe1;color:#116329;border-color:#aceebb}
.failed,.FAIL{background:#ffebe9;color:#a40e26;border-color:#ffcecb}
.not-run,.INCOMPLETE{background:#fff8c5;color:#7d4e00;border-color:#f5e0a3}
.manual{background:#eaeef2;color:#424a53;border-color:#d0d7de}
.simulated{background:#ddf4ff;color:#0550ae;border-color:#b6e3ff}
article{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:16px;margin:0 0 16px}
article header{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 8px}
dl{display:grid;grid-template-columns:120px 1fr;gap:4px 12px;margin:0 0 8px} dt{color:#57606a} dd{margin:0;overflow-wrap:anywhere}
figure{margin:12px 0 0} img{max-width:100%;border:1px solid #d0d7de;border-radius:6px} figcaption,.file{color:#57606a;font-size:12px}
pre{background:#f6f8fa;border:1px solid #d0d7de;border-radius:6px;padding:12px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}
details{margin:8px 0 0} summary{cursor:pointer;color:#0550ae}
"""


def build_report(results, run_dir, values):
    """Self-contained HTML of a round: no external file, the images embedded."""
    t = LABELS["pt" if al.is_portuguese(results.get("language")) else "en"]
    e = html.escape
    totals = results["totals"]
    parts = [f"<!DOCTYPE html><html lang='{e(str(results.get('language') or 'en'))}'><head><meta charset='utf-8'>"
             f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
             f"<title>{e(t['title'])} - {e(results['task'])}</title><style>{CSS}</style></head><body><main>",
             f"<h1>{e(t['title'])} - {e(results['task'])}</h1>",
             "<p class='meta'>" + "".join(f"<span><b>{e(t[k])}:</b> {e(str(v))}</span>" for k, v in (
                 ("project", results["project"]), ("environment", f"{results['environment']} ({results['target']})"),
                 ("commit", results["commit"][:10]), ("round", results["round"]), ("date", results["generated_at"]))) + "</p>",
             f"<div class='totals'><span class='pill {results['verdict']}'>{e(t['verdict'])}: {e(t[results['verdict']])}</span>"
             + "".join(f"<span class='pill {status}'>{totals[key]} {e(t[status])}</span>"
                       for key, status in (("passed", "passed"), ("failed", "failed"), ("not_run", "not-run"), ("manual", "manual"))
                       if totals[key]) + "</div>"]
    for s in results["scenarios"]:
        rows = [("requirement", s["requirement"]), ("kind", s["kind"]), ("expected", s["expected"]),
                ("obtained", s["obtained"]), ("notes", s["notes"])]
        parts.append(
            f"<article><header><h2>{e(s['id'])} - {e(mask(s['scenario'], values))}</h2>"
            f"<span class='pill {s['status']}'>{e(t[s['status']])}</span>"
            + (f"<span class='pill simulated'>{e(t['simulated'])}</span>" if s["simulated"] else "") + "</header><dl>"
            + "".join(f"<dt>{e(t[k])}</dt><dd>{e(mask(str(v), values))}</dd>" for k, v in rows if v) + "</dl>"
            + "".join(evidence_html(run_dir, rel, values, t) for rel in s["evidence"]) + "</article>")
    parts.append("</main></body></html>")
    return "\n".join(parts)


def cmd_report(args):
    paths = jp.from_args(args, PROG)
    run_dir, plan = load_plan(paths, args.task)
    results_path = os.path.join(run_dir, RESULTS_FILE)
    try:
        raw = read_json(results_path)
    except (OSError, ValueError) as e:
        raise Stop("INVALID", 4, f"could not read {results_path}: {e} - the executor writes one entry per scenario there")
    scenarios, errors = check_results(plan, raw, run_dir)
    if errors:
        raise Stop("INVALID", 4, "\n".join(f"ERROR      {e}" for e in errors))

    values = secret_values(plan)
    masked = []
    evidence_dir = os.path.join(run_dir, EVIDENCE_DIR)
    for folder, _dirs, names in os.walk(evidence_dir):
        for name in names:
            if name.lower().endswith(TEXT_EXT) and mask_file(os.path.join(folder, name), values):
                masked.append(os.path.relpath(os.path.join(folder, name), run_dir).replace("\\", "/"))
    for s in scenarios:
        for field in ("obtained", "notes"):
            s[field] = mask(s[field], values)

    state = load_run(run_dir)
    rounds = state.get("rounds") or []
    head = git(plan["root"], "rev-parse", "HEAD")[1] or plan["commit"]
    results = {
        "version": 1, "task": plan["task"], "company": plan["company"], "language": plan["language"],
        "project": plan["project"]["id"], "environment": (plan.get("environment") or {}).get("id"),
        "target": plan["project"]["target"], "commit": head, "branch": plan.get("branch"),
        "round": len(rounds) + 1, "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "verdict": verdict_of(scenarios), "totals": totals_of(scenarios), "publish": plan.get("publish") or {},
        "delete_by": plan.get("delete_by"), "scenarios": scenarios,
    }
    write_json(results_path, results)
    report_path = os.path.join(run_dir, REPORT_FILE)
    with open(report_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(build_report(results, run_dir, values))
    rounds.append({"n": results["round"], "verdict": results["verdict"], "totals": results["totals"],
                   "commit": head, "at": results["generated_at"]})
    write_json(os.path.join(run_dir, RUN_FILE), dict(state, rounds=rounds))

    tot = results["totals"]
    print(f"results    {results_path}")
    print(f"report     {report_path}")
    print(f"round      {results['round']} · commit {head[:10]} · {tot['passed']} passed · {tot['failed']} failed · "
          f"{tot['not_run']} not executed · {tot['manual']} manual")
    for s in scenarios:
        if s["status"] in ("failed", "not-run"):
            print(f"{s['status'].upper():<10} {s['id']} [{s['requirement']} · {s['task']}] {s['obtained'] or s['notes']}"[:400])
    if masked:
        print(f"WARNING    a secret was found and masked in: {', '.join(masked)}")
    if os.path.getsize(report_path) > REPORT_WARN_BYTES:
        print(f"WARNING    {REPORT_FILE} has {os.path.getsize(report_path) // (1024 * 1024)} MB - it may be refused as an attachment")
    if not results["publish"].get("evidence_allowed"):
        print("WARNING    the evidence is not published to the tracker (personal data: `personal_data.env_has_real` is not "
              "false and `tracker_allows` is not true) - only the summary text goes to the card")
    print(f"result={results['verdict']} run_dir={run_dir}")
    return 0 if results["verdict"] == "PASS" else 1


# --------------------------------------------------------------------------- #

COMMANDS = {"prepare": cmd_prepare, "up": cmd_up, "down": cmd_down, "report": cmd_report}


def main(argv=None):
    p = argparse.ArgumentParser(prog="run_acceptance.py", description="Acceptance tests stage: prepares the run, starts and stops the project with its dependencies, and turns the results into evidence.")
    sub = p.add_subparsers(dest="command", required=True)
    for name, func in COMMANDS.items():
        s = sub.add_parser(name, help=(func.__doc__ or name))
        s.add_argument("task", help="Task ID (Jira key or slug)")
        jp.add_arguments(s)
        if name == "prepare":
            s.add_argument("--unattended", action="store_true", help="No person at the keyboard: an authentication that needs one blocks the run")
        if name == "up":
            s.add_argument("--reuse", action="store_true", help="Uses a project that already answers on its `ready` address, without starting or stopping it")
    args = p.parse_args(argv)
    if not os.path.isdir(args.root):
        print(f"{PROG}: project repository not found: {args.root}", file=sys.stderr)
        return 2
    try:
        return COMMANDS[args.command](args)
    except jp.PathError as e:
        print(f"{PROG}: {e}", file=sys.stderr)
        return 2
    except Stop as e:
        if e.message:
            print(e.message)
        print(f"result={e.result}")
        return e.code


if __name__ == "__main__":
    raise SystemExit(main())
