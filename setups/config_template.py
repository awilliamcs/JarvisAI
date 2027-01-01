#!/usr/bin/env python3
"""
config_template.py - template of the properties of the Jarvis IA configuration file (jarvis.config.json).

Single source of the properties the setup and the skills know. The setup uses this template to:
  - create the usage file on the first installation, when there is no other file to copy from
    (setups/jarvis.config.example.json is this template written to disk);
  - complete the file of a previous installation: every template property that is missing is added,
    at any level and in each company of `companies`, without changing any value that already exists.

Value convention:
  null  = not filled in. The code uses its default and the setup asks, exactly as if the property
          did not exist (so adding a property never changes the behaviour).
  ""    = filled in as empty (the user's decision: "none", e.g. no projects root).
  {}    = free-form block (e.g. jev.thresholds, per decision): it is not completed nor checked inside.

When you create a new property in the code, add it here with null and rewrite the example:
  python setups/config_template.py --write-example
"""

import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE_PATH = os.path.join(HERE, "jarvis.config.example.json")

# rtk.exclude: the rtk_bridge default (commands that never go through RTK). A list instead of null because the
# setup shows the list; the effect is the same as when it is absent.
RTK_DEFAULT_EXCLUDE = ["git diff", "git show"]

JEV = {
    "enabled": None,      # null/false = off (the text goes to an external API: turning it on is an explicit decision)
    "api_key": None,      # filled in when store_key = true
    "store_key": None,    # false: the key stays only in the TYPESAFE_API_KEY[_<ID>] variable; null = the setup asks
    "model": None,        # null = jev-latest
    "shadow": None,       # null = false (shadow mode off)
    "base_url": None,     # null = https://api.typesafe.ai (or TYPESAFE_BASE_URL)
    "timeout_s": None,    # null = 10
    "thresholds": {},     # thresholds per decision (free form): {"<decisão>": {"act": 0.9, "hint": 0.7}}
}

# One LLM provider the jarvis-sdlc orchestrator can run headless (agent_driver.py, agent_pool.py). Everything null = the
# driver's default. At most ONE subscription and ONE API key per provider: accounts of the same provider are never
# switched - the subscriptions of the providers are used by priority (agents.order), then their API keys.
AGENT_TOOL = {
    "driver": None,       # tool that runs the provider: claude | codex | copilot | antigravity; null = the provider's id
    "command": None,      # executable (string or list of arguments); null = the driver's default (e.g. claude)
    "args": None,         # list of extra arguments (permission mode, allowed tools...); null = the driver's default
    "subscription": None,  # token of the subscription (e.g. `claude setup-token`); null = none (or JARVIS_AGENT_<ID>_SUBSCRIPTION)
    "api_key": None,      # API key: used only when no subscription of any provider is left; null = none (or JARVIS_AGENT_<ID>_API_KEY)
    "credential_env": None,  # variable the tool reads its subscription token from; null = the driver's default
    "api_key_env": None,  # variable the tool reads its API key from; null = the driver's default
    "env": None,          # variables that are not secrets, e.g. {"ANTHROPIC_BASE_URL": "..."}; null = none
    "timeout_s": None,    # limit of one stage in seconds; null = 3600
    "models": {},         # model per role (free form): {"default": "...", "review": "...", "pr-feedback": "..."};
                          # pr-feedback (the review comments sweep of the intake) defaults to haiku on Claude Code
}
# Providers that run through the tool of another one: Gemini through the Antigravity CLI (its GEMINI_API_KEY), DeepSeek
# through Claude Code pointed at DeepSeek's Anthropic-compatible API (API key only: DeepSeek has no subscription).
AGENT_GEMINI = dict(AGENT_TOOL, driver="antigravity")
AGENT_DEEPSEEK = dict(AGENT_TOOL, driver="claude", api_key_env="ANTHROPIC_AUTH_TOKEN",
                      env={"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic"})

# jarvis-sdlc of one company (unattended flow after the human OK). Everything null = the flow is off for the company.
SDLC = {
    "enabled": None,      # null/false = off; turning it on is an explicit decision
    "approvers": None,    # list of names (or Slack / Jira ids) whose OK approves the card; null/[] = nobody can approve
    "attempts": None,     # attempts of one stage until its gate is green; null = 3
    "run_decisions": None,  # after the approval: "autonomous" = a decision the development needs is taken by the agent
                            # (the recommended option), recorded and shown in the pull request and on the card - no
                            # stop; "ask" = it stops the card and asks a person; null = "autonomous"
    "plan": {
        "max_questions": None,  # independent questions one stop of the planning asks at once (1-4); null = 4
    },
    "artifacts_repo": None,  # git repository that carries the artifacts between runners; null = local artifacts only
    "branch": None,       # branch of a card, with {key}; null = feature/{key}
    "worktree": {         # one worktree per card: several cards on one machine, the main checkout never switched
        "enabled": None,  # true = the plan, the run and the review work in <dir>/<KEY>; false = the repository is put on
                          # the branch; null = the company's worktree.enabled (on by default), off on a CI runner
        "dir": None,      # folder of the worktrees, outside the repository; relative = from its parent;
                          # null = the company's worktree.dir, else <repo>-worktrees
    },
    "pr": {
        "enabled": None,  # null/true = opens the pull request after the Delivery; false = stops at the push
        "base": None,     # target branch; null = the remote's default branch
        "draft": None,    # true = opens as a draft; null = false
        "token": None,    # token of the forge; null = JARVIS_GITHUB_TOKEN_<ID> (GITHUB_TOKEN / GH_TOKEN only on a CI runner)
    },                    # the company's `pr` block (account, owners...) wins over this one
    "slack": {            # start and end message of every execution of a card; off or not configured = the stops that
                          # need a person are told in a comment on the card instead
        "enabled": None,  # null/true = used when a channel and a token (or a webhook) are configured; false = off
        "channel": None,  # channel id or name
        "token": None,    # bot token (chat:write); null = JARVIS_SLACK_TOKEN_<ID>
        "webhook": None,  # incoming webhook, instead of the token (no thread); null = JARVIS_SLACK_WEBHOOK_<ID>
    },
    "review": {
        "max_rounds": None,  # rounds of agent review on the PR; null = 3
        "blocking": None,    # levels that send the PR back to the fix; null = ["High"]
        "independent_tool": None,  # true = the review runs on a provider that wrote no code of the card; null = any provider
    },
    "intake": {           # picks the cards in Jira (or on the GitHub board of a company with tracker = github) and reads
                          # the answers written on them (sdlc_run.py intake); run it on
                          # a schedule: setups/windows/schedule-intake.ps1, or the jarvis-sdlc-intake workflow
        "enabled": None,      # null/false = off: a card only starts by a command (Slack, the workflow, the terminal)
        "max_per_run": None,  # new cards picked in one execution; null = 1
        "prefix": None,       # how a comment addressed to the flow starts; null = @jarvis (on GitHub, /jarvis)
        "approval": None,     # "comment" = an approver comments `@jarvis ok`; "column" = an approver moves the card to
                              # jira_status.approved (github_status.approved, on GitHub); null = comment
        "responders": None,   # Atlassian account ids (GitHub logins) allowed to answer on the card; null/[] = anybody
                              # who can comment (on GitHub, only the owners, members and collaborators of the repository)
        "approvers": None,    # {"<Atlassian account id | GitHub login>": "<name as in approvers>"}: who approves is
                              # checked by the account, never by the display name (jira_client.py user <e-mail> prints the id)
        "feedback": None,     # false = off; null/true = each execution also collects the review comments of the pull
                              # requests the flow opened and distills them into lessons (pr_feedback.py), on the
                              # cheaper model: agents.tools.<id>.models["pr-feedback"], else haiku on Claude Code
        "rules": [            # a card is picked only when it meets the three criteria of one rule, never fewer
            # {"board": "<URL of the board>", "assignee": "<e-mail | account id | me>", "column": "<column of the board>",
            #  "jql": "<extra filter, optional>", "root": "<local folder of the repository of these cards>"}
            # GitHub: {"assignee": "<login | me>", "column": "<column of the company's board>", "root": "..."} - the
            # board is github.project, and only the issues of the company's repository are picked
        ],
    },
    "jira_status": {      # names of the statuses of the company's board (exactly as in Jira); null = no transition
        "picked": None,       # where a card goes when its planning starts (leaves the column the intake picks from)
        "approved": None,
        "in_progress": None,
        "in_review": None,
        "blocked": None,
        "done": None,
    },
    "github_status": {    # tracker = github with a board (github.project): column of each status (exactly as on the
        "picked": None,       # board); null = no move. With a board the labels below are not used
        "approved": None,     # set here, the run also requires the issue in this column
        "in_progress": None,
        "in_review": None,
        "blocked": None,
        "done": None,         # done always closes the issue
    },
    "github_labels": {    # tracker = github without a board: label of each status on the issue (the previous one is removed on each change)
        "picked": None,       # null = no label (the intake reads boards: a company without one has no intake)
        "approved": None,     # null = jarvis:approved; false = no label. Set here, the run also requires it on the issue
        "in_progress": None,  # null = jarvis:in-progress
        "in_review": None,    # null = jarvis:in-review
        "blocked": None,      # null = jarvis:blocked
        "done": None,         # null = no label; done always closes the issue
    },
}

COMPANY = {
    "id": None,
    "name": None,
    "group": None,        # subfolder inside the artifacts dir (optional)
    "language": None,     # null = the root `language`; without it, en (English)
    "artifacts": {
        "dir": None,            # null = the root artifacts.dir; null = the setup asks
        "projects_root": None,  # root of the company's repositories (suggests the company and the group)
    },
    "tracker": None,      # where the cards come from: jira | github (GitHub Issues); null = jira
    "github": {           # tracker = github: the repository of the issues (documents/github-issues.md)
        "repo": None,         # owner/name; null = the origin remote of the project's repository
        "api_url": None,      # GitHub Enterprise Server: https://<host>/api/v3; null = from the host of repo / origin
        "project": {          # GitHub Projects board of the cards; null number = no board (the statuses are labels)
            "owner": None,        # organization or user of the board; null = owner of repo
            "number": None,       # https://github.com/orgs/<owner>/projects/<number>
            "status_field": None, # single-select field of the columns; null = Status
        },
        "token": None,        # filled in when store_token = true (fine-grained token with Issues of the repository)
        "store_token": None,  # false: the token stays only in the JARVIS_GITHUB_TOKEN_<ID> variable; null = the setup asks
    },
    "jira": {
        "enabled": None,      # null = on (only false turns it off)
        "base_url": None,
        "email": None,
        "token": None,        # filled in when store_token = true
        "store_token": None,  # false: the token stays only in the JIRA_API_TOKEN_<ID> variable; null = the setup asks
        # Compatibility with the Atlassian APIs (atlassian_compat.py; documents/jira-api.md). null = "auto": detected -
        # a *.atlassian.net site is Cloud without a network call; any other host is asked (serverInfo) and cached.
        "deployment": None,           # auto | cloud | server (Jira / Confluence Server or Data Center)
        "jira_api": None,             # auto | 3 (Cloud: ADF texts) | 2 (Server / Data Center: wiki markup)
        "confluence_api": None,       # auto | v2 (Cloud) | v1 (Server / Data Center, or a Cloud site without v2)
        "confluence_base_url": None,  # Confluence on another host or context path; null = derived from base_url
        "auth": None,                 # auto | basic (e-mail or user + API token/password) | bearer (personal access token)
    },
    "jev": JEV,
    # Extra agent of the company run at the end of a jarvis-dev stage (full and compact flows): path of an agent file
    # (.md) - absolute, relative to the folder of this file or starting with ~. null = no agent in that stage.
    # Only these three stages; the agent runs after the stage's exit gate and its run goes to the statistics.
    "custom_agents": {
        "execute": None,      # after the Verifier PASS (compact flow: after the gate of the last task)
        "validation": None,   # after validate_validation is green, before the push
        "delivery": None,     # after validate_resume is green (Entrega)
        # The company's pull request rules (not a check of a stage): its frontmatter gives the branch name and the targets
        # (one pull request per target branch, with its labels, reviewers, draft and title) and its body the rules of the
        # text. It wins over `pr`, `sdlc.pr`, `worktree.branch` and `sdlc.branch` (pr_agent.py); it never wins over the
        # rules of Jarvis (never merge, never main/master). Model: setups/pull-request-agent.example.md
        "pull_request": None,
    },
    # Guardrails agent of the company: path of ONE agent file (.md), same path rules. Its body is the company's rules:
    # they apply to every stage of jarvis-dev (full and compact) and of jarvis-sdlc, and a read-only check runs after
    # each stage's exit gate (PASS / WARN / FAIL; FAIL becomes a question to a person, never a gate). null = none.
    "guardrails": None,
    # Acceptance tests of the company, run after the Validation: everything about them (environments, projects, accounts,
    # data and recipes, in lists) lives in ONE file of the company, and this block only points to it. Same path rules.
    "tests": {
        "enabled": None,      # null = on when there is a file (only false turns it off)
        "file": None,         # the company's tests file (model: setups/tests.example.json); null = no acceptance tests
    },
    # ai-memory server of the company (long-term memory shared by its features and tools; off by default): local - one
    # Docker container per company (scripts/memory_server.py) - or remote. Everything lives in ONE file of the company,
    # and this block only points to it. Same path rules.
    "memory": {
        "enabled": None,      # null/false = off; only true turns it on (it sends the project's decisions to a server)
        "file": None,         # the company's memory file (model: setups/memory.example.json)
    },
    # One worktree per feature (jarvis-dev) and per card (jarvis-sdlc, when sdlc.worktree.enabled is null): sessions and
    # tasks running at the same time never share a working tree; each working folder also has a lock (worktree.py).
    "worktree": {
        "enabled": None,      # null/true = on; false = the feature runs in the repository itself (the lock still applies)
        "dir": None,          # folder of the worktrees, outside the repository; relative = from its parent; null = <repo>-worktrees
        "branch": None,       # branch of a feature, with {key}; null = feature/{key}
        "copy": None,         # files git does not carry that a new worktree needs (globs: [".env.local"]); never overwritten
        "setup": None,        # command that prepares a new worktree ("npm ci"), or {"<repository>": "<command>", "*": "..."}
    },
    # The pull request opened at the end of jarvis-dev (full and compact flows) and of jarvis-sdlc (pr_settings.py). The
    # company's pull request agent (custom_agents.pull_request) wins over this block, and this block over sdlc.pr. Jarvis
    # never merges, approves nor turns on auto-merge, and never commits, merges or pushes into main/master (git_guard.py).
    "pr": {
        "enabled": None,      # null/true = opens the pull request after the push; false = stops at the push
        "base": None,         # target branch; null = the remote's default branch
        "draft": None,        # true = always a draft; null = a draft only while the CI is not green
        "account": None,      # GitHub login the token must belong to (another one stops the flow: WRONG_ACCOUNT); null = the
                              # token only has to be able to push to the repository
        "owners": None,       # owners (organizations/users) of the company's repositories: a remote of another owner stops
                              # the push and the pull request; null = not checked
        "token": None,        # the company's token, in plain text; null = the company's github.token, else the
                              # JARVIS_GITHUB_TOKEN_<ID> variable (GITHUB_TOKEN / GH_TOKEN only on a CI runner; never the
                              # GitHub CLI's login)
    },
    # The CI of the published commit, read from the forge (GitHub) after the push, before a person reviews the pull request.
    "ci": {
        "enabled": None,      # null/true = on; false = the CI is not read and the pull request is not opened as a draft
        "timeout_s": None,    # how long to wait for the checks to finish; null = 1800
        "interval_s": None,   # between two reads; null = 30
        "appear_s": None,     # how long to wait for the first check to show up; null = 180
        "required": None,     # true = a commit with no CI stops the card (ci-none); null = false
        "max_rounds": None,   # fix rounds of a red CI in jarvis-sdlc before a person decides; null = 2
        "ignore": None,       # names of checks to leave out, with * ("codecov/*"); null = none
        "merged_build": None,  # true = before the push, the Build also runs on the merge with the base; null = false
    },
    "sdlc": SDLC,
}

ROOT = {
    "install": {
        "enabled": None,      # false = does not install (use as a plugin)
        "target": None,       # claude | copilot | codex | antigravity | all
        "scope": None,        # user | project
        "project_dir": None,  # user scope: installation folder (the usage file lives in it)
        "mode": None,         # null = links
        "codex_hooks": None,  # codex target: all | stats (no RTK hook) | none; null = all
        "antigravity_hooks": None,  # antigravity target: stats | none; null = stats
    },
    "artifacts": {
        "enabled": None,
        "dir": None,            # default artifacts directory (companies without a dir of their own)
        "projects_root": None,  # projects root: groups the artifacts by company; "" = no grouping
    },
    "stats": {
        "dir": None,          # single directory of the statistics and the dashboard; "" = <artefatos>/.stats
    },
    "language": None,         # default language of the artifacts; null = en (English)
    "docs": {                 # jarvis-docs (system documentation, as-is/to-be); written in `language`
        "dir": None,          # documentation directory; null/"" = <folder of this file>/docs
        "repo_copy": {        # extra copy of the published documents into the documented repository
            "enabled": None,  # null = false (the documentation stays only outside the repository)
            "path": None,     # null = docs (relative to the repository root)
        },
    },
    "rtk": {
        "enabled": None,      # null = the setup asks (off until then)
        "exclude": RTK_DEFAULT_EXCLUDE,
        # permission modes of the Claude Code session in which the hook does NOT rewrite the command: the auto mode
        # refuses to review an input changed by a hook (each rewritten command would be blocked). null = ["auto"]
        "skip_permission_modes": None,
    },
    "jev": JEV,               # block of the /jarvis router (it runs before a company exists)
    "agents": {               # LLM providers of jarvis-sdlc (the interactive skills do not read this block)
        "default": None,      # provider used first; null = the first of `order`, else claude
        "order": None,        # priority of the providers, e.g. ["claude", "codex", "gemini", "deepseek"]: their
                              # subscriptions in this order, then their API keys in this order; null = only the default
        "cooldown_s": None,   # seconds a credential stays aside in a run after reaching its limit; null = 3600
        "roles": {},          # provider per stage (the session belongs to the card, not to the provider): {"execute": "codex",
                              # "review": "gemini"}; a stage not listed uses `default`. The model per stage is in tools.<id>.models
        "tools": {
            "claude": AGENT_TOOL,
            "codex": AGENT_TOOL,
            "copilot": AGENT_TOOL,
            "antigravity": AGENT_TOOL,
            "gemini": AGENT_GEMINI,
            "deepseek": AGENT_DEEPSEEK,
        },
    },
    "dashboard": {            # central dashboard (optional): with a url, the runs report to it instead of the local one
        "url": None,
        "public_url": None,   # address people open it at, when it differs from `url` (a local dashboard behind a
                              # tunnel); used only in the links of the messages; null = the same as url
        "token": None,
    },
    "companies": [],          # each company follows the COMPANY template
}


def template():
    """Copy of the root template (the content of jarvis.config.example.json)."""
    return copy.deepcopy(ROOT)


def _merge(target, model, prefix, added, unknown):
    for key, value in model.items():
        if key not in target:
            target[key] = copy.deepcopy(value)
            added.append(prefix + key)
        elif isinstance(value, dict) and value and isinstance(target[key], dict):
            _merge(target[key], value, f"{prefix}{key}.", added, unknown)
    for key in target:
        if key not in model:
            unknown.append(prefix + key)


def upgrade(cfg):
    """Completes `cfg` (in place) with the template properties that are missing; never changes an existing value.

    Returns (added, unknown): lists of paths such as "rtk.exclude" or "companies[acme].jev.model".
    The unknown ones stay in the file; they are only listed.
    """
    added, unknown = [], []
    if not isinstance(cfg, dict):
        return added, unknown
    _merge(cfg, ROOT, "", added, unknown)
    companies = cfg.get("companies")
    if isinstance(companies, list):
        for i, company in enumerate(companies):
            if isinstance(company, dict):
                _merge(company, COMPANY, f"companies[{company.get('id') or i}].", added, unknown)
    return added, unknown


def write_example(path=EXAMPLE_PATH):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(template(), f, ensure_ascii=False, indent=2)
        f.write("\n")
    return path


if __name__ == "__main__":
    if sys.argv[1:] == ["--write-example"]:
        print(write_example())
    else:
        print(__doc__)
