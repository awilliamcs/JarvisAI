#!/usr/bin/env python3
"""
artifact_labels.py - structural names of the artifacts in English and in Portuguese.

The artifacts are written in the configured language (`language` of the company, then of the root of the
configuration file; English when none is set). Their structure - section headings, field labels, table
columns, front matter keys and fixed values such as statuses - exists in two forms:

  Portuguese   when the language starts with `pt` (pt-BR, pt-PT, ...)
  English      for every other language (en, es, ...): the content follows the language, the structure is English

The validators were written against the Portuguese names. Instead of duplicating every check, they read the
artifact through `canon()`, which rewrites the English names into the Portuguese ones IN MEMORY (the file is
never changed, and the line numbers stay the same). A Portuguese artifact passes through unchanged, so both
forms - and artifacts that mix them - are accepted.

The pairs live in `labels/<kind>.json` (plus `labels/common.json`, merged into every kind):

  {"headings": [["Casos de Borda", "Edge Cases"], ...],   # `#`..`######` titles (exact or prefix)
   "labels":   [["Verificado por", "Verified by"], ...],  # `**Label:**` / `**Label**:` (exact)
   "columns":  [["Pergunta", "Question"], ...],           # cells of a table header row (exact)
   "values":   [["Aprovado", "Approved"], ...],           # table body cells and the text after a label (exact or prefix)
   "phrases":  [["N/A porque", "N/A because"], ...],      # fixed wording, anywhere outside code (substring)
   "keys":     [["criado_em", "created_at"], ...],        # front matter keys
   "keep":     ["Pending", ...]}                          # names of common.json that this kind does NOT convert

Each pair is [Portuguese, English]. Inside one kind, an English name maps to a single Portuguese name.

Use by the scripts:
  import artifact_labels as al
  text = al.read(path)                         # file content, canonical structure (kind taken from the file name)
  text = al.canon(text, "clarify")             # same, for text already in memory
  al.value("Approved", "plan")                 # -> "Aprovado"
  al.name("Casos de Borda", "clarify", "en")   # -> "Edge Cases" (to cite a name in a message or generate a document)
  al.convert(text, "decisions", to="en")      # Portuguese structure -> English structure (generated documents)

Standard library only.
"""

import json
import os
import re

LABELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "labels")
CATEGORIES = ("headings", "labels", "columns", "values", "phrases", "keys")
DEFAULT_LANGUAGE = "en"

# File name (without the `_vN` execution suffix and the extension) -> kind. Anything else: the name itself.
# The former Portuguese file names (and kinds) map to the English kind.
KIND_ALIASES = {
    "validacao-final": "final-validation",
    "decisoes": "decisions",
    "handoff": "state",  # Plan/<ID_Task>/handoff.md: the pause snapshot that used to be the `## Handoff` of state.md
}
VERSION_SUFFIX_RE = re.compile(r"_v\d+$")
# Symbols that may come before a fixed value in a cell ("✅ Atendido").
LEAD_RE = re.compile(r"^((?:[✅❌➖⏭⚠☑✔✖️]|\s|`|\*)*)(.*?)((?:\s|`|\*)*)$", re.DOTALL)
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
HEADING_RE = re.compile(r"^(\s*#{1,6}\s+)(.*?)(\s*#*\s*)$")
BOLD_RE = re.compile(r"\*\*([^*\n]+?)\*\*")
SEPARATOR_RE = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")
CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
KEY_LINE_RE = re.compile(r"^(\s*)([\w-]+)(\s*:)")
# Text after a bold label, up to the next ` · **Label**` on the same line.
AFTER_LABEL_RE = re.compile(r"(\*\*[^*\n]+?\*\*\s*:?[ \t]*)([^\n]*?)(?=(?:\s+·\s+\*\*)|$)")

_active_language = [DEFAULT_LANGUAGE]
_cache = {}


# --------------------------------------------------------------------------- #
# Language
# --------------------------------------------------------------------------- #

def is_portuguese(language):
    """True when the artifacts' language is Portuguese (pt, pt-BR, portuguese, português)."""
    code = str(language or "").strip().lower()
    return code.split("-")[0].split("_")[0] in ("pt", "portugues", "português", "portuguese")


def structure_language(language):
    """Language of the structural names for an artifact language: 'pt' or 'en'."""
    return "pt" if is_portuguese(language) else "en"


def set_language(language):
    """Sets the language used by `name()` when none is given (call it once, after resolving the language)."""
    _active_language[0] = str(language or "").strip() or DEFAULT_LANGUAGE
    return _active_language[0]


def language():
    return _active_language[0]


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #

def kind_of(path):
    """Kind of an artifact from its file name: spec_v2.md -> spec; final-validation.md (or the former
    validacao-final.md) -> final-validation; Constitution/jira/nn-1234.md -> jira."""
    norm = str(path or "").replace("\\", "/")
    base = os.path.splitext(os.path.basename(norm))[0].lower()
    base = VERSION_SUFFIX_RE.sub("", base)
    if "/jira/" in norm.lower() and base not in ("guidelines", "business", "architecture"):
        return "jira"
    return KIND_ALIASES.get(base, base)


def _load_file(name):
    name = KIND_ALIASES.get(name, name)  # a former kind name (e.g. "decisoes") reads the English pairs file
    path = os.path.join(LABELS_DIR, name + ".json")
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {}


def pairs(kind, category):
    """[(Portuguese, English), ...] of one category for a kind: the kind's own pairs first, then the common ones."""
    key = ("pairs", kind, category)
    if key not in _cache:
        out, seen = [], set()
        keep = {str(k).lower() for k in _load_file(kind).get("keep", [])} if kind else set()
        for source in (kind, "common"):
            if not source:
                continue
            for item in _load_file(source).get(category, []):
                if isinstance(item, (list, tuple)) and len(item) == 2 and item[0] != item[1]:
                    pt, en = str(item[0]), str(item[1])
                    if source == "common" and (pt.lower() in keep or en.lower() in keep):
                        continue
                    if (pt, en) not in seen:
                        seen.add((pt, en))
                        out.append((pt, en))
        _cache[key] = out
    return _cache[key]


def kinds():
    """Kinds that have a pairs file."""
    if not os.path.isdir(LABELS_DIR):
        return []
    return sorted(os.path.splitext(n)[0] for n in os.listdir(LABELS_DIR) if n.endswith(".json") and n != "common.json")


def _term_regex(term, prefix):
    """Regex of a name at the start of a text: flexible spaces, case-insensitive; with `prefix`, more text may follow
    after a non-alphanumeric character."""
    body = r"\s+".join(re.escape(w) for w in term.split())
    tail = r"(?=$|[^0-9A-Za-zÀ-ÿ_])" if prefix else r"$"
    return re.compile(r"^" + body + tail, re.IGNORECASE)


def _table(kind, category, to):
    """[(regex of the source name, target name), ...], longest source first."""
    key = ("table", kind, category, to)
    if key not in _cache:
        prefix = category in ("headings", "values")
        rows = []
        for pt, en in pairs(kind, category):
            src, dst = (en, pt) if to == "pt" else (pt, en)
            rows.append((len(src), _term_regex(src, prefix), dst))
        rows.sort(key=lambda r: -r[0])
        _cache[key] = [(rx, dst) for _, rx, dst in rows]
    return _cache[key]


def _phrases(kind, to):
    key = ("phrases", kind, to)
    if key not in _cache:
        rows = []
        for pt, en in pairs(kind, "phrases"):
            src, dst = (en, pt) if to == "pt" else (pt, en)
            body = r"\s+".join(re.escape(w) for w in src.split())
            rows.append((len(src), re.compile(r"(?<![0-9A-Za-zÀ-ÿ_])" + body + r"(?![0-9A-Za-zÀ-ÿ_])", re.IGNORECASE), dst))
        rows.sort(key=lambda r: -r[0])
        _cache[key] = [(rx, dst) for _, rx, dst in rows]
    return _cache[key]


# --------------------------------------------------------------------------- #
# Conversion
# --------------------------------------------------------------------------- #

def _map(text, table):
    """Replaces the name at the start of `text` (symbols before it are kept). Returns (new text, changed?)."""
    m = LEAD_RE.match(text)
    lead, core, trail = (m.group(1), m.group(2), m.group(3)) if m else ("", text, "")
    if not core:
        return text, False
    for rx, dst in table:
        hit = rx.match(core)
        if hit:
            return lead + dst + core[hit.end():] + trail, True
    return text, False


def _convert_label(inner, table):
    """`Label:` or `Label` inside a bold span."""
    colon = ":" if inner.rstrip().endswith(":") else ""
    core = inner.rstrip()[:-1] if colon else inner
    new, changed = _map(core, table)
    return (new + colon, True) if changed else (inner, False)


def _convert_row(line, tables, header, with_values):
    parts = CELL_SPLIT_RE.split(line)
    changed = False
    for i, cell in enumerate(parts):
        if not cell.strip():
            continue
        lead = cell[: len(cell) - len(cell.lstrip())]
        trail = cell[len(cell.rstrip()):]
        core = cell.strip()
        new, hit = (core, False)
        if header:
            new, hit = _map(core, tables["columns"])
        elif with_values:
            new, hit = _map(core, tables["values"])
        if hit:
            parts[i] = lead + new + trail
            changed = True
    return ("|".join(parts), True) if changed else (line, False)


def convert(text, kind=None, to="pt", values=True, count=None):
    """Rewrites the structural names of `text` into the `to` form ('pt' or 'en'). Lines are never added or removed.

    values=False keeps table body cells and the text after labels as they are (only headings, labels, table
    headers, front matter keys and phrases are converted). `count`, when given, is a list that receives the
    number of replacements."""
    if not text:
        return text
    to = "pt" if to == "pt" else "en"
    tables = {c: _table(kind, c, to) for c in ("headings", "labels", "columns", "values")}
    phrases = _phrases(kind, to)
    keys = {}
    for pt, en in pairs(kind, "keys"):
        src, dst = (en, pt) if to == "pt" else (pt, en)
        keys[src.lower()] = dst
    if not any(tables.values()) and not phrases and not keys:
        return text

    total = 0
    lines = text.split("\n")
    fence = None
    in_front = bool(lines) and lines[0].strip() == "---"
    prev_table = False
    for i, raw in enumerate(lines):
        line = raw.rstrip("\r")
        eol = raw[len(line):]
        if in_front:
            if i > 0 and line.strip() == "---":
                in_front = False
            elif i > 0:
                m = KEY_LINE_RE.match(line)
                if m and m.group(2).lower() in keys:
                    line = m.group(1) + keys[m.group(2).lower()] + line[m.end(2):]
                    total += 1
            lines[i] = line + eol
            continue
        fm = FENCE_RE.match(line)
        if fm:
            mark = fm.group(1)[0]
            if fence is None:
                fence = mark
            elif fence == mark:
                fence = None
            prev_table = False
            continue
        if fence is not None:
            continue

        stripped = line.strip()
        is_row = stripped.startswith("|")
        hm = HEADING_RE.match(line)
        if hm and stripped.startswith("#"):
            new, hit = _map(hm.group(2), tables["headings"])
            if hit:
                line = hm.group(1) + new + hm.group(3)
                total += 1
        elif is_row and not SEPARATOR_RE.match(line):
            line, hit = _convert_row(line, tables, header=not prev_table, with_values=values)
            total += int(hit)
        if not is_row:
            if values and tables["values"]:
                def _value(m):
                    nonlocal total
                    new, hit = _map(m.group(2), tables["values"])
                    total += int(hit)
                    return m.group(1) + new
                line = AFTER_LABEL_RE.sub(_value, line)
            if tables["labels"]:
                def _label(m):
                    nonlocal total
                    new, hit = _convert_label(m.group(1), tables["labels"])
                    total += int(hit)
                    return "**" + new + "**"
                line = BOLD_RE.sub(_label, line)
        for rx, dst in phrases:
            line, n = rx.subn(lambda _m, d=dst: d, line)
            total += n
        prev_table = is_row
        lines[i] = line + eol
    if count is not None:
        count.append(total)
    return "\n".join(lines)


def canon(text, kind=None, values=True):
    """`text` with the Portuguese (canonical) structural names - what the validators read."""
    return convert(text, kind, to="pt", values=values)


def read(path, kind=None, values=True):
    """Content of an artifact, canonical structure. The kind comes from the file name when not given."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    return canon(text, kind or kind_of(path), values=values)


def read_lines(path, kind=None, values=True):
    return read(path, kind, values).splitlines()


def looks_english(text, kind=None):
    """True when the text uses at least one English structural name of the kind."""
    count = []
    convert(text, kind, to="pt", count=count)
    return bool(count and count[0])


def value(text, kind=None):
    """Canonical (Portuguese) form of a fixed value: "Approved" -> "Aprovado"; anything else comes back as is."""
    new, _ = _map(str(text or ""), _table(kind, "values", "pt"))
    return new


def name(term, kind=None, language=None):
    """A Portuguese structural name in the given language (the active one when omitted): to cite it in a message
    or to generate a document. Unknown names come back as they are."""
    if structure_language(language if language is not None else _active_language[0]) == "pt":
        return term
    wanted = str(term).lower()
    for k in ([kind] if kind else [None] + kinds()):
        for category in CATEGORIES:
            for pt, en in pairs(k, category):
                if pt.lower() == wanted:
                    return en
    return term


def both(term, kind=None):
    """A Portuguese structural name with its English form, to cite it in a message whatever the artifact's
    language: "Edge Cases / Casos de Borda". Names that are the same in both forms come back alone."""
    en = name(term, kind, "en")
    return term if en == term else f"{en} / {term}"


def problems():
    """Inconsistencies in the pairs files (empty list = ok): invalid JSON shape, unknown category, an English
    name mapped to two Portuguese names (or the reverse) inside one kind and category."""
    out = []
    for kind in kinds() + ["common"]:
        data = _load_file(kind)
        for category, items in data.items():
            if category == "keep":
                continue
            if category not in CATEGORIES:
                out.append(f"{kind}.json: unknown category '{category}'")
                continue
            for item in items:
                if not (isinstance(item, list) and len(item) == 2 and all(isinstance(x, str) and x.strip() for x in item)):
                    out.append(f"{kind}.json › {category}: invalid pair {item!r}")
        for category in CATEGORIES:
            by_en, by_pt = {}, {}
            for pt, en in pairs(None if kind == "common" else kind, category):
                if by_en.setdefault(en.lower(), pt) != pt:
                    out.append(f"{kind} › {category}: '{en}' maps to '{by_en[en.lower()]}' and to '{pt}'")
                if by_pt.setdefault(pt.lower(), en) != en:
                    out.append(f"{kind} › {category}: '{pt}' maps to '{by_pt[pt.lower()]}' and to '{en}'")
    return out


if __name__ == "__main__":
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    found = problems()
    for p in found:
        print("ERROR  " + p)
    print(f"artifact_labels: {len(kinds())} kinds, {'ok' if not found else str(len(found)) + ' problem(s)'}")
    sys.exit(1 if found else 0)
