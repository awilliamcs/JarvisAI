#!/usr/bin/env python3
"""
validate_spec.py - deterministic checks of everything the Specify phase generates.

Turns the Requirement Closure Gate, the Clarify and the developer checkpoint
(Specify phase) into a verifiable pass/fail, instead of trusting the model to
remember the checks. Standard library only, zero dependencies.
Works only on the feature's markdown artifacts - never on the target
codebase - to stay stack-agnostic and tool-agnostic.

Validated artifacts (heuristic markdown inspection, not a full parser). The names below are the ones of the
Portuguese structure; the English structure (Edge Cases, Scope, Resolved, Approved...) is accepted the same
way - each artifact is read through artifact_labels.py, with the pairs of scripts/labels/{spec,clarify,context}.json:

spec.md
  ERROR  - a required section is missing
  ERROR  - an acceptance criterion has no SHALL (not testable / outside the EARS format)
  ERROR  - an Assumptions row has an empty "Chosen default" or "Rationale" cell
  ERROR  - a Requirement Traceability row has a malformed or duplicate ID
  WARN   - an acceptance criterion has SHALL but no recognizable leading EARS keyword
  WARN   - an acceptance criterion uses a vague term (adequadamente, rapidamente, properly,
           as expected...) instead of an observable value - ERROR with --strict-ears
  WARN   - an IF/THEN criterion has no concrete result after the SHALL: no number,
           HTTP status, text between quotes/backticks nor result verb (reject, return,
           error, message, status, exception, log) - ERROR with --strict-ears
  WARN   - placeholder lines from the template are still present (spec not filled in)
  WARN   - the open questions are not explicitly resolved
  WARN   - (--jev) semantic lint by the JEV: criterion possibly not observable, with more than one
           requirement or ambiguous (p below the threshold) - ERROR with --strict-jev; INFO in shadow mode;
           JEV unavailable = INFO and nothing changes (it is never a gate)

clarify.md (required whenever there is a spec.md)
  ERROR  - the file does not exist
  ERROR  - header **Spec:** or **Escopo:** missing / invalid scope
  ERROR  - one of the sections Casos de Borda, Estados Vazios, Tratamento de Erros, Decisões de Desenvolvimento or
           Dimensões Implícitas is missing (a missing Decisões de Desenvolvimento is only a WARN when the
           developer checkpoint is already Aprovado: a feature approved before the section existed resumes as it is)
  ERROR  - a category has no item and no "N/A porque ..."
  ERROR  - malformed or duplicate CLR-NN ID; empty answer; status invalid or Aberto
  ERROR  - a Resolvido item does not cite a Requirement ID that exists in the spec (in Decisões de Desenvolvimento
           a Resolvido item may instead cite the spec's Fora do Escopo, or have its CLR-NN in the spec's Assumptions)
  ERROR  - a Premissa item whose CLR-NN does not appear in the spec's Assumptions
  ERROR  - an N/A item without justification ("N/A porque ...")
  ERROR  - incomplete dimension sweep for the declared scope
  WARN   - placeholder lines from the template are still present
  WARN   - developer checkpoint pending (ERROR with --checkpoint)
  ERROR  - with --checkpoint: status other than Aprovado, verifier or date missing, or
           'Verificado por' with automatic advance without the user's request quoted / presumed
           justification ("non-interactive session", "assumption") - approval.py

context.md (only when the discuss ran)
  ERROR  - required section missing or **Spec:** reference missing
  WARN   - placeholder lines from the template are still present

Usage:
  python3 <jarvis-root>/scripts/validate_spec.py [target] [--root DIR] [--project NAME] [--base DIR] [--strict] [--checkpoint] [--strict-ears]

  Invoke it from the directory of the skill that ships this script (not from the project root).
  target        Path to a spec.md, a feature directory, a task ID or
                the project's Plan/ directory. Omitted -> detects the only feature in <base>/<Project>/Plan/.
  --root        Project repository, used to detect the project name (default: current directory).
  --project     Project name (default: $JARVIS_PROJECT or the root folder of the git repository).
  --base        Base directory of the artifacts (default: $JARVIS_ARTIFACTS_DIR).
  --strict      Treats warnings as errors.
  --checkpoint  Requires the developer checkpoint approved in clarify.md (use it when
                closing the Specify, before moving on to the next phase).
  --strict-ears Treats the vagueness lint of the EARS criteria as ERROR (vague term and
                IF/THEN without a concrete result). Use it in the Grande and Complexo scopes.
  --jev         Semantic lint of the criteria by the JEV (TypeSafe) of the company of --company:
                observable? a single requirement? unambiguous? (jev_decide.spec_criteria). WARN.
  --strict-jev  With --jev, the JEV findings become ERROR (never in shadow mode).

Exit codes: 0 passed, 1 errors found (or warnings with --strict), 2 usage error.
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import unicodedata
from approval import check_approval  # noqa: E402

# Guarantees UTF-8 output (the Windows console uses cp1252 by default and corrupts accents).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

REQUIRED_SECTIONS = [
    "Problem Statement",
    "Out of Scope",
    "Assumptions & Open Questions",
    "User Stories",
    "Requirement Traceability",
]

CLARIFY_CATEGORIES = ["Casos de Borda", "Estados Vazios", "Tratamento de Erros"]
# Fourth category: the implementation decisions the development would otherwise stop to ask (scope boundary, new
# dependency, existing tests in conflict, contract change, data migration, how to test). Asked in the Specify, so
# the Execute applies them instead of stopping (references/specify.md › Development decisions).
CLARIFY_DECISIONS_SECTION = "Decisões de Desenvolvimento"
OUT_OF_SCOPE_RE = re.compile(r"fora do escopo|out of scope", re.IGNORECASE)
CLARIFY_DIMENSIONS_SECTION = "Dimensões Implícitas"
CLARIFY_CHECKPOINT_SECTION = "Checkpoint do Desenvolvedor"
CLARIFY_STATUS = {"resolvido", "premissa", "n/a"}
CLARIFY_SCOPES = {"medio", "grande", "complexo"}

# Same dimensions as the canonical table in references/specify.md.
IMPLICIT_DIMENSIONS = [
    "Validação de entrada e limites",
    "Estados de falha / falha parcial",
    "Idempotência / retry / tratamento de duplicatas",
    "Fronteiras de autenticação e rate limits",
    "Concorrência / ordenação",
    "Ciclo de vida / expiração de dados",
    "Observabilidade",
    "Falha de dependência externa",
    "Integridade de transições de estado",
]

CONTEXT_SECTIONS = ["Fronteira da Feature", "Decisões de Implementação", "Ideias Adiadas"]

ID_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")
REQ_ID_TOKEN_RE = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")
CLR_ID_RE = re.compile(r"^CLR-\d{2,}$")
PLACEHOLDER_RE = re.compile(r"^\s*\[.+\]\s*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NA_JUSTIFIED_RE = re.compile(r"^\s*n/?a\s+(porque|because|pois)\b\s*\S", re.IGNORECASE)

# Vagueness lint (A5): terms that do not become a test. Whole word, case-insensitive and
# accent-insensitive, optional plural. 'seguro' only counts without qualification
# ('seguro contra X' passes). Replace with an observable value: status code, message, limit.
VAGUE_TERMS = [
    "adequadamente", "corretamente", "apropriadamente", "apropriado", "devidamente",
    "rapidamente", "rápido", "lento", "eficiente", "elegante", "de forma elegante",
    "amigável", "intuitivo", "simples", "bom", "boa", "melhor", "otimizado", "robusto",
    "seguro", "suficiente", "razoável",
    "properly", "correctly", "appropriately", "quickly", "fast", "gracefully",
    "efficiently", "user-friendly", "robust", "reasonable", "as expected", "conforme esperado",
]
_ACCENTS = {"a": "aáàâã", "e": "eéê", "i": "ií", "o": "oóôõ", "u": "uú", "c": "cç"}


def _term_pattern(term):
    """Regex of a term: optional accents, flexible spaces, optional hyphen."""
    parts = []
    for ch in term.lower():
        base = unicodedata.normalize("NFKD", ch)[0]
        if base in _ACCENTS:
            parts.append("[" + _ACCENTS[base] + "]")
        elif ch == " ":
            parts.append(r"\s+")
        elif ch == "-":
            parts.append(r"[-\s]?")
        else:
            parts.append(re.escape(ch))
    return "".join(parts)


VAGUE_RE = re.compile(
    r"\b(" + "|".join(_term_pattern(t) for t in sorted(VAGUE_TERMS, key=len, reverse=True)) + r")(?:e?s)?\b",
    re.IGNORECASE,
)
# A qualified 'seguro' ('seguro contra replay', 'seguro quanto a X') is not vague.
SEGURO_QUALIFIED_RE = re.compile(r"\s+(contra|quanto|de|para|em|por|com|a|à|ao|aos)\b", re.IGNORECASE)
# What makes the result of an IF/THEN concrete: a number (includes the HTTP status), text between
# quotes/backticks or a result word.
CONCRETE_RESULT_RE = re.compile(
    r"\d|\b[1-5]\d\d\b|\"[^\"]+\"|'[^']+'|`[^`]+`|“[^”]+”|‘[^’]+’"
    r"|rejeit|reject|retorn|return|erro|error|mensagem|message|status|exce|throw|log",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------- #
# Markdown utilities
# --------------------------------------------------------------------------- #

def normalize(text):
    """Lower case, no accents, collapsed spaces - to compare labels."""
    nfkd = unicodedata.normalize("NFKD", text)
    no_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", no_accents).strip().lower()


def resolve_spec(target, plan_dir):
    """Returns the path of a spec.md from a file, a directory or automatic detection."""
    if target:
        if os.path.isfile(target):
            return target
        if os.path.isdir(target):
            if jp.has_doc(target, "spec.md"):
                return jp.latest(target, "spec.md")  # latest version (spec_vN.md)
            # maybe it is the Plan/ directory of a project
            return _autodetect(target)
        # Not a path: treats it as a feature name in <base>/<Project>/Plan/<name>/
        if jp.has_doc(os.path.join(plan_dir, target), "spec.md"):
            return jp.latest(os.path.join(plan_dir, target), "spec.md")
        return None
    return _autodetect(plan_dir)


def _autodetect(base):
    if not base or not os.path.isdir(base):
        return None
    features = [
        d for d in sorted(os.listdir(base))
        if jp.has_doc(os.path.join(base, d), "spec.md")
    ]
    if len(features) == 1:
        return jp.latest(os.path.join(base, features[0]), "spec.md")
    if len(features) == 0:
        return None
    # Ambiguous: signals the caller with the list (usage error -> exit 2).
    print(
        "validate_spec: several tasks found; pass one explicitly:\n  "
        + "\n  ".join(os.path.join(base, f, "spec.md") for f in features),
        file=sys.stderr,
    )
    raise SystemExit(2)


def split_row(line):
    cells = line.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def is_separator(line):
    return bool(re.match(r"^\s*\|?[\s:|-]+\|?\s*$", line)) and "-" in line


def section_bounds(lines, name):
    """Returns the line indexes (start, end) of the body of a `## name` section."""
    target = normalize(name)
    start = None
    for i, ln in enumerate(lines):
        m = re.match(r"^#{1,3}\s+(.+?)\s*$", ln.strip())
        if m and normalize(m.group(1)) == target:
            start = i + 1
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start, len(lines)):
        if re.match(r"^#{1,3}\s+\S", lines[j]):
            end = j
            break
    return (start, end)


def table_rows(lines, bounds):
    """Data rows (without header and separator) of the tables inside the section."""
    rows = [(i + 1, lines[i]) for i in range(*bounds) if lines[i].strip().startswith("|")]
    data = [(n, r) for n, r in rows if not is_separator(r)]
    return data[1:] if data else []


def section_text(lines, bounds):
    """Text of the section without HTML comments."""
    body = "\n".join(lines[bounds[0]:bounds[1]])
    return re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)


def header_value(lines, label):
    """Value of a `**Label:** value` line (or `- **Label:** value`)."""
    target = normalize(label)
    for ln in lines:
        m = re.match(r"^\s*(?:[-*]\s+)?\*\*(.+?):?\*\*\s*:?\s*(.*)$", ln)
        if m and normalize(m.group(1).rstrip(":")) == target:
            return m.group(2).strip().strip("`").strip()
    return None


def classify_ears(text):
    """Returns (ok, note). ok requires a SHALL; note records the EARS pattern."""
    t = text.strip()
    low = t.lower()
    has_shall = bool(re.search(r"\bshall\b", low))
    if not has_shall:
        return (False, "no SHALL")
    kws = []
    if re.search(r"\bwhile\b", low):
        kws.append("WHILE")
    if re.search(r"\bwhen\b", low):
        kws.append("WHEN")
    if re.match(r"^\s*if\b", low) or re.search(r"\bif\b.*\bthen\b", low):
        kws.append("IF/THEN")
    if re.search(r"\bwhere\b", low):
        kws.append("WHERE")
    if len(kws) >= 2:
        return (True, "complex (" + "+".join(kws) + ")")
    if kws:
        pattern = {
            "WHILE": "state-driven",
            "WHEN": "event-driven",
            "IF/THEN": "unwanted-behavior",
            "WHERE": "optional-feature",
        }[kws[0]]
        return (True, pattern)
    if re.match(r"^\s*the\b", low):
        return (True, "ubiquitous")
    return (True, "warn: SHALL present but no EARS lead keyword")


def vague_terms(text):
    """Vague terms (VAGUE_TERMS) present in the criterion, as written, without repetition."""
    found, seen = [], set()
    for m in VAGUE_RE.finditer(text):
        key = normalize(m.group(1))
        if key.startswith("segur") and SEGURO_QUALIFIED_RE.match(text[m.end():]):
            continue
        if key in seen:
            continue
        seen.add(key)
        found.append(m.group(0))
    return found


def ifthen_without_result(text):
    """True for an IF/THEN criterion whose response (after the SHALL) has nothing concrete."""
    low = text.lower()
    if not (re.match(r"^\s*if\b", low) or re.search(r"\sthen\s", low)):
        return False
    m = re.search(r"\bshall\b", low)
    if not m:
        return False
    return not CONCRETE_RESULT_RE.search(text[m.end():])


def iter_acceptance_criteria(lines):
    """(line number, text) of each numbered criterion under 'Acceptance Criteria', without template placeholders."""
    in_ac = False
    for i, ln in enumerate(lines, start=1):
        stripped = ln.strip()
        if re.match(r"^\*{0,2}Acceptance Criteria\b", stripped):
            in_ac = True
            continue
        if not in_ac:
            continue
        m = re.match(r"^\s*\d+\.\s+(.*)$", ln)
        if m:
            item = re.sub(r"<!--.*?-->", "", m.group(1)).strip()
            if PLACEHOLDER_RE.match(item):
                continue  # template line left unchanged
            yield i, item
        elif re.match(r"^#{1,3}\s", ln) or stripped.startswith("**") or stripped.startswith("---"):
            in_ac = False


JEV_LABELS = {
    "observable": "outcome possibly not observable/testable",
    "single": "possibly more than one requirement in the same criterion",
    "unambiguous": "possibly ambiguous (more than one interpretation)",
}


def check_spec_jev(lines, company, strict_jev=False, config=None, args=None, explicit=True):
    """Semantic lint of the acceptance criteria by the JEV. Returns (errors, warnings, infos).

    It is never a gate: JEV unavailable becomes an INFO line; in shadow mode, the findings come out as
    INFO (recorded for calibration) and do not change the exit code.
    """
    import jev
    import jev_decide
    errors, warnings, infos = [], [], []
    criteria = [{"id": f"L{i}", "line": i, "text": item} for i, item in iter_acceptance_criteria(lines)]
    if not criteria:
        return errors, warnings, ["jev: no acceptance criterion to evaluate"]
    try:
        cfg = jev.resolve(company, False, config)
        result = jev_decide.spec_criteria(cfg, criteria)
    except jev.JevUnavailable as e:
        # Implicit (--jev not given: it runs whenever the company's JEV is enabled): disabled = silence, not a line.
        return errors, warnings, ([f"jev unavailable ({e}) - semantic lint skipped"] if explicit else [])
    threshold = jev_decide.thresholds_for("spec-criteria", cfg)["act"]
    sink = errors if (strict_jev and not cfg["shadow"]) else warnings
    flagged = 0
    for c in criteria:
        r = result.get(c["id"], {})
        for key, label in JEV_LABELS.items():
            p = r.get(key)
            if p is None or p >= threshold:
                continue
            flagged += 1
            msg = f"L{c['line']}: jev - {label} (p={p:.2f}, threshold {threshold:.2f}): {c['text'][:60]}"
            if cfg["shadow"]:
                infos.append("jev (shadow) " + msg)
            else:
                sink.append(msg)
    infos.append(f"jev: {len(criteria)} criterion(s) evaluated by the model {cfg['model']}, {flagged} finding(s)"
                 + (" - shadow mode: record only" if cfg["shadow"] else ""))
    jev.record_calls(args, cfg, "spec-criteria", "shadow" if cfg["shadow"] else ("act" if flagged else "ok"),
                     answer=f"{flagged}/{len(criteria)}")
    return errors, warnings, infos


# --------------------------------------------------------------------------- #
# spec.md
# --------------------------------------------------------------------------- #

def check_spec(lines, require_checkpoint=False, strict_ears=False):
    """Validates the spec.md. Returns (errors, warnings, info) - info feeds the cross-check.

    strict_ears: the vagueness lint (vague term, IF/THEN without a concrete result) becomes ERROR.
    """
    errors, warnings = [], []
    info = {"req_ids": set(), "assumptions_text": ""}
    vague_sink = errors if strict_ears else warnings

    # 1. Required sections.
    for name in REQUIRED_SECTIONS:
        if section_bounds(lines, name) is None:
            errors.append(f"missing required section: ## {name}")

    # 2. Acceptance criteria in the EARS format (they have a SHALL).
    for i, item in iter_acceptance_criteria(lines):
        ok, note = classify_ears(item)
        if not ok:
            errors.append(f"L{i}: acceptance criterion has no SHALL (not testable): {item[:70]}")
        elif note.startswith("warn"):
            warnings.append(f"L{i}: acceptance criterion has SHALL but no EARS keyword (WHEN/WHILE/WHERE/IF or the ubiquitous 'The … shall'): {item[:60]}")
        # Vagueness lint (A5): WARN by default, ERROR with --strict-ears.
        for term in vague_terms(item):
            vague_sink.append(f"L{i}: criterion with vague term '{term}' - replace it with an observable value (status code, message, limit)")
        if ok and ifthen_without_result(item):
            vague_sink.append(f"L{i}: IF/THEN criterion without a concrete result (after the SHALL: no number, HTTP status, quoted text or result verb): {item[:60]}")

    # 3. Cells of the Assumptions table filled in.
    b = section_bounds(lines, "Assumptions & Open Questions")
    if b:
        info["assumptions_text"] = section_text(lines, b)
        template_seen = False
        for _, r in table_rows(lines, b):
            cells = split_row(r)
            if len(cells) < 3:
                continue
            assumption, chosen, rationale = cells[0], cells[1], cells[2]
            if PLACEHOLDER_RE.match(assumption) and PLACEHOLDER_RE.match(chosen):
                template_seen = True
                continue
            if not chosen or PLACEHOLDER_RE.match(chosen):
                errors.append(f"assumption '{assumption[:40]}' has an empty 'Chosen default'")
            if not rationale or PLACEHOLDER_RE.match(rationale):
                errors.append(f"assumption '{assumption[:40]}' has an empty 'Rationale'")
        if template_seen:
            warnings.append("the Assumptions table still contains placeholder lines from the template")
        # open questions line
        oq = [lines[i] for i in range(*b) if "open questions" in lines[i].lower()]
        oq_clean = re.sub(r"[*_]", "", " ".join(oq)).lower()
        if not oq:
            warnings.append("no 'Open questions:' line in the Assumptions section")
        elif not re.search(r"open questions.*:\s*none", oq_clean):
            msg = "the open questions are not recorded as resolved ('Open questions: none')"
            if require_checkpoint:
                errors.append(msg + " - the Specify does not close with open questions: resolve them, record them as "
                              + al.both("Premissa", "clarify") + " or mark them N/A")
            else:
                warnings.append(msg)

    # 4. Requirement Traceability IDs.
    b = section_bounds(lines, "Requirement Traceability")
    if b:
        template_seen = False
        for _, r in table_rows(lines, b):
            cells = split_row(r)
            if not cells:
                continue
            rid = cells[0]
            if PLACEHOLDER_RE.match(rid) or "[" in rid:
                template_seen = True
                continue
            if not rid:
                continue
            if not ID_RE.match(rid):
                errors.append(f"malformed requirement ID: '{rid}' (expected e.g. AUTH-01)")
            elif rid in info["req_ids"]:
                errors.append(f"duplicate requirement ID: '{rid}'")
            else:
                info["req_ids"].add(rid)
        if template_seen and not info["req_ids"]:
            warnings.append("Requirement Traceability has only template lines (no real IDs yet)")

    return errors, warnings, info


# --------------------------------------------------------------------------- #
# clarify.md
# --------------------------------------------------------------------------- #

def check_clarify(lines, spec_info, require_checkpoint):
    errors, warnings = [], []
    template_seen = False

    def both(term):
        return al.both(term, "clarify")

    na_because = f"'{both('N/A porque')} ...'"
    scopes = f"{both('Médio')} | {both('Grande')} | {both('Complexo')}"

    # Header.
    if not header_value(lines, "Spec"):
        errors.append("clarify: header '**Spec:**' missing or empty")
    scope_raw = header_value(lines, "Escopo")
    scope = normalize(scope_raw) if scope_raw else ""
    if not scope_raw:
        errors.append(f"clarify: header '**{both('Escopo')}:**' missing ({scopes})")
    elif PLACEHOLDER_RE.match(scope_raw) or scope not in CLARIFY_SCOPES:
        errors.append(f"clarify: invalid scope '{scope_raw}' (expected {scopes})")
        scope = ""

    # Required categories.
    seen_ids = set()
    approved = checkpoint_approved(lines)
    for cat in CLARIFY_CATEGORIES + [CLARIFY_DECISIONS_SECTION]:
        decisions = cat == CLARIFY_DECISIONS_SECTION
        b = section_bounds(lines, cat)
        if b is None:
            if decisions and approved:
                warnings.append(f"clarify: no '## {both(cat)}' section - the checkpoint was approved before it existed; "
                                "a new feature records the development decisions there")
            else:
                errors.append(f"clarify: missing required section: ## {both(cat)}")
            continue
        rows = table_rows(lines, b)
        real = 0
        for n, r in rows:
            cells = split_row(r)
            if len(cells) < 5:
                errors.append(f"clarify L{n}: row in '{both(cat)}' with fewer than 5 columns (ID | {both('Pergunta / cenário')} | "
                              f"{both('Resposta')} | {both('Registrado na spec')} | Status)")
                continue
            cid, question, answer, recorded, status = cells[:5]
            if all(not c or PLACEHOLDER_RE.match(c) for c in (question, answer, recorded)):
                template_seen = True
                continue
            real += 1
            label = cid or f"L{n}"
            if not CLR_ID_RE.match(cid):
                errors.append(f"clarify L{n}: malformed ID '{cid}' (expected CLR-01)")
            elif cid in seen_ids:
                errors.append(f"clarify L{n}: duplicate ID '{cid}'")
            else:
                seen_ids.add(cid)
            if not question or PLACEHOLDER_RE.match(question):
                errors.append(f"clarify {label}: '{both('Pergunta / cenário')}' is empty")
            if not answer or PLACEHOLDER_RE.match(answer):
                errors.append(f"clarify {label}: '{both('Resposta')}' is empty")

            st = normalize(status)
            if st == "aberto":
                errors.append(f"clarify {label}: open item - resolve it, record it as {both('Premissa')} or mark it N/A")
            elif st not in CLARIFY_STATUS:
                errors.append(f"clarify {label}: invalid status '{status}' ({both('Resolvido')} | {both('Premissa')} | N/A)")
            elif st == "resolvido":
                refs = set(REQ_ID_TOKEN_RE.findall(recorded)) - {cid}
                refs = {x for x in refs if not x.startswith("CLR-")}
                if not refs and decisions:
                    # a decision of a person that is no requirement: the spec's Out of Scope, or its Assumptions
                    # table (Confirmed? = y) carrying the CLR-NN
                    in_assumptions = cid and re.search(r"\b" + re.escape(cid) + r"\b", spec_info["assumptions_text"])
                    if not (OUT_OF_SCOPE_RE.search(recorded) or in_assumptions):
                        errors.append(f"clarify {label}: {both('Resolvido')} without a Requirement ID, 'Out of Scope' / "
                                      f"'Fora do Escopo' or its {cid or 'CLR-NN'} in the spec's Assumptions")
                elif not refs:
                    errors.append(f"clarify {label}: {both('Resolvido')} without a Requirement ID in '{both('Registrado na spec')}'")
                else:
                    missing = sorted(refs - spec_info["req_ids"])
                    if missing:
                        errors.append(f"clarify {label}: Requirement ID(s) {', '.join(missing)} do not exist in the spec's Requirement Traceability")
            elif st == "premissa":
                if cid and not re.search(r"\b" + re.escape(cid) + r"\b",spec_info["assumptions_text"]):
                    errors.append(f"clarify {label}: {both('Premissa')} not recorded in the spec's 'Assumptions & Open Questions' (include '{cid}' in the assumption text)")
            elif st == "n/a":
                if not NA_JUSTIFIED_RE.match(answer):
                    errors.append(f"clarify {label}: N/A without justification (the answer must start with {na_because})")

        if real == 0:
            body = section_text(lines, b)
            if not re.search(r"\bn/?a\s+(porque|because|pois)\b\s*\S", body, re.IGNORECASE):
                errors.append(f"clarify: '{both(cat)}' has no item and no {na_because}")

    # Sweep of the implicit dimensions.
    b = section_bounds(lines, CLARIFY_DIMENSIONS_SECTION)
    if b is None:
        errors.append(f"clarify: missing required section: ## {both(CLARIFY_DIMENSIONS_SECTION)}")
    else:
        covered = set()
        known = {normalize(d): d for d in IMPLICIT_DIMENSIONS}
        for n, r in table_rows(lines, b):
            cells = split_row(r)
            if len(cells) < 2:
                continue
            dim, resolution = cells[0], cells[1]
            key = normalize(dim)
            if not resolution or PLACEHOLDER_RE.match(resolution):
                if key in known:
                    template_seen = True
                    errors.append(f"clarify L{n}: dimension '{dim}' without resolution (Requirement ID, CLR-NN or {na_because})")
                continue
            if normalize(resolution).startswith("n/a") and not NA_JUSTIFIED_RE.match(resolution):
                errors.append(f"clarify L{n}: dimension '{dim}' marked N/A without justification ({na_because})")
            refs = {x for x in REQ_ID_TOKEN_RE.findall(resolution) if not x.startswith("CLR-")}
            missing = sorted(refs - spec_info["req_ids"])
            if missing:
                errors.append(f"clarify L{n}: dimension '{dim}' cites Requirement ID(s) that do not exist in the spec: {', '.join(missing)}")
            clr_refs = {x for x in REQ_ID_TOKEN_RE.findall(resolution) if x.startswith("CLR-")}
            for x in sorted(clr_refs - seen_ids):
                errors.append(f"clarify L{n}: dimension '{dim}' cites '{x}', which does not exist in the categories")
            if key in known:
                covered.add(key)
            else:
                warnings.append(f"clarify L{n}: unknown dimension '{dim}' (use the names of the table in specify.md)")

        remaining_na = re.search(r"demais dimens\w*\s+n/?a|remaining dimensions\s+n/?a", normalize(section_text(lines, b)))
        missing_dims = [known[k] for k in known if k not in covered]
        if scope in ("grande", "complexo") and missing_dims:
            errors.append("clarify: scope " + scope_raw + " requires every implicit dimension; missing: "
                          + "; ".join(both(d) for d in missing_dims))
        elif scope == "medio" and missing_dims and not remaining_na:
            errors.append(f"clarify: scope {both('Médio')} - list the missing dimensions or add the line "
                          "'Remaining dimensions N/A for this scope.' / 'Demais dimensões N/A para este escopo.'")

    if template_seen:
        warnings.append("clarify: still contains placeholder lines from the template")

    # Developer checkpoint.
    b = section_bounds(lines, CLARIFY_CHECKPOINT_SECTION)
    if b is None:
        errors.append(f"clarify: missing required section: ## {both(CLARIFY_CHECKPOINT_SECTION)}")
    else:
        body = lines[b[0]:b[1]]
        status = header_value(body, "Status") or ""
        who = header_value(body, "Verificado por") or ""
        date = header_value(body, "Data") or ""
        problems = []
        if normalize(status) != "aprovado":
            problems.append(f"status '{status or 'empty'}' (expected {both('Aprovado')})")
        if not who or PLACEHOLDER_RE.match(who):
            problems.append(f"'{both('Verificado por')}' is empty")
        else:
            problems.extend(check_approval(who, both("Verificado por")))
        if not DATE_RE.match(date):
            problems.append(f"invalid '{both('Data')}' '{date or 'empty'}' (YYYY-MM-DD)")
        if problems:
            msg = "clarify: developer checkpoint pending - " + "; ".join(problems)
            if require_checkpoint:
                errors.append(msg)
            else:
                warnings.append(msg + " (required with --checkpoint before leaving the Specify)")

    return errors, warnings


def checkpoint_approved(lines):
    """True when the developer checkpoint of the clarify.md says Aprovado / Approved (any verifier, any date)."""
    b = section_bounds(lines, CLARIFY_CHECKPOINT_SECTION)
    return bool(b) and normalize(header_value(lines[b[0]:b[1]], "Status") or "") == "aprovado"


# --------------------------------------------------------------------------- #
# context.md
# --------------------------------------------------------------------------- #

def check_context(lines):
    errors, warnings = [], []
    if not header_value(lines, "Spec"):
        errors.append("context: header '**Spec:**' missing or empty")
    for name in CONTEXT_SECTIONS:
        if section_bounds(lines, name) is None:
            errors.append(f"context: missing required section: ## {al.both(name, 'context')}")
    placeholders = [
        n for n, ln in enumerate(lines, start=1)
        if re.match(r"^\s*(-\s+)?\[[^\]]+\]\s*$", ln) and not ln.strip().startswith("[!")
    ]
    if placeholders:
        warnings.append(f"context: still contains placeholder lines from the template (L{', L'.join(map(str, placeholders[:5]))})")
    return errors, warnings


# --------------------------------------------------------------------------- #

def read_lines(path, kind=None):
    """Lines of the artifact with the canonical structure (Portuguese names): the artifact may be written with the
    English structure, the Portuguese one or a mix of both (artifact_labels). Nothing is written to disk.

    The spec is read without converting values: none of its checks depends on a fixed value, and the criteria and
    the cells appear in the messages as they were written."""
    return al.read(path, kind, values=kind != "spec").splitlines()


def development_decisions(clarify_path):
    """The rows of the Development Decisions of a clarify.md, for whoever has to show them (the approver's notice of
    jarvis-sdlc): [{id, question, answer, recorded, status}], status normalized to resolvido | premissa | n/a. [] when
    the file or the section is missing, or the section is only `N/A because ...`."""
    if not clarify_path or not os.path.isfile(clarify_path):
        return []
    lines = read_lines(clarify_path, "clarify")
    b = section_bounds(lines, CLARIFY_DECISIONS_SECTION)
    out = []
    for _, r in table_rows(lines, b) if b else []:
        cells = split_row(r)
        if len(cells) < 5 or not CLR_ID_RE.match(cells[0]):
            continue
        cid, question, answer, recorded, status = cells[:5]
        if all(not c or PLACEHOLDER_RE.match(c) for c in (question, answer)):
            continue
        out.append({"id": cid, "question": question, "answer": answer, "recorded": recorded, "status": normalize(status)})
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_spec.py", description="Checks of everything the Specify phase generates (spec.md, clarify.md, context.md).")
    p.add_argument("target", nargs="?", default=None)
    jp.add_arguments(p)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--checkpoint", action="store_true", help="requires the developer checkpoint approved in clarify.md")
    p.add_argument("--strict-ears", action="store_true", help="vague term and IF/THEN without a concrete result in the criteria become ERROR (Grande/Complexo scope)")
    p.add_argument("--jev", dest="jev", action="store_true", default=None, help="semantic lint of the criteria by the JEV (TypeSafe) of the company of --company: observable, single, unambiguous (WARN). Default: on whenever that JEV is enabled; --no-jev turns it off")
    p.add_argument("--no-jev", dest="jev", action="store_false", help="does not consult the JEV in this run")
    p.add_argument("--strict-jev", action="store_true", help="the JEV findings become ERROR (never in shadow mode)")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    plan_dir = None if args.target and os.path.exists(args.target) else jp.from_args(args, "validate_spec").plan
    spec = resolve_spec(args.target, plan_dir)
    if not spec:
        print("validate_spec: could not locate a spec.md. Pass a path or the task ID, and check JARVIS_ARTIFACTS_DIR / --project.", file=sys.stderr)
        return 2

    feature_dir = os.path.dirname(os.path.abspath(spec))
    results = []  # (file, errors, warnings)
    infos = []

    spec_lines = read_lines(spec, "spec")
    errors, warnings, info = check_spec(spec_lines, args.checkpoint, args.strict_ears)
    # None = implicit: only the company's block (--company), never the root one, so that a gate run without a company
    # (tests, ad hoc checks) sends nothing to the API; True = --jev (root block fallback as before); False = --no-jev
    if args.jev is True or (args.jev is None and getattr(args, "company", None)):
        je, jw, infos = check_spec_jev(spec_lines, getattr(args, "company", None), args.strict_jev, args.config, args,
                                       explicit=bool(args.jev))
        errors += je
        warnings += jw
    results.append((spec, errors, warnings))

    clarify = jp.latest(feature_dir, "clarify.md")
    if os.path.isfile(clarify):
        e, w = check_clarify(read_lines(clarify, "clarify"), info, args.checkpoint)
    else:
        e, w = ["clarify.md missing - every spec.md requires the Clarify pass (see references/specify.md)"], []
    results.append((clarify, e, w))

    context = jp.latest(feature_dir, "context.md")
    if os.path.isfile(context):
        e, w = check_context(read_lines(context, "context"))
        results.append((context, e, w))

    total_e = total_w = 0
    for path, errs, warns in results:
        print(f"{path}")
        if not errs and not warns:
            print("  OK")
        for w in warns:
            print(f"  WARN  {w}")
        for e in errs:
            print(f"  ERROR {e}")
        if path == spec:
            for i in infos:
                print(f"  INFO  {i}")
        total_e += len(errs)
        total_w += len(warns)

    fail = total_e or (total_w and args.strict)
    checked = ", ".join(os.path.basename(r[0]) for r in results)
    print(f"\nvalidate_spec: {total_e} error(s), {total_w} warning(s) in {feature_dir} ({checked})")
    return 1 if fail else 0


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("validate_spec", main))
