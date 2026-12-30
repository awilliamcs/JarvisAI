#!/usr/bin/env python3
"""
slack_notify.py - the Slack messages of jarvis-sdlc: every execution of a card says when it starts and when it ends.

Two messages per execution, always, in the same thread:

  start   the card, what is going to run and with which tool
  end     how it ended: done (with the pull request), waiting for approval, a question that needs a person, or the
          failure and where it stopped - plus the time of each stage and what ran in reduced mode

The first message of a card opens the thread; its address is kept in <sdlc-dir>/slack.json and every later message of
the card (this execution and the next ones) goes into it. When the planning already happens in a thread, writing that
thread to slack.json beforehand (`thread` command) puts the messages there.

Configuration (`companies[].sdlc.slack`):
  channel   id or name of the channel
  token     bot token (scope chat:write); without it, the variable JARVIS_SLACK_TOKEN_<ID> of the company
  webhook   incoming webhook URL, as an alternative to the token (a webhook cannot reply in a thread: each message is
            a new one in the channel); without it, the variable JARVIS_SLACK_WEBHOOK_<ID>

Slack is optional. With `enabled: false`, or with nothing configured, no message is sent and the stops of a card that
need a person are written as a comment on the card instead (card_notify.py).

A message that Slack refuses never stops a card: it is tried three times and the failure is returned to the caller.

Usage:
  python3 <jarvis-root>/scripts/slack_notify.py check  --company <id>
  python3 <jarvis-root>/scripts/slack_notify.py thread <sdlc-dir> --channel <id> --ts <thread timestamp>
  python3 <jarvis-root>/scripts/slack_notify.py send   <sdlc-dir> --company <id> --text "<message>"

Exit code: 0 ok (`check`: also `result=DISABLED`, Slack turned off for the company) · 1 Slack refused or did not
answer · 2 configuration (nothing configured for the company: `result=NOT_CONFIGURED`).
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

API = "https://slack.com/api/chat.postMessage"
THREAD_FILE = "slack.json"
TRIES = 3
TIMEOUT = 15

TEXTS = {
    "en": {
        "start": ":arrow_forward: *{key}*{summary} - {what} started ({tool})",
        "plan": "planning", "run": "development", "review": "agent review",
        "closed": ":rocket: *{key}* - published; the card was closed",
        "DONE": ":white_check_mark: *{key}* - development finished and ready for review",
        "AWAITING_APPROVAL": ":raised_hand: *{key}* - planning finished, waiting for the OK of an approver",
        "NEEDS_INPUT": ":question: *{key}* - stopped at {stage} and needs an answer",
        "FAILED": ":x: *{key}* - failed at {stage}",
        "LIMIT": ":hourglass: *{key}* - stopped at {stage}: usage limit reached on every subscription and API key",
        "dashboard": "Dashboard", "pr": "Pull request", "question": "Question", "options": "Options", "reason": "Reason", "stages": "Stages",
        "reduced": "Ran in reduced mode", "not_ready": "The card is not ready for development",
        "api_key": ":money_with_wings: Ran on an API key (billed per use)",
        "dev_defaults": "Development decisions taken as assumptions in the planning - the OK approves them and the development follows them",
        "autonomous": "Autonomous decisions of the development: {n} - listed in the pull request and on the card",
        "autonomous_card": "Autonomous decisions of the development: {n} - listed on the card",
        "open_items": "Left open, the pull request stays a draft",
    },
    "pt": {
        "start": ":arrow_forward: *{key}*{summary} - iniciando {what} ({tool})",
        "plan": "planejamento", "run": "desenvolvimento", "review": "revisão por agentes",
        "closed": ":rocket: *{key}* - publicado; o card foi encerrado",
        "DONE": ":white_check_mark: *{key}* - desenvolvimento concluído e pronto para revisão",
        "AWAITING_APPROVAL": ":raised_hand: *{key}* - planejamento concluído, aguardando o OK de um aprovador",
        "NEEDS_INPUT": ":question: *{key}* - parou em {stage} e precisa de uma resposta",
        "FAILED": ":x: *{key}* - falhou em {stage}",
        "LIMIT": ":hourglass: *{key}* - parou em {stage}: limite de uso atingido em todas as assinaturas e API keys",
        "dashboard": "Painel", "pr": "Pull request", "question": "Pergunta", "options": "Opções", "reason": "Motivo", "stages": "Etapas",
        "reduced": "Rodou em modo reduzido", "not_ready": "O card não está pronto para o desenvolvimento",
        "api_key": ":money_with_wings: Rodou em API key (cobrança por uso)",
        "dev_defaults": "Decisões de desenvolvimento tomadas como premissa no planejamento - o OK as aprova e o desenvolvimento as segue",
        "autonomous": "Decisões autônomas do desenvolvimento: {n} - listadas no pull request e no card",
        "autonomous_card": "Decisões autônomas do desenvolvimento: {n} - listadas no card",
        "open_items": "Em aberto, o pull request segue como rascunho",
    },
}


class SlackError(Exception):
    pass


def texts(language):
    return TEXTS["pt" if str(language or "").lower().startswith("pt") else "en"]


def _own_env(company_id, suffix):
    return f"JARVIS_SLACK_{suffix}_" + re.sub(r"[^A-Z0-9]", "_", str(company_id).upper())


def settings(block, company_id, env=None):
    """{channel, token, webhook} of the company, from the file and then from the company's own variables."""
    env = os.environ if env is None else env
    slack = block.get("slack") if isinstance(block.get("slack"), dict) else {}
    return {
        "channel": str(slack.get("channel") or "").strip(),
        "token": str(slack.get("token") or "").strip() or str(env.get(_own_env(company_id, "TOKEN")) or "").strip(),
        "webhook": str(slack.get("webhook") or "").strip() or str(env.get(_own_env(company_id, "WEBHOOK")) or "").strip(),
    }


def turned_off(block):
    """True when the company turned Slack off (`sdlc.slack.enabled = false`)."""
    slack = block.get("slack") if isinstance(block, dict) and isinstance(block.get("slack"), dict) else {}
    return slack.get("enabled") is False


def usable(block, company_id, env=None):
    """True when the messages of the company go to Slack: not turned off, and a channel and a token (or a webhook)
    are configured. Otherwise the stops that need a person are told on the card (card_notify.py)."""
    return not turned_off(block) and not missing(settings(block, company_id, env))


def missing(cfg):
    """What is missing to send a message; empty string = configured."""
    if cfg["webhook"]:
        return ""
    if not cfg["token"] and not cfg["channel"]:
        return "sdlc.slack.channel and a token (sdlc.slack.token or JARVIS_SLACK_TOKEN_<ID>), or sdlc.slack.webhook"
    if not cfg["token"]:
        return "a token (sdlc.slack.token or JARVIS_SLACK_TOKEN_<ID>)"
    if not cfg["channel"]:
        return "sdlc.slack.channel"
    return ""


def read_thread(sdlc_dir):
    path = os.path.join(sdlc_dir, THREAD_FILE)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def write_thread(sdlc_dir, channel, ts):
    os.makedirs(sdlc_dir, exist_ok=True)
    with open(os.path.join(sdlc_dir, THREAD_FILE), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"channel": channel, "ts": ts}, f)
        f.write("\n")


def _post(url, payload, token=None, opener=None):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST")
    req.add_header("Content-Type", "application/json; charset=utf-8")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT) as resp:
        return resp.read().decode("utf-8", "replace")


def send(cfg, text, sdlc_dir=None, opener=None, sleep=time.sleep):
    """Sends one message, in the card's thread when there is one. Returns the thread {channel, ts} (or {} with a
    webhook). SlackError after three refused tries."""
    lack = missing(cfg)
    if lack:
        raise SlackError(f"Slack is not configured for the company: missing {lack}")
    thread = read_thread(sdlc_dir) if sdlc_dir else {}
    last = ""
    for attempt in range(TRIES):
        try:
            if cfg["token"] and (cfg["channel"] or thread.get("channel")):
                payload = {"channel": thread.get("channel") or cfg["channel"], "text": text, "unfurl_links": False}
                if thread.get("ts"):
                    payload["thread_ts"] = thread["ts"]
                answer = json.loads(_post(API, payload, cfg["token"], opener) or "{}")
                if answer.get("ok"):
                    if sdlc_dir and not thread.get("ts") and answer.get("ts"):
                        write_thread(sdlc_dir, answer.get("channel") or payload["channel"], answer["ts"])
                    return {"channel": answer.get("channel"), "ts": thread.get("ts") or answer.get("ts")}
                last = str(answer.get("error") or "refused")
                if last in ("channel_not_found", "not_in_channel", "invalid_auth", "not_authed", "token_revoked", "missing_scope"):
                    break  # trying again does not change the answer
            else:
                body = _post(cfg["webhook"], {"text": text}, None, opener)
                if body.strip() in ("ok", ""):
                    return {}
                last = body.strip()[:200]
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
            last = str(e)
        if attempt < TRIES - 1:
            sleep(2 * (attempt + 1))
    raise SlackError(f"Slack did not accept the message: {last}")


# --------------------------------------------------------------------------- #
# The two messages of an execution
# --------------------------------------------------------------------------- #

def _duration(seconds):
    seconds = int(seconds or 0)
    return f"{seconds // 60}min" if seconds >= 60 else f"{seconds}s"


def start_text(key, segment, tool, language="en", summary=None, dashboard_url=None):
    t = texts(language)
    text = t["start"].format(key=key, summary=f" · {summary}" if summary else "", what=t.get(segment, segment), tool=tool)
    return text + (f"\n{t['dashboard']}: {dashboard_url}" if dashboard_url else "")


def closed_text(key, language="en", pr_url=None):
    t = texts(language)
    return t["closed"].format(key=key) + (f"\n{t['pr']}: {pr_url}" if pr_url else "")


def end_text(result, language="en", dashboard_url=None):
    t = texts(language)
    status = "LIMIT" if result.get("limit") else result.get("status")
    lines = [t.get(status, f"*{{key}}* - {status}").format(key=result.get("key"), stage=result.get("stage") or "-")]
    if result.get("pr_url"):
        lines.append(f"{t['pr']}: {result['pr_url']}")
    question = result.get("question") or {}
    if status == "NEEDS_INPUT" and question.get("text"):
        lines.append(f"*{t['question']}:* {question['text']}")
        if question.get("options"):
            lines.append(f"*{t['options']}:* " + " · ".join(question["options"]))
    if status == "AWAITING_APPROVAL" and result.get("stop") == "card-not-ready":
        lines.append(f"*{t['not_ready']}:* {result.get('error')}")
    elif status == "AWAITING_APPROVAL" and result.get("dev_defaults"):
        lines.append(f"*{t['dev_defaults']}:*")
        lines += [f"• {d.get('id')}: {d.get('question')} → {d.get('answer')}" for d in result["dev_defaults"]]
    if status in ("FAILED", "LIMIT") and result.get("error"):
        lines.append(f"*{t['reason']}:* " + str(result["error"]).strip().splitlines()[0][:400])
    if result.get("autonomous_decisions"):   # decisions the development took without asking (run decisions autonomous)
        # a card that stopped before its pull request has them only in the comment on the card
        where = "autonomous" if result.get("pr_url") or result.get("pr_urls") else "autonomous_card"
        lines.append(t[where].format(n=len(result["autonomous_decisions"])))
    if result.get("open_items"):
        lines.append(f"*{t['open_items']}:* " + "; ".join(result["open_items"])[:600])
    ran = [s for s in result.get("stages") or [] if s.get("status") in ("done", "failed", "needs_input") and s.get("seconds")]
    if ran:
        lines.append(f"{t['stages']}: " + " · ".join(f"{s['name']} {_duration(s['seconds'])}" for s in ran))
    reduced = sorted({f for s in result.get("stages") or [] for f in (s.get("reduced") or [])})
    if reduced:
        lines.append(f"{t['reduced']}: " + ", ".join(reduced))
    billed = [s for s in result.get("stages") or [] if s.get("credential_kind") == "api_key"]
    if billed:  # the subscriptions were at their limit: these stages cost money
        lines.append(f"{t['api_key']}: " + " · ".join(f"{s['name']} ({s.get('provider') or s.get('tool')})" for s in billed))
    checked = [s for s in result.get("stages") or [] if (s.get("guardrail") or {}).get("result")]
    if checked:  # only for a company with guardrails
        lines.append("Guardrails: " + " · ".join(
            f"{s['name']} {s['guardrail']['result']}" + ("*" if s["guardrail"].get("accepted_by") else "") for s in checked))
    if dashboard_url:  # where the card can be followed, when the company's runs report to a central dashboard
        lines.append(f"{t['dashboard']}: {dashboard_url}")
    return "\n".join(lines)


def main(argv=None):
    import card_ready
    import jarvis_company
    p = argparse.ArgumentParser(prog="slack_notify.py", description="Slack messages of jarvis-sdlc.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="says whether the company can send messages")
    s = sub.add_parser("send", help="sends one message in the card's thread")
    s.add_argument("sdlc_dir")
    s.add_argument("--text", required=True)
    for parser in (c, s):
        parser.add_argument("--company", required=True)
        parser.add_argument("--config", default=None, help=argparse.SUPPRESS)
    th = sub.add_parser("thread", help="records the thread the card's messages go into")
    th.add_argument("sdlc_dir")
    th.add_argument("--channel", required=True)
    th.add_argument("--ts", required=True)
    args = p.parse_args(argv)
    if args.cmd == "thread":
        write_thread(args.sdlc_dir, args.channel, args.ts)
        print("result=RECORDED")
        return 0
    try:
        _, cfg, _ = jarvis_company.load(args.config)
        company = jarvis_company.resolve(args.company, args.config)
    except jarvis_company.ConfigError as e:
        print(f"slack_notify: {e}", file=sys.stderr)
        return 2
    block = card_ready.sdlc_block(cfg, company["id"])
    slack = settings(block, company["id"])
    if turned_off(block):
        print(f"slack_notify: Slack is turned off for the company '{company['id']}' (sdlc.slack.enabled = false): the "
              f"stops of a card are told in a comment on the card", file=sys.stderr)
        print("result=DISABLED")
        return 0 if args.cmd == "check" else 2
    lack = missing(slack)
    if lack:
        print(f"slack_notify: Slack is not configured for the company '{company['id']}': missing {lack}. Without it the "
              f"stops of a card are told in a comment on the card", file=sys.stderr)
        print("result=NOT_CONFIGURED")
        return 2
    if args.cmd == "check":
        print("result=CONFIGURED via=" + ("token" if slack["token"] and slack["channel"] else "webhook"))
        return 0
    try:
        send(slack, args.text, args.sdlc_dir)
    except SlackError as e:
        print(f"slack_notify: {e}", file=sys.stderr)
        print("result=FAILED")
        return 1
    print("result=SENT")
    return 0


if __name__ == "__main__":
    sys.exit(main())
