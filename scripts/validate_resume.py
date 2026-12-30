#!/usr/bin/env python3
"""
validate_resume.py - deterministic gate of the Entrega/Resume stage (pull-request.md, decisions.md).
The QA Tests document (qa-tests.md) no longer exists: the acceptance tests stage runs the scenarios and keeps the
evidence (run_acceptance.py); `--docs tests` is an invalid value.
A feature that started with the former decisoes.md keeps it; it is still read.

The Entrega (delivery) stage closes the feature with the documents the user selected (all, some
or none) in <JARVIS_ARTIFACTS_DIR>/<Project>/Resume/<ID_Task>/. This script turns the
structure of those documents into a verifiable pass/fail, so that a file that is
missing, still has a template placeholder or lacks the parts the developer needs
(What/Why, changed files, endpoint and JSON of the scenarios) does not pass as
done. Standard library only. It reuses the markdown helpers of validate_spec.py
and the title rule of check_commit.py.

Structural names are cited here in English; the documents may use either form (English or
Portuguese: 'Changed files' / 'Arquivos alterados', 'Coverage' / 'Cobertura'...).

What it checks (heuristic markdown inspection, not a full parser):

  Every file
    ERROR  - file missing
    ERROR  - front matter without created_at / updated_at in the YYYY-MM-DD format
    ERROR  - mandatory section missing, empty or with only the template placeholder
             ("N/A because ..." is accepted where the section does not apply)
    WARN   - template placeholder lines still present

  pull-request.md
    ERROR  - title ('# ' line) missing or not in Conventional Commits
    ERROR  - Changed files with no real row in the table
    ERROR  - commit range missing (header **Commits:** `a^..b` or --range)
    ERROR  - file of the git diff missing from the table (with git available)
    WARN   - file of the table that is not in the git diff
    ERROR  - title with '!' and Breaking changes = None
    ERROR  - '**Acceptance tests:**' missing in the tests section when the acceptance tests of the feature ran
             (or were waived) on the published commit; WARN when they did not pass and the line exists
    ERROR  - section removed from the template still present (How to review, Checklist)
    ERROR  - reference to something that only exists on the machine of whoever ran the flow and
             that the PR reviewer cannot open: flow documents (spec.md, plan.md, tasks.md,
             validation.md, final-validation.md, state.md, business.md...),
             flow tools (Verifier, discrimination sensor, validate_*.py, run_gate,
             jarvis-dev, Constitution, <artefatos>) and internal IDs (BR-NN, AD-NN, CT-NN, CLR-NN
             and the requirement IDs of the spec). The rule is written out in full, never referenced.
             The Changed files section is outside this check (it lists repository files).
    ERROR  - GitHub closing keyword followed by an issue ("Closes #12", "Fixes owner/repo#12", "Resolves GH-12"):
             merged, the pull request would close the card's issue before the deploy - the card is cited with
             "Refs", and the flow closes it after the publication

  pull-request.md with the company's pull request agent (custom_agents.pull_request, valid - pr_agent.py)
    The agent's rules replace Jarvis's template: no Conventional Commits title, no mandatory sections, no ban on
    "Checklist". What stays: the frontmatter, a title and a description, no reference to the flow's documents, tools
    or IDs, no closing keyword, and the changed-files cross-check when the text has that table. The acceptance tests
    line is a warning.

  Chaining (without --no-chain and without --only): before the files, it runs the gate of the
  Validation stage, validate_validation.py <feature> (which chains the completion gate
  validate_state.py) - a Resume on a feature without an approved Validation or a real PASS fails.

  decisions.md
    ERROR  - section 'Decisions for lack of information in the story' or 'Flow questions' missing
             or empty ("N/A because ..." is accepted)
    ERROR  - table without the columns Context, Question, Options, Recommendation and Decision taken,
             or a row with one of them empty
    ERROR  - fewer rows than the questions recorded in Plan/<ID_Task>/questions.jsonl
             (decisions_log.py), per kind
    ERROR  - reference to something that only exists on the machine of whoever ran the flow (the file is
             shared): flow documents, flow tools and internal IDs (BR-NN, AD-NN, ADR-NN, CLR-NN and the
             requirement IDs of the spec)

Usage:
  python3 <jarvis-root>/scripts/validate_resume.py <ID_Task | directory Resume/<ID_Task>>
                                                [--docs pr,decisions|pr|decisions|all|none]
                                                [--only pr|decisions] [--range A..B]
                                                [--root DIR] [--project NAME] [--base DIR] [--strict]

  Invoke it from the directory of the skill that ships this script (not from the project root).
  --docs    The documents the user selected in the Entrega: `pr`, `decisions`, both separated by a comma, `all`
            (default: the two documents of the stage) or `none` (Portuguese aliases: `decisoes`, `decisões`,
            `todos`, `nenhum`). Only the selected ones are required and validated; the chaining with the
            Validation remains.
            `none` = Entrega closed without documents: it checks only the chain and exits with 0.
            With --company and the pull request on for the company (open_pr.py check = ON: pr.enabled not false and a
            GitHub remote), pull-request.md is mandatory: a selection without `pr` fails while the feature has none.
  --only    Validates only one of the files, without chaining (used by each agent of the stage).
  --range   Git range of the feature's diff (default: the **Commits:** header of pull-request.md).
  --root    Project repository: detects the project name and is where git diff runs (default: cwd).
  --strict  Treats warnings as errors.

Exit codes: 0 approved, 1 errors found (or warnings with --strict), 2 usage error.
"""

import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import decisions_log  # noqa: E402
import jarvis_paths as jp  # noqa: E402
from check_commit import check as check_commit_header  # noqa: E402
from validate_spec import (  # noqa: E402
    DATE_RE,
    NA_JUSTIFIED_RE,
    PLACEHOLDER_RE,
    check_spec,
    header_value,
    is_separator,
    normalize,
    read_lines,
    section_bounds,
    section_text,
    split_row,
    table_rows,
)

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

PR_FILE = "pull-request.md"
# English names; a feature that started with the former decisoes.md keeps it (jarvis_paths.LEGACY_NAMES).
DECISIONS_FILE = "decisions.md"
DOC_FILES = (("pr", PR_FILE), ("decisions", DECISIONS_FILE))

PR_SECTIONS = [
    "What",
    "Why",
    "Detalhes de negócio",
    "Detalhes técnicos",
    "Arquivos alterados",
    "Testes",
    "Riscos e rollback",
    "Breaking changes",
]
# Sections that left the template: whoever reviews the PR decides where to start, and the checklist belongs to the repository.
PR_REMOVED_SECTIONS = ["Como revisar", "Checklist"]

# What the PR reviewer cannot open (it stays only on the machine of whoever ran the flow).
PR_LOCAL_DOC_RE = re.compile(
    r"(?<![\w/.-])(spec|clarify|context|plan|tasks|validation|final-validation|validacao-final|qa-tests|testes-qa"
    r"|testes-manuais|state|lessons"
    r"|statistics|business|guidelines|architecture)(_v\d+)?\.md\b", re.IGNORECASE)
PR_FLOW_TOOL_RE = re.compile(
    r"\b(validate_\w+|run_gate|check_commit|push_feature|code_graph)(\.py)?\b|\bjarvis-dev\b|\bgate-log\b|<artefatos>"
    r"|\bsensor(?:es)? de discrimina\w+|\bdiscrimination sensor\b|\bConstitution\b", re.IGNORECASE)
PR_VERIFIER_RE = re.compile(r"\bVerifier\b")
PR_FLOW_ID_RE = re.compile(r"\b(?:BR|AD|CT|CLR)-\d{2,}\b")
# Document shared outside the repository (decisions.md): no internal ID of the flow, ADR-NN included.
SHARED_FLOW_ID_RE = re.compile(r"\b(?:BR|AD|ADR|CLR)-?\d{2,}\b")
SHARED_WORD_RE = re.compile(r"\b(?:specs?|clarify|tasks\.md|ADRs?)\b(?!\.\w)", re.IGNORECASE)
DECISION_SECTIONS = ["Decisões por falta de informação na história", "Perguntas do fluxo"]
DECISION_COLUMNS = ["contexto", "pergunta", "opcoes", "recomendacao", "decisao"]
DECISION_COLUMN_NAMES = ["Contexto", "Pergunta", "Opções", "Recomendação", "Decisão tomada"]  # as cited in the messages
KEY_RE = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")
# GitHub closing keywords followed by an issue reference: the merge would close the card before the deploy.
CLOSING_RE = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s+(?:[\w.-]+/[\w.-]+#\d+|#\d+|GH-\d+"
                        r"|https?://\S+/issues/\d+)", re.IGNORECASE)

PATH_CELL_RE = re.compile(r"`([^`]+)`")
RANGE_RE = re.compile(r"`([^`\s]+\.\.\.?[^`\s]+)`")
TEMPLATE_PATHS = ("caminho/do/arquivo.ext", "path/to/file.ext")
# Values of --docs / --only: the English ones are official; the Portuguese ones stay accepted as aliases.
DOC_ALIASES = {"pr": "pr", "pull-request": "pr", "pull-request.md": "pr",
               "decisions": "decisions", "decisions.md": "decisions",
               "decisoes": "decisions", "decisões": "decisions", "decisoes.md": "decisions"}
ALL_DOCS = {"pr", "decisions"}   # the documents of the stage
ALL_WORDS = ("all", "todos")
NONE_WORDS = ("none", "nenhum")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _b(term, name):
    """A structural name of the document `name` in both forms (English / Portuguese), to cite it in a message."""
    return al.both(term, al.kind_of(name))


def _doc_name(path):
    """File name of a document without the _vN suffix (decisions_v2.md -> decisions.md; a former name stays as it is)."""
    stem, _, ext = jp.split_version(path)
    return stem + ext


def canonical(lines, kind):
    """The lines with the canonical structural names (a document with the structure in English becomes the
    Portuguese form, in memory only; the number of lines does not change)."""
    return al.canon("\n".join(lines), kind).split("\n")


def frontmatter(lines):
    """Returns the dictionary of the simple YAML front matter (key: value) or None."""
    if not lines or lines[0].strip() != "---":
        return None
    data = {}
    for ln in lines[1:]:
        if ln.strip() == "---":
            return data
        m = re.match(r"^\s*([\w-]+)\s*:\s*(.*?)\s*$", ln)
        if m:
            data[m.group(1)] = m.group(2).strip("'\"")
    return None


def check_frontmatter(lines, name):
    errors = []
    fm = frontmatter(lines)
    if fm is None:
        return [f"{name}: front matter missing (expected {_b('criado_em', name)}, {_b('atualizado_em', name)}, task)"]
    for key in ("criado_em", "atualizado_em"):
        if not DATE_RE.match(fm.get(key, "")):
            errors.append(f"{name}: front matter '{_b(key, name)}' missing or not in the YYYY-MM-DD format")
    return errors


def _is_placeholder_value(text):
    """True when the line is only a template placeholder (e.g. '[text]' or '- **Label:** [text]')."""
    t = re.sub(r"<!--.*?-->", "", text).strip()
    t = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", t)           # list marker
    t = re.sub(r"^\*\*[^*]+:?\*\*\s*:?\s*", "", t)          # bold label
    return bool(PLACEHOLDER_RE.match(t) or t in ("...", "…")) if t else False


def meaningful_lines(lines, bounds):
    """Lines of the section with real content (not empty, not placeholder, not separator)."""
    body = section_text(lines, bounds).splitlines()
    out = []
    prev_table = False
    for ln in body:
        s = ln.strip()
        is_table = s.startswith("|")
        header_row = is_table and not prev_table
        prev_table = is_table
        if not s or re.match(r"^[-*_]{3,}$", s) or s.startswith("```"):
            continue
        if is_table:
            # Header, separator and rows with only placeholders do not count as content.
            cells = [c for c in split_row(s) if c]
            if header_row or is_separator(s) or not cells or all(PLACEHOLDER_RE.match(c) for c in cells):
                continue
        elif _is_placeholder_value(s):
            continue
        out.append(s)
    return out


def check_sections(lines, sections, name):
    errors = []
    for sec in sections:
        b = section_bounds(lines, sec)
        if b is None:
            errors.append(f"{name}: mandatory section missing: ## {_b(sec, name)}")
            continue
        if not meaningful_lines(lines, b):
            errors.append(f"{name}: section '{_b(sec, name)}' empty or with only the template placeholder (use '{_b('N/A porque', name)} ...' if it does not apply)")
    return errors


def placeholder_warnings(lines, name):
    n = sum(1 for ln in lines if ln.strip() and _is_placeholder_value(ln))
    return [f"{name}: {n} template placeholder line(s) still present"] if n else []


# --------------------------------------------------------------------------- #
# pull-request.md
# --------------------------------------------------------------------------- #

def git_diff_files(root, rng):
    try:
        out = subprocess.run(
            ["git", "-C", root, "diff", "--name-only", rng],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return {ln.strip().replace("\\", "/") for ln in out.stdout.splitlines() if ln.strip()}


def local_references(lines, spec_req_ids=(), id_re=PR_FLOW_ID_RE, skip_section="Arquivos alterados", word_re=None):
    """References of a delivery document to what only exists locally: [(line, excerpt, kind)].

    Outside the check: the front matter and the `skip_section` section (in pull-request.md, Arquivos
    alterados: repository paths). The card key (header **Card:** and `task` of the front matter) is public
    and never counts as an internal ID. `id_re` says which ID prefixes are internal."""
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((i + 1 for i in range(1, len(lines)) if lines[i].strip() == "---"), 0)
    public = set(KEY_RE.findall(" ".join(lines[:start]) + " " + (header_value(lines, "Card") or "")))
    public_prefixes = {k.rsplit("-", 1)[0] for k in public}
    skip = (section_bounds(lines, skip_section) if skip_section else None) or (0, 0)
    internal_ids = {r for r in spec_req_ids if r not in public}
    found = []
    for i in range(start, len(lines)):
        if skip[0] <= i < skip[1]:
            continue
        ln = lines[i]
        for m in PR_LOCAL_DOC_RE.finditer(ln):
            found.append((i + 1, m.group(0), "a flow document"))
        for m in PR_FLOW_TOOL_RE.finditer(ln):
            found.append((i + 1, m.group(0), "a flow tool"))
        prose = re.sub(r"`[^`]*`", "", ln)
        for m in PR_VERIFIER_RE.finditer(prose):
            found.append((i + 1, m.group(0), "a flow tool"))
        if word_re:
            for m in word_re.finditer(prose):
                found.append((i + 1, m.group(0), "a flow document"))
        ids = {m.group(0) for m in id_re.finditer(ln) if re.sub(r"-?\d+$", "", m.group(0)) not in public_prefixes}
        ids |= {t for t in KEY_RE.findall(ln) if t in internal_ids}
        for t in sorted(ids):
            found.append((i + 1, t, "an internal ID"))
    return found


def closing_references(lines):
    """[(line, excerpt)] of the GitHub closing keywords in the PR text ("Closes #12", "fixes owner/repo#12", "Resolves
    GH-12"): merged, the pull request would close the card's issue before the deploy. Code spans are ignored."""
    found = []
    for i, ln in enumerate(lines):
        for m in CLOSING_RE.finditer(re.sub(r"`[^`]*`", "", ln)):
            found.append((i + 1, m.group(0)))
    return found


def check_pr(lines, root, rng, spec_req_ids=()):
    name = PR_FILE
    lines = canonical(lines, "pull-request")
    errors = check_frontmatter(lines, name)
    warnings = []

    title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), None)
    bang = False
    if not title:
        errors.append(f"{name}: title missing (line '# <type>(<scope>): <description>')")
    else:
        t_err, t_warn = check_commit_header(title)
        errors += [f"{name}: title - {e}" for e in t_err if "BREAKING CHANGE" not in e]
        warnings += [f"{name}: title - {w}" for w in t_warn]
        bang = bool(re.match(r"^\w+(\([^)]+\))?!:", title))

    errors += check_sections(lines, PR_SECTIONS, name)
    for sec in PR_REMOVED_SECTIONS:
        if section_bounds(lines, sec) is not None:
            errors.append(f"{name}: section '## {_b(sec, name)}' is no longer part of the template - remove it")
    for n, token, kind in local_references(lines, spec_req_ids):
        errors.append(f"{name}: L{n}: reference to {kind} ('{token}') - whoever reviews the PR has no access to it; write the rule or the result out in full")
    for n, token in closing_references(lines):
        errors.append(f"{name}: L{n}: '{token}' closes the issue when the pull request is merged, before the deploy - "
                      "reference the card with 'Refs <card>' instead (the flow closes it after the publication)")

    # Arquivos alterados (changed files): table with real paths.
    files_name = _b("Arquivos alterados", name)
    listed = set()
    b = section_bounds(lines, "Arquivos alterados")
    if b:
        for n, row in table_rows(lines, b):
            cells = split_row(row)
            if not cells or not cells[0]:
                continue
            m = PATH_CELL_RE.search(cells[0])
            path = (m.group(1) if m else cells[0]).strip().replace("\\", "/")
            if path in TEMPLATE_PATHS or PLACEHOLDER_RE.match(path):
                continue
            listed.add(path)
            if len(cells) < 3 or not cells[2] or PLACEHOLDER_RE.match(cells[2]):
                errors.append(f"{name}: L{n}: file '{path}' without a description of what changed")
        if not listed and not any(NA_JUSTIFIED_RE.match(x) for x in meaningful_lines(lines, b)):
            errors.append(f"{name}: '{files_name}' lists no real file")

    # Cross-check with the git diff.
    if not rng:
        commits = header_value(lines, "Commits") or ""
        m = RANGE_RE.search(f"`{commits}`") or RANGE_RE.search(
            next((ln for ln in lines if "**commits" in normalize(ln)), ""))
        rng = m.group(1) if m else None
    if rng and listed:
        diff = git_diff_files(root, rng)
        if diff is None:
            warnings.append(f"{name}: could not run 'git diff --name-only {rng}' in {root} - changed files not cross-checked with git")
        else:
            for f in sorted(diff - listed):
                errors.append(f"{name}: file of the diff ({rng}) missing from '{files_name}': {f}")
            for f in sorted(listed - diff):
                warnings.append(f"{name}: listed file that is not in the diff ({rng}): {f}")
    elif not rng:
        errors.append(f"{name}: commit range missing (header **Commits:** `a^..b` or --range) - without it the changed files are not cross-checked with git and the gate proves nothing")

    # Breaking change consistent with the title.
    b = section_bounds(lines, "Breaking changes")
    if bang and b:
        body = " ".join(meaningful_lines(lines, b))
        if re.match(r"^\s*(nenhuma|none)\b", normalize(body)):
            errors.append(f"{name}: the title marks a breaking change ('!') but 'Breaking changes' says None (Nenhuma)")

    warnings += placeholder_warnings(lines, name)
    return errors, warnings


def check_pr_company(lines, root, rng, spec_req_ids=(), agent_name="the company's agent"):
    """pull-request.md written by the rules of the company's pull request agent (pr_agent.py): its template, sections and
    title format replace Jarvis's, so only the rules of Jarvis that no company overrides are checked - the frontmatter of
    the flow, a title, a description, nothing that only exists on the flow's machine, no closing keyword (the card is
    closed by the flow after the publication) and, when the text has a changed-files table, its cross-check with git."""
    name = PR_FILE
    lines = canonical(lines, "pull-request")
    errors = check_frontmatter(lines, name)
    warnings = []
    title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), None)
    if not title:
        errors.append(f"{name}: title missing (the first '# ' line - in the format of {agent_name})")
    body = [ln for ln in lines if ln.strip() and not ln.startswith("# ") and not ln.strip().startswith(("---", "created_at",
            "updated_at", "criado_em", "atualizado_em", "task:"))]
    if len(body) < 2:
        errors.append(f"{name}: the description is empty - write it by the rules of {agent_name}")
    for n, token, kind in local_references(lines, spec_req_ids):
        errors.append(f"{name}: L{n}: reference to {kind} ('{token}') - whoever reviews the PR has no access to it; write the rule or the result out in full")
    for n, token in closing_references(lines):
        errors.append(f"{name}: L{n}: '{token}' closes the issue when the pull request is merged, before the deploy - "
                      "reference the card with 'Refs <card>' instead (the flow closes it after the publication)")
    b = section_bounds(lines, "Arquivos alterados")
    if b:
        listed = set()
        for n, row in table_rows(lines, b):
            cells = split_row(row)
            if cells and cells[0]:
                m = PATH_CELL_RE.search(cells[0])
                path = (m.group(1) if m else cells[0]).strip().replace("\\", "/")
                if path not in TEMPLATE_PATHS and not PLACEHOLDER_RE.match(path):
                    listed.add(path)
        if not rng:
            commits = header_value(lines, "Commits") or ""
            m = RANGE_RE.search(f"`{commits}`")
            rng = m.group(1) if m else None
        diff = git_diff_files(root, rng) if rng and listed else None
        if diff is not None:
            for f in sorted(diff - listed):
                errors.append(f"{name}: file of the diff ({rng}) missing from '{_b('Arquivos alterados', name)}': {f}")
    warnings += placeholder_warnings(lines, name)
    return errors, warnings


def company_pr_agent(args):
    """The company's pull request agent when it is configured and valid ({name, path}), else None."""
    if not getattr(args, "company", None):
        return None
    try:
        import jarvis_company
        import pr_settings
        path, cfg, _ = jarvis_company.load(getattr(args, "config", None))
        company = jarvis_company.resolve(args.company, getattr(args, "config", None))
        found = pr_settings.agent(cfg, company["id"], os.path.dirname(path))
    except Exception:  # noqa: BLE001
        return None
    return found if found and not found["errors"] else None


def pr_mandatory(args):
    """Why pull-request.md cannot be left out of the selection, or None: with the company known, the flow opens the
    pull request (open_pr.wanted - pr.enabled not false and a GitHub remote), so its text is mandatory. A broken pull
    request agent is a reason too: it never turns the pull request off by itself."""
    if not getattr(args, "company", None):
        return None
    try:
        import open_pr
        on, _, _ = open_pr.wanted_for(args.company, args.root, getattr(args, "config", None))
    except Exception as e:  # noqa: BLE001  (PrError AGENT_INVALID, or anything that keeps the answer unknown)
        if getattr(e, "result", None) == "AGENT_INVALID":
            return str(e)
        return None
    return "the flow opens the pull request for this company (open_pr.py check = ON)" if on else None


def check_pr_acceptance(lines, state, name=PR_FILE):
    """(errors, warnings): the PR text says what happened to the acceptance tests of the feature. `state` is
    validate_acceptance.state(); a feature the stage does not apply to (SKIP) asks for nothing."""
    result = state.get("result")
    if result in (None, "SKIP", "UNKNOWN"):
        return [], []
    label = _b("Testes de aceitação", name)
    value = header_value(canonical(lines, "pull-request"), "Testes de aceitação") or ""
    if not value or PLACEHOLDER_RE.match(value):
        what = {"PASS": "passed on the published commit", "WAIVED": f"were waived ({state.get('reason')})"}.get(
            result, f"are {result} on the published commit")
        return [f"{name}: '**{label}:**' missing or empty in the tests section - the acceptance tests of the feature {what} "
                "and the text says so (the scenarios and the totals, or `Not run - <reason>`)"], []
    if result not in ("PASS", "WAIVED"):
        return [], [f"{name}: the acceptance tests are {result} on the published commit - '**{label}:**' cannot state that they passed"]
    return [], []


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #

# --------------------------------------------------------------------------- #
# decisions.md
# --------------------------------------------------------------------------- #

def check_decisions(lines, logged=None, spec_req_ids=(), name=DECISIONS_FILE):
    """Validates decisions.md. `logged` = {'gap': n, 'flow': n} from questions.jsonl (None = no log); the former
    keys 'lacuna' / 'fluxo' are accepted too."""
    lines = canonical(lines, "decisions")
    errors = check_frontmatter(lines, name)
    warnings = []
    errors += check_sections(lines, DECISION_SECTIONS, name)
    column_names = dict(zip(DECISION_COLUMNS, (_b(c, name) for c in DECISION_COLUMN_NAMES)))
    if logged:
        normalized = {}
        for k, v in logged.items():
            key = decisions_log.KIND_ALIASES.get(k, k)
            normalized[key] = normalized.get(key, 0) + v
        logged = normalized
    for sec, kind in zip(DECISION_SECTIONS, decisions_log.KINDS):
        b = section_bounds(lines, sec)
        if b is None:
            continue
        sec_name = _b(sec, name)
        table = [(i + 1, lines[i]) for i in range(*b) if lines[i].strip().startswith("|") and not is_separator(lines[i])]
        expected = (logged or {}).get(kind, 0)
        if not table:
            if expected:
                errors.append(f"{name}: '{sec_name}' without a table, but there are {expected} recorded question(s) of this kind (decisions_log.py list <ID_Task> --md)")
            continue
        header = [normalize(c) for c in split_row(table[0][1])]
        idx = {}
        for col in DECISION_COLUMNS:
            pos = next((k for k, h in enumerate(header) if h.startswith(col)), None)
            if pos is None:
                errors.append(f"{name}: '{sec_name}': table without the column '{column_names[col]}' (required: {', '.join(column_names.values())})")
            else:
                idx[col] = pos
        rows = table[1:]
        real = 0
        for n, row in rows:
            cells = split_row(row)
            if all(not c or PLACEHOLDER_RE.match(c) for c in cells):
                continue
            real += 1
            for col, pos in idx.items():
                if pos >= len(cells) or not cells[pos] or PLACEHOLDER_RE.match(cells[pos]):
                    errors.append(f"{name}: L{n}: column '{column_names[col]}' empty - every row has context, question, options, recommendation and decision")
        if real < expected:
            errors.append(f"{name}: '{sec_name}' has {real} row(s) and there are {expected} recorded question(s) of this kind - all of them go in (decisions_log.py list <ID_Task> --md)")
    for n, token, kind in local_references(lines, spec_req_ids, id_re=SHARED_FLOW_ID_RE, skip_section=None, word_re=SHARED_WORD_RE):
        errors.append(f"{name}: L{n}: reference to {kind} ('{token}') - whoever receives the file has no access to it; write the information out in full")
    warnings += placeholder_warnings(lines, name)
    return errors, warnings


def parse_docs(value):
    """Set of {'pr', 'decisions'} selected in --docs; None = invalid value. Without --docs, or with `all` =
    the two documents of the stage. Accepts the Portuguese aliases (decisoes, decisões, todos, nenhum)."""
    if value is None:
        return set(ALL_DOCS)
    tokens = [t.strip().lower() for t in re.split(r"[,;\s]+", value) if t.strip()]
    if not tokens:
        return None
    if len(tokens) == 1 and tokens[0] in NONE_WORDS:
        return set()
    if not all(t in DOC_ALIASES or t in ALL_WORDS for t in tokens):
        return None
    if any(t in ALL_WORDS for t in tokens):
        return set(ALL_DOCS)
    return {DOC_ALIASES[t] for t in tokens}


def _only_value(value):
    """--only: the official value of an alias (decisoes -> decisions); anything else unchanged."""
    return DOC_ALIASES.get(str(value).strip().lower(), value)


def resolve_dirs(args):
    """Returns (resume_dir, plan_dir) of the task."""
    if os.path.isdir(args.target):
        resume_dir = os.path.abspath(args.target)
        task_id = os.path.basename(resume_dir.rstrip("/\\"))
        project_dir = os.path.dirname(os.path.dirname(resume_dir))
        return resume_dir, os.path.join(project_dir, jp.PLAN, task_id)
    paths = jp.from_args(args, "validate_resume")
    try:
        return paths.resume_task(args.target), paths.task(args.target)
    except jp.PathError as e:
        print(f"validate_resume: invalid task ID: {e}", file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_resume.py", description="Gate of the Entrega (Resume) stage: pull-request.md and decisions.md.")
    p.add_argument("target", help="Task ID (Jira key or slug) or the Resume/<ID_Task> directory")
    p.add_argument("--docs", default=None, help="Documents selected in the Entrega: pr, decisions (comma-separated), all (default) or none "
                                                "(Portuguese aliases: decisoes, todos, nenhum)")
    p.add_argument("--only", type=_only_value, choices=["pr", "decisions"], default=None,
                   help="Validates only one of the files, without chaining (used by the writers)")
    p.add_argument("--range", default=None, help="Git range of the feature's diff (e.g. main..feature/NN-1234)")
    p.add_argument("--no-chain", action="store_true", help="does not chain the Validation gate (validate_validation -> validate_state) before validating the files")
    p.add_argument("--strict", action="store_true", help="Treats warnings as errors")
    jp.add_arguments(p)
    args = p.parse_args(argv)

    selected = parse_docs(args.docs)
    if selected is None:
        print(f"validate_resume: invalid --docs: '{args.docs}' (use pr, decisions, a comma-separated list, all or none)", file=sys.stderr)
        return 2
    if args.only:
        selected = {args.only}

    resume_dir, plan_dir = resolve_dirs(args)
    errors, warnings = [], []
    spec = jp.latest(plan_dir, "spec.md")
    spec_ids = set()
    if os.path.isfile(spec):
        _, _, info = check_spec(al.read_lines(spec))
        spec_ids = info["req_ids"]

    # Chained gate: the Resume is only valid on a feature with the Validation approved (which chains the Verifier PASS).
    if not args.no_chain and args.only is None:
        print(f"--- chained gate: validate_validation ({plan_dir}) ---")
        import validate_validation
        rc = validate_validation.main([plan_dir, "--root", args.root])
        if rc != 0:
            errors.append("the Validation gate (validate_validation, which chains validate_state) failed - the Resume stage is not valid without the approved final validation")

    if "pr" not in selected and args.only is None and not os.path.isfile(jp.latest(resume_dir, PR_FILE)):
        reason = pr_mandatory(args)
        if reason:
            errors.append(f"{PR_FILE}: mandatory - {reason}; the selection of the Entrega only decides on decisions.md "
                          "(--docs pr or pr,decisions). To leave the pull request out, the company sets pr.enabled = false")

    if "pr" in selected:
        path = jp.latest(resume_dir, PR_FILE)
        if not os.path.isfile(path):
            errors.append(f"{PR_FILE}: missing in {resume_dir}")
        else:
            agent = company_pr_agent(args)
            if agent:   # the company's rules decide the structure; only the rules of Jarvis are checked
                print(f"  pull-request.md by the rules of the company's pull request agent: {agent['name']} ({agent['path']})")
                e, w = check_pr_company(read_lines(path), os.path.abspath(args.root), args.range, spec_ids, agent["name"])
            else:
                e, w = check_pr(read_lines(path), os.path.abspath(args.root), args.range, spec_ids)
            errors += e
            warnings += w
            if os.path.isdir(plan_dir) and os.path.isdir(args.root):
                import validate_acceptance
                state = validate_acceptance.state(plan_dir, args.root, *(getattr(args, flag, None) for flag in ("company", "project", "base", "group")))
                e, w = check_pr_acceptance(read_lines(path), state)
                if agent:   # the company's template may report the acceptance tests in its own way
                    warnings += e
                else:
                    errors += e
                warnings += w

    if "decisions" in selected:
        path = jp.latest(resume_dir, DECISIONS_FILE)
        decisions_name = _doc_name(path)
        if not os.path.isfile(path):
            errors.append(f"{decisions_name}: missing in {resume_dir}")
        else:
            entries = decisions_log.read_log(plan_dir)
            logged = {k: sum(1 for x in entries if x.get("kind") == k) for k in decisions_log.KINDS}
            if not entries:
                warnings.append(f"{decisions_name}: no question recorded in {plan_dir} (decisions_log.py) - the list was not cross-checked with the log")
            e, w = check_decisions(read_lines(path), logged, spec_ids, decisions_name)
            errors += e
            warnings += w

    print(resume_dir)
    names = [_doc_name(jp.latest(resume_dir, n)) for k, n in DOC_FILES if k in selected]
    print("  selected documents: " + (", ".join(names) if names else "none - Entrega closed without documents"))
    for e in errors:
        print(f"  ERROR {e}")
    for w in warnings:
        print(f"  WARN  {w}")
    print(f"\nvalidate_resume: {len(errors)} error(s), {len(warnings)} warning(s)")
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("validate_resume", main))
