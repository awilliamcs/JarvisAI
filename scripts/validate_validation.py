#!/usr/bin/env python3
"""
validate_validation.py - deterministic gate of the Validation stage (final-validation.md).

The Validation stage runs between Execute (Verifier PASS) and the Entrega (delivery): it checks
that everything requested was delivered (business validation) and does the code review of the
whole feature, with automatic fixes and at most 5 rounds. This script turns the report
<artifacts>/Plan/<ID_Task>/final-validation.md into a verifiable pass/fail (a feature that
started with the former validacao-final.md keeps it; it is still read).
Standard library only.

Structural names are cited here in English; the report may use either form (English or
Portuguese: '**Verdict**' / '**Veredito**', APPROVED / APROVADO, '### Round N' / '### Rodada N'...).

What it checks (heuristic markdown inspection, not a full parser):

  Chaining (without --no-chain): before the report, it runs the completion gate
  validate_state.py <feature> - the Validation is not valid without the real Verifier PASS at HEAD
  (there was a fix: the Verifier has to have run again). In the quick profile (compact flow,
  '**Profile**: quick' in the tasks.md header) there is no Verifier: validate_state checks the
  task <-> commit range, the gate log and the clean tree instead.

  final-validation.md
    ERROR  - file missing
    ERROR  - front matter without created_at / updated_at in the YYYY-MM-DD format
    ERROR  - '**Verdict**' missing, placeholder or REJECTED (only APPROVED closes the stage)
    ERROR  - '**Diff range**' missing/placeholder or it does not end at the current HEAD
    ERROR  - mandatory section missing, empty or with only the template placeholder
    ERROR  - Business validation with no item in the table
    ERROR  - business item ❌ Not met or ⚠️ Partial (fix before approving)
    ERROR  - item ✅ Met without file:line evidence, or citing a file that does not exist
    ERROR  - item with an unknown status
    WARN   - item ➖ Out of the agreed scope without citing where it was agreed (Out of Scope, CLR-, AD-, spec)
    ERROR  - Code review with no '### Round N', or with more than 5 rounds (WARN with the line
             '**User decision**:' filled in - escalated after round 5)
    ERROR  - round without the line '**Findings**: High N · Medium N · Low N'
    ERROR  - last round with High or Medium > 0 (the stage only closes with a clean round; WARN with
             '**User decision**:' filled in - risk accepted by the user)
    ERROR  - finding without a resolution (open), 'Fixed' without a commit, or a High
             'Discarded' without 'approved by the user' (with --autonomous - jarvis-sdlc after the OK, run decisions
             autonomous - 'accepted risk (autonomous)' is accepted instead, and a '**User decision**:' that starts
             with 'autonomous' closes the stage; without --autonomous both are an ERROR: no approval is presumed)
    ERROR  - cited commit (Fixes or fixed finding) outside the diff range
    WARN   - commit of a fixed finding that does not appear in the Fixes table
    WARN   - report with a High/Medium finding or a business item other than ✅ and no
             lesson recorded for the feature in <artifacts>/lessons.json (run lessons.py add)

Usage:
  python3 <jarvis-root>/scripts/validate_validation.py <ID_Task | directory Plan/<ID_Task>>
                                                    [--root DIR] [--project NAME] [--base DIR]
                                                    [--company ID] [--no-chain] [--strict]

  --no-chain  Does not chain validate_state (use during the rounds; the final gate runs chained).
  --strict    Treats warnings as errors.

Exit codes: 0 approved, 1 errors found (or warnings with --strict), 2 usage error.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import validate_state as vs  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

REPORT_FILE = "final-validation.md"  # the former validacao-final.md is still read (jarvis_paths.LEGACY_NAMES)
REPORT_KIND = "final-validation"   # name pairs (Portuguese <-> English) in labels/final-validation.json
MAX_ROUNDS = 5
SECTIONS = ["Pedido e fontes", "Validação de negócio", "Code review", "Correções", "Resumo"]

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VERDICT_RE = re.compile(r"^\s*\*\*Veredito\*\*\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
ROUND_RE = re.compile(r"^###\s+Rodada\s+(\d+)\b", re.IGNORECASE)
COUNTS_RE = re.compile(
    r"\*\*Apontamentos\*\*\s*:\s*(?:Alto|High)\s+(\d+)\s*[·|,;-]\s*(?:M[ée]dio|Medium)\s+(\d+)\s*[·|,;-]\s*(?:Baixo|Low)\s+(\d+)",
    re.IGNORECASE)
FINDING_ID_RE = re.compile(r"\bR\d+-\d{2,}\b")
HASH_CELL_RE = re.compile(r"`([0-9a-fA-F]{7,40})`")
PLACEHOLDER_RE = re.compile(r"^\[.*\]$")
DECISION_RE = re.compile(r"^\s*\*\*Decis[ãa]o do usu[áa]rio\*\*\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
OUT_OF_SCOPE_REF_RE = re.compile(
    r"Out of Scope|Fora do escopo da spec|Out of the scope of the spec|\bCLR-\d+|\bAD-\d+|\bspec\b", re.IGNORECASE)

STATUS_FAIL = re.compile(r"❌|N[ãa]o atendido", re.IGNORECASE)
STATUS_PARTIAL = re.compile(r"⚠|\bParcial\b", re.IGNORECASE)
STATUS_OUT = re.compile(r"➖|Fora do escopo", re.IGNORECASE)
STATUS_OK = re.compile(r"✅|\bAtendido\b", re.IGNORECASE)


def _b(term):
    """A structural name of the report in both forms (English / Portuguese), to cite it in a message."""
    return al.both(term, REPORT_KIND)


# --------------------------------------------------------------------------- #
# Reading the markdown
# --------------------------------------------------------------------------- #

def _frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fm = {}
    for ln in lines[1:]:
        if ln.strip() == "---":
            break
        k, _, v = ln.partition(":")
        fm[k.strip()] = v.strip()
    return fm


def _sections(text):
    """'## Title' -> body (up to the next '## '). '###' subsections stay inside the body."""
    out, current, buf = {}, None, []
    for ln in text.splitlines():
        if ln.startswith("## "):
            if current is not None:
                out[current] = "\n".join(buf)
            current, buf = ln[3:].strip(), []
        elif current is not None:
            buf.append(ln)
    if current is not None:
        out[current] = "\n".join(buf)
    return out


def _find_section(sections, title):
    for k, v in sections.items():
        if k.lower().startswith(title.lower()):
            return v
    return None


def _meaningful(body):
    """Lines with real content: no empty lines, table separators or '[...]' placeholders."""
    rows = []
    for ln in body.splitlines():
        s = ln.strip()
        if not s or re.match(r"^\|?\s*:?-{2,}", s) or s.startswith("<!--"):
            continue
        if PLACEHOLDER_RE.match(s.strip("-* ")):
            continue
        rows.append(s)
    return rows


def _cells(row):
    return [c.strip() for c in row.strip().strip("|").split("|")]


def _table_rows(body):
    """Data rows of the tables in the body (without header and separator)."""
    rows, header_seen = [], False
    for ln in body.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            header_seen = False
            continue
        if re.match(r"^\|\s*:?-{2,}", s):
            header_seen = True
            continue
        if header_seen:
            rows.append(s)
    return rows


def _rounds(body):
    """[(number, body)] of the '### Rodada N' of the Code review."""
    out, current, buf = [], None, []
    for ln in body.splitlines():
        m = ROUND_RE.match(ln.strip())
        if m:
            if current is not None:
                out.append((current, "\n".join(buf)))
            current, buf = int(m.group(1)), []
        elif ln.startswith("### "):
            if current is not None:
                out.append((current, "\n".join(buf)))
            current, buf = None, []
        elif current is not None:
            buf.append(ln)
    if current is not None:
        out.append((current, "\n".join(buf)))
    return out


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #

def _check_verdict(text, errors, name):
    m = VERDICT_RE.search(text)
    if not m:
        errors.append(f"{name}: without the canonical line '**{_b('Veredito')}**: {_b('APROVADO')}|{_b('REPROVADO')}'")
        return
    value = m.group(1).strip()
    ok, bad = re.search(r"\bAPROVADO\b", value), re.search(r"\bREPROVADO\b", value)
    if PLACEHOLDER_RE.match(value) or (ok and bad) or not (ok or bad):
        errors.append(f"{name}: the '**{_b('Veredito')}**' is still a placeholder or ambiguous ('{value}')")
    elif bad:
        errors.append(f"{name}: verdict {_b('REPROVADO')} - fix the open items and run a new round (maximum {MAX_ROUNDS}; after that, escalate to the user)")


def _check_range(text, root, errors, warnings, name):
    """'**Intervalo do diff**' ends at HEAD. Returns the range when resolved, otherwise None."""
    m = vs.RANGE_HEADER_RE.search(text)
    value = m.group(1).strip().strip("`") if m else ""
    if not value or PLACEHOLDER_RE.match(value):
        errors.append(f"{name}: '**{_b('Intervalo do diff')}**' missing or placeholder - record the reviewed range (e.g. abc123^..HEAD)")
        return None
    rm = re.match(r"^(?P<a>[^.\s]+)\.\.\.?(?P<b>[^.\s]+)$", value)
    if not rm:
        warnings.append(f"{name}: diff range '{value}' is not in the a..b format - HEAD not checked")
        return None
    if not vs._is_git_repo(root):
        warnings.append(f"{name}: {root} is not a git repository - range, evidence and commits not checked")
        return None
    head, end = vs._git(root, "rev-parse", "HEAD"), vs._git(root, "rev-parse", rm.group("b"))
    if head is None or end is None:
        warnings.append(f"{name}: could not resolve '{rm.group('b')}' or HEAD in {root} - range not checked")
        return None
    if head != end:
        errors.append(
            f"{name}: the diff range ends at {end[:9]}, but the current HEAD is {head[:9]} - there are commits after "
            "the final validation; run a new round on HEAD"
        )
    return value


def _check_sections(sections, errors, name):
    for title in SECTIONS:
        body = _find_section(sections, title)
        if body is None:
            errors.append(f"{name}: section '## {_b(title)}' missing")
        elif not _meaningful(body):
            errors.append(f"{name}: section '## {_b(title)}' empty or with only a placeholder (use '{_b('N/A porque')} ...' when it does not apply)")


def _check_business(body, root, errors, warnings, name):
    """Table of the Validação de negócio section. Returns True if any item is not ✅ (lesson signal)."""
    table = body.split("\n### ")[0]
    rows = [r for r in _table_rows(table) if not PLACEHOLDER_RE.match(_cells(r)[0])]
    if not rows:
        errors.append(f"{name}: {_b('Validação de negócio')} with no item in the table - list every requested item (card, request, spec)")
        return False
    top = vs._git(root, "rev-parse", "--show-toplevel") if vs._is_git_repo(root) else None
    signal = False
    for r in rows:
        item = _cells(r)[0]
        if STATUS_FAIL.search(r):
            errors.append(f"{name}: business item {item} ❌ {_b('Não atendido')} - fix before approving")
            signal = True
        elif STATUS_PARTIAL.search(r):
            errors.append(f"{name}: business item {item} ⚠️ {_b('Parcial')} - complete before approving")
            signal = True
        elif STATUS_OUT.search(r):
            if not OUT_OF_SCOPE_REF_RE.search(r):
                warnings.append(f"{name}: item {item} {_b('Fora do escopo acordado')} without citing where it was agreed (spec › Out of Scope, CLR-NN, AD-NNN)")
        elif STATUS_OK.search(r):
            paths = vs._evidence_paths(r)
            if not paths:
                errors.append(f"{name}: item {item} {_b('Atendido')} without file:line evidence - evidence-or-zero")
            elif top:
                for p in sorted({p for p in paths if not os.path.exists(os.path.join(top, p))})[:3]:
                    errors.append(f"{name}: item {item} cites '{p}', which does not exist in {top}")
        else:
            errors.append(
                f"{name}: item {item} without a recognised status (✅ {_b('Atendido')}, ⚠️ {_b('Parcial')}, "
                f"❌ {_b('Não atendido')}, ➖ {_b('Fora do escopo acordado')})"
            )
    return signal


AUTONOMOUS_RISK = "risco aceito (autônomo)"   # canonical form of "accepted risk (autonomous)" (labels/common.json)
AUTONOMOUS_DECISION_RE = re.compile(r"^\W*(aut[ôo]nomo|autonomous)\b", re.IGNORECASE)


def _user_decision(text):
    """The '**Decisão do usuário**:' line filled in (escalated after the last round), or None."""
    m = DECISION_RE.search(text)
    value = m.group(1).strip() if m else ""
    if not value or PLACEHOLDER_RE.match(value) or value.lower().startswith(("nenhuma", "none", "n/a")):
        return None
    return value


def _check_review(body, errors, warnings, name, decision=None, autonomous=False):
    """Rounds of the Code review. Returns (any High/Medium?, hashes of the fixed findings).

    With the user decision recorded (escalated after round 5), more than 5 rounds and a last round
    with High/Medium become a warning: the user decided, and the report says what. With `autonomous` (jarvis-sdlc
    after a person's OK, run decisions autonomous) the agent's own decision counts the same way: a High finding it could
    not fix is 'accepted risk (autonomous)', and the decision line starts with 'autonomous'. Without it, both are
    refused - an approval of a person is never presumed."""
    if decision and AUTONOMOUS_DECISION_RE.match(decision) and not autonomous:
        errors.append(f"{name}: '{_b('Decisão do usuário')}' is a decision of the agent ('{decision[:40]}') - only the "
                      "unattended flow after a person's OK takes it (--autonomous); here a person decides")
        decision = None
    escalated = warnings if decision else errors
    rounds = _rounds(body)
    high, medium, low_name = _b("Alto"), _b("Médio"), _b("Baixo")
    if not rounds:
        errors.append(f"{name}: Code review with no '### {_b('Rodada')} N' - record every round of the reviewer")
        return False, []
    if len(rounds) > MAX_ROUNDS:
        escalated.append(f"{name}: {len(rounds)} code review rounds - the maximum is {MAX_ROUNDS}; after that, escalate to the user")
    signal, fixed = False, []
    last_counts = None
    for num, rbody in rounds:
        m = COUNTS_RE.search(rbody)
        if not m:
            errors.append(f"{name}: {_b('Rodada')} {num} without the line '**{_b('Apontamentos')}**: {high} N · {medium} N · {low_name} N'")
            last_counts = None
            continue
        alto, medio, baixo = (int(x) for x in m.groups())
        last_counts = (num, alto, medio)
        if alto or medio:
            signal = True
        findings = [r for r in _table_rows(rbody) if FINDING_ID_RE.search(_cells(r)[0])]
        if (alto + medio + baixo) and not findings:
            warnings.append(f"{name}: {_b('Rodada')} {num} counts {alto + medio + baixo} finding(s) but does not list them in the table (ID R{num}-NN)")
        for r in findings:
            fid = FINDING_ID_RE.search(r).group(0)
            low = r.lower()
            hashes = HASH_CELL_RE.findall(r)
            if "corrigido" in low:
                if not hashes:
                    errors.append(f"{name}: finding {fid} '{_b('Corrigido')}' without the hash of the fix commit")
                fixed += [h.lower() for h in hashes]
            elif "descartado" in low:
                accepted = "aprovado pelo usuário" in low or (autonomous and AUTONOMOUS_RISK in low)
                if re.search(r"\|\s*Alto\s*\|", r, re.IGNORECASE) and not accepted:
                    errors.append(
                        f"{name}: {high} finding {fid} discarded without '{_b('aprovado pelo usuário')}' - "
                        f"a {high} finding is only discarded with approval"
                    )
                elif not re.search(r"descartado\s*[-–—:]\s*\S", r, re.IGNORECASE):
                    errors.append(f"{name}: finding {fid} discarded without a reason ('{_b('Descartado')} - <reason>')")
            else:
                errors.append(f"{name}: finding {fid} without a resolution ({_b('Corrigido')} + commit, or {_b('Descartado')} - reason) - nothing stays open")
    if last_counts and (last_counts[1] or last_counts[2]):
        escalated.append(
            f"{name}: the last round ({_b('Rodada')} {last_counts[0]}) has {high} {last_counts[1]} · {medium} {last_counts[2]} - "
            f"the stage only closes with a round without {high} or {medium}"
        )
    return signal, fixed


def _check_commits(corrections, fixed, root, rng, errors, warnings, name):
    listed = [h.lower() for r in _table_rows(corrections) for h in HASH_CELL_RE.findall(_cells(r)[0])]
    for h in fixed:
        if not any(x.startswith(h) or h.startswith(x) for x in listed):
            warnings.append(f"{name}: commit {h} of a fixed finding is not in the {_b('Correções')} table")
    if not rng:
        return
    log = vs._git(root, "log", "--format=%H", rng, "--")
    if log is None:
        warnings.append(f"{name}: 'git log {rng}' failed - commits of the fixes not checked")
        return
    shas = log.lower().split()
    for h in sorted(set(listed + fixed)):
        if not any(s.startswith(h) for s in shas):
            errors.append(f"{name}: the commit {h} cited in the report is not a commit of the range {rng}")


def _check_lessons(signal, project_dir, warnings, name):
    if not signal:
        return
    hint = (f"{name}: report with a {_b('Alto')}/{_b('Médio')} finding or a business item other than ✅, but no lesson "
            "recorded (run lessons.py add with review_finding / business_gap)")
    store = os.path.join(project_dir, vs.LESSONS_FILE)
    try:
        with open(store, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        warnings.append(hint)
        return
    lessons = data.get("lessons", []) if isinstance(data, dict) else []
    if not any(vs._lesson_mentions(l, name) for l in lessons if isinstance(l, dict)):
        warnings.append(hint)


def check_report(text, fdir, name, root, autonomous=False):
    """(errors, warnings) of a feature's final-validation.md.

    The report is read in the canonical structure (Portuguese names): a report with the structure in English,
    or with both mixed, goes through the same checks."""
    errors, warnings = [], []
    text = al.canon(text, REPORT_KIND)
    fm = _frontmatter(text)
    for key in ("criado_em", "atualizado_em"):
        if not DATE_RE.match(fm.get(key, "")):
            errors.append(f"{name}: front matter without '{_b(key)}: YYYY-MM-DD'")
    _check_verdict(text, errors, name)
    rng = _check_range(text, root, errors, warnings, name)
    sections = _sections(text)
    _check_sections(sections, errors, name)
    signal = False
    business = _find_section(sections, "Validação de negócio")
    if business is not None:
        signal |= _check_business(business, root, errors, warnings, name)
    review = _find_section(sections, "Code review")
    fixed = []
    if review is not None:
        s, fixed = _check_review(review, errors, warnings, name, _user_decision(text), autonomous)
        signal |= s
    _check_commits(_find_section(sections, "Correções") or "", fixed, root, rng, errors, warnings, name)
    _check_lessons(signal, vs._project_dir(fdir), warnings, name)
    return errors, warnings


def _resolve(args):
    if os.path.isdir(args.target):
        fdir = os.path.abspath(args.target)
        return fdir, os.path.basename(fdir.rstrip("/\\"))
    paths = jp.from_args(args, "validate_validation")
    try:
        return paths.task(args.target), args.target
    except jp.PathError as e:
        print(f"validate_validation: invalid task ID: {e}", file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_validation.py", description="Gate of the Validation stage: final-validation.md (business + code review of the feature).")
    p.add_argument("target", help="Task ID (Jira key or slug) or the Plan/<ID_Task> directory")
    p.add_argument("--no-chain", action="store_true", help="does not chain the completion gate (validate_state)")
    p.add_argument("--strict", action="store_true", help="Treats warnings as errors")
    p.add_argument("--autonomous", action="store_true",
                   help="jarvis-sdlc after a person's OK, run decisions autonomous: the agent's own decision on a High "
                        "finding it could not fix ('accepted risk (autonomous)') is accepted")
    jp.add_arguments(p)
    args = p.parse_args(argv)

    fdir, name = _resolve(args)
    root = os.path.abspath(args.root)
    errors, warnings = [], []

    if not args.no_chain:
        print(f"--- chained gate: validate_state ({fdir}) ---")
        if vs.main([fdir, "--root", root]) != 0:
            errors.append("the completion gate (validate_state) failed - the Validation is not valid without the Verifier PASS at HEAD (there was a fix: run the Verifier again; quick profile: every task committed, last gate green, clean tree)")

    path = jp.latest(fdir, REPORT_FILE)
    if not os.path.isfile(path):
        errors.append(f"{name}: {os.path.basename(path)} missing in {fdir} - the Validation stage is mandatory before the Entrega")
    else:
        with open(path, encoding="utf-8", errors="replace") as f:
            e, w = check_report(f.read(), fdir, name, root, args.autonomous)
        errors += e
        warnings += w

    print(path)
    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")
    print(f"\nvalidate_validation: {len(errors)} error(s), {len(warnings)} warning(s) in [{name}]")
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("validate_validation", main))
