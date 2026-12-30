#!/usr/bin/env python3
"""
sdlc_intake.py - the intake of jarvis-sdlc: picks the cards of a company in Jira, or on its GitHub Projects board, and
sets going again the ones that stopped, without Slack and without anybody typing a command.

One execution does three things, for one company or for every company that has the intake turned on:

  1. New cards. Each rule of `companies[].sdlc.intake.rules` names a board (its URL), an assignee and a column of that
     board. A card is picked only when it is on that board, assigned to that person and in that column - the three
     together, never fewer - and it never ran. A picked card goes through `plan` (and moves to `jira_status.picked`,
     when the company maps it), at most `max_per_run` cards per execution.

  2. Cards that stopped. They are found in the state Jarvis keeps of each card, not in a column: a card that was
     picked has already left the column it was picked in. For each one the comments written after the stop are read,
     and only the ones that start with the prefix (`@jarvis` by default) count:

       waiting for an answer     `@jarvis <answer>`            -> answer + resume
       waiting for the approval  `@jarvis ok`                  -> approve + run + review   (approval = "comment")
                                 the card moved to the approved status by an approver      (approval = "column")
                                 `@jarvis replan`              -> the planning again, from the Constitution
       failed                    `@jarvis resume`              -> resume
       stopped at the usage limit                               -> resume, with no comment needed

     Who approves is checked by the Atlassian account id of the author (`intake.approvers` maps it to the name in
     `sdlc.approvers`), never by the display name. `intake.responders` limits who can answer; empty = anybody who can
     comment on the card. A comment is acted on once (its id is kept in <sdlc-dir>/intake.json).

  3. The review of the pull requests the flow opened (`sdlc.intake.feedback`, on unless set to false). For each project
     of the rules, pr_feedback.py collects the people's comments of the pull requests not yet merged or closed and the
     pr-feedback-analyst - on the cheaper model of the tool: agents.tools.<provider>.models["pr-feedback"], else haiku
     on Claude Code - turns the new ones into lessons. A suggestion for the project memory's guidelines.md stays
     pending for a person (`/jarvis feedback`). A failure here never stops the cards.

GitHub (`companies[].tracker = "github"`): the cards are the open issues of the company's repository on its board
(`companies[].github.project`). A rule names the assignee (a login, or `me` = the account of the token) and the column
of the board; its `board`, when given, must be the company's board, and `jql` does not apply. Only the comments of the
repository's owners, members and collaborators are read; `intake.approvers` and `intake.responders` hold logins; the
approval by column reads the moves of the board's Status field made by a person, never by a workflow of the board. The
prefix defaults to `/jarvis`, since `@jarvis` would mention a GitHub user of that name.

The intake is a pull: neither Jira nor GitHub ever calls the machine. Run it on a schedule - setups/windows/schedule-intake.ps1 on the
machine that runs Jarvis, or the jarvis-sdlc-intake workflow on a runner.

Usage:
  python3 <jarvis-root>/scripts/sdlc_run.py intake --all [--dry-run]
  python3 <jarvis-root>/scripts/sdlc_run.py intake --company <id> [--root <repo>] [--key <KEY>] [--dry-run] [--tool <tool>]

  --all       every company with `sdlc.enabled` and `sdlc.intake.enabled` true; each rule needs its own `root`
  --root      the repository of every rule (a runner, where the code is checked out); default: the `root` of each rule
  --key       only this card, with the same checks (the entry point of a Jira automation)
  --dry-run   prints what would be done; runs nothing and marks no comment as read

Last line: `result=OK companies=<n> picked=<n> replanned=<n> answered=<n> approved=<n> resumed=<n> ignored=<n> feedback=<n>`
(feedback = features whose new review comments were distilled).
Exit code: 0 ok · 2 configuration · 3 the tracker refused or did not answer · 12 stopped at the usage limit.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import card_notify  # noqa: E402
import card_ready  # noqa: E402
import github_issues_client as gic  # noqa: E402
import jira_client  # noqa: E402
import sdlc_result as sr  # noqa: E402
from jira_client import fold  # noqa: E402

STATE_FILE = "intake.json"
DEFAULT_PREFIX = "@jarvis"
GITHUB_PREFIX = "/jarvis"   # on GitHub, `@jarvis` mentions (and notifies) the user of that name
TRACKER_ERRORS = (jira_client.JiraError, gic.GitHubIssuesError)
DEFAULT_MAX = 1
APPROVAL_MODES = ("comment", "column")
APPROVE_WORDS = ("ok", "okay", "approve", "approved", "lgtm", "aprovar", "aprovado", "aprovo")
RESUME_WORDS = ("resume", "retry", "retomar", "retome")
REPLAN_WORDS = ("replan", "replanejar", "replaneje")
COUNTERS = ("picked", "replanned", "answered", "approved", "resumed", "ignored", "feedback")
EXIT_LIMIT = 12


class IntakeError(Exception):
    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

def _text(value):
    return str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""


def settings(block, tracker=None):
    """`sdlc.intake` of a company with its defaults applied. `tracker` picks the default prefix and where the approved
    status comes from (sdlc.jira_status or sdlc.github_status); None = whichever of them is set."""
    raw = block.get("intake") if isinstance(block.get("intake"), dict) else {}
    try:
        limit = max(1, int(raw.get("max_per_run") or DEFAULT_MAX))
    except (TypeError, ValueError):
        limit = DEFAULT_MAX
    approvers = raw.get("approvers") if isinstance(raw.get("approvers"), dict) else {}
    rules = []
    for rule in raw.get("rules") if isinstance(raw.get("rules"), list) else []:
        rule = rule if isinstance(rule, dict) else {}
        rules.append({"board": _text(rule.get("board")), "assignee": _text(rule.get("assignee")),
                      "column": _text(rule.get("column")), "jql": _text(rule.get("jql")), "root": _text(rule.get("root"))})
    statuses = block.get("jira_status") if isinstance(block.get("jira_status"), dict) else {}
    columns = block.get("github_status") if isinstance(block.get("github_status"), dict) else {}
    approved = {"jira": _text(statuses.get("approved")), "github": _text(columns.get("approved"))}
    return {"enabled": raw.get("enabled") is True, "max_per_run": limit,
            "prefix": _text(raw.get("prefix")) or (GITHUB_PREFIX if tracker == "github" else DEFAULT_PREFIX),
            "approval": fold(raw.get("approval")) or APPROVAL_MODES[0],
            "responders": [_text(r) for r in (raw.get("responders") if isinstance(raw.get("responders"), list) else []) if _text(r)],
            "approvers": {_text(k): _text(v) for k, v in approvers.items() if _text(k) and _text(v)},
            "approved_status": approved[tracker] if tracker in approved else (approved["jira"] or approved["github"]),
            "feedback": raw.get("feedback") is not False,
            "rules": rules}


def problems(conf, tracker="jira", root=None, board=None):
    """What stops the intake of a company; empty list = it can run. An incomplete rule is a problem, never a wider
    search: a card is picked by board, assignee and column together. `board`: the company's GitHub board (github.project)."""
    out = []
    github = tracker == "github"
    if github and not board:
        out.append("the intake of a company whose cards are GitHub issues reads its board: set companies[].github.project")
    if conf["approval"] not in APPROVAL_MODES:
        out.append(f"sdlc.intake.approval must be one of {', '.join(APPROVAL_MODES)} (found: {conf['approval']})")
    if conf["approval"] == "column" and not conf["approved_status"]:
        where = "sdlc.github_status.approved: the column" if github else "sdlc.jira_status.approved: the status"
        out.append(f"sdlc.intake.approval = column needs {where} an approver moves the card to")
    if github and board and conf["approval"] == "column" and board["status_field"].lower() != gic.DEFAULT_STATUS_FIELD.lower():
        out.append(f"sdlc.intake.approval = column needs the board's {gic.DEFAULT_STATUS_FIELD} field (GitHub records who "
                   f"moved a card for that field only; github.project.status_field is {board['status_field']})")
    if conf["prefix"].startswith(card_notify.MARKER):
        out.append(f"sdlc.intake.prefix cannot start with {card_notify.MARKER}: that marks the notices of the flow itself")
    if not conf["rules"]:
        out.append("sdlc.intake.rules is empty: a rule names the board, the assignee and the column of the cards to pick")
    for n, rule in enumerate(conf["rules"], 1):
        if github:
            missing = [name for name in ("assignee", "column") if not rule[name]]
            ruled = gic.parse_board(rule["board"]) if rule["board"] else None
            if missing:
                out.append(f"sdlc.intake.rules[{n}] has no {', '.join(missing)}: assignee and column are required")
            elif rule["board"] and board and (not ruled or ruled["number"] != board["number"]
                                               or (ruled["owner"] and board["owner"] and ruled["owner"].lower() != board["owner"].lower())):
                out.append(f"sdlc.intake.rules[{n}].board is not the company's board (github.project): leave it empty")
        else:
            missing = [name for name in ("board", "assignee", "column") if not rule[name]]
            if missing:
                out.append(f"sdlc.intake.rules[{n}] has no {', '.join(missing)}: board, assignee and column are all required")
            elif jira_client.board_id(rule["board"]) is None:
                out.append(f"sdlc.intake.rules[{n}].board is not a board: paste its URL (.../boards/<number>)")
        where = root or rule["root"]
        if not where:
            out.append(f"sdlc.intake.rules[{n}] has no root: the local folder of the repository its cards are developed in")
        elif not os.path.isdir(os.path.expanduser(where)):
            out.append(f"sdlc.intake.rules[{n}].root is not a folder: {where}")
    return out


def replies(block, tracker=None):
    """How people answer on the card, for the notices (card_notify.text); None when the company has no intake."""
    conf = settings(block, tracker)
    if not conf["enabled"]:
        return None
    return {"prefix": conf["prefix"], "approval": conf["approval"], "approved_status": conf["approved_status"]}


# --------------------------------------------------------------------------- #
# The comments of a card that stopped
# --------------------------------------------------------------------------- #

def load_state(sdlc_dir):
    path = os.path.join(sdlc_dir, STATE_FILE)
    data = {}
    if os.path.isfile(path):
        try:
            data = sr._read_json(path)
        except (OSError, ValueError):
            data = {}
    data = data if isinstance(data, dict) else {}
    return {"consumed": [str(i) for i in data.get("consumed") or []], "moves": [str(i) for i in data.get("moves") or []]}


def save_state(sdlc_dir, state):
    sr._write_json(os.path.join(sdlc_dir, STATE_FILE), state)


def command_text(comment, prefix):
    """What comes after the prefix in a comment, or None when the comment does not start with it. A notice of the flow
    is never a command. The prefix may have been turned by Jira into the mention of a user (`@Jarvis Bot`): the whole
    mention is dropped."""
    text = str(comment.get("text") or "").strip()
    if not text or text.startswith(card_notify.MARKER):
        return None
    mention = str(comment.get("lead_mention") or "").strip()
    if mention and fold(mention).startswith(fold(prefix)) and text.startswith(mention):
        return text[len(mention):].lstrip(" :,-\n\t") or ""
    if not fold(text[:len(prefix)]) == fold(prefix):
        return None
    rest = text[len(prefix):]
    if rest and not rest[0].isspace() and rest[0] not in ":,":
        return None  # `@jarvisbot` is another word, not the prefix
    return rest.lstrip(" :,\n\t")


def first_word(text):
    words = fold(text).replace(".", " ").replace("!", " ").split()
    return words[0] if words else ""


def last_notice(sdlc_dir):
    """Id of the comment of the last notice written on the card, or None."""
    for event in reversed(sr.read_jsonl(sdlc_dir, sr.EVENTS_FILE)):
        if event.get("event") == "card_notice" and event.get("comment"):
            return str(event["comment"])
    return None


def new_commands(comments, conf, state, notice_id, since):
    """The comments that are commands of the stop the card is in: written after the notice of the stop (or, with no
    notice, after `since`), starting with the prefix, not yet acted on and by somebody allowed to answer.
    Returns [(comment, text after the prefix)], oldest first."""
    start = 0
    ids = [str(c.get("id")) for c in comments]
    if notice_id and notice_id in ids:
        start = ids.index(notice_id) + 1
    out = []
    for comment in comments[start:]:
        if str(comment.get("id")) in state["consumed"]:
            continue
        if not (notice_id and notice_id in ids) and since is not None:
            created = jira_client.parse_time(comment.get("created"))
            if created is None or created < since:
                continue
        text = command_text(comment, conf["prefix"])
        if text is None:
            continue
        if conf["responders"] and str(comment.get("author_id") or "") not in conf["responders"]:
            continue
        out.append((comment, text))
    return out


def approver_name(block, conf, account_id):
    """Name (as in sdlc.approvers) of the approver with this account id, or None. Never decided by a display name."""
    account_id = str(account_id or "").strip()
    if not account_id:
        return None
    name = conf["approvers"].get(account_id)
    if name and card_ready.is_approver(block, name):
        return name
    return account_id if card_ready.is_approver(block, account_id) else None


def approving_move(history, status, since):
    """The last move of the card to `status` made after `since`: its changelog entry, or None."""
    for entry in reversed(history):
        if any(fold(i.get("field")) == "status" and fold(i.get("to")) == fold(status) for i in entry.get("items") or []):
            created = jira_client.parse_time(entry.get("created"))
            return entry if (since is None or (created is not None and created >= since)) else None
    return None


# --------------------------------------------------------------------------- #
# One company
# --------------------------------------------------------------------------- #

class Intake:
    def __init__(self, company, cfg, opts, run, client, out=print, paths_for=None, analyst=None):
        self.company, self.cfg, self.opts, self.run, self.client, self.out = company, cfg, opts, run, client, out
        self.analyst = analyst  # runs the pr-feedback-analyst once; None = agent_driver with the credential pool
        self.id = company["id"]
        self.tracker = company.get("tracker") or "jira"
        self.block = card_ready.sdlc_block(cfg, self.id)
        self.conf = settings(self.block, self.tracker)
        self.only = opts.key
        if opts.key and self.tracker == "github":
            ref = gic.parse_ref(opts.key)
            self.only = gic.key_for(ref["number"]) if ref else opts.key
        self.counts = dict.fromkeys(COUNTERS, 0)
        self.limit = False
        self.paths_for = paths_for or self._paths

    def _paths(self, root):
        import jarvis_paths as jp
        return jp.resolve(root, company=self.id)

    def root_of(self, rule):
        return os.path.abspath(os.path.expanduser(self.opts.root or rule["root"]))

    # -- running a command of sdlc_run on one card -------------------------- #

    def call(self, command, key, root, *extra):
        argv = [command, key, "--company", self.id, "--root", root]
        if self.opts.tool:
            argv += ["--tool", self.opts.tool]
        if self.opts.config:
            argv += ["--config", self.opts.config]
        code = self.run(argv + list(extra))
        self.out(f"intake: company={self.id} key={key} command={command} exit={code}")
        if code == EXIT_LIMIT:
            self.limit = True
        return code

    def develop(self, key, root, sdlc_dir, code):
        """A development that just finished goes on to the agent review, as the workflow does."""
        result = sr.load(sdlc_dir) or {}
        if code == 0 and result.get("command") == "run" and result.get("status") == sr.DONE:
            code = self.call("review", key, root)
        return code

    def say(self, key, action, detail=""):
        self.out(f"intake: company={self.id} key={key} action={action}" + (f" {detail}" if detail else "")
                 + (" (dry run)" if self.opts.dry_run else ""))

    def note(self, sdlc_dir, **record):
        if not self.opts.dry_run:
            sr.append_jsonl(sdlc_dir, sr.EVENTS_FILE, dict(record, event="intake"))

    def consume(self, sdlc_dir, state, comments=(), move=None):
        if self.opts.dry_run:
            return
        state["consumed"] += [str(c.get("id")) for c in comments if str(c.get("id")) not in state["consumed"]]
        if move and move not in state["moves"]:
            state["moves"].append(move)
        save_state(sdlc_dir, state)

    def comments(self, key):
        """The comments of the card in the shape the intake reads. On GitHub only the repository's owners, members and
        collaborators count, and the author is the login."""
        if self.tracker != "github":
            return self.client.comments(key)
        return [dict(c, author_id=c.get("author")) for c in self.client.comments(key, trusted_only=True)]

    def refuse(self, key, comment):
        """A person who is not an approver said OK: told once on the card, so that the OK is not waited for in vain."""
        self.counts["ignored"] += 1
        self.say(key, "not-approver", f"comment={comment.get('id')}")
        if self.opts.dry_run:
            return
        try:
            self.client.add_comment(key, card_notify.not_approver(self.company.get("language"), comment.get("author") or "?"))
        except TRACKER_ERRORS as e:
            print(f"sdlc_intake: {key}: {e}", file=sys.stderr)

    # -- the cards that stopped ---------------------------------------------- #

    def stopped(self, key, root, sdlc_dir, result):
        status = result.get("status")
        if status not in (sr.NEEDS_INPUT, sr.AWAITING_APPROVAL, sr.FAILED):
            return
        if os.path.isfile(os.path.join(sdlc_dir, "run.lock")):
            return
        if status == sr.FAILED and result.get("limit"):
            self.say(key, "resume", "after the usage limit")
            if not self.opts.dry_run:
                self.counts["resumed"] += 1
                self.note(sdlc_dir, action="resume", reason="limit")
                self.develop(key, root, sdlc_dir, self.call("resume", key, root))
            return
        state = load_state(sdlc_dir)
        since = jira_client.parse_time(result.get("updated_at"))
        commands = new_commands(self.comments(key), self.conf, state, last_notice(sdlc_dir), since)
        if status == sr.NEEDS_INPUT:
            self.answer(key, root, sdlc_dir, state, commands)
        elif status == sr.FAILED:
            self.failed(key, root, sdlc_dir, state, commands)
        else:
            self.awaiting(key, root, sdlc_dir, state, commands, since)

    def answer(self, key, root, sdlc_dir, state, commands):
        commands = [(c, t) for c, t in commands if t.strip()]
        if not commands:
            return
        text = "\n".join(t.strip() for _, t in commands)
        by = commands[0][0].get("author") or ""
        self.say(key, "answer", f"comments={','.join(str(c.get('id')) for c, _ in commands)}")
        if self.opts.dry_run:
            return
        self.consume(sdlc_dir, state, [c for c, _ in commands])
        self.note(sdlc_dir, action="answer", comments=[c.get("id") for c, _ in commands], by=by)
        self.counts["answered"] += 1
        self.develop(key, root, sdlc_dir, self.call("answer", key, root, "--text=" + text, "--by=" + by))

    def failed(self, key, root, sdlc_dir, state, commands):
        asked = [c for c, t in commands if first_word(t) in RESUME_WORDS]
        self.counts["ignored"] += len(commands) - len(asked)
        self.consume(sdlc_dir, state, [c for c, _ in commands])
        if not asked:
            return
        self.say(key, "resume", f"comment={asked[-1].get('id')}")
        if self.opts.dry_run:
            return
        self.note(sdlc_dir, action="resume", comments=[c.get("id") for c in asked], by=asked[-1].get("author"))
        self.counts["resumed"] += 1
        self.develop(key, root, sdlc_dir, self.call("resume", key, root))

    def awaiting(self, key, root, sdlc_dir, state, commands, since):
        approved = os.path.isfile(os.path.join(sdlc_dir, sr.APPROVAL_FILE))
        action, by, reference, used = None, None, None, None
        for comment, text in commands:
            word = first_word(text)
            if word in REPLAN_WORDS:
                action, used = "replan", comment
            elif word in RESUME_WORDS and approved:
                action, used = "run", comment
            elif word in APPROVE_WORDS and self.conf["approval"] == "comment":
                name = approver_name(self.block, self.conf, comment.get("author_id"))
                if name:
                    action, by, reference, used = "approve", name, f"{self.tracker}-comment:{comment.get('id')}", comment
                else:
                    self.refuse(key, comment)
            else:
                self.counts["ignored"] += 1
        self.consume(sdlc_dir, state, [c for c, _ in commands])
        move = None
        if action is None and self.conf["approval"] == "column":
            issue = self.client.get_issue(key)
            if fold(issue.get("status")) == fold(self.conf["approved_status"]):
                entry = approving_move(self.client.changelog(key), self.conf["approved_status"], since)
                if entry and entry["id"] not in state["moves"]:
                    move = entry["id"]
                    name = approver_name(self.block, self.conf, entry.get("author_id"))
                    if name:
                        action, by, reference = "approve", name, (f"github-board:{entry['id']}" if self.tracker == "github"
                                                                  else f"jira-changelog:{entry['id']}")
                    else:
                        self.consume(sdlc_dir, state, move=move)
                        self.refuse(key, {"id": f"changelog:{move}", "author": entry.get("author")})
        if action is None:
            return
        self.say(key, action, f"by={by}" if by else (f"comment={used.get('id')}" if used else ""))
        if self.opts.dry_run:
            return
        self.consume(sdlc_dir, state, move=move)
        self.note(sdlc_dir, action=action, by=by or (used or {}).get("author"), reference=reference)
        if action == "replan":
            try:
                os.remove(os.path.join(sdlc_dir, sr.APPROVAL_FILE))
            except OSError:
                pass
            # a card planned again was picked before: it does not take the place of a new card (max_per_run)
            self.counts["replanned"] += 1
            self.call("plan", key, root, "--from", "constitution")
            return
        self.counts["approved" if action == "approve" else "resumed"] += 1
        code = 0
        if action == "approve" and not approved:
            code = self.call("approve", key, root, "--approver=" + by, "--reference=" + reference)
        if code == 0:
            self.develop(key, root, sdlc_dir, self.call("run", key, root))

    # -- the new cards -------------------------------------------------------- #

    def pick(self, rule, root, paths):
        if self.tracker == "github":
            return self.pick_github(rule, paths)
        board = jira_client.board_id(rule["board"])
        statuses = jira_client.column_statuses(self.client.board_columns(board), rule["column"])
        who = self.client.resolve_user(rule["assignee"])
        jql = jira_client.column_jql(statuses, who, rule["jql"], self.opts.key)
        for issue in self.client.board_issues(board, jql):
            if self.limit or self.counts["picked"] >= self.conf["max_per_run"]:
                return
            key = issue["key"]
            # the search is trusted only as far as it goes: the three criteria are compared again on what came back
            if issue.get("assignee_id") != who or issue.get("status_id") not in statuses:
                continue
            sdlc_dir = os.path.join(paths.task(key), "sdlc")
            if sr.load(sdlc_dir) is not None or os.path.isfile(os.path.join(sdlc_dir, "run.lock")):
                continue
            self.say(key, "plan", f"board={board} column=\"{rule['column']}\"")
            self.counts["picked"] += 1
            if not self.opts.dry_run:
                self.call("plan", key, root)

    def pick_github(self, rule, paths):
        who = self.client.resolve_user(rule["assignee"])
        number = gic.parse_ref(self.only)["number"] if self.only else None
        for issue in self.client.board_issues(rule["column"], who, number):
            if self.limit or self.counts["picked"] >= self.conf["max_per_run"]:
                return
            key = issue["key"]
            sdlc_dir = os.path.join(paths.task(key), "sdlc")
            if sr.load(sdlc_dir) is not None or os.path.isfile(os.path.join(sdlc_dir, "run.lock")):
                continue
            self.say(key, "plan", f"board={self.client.board_label()} column=\"{rule['column']}\"")
            self.counts["picked"] += 1
            if not self.opts.dry_run:
                self.call("plan", key, self.root_of(rule))

    # -- one execution -------------------------------------------------------- #

    def execute(self):
        seen = set()
        for rule in self.conf["rules"]:
            root = self.root_of(rule)
            plan_dir = self.paths_for(root).plan
            if os.path.normcase(plan_dir) in seen or not os.path.isdir(plan_dir):
                continue
            seen.add(os.path.normcase(plan_dir))
            for name in sorted(os.listdir(plan_dir)):
                sdlc_dir = os.path.join(plan_dir, name, "sdlc")
                try:
                    result = sr.load(sdlc_dir)
                except (OSError, ValueError):
                    continue
                key = (result or {}).get("key") or name
                if result is None or (self.only and fold(key) != fold(self.only)):
                    continue
                if self.limit:
                    return
                self.stopped(key, root, sdlc_dir, result)
        for rule in self.conf["rules"]:
            if self.limit:
                return
            root = self.root_of(rule)
            self.pick(rule, root, self.paths_for(root))
        if self.conf["feedback"] and not self.limit:
            self.feedback()

    # -- the people's review comments of the pull requests the flow opened -- #

    def _analyst(self):
        """The runner of the pr-feedback-analyst: the cheaper model of the tool, with the same credential pool as the
        stages (subscriptions by priority, then the API keys)."""
        import agent_driver
        import agent_pool
        import pr_feedback
        run_cfg = pr_feedback.analyst_cfg(self.cfg)
        first = self.opts.tool or agent_driver.tool_for(self.cfg, pr_feedback.ANALYST_ROLE)
        pool = agent_pool.Pool(self.cfg)
        extra = {"AI_MEMORY_CAPTURE_OWNER": "automation", "AI_MEMORY_AUTO_HANDOFF": "off"}

        def runner(prompt, cwd, dirs):
            return agent_pool.run_with_pool(pool, prompt, first=first, cwd=cwd, cfg=run_cfg, role=pr_feedback.ANALYST_ROLE,
                                            dirs=dirs, extra_env=extra)
        return runner

    def feedback(self):
        """Collects the review comments of the pull requests the flow opened and distills them into lessons, once per
        project. Never a reason to stop the intake: a failure is printed and the next execution tries again."""
        import pr_feedback
        import pr_settings
        block = pr_settings.effective_block(self.cfg, self.id)
        seen = set()
        for rule in self.conf["rules"]:
            root = self.root_of(rule)
            paths = self.paths_for(root)
            if os.path.normcase(paths.plan) in seen:
                continue
            seen.add(os.path.normcase(paths.plan))
            try:
                runner = self.analyst or self._analyst()
                counts = pr_feedback.sweep(paths, self.id, block, root, runner, self.out, self.opts.dry_run)
            except Exception as e:  # noqa: BLE001 - the feedback is a side loop: the cards always come first
                self.out(f"feedback: company={self.id} result=ERROR {e}")
                continue
            self.counts["feedback"] += counts["distilled"]
            if counts["limit"]:
                self.limit = True
                return


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def chosen(cfg, comps, opts):
    """The companies of this execution: the one asked for, or every one with the flow and the intake turned on."""
    import jarvis_company
    if opts.company:
        company = jarvis_company.find(comps, opts.company)
        if not company:
            raise IntakeError(f"company not found in the configuration: {opts.company}")
        return [company]
    out = []
    for company in comps:
        block = card_ready.sdlc_block(cfg, company["id"])
        if block.get("enabled") is True and settings(block)["enabled"]:
            out.append(company)
    return out


def company_board(company):
    """The company's GitHub board, its owner being the owner of github.repo when the board does not name one."""
    github = company.get("github") or {}
    board = gic.parse_board(github.get("project"))
    if board and not board["owner"]:
        repo = gic.parse_repo(github.get("repo"))
        board["owner"] = repo[1].split("/")[0] if repo else ""
    return board


def tracker_client(company, block, conf, opts):
    """The client of the company's cards: Jira, or its GitHub issues (the repository comes from github.repo, else from
    the origin of the repository of the rules)."""
    if (company.get("tracker") or "jira") != "github":
        return jira_client.from_company(company["id"], opts.config)
    roots = [opts.root] if opts.root else [rule["root"] for rule in conf["rules"] if rule["root"]]
    root = os.path.abspath(os.path.expanduser(roots[0])) if roots else None
    return gic.from_company(company["id"], opts.config, root, labels=gic.status_labels(block),
                            statuses=gic.board_statuses(block))


def main(argv=None, run=None, client_for=None, out=print, analyst=None):
    import jarvis_company
    p = argparse.ArgumentParser(prog="sdlc_run.py intake", description="Picks the cards of a company (Jira, or its GitHub "
                                "board) and sets going again the ones that stopped (answers, approvals and retries "
                                "written on the card).")
    p.add_argument("--company", default=None, help="id of the company")
    p.add_argument("--all", action="store_true", help="every company with sdlc.enabled and sdlc.intake.enabled")
    p.add_argument("--root", default=None, help="repository of every rule (default: the root of each rule)")
    p.add_argument("--key", default=None, help="only this card")
    p.add_argument("--dry-run", action="store_true", help="prints what would be done and does nothing")
    p.add_argument("--tool", default=None, help="LLM tool (default: agents.default, else claude)")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    opts = p.parse_args(argv)
    if bool(opts.company) == bool(opts.all):
        print("sdlc_intake: give --company <id> or --all (one of them)", file=sys.stderr)
        return 2
    if opts.all and opts.root:
        print("sdlc_intake: --root goes with --company; with --all each rule has its own root", file=sys.stderr)
        return 2
    if opts.config:
        os.environ[jarvis_company.ENV_CONFIG] = os.path.abspath(opts.config)
    if run is None:
        import sdlc_run
        run = sdlc_run.main
    try:
        _, cfg, comps = jarvis_company.load(opts.config)
        companies = chosen(cfg, comps, opts)
    except (jarvis_company.ConfigError, IntakeError) as e:
        print(f"sdlc_intake: {e}", file=sys.stderr)
        return 2
    total, worst, done = dict.fromkeys(COUNTERS, 0), 0, 0
    for company in companies:
        block = card_ready.sdlc_block(cfg, company["id"])
        tracker = company.get("tracker") or "jira"
        conf = settings(block, tracker)
        if block.get("enabled") is not True or not conf["enabled"]:
            out(f"intake: company={company['id']} result=DISABLED")
            continue
        found = problems(conf, tracker, opts.root, company_board(company))
        if found:
            for problem in found:
                print(f"sdlc_intake: {company['id']}: {problem}", file=sys.stderr)
            worst = max(worst, 2)
            continue
        intake = None
        try:
            client = client_for(company["id"]) if client_for else tracker_client(company, block, conf, opts)
            intake = Intake(company, cfg, opts, run, client, out, analyst=analyst)
            intake.execute()
        except TRACKER_ERRORS as e:
            print(f"sdlc_intake: {company['id']}: {e}", file=sys.stderr)
            worst = max(worst, 2 if e.code == 2 else 3)
        done += 1
        for name in COUNTERS:
            total[name] += intake.counts[name] if intake else 0
        if intake and intake.limit:  # no subscription nor API key left: the next cards would stop the same way
            worst = EXIT_LIMIT
            break
    out(f"result={'OK' if worst == 0 else 'LIMIT' if worst == EXIT_LIMIT else 'ERROR'} companies={done} "
        + " ".join(f"{name}={total[name]}" for name in COUNTERS))
    return worst


if __name__ == "__main__":
    sys.exit(main())
