#!/usr/bin/env python3
"""
validate_plan.py - deterministic checks of the plan.md (Plan phase / Technical Blueprint).

Turns the structure of the technical blueprint and the Architectural Review checkpoint
into a verifiable pass/fail, instead of trusting the model to remember the
checks. Standard library only, zero dependencies. Works only on the feature's
markdown artifacts - never on the target codebase - to stay stack-agnostic and
tool-agnostic. Reuses the markdown utilities of validate_spec.py.

What it checks (heuristic markdown inspection, not a full parser; the section and label names below are the
ones of the Portuguese structure, and the English structure is accepted the same way):
  ERROR  - the plan.md does not exist (or only the old design.md exists)
  ERROR  - header **Spec:** missing
  ERROR  - a required section is missing
  ERROR  - Decisões Arquiteturais with no decision and no "N/A porque ..."; decision
           with an empty Escolha or Justificativa
  ERROR  - Modelos de Dados, Contratos de API or Dependências with no real content and no
           "N/A porque ..."
  ERROR  - API contract with an empty Entrada, Saída or Erros
  ERROR  - dependency not allowed by the Constitution (expected Sim | Emenda aprovada)
  ERROR  - concern in Riscos e Preocupações without Mitigação
  ERROR  - Cobertura de Requisitos cites an ID that does not exist in the spec, leaves a spec ID
           without a destination or has an empty destination
  WARN   - placeholder lines from the template are still present
  WARN   - architectural review pending (ERROR with --checkpoint)
  ERROR  - with --checkpoint: 'Revisado por' with automatic advance without the user's request
           quoted, or presumed justification ("non-interactive session", "assumption") - approval.py
  ERROR  - with --checkpoint: unchecked checklist item, status other than Aprovado,
           reviewer or date missing, or header **Status** other than Aprovado

Usage:
  python3 <jarvis-root>/scripts/validate_plan.py [target] [--root DIR] [--project NAME] [--base DIR] [--strict] [--checkpoint]

  Invoke it from the directory of the skill that ships this script (not from the project root).
  target        Path to a plan.md, a feature directory, a task ID or
                the project's Plan/ directory. Omitted -> detects the only feature with a plan.md in
                <base>/<Project>/Plan/.
  --root        Project repository, used to detect the project name (default: current directory).
  --project     Project name (default: $JARVIS_PROJECT or the root folder of the git repository).
  --base        Base directory of the artifacts (default: $JARVIS_ARTIFACTS_DIR).
  --strict      Treats warnings as errors.
  --checkpoint  Requires the Architectural Review approved (use it when closing the Plan, before the
                Tasks or the Execute).

Exit codes: 0 passed, 1 errors found (or warnings with --strict), 2 usage error.
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402
from approval import check_approval  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_spec import (  # noqa: E402
    DATE_RE,
    NA_JUSTIFIED_RE,
    PLACEHOLDER_RE,
    check_spec,
    header_value,
    normalize,
    section_bounds,
    section_text,
    split_row,
    table_rows,
)

REQUIRED_SECTIONS = [
    "Visão Geral da Arquitetura",
    "Decisões Arquiteturais",
    "Análise de Reúso de Código",
    "Componentes",
    "Cobertura de Requisitos",
    "Modelos de Dados",
    "Contratos de API",
    "Dependências",
    "Estratégia de Tratamento de Erros",
    "Riscos e Preocupações",
    "Revisão Arquitetural",
]

# Sections that accept "N/A porque ..." in place of content.
NA_ALLOWED = ["Decisões Arquiteturais", "Modelos de Dados", "Contratos de API", "Dependências"]

ALLOWED_DEP_STATUS = {"sim", "emenda aprovada"}
NA_ANYWHERE_RE = re.compile(r"\bn/?a\s+(porque|because|pois)\b\s*\S", re.IGNORECASE)
CHECKBOX_RE = re.compile(r"^\s*[-*]\s+\[( |x|X)\]\s+(.*)$")
REQ_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")


def read_artifact(path, kind):
    """Lines of the artifact with the canonical structure (the English names become the Portuguese ones, in memory only)."""
    return al.read(path, kind).splitlines()


def both(term):
    """A structural name of the plan.md with its English form, to cite it in a message."""
    return al.both(term, "plan")


def is_blank(cell):
    return not cell or bool(PLACEHOLDER_RE.match(cell))


def resolve_plan(target, plan_dir):
    """Returns the path of a plan.md (or the feature directory, if the plan.md does not exist)."""
    if target:
        if os.path.isfile(target):
            return target
        if os.path.isdir(target):
            if jp.has_doc(target, "spec.md"):
                return jp.latest(target, "plan.md")  # latest version (plan_vN.md)
            return _autodetect(target)
        feature_dir = os.path.join(plan_dir, target)
        if os.path.isdir(feature_dir):
            return jp.latest(feature_dir, "plan.md")
        return None
    return _autodetect(plan_dir)


def _autodetect(base):
    if not base or not os.path.isdir(base):
        return None
    features = [d for d in sorted(os.listdir(base)) if jp.has_doc(os.path.join(base, d), "plan.md")]
    if len(features) == 1:
        return jp.latest(os.path.join(base, features[0]), "plan.md")
    if len(features) == 0:
        return None
    print(
        "validate_plan: several tasks found; pass one explicitly:\n  "
        + "\n  ".join(os.path.join(base, f, "plan.md") for f in features),
        file=sys.stderr,
    )
    raise SystemExit(2)


def real_rows(lines, bounds, min_cols):
    """Filled-in table rows (ignores the template ones). Returns (rows, template_seen)."""
    rows, template_seen = [], False
    for n, r in table_rows(lines, bounds):
        cells = split_row(r)
        if len(cells) < min_cols:
            continue
        if is_blank(cells[0]):
            template_seen = True
            continue
        rows.append((n, cells))
    return rows, template_seen


def has_real_content(lines, bounds):
    """True if the section has something besides placeholders, comments, tables and the template example."""
    text = re.sub(r"```.*?```", _code_block_marker, section_text(lines, bounds), flags=re.DOTALL)
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s == "---" or PLACEHOLDER_RE.match(s) or s.startswith(">"):
            continue
        if s.startswith("|"):
            continue  # tables are evaluated by real_rows
        if re.match(r"^#{1,4}\s+\[.+\]\s*$", s):
            continue  # placeholder heading, e.g. ### [Nome do Modelo]
        if re.match(r"^\*\*.+\*\*\s*:?\s*\[.+\]\s*$", s):
            continue  # **Label**: [placeholder] line
        return True
    return False


def _code_block_marker(match):
    """A real code block becomes a marker; the example model of the template disappears."""
    return "" if re.search(r"\b(ModelName|AnotherModel)\b", match.group(0)) else "CODE"


# --------------------------------------------------------------------------- #

def check_plan(lines, spec_req_ids, require_checkpoint):
    errors, warnings = [], []
    template_seen = False
    na_because = f"'{both('N/A porque')} ...'"

    if not header_value(lines, "Spec"):
        errors.append("header '**Spec:**' missing or empty")

    bounds = {}
    for name in REQUIRED_SECTIONS:
        b = section_bounds(lines, name)
        if b is None:
            errors.append(f"missing required section: ## {both(name)}")
        else:
            bounds[name] = b

    def na_justified(name):
        return bool(NA_ANYWHERE_RE.search(section_text(lines, bounds[name])))

    # Decisões Arquiteturais.
    if "Decisões Arquiteturais" in bounds:
        rows, tpl = real_rows(lines, bounds["Decisões Arquiteturais"], 4)
        template_seen |= tpl
        for n, cells in rows:
            decision, choice, _alts, why = cells[:4]
            label = decision[:40] if not is_blank(decision) else f"L{n}"
            if is_blank(choice):
                errors.append(f"decision '{label}' has no {both('Escolha')}")
            if is_blank(why):
                errors.append(f"decision '{label}' has no {both('Justificativa')}")
        if not rows and not na_justified("Decisões Arquiteturais"):
            errors.append(f"{both('Decisões Arquiteturais')} has no decision and no {na_because}")

    # Modelos de Dados.
    if "Modelos de Dados" in bounds:
        b = bounds["Modelos de Dados"]
        if not has_real_content(lines, b) and not na_justified("Modelos de Dados"):
            errors.append(f"{both('Modelos de Dados')} has no model defined and no {na_because}")

    # Contratos de API.
    if "Contratos de API" in bounds:
        b = bounds["Contratos de API"]
        rows, tpl = real_rows(lines, b, 5)
        template_seen |= tpl
        for n, cells in rows:
            op, _kind, inp, out, errs = cells[:5]
            label = op[:40] if not is_blank(op) else f"L{n}"
            for col, val in (("Entrada", inp), ("Saída", out), ("Erros", errs)):
                if is_blank(val):
                    errors.append(f"contract '{label}' has no {both(col)}")
        if not rows and not has_real_content(lines, b) and not na_justified("Contratos de API"):
            errors.append(f"{both('Contratos de API')} has no contract defined and no {na_because}")

    # Dependências.
    if "Dependências" in bounds:
        rows, tpl = real_rows(lines, bounds["Dependências"], 4)
        template_seen |= tpl
        for n, cells in rows:
            dep, allowed = cells[0], cells[3]
            label = dep[:40] if not is_blank(dep) else f"L{n}"
            if normalize(allowed) not in ALLOWED_DEP_STATUS:
                errors.append(
                    f"dependency '{label}' with '{both('Permitida no Constitution')}' = '{allowed or 'empty'}' "
                    f"(expected {both('Sim')} | {both('Emenda aprovada')} - a new dependency requires an amendment before the checkpoint)"
                )
        if not rows and not na_justified("Dependências"):
            errors.append(f"{both('Dependências')} has no dependency and no {na_because}")

    # Riscos e Preocupações: every concern has a mitigation.
    if "Riscos e Preocupações" in bounds:
        rows, tpl = real_rows(lines, bounds["Riscos e Preocupações"], 4)
        template_seen |= tpl
        for n, cells in rows:
            concern, mitigation = cells[0], cells[3]
            if is_blank(mitigation):
                errors.append(f"concern '{concern[:40] or f'L{n}'}' has no {both('Mitigação')}")

    # Cobertura de Requisitos: every spec ID has a destination, no invented ID.
    if "Cobertura de Requisitos" in bounds:
        rows, tpl = real_rows(lines, bounds["Cobertura de Requisitos"], 2)
        template_seen |= tpl
        covered = set()
        for n, cells in rows:
            rid, target = cells[0], cells[1]
            if "[" in rid:
                template_seen = True
                continue
            if not REQ_ID_RE.match(rid):
                errors.append(f"L{n}: malformed requirement ID in {both('Cobertura de Requisitos')}: '{rid}'")
                continue
            if spec_req_ids is not None and rid not in spec_req_ids:
                errors.append(f"L{n}: '{rid}' does not exist in the spec's Requirement Traceability")
            if is_blank(target):
                errors.append(f"L{n}: '{rid}' has no destination component/contract")
            covered.add(rid)
        if spec_req_ids:
            missing = sorted(spec_req_ids - covered)
            if missing:
                errors.append(f"spec requirements without a destination in {both('Cobertura de Requisitos')}: " + ", ".join(missing))

    # Revisão Arquitetural (checkpoint).
    if "Revisão Arquitetural" in bounds:
        b = bounds["Revisão Arquitetural"]
        body = lines[b[0]:b[1]]
        boxes = [CHECKBOX_RE.match(ln) for ln in body]
        boxes = [m for m in boxes if m]
        problems = []
        if not boxes:
            errors.append(f"{both('Revisão Arquitetural')} without the soundness and risk prevention checklist")
        unchecked = [m.group(2).strip() for m in boxes if m.group(1) == " "]
        if unchecked:
            problems.append(f"{len(unchecked)} unchecked checklist item(s): " + "; ".join(u[:50] for u in unchecked[:3]))
        status = header_value(body, "Status") or ""
        who = header_value(body, "Revisado por") or ""
        date = header_value(body, "Data") or ""
        if normalize(status) != "aprovado":
            problems.append(f"status '{status or 'empty'}' (expected {both('Aprovado')})")
        if is_blank(who):
            problems.append(f"'{both('Revisado por')}' is empty")
        else:
            problems.extend(check_approval(who, both("Revisado por")))
        if not DATE_RE.match(date):
            problems.append(f"invalid '{both('Data')}' '{date or 'empty'}' (YYYY-MM-DD)")
        doc_status = header_value(lines[:b[0]], "Status") or ""
        if normalize(doc_status) != "aprovado":
            problems.append(f"header '**Status**' is '{doc_status or 'empty'}' (expected {both('Aprovado')})")
        if problems:
            msg = "architectural review pending - " + "; ".join(problems)
            if require_checkpoint:
                errors.append(msg)
            else:
                warnings.append(msg + " (required with --checkpoint before the Tasks)")

    placeholder_lines = [
        n for n, ln in enumerate(lines, start=1)
        if PLACEHOLDER_RE.match(re.sub(r"^\s*[-*]\s+", "", ln)) and ln.strip()
    ]
    if template_seen or placeholder_lines:
        where = f" (L{', L'.join(map(str, placeholder_lines[:5]))})" if placeholder_lines else ""
        warnings.append("still contains placeholder lines from the template" + where)

    return errors, warnings


# --------------------------------------------------------------------------- #

def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_plan.py", description="Checks of the plan.md (Plan phase / Technical Blueprint).")
    p.add_argument("target", nargs="?", default=None)
    jp.add_arguments(p)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--checkpoint", action="store_true", help="requires the Architectural Review approved")
    args = p.parse_args(argv)

    plan_dir = None if args.target and os.path.exists(args.target) else jp.from_args(args, "validate_plan").plan
    plan = resolve_plan(args.target, plan_dir)
    if not plan:
        print("validate_plan: could not locate a plan.md. Pass a path or the task ID, and check JARVIS_ARTIFACTS_DIR / --project.", file=sys.stderr)
        return 2

    feature_dir = os.path.dirname(os.path.abspath(plan))
    if not os.path.isfile(plan):
        legacy = os.path.join(feature_dir, "design.md")
        hint = " - there is an old design.md: rename it to plan.md and fill in the new sections" if os.path.isfile(legacy) else ""
        print(f"{plan}\n  ERROR plan.md missing{hint}")
        print(f"\nvalidate_plan: 1 error(s), 0 warning(s) in {feature_dir}")
        return 1

    spec = jp.latest(feature_dir, "spec.md")
    spec_req_ids = None
    pre = []
    if os.path.isfile(spec):
        _, _, info = check_spec(read_artifact(spec, "spec"))
        spec_req_ids = info["req_ids"]
    else:
        pre.append(f"spec.md missing next to the plan.md - {both('Cobertura de Requisitos')} could not be cross-checked with the spec")

    errors, warnings = check_plan(read_artifact(plan, "plan"), spec_req_ids, args.checkpoint)
    warnings = pre + warnings

    print(plan)
    if not errors and not warnings:
        print("  OK")
    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")

    fail = errors or (warnings and args.strict)
    print(f"\nvalidate_plan: {len(errors)} error(s), {len(warnings)} warning(s) in {feature_dir}")
    return 1 if fail else 0


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("validate_plan", main))
