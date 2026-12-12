"""Helpers for the tests of the two structural languages of the artifacts (English and Portuguese)."""
import os
import re
import sys

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCES = os.path.join(os.path.dirname(SCRIPTS), "skills", "jarvis-dev", "references")
sys.path.insert(0, SCRIPTS)
import artifact_labels as al  # noqa: E402

FENCE_RE = re.compile(r"^(`{3,})\s*markdown\s*$")
BOLD_LABEL_RE = re.compile(r"\*\*([^*\n]+?)\*\*(\s*:)?")
PLACEHOLDER_RE = re.compile(r"\[[^\]\n]*\]|<[^>\n]*>")


def reference(name):
    return os.path.join(REFERENCES, name)


def template_blocks(path):
    """Text of each ```markdown block of a template file, in order (the artifact templates)."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().replace("\r\n", "\n").split("\n")
    blocks, fence, cur = [], None, []
    for ln in lines:
        if fence is None:
            m = FENCE_RE.match(ln.strip())
            if m:
                fence, cur = m.group(1), []
        elif ln.strip() == fence:
            blocks.append("\n".join(cur))
            fence = None
        else:
            cur.append(ln)
    return blocks


def _clean(text):
    return re.sub(r"\s+", " ", PLACEHOLDER_RE.sub("[]", text)).strip().lower()


def skeleton(text):
    """Structure of an artifact: front matter keys, headings, bold labels and table header cells, in order."""
    out, fence, prev_row = [], None, False
    lines = text.split("\n")
    front = bool(lines) and lines[0].strip() == "---"
    for i, ln in enumerate(lines):
        s = ln.strip()
        if front:
            if i > 0 and s == "---":
                front = False
            elif i > 0 and ":" in s:
                out.append(("key", s.split(":", 1)[0].strip().lower()))
            continue
        m = re.match(r"^(```+|~~~+)", s)
        if m:
            fence = None if fence else m.group(1)
            prev_row = False
            continue
        if fence:
            continue
        if s.startswith("<!--"):
            continue
        is_row = s.startswith("|")
        h = re.match(r"^(#{1,6})\s+(.*)$", s)
        if h:
            out.append(("h" + str(len(h.group(1))), _clean(h.group(2))))
        elif is_row:
            if not prev_row:
                out.extend(("col", _clean(c)) for c in s.strip("|").split("|") if c.strip())
        else:
            for b in BOLD_LABEL_RE.finditer(s):
                inner = b.group(1).strip()
                if inner.endswith(":") or b.group(2):
                    out.append(("label", _clean(inner.rstrip(":"))))
        prev_row = is_row
    return out


def structure_diff(en_text, pt_text, kind):
    """Differences between the structure of an English artifact (read through canon) and of the Portuguese one.
    Empty list = the two have the same headings, labels, columns and front matter keys, in the same order."""
    a, b = skeleton(al.canon(en_text, kind)), skeleton(pt_text)
    diff = []
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else None
        y = b[i] if i < len(b) else None
        if x != y:
            diff.append((i, x, y))
    return diff


def portuguese_residue(text):
    """Lines of an English template that still have Portuguese-looking words (accented letters), outside code and
    quoted examples. A hint for review, not an exact check."""
    out, fence = [], None
    for n, ln in enumerate(text.split("\n"), 1):
        s = ln.strip()
        m = re.match(r"^(```+|~~~+)", s)
        if m:
            fence = None if fence else m.group(1)
            continue
        if fence:
            continue
        if re.search(r"[áàâãéêíóôõúç]", re.sub(r"`[^`]*`|\"[^\"]*\"|“[^”]*”", "", s), re.IGNORECASE):
            out.append((n, s))
    return out
