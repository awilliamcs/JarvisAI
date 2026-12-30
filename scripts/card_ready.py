#!/usr/bin/env python3
"""
card_ready.py - entry gate of the unattended part of jarvis-sdlc: may the development of this card start?

Development only starts when a named person approved the card. This gate is what makes that true whatever the tool
that runs the flow:

  1. the company has jarvis-sdlc turned on (`companies[].sdlc.enabled`);
  2. there is an approval record of the card (approval.json, written by `sdlc_run.py approve`) with who approved and
     the reference of the OK message;
  3. who approved is in `companies[].sdlc.approvers` (an empty list approves nobody);
  4. the card says what "done" means: its description has acceptance criteria (a task list `- [ ]` in a GitHub issue
     counts);
  5. the card is in the status configured as approved, when one is configured: `sdlc.jira_status.approved` for a Jira
     card; for a GitHub issue (`companies[].tracker = "github"`), the column `sdlc.github_status.approved` of its
     board (`companies[].github.project`), or, without a board, the label `sdlc.github_labels.approved` on it.
     A column or a label never approves a card by itself: item 2 and 3 are always required.

Usage:
  python3 <jarvis-root>/scripts/card_ready.py <KEY> --company <id> [--root <repository>] [--card-file <card.json>]

`--card-file` reads the card from a JSON file (the output of `jira_client.py get --json` or `github_issues_client.py
get --json`) instead of calling the tracker of the company.
Exit code: 0 ready · 1 not ready (reasons on stderr, `result=NOT_READY`) · 2 configuration.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import sdlc_result  # noqa: E402
from jira_client import fold  # noqa: E402

CRITERIA_RE = re.compile(
    r"acceptance criteri|criterios? de aceit|definition of done|\bgiven\b.+\bwhen\b|\bdado\b.+\bquando\b|^\s*-\s*\[[ x]\]",
    re.I | re.M | re.S)


def sdlc_block(cfg, company_id):
    """The raw `sdlc` block of the company in the configuration file ({} when missing)."""
    for entry in (cfg.get("companies") or []) if isinstance(cfg, dict) else []:
        if isinstance(entry, dict) and fold(entry.get("id")) == fold(company_id):
            block = entry.get("sdlc")
            return block if isinstance(block, dict) else {}
    return {}


def company_block(cfg, company_id, name):
    """A raw block of the company in the configuration file (`ci`, `worktree`...); {} when missing."""
    for entry in (cfg.get("companies") or []) if isinstance(cfg, dict) else []:
        if isinstance(entry, dict) and fold(entry.get("id")) == fold(company_id):
            block = entry.get(name)
            return block if isinstance(block, dict) else ({"enabled": block} if isinstance(block, bool) else {})
    return {}


def approvers(block):
    raw = block.get("approvers")
    if isinstance(raw, str):
        raw = [raw]
    return [str(a).strip() for a in (raw or []) if str(a).strip()]


def is_approver(block, name):
    return fold(name) in {fold(a) for a in approvers(block)}


def check_approval(block, approval):
    """Problems of the approval record against the company's approvers."""
    if not isinstance(approval, dict):
        return ["no approval record: the card was not approved (`sdlc_run.py approve <KEY> --approver ... --reference ...`)"]
    problems = []
    who, ref = str(approval.get("approver") or "").strip(), str(approval.get("reference") or "").strip()
    if not who:
        problems.append("the approval record does not say who approved")
    elif not approvers(block):
        problems.append("the company has no approver configured (companies[].sdlc.approvers): nobody can approve a card")
    elif not is_approver(block, who):
        problems.append(f"'{who}' is not an approver of the company (companies[].sdlc.approvers)")
    if not ref:
        problems.append("the approval record has no reference of the OK message (link or id of the message in the thread)")
    return problems


def check_card(block, issue):
    """Problems of the card itself."""
    problems = []
    if not isinstance(issue, dict):
        return ["the card could not be read"]
    if not CRITERIA_RE.search(fold(issue.get("description")).replace("\r", "")):
        problems.append("the card has no acceptance criteria in its description (a section 'Acceptance criteria' / "
                        "'Critérios de aceite', a checklist or Given/When scenarios)")
    if issue.get("tracker") == "github":
        return problems + check_issue(block, issue)
    wanted = str(((block.get("jira_status") or {}) if isinstance(block.get("jira_status"), dict) else {}).get("approved") or "").strip()
    if wanted and fold(issue.get("status")) != fold(wanted):
        problems.append(f"the card is in '{issue.get('status')}', not in '{wanted}' (sdlc.jira_status.approved)")
    return problems


def check_issue(block, issue):
    """Problems specific to a GitHub issue: closed, or - when the company configured it - not in the approved column of
    its board, or without the approved label when there is no board."""
    problems = []
    if str(issue.get("state") or "").lower() == "closed":
        problems.append(f"the issue {issue.get('reference') or issue.get('key')} is closed")
    board = issue.get("board") if isinstance(issue.get("board"), dict) else None
    if board:
        columns = block.get("github_status") if isinstance(block.get("github_status"), dict) else {}
        wanted = columns.get("approved")
        if isinstance(wanted, str) and wanted.strip():
            if board.get("error"):
                problems.append(f"the board {board.get('project')} could not be read: {board['error']}")
            elif not board.get("on_board"):
                problems.append(f"the issue is not on the board {board.get('project')} (companies[].github.project)")
            elif fold(board.get("status")) != fold(wanted):
                problems.append(f"the issue is in the column '{board.get('status') or '(none)'}' of the board, not in "
                                f"'{wanted.strip()}' (sdlc.github_status.approved)")
        return problems
    labels = block.get("github_labels") if isinstance(block.get("github_labels"), dict) else {}
    wanted = labels.get("approved")
    if isinstance(wanted, str) and wanted.strip() and fold(wanted) not in {fold(n) for n in issue.get("labels") or []}:
        problems.append(f"the issue does not have the label '{wanted.strip()}' (sdlc.github_labels.approved)")
    return problems


def check(block, approval, issue):
    """Every reason why the development of the card may not start; empty list = ready."""
    if block.get("enabled") is not True:
        return ["jarvis-sdlc is not turned on for the company (companies[].sdlc.enabled = true)"]
    return check_approval(block, approval) + check_card(block, issue)


def main(argv=None):
    import jarvis_company
    import jarvis_paths as jp
    p = argparse.ArgumentParser(prog="card_ready.py", description="Entry gate of jarvis-sdlc: the card may go to development.")
    p.add_argument("key")
    jp.add_arguments(p)
    p.add_argument("--card-file", default=None, help="card as JSON (jira_client.py / github_issues_client.py get --json) "
                                                     "instead of calling the tracker")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if not args.company:
        print("card_ready: --company is required", file=sys.stderr)
        return 2
    if args.config:
        os.environ[jarvis_company.ENV_CONFIG] = os.path.abspath(args.config)
    try:
        _, cfg, _ = jarvis_company.load(args.config)
        jarvis_company.resolve(args.company, args.config)
    except jarvis_company.ConfigError as e:
        print(f"card_ready: {e}", file=sys.stderr)
        return 2
    block = sdlc_block(cfg, args.company)
    paths = jp.from_args(args, "card_ready")
    approval_path = os.path.join(paths.task(args.key), "sdlc", sdlc_result.APPROVAL_FILE)
    approval = None
    if os.path.isfile(approval_path):
        with open(approval_path, encoding="utf-8-sig") as f:
            approval = json.load(f)
    if args.card_file:
        with open(args.card_file, encoding="utf-8-sig") as f:
            issue = json.load(f)
    else:
        import card_source
        try:
            issue = card_source.get_issue(args.company, args.key, args.config, args.root, block)
        except card_source.CardError as e:
            print(f"card_ready: {e}", file=sys.stderr)
            return 2 if e.code == 2 else 1
    problems = check(block, approval, issue)
    for problem in problems:
        print(f"card_ready: {problem}", file=sys.stderr)
    print("result=" + ("NOT_READY" if problems else "READY"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
