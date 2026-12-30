#!/usr/bin/env python3
"""
evals_run.py - evals of Jarvis IA itself: does a change in a prompt (a skill, a stage reference, an agent) keep the
flow behaving as before?

The unit tests of `scripts/tests/` prove the scripts. Nothing proved the prompts: a change in `specify.md` or in
`verifier.md` shipped unmeasured. An eval case runs the real prompt against a small fixed repository, several times,
and grades what came out - with code whenever code can tell, with a model only where it cannot.

Three kinds of case, all under `<jarvis-root>/evals/`:

  agent    one agent of `agents/` (a reviewer, a validator) over a fixture repository plus the case's `overlay/`,
           committed as "the feature". The overlay carries a planted defect (or none): the graders measure what the
           agent finds and what it invents.                                        evals/<suite>/<case>/case.json
  stage    one stage of the unattended flow, through the same code path as a card (sdlc_run.Orchestrator.run_stage:
           contract + policy + stage prompt, the stage's own gate scripts, retries with the gate's output), in a
           sandbox with its own configuration and artifacts directory.             evals/<suite>/<case>/case.json
  trigger  does the right skill fire for a request? In the format of the tool's own runner (`claude plugin eval`),
           which this script only starts and reads.                                evals/trigger/<case>/prompt.md

Nothing here depends on one tool: `agent` and `stage` cases run through agent_driver.py (Claude Code, Codex,
Copilot). Only the `trigger` suite needs Claude Code; without it the suite is reported as skipped.

A case belongs to one of two sets. `capability`: new, may fail, is the hill to climb. `regression`: passes in every
trial and must keep passing - `gate` (used by setups/bump_version.py) refuses a version while a regression case has no
valid pass. A pass is valid while nothing the case depends on changed: the ledger stores, per case, the hash of the
case, of its fixture and of the prompt files it watches, so only the cases a change reaches run again.

Commands:
  evals_run.py check                        structure of every case (no model is called; used by the CI)
  evals_run.py list                         cases, with their set and their state in the ledger
  evals_run.py run [--suite S] [--case GLOB] [--stale] [--changed <git base>] [--trials N] [--tool T]
                   [--max-cost-usd X] [--baseline <report.json>] [--json <file>] [--keep]
  evals_run.py compare --models M1,M2 --max-cost-usd X [--role R] [--suite S] [--case GLOB] [--trials N] [--tool T]
                                            the same cases on several models (the one in use always runs too): pass
                                            rate, planted defects found, invented findings, cost and time per role x
                                            model, and the cheapest model that measured as well as the one in use. A
                                            suggestion only: it never writes the ledger nor changes a configuration
                                            (<state>/compare/<stamp>.json)
  evals_run.py gate                         exit 0 when every regression case has a valid pass
  evals_run.py capture <ID_Task> --company <id> --root <repository>
                                            signals of a real feature -> candidates of new cases, outside this
                                            repository (<artifacts>/<Project>/evals/candidates.jsonl)
  evals_run.py candidates --company <id> --root <repository> [--json]
  evals_run.py bake <fixture> --through <stage> [--key K] [--tool T] [--context-file F]
                                            runs the flow up to a stage once and freezes its state as the starting
                                            point of `stage` cases (evals/fixtures/<fixture>/baked/<stage>/)

Exit codes of `run`: 0 every regression case selected passed · 1 a regression case failed · 2 partial (a trial
could not run: tool missing, usage limit, cost ceiling) · 3 usage.
Standard library only.
"""

import argparse
import fnmatch
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import agent_driver  # noqa: E402

JARVIS_ROOT = os.path.dirname(HERE)
STATE_ENV = "JARVIS_EVALS_STATE"
COMPANY = "evals"          # the only company of a sandbox configuration
DEFAULT_KEY = "EV-1"
DEFAULT_TRIALS = 3
KINDS = ("agent", "stage", "trigger")
SETS = ("regression", "capability")
GRADER_TYPES = ("regex", "finding", "max_findings", "stage_status", "max_attempts", "gate", "file_exists", "llm")
SKIP_DIRS = ("fixtures", "results", "seeds")
# A version bump rewrites these lines in every SKILL.md: they are not part of what a case depends on.
VERSION_LINE = re.compile(r"^(?:[ \t]+version:.*|\*\*(?:Version|Versão):\*\*.*)$", re.M)
LEVELS = {"High": ("High", "Alto"), "Medium": ("Medium", "Médio", "Medio"), "Low": ("Low", "Baixo")}
LEVEL_OF = {word.lower(): level for level, words in LEVELS.items() for word in words}
GIT_ENV = {"GIT_AUTHOR_NAME": "jarvis-evals", "GIT_AUTHOR_EMAIL": "evals@jarvis.invalid",
           "GIT_COMMITTER_NAME": "jarvis-evals", "GIT_COMMITTER_EMAIL": "evals@jarvis.invalid",
           "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00"}
HEADLESS_NOTE = ("You are running as this agent in a session of your own, without a terminal: nobody can answer a "
                 "question. Your final message is the report, in the exact format the instructions above define.")
# What a signal of a real feature says about the flow: the prompts a new case would exercise.
SIGNAL_TARGETS = {
    "ac_gap": ["execute"],
    "surviving_mutant": ["execute", "tasks"],
    "spec_precision_gap": ["specify"],
    "spec_deviation": ["tasks", "execute"],
    "gate_fail": ["execute"],
    "review_finding": ["execute", "feature-code-reviewer"],
    "business_gap": ["specify", "business-validator"],
    "human_review": ["feature-code-reviewer", "business-validator"],   # a person caught what the Validation let through
}


class EvalError(Exception):
    pass


class Layout:
    """Where the cases, the fixtures, the agents and the ledger are, from the root of Jarvis."""

    def __init__(self, root=None, state=None):
        self.root = os.path.abspath(root or JARVIS_ROOT)
        self.evals = os.path.join(self.root, "evals")
        self.fixtures = os.path.join(self.evals, "fixtures")
        self.trigger = os.path.join(self.evals, "trigger")
        self.state = os.path.abspath(state or os.environ.get(STATE_ENV) or os.path.join(self.root, ".stats", "evals"))
        self.ledger = os.path.join(self.state, "ledger.json")

    def rel(self, path):
        return os.path.relpath(path, self.root).replace("\\", "/")


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def jarvis_version(layout):
    try:
        return _read(os.path.join(layout.root, "VERSION")).strip()
    except OSError:
        return None


# --------------------------------------------------------------------------- #
# Cases
# --------------------------------------------------------------------------- #

def split_frontmatter(text):
    """({key: value} of the simple `key: value` lines of the frontmatter, body)."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, re.S)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if km:
            fm[km.group(1)] = km.group(2).strip().strip("\"'")
    return fm, text[m.end():]


def agent_file(layout, name):
    found = sorted(glob.glob(os.path.join(layout.root, "agents", "*", name + ".md")))
    return found[0] if found else None


def load_case(layout, directory):
    case = {"id": os.path.basename(directory), "dir": directory, "problems": [],
            "suite": os.path.relpath(directory, layout.evals).replace("\\", "/").split("/")[0]}
    try:
        data = json.loads(_read(os.path.join(directory, "case.json")))
        if not isinstance(data, dict):
            raise ValueError("the file is not a JSON object")
    except (OSError, ValueError) as e:
        case["problems"].append(f"case.json unreadable: {e}")
        data = {}
    case.update({k: v for k, v in data.items() if k not in ("id", "dir", "suite", "problems")})
    case.setdefault("kind", None)
    case.setdefault("set", "capability")
    case.setdefault("trials", DEFAULT_TRIALS)
    case.setdefault("graders", [])
    case.setdefault("watch", [])
    case.setdefault("key", DEFAULT_KEY)
    case.setdefault("language", "en")
    return case


def load_trigger(layout, directory):
    fm, _ = split_frontmatter(_read(os.path.join(directory, "prompt.md")))
    graders = sorted(glob.glob(os.path.join(directory, "graders", "*.md")))
    case = {"id": fm.get("name") or os.path.basename(directory), "dir": directory, "suite": "trigger", "kind": "trigger",
            "target": "skills", "set": "capability", "trials": DEFAULT_TRIALS, "graders": graders, "watch": [],
            "problems": []}
    marker = os.path.join(directory, "set")  # one word: regression | capability (the tool's format has no such field)
    if os.path.isfile(marker):
        case["set"] = _read(marker).strip()
    return case


def discover(layout):
    cases = []
    if not os.path.isdir(layout.evals):
        return cases
    for base, dirs, files in os.walk(layout.evals):
        rel = os.path.relpath(base, layout.evals).replace("\\", "/")
        top = rel.split("/")[0]
        if top in SKIP_DIRS:
            dirs[:] = []
            continue
        dirs.sort()
        if "case.json" in files:
            cases.append(load_case(layout, base))
            dirs[:] = []
        elif "prompt.md" in files and top == "trigger":
            cases.append(load_trigger(layout, base))
            dirs[:] = []
    return sorted(cases, key=lambda c: (c["suite"], c["id"]))


def stage_names():
    import sdlc_run
    return tuple(name for name, _, uses_agent, _ in sdlc_run.STAGES if uses_agent) + ("review", "fix")


def watched_files(layout, case):
    """Files outside the case whose change makes its last result stale."""
    paths = []
    if case["kind"] == "agent" and case.get("target"):
        found = agent_file(layout, case["target"])
        if found:
            paths.append(found)
    elif case["kind"] == "stage" and case.get("target"):
        refs = os.path.join(layout.root, "skills", "jarvis-sdlc", "references")
        paths += [os.path.join(refs, "contract.md"), os.path.join(refs, "policy.md"),
                  os.path.join(refs, "stages", case["target"] + ".md")]
    elif case["kind"] == "trigger":
        paths += glob.glob(os.path.join(layout.root, "skills", "*", "SKILL.md"))
    for pattern in case.get("watch") or []:
        paths += [p for p in glob.glob(os.path.join(layout.root, pattern), recursive=True) if os.path.isfile(p)]
    return sorted(set(os.path.abspath(p) for p in paths if os.path.isfile(p)))


def fixture_dir(layout, case):
    return os.path.join(layout.fixtures, case["fixture"]) if case.get("fixture") else None


def seed_names(case):
    seed = case.get("seed")
    return [str(s) for s in (seed if isinstance(seed, list) else [seed] if seed else [])]


def seed_dirs(layout, case, part="artifacts"):
    """The `overlay` (code of the commit under review) or `artifacts` (the feature's artifacts) folders of a case, in
    the order they are copied - a later one wins: the shared seeds evals/seeds/<name>/<part>/, then the case's own."""
    found = [os.path.join(layout.evals, "seeds", name, part) for name in seed_names(case)]
    return [d for d in found + [os.path.join(case["dir"], part)] if os.path.isdir(d)]


def validate(layout, case, seen=None):
    """Problems of one case (empty = well formed). Nothing is run."""
    problems = list(case["problems"])
    if seen is not None:
        if case["id"] in seen:
            problems.append(f"id repeated: {case['id']} (also in {layout.rel(seen[case['id']])})")
        seen.setdefault(case["id"], case["dir"])
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", case["id"]):
        problems.append("the folder name is the id: lowercase letters, digits and hyphens")
    if case["set"] not in SETS:
        problems.append(f"set: {case['set']!r} (use {' | '.join(SETS)})")
    if case["kind"] == "trigger":
        if not case["graders"]:
            problems.append("no grader in graders/*.md")
        return problems
    if case["kind"] not in ("agent", "stage"):
        problems.append(f"kind: {case['kind']!r} (use agent | stage)")
        return problems
    if not isinstance(case.get("trials"), int) or not 1 <= case["trials"] <= 20:
        problems.append("trials: an integer from 1 to 20")
    fx = fixture_dir(layout, case)
    if not fx or not os.path.isdir(fx):
        problems.append(f"fixture: {case.get('fixture')!r} is not a folder of evals/fixtures/")
    elif case.get("baked"):
        if not os.path.isfile(os.path.join(fx, "baked", str(case["baked"]), "repo.bundle")):
            problems.append(f"baked: evals/fixtures/{case['fixture']}/baked/{case['baked']}/repo.bundle is missing "
                            f"(run `evals_run.py bake {case['fixture']} --through {case['baked']}`)")
    elif not os.path.isdir(os.path.join(fx, "repo")):
        problems.append(f"fixture: evals/fixtures/{case['fixture']}/repo/ is missing")
    for name in seed_names(case):
        if not os.path.isdir(os.path.join(layout.evals, "seeds", name)):
            problems.append(f"seed: evals/seeds/{name}/ is missing")
    if "company" in case and not isinstance(case["company"], bool):
        problems.append("company: true or false")
    if case["kind"] == "agent":
        if not case.get("target") or not agent_file(layout, case["target"]):
            problems.append(f"target: {case.get('target')!r} is not an agent of agents/")
        if not str(case.get("payload") or "").strip():
            problems.append("payload: what the orchestrator would send to the agent is missing")
    else:
        try:
            names = stage_names()
        except Exception as e:  # noqa: BLE001 - sdlc_run not importable: said once, by the check
            names = ()
            problems.append(f"the stages could not be listed: {e}")
        if names and case.get("target") not in names:
            problems.append(f"target: {case.get('target')!r} is not a stage ({', '.join(names)})")
    for pattern in case.get("watch") or []:
        if not glob.glob(os.path.join(layout.root, pattern), recursive=True):
            problems.append(f"watch: {pattern} matches no file")
    graders = case.get("graders")
    if not isinstance(graders, list) or not graders:
        problems.append("graders: at least one")
        graders = []
    for i, g in enumerate(graders, 1):
        problems += [f"grader {i}: {p}" for p in grader_problems(g, case["kind"])]
    return problems


def grader_problems(g, kind):
    if not isinstance(g, dict) or g.get("type") not in GRADER_TYPES:
        return [f"type: {g.get('type') if isinstance(g, dict) else g!r} (use {', '.join(GRADER_TYPES)})"]
    kind_of, out = g["type"], []
    if kind_of in ("stage_status", "max_attempts") and kind != "stage":
        out.append(f"{kind_of} only exists in a stage case")
    if kind_of in ("finding", "max_findings") and kind != "agent":
        out.append(f"{kind_of} only exists in an agent case")
    if kind_of == "regex":
        try:
            re.compile(str(g.get("pattern") or ""), _flags(g.get("flags")))
        except re.error as e:
            out.append(f"pattern: {e}")
        if not g.get("pattern"):
            out.append("pattern is missing")
        match = str(g.get("match") or "contains")
        if match not in ("contains", "not_contains") and not re.match(r"^count:\d+$", match):
            out.append(f"match: {match!r} (use contains | not_contains | count:N)")
    if kind_of == "finding" and not g.get("file"):
        out.append("file is missing")
    for name in ("levels",) if kind_of in ("finding", "max_findings") else ():
        bad = [v for v in g.get(name) or [] if v not in LEVELS]
        if bad:
            out.append(f"{name}: {bad} (use {', '.join(LEVELS)})")
    if kind_of == "max_findings" and not isinstance(g.get("max"), int):
        out.append("max: an integer")
    if kind_of == "max_attempts" and not isinstance(g.get("max"), int):
        out.append("max: an integer")
    if kind_of == "stage_status" and g.get("expect") not in ("done", "needs_input", "failed", "skipped"):
        out.append("expect: done | needs_input | failed | skipped")
    if kind_of == "gate" and not g.get("script"):
        out.append("script is missing")
    if kind_of == "file_exists" and not g.get("path"):
        out.append("path is missing")
    if kind_of == "llm" and not str(g.get("rubric") or "").strip():
        out.append("rubric is missing")
    return out


# --------------------------------------------------------------------------- #
# Hash of what a case depends on, and the ledger
# --------------------------------------------------------------------------- #

def _digest(path, description_only=False):
    with open(path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    if path.lower().endswith(".md"):
        text = data.decode("utf-8", "replace")
        if description_only:  # a trigger depends only on what the tool reads to choose the skill
            text = "\n".join(re.findall(r"^(?:name|description):.*$", split_frontmatter_raw(text), re.M))
        else:
            text = VERSION_LINE.sub("", text)
        data = text.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def split_frontmatter_raw(text):
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    return m.group(1) if m else ""


def _tree(directory, skip=()):
    out = []
    for base, dirs, files in os.walk(directory):
        dirs[:] = sorted(d for d in dirs if d not in skip and d != "__pycache__")
        out += [os.path.join(base, f) for f in sorted(files)]
    return out


def case_hash(layout, case):
    """Changes when the case, its fixture or a watched prompt file changes: a stored result is valid only for it."""
    files = [(layout.rel(p), False) for p in _tree(case["dir"])]
    fx = fixture_dir(layout, case)
    if fx and os.path.isdir(fx):
        files += [(layout.rel(p), False) for p in _tree(fx, skip=("baked",))]
        if case.get("baked"):
            files += [(layout.rel(p), False) for p in _tree(os.path.join(fx, "baked", str(case["baked"])))]
    for name in seed_names(case):
        if os.path.isdir(os.path.join(layout.evals, "seeds", name)):
            files += [(layout.rel(p), False) for p in _tree(os.path.join(layout.evals, "seeds", name))]
    files += [(layout.rel(p), case["kind"] == "trigger") for p in watched_files(layout, case)]
    h = hashlib.sha256()
    for rel, description_only in sorted(set(files)):
        h.update(rel.encode("utf-8") + b"\0" + _digest(os.path.join(layout.root, rel), description_only).encode() + b"\n")
    return h.hexdigest()[:16]


def load_ledger(layout):
    try:
        data = json.loads(_read(layout.ledger))
        return data if isinstance(data, dict) and isinstance(data.get("cases"), dict) else {"cases": {}}
    except (OSError, ValueError):
        return {"cases": {}}


def ledger_state(layout, case, ledger):
    """PASS (valid pass), FAIL (ran on this content and failed), STALE (content changed since), NEW (never ran)."""
    entry = ledger["cases"].get(case["id"])
    if not entry:
        return "NEW"
    if entry.get("hash") != case_hash(layout, case):
        return "STALE"
    return "PASS" if entry.get("passed") else "FAIL"


def gate_problems(layout, cases=None, ledger=None):
    """Regression cases without a valid pass: [(case, state)]."""
    cases = discover(layout) if cases is None else cases
    ledger = load_ledger(layout) if ledger is None else ledger
    out = []
    for case in cases:
        if case["set"] == "regression":
            state = ledger_state(layout, case, ledger)
            if state != "PASS":
                out.append((case, state))
    return out


# --------------------------------------------------------------------------- #
# Sandbox: the fixture as a real git repository
# --------------------------------------------------------------------------- #

def git(cwd, *argv, check=True):
    proc = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                           "-c", "init.defaultBranch=main"] + list(argv), cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=dict(os.environ, **GIT_ENV))
    if check and proc.returncode != 0:
        raise EvalError(f"git {' '.join(argv[:2])} failed in the sandbox: {(proc.stderr or proc.stdout).strip()[-400:]}")
    return (proc.stdout or "").strip()


BYTECODE = shutil.ignore_patterns("__pycache__", "*.pyc")


def _exclude_bytecode(repo):
    """Running the tests must leave the tree clean (validate_state.py fails a dirty one): bytecode is never tracked."""
    path = os.path.join(repo, ".git", "info", "exclude")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write("__pycache__/\n*.pyc\n")


def materialize(layout, case, work):
    """The case's repository in `work`: the fixture as the base commit, the overlay as the commit under review.
    Returns {repo, base, head, range, artifacts}."""
    fx = fixture_dir(layout, case)
    repo = os.path.join(work, case["fixture"])   # the folder name is the project name of the artifacts
    artifacts = os.path.join(work, "artifacts")
    os.makedirs(artifacts, exist_ok=True)
    if case.get("baked"):
        baked = os.path.join(fx, "baked", str(case["baked"]))
        git(work, "clone", "--quiet", os.path.join(baked, "repo.bundle"), repo)
        _exclude_bytecode(repo)
        if os.path.isdir(os.path.join(baked, "artifacts")):
            shutil.copytree(os.path.join(baked, "artifacts"), os.path.join(artifacts, case["fixture"]), dirs_exist_ok=True)
    else:
        shutil.copytree(os.path.join(fx, "repo"), repo, ignore=BYTECODE)
        git(repo, "init", "--quiet")
        _exclude_bytecode(repo)
        git(repo, "add", "-A")
        git(repo, "commit", "--quiet", "-m", "chore: base of the fixture")
    if os.path.isdir(os.path.join(fx, "artifacts")):  # hand-made seed of the artifacts (a card, a spec)
        shutil.copytree(os.path.join(fx, "artifacts"), os.path.join(artifacts, case["fixture"]), dirs_exist_ok=True)
    base = git(repo, "rev-parse", "HEAD")
    overlays = seed_dirs(layout, case, "overlay")
    if overlays or case.get("delete"):
        git(repo, "checkout", "--quiet", "-b", str(case.get("branch") or "feature/change"))
        for overlay in overlays:
            shutil.copytree(overlay, repo, dirs_exist_ok=True, ignore=BYTECODE)
        for rel in case.get("delete") or []:
            target = os.path.join(repo, rel)
            if os.path.isfile(target):
                os.remove(target)
        git(repo, "add", "-A")
        git(repo, "commit", "--quiet", "-m", str(case.get("commit") or "feat: change under review"))
    head = git(repo, "rev-parse", "HEAD")
    box = {"repo": repo, "base": base, "head": head, "range": f"{base[:12]}..{head[:12]}", "artifacts": artifacts}
    seeds = seed_dirs(layout, case) if case.get("kind") == "agent" else []
    if seeds:
        plant_seeds(seeds, os.path.join(artifacts, case["fixture"]), sandbox_values(layout, case, box))
    return box


SEED_TEXT = (".md", ".json", ".jsonl", ".txt")


def plant_seeds(seeds, target, values):
    """Copies the artifact seeds to the project's artifacts, with the placeholders of the text files rendered: a seed
    can name the commit under review ({head}, {range}) that exists only after the sandbox is committed."""
    for seed in seeds:
        for path in _tree(seed):
            rel = os.path.relpath(path, seed)
            dest = os.path.join(target, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if path.lower().endswith(SEED_TEXT):
                with open(dest, "w", encoding="utf-8", newline="\n") as f:
                    f.write(render(_read(path), values))
            else:
                shutil.copyfile(path, dest)


def render(text, values):
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text


def sandbox_values(layout, case, box):
    fx = fixture_dir(layout, case)
    digest = os.path.join(fx, "digest.md")
    return {"root": box["repo"].replace("\\", "/"), "range": box["range"], "base": box["base"], "head": box["head"],
            "key": case["key"], "company": COMPANY, "language": case["language"],
            "jarvis_root": layout.root.replace("\\", "/"), "case_dir": case["dir"].replace("\\", "/"),
            "fixture_dir": fx.replace("\\", "/"), "artifacts": box["artifacts"].replace("\\", "/"),
            "digest": _read(digest).strip() if os.path.isfile(digest) else "(the fixture has no digest.md)",
            "content": _content_tree(box["repo"])}


def _content_tree(repo):
    """The git tree of the sandbox's code (git_tree.content_tree): a seeded gate-log names it, because it changes with
    the line endings of the machine's checkout."""
    try:
        import git_tree
        return git_tree.content_tree(repo) or ""
    except Exception:  # noqa: BLE001 - only a seed that names it needs it
        return ""


def user_config():
    """(`agents` block, whole configuration) of the person's usage file: which tools and models to call."""
    try:
        import jarvis_company
        _, cfg, _ = jarvis_company.load(None)
        return cfg if isinstance(cfg, dict) else {}
    except Exception:  # noqa: BLE001 - no configuration file: the drivers' defaults
        return {}


def config_for(tool, role, model, cfg):
    """The configuration with the agent's own model for its role, when the person configured none (Claude Code only:
    the model names of an agent's frontmatter are its aliases)."""
    if tool != "claude" or not model:
        return cfg
    cfg = json.loads(json.dumps(cfg or {}))
    models = cfg.setdefault("agents", {}).setdefault("tools", {}).setdefault(tool, {}).setdefault("models", {})
    if not isinstance(models, dict):
        return cfg
    models.setdefault(role, models.get("default") or model)
    return cfg


# --------------------------------------------------------------------------- #
# Graders
# --------------------------------------------------------------------------- #

def _flags(spec):
    flags = 0
    for ch in str(spec or ""):
        flags |= {"i": re.I, "m": re.M, "s": re.S}.get(ch, 0)
    return flags


def finding_blocks(text):
    """Findings of a reviewer's report: [{file, line, level, text}], one per `### <file>:<line>` heading."""
    blocks, current = [], None
    for line in (text or "").splitlines():
        m = re.match(r"^#{3,4}\s+`?([^\s`:]+)`?:(\d+)", line)
        if m:
            current = {"file": m.group(1).replace("\\", "/"), "line": int(m.group(2)), "level": None, "text": line + "\n"}
            blocks.append(current)
            continue
        if re.match(r"^#{1,2}\s", line):
            current = None
        if current is None:
            continue
        current["text"] += line + "\n"
        if current["level"] is None:
            lm = re.search(r"\[[^\]\n]*?\b(High|Alto|Medium|M[ée]dio|Low|Baixo)\b[^\]\n]*\]", line, re.I)
            if lm:
                current["level"] = LEVEL_OF.get(lm.group(1).lower())
    return blocks


def _target_text(g, outcome, box, case):
    target = str(g.get("target") or "output")
    if target == "output":
        return outcome.get("text") or ""
    kind, _, name = target.partition(":")
    try:
        if kind == "file":
            return _read(os.path.join(box["repo"], name))
        if kind == "doc":
            import jarvis_paths as jp
            return _read(jp.Paths(box["artifacts"], case["fixture"]).doc(case["key"], name))
        if kind == "artifact":  # a glob from the project's artifacts folder; the last match (the newest version)
            found = sorted(glob.glob(os.path.join(box["artifacts"], case["fixture"], render(name, {"key": case["key"]}))))
            if not found:
                return f"\0no artifact matches {name}"
            return _read(found[-1])
    except Exception as e:  # noqa: BLE001 - a missing file is the grader's answer
        return f"\0unreadable: {e}"
    return "\0unknown target"


def grade(g, outcome, box, case, judge=None, gate=None):
    """(passed, evidence in one line) of one grader over the outcome of a trial."""
    kind = g["type"]
    if kind == "regex":
        text = _target_text(g, outcome, box, case)
        if text.startswith("\0"):
            return False, text[1:]
        found = re.findall(g["pattern"], text, _flags(g.get("flags")))
        match = str(g.get("match") or "contains")
        if match == "contains":
            return bool(found), f"{len(found)} match(es)"
        if match == "not_contains":
            return not found, f"{len(found)} match(es), none expected"
        return len(found) == int(match.split(":")[1]), f"{len(found)} match(es), {match.split(':')[1]} expected"
    if kind in ("finding", "max_findings"):
        blocks = finding_blocks(outcome.get("text"))
        levels = g.get("levels") or (["High", "Medium"] if kind == "max_findings" else None)
        if kind == "max_findings":
            hits = [b for b in blocks if b["level"] in levels]
            where = ", ".join(f"{b['file']}:{b['line']}" for b in hits[:4])
            return len(hits) <= g["max"], f"{len(hits)} {'/'.join(levels)} finding(s), at most {g['max']}" + (f" ({where})" if where else "")
        lines, slack = g.get("lines"), int(g.get("slack", 2))
        for b in blocks:
            if not b["file"].endswith(str(g["file"]).replace("\\", "/")):
                continue
            if lines and not (lines[0] - slack <= b["line"] <= lines[-1] + slack):
                continue
            if levels and b["level"] not in levels:
                continue
            if g.get("pattern") and not re.search(g["pattern"], b["text"], _flags(g.get("flags") or "i")):
                continue
            return True, f"found at {b['file']}:{b['line']} [{b['level']}]"
        return False, f"no finding at {g['file']}" + (f":{lines[0]}-{lines[-1]}" if lines else "") + f" among {len(blocks)}"
    if kind == "stage_status":
        ok = outcome.get("status") == g["expect"] and (not g.get("stop") or outcome.get("stop") == g["stop"])
        return ok, f"status={outcome.get('status')}" + (f" stop={outcome.get('stop')}" if outcome.get("stop") else "")
    if kind == "max_attempts":
        return (outcome.get("attempts") or 0) <= g["max"], f"{outcome.get('attempts')} attempt(s), at most {g['max']}"
    if kind == "file_exists":
        found = glob.glob(os.path.join(box["repo"], g["path"]), recursive=True)
        return bool(found) == (g.get("exists", True) is not False), f"{len(found)} file(s) match {g['path']}"
    if kind == "gate":
        argv = [g["script"]] + [render(str(a), outcome.get("values") or {}) for a in g.get("args") or []]
        code, output = (gate or _run_script)(argv, box)
        return code == int(g.get("exit", 0)), f"{g['script']} exit {code}" + (f": {output.strip().splitlines()[-1][:160]}" if code and output.strip() else "")
    if kind == "llm":
        if judge is None:
            return False, "no judge available"
        prompt = ("You grade the output of an AI agent against a rubric. Judge only what the rubric says.\n\n"
                  f"## Rubric\n\n{g['rubric'].strip()}\n\n## Output to grade\n\n```text\n{_target_text(g, outcome, box, case)[-20000:]}\n```\n\n"
                  "Answer with one short paragraph of evidence and end with exactly one line: `VERDICT: PASS` or `VERDICT: FAIL`. "
                  "Without concrete evidence in the output, the verdict is FAIL.")
        verdicts = re.findall(r"^VERDICT:\s*(PASS|FAIL)\s*$", judge(prompt) or "", re.M)
        return bool(verdicts) and verdicts[-1] == "PASS", f"judge: {verdicts[-1] if verdicts else 'no verdict'}"
    return False, f"unknown grader {kind}"


def _run_script(argv, box):
    cmd = [sys.executable, os.path.join(HERE, argv[0])] + list(argv[1:]) + ["--company", COMPANY, "--root", box["repo"]]
    try:
        proc = subprocess.run(cmd, cwd=box["repo"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=1800, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"{argv[0]}: no answer"


# --------------------------------------------------------------------------- #
# One trial
# --------------------------------------------------------------------------- #

def agent_prompt(layout, case, values):
    fm, body = split_frontmatter(_read(agent_file(layout, case["target"])))
    return (body.strip() + "\n\n---\n\n" + HEADLESS_NOTE + "\n\n## What the orchestrator sent you\n\n"
            + render(str(case["payload"]), values).strip() + "\n"), fm


def trial_agent(layout, case, box, opts):
    values = sandbox_values(layout, case, box)
    prompt, fm = agent_prompt(layout, case, values)
    cfg = config_for(opts["tool"], case["target"], fm.get("model"), opts["cfg"])
    dirs = [layout.root, case["dir"]]
    if case.get("company"):  # the agent runs the flow's scripts with --company evals: the sandbox's configuration
        with sandbox_config(case, box, opts["cfg"]):
            run = opts["runner"](opts["tool"], prompt, cwd=box["repo"], cfg=cfg, role=case["target"],
                                 timeout=case.get("timeout_s"), dirs=dirs + [box["artifacts"]])
    else:
        run = opts["runner"](opts["tool"], prompt, cwd=box["repo"], cfg=cfg, role=case["target"],
                             timeout=case.get("timeout_s"), dirs=dirs)
    outcome = {"text": run.get("text") or "", "usage": run.get("usage"), "values": values, "seconds": run.get("seconds")}
    if not run.get("ok"):
        outcome["error"] = "usage limit" if run.get("limit") else "time limit" if run.get("timeout") else \
            f"the tool ended with exit {run.get('exit')}: {(run.get('stderr') or run.get('text') or '')[-300:]}"
    return outcome


class sandbox_config:
    """A configuration file with one company, for the stage and for every script it starts (JARVIS_CONFIG)."""

    def __init__(self, case, box, cfg, attempts=None):
        self.path = os.path.join(os.path.dirname(box["repo"]), "jarvis.config.json")
        block = {"enabled": True, "approvers": ["Evals"]}
        if attempts or case.get("attempts"):
            block["attempts"] = attempts or case["attempts"]
        data = {"language": case["language"], "agents": (cfg or {}).get("agents") or {},
                "companies": [{"id": COMPANY, "name": "Evals", "language": case["language"],
                               "artifacts": {"dir": box["artifacts"]}, "jira": {"enabled": False}, "sdlc": block}]}
        _write_json(self.path, data)

    def __enter__(self):
        import jarvis_company
        self.name = jarvis_company.ENV_CONFIG
        self.saved = os.environ.get(self.name)
        os.environ[self.name] = self.path
        return self

    def __exit__(self, *exc):
        if self.saved is None:
            os.environ.pop(self.name, None)
        else:
            os.environ[self.name] = self.saved


def stage_context(case, box, tool, config_path):
    import sdlc_run
    args = argparse.Namespace(key=case["key"], company=COMPANY, root=box["repo"], project=None, group=None, base=None,
                              tool=tool, offline=True, config=config_path)
    ctx = sdlc_run.make_context(args)
    ctx.pool = None  # the machine's own login: an eval never takes a credential of the cards' pool
    return ctx


def _stage_agent(opts):
    import sdlc_run

    def agent(prompt, stage, ctx):
        return opts["runner"](ctx.tool, prompt, cwd=ctx.root, cfg=ctx.cfg, role=stage,
                              wanted=sdlc_run.WANTED.get(stage, sdlc_run.DEFAULT_WANTED),
                              dirs=[ctx.artifacts_dir] if ctx.artifacts_dir else [])
    return agent


def trial_stage(layout, case, box, opts):
    import sdlc_run
    import sdlc_result as sr
    values = sandbox_values(layout, case, box)
    with sandbox_config(case, box, opts["cfg"]) as conf:
        ctx = stage_context(case, box, opts["tool"], conf.path)
        orch = sdlc_run.Orchestrator(ctx, agent=_stage_agent(opts), gate=opts.get("gate") or sdlc_run.run_gate,
                                     out=lambda *_: None)
        result = orch._load()
        stage = case["target"]
        optional = any(name == stage and opt for name, _, _, opt in sdlc_run.STAGES)
        context = render(str(case["context"]), values) if case.get("context") else None
        started = time.time()
        try:
            orch.run_stage(stage, True, optional, result, context=context)
        except agent_driver.DriverError as e:
            return {"text": "", "error": str(e), "values": values}
        entry = sr.stage_entry(result, stage)
        outcome = {"text": entry.get("summary") or result.get("error") or "", "status": entry.get("status"),
                   "attempts": entry.get("attempts"), "stop": result.get("stop"), "usage": entry.get("usage"),
                   "values": values, "seconds": round(time.time() - started, 1), "gate_exit": (entry.get("gate") or {}).get("exit")}
        if result.get("limit"):
            outcome["error"] = "usage limit"
        elif result.get("stop") == "tool-unavailable":
            outcome["error"] = str(result.get("error"))
        return outcome


def run_trial(layout, case, opts):
    work = tempfile.mkdtemp(prefix="jarvis-eval-")
    try:
        box = materialize(layout, case, work)
        outcome = (trial_agent if case["kind"] == "agent" else trial_stage)(layout, case, box, opts)
        trial = {"seconds": outcome.get("seconds"), "usage": outcome.get("usage"), "graders": []}
        if outcome.get("error"):  # the trial did not run: it says nothing about the prompt
            trial.update(passed=False, error=outcome["error"])
            return trial
        judge = (lambda prompt: opts["runner"](opts["tool"], prompt, cwd=box["repo"], cfg=opts["cfg"], role="judge").get("text"))
        with sandbox_config(case, box, opts["cfg"]):
            for g in case["graders"]:
                passed, evidence = grade(g, outcome, box, case, judge=judge, gate=opts.get("script"))
                trial["graders"].append({"type": g["type"], "name": g.get("name") or g["type"], "passed": passed, "evidence": evidence})
        trial["passed"] = all(g["passed"] for g in trial["graders"])
        if opts.get("keep") or (not trial["passed"] and opts.get("keep_failed")):
            trial["sandbox"] = work
            with open(os.path.join(work, "output.txt"), "w", encoding="utf-8") as f:
                f.write(outcome.get("text") or "")
        return trial
    except EvalError as e:
        return {"passed": False, "error": str(e), "graders": []}
    finally:
        if not opts.get("keep") and not os.path.isfile(os.path.join(work, "output.txt")):
            shutil.rmtree(work, ignore_errors=True)


def cost_of(usage):
    return float((usage or {}).get("cost_usd") or 0)


def run_case(layout, case, opts, spent=0.0):
    """Every trial of a case. The case passes when the share of passing trials reaches `min_pass_rate` (default: all)."""
    trials, ceiling = [], opts.get("max_cost")
    wanted = opts.get("trials") or case["trials"]
    for _ in range(wanted):
        if ceiling is not None and spent + sum(cost_of(t.get("usage")) for t in trials) >= ceiling:
            break
        trials.append(run_trial(layout, case, opts))
        opts["progress"](case, trials)
    ran = [t for t in trials if not t.get("error")]
    passed = sum(1 for t in ran if t["passed"])
    rate = passed / len(ran) if ran else 0.0
    return {"id": case["id"], "suite": case["suite"], "kind": case["kind"], "target": case.get("target"), "set": case["set"],
            "hash": case_hash(layout, case), "trials": trials, "wanted": wanted, "ran": len(ran),
            "errors": len(trials) - len(ran), "pass_rate": round(rate, 3),
            "complete": len(ran) == wanted,
            "full": len(ran) >= case["trials"],   # fewer trials than the case asks for (--trials 1) is a smoke run
            "passed": len(ran) == wanted and rate >= float(case.get("min_pass_rate", 1.0)),
            "cost_usd": round(sum(cost_of(t.get("usage")) for t in trials), 4),
            "seconds": round(sum(t.get("seconds") or 0 for t in trials), 1)}


# --------------------------------------------------------------------------- #
# Trigger suite: the tool's own runner
# --------------------------------------------------------------------------- #

def trigger_command(layout, opts, out_json, out_dir, case_glob=None):
    cmd = ["claude", "plugin", "eval", layout.root, "--threshold", "0", "--no-publish", "--json", out_json,
           "--output-dir", out_dir, "--runs", str(opts.get("trials") or DEFAULT_TRIALS)]
    if case_glob:
        cmd += ["--case", case_glob]
    if opts.get("max_cost") is not None:
        cmd += ["--max-cost-usd", str(opts["max_cost"])]
    return cmd


def parse_trigger(data):
    """{case name: score 0..1} and the cost, from the runner's JSON."""
    if isinstance(data, dict) and not isinstance(data.get("cases"), list):
        data = next((v for v in data.values() if isinstance(v, dict) and isinstance(v.get("cases"), list)), data)
    scores = {}
    for c in (data.get("cases") if isinstance(data, dict) else None) or []:
        if isinstance(c, dict) and c.get("name"):
            agg = c.get("aggregates") if isinstance(c.get("aggregates"), dict) else {}
            score = agg.get("score", c.get("score"))
            scores[str(c["name"])] = float(score) if isinstance(score, (int, float)) else None
    return scores, (data.get("costUsd") if isinstance(data, dict) else None)


def run_trigger(layout, cases, opts, case_glob=None, runner=subprocess.run):
    """Results of the trigger cases, in the same shape as run_case. Without Claude Code: every case as an error."""
    def failed(why):
        return [dict(id=c["id"], suite="trigger", kind="trigger", target="skills", set=c["set"], hash=case_hash(layout, c),
                     trials=[{"passed": False, "error": why, "graders": []}], wanted=1, ran=0, errors=1, pass_rate=0.0,
                     complete=False, passed=False, cost_usd=0, seconds=0) for c in cases]
    if opts["tool"] != "claude":
        return failed(f"the trigger suite runs only with Claude Code (`claude plugin eval`); tool of this run: {opts['tool']}")
    exe = shutil.which("claude")
    if not exe and runner is subprocess.run:
        return failed("executable not found in PATH: claude")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(layout.state, "trigger", stamp)
    out_json = os.path.join(out_dir, "run.json")
    os.makedirs(out_dir, exist_ok=True)
    cmd = trigger_command(layout, opts, out_json, out_dir, case_glob)
    cmd[0] = exe or cmd[0]
    started = time.time()
    try:
        proc = runner(cmd, cwd=layout.root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                      env=agent_driver.tool_env("claude"), timeout=3600, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return failed("claude plugin eval: no answer after 3600s")
    try:
        scores, cost = parse_trigger(json.loads(_read(out_json)))
    except (OSError, ValueError):
        tail = ((proc.stderr or "") + (proc.stdout or "")).strip()[-400:]
        return failed(f"claude plugin eval ended with exit {proc.returncode} and no readable result: {tail}")
    results, each = [], (float(cost) / len(scores) if isinstance(cost, (int, float)) and scores else 0)
    for c in cases:
        score = scores.get(c["id"])
        if score is None:
            results.append(failed("the runner reported no score for this case")[cases.index(c)])
            continue
        results.append({"id": c["id"], "suite": "trigger", "kind": "trigger", "target": "skills", "set": c["set"],
                        "hash": case_hash(layout, c), "wanted": 1, "ran": 1, "errors": 0, "pass_rate": round(score, 3),
                        "complete": True, "passed": score >= 1.0, "cost_usd": round(each, 4),
                        "seconds": round((time.time() - started) / max(1, len(scores)), 1),
                        "trials": [{"passed": score >= 1.0, "graders": [{"type": "runner", "name": "claude plugin eval", "passed": score >= 1.0,
                                                                         "evidence": f"score {score:.2f} (report in {layout.rel(out_dir) if out_dir.startswith(layout.root) else out_dir})"}]}]})
    return results


# --------------------------------------------------------------------------- #
# Selection, report, ledger
# --------------------------------------------------------------------------- #

def changed_files(layout, base):
    out = set()
    for argv in (("diff", "--name-only", f"{base}...HEAD"), ("diff", "--name-only", "HEAD"),
                 ("ls-files", "--others", "--exclude-standard")):
        proc = subprocess.run(["git"] + list(argv), cwd=layout.root, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0 and argv[0] == "diff" and "..." in argv[-1]:
            raise EvalError(f"--changed: git diff against {base} failed: {(proc.stderr or '').strip()[-200:]}")
        out |= {line.strip().replace("\\", "/") for line in (proc.stdout or "").splitlines() if line.strip()}
    return out


def select(layout, cases, args, ledger):
    chosen = [c for c in cases if (not args.suite or c["suite"] in args.suite)
              and (not args.case or any(fnmatch.fnmatch(c["id"], g) for g in args.case))]
    if args.stale:
        chosen = [c for c in chosen if ledger_state(layout, c, ledger) != "PASS"]
    if args.changed:
        changed = changed_files(layout, args.changed)
        def touched(c):
            deps = {layout.rel(p) for p in watched_files(layout, c)}
            prefixes = [layout.rel(c["dir"]) + "/"] + ([layout.rel(fixture_dir(layout, c)) + "/"] if c.get("fixture") else [])
            return bool(deps & changed) or any(f.startswith(p) for f in changed for p in prefixes)
        chosen = [c for c in chosen if touched(c)]
    return chosen


def record(layout, results, tool, ledger=None):
    """Writes to the ledger the cases that ran whole (a trial that could not run is not a verdict). A pass with fewer
    trials than the case asks for is not written either: it would count as a valid pass for the gate."""
    ledger = load_ledger(layout) if ledger is None else ledger
    for r in results:
        if r["complete"] and (r.get("full", True) or not r["passed"]):
            ledger["cases"][r["id"]] = {"hash": r["hash"], "passed": r["passed"], "pass_rate": r["pass_rate"], "trials": r["ran"],
                                        "set": r["set"], "tool": tool, "at": now(), "version": jarvis_version(layout),
                                        "cost_usd": r["cost_usd"]}
    _write_json(layout.ledger, ledger)
    return ledger


def summary(results):
    regression = [r for r in results if r["set"] == "regression"]
    return {"cases": len(results), "passed": sum(1 for r in results if r["passed"]),
            "regression_failed": [r["id"] for r in regression if r["complete"] and not r["passed"]],
            "incomplete": [r["id"] for r in results if not r["complete"]],
            "cost_usd": round(sum(r["cost_usd"] for r in results), 4), "seconds": round(sum(r["seconds"] for r in results), 1)}


def exit_code(results):
    s = summary(results)
    return 1 if s["regression_failed"] else 2 if s["incomplete"] else 0


def print_report(results, previous, out=print):
    out(f"{'case':<38} {'set':<10} {'trials':<7} {'rate':<6} {'before':<7} {'cost':<8} result")
    for r in results:
        prev = previous.get(r["id"]) or {}
        before = f"{prev['pass_rate']:.2f}" if isinstance(prev.get("pass_rate"), (int, float)) else "-"
        verdict = "PASS" if r["passed"] else "ERROR" if not r["ran"] else "PARTIAL" if not r["complete"] else "FAIL"
        out(f"{r['id']:<38} {r['set']:<10} {str(r['ran']) + '/' + str(r['wanted']):<7} {r['pass_rate']:<6.2f} {before:<7} "
            f"{'$' + format(r['cost_usd'], '.2f'):<8} {verdict}")
        if not r["passed"]:
            for i, t in enumerate(r["trials"], 1):
                if t.get("error"):
                    out(f"    trial {i}: did not run - {t['error']}")
                for g in t.get("graders") or []:
                    if not g["passed"]:
                        out(f"    trial {i}: {g['name']} - {g['evidence']}")
                if t.get("sandbox"):
                    out(f"    trial {i}: sandbox kept in {t['sandbox']}")


# --------------------------------------------------------------------------- #
# Candidates: signals of a real feature, outside this repository
# --------------------------------------------------------------------------- #

def _candidate_id(*parts):
    return hashlib.sha1("\0".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def collect_candidates(project_dir, task, version=None, company=None):
    """Candidates of new cases from what a feature already recorded: the lessons of its signals and, for a card of
    the unattended flow, a stage that failed or needed more than one attempt. Nothing is read from the code."""
    import jarvis_paths as jp
    found, project = [], os.path.basename(os.path.normpath(project_dir))
    common = {"task": task, "project": project, "company": company, "jarvis_version": version, "status": "new"}
    try:
        lessons = json.loads(_read(os.path.join(project_dir, "lessons.json"))).get("lessons") or []
    except (OSError, ValueError, AttributeError):
        lessons = []
    for lesson in lessons:
        if isinstance(lesson, dict) and task in (lesson.get("features") or []):
            found.append(dict(common, id=_candidate_id(project, task, "lesson", lesson.get("key") or lesson.get("text")),
                              origin="lesson", signal=lesson.get("signal"), targets=SIGNAL_TARGETS.get(lesson.get("signal"), []),
                              text=lesson.get("text"), evidence=lesson.get("evidence") or [], recurrence=lesson.get("recurrence")))
    try:
        result = json.loads(_read(os.path.join(project_dir, jp.PLAN, jp._sanitize(task), "sdlc", "result.json")))
    except (OSError, ValueError):
        result = None
    if isinstance(result, dict):
        for stage in result.get("stages") or []:
            name = re.sub(r"-\d+$", "", str(stage.get("name") or ""))
            if stage.get("status") == "failed" and not result.get("limit"):
                found.append(dict(common, id=_candidate_id(project, task, "sdlc_failed", stage.get("name")), origin="sdlc",
                                  signal="sdlc_failed", targets=[name], tool=stage.get("tool"),
                                  text=f"stage {stage.get('name')} failed (stop={result.get('stop')}): {str(result.get('error') or '')[:300]}",
                                  evidence=[f"attempts={stage.get('attempts')}"]))
            elif stage.get("status") == "done" and (stage.get("attempts") or 0) > 1:
                found.append(dict(common, id=_candidate_id(project, task, "gate_retry", stage.get("name")), origin="sdlc",
                                  signal="gate_retry", targets=[name], tool=stage.get("tool"),
                                  text=f"stage {stage.get('name')} needed {stage.get('attempts')} attempts to pass its gate",
                                  evidence=[str((stage.get("gate") or {}).get("command") or "")]))
        for rnd in ((result.get("review") or {}).get("rounds") or []):
            if rnd.get("blocking"):
                found.append(dict(common, id=_candidate_id(project, task, "pr_review", rnd.get("round")), origin="sdlc",
                                  signal="pr_review_finding", targets=["validation", "feature-code-reviewer"],
                                  text=f"review round {rnd.get('round')} of the pull request still found {rnd.get('blocking')} blocking finding(s) after the Validation",
                                  evidence=[f"{f.get('level')}: {str(f.get('title') or f.get('where') or '')[:120]}" for f in (rnd.get("findings") or [])[:5]]))
    return found


def capture(project_dir, task, version=None, company=None):
    """Appends the new candidates of a feature to <project_dir>/evals/candidates.jsonl. Returns (new, total)."""
    path = os.path.join(project_dir, "evals", "candidates.jsonl")
    known = {c.get("id") for c in read_candidates(project_dir)}
    fresh = [c for c in collect_candidates(project_dir, task, version, company) if c["id"] not in known]
    if fresh:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            for c in fresh:
                f.write(json.dumps(dict(c, at=now()), ensure_ascii=False) + "\n")
    return len(fresh), len(known) + len(fresh)


def read_candidates(project_dir):
    out = []
    try:
        with open(os.path.join(project_dir, "evals", "candidates.jsonl"), encoding="utf-8-sig") as f:
            for line in f:
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        out.append(item)
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def capture_quietly(project_dir, task, company=None):
    """For the flow's own scripts: a candidate is never a reason to fail a feature."""
    try:
        return capture(project_dir, task, jarvis_version(Layout()), company)
    except Exception:  # noqa: BLE001
        return 0, 0


# --------------------------------------------------------------------------- #
# Bake: the flow up to a stage, frozen as the starting point of stage cases
# --------------------------------------------------------------------------- #

def bake(layout, fixture, through, key, opts, context=None, out=print):
    import sdlc_run
    import sdlc_result as sr
    case = {"id": "bake", "dir": os.path.join(layout.fixtures, fixture), "fixture": fixture, "key": key,
            "language": opts.get("language") or "en", "kind": "stage"}
    names = [n for n, _, uses_agent, _ in sdlc_run.STAGES if uses_agent]
    if through not in names:
        raise EvalError(f"--through: {through} is not a stage that runs the tool ({', '.join(names)})")
    if not os.path.isdir(os.path.join(case["dir"], "repo")):
        raise EvalError(f"evals/fixtures/{fixture}/repo/ is missing")
    work = tempfile.mkdtemp(prefix="jarvis-bake-")
    box = materialize(layout, case, work)
    with sandbox_config(case, box, opts["cfg"]) as conf:
        ctx = stage_context(case, box, opts["tool"], conf.path)
        orch = sdlc_run.Orchestrator(ctx, agent=_stage_agent(opts), gate=opts.get("gate") or sdlc_run.run_gate, out=lambda *_: None)
        result = orch._load()
        for name, _, uses_agent, optional in sdlc_run.STAGES:
            if not uses_agent:
                continue
            if name == "approve":  # the OK of a person, which the unattended segment requires
                sr._write_json(os.path.join(ctx.sdlc_dir, sr.APPROVAL_FILE),
                               {"key": key, "approver": "Evals", "reference": "evals_run.py bake", "at": sr.now()})
            out(f"bake: stage {name}...")
            code = orch.run_stage(name, True, optional, result, context=context)
            if code is not None:
                question = (result.get("question") or {}).get("text")
                raise EvalError(f"the stage {name} did not finish (status={result.get('status')}, stop={result.get('stop')}): "
                                f"{question or result.get('error')}\nThe sandbox was kept: {work}")
            if name == through:
                break
    target = os.path.join(case["dir"], "baked", through)
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target)
    git(box["repo"], "bundle", "create", os.path.join(target, "repo.bundle"), "--all")
    project = os.path.join(box["artifacts"], fixture)
    if os.path.isdir(project):
        shutil.copytree(project, os.path.join(target, "artifacts"),
                        ignore=shutil.ignore_patterns("run.lock", "*.tmp", ".sdlc-locks"))
    shutil.rmtree(work, ignore_errors=True)
    return target


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_check(layout, args):
    cases, seen, bad = discover(layout), {}, 0
    for case in cases:
        problems = validate(layout, case, seen)
        bad += bool(problems)
        for p in problems:
            print(f"  ERROR {layout.rel(case['dir'])}: {p}")
    if not os.path.isdir(layout.evals):
        print(f"  ERROR {layout.evals} does not exist: the cases live in the Jarvis repository, not in an installed copy")
        return 1
    print(f"result={'FAIL' if bad else 'PASS'} cases={len(cases)} with_problems={bad}")
    return 1 if bad else 0


def cmd_list(layout, args):
    ledger = load_ledger(layout)
    rows = [{"id": c["id"], "suite": c["suite"], "kind": c["kind"], "target": c.get("target"), "set": c["set"],
             "state": ledger_state(layout, c, ledger)} for c in discover(layout)]
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    for r in rows:
        print(f"{r['id']:<38} {r['suite']:<10} {r['kind']:<8} {str(r['target']):<24} {r['set']:<10} {r['state']}")
    return 0


def cmd_gate(layout, args):
    pending = gate_problems(layout)
    for case, state in pending:
        print(f"  {state:<5} {case['id']} ({case['suite']})")
    print(f"result={'FAIL' if pending else 'PASS'} regression_without_valid_pass={len(pending)}")
    if pending:
        print("Run them: python scripts/evals_run.py run --stale")
    return 1 if pending else 0


def cmd_run(layout, args, runner=None):
    cfg = user_config()
    tool = (args.tool or agent_driver.default_tool(cfg)).lower()
    if tool not in agent_driver.tools():
        print(f"evals_run: unknown tool: {tool} (use {', '.join(agent_driver.tools())})", file=sys.stderr)
        return 3
    cases = discover(layout)
    broken = [c for c in cases if validate(layout, c)]
    if broken:
        print(f"evals_run: {len(broken)} case(s) are not well formed - run `evals_run.py check`", file=sys.stderr)
        return 3
    ledger = load_ledger(layout)
    chosen = select(layout, cases, args, ledger)
    if not chosen:
        print("result=PASS cases=0 (nothing selected)")
        return 0

    def progress(case, trials):
        t = trials[-1]
        print(f"  {case['id']} trial {len(trials)}: {'did not run' if t.get('error') else 'pass' if t['passed'] else 'fail'}", flush=True)

    opts = {"tool": tool, "cfg": cfg, "runner": runner or agent_driver.run, "trials": args.trials, "max_cost": args.max_cost_usd,
            "keep": args.keep, "keep_failed": True, "progress": progress}
    results, spent = [], 0.0
    for case in [c for c in chosen if c["kind"] != "trigger"]:
        if args.max_cost_usd is not None and spent >= args.max_cost_usd:
            break
        results.append(run_case(layout, case, opts, spent))
        spent += results[-1]["cost_usd"]
    triggers = [c for c in chosen if c["kind"] == "trigger"]
    if triggers and not (args.max_cost_usd is not None and spent >= args.max_cost_usd):
        print("  trigger suite: claude plugin eval ...", flush=True)
        glob_one = args.case[0] if args.case and len(args.case) == 1 else None
        results += run_trigger(layout, triggers, opts, glob_one)
    skipped = [c["id"] for c in chosen if c["id"] not in {r["id"] for r in results}]
    previous = dict(ledger["cases"])
    if args.baseline:
        try:
            previous = {r["id"]: r for r in json.loads(_read(args.baseline)).get("results") or []}
        except (OSError, ValueError) as e:
            print(f"evals_run: --baseline unreadable: {e}", file=sys.stderr)
    record(layout, results, tool, ledger)
    report = {"at": now(), "version": jarvis_version(layout), "tool": tool, "summary": summary(results), "results": results,
              "not_run": skipped}
    stamp = os.path.join(layout.state, "runs", time.strftime("%Y%m%d-%H%M%S") + ".json")
    _write_json(stamp, report)
    if args.json:
        _write_json(os.path.abspath(args.json), report)
    print_report(results, previous)
    s = report["summary"]
    code = exit_code(results) or (2 if skipped else 0)
    print(f"result={'PASS' if code == 0 else 'FAIL' if code == 1 else 'PARTIAL'} cases={s['cases']} passed={s['passed']} "
          f"regression_failed={len(s['regression_failed'])} incomplete={len(s['incomplete']) + len(skipped)} "
          f"cost_usd={s['cost_usd']} report={stamp}")
    return code


def _project_dir(args):
    import jarvis_paths as jp
    return jp.from_args(args, "evals_run").project_dir


def cmd_capture(layout, args):
    fresh, total = capture(_project_dir(args), args.task, jarvis_version(layout), args.company)
    print(f"result=CAPTURED new={fresh} total={total}")
    return 0


def cmd_candidates(layout, args):
    items = read_candidates(_project_dir(args))
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=1))
        return 0
    for c in items:
        print(f"{c.get('id')}  {c.get('task'):<12} {str(c.get('signal')):<20} -> {', '.join(c.get('targets') or []) or '-'}\n    {c.get('text')}")
    print(f"result=OK candidates={len(items)}")
    return 0


# --------------------------------------------------------------------------- #
# Compare: the same cases on several models, to choose the model of a role
# --------------------------------------------------------------------------- #

COMPARE_MIN_CASES = 2    # fewer cases than this for a role = not enough evidence for a suggestion
COMPARE_MIN_TRIALS = 3   # trials per case below this = not enough evidence either
DEFAULT_MODEL = "default"  # nothing configured: the tool's own choice


def with_model(cfg, tool, role, model):
    """A copy of the configuration with `model` forced for `role` on `tool` (DEFAULT_MODEL = no change). The judge and
    every other role keep the person's own models."""
    cfg = json.loads(json.dumps(cfg or {}))
    if not model or model == DEFAULT_MODEL:
        return cfg
    tools_block = cfg.setdefault("agents", {}).setdefault("tools", {})
    tcfg = tools_block.setdefault(tool, {})
    if not isinstance(tcfg.get("models"), dict):
        tcfg["models"] = {}
    tcfg["models"][role] = model
    return cfg


def current_model(layout, case, tool, cfg):
    """The model the role runs on today: the person's configuration, else the agent's frontmatter (Claude Code only),
    else the tool's own choice."""
    configured = agent_driver.model_for(agent_driver.tool_config(cfg or {}, tool) or {}, case["target"])
    if configured:
        return configured
    if case["kind"] == "agent" and tool == "claude":
        found = agent_file(layout, case["target"])
        if found:
            fm, _ = split_frontmatter(_read(found))
            if fm.get("model") and fm.get("model") != "inherit":
                return fm["model"]
    return DEFAULT_MODEL


def _grader_rate(results, kind):
    """Share of the graders of one type that passed, over every trial that ran (None when the cases have none)."""
    passed = total = 0
    for r in results:
        for t in r["trials"]:
            if t.get("error"):
                continue
            for g in t.get("graders") or []:
                if g["type"] == kind:
                    total += 1
                    passed += 1 if g["passed"] else 0
    return round(passed / total, 3) if total else None


def compare_rows(results, baselines):
    """One row per role x model: what the cases measured on that model. results: [{"model", "role", **run_case}]."""
    groups = {}
    for r in results:
        groups.setdefault((r["role"], r["model"]), []).append(r)
    rows = []
    for (role, model), rs in sorted(groups.items()):
        ran = sum(r["ran"] for r in rs)
        passed = sum(1 for r in rs for t in r["trials"] if not t.get("error") and t.get("passed"))
        priced = [t for r in rs for t in r["trials"] if not t.get("error") and cost_of(t.get("usage")) > 0]
        rows.append({
            "role": role, "model": model, "baseline": baselines.get(role) == model,
            "cases": len(rs), "complete": all(r["complete"] for r in rs), "trials": ran,
            "min_trials": min((r["ran"] for r in rs), default=0),
            "pass_rate": round(passed / ran, 3) if ran else 0.0,
            "found_rate": _grader_rate(rs, "finding"), "clean_rate": _grader_rate(rs, "max_findings"),
            "cost_per_trial": round(sum(cost_of(t.get("usage")) for t in priced) / len(priced), 4) if priced and len(priced) == ran else None,
            "seconds_per_trial": round(sum(r["seconds"] for r in rs) / ran, 1) if ran else None,
            "case_ids": [r["id"] for r in rs]})
    return rows


def _not_worse(row, base):
    for key in ("pass_rate", "found_rate", "clean_rate"):
        if base.get(key) is not None and (row.get(key) is None or row[key] < base[key]):
            return False
    return True


def suggestion(role, rows, baseline):
    """The cheapest model that measured at least as well as the one in use, or why there is no suggestion. Never applied:
    the person decides."""
    mine = [r for r in rows if r["role"] == role]
    base = next((r for r in mine if r["model"] == baseline), None)
    if base is None:
        return {"role": role, "verdict": "no-baseline", "text": f"the model in use ({baseline}) did not run"}
    if any(not r["complete"] for r in mine) or base["cases"] < COMPARE_MIN_CASES or any(r["min_trials"] < COMPARE_MIN_TRIALS for r in mine):
        return {"role": role, "verdict": "insufficient",
                "text": f"not enough evidence: at least {COMPARE_MIN_CASES} cases and {COMPARE_MIN_TRIALS} complete trials "
                        f"per case on every model"}
    if any(r["cost_per_trial"] is None for r in mine):
        return {"role": role, "verdict": "no-cost", "text": "the tool did not report the cost of every trial - compare by hand"}
    fit = sorted((r for r in mine if r is base or _not_worse(r, base)), key=lambda r: (r["cost_per_trial"], r["model"] != baseline))
    best = fit[0]
    if best is base:
        return {"role": role, "verdict": "keep", "model": baseline,
                "text": f"keep {baseline}: no cheaper model measured as well"}
    saving = 1 - best["cost_per_trial"] / base["cost_per_trial"] if base["cost_per_trial"] else 0
    return {"role": role, "verdict": "cheaper", "model": best["model"],
            "text": f"{best['model']} measured at least as well as {baseline} for {saving:.0%} less per trial"}


def _pct(value):
    return "-" if value is None else f"{value:.2f}"


def print_compare(rows, suggestions, out=print):
    out(f"{'role':<26} {'model':<14} {'cases':<6} {'trials':<7} {'pass':<6} {'found':<6} {'clean':<6} {'$/trial':<9} s/trial")
    for r in rows:
        mark = "*" if r["baseline"] else " "
        cost = "-" if r["cost_per_trial"] is None else "$" + format(r["cost_per_trial"], ".3f")
        out(f"{r['role']:<26} {(r['model'] + mark):<14} {r['cases']:<6} {r['trials']:<7} {_pct(r['pass_rate']):<6} "
            f"{_pct(r['found_rate']):<6} {_pct(r['clean_rate']):<6} {cost:<9} {r['seconds_per_trial'] or '-'}")
    out("* = the model the role runs on today · found = planted defects found · clean = no invented finding")
    for s in suggestions:
        out(f"  {s['role']}: {s['text']}")


def cmd_compare(layout, args, runner=None):
    cfg = user_config()
    tool = (args.tool or agent_driver.default_tool(cfg)).lower()
    if tool not in agent_driver.tools():
        print(f"evals_run: unknown tool: {tool} (use {', '.join(agent_driver.tools())})", file=sys.stderr)
        return 3
    models = [m.strip() for part in args.models for m in str(part).split(",") if m.strip()]
    if not models:
        print("evals_run: --models needs at least one model", file=sys.stderr)
        return 3
    cases = discover(layout)
    broken = [c for c in cases if validate(layout, c)]
    if broken:
        print(f"evals_run: {len(broken)} case(s) are not well formed - run `evals_run.py check`", file=sys.stderr)
        return 3
    chosen = [c for c in select(layout, cases, argparse.Namespace(suite=args.suite, case=args.case, stale=False, changed=None), {})
              if c["kind"] != "trigger" and (not args.role or any(fnmatch.fnmatch(c["target"], g) for g in args.role))]
    if not chosen:
        print("result=PASS cases=0 (nothing selected; trigger cases have no model to compare)")
        return 0
    baselines = {c["target"]: current_model(layout, c, tool, cfg) for c in chosen}

    def progress(case, trials):
        t = trials[-1]
        print(f"  {case['id']} [{case['_model']}] trial {len(trials)}: "
              f"{'did not run' if t.get('error') else 'pass' if t['passed'] else 'fail'}", flush=True)

    results, spent, stopped = [], 0.0, False
    for case in chosen:
        role = case["target"]
        for model in list(dict.fromkeys(models + [baselines[role]])):  # the model in use always runs, for the comparison
            if spent >= args.max_cost_usd:
                stopped = True
                break
            opts = {"tool": tool, "cfg": with_model(cfg, tool, role, model), "runner": runner or agent_driver.run,
                    "trials": args.trials, "max_cost": args.max_cost_usd, "keep": False, "keep_failed": True,
                    "progress": progress}
            result = run_case(layout, dict(case, _model=model), opts, spent)
            result.update(model=model, role=role)
            results.append(result)
            spent += result["cost_usd"]
    rows = compare_rows(results, baselines)
    suggestions = [suggestion(role, rows, baselines[role]) for role in sorted(baselines)]
    report = {"at": now(), "version": jarvis_version(layout), "tool": tool, "models": models, "baselines": baselines,
              "rows": rows, "suggestions": suggestions, "cost_usd": round(spent, 4), "stopped_by_ceiling": stopped,
              "results": results}
    stamp = os.path.join(layout.state, "compare", time.strftime("%Y%m%d-%H%M%S") + ".json")
    _write_json(stamp, report)   # never the ledger: a forced model is not the release gate's pass
    if args.json:
        _write_json(os.path.abspath(args.json), report)
    print_compare(rows, suggestions)
    complete = not stopped and all(r["complete"] for r in results)
    print(f"result={'OK' if complete else 'PARTIAL'} roles={len(baselines)} models={len({r['model'] for r in rows})} "
          f"cost_usd={round(spent, 4)} report={stamp}")
    return 0 if complete else 2


def cmd_bake(layout, args):
    cfg = user_config()
    tool = (args.tool or agent_driver.default_tool(cfg)).lower()
    context = _read(args.context_file) if args.context_file else None
    target = bake(layout, args.fixture, args.through, args.key,
                  {"tool": tool, "cfg": cfg, "runner": agent_driver.run, "language": args.language}, context)
    print(f"result=BAKED fixture={args.fixture} through={args.through} path={layout.rel(target)}")
    return 0


def main(argv=None, runner=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    import jarvis_paths as jp
    p = argparse.ArgumentParser(prog="evals_run.py", description="Evals of Jarvis IA itself: cases, runs, ledger and release gate.")
    p.add_argument("--jarvis-root", default=None, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="structure of every case; calls no model")
    s = sub.add_parser("list", help="the cases and their state in the ledger")
    s.add_argument("--json", action="store_true")
    sub.add_parser("gate", help="exit 0 when every regression case has a valid pass")
    s = sub.add_parser("run", help="runs cases against the real tool")
    s.add_argument("--suite", action="append", help="only this suite (folder under evals/); repeatable")
    s.add_argument("--case", action="append", help="only the cases whose id matches this glob; repeatable")
    s.add_argument("--stale", action="store_true", help="only the cases without a valid pass in the ledger")
    s.add_argument("--changed", metavar="BASE", help="only the cases a change since this git base reaches")
    s.add_argument("--trials", type=int, default=None, help="trials per case (default: the case's own, 3)")
    s.add_argument("--tool", default=None, help="LLM tool (default: agents.default, else claude)")
    s.add_argument("--max-cost-usd", type=float, default=None, help="stops starting trials when the reported cost reaches it")
    s.add_argument("--baseline", default=None, help="a previous report to compare the rates with (default: the ledger)")
    s.add_argument("--json", default=None, help="also writes the report to this file")
    s.add_argument("--keep", action="store_true", help="keeps the sandbox of every trial (a failed one is always kept)")
    s = sub.add_parser("compare", help="runs the same cases on several models and suggests the model of each role "
                                       "(never writes the ledger, never changes the configuration)")
    s.add_argument("--models", action="append", required=True,
                   help="models to compare, comma-separated (the model the role runs on today is always added)")
    s.add_argument("--role", action="append", help="only the cases of this role (agent or stage name; glob); repeatable")
    s.add_argument("--suite", action="append", help="only this suite (folder under evals/); repeatable")
    s.add_argument("--case", action="append", help="only the cases whose id matches this glob; repeatable")
    s.add_argument("--trials", type=int, default=None, help="trials per case and model (default: the case's own, 3)")
    s.add_argument("--tool", default=None, help="LLM tool (default: agents.default, else claude)")
    s.add_argument("--max-cost-usd", type=float, required=True, help="stops starting trials when the reported cost reaches it")
    s.add_argument("--json", default=None, help="also writes the report to this file")
    for name, text in (("capture", "signals of a feature -> candidates of new cases, in the artifacts"),
                       ("candidates", "lists the candidates of a project")):
        s = sub.add_parser(name, help=text)
        if name == "capture":
            s.add_argument("task", help="ID_Task of the feature")
        else:
            s.add_argument("--json", action="store_true")
        jp.add_arguments(s)
    s = sub.add_parser("bake", help="runs the flow up to a stage and freezes its state in the fixture")
    s.add_argument("fixture")
    s.add_argument("--through", required=True, help="last stage to run")
    s.add_argument("--key", default=DEFAULT_KEY)
    s.add_argument("--tool", default=None)
    s.add_argument("--language", default="en")
    s.add_argument("--context-file", default=None, help="text added to the prompt of every stage (the card, when there is no Jira)")
    args = p.parse_args(argv)
    layout = Layout(args.jarvis_root)
    try:
        if args.cmd == "run":
            return cmd_run(layout, args, runner)
        if args.cmd == "compare":
            return cmd_compare(layout, args, runner)
        return {"check": cmd_check, "list": cmd_list, "gate": cmd_gate, "capture": cmd_capture,
                "candidates": cmd_candidates, "bake": cmd_bake}[args.cmd](layout, args)
    except EvalError as e:
        print(f"evals_run: {e}", file=sys.stderr)
        return 3
    except agent_driver.DriverError as e:
        print(f"evals_run: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
