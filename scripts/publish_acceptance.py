#!/usr/bin/env python3
"""
publish_acceptance.py - takes the result of the acceptance tests to the card: one comment and the report.

The card is the Jira card or, for a company with `companies[].tracker = "github"`, the GitHub issue (GH-<number>): an
issue takes no attachment, so there only the comment is published and the report stays with the artifacts.

Reads the latest reported run of the feature (<artefatos>/Resume/<ID_Task>/acceptance_vN/results.json, written by
`run_acceptance.py report`) and, with the credentials of the feature's company and of no other:

  1. attaches report.html to the card, under a name that carries the commit and the round
     (acceptance-<KEY>-<commit>-r<N>.html) - the same file is never attached twice;
  2. writes ONE comment with the result, scenario by scenario, and the name of the attachment. A later round
     rewrites that same comment instead of adding another one.

What goes to the card follows the company's tests file:
  - `publish.jira_comment: false`           nothing is published (`result=SKIP`);
  - `publish.attach` other than `html`      only the comment;
  - personal data (`personal_data.env_has_real` is not false and `tracker_allows` is not true): the report is NOT
    attached and the comment carries only the id, the title and the status of each scenario - never what the system
    returned.

The REST API is used on purpose, also where the Atlassian MCP is the default channel: the MCP does not send
attachments. A company with no API credentials gets `result=NO_CREDENTIALS`: publish the text of --dry-run through
the MCP and tell the person which file to attach by hand.

Usage:
  python3 <jarvis-root>/scripts/publish_acceptance.py <ID_Task> --company <id> [--card <KEY>] [--dry-run]
                                                    [--root DIR] [--project NAME] [--base DIR]

  --card     Key of the card - Jira or GH-<number> (default: the ID_Task, when it is a card key). No card = nothing to publish.
  --dry-run  Prints the comment and the name of the attachment and calls nothing: the draft a person approves.

The last line is always `result=<PUBLISHED|DRY_RUN|SKIP|NO_RUN|NO_CREDENTIALS|FAILED> ...`.
Exit codes: 0 PUBLISHED / DRY_RUN / SKIP, 1 NO_RUN, 2 usage or NO_CREDENTIALS, 3 Jira refused or did not answer.
"""

import argparse
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import card_source  # noqa: E402
import run_acceptance as ra  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

PROG = "publish_acceptance"
MARKER = "jarvis:acceptance-tests"   # what makes a later round find and rewrite the same comment
CARD_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]+-\d+$")
MAX_LINE = 400

TEXT = {
    "en": {"title": "Acceptance tests", "PASS": "passed", "FAIL": "failed", "INCOMPLETE": "incomplete",
           "passed": "passed", "failed": "failed", "not-run": "not executed", "manual": "manual (to be run by a person)",
           "summary": "{passed} passed · {failed} failed · {not_run} not executed · {manual} manual",
           "meta": "Project {project} · environment {environment} · commit {commit} · round {round} · {date}",
           "expected": "expected", "obtained": "obtained", "simulated": "simulated state",
           "attached": "Report with the evidence attached: {name}",
           "kept": "The evidence is not attached (it may contain personal data): it is kept with the delivery documents of the feature.",
           "no_attach": "The report with the evidence is kept with the delivery documents of the feature."},
    "pt": {"title": "Testes de aceitação", "PASS": "aprovado", "FAIL": "reprovado", "INCOMPLETE": "incompleto",
           "passed": "passou", "failed": "falhou", "not-run": "não executado", "manual": "manual (a ser executado por uma pessoa)",
           "summary": "{passed} passaram · {failed} falharam · {not_run} não executados · {manual} manuais",
           "meta": "Projeto {project} · ambiente {environment} · commit {commit} · rodada {round} · {date}",
           "expected": "esperado", "obtained": "obtido", "simulated": "estado simulado",
           "attached": "Relatório com as evidências em anexo: {name}",
           "kept": "As evidências não foram anexadas (podem conter dados pessoais): ficam junto dos documentos de entrega da feature.",
           "no_attach": "O relatório com as evidências fica junto dos documentos de entrega da feature."},
}


def finish(code, result, **fields):
    extra = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
    print(f"result={result}" + (f" {extra}" if extra else ""))
    return code


def attachment_name(results, card):
    return f"acceptance-{card.upper()}-{str(results.get('commit') or '')[:8]}-r{results.get('round')}.html"


def what_goes(results):
    """(comment, attach the report, the comment may carry what the system returned) from the `publish` of the run."""
    publish = results.get("publish") or {}
    allowed = publish.get("evidence_allowed") is True
    return publish.get("jira_comment") is not False, allowed and publish.get("attach") == "html", allowed


def comment_text(results, card, attachment, detailed):
    """Plain text of the comment, in the language of the feature's artifacts."""
    t = TEXT["pt" if al.is_portuguese(results.get("language")) else "en"]
    totals = results.get("totals") or {}
    lines = [f"{t['title']} - {card.upper()}: {t[results['verdict']]}",
             t["summary"].format(**{k: totals.get(k, 0) for k in ("passed", "failed", "not_run", "manual")}),
             t["meta"].format(project=results.get("project"), environment=results.get("environment"),
                              commit=str(results.get("commit") or "")[:10], round=results.get("round"),
                              date=str(results.get("generated_at") or "")[:16].replace("T", " ")),
             ""]
    for s in results.get("scenarios") or []:
        lines.append(f"{s['id']} [{t[s['status']]}] {s['scenario']}"[:MAX_LINE])
        if detailed and s["status"] in ("passed", "failed"):
            lines.append(f"    {t['expected']}: {s['expected']}"[:MAX_LINE])
            lines.append(f"    {t['obtained']}: {s['obtained']}" [:MAX_LINE] + (f" ({t['simulated']})" if s.get("simulated") else ""))
        elif s["status"] == "not-run" and s.get("notes"):
            lines.append(f"    {s['notes']}"[:MAX_LINE])
    lines.append("")
    lines.append(t["attached"].format(name=attachment) if attachment else (t["no_attach"] if detailed else t["kept"]))
    lines.append(f"[{MARKER}]")
    return "\n".join(lines)


def main(argv=None, opener=None):
    p = argparse.ArgumentParser(prog="publish_acceptance.py", description="Publishes the result of the acceptance tests to the Jira card: one comment and the report as an attachment.")
    p.add_argument("task", help="Task ID (Jira key or slug)")
    p.add_argument("--card", default=None, help="Key of the Jira card (default: the ID_Task, when it is a card key)")
    p.add_argument("--dry-run", action="store_true", help="Prints the comment and the attachment name and calls nothing")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    jp.add_arguments(p)
    args = p.parse_args(argv)
    company = (args.company or os.environ.get(jp.ENV_COMPANY, "")).strip()
    if not company:
        print(f"{PROG}: --company is required: the card is published with the credentials of the feature's company", file=sys.stderr)
        return 2
    args.company = company
    card = (args.card or args.task).strip()
    if not CARD_RE.match(card):
        print(f"  the feature {args.task} has no card (pass --card <KEY>): nothing to publish")
        return finish(0, "SKIP")
    try:
        paths = jp.from_args(args, PROG)
        run_dir = ra.latest_run(paths.resume_task(args.task))
    except jp.PathError as e:
        print(f"{PROG}: {e}", file=sys.stderr)
        return 2
    try:
        results = ra.read_json(os.path.join(run_dir, ra.RESULTS_FILE)) if run_dir else None
    except (OSError, ValueError):
        results = None
    if not isinstance(results, dict) or results.get("verdict") not in ("PASS", "FAIL", "INCOMPLETE"):
        print(f"  no reported run of the acceptance tests for {args.task} (run_acceptance.py report)")
        return finish(1, "NO_RUN")

    comment, attach, detailed = what_goes(results)
    tracker = card_source.tracker_of(company, args.config)
    attach = attach and tracker != "github"   # a GitHub issue takes no attachment: the report stays with the artifacts
    if not comment:
        print("  the company's tests file turns the publication off (`publish.jira_comment: false`)")
        return finish(0, "SKIP")
    report = os.path.join(run_dir, ra.REPORT_FILE)
    attach = attach and os.path.isfile(report)
    name = attachment_name(results, card) if attach else None
    text = comment_text(results, card, name, detailed)

    if args.dry_run:
        print(f"card        {card.upper()} (company {company})")
        print(f"attachment  {name + ' <- ' + report if name else 'none'}")
        print("comment:")
        print(text)
        return finish(0, "DRY_RUN", card=card.upper())

    try:
        _, client = card_source.client_for(company, args.config, args.root, card, opener=opener, tracker=tracker)
    except card_source.CardError as e:
        print(f"  {e}")
        if tracker == "github":
            print("  publish the text of --dry-run on the issue through the GitHub MCP or the gh CLI of the company's account")
        else:
            print("  publish the text of --dry-run through the Atlassian MCP of the company's site and tell the person which file to attach")
        return finish(2, "NO_CREDENTIALS")
    try:
        attached = card_source.call(client.attach, card, report, name) if name else (None, "none")
        comment_id, how = card_source.call(client.upsert_comment, card, text, MARKER)
    except card_source.CardError as e:
        print(f"  ERROR {e}")
        return finish(e.code if e.code in (2, 3) else 3, "FAILED", card=card.upper())

    state = ra.load_run(run_dir)
    published = {"card": card.upper(), "comment": comment_id, "comment_action": how, "attachment": name,
                 "attachment_action": attached[1], "round": results.get("round"), "commit": results.get("commit"),
                 "at": datetime.datetime.now().isoformat(timespec="seconds")}
    ra.write_json(os.path.join(run_dir, ra.RUN_FILE), dict(state, published=published))
    print(f"  comment {how} on {card.upper()} (id {comment_id})")
    print(f"  attachment: {name + ' (' + attached[1] + ')' if name else 'none'}")
    return finish(0, "PUBLISHED", card=card.upper(), comment=comment_id, attachment=name)


if __name__ == "__main__":
    raise SystemExit(main())
