#!/usr/bin/env python3
"""
card_notify.py - the notices of jarvis-sdlc on the card itself, for a company without Slack.

Slack is where an execution says how it ended (slack_notify.py). When the company has it turned off
(`companies[].sdlc.slack.enabled = false`) or not configured, a stop that needs a person would be invisible: this
module writes it as a comment on the card (Jira, or the GitHub issue), one comment per stop, saying what stopped the
card and how to set it going again.

Only the stops are told: a question (NEEDS_INPUT), the planning waiting for the OK (AWAITING_APPROVAL), a failure
(FAILED) and the usage limit. The start of an execution and a finished development are not - the flow already comments
on the card when the pull request is opened and when the review ends.

Every notice starts with the marker `[jarvis-sdlc]`, never with the prefix people use to talk to the flow, so that the
intake (sdlc_intake.py) never reads a notice as an answer.

Not a command: imported by sdlc_run.py.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

MARKER = "[jarvis-sdlc]"
TOLD = ("NEEDS_INPUT", "AWAITING_APPROVAL", "FAILED", "LIMIT")
# stops whose answer is a choice: "proceed" accepts the result as it is, anything else is the instruction of the fix
CHOICE_STOPS = ("guardrail-fail", "acceptance-invalid", "acceptance-rounds", "ci-red", "ci-pending", "ci-none",
                "base-conflict", "review-rounds")

TEXTS = {
    "en": {
        "NEEDS_INPUT": "{key} stopped at {stage} and needs an answer.",
        "AWAITING_APPROVAL": "{key}: planning finished, waiting for the OK of an approver.",
        "FAILED": "{key} failed at {stage}.",
        "LIMIT": "{key} stopped at {stage}: usage limit reached on every subscription and API key. It resumes by itself.",
        "question": "Question", "options": "Options", "reason": "Reason", "not_ready": "The card is not ready for development",
        "dashboard": "Dashboard",
        "autonomous": "Autonomous decisions taken so far: {n} - listed in the comment \"{marker}\"",
        "dev_defaults": "Development decisions taken as assumptions in the planning - the OK approves them and the development follows them",
        "how_answer": "To answer: comment on this card starting with `{prefix}` followed by the answer.",
        "how_choice": "`{prefix} proceed` accepts the result as it is; any other text after `{prefix}` is the instruction of the fix.",
        "how_approve_comment": "To approve: an approver comments `{prefix} ok` on this card.",
        "how_approve_column": "To approve: an approver moves this card to \"{status}\".",
        "how_resume": "To try again after fixing the cause: comment `{prefix} resume` on this card.",
        "not_approver": "{who} is not an approver of this company: the OK was not counted. An approver has to give it.",
        "how_manual_answer": "To answer: `sdlc_run.py answer {key} --company {company} --text \"...\"`, or the `answer` command of the jarvis-sdlc workflow.",
        "how_manual_approve": "To approve: `sdlc_run.py approve {key} --company {company} --approver \"...\" --reference \"...\"`, or the `approve` command of the jarvis-sdlc workflow.",
        "how_manual_resume": "To try again after fixing the cause: `sdlc_run.py resume {key} --company {company}`, or the `resume` command of the jarvis-sdlc workflow.",
        "how_manual_run": "To try again after fixing the card: `sdlc_run.py run {key} --company {company}`, or the `run` command of the jarvis-sdlc workflow.",
    },
    "pt": {
        "NEEDS_INPUT": "{key} parou em {stage} e precisa de uma resposta.",
        "AWAITING_APPROVAL": "{key}: planejamento concluído, aguardando o OK de um aprovador.",
        "FAILED": "{key} falhou em {stage}.",
        "LIMIT": "{key} parou em {stage}: limite de uso atingido em todas as assinaturas e API keys. Ele retoma sozinho.",
        "question": "Pergunta", "options": "Opções", "reason": "Motivo", "not_ready": "O card não está pronto para o desenvolvimento",
        "dashboard": "Painel",
        "autonomous": "Decisões autônomas tomadas até aqui: {n} - listadas no comentário \"{marker}\"",
        "dev_defaults": "Decisões de desenvolvimento tomadas como premissa no planejamento - o OK as aprova e o desenvolvimento as segue",
        "how_answer": "Para responder: comente neste card começando com `{prefix}` seguido da resposta.",
        "how_choice": "`{prefix} prosseguir` aceita o resultado como está; qualquer outro texto depois de `{prefix}` é a instrução da correção.",
        "how_approve_comment": "Para aprovar: um aprovador comenta `{prefix} ok` neste card.",
        "how_approve_column": "Para aprovar: um aprovador move este card para \"{status}\".",
        "how_resume": "Para tentar de novo depois de corrigir a causa: comente `{prefix} retomar` neste card.",
        "not_approver": "{who} não é aprovador desta empresa: o OK não foi contado. Um aprovador precisa dar o OK.",
        "how_manual_answer": "Para responder: `sdlc_run.py answer {key} --company {company} --text \"...\"`, ou o comando `answer` do workflow jarvis-sdlc.",
        "how_manual_approve": "Para aprovar: `sdlc_run.py approve {key} --company {company} --approver \"...\" --reference \"...\"`, ou o comando `approve` do workflow jarvis-sdlc.",
        "how_manual_resume": "Para tentar de novo depois de corrigir a causa: `sdlc_run.py resume {key} --company {company}`, ou o comando `resume` do workflow jarvis-sdlc.",
        "how_manual_run": "Para tentar de novo depois de corrigir o card: `sdlc_run.py run {key} --company {company}`, ou o comando `run` do workflow jarvis-sdlc.",
    },
}


def texts(language):
    return TEXTS["pt" if str(language or "").lower().startswith("pt") else "en"]


def status_of(result):
    return "LIMIT" if (result or {}).get("limit") else (result or {}).get("status")


def told(result):
    """True when the result is a stop a person has to know about."""
    return status_of(result) in TOLD


def not_approver(language, who):
    """The comment that answers an OK given by somebody who cannot approve."""
    return f"{MARKER} " + texts(language)["not_approver"].format(who=who)


def text(result, language="en", company="", replies=None, dashboard_url=None):
    """The comment of one stop. `replies` says how people answer on the card (the intake of the company):
    {"prefix": "@jarvis", "approval": "comment" | "column", "approved_status": "<name>"}; None = no intake, the notice
    names the commands instead."""
    t = texts(language)
    status = status_of(result)
    key, stage = result.get("key"), result.get("stage") or "-"
    values = {"key": key, "stage": stage, "company": company, "prefix": (replies or {}).get("prefix") or "",
              "status": (replies or {}).get("approved_status") or ""}
    lines = [f"{MARKER} " + t.get(status, "{key} - " + str(status)).format(**values)]
    question = result.get("question") or {}
    if status == "NEEDS_INPUT":
        if question.get("text"):
            lines.append(f"{t['question']}: {question['text']}")
        if question.get("options"):
            lines.append(f"{t['options']}: " + " · ".join(str(o) for o in question["options"]))
        lines.append(t["how_answer" if replies else "how_manual_answer"].format(**values))
        if replies and (question.get("stop") or result.get("stop")) in CHOICE_STOPS:
            lines.append(t["how_choice"].format(**values))
    elif status == "AWAITING_APPROVAL":
        if result.get("stop") == "card-not-ready" and result.get("error"):
            lines.append(f"{t['not_ready']}: {result['error']}")
        elif result.get("dev_defaults"):
            lines.append(f"{t['dev_defaults']}:")
            lines += [f"- {d.get('id')}: {d.get('question')} → {d.get('answer')}" for d in result["dev_defaults"]]
        if not replies:
            lines.append(t["how_manual_approve"].format(**values))
        elif replies.get("approval") == "column" and values["status"]:
            lines.append(t["how_approve_column"].format(**values))
        else:
            lines.append(t["how_approve_comment"].format(**values))
        if result.get("stop") == "card-not-ready":   # an approval already given still counts: fixing the card is enough
            lines.append(t["how_resume" if replies else "how_manual_run"].format(**values))
    elif status == "FAILED":
        if result.get("error"):
            lines.append(f"{t['reason']}: " + str(result["error"]).strip().splitlines()[0][:400])
        lines.append(t["how_resume" if replies else "how_manual_resume"].format(**values))
    decided = result.get("autonomous_decisions") or []
    if decided and status in ("NEEDS_INPUT", "FAILED", "LIMIT"):
        # the run decided some things by itself before stopping: they are in their own comment on the card
        import autonomous_decisions
        marker = autonomous_decisions.texts(language)["marker"]
        lines.append(t["autonomous"].format(n=len(decided), marker=marker))
    if dashboard_url:
        lines.append(f"{t['dashboard']}: {dashboard_url}")
    return "\n".join(lines)
