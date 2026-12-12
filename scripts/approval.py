#!/usr/bin/env python3
"""
approval.py - common rule of the checkpoints: who approved the spec, the plan and the tasks.

The automatic mode of jarvis-dev only exists when the USER asked for it in the prompt. The approval fields
(`Verificado por` in clarify.md, `Revisado por` in plan.md, `Aprovado por` and `Modo de avanço` in tasks.md)
record that in a verifiable way:

  confirmed mode  -> the name of who approved
  automatic mode  -> avanço automático autorizado pelo usuário ("<literal excerpt of the prompt>")
                     (Modo de avanço: automático ("<literal excerpt of the prompt>"))

  sdlc mode       -> sdlc (OK by <approver>, <reference of the OK message>)
                     (the unattended flow of jarvis-sdlc: a named person approved the card in the thread)

The checkpoint fails on: automatic advance without the quoted request; and any justification that presumes the
approval - "non-interactive session", "recorded as an assumption", "no interlocutor", "presumed", "inferred".
The user's approval is never presumed: the transition question ends the turn and the flow waits for the answer.

Use by the validators:
  from approval import check_approval
  problems = check_approval(value, "Aprovado por")                      # list of strings; empty = ok
  problems = check_approval(value, "Modo de avanço", require_authorized=False)
"""

import re
import unicodedata

AUTO_RE = re.compile(r"\bautomatic[oa]?\b")                      # over the text without accents, in lower case
AUTHORIZED_RE = re.compile(r"autorizad[oa]\s+pel[oa]\s+usuari[oa]|authorized\s+by\s+the\s+user")
QUOTE_RE = re.compile(r"[\"“”'‘’]([^\"“”'‘’]{3,}?)[\"“”'‘’]")
AUTO_FORMAT = ('automatic advance authorized by the user ("<literal excerpt of the prompt>") / '
               'avanço automático autorizado pelo usuário ("<trecho literal do prompt>")')
MODE_FORMAT = 'automatic ("<literal excerpt of the prompt>") / automático ("<trecho literal do prompt>")'
SDLC_RE = re.compile(r"\bsdlc\b")
# sdlc (OK by Maria Souza, https://.../p1700000000) - approver and reference, both filled in
SDLC_OK_RE = re.compile(r"\bsdlc\s*\(\s*ok\s+(?:by|de|por)\s+([^,()]*?[^\W_][^,()]*?)\s*,\s*([^()]*?[^\W_][^()]*?)\s*\)")
SDLC_FORMAT = "sdlc (OK by <approver>, <reference of the OK message>) / sdlc (OK de <aprovador>, <referência da mensagem de OK>)"
SDLC_PLACEHOLDER_RE = re.compile(r"[<>\[\]{}]")
# (excerpt searched in the normalized text, how it appears in the message)
PRESUMED = (
    ("nao interativ", "non-interactive session"),
    ("nao-interativ", "non-interactive session"),
    ("non-interactive", "non-interactive session"),
    ("noninteractive", "non-interactive session"),
    ("sem interlocutor", "no interlocutor"),
    ("premissa", "recorded as an assumption"),
    ("presumid", "presumed approval"),
    ("inferid", "inferred approval"),
    ("no interlocutor", "no interlocutor"),
    ("assumption", "recorded as an assumption"),
    ("presumed", "presumed approval"),
    ("inferred", "inferred approval"),
)


def fold(text):
    """Text without accents, in lower case (accent-tolerant comparisons)."""
    return "".join(c for c in unicodedata.normalize("NFD", str(text or "")) if unicodedata.category(c) != "Mn").lower()


def check_approval(value, field, require_authorized=True):
    """Problems with the value of an approval field that is already filled in; empty list = ok.

    require_authorized: the value that invokes the automatic mode needs the phrase "authorized by the user" /
    "autorizado pelo usuário" besides the quote ("by whom" fields); False for `Modo de avanço`, where the quote
    is enough.
    """
    problems = []
    folded = fold(value)
    for needle, label in PRESUMED:
        if needle in folded:
            problems.append(f"'{field}' justifies the approval with \"{label}\" - the user's approval is never presumed: "
                            f"ask the transition question, end the turn and wait for the answer (or record the user's "
                            f"literal request through the automatic mode)")
            break
    if AUTO_RE.search(folded):
        quoted = QUOTE_RE.search(str(value or ""))
        if not quoted or (require_authorized and not AUTHORIZED_RE.search(folded)):
            fmt = AUTO_FORMAT if require_authorized else MODE_FORMAT
            problems.append(f"'{field}' records automatic advance without the user's request quoted - only the user's prompt "
                            f"authorizes the automatic mode; use {fmt}" + (" or the name of who approved" if require_authorized else ""))
    if SDLC_RE.search(folded):
        ok = SDLC_OK_RE.search(folded)
        if not ok or any(SDLC_PLACEHOLDER_RE.search(g) for g in ok.groups()):
            problems.append(f"'{field}' records the sdlc advance without who approved and the reference of the OK - the "
                            f"unattended flow only runs after a named person approved the card; use {SDLC_FORMAT}")
    return problems
