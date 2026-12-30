#!/usr/bin/env python3
"""
validate_jira.py - deterministic checks of the history of a Jira card (Constitution stage).

Turns the contract of the file <JARVIS_ARTIFACTS_DIR>/<Project>/Constitution/jira/<key>.md, produced by the
jira-history agent, into a verifiable pass/fail, run BEFORE Specify
consumes the file, instead of trusting the model to remember the format. Standard
library only, zero dependencies. Works only on the markdown artifact -
never on Jira nor on the target codebase - to stay agnostic of stack
and of tool.

It is also imported by validate_constitution.py, which reuses the header and
section functions (parse_frontmatter, check_header, section_bounds, meaningful).

What it checks (heuristic inspection of markdown, not a full parser):
  ERROR  - header (front matter) without valid 'criado_em'/'atualizado_em' (YYYY-MM-DD),
           with the update earlier than the creation or with a date in the future
  ERROR  - the file name is not a valid Jira key or is not lowercase (e.g. nn-1234.md)
  ERROR  - the title '# ' does not start with the key of the file
  ERROR  - a required section is missing or empty
  ERROR  - the Metadados table has no 'Chave' row or it differs from the file
  ERROR  - 'Enriquecimento pelo código' cites no file path and does not declare
           'Sem acesso ao código-fonte'
  ERROR  - 'Código-fonte' in Metadados contradicts the enrichment section
  WARN   - placeholder lines of the template are still present (file not filled in)
  WARN   - 'Critérios de aceite' lists no item
  WARN   - the text seems to be in English when the language of the artifacts is Portuguese, or in
           Portuguese when the language is English (the `language` of the company of --company; English
           by default; other languages have no content check)

Structure in both languages: the section headings, the rows of the Metadados table and the header
keys may be in Portuguese or in English (pairs in labels/jira.json); the file is read through the
canonical form (artifact_labels.canon), without being changed.

Usage:
  python3 <jarvis-root>/scripts/validate_jira.py [target] [--root DIR] [--project NAME] [--base DIR] [--language pt] [--strict]

  Invoke it from the directory of the skill that ships this script (not from the project root).
  target    Path to a .md, a card key (Jira NN-1234 or GitHub issue GH-123) or a directory with the cards.
            Omitted -> detects automatically the only file in the project's Constitution/jira/.
  --root    Project repository, used to detect the project name (default: current directory).
  --project Project name (default: $JARVIS_PROJECT or the root folder of the git repository).
  --base    Base directory of the artifacts (default: $JARVIS_ARTIFACTS_DIR).
  --language  Language of the content of the artifacts (default: the `language` of the company of --company, else English).
            Only Portuguese and English have a check of the content language; with another one (e.g. es), it is off.
            The Portuguese spelling --idioma is still accepted.
  --strict  Treats warnings as errors.
  --brief   Prints the brief of the card and exits (never a gate): metadata in one line, Summary and Acceptance
            criteria in full, Prompt information and Gaps and questions up to --max-chars (default 8000), and
            the index of the sections left in the file (Card description, Code enrichment, Dependencies and
            links, Collection history) with their size. It is what the phases after the collection load into
            the context instead of the whole file.
  --section NAME[,NAME]  Prints those sections in full and exits (Portuguese or English name; a `###`
            subsection of Code enrichment is accepted). For what the brief leaves in the file.
  --max-chars N  Size limit of the brief, in characters (default 8000). Summary and Acceptance criteria are
            never cut: when they alone exceed the limit, the brief exceeds it too.

Exit codes: 0 passed, 1 errors found (or warnings with --strict), 2 usage error.
"""

import argparse
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402

# Ensures UTF-8 output (the Windows console uses cp1252 by default and corrupts accents).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

REQUIRED_SECTIONS = [
    "Metadados",
    "Resumo",
    "Descrição do card",
    "Critérios de aceite",
    "Informações do prompt",
    "Enriquecimento pelo código",
    "Dependências e vínculos",
    "Lacunas e dúvidas",
]

KEY_RE = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PLACEHOLDER_RE = re.compile(r"\[[^\]]+\]")
# A file path with an extension, optionally with :line. e.g. src/a.ts, src/a.ts:42
PATH_RE = re.compile(r"`?[\w./\\-]+\.[A-Za-z0-9]{1,8}(:\d+)?`?")
# Accepts the declaration in Portuguese, in English and the mixed form the canonical reading may produce in a cell.
NO_CODE_RE = re.compile(r"(?:sem acesso|no access|without access)\s+(?:ao|to\s+the)\s+(?:c[oó]digo|(?:source[\s-]+)?code)", re.IGNORECASE)
# Example paths of the template (Portuguese and English), which do not count as a cited file.
TEMPLATE_PATH_RE = re.compile(r"path/(?:arquivo|file)\.ext(:\w+)?|path:(?:linha|line)")
KIND = "jira"

# Language heuristic: frequent function words with little ambiguity.
PT_WORDS = {"de", "que", "não", "para", "com", "uma", "os", "das", "dos", "ao", "pelo", "pela", "deve", "quando", "são", "é"}
EN_WORDS = {"the", "and", "should", "must", "when", "with", "for", "this", "that", "is", "are", "will", "user", "shall"}


def resolve_file(target, jira_dir):
    """Returns the path of the .md from a file, key, directory or automatic detection."""
    if target:
        if os.path.isfile(target):
            return target
        if os.path.isdir(target):
            return _autodetect(target)
        # Not a path: treated as a key in Constitution/jira/<key>.md (lowercase name)
        key = target[:-3] if target.lower().endswith(".md") else target
        if jp.has_doc(jira_dir, jp.jira_filename(key)):
            return jp.latest(jira_dir, jp.jira_filename(key))  # latest version (nn-1234_vN.md)
        # Legacy file with an uppercase name: returned so that the gate points out the rename.
        legacy = os.path.join(jira_dir, key.upper() + ".md")
        return legacy if os.path.isfile(legacy) else None
    return _autodetect(jira_dir)


def _autodetect(base):
    if not os.path.isdir(base):
        return None
    files = [f for f in sorted(os.listdir(base)) if f.lower().endswith(".md")]
    if len(files) == 1:
        return os.path.join(base, files[0])
    if not files:
        return None
    # Ambiguous: signals the caller with the list (usage error -> exit 2).
    print(
        "validate_jira: several cards found; pass one explicitly:\n  "
        + "\n  ".join(os.path.join(base, f) for f in files),
        file=sys.stderr,
    )
    raise SystemExit(2)


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_separator(line):
    return bool(re.match(r"^\s*\|?[\s:|-]+\|?\s*$", line)) and "-" in line


def section_bounds(lines, name, level=2, start=0, end=None):
    """Returns the indexes (start, end) of the body of a `## name` section (includes deeper subsections).

    Accepts text after the name (e.g. '## Regras de segurança (inegociáveis)'). With level=3
    and start/end, looks for a `### name` subsection inside the given range.
    """
    end = len(lines) if end is None else end
    hashes = "#" * level
    head = re.compile(r"^" + hashes + r"\s+" + re.escape(name) + r"(?=$|[\s(:–—-])", re.IGNORECASE)
    body_start = None
    in_fence = False
    for i in range(start, end):
        s = lines[i].strip()
        if s.startswith("```"):
            in_fence = not in_fence
        if not in_fence and head.match(s):
            body_start = i + 1
            break
    if body_start is None:
        return None
    stop = re.compile(r"^#{1," + str(level) + r"}\s+\S")
    in_fence = False
    for j in range(body_start, end):
        s = lines[j].strip()
        if s.startswith("```"):
            in_fence = not in_fence
        if not in_fence and stop.match(lines[j]):
            return (body_start, j)
    return (body_start, end)


def parse_frontmatter(lines):
    """Returns (dict of the simple YAML front matter, index of the first line after it). No front matter -> ({}, 0)."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    meta = {}
    for i in range(1, len(lines)):
        s = lines[i].strip()
        if s == "---":
            return meta, i + 1
        key, sep, value = s.partition(":")
        if sep:
            meta[key.strip().lower()] = value.strip().strip("'\"")
    return {}, 0  # unclosed front matter = missing


def parse_date(value):
    if not value or not DATE_RE.match(value):
        return None
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


def check_header(meta, today, errors):
    """Validates criado_em/atualizado_em of the header. Returns the update date (or None)."""
    created_key, updated_key = al.both("criado_em"), al.both("atualizado_em")
    if not meta:
        errors.append(f"header missing: the file must start with a front matter '---' containing {created_key} and {updated_key} (YYYY-MM-DD)")
        return None
    created = parse_date(meta.get("criado_em"))
    updated = parse_date(meta.get("atualizado_em"))
    if not created:
        errors.append(f"header: '{created_key}' missing or invalid ('{meta.get('criado_em', '')}'); use YYYY-MM-DD")
    if not updated:
        errors.append(f"header: '{updated_key}' missing or invalid ('{meta.get('atualizado_em', '')}'); use YYYY-MM-DD")
    if created and updated and updated < created:
        errors.append(f"header: '{updated_key}' ({updated}) is earlier than '{created_key}' ({created})")
    for label, d in ((created_key, created), (updated_key, updated)):
        if d and d > today:
            errors.append(f"header: '{label}' ({d}) is in the future")
    return updated


def meaningful(lines):
    """Lines with real content: no empty lines, subheadings, separators or items with only a placeholder."""
    out = []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("#") or is_separator(s) or s.startswith("```"):
            continue
        bare = re.sub(r"^[-*]\s*(\[[ xX]\]\s*)?", "", s)
        bare = PLACEHOLDER_RE.sub("", bare).strip(" -|`")
        if bare:
            out.append(s)
    return out


def metadata(lines):
    b = section_bounds(lines, "Metadados")
    meta = {}
    if not b:
        return meta
    for i in range(*b):
        ln = lines[i]
        if not ln.strip().startswith("|") or is_separator(ln):
            continue
        cells = split_row(ln)
        if len(cells) >= 2:
            meta[cells[0].lower()] = cells[1]
    return meta


def _language_code(idioma):
    return str(idioma or "").strip().lower().replace("_", "-").split("-")[0]


def is_portuguese(idioma):
    """True when the language of the artifacts is Portuguese. With no language given, the default of the flow applies (English)."""
    return _language_code(idioma) in ("pt", "portugues", "português", "portuguese")


def is_english(idioma):
    """True when the language of the artifacts is English (en, en-US, english) or was not given (the default of the flow)."""
    code = _language_code(idioma)
    return not code or code in ("en", "english", "ingles", "inglês")


def resolved_language(idioma=None):
    """The given language or, without it, the language in effect (usage configuration; English when nothing is set)."""
    if idioma and str(idioma).strip():
        return str(idioma).strip()
    try:
        return jp.resolve_language(None, None) or al.DEFAULT_LANGUAGE
    except Exception:
        return al.DEFAULT_LANGUAGE


def _language_counts(text):
    words = re.findall(r"[a-zA-ZÀ-ÿ]+", re.sub(r"`[^`]*`", "", text).lower())
    return sum(1 for w in words if w in PT_WORDS), sum(1 for w in words if w in EN_WORDS)


def language_warning(text):
    """True when the text seems to be in English."""
    pt, en = _language_counts(text)
    return en > 20 and en > pt


def portuguese_warning(text):
    """True when the text seems to be in Portuguese."""
    pt, en = _language_counts(text)
    return pt > 20 and pt > en


def language_issue(text, idioma):
    """Warning about the content language, or None: English in a Portuguese artifact, Portuguese in an English artifact.
    Other languages (es, ...) have no content heuristic."""
    if is_portuguese(idioma):
        if language_warning(text):
            return "the content seems to be in English; the language of the artifacts is Portuguese (use --language if another language was requested)"
    elif is_english(idioma) and portuguese_warning(text):
        return "the content seems to be in Portuguese; the language of the artifacts is English (use --language if another language was requested)"
    return None


def check(path, today=None, idioma=None):
    """idioma: language of the artifacts; None = the language in effect (resolved_language)."""
    today = today or datetime.date.today()
    idioma = resolved_language(idioma)
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    # Canonical structure (Portuguese names) only in memory; the number of lines does not change.
    lines = al.canon(text, KIND).splitlines()
    errors, warnings = [], []
    metadata_name = al.both("Metadados", KIND)
    enrichment_name = al.both("Enriquecimento pelo código", KIND)
    source_code_name = al.both("Código-fonte", KIND)

    # 0. Header with the creation/update dates.
    meta_header, body_start = parse_frontmatter(lines)
    check_header(meta_header, today, errors)
    file_stem = jp.split_version(os.path.basename(path))[0]  # nn-1234_v2.md -> nn-1234
    key = file_stem.upper()
    if meta_header and meta_header.get("chave") and meta_header["chave"].upper() != key:
        errors.append(f"header: 'key / chave' = '{meta_header['chave']}' differs from the file name")
    lines = [""] * body_start + lines[body_start:]  # ignores the front matter in the rest of the checks

    # 1. File name = Jira key, in lowercase.
    if not KEY_RE.match(key):
        errors.append(f"file name '{file_stem}.md' is not a valid card key (expected, e.g.: nn-1234.md, or gh-123.md for a GitHub issue)")
    elif file_stem != file_stem.lower():
        errors.append(f"file name '{file_stem}.md' must be lowercase: rename it to '{jp.jira_filename(key)}'")

    # 2. Title starts with the key.
    title = next((ln.strip() for ln in lines if re.match(r"^#\s+\S", ln.strip())), None)
    if not title:
        errors.append("title '# <KEY> - <title>' missing")
    elif not re.match(r"^#\s+" + re.escape(key) + r"\b", title):
        errors.append(f"title must start with the key '{key}': {title[:70]}")

    # 3. Required sections present and not empty.
    for name in REQUIRED_SECTIONS:
        b = section_bounds(lines, name)
        if b is None:
            errors.append(f"required section missing: ## {al.both(name, KIND)}")
        elif not meaningful(lines[b[0]:b[1]]):
            errors.append(f"empty section: ## {al.both(name, KIND)} (use 'None' / '{al.both('Não informado', KIND)}' when there is no content)")

    # 4. Metadata: key consistent with the file.
    meta = metadata(lines)
    if section_bounds(lines, "Metadados"):
        chave = meta.get("chave")
        if not chave:
            errors.append(f"{metadata_name} without the '{al.both('Chave', KIND)}' row")
        elif chave.upper() != key:
            errors.append(f"{metadata_name} '{al.both('Chave', KIND)}' = '{chave}' differs from the file '{key}'")

    # 5. Code enrichment: cites paths OR declares the lack of access.
    b = section_bounds(lines, "Enriquecimento pelo código")
    if b:
        body = "\n".join(lines[b[0]:b[1]])
        # Removes placeholders and the example paths of the template (path/arquivo.ext, path:linha).
        body_clean = TEMPLATE_PATH_RE.sub("", PLACEHOLDER_RE.sub("", body))
        has_path = bool(PATH_RE.search(body_clean))
        no_access = bool(NO_CODE_RE.search(body))
        if not has_path and not no_access:
            errors.append(f"'{enrichment_name}' cites no file and does not declare 'No access to the source code: <reason>' "
                          "(or 'Sem acesso ao código-fonte: <motivo>')")
        declared = meta.get("código-fonte", meta.get("codigo-fonte", "")).lower()
        if declared.startswith("analisado") and not has_path:
            errors.append(f"{metadata_name} says '{source_code_name}: {al.both('Analisado', KIND)}' but no file is cited in the enrichment")
        if declared.startswith("sem acesso") and has_path and not no_access:
            errors.append(f"{metadata_name} says '{source_code_name}: {al.both('Sem acesso', KIND)}' but the enrichment cites files")

    # 6. Template placeholders left over (outside '[ ]' / '[x]' checkboxes).
    placeholders = [
        i for i, ln in enumerate(lines, start=1)
        if any(m.group(0) not in ("[ ]", "[x]", "[X]") for m in PLACEHOLDER_RE.finditer(re.sub(r"\]\(.*?\)", "]", ln)))
        and not ln.strip().startswith("```")
    ]
    if placeholders:
        warnings.append(f"template placeholders still present on lines {', '.join('L' + str(n) for n in placeholders[:8])}")

    # 7. Acceptance criteria list items.
    b = section_bounds(lines, "Critérios de aceite")
    if b and not any(re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]) for i in range(*b)):
        warnings.append(f"'{al.both('Critérios de aceite', KIND)}' lists no item (use '- [ ] ...' or record the absence in "
                        f"'{al.both('Lacunas e dúvidas', KIND)}')")

    # 8. Content language (Portuguese or English; other languages have no heuristic), on the original text.
    issue = language_issue(text, idioma)
    if issue:
        warnings.append(issue)

    return errors, warnings


# Brief of the card (--brief): what the phases after the collection keep in the context. The whole file stays on
# disk and is opened per section (--section) only when the brief does not answer. Canonical (Portuguese) names.
BRIEF_FULL = ("Resumo", "Critérios de aceite")                  # never cut
BRIEF_CAPPED = ("Informações do prompt", "Lacunas e dúvidas")   # cut at the line when the limit is reached
BRIEF_ON_DEMAND = ("Descrição do card", "Enriquecimento pelo código", "Dependências e vínculos", "Histórico de coleta")
BRIEF_MAX_CHARS = 8000


def _raw_and_canon(path):
    """(lines as written, lines in the canonical structure) of the card; same number of lines in both."""
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    raw, canon = text.splitlines(), al.canon(text, KIND).splitlines()
    return raw, (canon if len(canon) == len(raw) else raw)


def _section(raw, canon, name):
    """(title as written, body lines without the empty edges) of a `##` section - or of a `###` subsection, when
    there is no `##` with that name. The name may be the Portuguese or the English one. None when missing."""
    canonical = al.canon(f"## {name}", KIND)[3:].strip()
    for level in (2, 3):
        b = section_bounds(canon, canonical, level=level)
        if b:
            body = raw[b[0]:b[1]]
            while body and not body[0].strip():
                body = body[1:]
            while body and not body[-1].strip():
                body = body[:-1]
            return raw[b[0] - 1].lstrip("#").strip(), body
    return None


def print_sections(path, names):
    """Prints the named sections in full. Returns the exit code (2 when a name is not a section of the card)."""
    raw, canon = _raw_and_canon(path)
    missing = []
    for name in names:
        found = _section(raw, canon, name)
        if not found:
            missing.append(name)
            continue
        print(f"## {found[0]}\n")
        print("\n".join(found[1]))
        print()
    if missing:
        known = ", ".join(al.name(n, KIND, "en") for n in REQUIRED_SECTIONS + ["Histórico de coleta"])
        print(f"validate_jira: section(s) not found in {path}: {', '.join(missing)}. Sections of a card: {known}.", file=sys.stderr)
        return 2
    return 0


def print_brief(path, max_chars=BRIEF_MAX_CHARS):
    """Prints the brief of the card (see BRIEF_*). Returns the exit code."""
    raw, canon = _raw_and_canon(path)
    _, body_start = parse_frontmatter(canon)
    title = next((ln.strip() for ln in raw[body_start:] if ln.startswith("# ")), "# " + os.path.basename(path))
    out = [f"{title} (brief of the card)", ""]
    b = section_bounds(canon, "Metadados")
    if b:
        cells = [split_row(ln) for ln in raw[b[0]:b[1]] if ln.strip().startswith("|") and not is_separator(ln)]
        pairs = [f"{c[0]}: {c[1]}" for c in cells[1:] if len(c) >= 2 and c[1]]
        if pairs:
            out += [" · ".join(pairs), ""]
    for name in BRIEF_FULL:
        found = _section(raw, canon, name)
        if found:
            out += [f"## {found[0]}", "", *found[1], ""]
    capped = [f for f in (_section(raw, canon, name) for name in BRIEF_CAPPED) if f]
    for n, (heading, body) in enumerate(capped):
        budget = max(0, max_chars - len("\n".join(out))) // (len(capped) - n)
        kept, used = [], 0
        for ln in body:
            if used + len(ln) + 1 > budget:
                break
            kept.append(ln)
            used += len(ln) + 1
        out += [f"## {heading}", "", *kept]
        if len(kept) < len(body):
            out += ["", f"(+{len(body) - len(kept)} line(s) left in the file: --section \"{heading}\")"]
        out.append("")
    rest = [(f[0], len(f[1]), len("\n".join(f[1]))) for f in (_section(raw, canon, name) for name in BRIEF_ON_DEMAND) if f]
    if rest:
        out += ["## Left in the file (open a section only when the brief does not answer)", ""]
        out += [f"- {heading}: {lines} line(s), ~{chars} characters" for heading, lines, chars in rest]
        out += ["", f"One section in full: python3 <jarvis-root>/scripts/validate_jira.py \"{path}\" --section \"{rest[0][0]}\""]
    out.append(f"File: {path}")
    print("\n".join(out))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_jira.py", description="Checks of the history of a Jira card in <base>/<Project>/Constitution/jira/.")
    p.add_argument("target", nargs="?", default=None)
    jp.add_arguments(p)
    p.add_argument("--language", "--idioma", dest="language", default=None, help="Language of the content of the artifacts (default: the `language` of the company of --company, else English)")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--brief", action="store_true", help="Prints the brief of the card (what goes into the context) and exits")
    p.add_argument("--section", default=None, metavar="NAME[,NAME]", help="Prints those sections of the card in full and exits")
    p.add_argument("--max-chars", type=int, default=BRIEF_MAX_CHARS, metavar="N", help=f"Size limit of the brief (default {BRIEF_MAX_CHARS})")
    args = p.parse_args(argv)

    if args.target and os.path.exists(args.target):
        path = resolve_file(args.target, None)
    else:
        paths = jp.from_args(args, "validate_jira")
        path = resolve_file(args.target, paths.jira)
    if not path:
        print("validate_jira: could not find Constitution/jira/<key>.md. Pass a path or a key, and check JARVIS_ARTIFACTS_DIR / --project.", file=sys.stderr)
        return 2
    if args.section:
        return print_sections(path, [n.strip() for n in args.section.split(",") if n.strip()])
    if args.brief:
        return print_brief(path, args.max_chars)

    errors, warnings = check(path, idioma=jp.resolve_language(getattr(args, "company", None), args.language))
    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")
    fail = errors or (warnings and args.strict)
    print(f"\nvalidate_jira: {len(errors)} error(s), {len(warnings)} warning(s) in {path}")
    return 1 if fail else 0


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("validate_jira", main))
