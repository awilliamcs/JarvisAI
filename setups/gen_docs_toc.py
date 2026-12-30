#!/usr/bin/env python3
"""Writes the index of the documentation files, between the markers `<!-- toc -->` and `<!-- /toc -->`.

    python setups/gen_docs_toc.py            # rewrites the index of every file listed below
    python setups/gen_docs_toc.py --check    # exit code 1 when an index is out of date (used by the CI)

The index lists the `## ` headings that come after the marker, with the anchors GitHub gives them. Run it after
adding, removing or renaming a section. A file may also have `<!-- steps -->` ... `<!-- /steps -->`: a one-line
path through its "Step N - ..." headings. Standard library only.
"""
import argparse
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Groups of the README index: (label in English, label in Portuguese, how many sections, in order).
README_GROUPS = (
    ("Get started", "Começar", 2),
    ("The skills", "As skills", 4),
    ("The project", "O projeto", 3),
    ("Development", "Desenvolvimento", 2),
)

FILES = {
    "README.md": README_GROUPS,
    "README.pt-BR.md": README_GROUPS,
    "CONTRIBUTING.md": None,
    "CONTRIBUTING.pt-BR.md": None,
    "documents/setup.md": None,
    "documents/jarvis-dev.md": None,
    "documents/jarvis-docs.md": None,
    "documents/pt-BR/jarvis-dev.md": None,
    "documents/pt-BR/jarvis-docs.md": None,
    "documents/sdlc.md": None,
    "documents/sdlc-setup.md": None,
    "documents/atlassian-access.md": None,
    "documents/jira-api.md": None,
    "documents/confluence-api.md": None,
    "documents/codex.md": None,
    "documents/antigravity.md": None,
    "documents/github-issues.md": None,
    "documents/evals.md": None,
    "documents/pt-BR/evals.md": None,
    "documents/pr-feedback.md": None,
    "documents/pt-BR/pr-feedback.md": None,
    "documents/memory.md": None,
    "documents/pt-BR/memory.md": None,
    "documents/pt-BR/codex.md": None,
    "documents/pt-BR/antigravity.md": None,
    "documents/pt-BR/github-issues.md": None,
    "documents/pt-BR/setup.md": None,
    "documents/pt-BR/sdlc.md": None,
    "documents/pt-BR/sdlc-setup.md": None,
    "documents/pt-BR/atlassian-access.md": None,
    "documents/pt-BR/jira-api.md": None,
    "documents/pt-BR/confluence-api.md": None,
    "setups/github/README.md": None,
    "setups/slack/README.md": None,
    "setups/dashboard/README.md": None,
    "setups/github/README.pt-BR.md": None,
    "setups/slack/README.pt-BR.md": None,
    "setups/dashboard/README.pt-BR.md": None,
}

TOC = ("<!-- toc -->", "<!-- /toc -->")
STEPS = ("<!-- steps -->", "<!-- /steps -->")
STEP_RE = re.compile(r"^(?:Step|Passo) (\d+) - (.+)$")
STEP_CUT_RE = re.compile(r"[:(,]| and | e ")


def plain(heading):
    """The heading as GitHub reads it to build the anchor: no backticks, links reduced to their text."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    return text.replace("`", "").strip()


def slug(text, seen):
    """The anchor GitHub gives a heading; repeated headings get -1, -2..."""
    base = re.sub(r"[^\w\- ]", "", plain(text).lower()).replace(" ", "-")
    count = seen.get(base, 0)
    seen[base] = count + 1
    return base if not count else "%s-%d" % (base, count)


def headings(lines):
    """(line index, title, anchor) of every `## ` heading outside code fences."""
    found, seen, fenced = [], {}, False
    for index, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced:
            match = re.match(r"^(#{1,6}) (.+?)\s*$", line)
            if match:
                anchor = slug(match.group(2), seen)
                if len(match.group(1)) == 2:
                    found.append((index, match.group(2), anchor))
    return found


def block(lines, markers):
    """(start, end) line indexes of a marker pair, or None."""
    try:
        start = lines.index(markers[0])
        return start, lines.index(markers[1], start)
    except ValueError:
        return None


def toc_lines(sections, groups, portuguese):
    if not groups:
        return ["- [%s](#%s)" % (title, anchor) for _, title, anchor in sections]
    if sum(g[2] for g in groups) != len(sections):
        raise ValueError("the groups cover %d sections and the file has %d - adjust README_GROUPS"
                         % (sum(g[2] for g in groups), len(sections)))
    out, position = ["| %s | %s |" % (("Tema", "Seções") if portuguese else ("Topic", "Sections")), "| --- | --- |"], 0
    for english, local, size in groups:
        links = " · ".join("[%s](#%s)" % (title, anchor) for _, title, anchor in sections[position:position + size])
        out.append("| **%s** | %s |" % (local if portuguese else english, links))
        position += size
    return out


def steps_lines(sections):
    links = []
    for _, title, anchor in sections:
        match = STEP_RE.match(plain(title))
        if match:
            label = STEP_CUT_RE.split(match.group(2))[0].strip()
            links.append('<a href="#%s"><b>%s</b> %s</a>' % (anchor, match.group(1), label))
    return ['<p align="center"><sub>', " →\n".join(links), "</sub></p>"]


def render(text, groups, portuguese):
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(eol)
    for markers, build in ((TOC, lambda s: toc_lines(s, groups, portuguese)), (STEPS, steps_lines)):
        span = block(lines, markers)
        if span:
            sections = [h for h in headings(lines) if h[0] > span[1]]
            body = "\n".join(build(sections)).split("\n")
            lines[span[0] + 1:span[1]] = [""] + body + [""]
    return eol.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Writes the index of the documentation files.")
    parser.add_argument("--check", action="store_true", help="only report the files whose index is out of date")
    args = parser.parse_args(argv)
    stale = []
    for rel, groups in FILES.items():
        path = os.path.join(ROOT, *rel.split("/"))
        with io.open(path, encoding="utf-8", newline="") as handle:
            current = handle.read()
        if TOC[0] not in current.splitlines():
            print("gen_docs_toc: %s has no %s marker" % (rel, TOC[0]), file=sys.stderr)
            return 2
        updated = render(current, groups, "pt-BR" in rel)
        if updated != current:
            stale.append(rel)
            if not args.check:
                with io.open(path, "w", encoding="utf-8", newline="") as handle:
                    handle.write(updated)
    if args.check and stale:
        print("gen_docs_toc: index out of date in %s - run python setups/gen_docs_toc.py" % ", ".join(stale))
        return 1
    print("gen_docs_toc: %s (%d files)" % ("rewrote " + ", ".join(stale) if stale else "indexes up to date", len(FILES)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
