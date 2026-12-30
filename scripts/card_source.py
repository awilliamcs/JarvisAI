#!/usr/bin/env python3
"""
card_source.py - where the cards of a company come from: Jira (default) or GitHub Issues.

`companies[].tracker` says it: "jira" (or empty) keeps everything as it always was; "github" makes the issues of the
company's GitHub repository its cards. The scripts that touch the card (card_ready.py, sdlc_run.py,
publish_acceptance.py) ask this module for the client instead of importing one of them, and get back an object with
the same operations (get_issue, comments, add_comment, upsert_comment) plus `move()` for the statuses of the flow.

Not a command: imported by the scripts. `python3 card_source.py --company <id>` prints the tracker of a company.
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TRACKERS = ("jira", "github")
DEFAULT_TRACKER = "jira"


class CardError(Exception):
    def __init__(self, message, code=3):
        super().__init__(message)
        self.code = code


def normalize_tracker(value):
    s = str(value or "").strip().lower()
    return s if s in TRACKERS else DEFAULT_TRACKER


def tracker_of(company_id, config=None):
    """Tracker of a company ("jira" when the company or the field is missing)."""
    import jarvis_company
    try:
        return normalize_tracker(jarvis_company.resolve(company_id, config).get("tracker"))
    except jarvis_company.ConfigError:
        return DEFAULT_TRACKER


def label(tracker):
    return "GitHub" if tracker == "github" else "Jira"


def client_for(company_id, config=None, root=None, ref=None, block=None, opener=None, tracker=None):
    """(tracker, client) of the company's cards, with ONLY that company's credentials. Raises CardError."""
    tracker = tracker or tracker_of(company_id, config)
    if tracker == "github":
        import github_issues_client as gic
        try:
            return tracker, gic.from_company(company_id, config, root, ref, gic.status_labels(block), opener,
                                             gic.board_statuses(block))
        except gic.GitHubIssuesError as e:
            raise CardError(str(e), e.code)
    import jira_client
    try:
        return tracker, jira_client.from_company(company_id, config, opener)
    except jira_client.JiraError as e:
        raise CardError(str(e), e.code)


def target_of(tracker, block, status_key):
    """What a status of the flow becomes in the tracker: the Jira status name of `sdlc.jira_status`, or the status itself
    for GitHub (its column comes from `sdlc.github_status` with a board, its label from `sdlc.github_labels` without
    one). None = nothing to do."""
    if not status_key:
        return None
    if tracker == "github":
        import github_issues_client as gic
        mapped = gic.status_labels(block).get(status_key) or gic.board_statuses(block).get(status_key)
        return status_key if (mapped or status_key == "done") else None
    statuses = (block or {}).get("jira_status") if isinstance((block or {}).get("jira_status"), dict) else {}
    return str(statuses.get(status_key) or "").strip() or None


def move(tracker, client, key, block, status_key):
    """Moves the card to a status of the flow. Returns the outcome ("moved" / "already") or None when the company maps
    nothing to that status."""
    target = target_of(tracker, block, status_key)
    if not target:
        return None
    if tracker == "github":
        return client.set_status(key, target) if client.handles(target) else None
    return client.transition(key, target)


def call(fn, *args):
    """Runs a client operation turning its own error into CardError."""
    import github_issues_client as gic
    import jira_client
    try:
        return fn(*args)
    except (gic.GitHubIssuesError, jira_client.JiraError) as e:
        raise CardError(str(e), e.code)


def get_issue(company_id, key, config=None, root=None, block=None, opener=None):
    tracker, client = client_for(company_id, config, root, key, block, opener)
    return call(client.get_issue, key)


def main(argv=None):
    p = argparse.ArgumentParser(prog="card_source.py", description="Tracker of the cards of a company (jira or github).")
    p.add_argument("--company", required=True)
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    print(tracker_of(args.company, args.config))
    return 0


if __name__ == "__main__":
    sys.exit(main())
