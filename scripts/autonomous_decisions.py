#!/usr/bin/env python3
"""
autonomous_decisions.py - the decisions an unattended development (jarvis-sdlc, `sdlc.run_decisions = autonomous`)
took by itself, told where people look: a section of the pull request's description and one comment on the card.

The source is the card's question log (decisions_log.py, questions.jsonl): every entry recorded `--by autonomous`,
whether the stage's agent recorded it or the orchestrator did (a stop it decided by its default). The text is built
here, never by an LLM, so the same decisions always give the same text.

  section(entries, language)          the pull request section, between the markers <!-- jarvis:autonomous-decisions -->
  with_section(text, entries, lang)   the text of the pull request with the section put in (or replaced, or taken out)
  card_text(entries, lang, urls)      the comment on the card; its first line is the marker of the comment (upsert)

The text is self-contained: no ID of the flow, no file of the artifacts - the stage, the question and the decision.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

START = "<!-- jarvis:autonomous-decisions -->"
END = "<!-- /jarvis:autonomous-decisions -->"
BLOCK_RE = re.compile(r"\n*" + re.escape(START) + r".*?" + re.escape(END) + r"\n*", re.S)
MAX_ROWS = 40
CELL = 400

TEXTS = {
    "en": {
        "heading": "Autonomous decisions",
        "intro": "Taken during the development without asking anyone, following the recommended answer. Review them "
                 "together with the code; any of them can be changed in this pull request.",
        "columns": ("Stage", "Question", "Decision"),
        "marker": "[jarvis-sdlc] Autonomous decisions",
        "card_intro": "The development of this card took {n} decision(s) by itself, following the recommended answer:",
        "pr": "Pull request",
        "more": "... and {n} more, listed in the pull request.",
    },
    "pt": {
        "heading": "Decisões autônomas",
        "intro": "Tomadas durante o desenvolvimento sem perguntar a ninguém, seguindo a resposta recomendada. Revise-as "
                 "junto com o código; qualquer uma pode ser mudada neste pull request.",
        "columns": ("Etapa", "Pergunta", "Decisão"),
        "marker": "[jarvis-sdlc] Decisões autônomas",
        "card_intro": "O desenvolvimento deste card tomou {n} decisão(ões) sozinho, seguindo a resposta recomendada:",
        "pr": "Pull request",
        "more": "... e mais {n}, listadas no pull request.",
    },
}


def texts(language):
    return TEXTS["pt" if str(language or "").lower().startswith("pt") else "en"]


def entries(task_dir):
    """The entries of the card's question log decided by the run itself (by autonomous), in order. [] when none."""
    if not task_dir or not os.path.isdir(task_dir):
        return []
    import decisions_log
    return [e for e in decisions_log.read_log(task_dir) if e.get("by") == "autonomous"]


def signature(found):
    """What changes when a decision is added or rewritten: tells whether the pull request and the card are up to date."""
    return f"{len(found)}:{found[-1].get('ts') if found else ''}"


def _cell(value):
    text = " ".join(str(value or "").split()).replace("|", "\\|")
    return text if len(text) <= CELL else text[:CELL - 3].rstrip() + "..."


def section(found, language="en"):
    """The section of the pull request with the decisions, between the markers; '' when there is none."""
    if not found:
        return ""
    t = texts(language)
    rows = [f"| {_cell(e.get('stage'))} | {_cell(e.get('question'))} | {_cell(e.get('decision'))} |" for e in found[:MAX_ROWS]]
    if len(found) > MAX_ROWS:
        rows.append(f"| | {t['more'].format(n=len(found) - MAX_ROWS)} | |")
    head = "| " + " | ".join(t["columns"]) + " |"
    return "\n".join([START, f"## {t['heading']}", "", t["intro"], "", head, "| --- | --- | --- |", *rows, END])


def with_section(text, found, language="en"):
    """The text of the pull request with the section of the decisions at its end: an old section is replaced, and taken
    out when there is no decision any more. The rest of the text (the company's agent wrote it) is never touched."""
    base = BLOCK_RE.sub("\n\n", text or "").rstrip()
    block = section(found, language)
    return f"{base}\n\n{block}\n" if block else (base + "\n" if base else "")


def card_text(found, language="en", urls=()):
    """The comment on the card: the marker line, then one line per decision, then the pull request(s)."""
    t = texts(language)
    lines = [t["marker"], "", t["card_intro"].format(n=len(found))]
    for e in found[:MAX_ROWS]:
        lines.append(f"- {_cell(e.get('stage'))}: {_cell(e.get('question'))} → {_cell(e.get('decision'))}")
    if len(found) > MAX_ROWS:
        lines.append(t["more"].format(n=len(found) - MAX_ROWS))
    urls = [u for u in urls or [] if u]
    if urls:
        lines += ["", f"{t['pr']}: " + ", ".join(urls)]
    return "\n".join(lines)
