# Setting up jarvis-sdlc: Jira + Slack + GitHub

<p align="center"><a href="../README.md">← README</a> · <a href="sdlc.md">How jarvis-sdlc works</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <b>English</b> · <a href="pt-BR/sdlc-setup.md">Português</a></p>

**In the Wiki.** Who may approve, answer and command a card, and what each credential can reach: [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security); the rules behind each setting: [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide).

This guide takes one company from nothing to its first card running through `jarvis-sdlc`. What the flow is and how
it behaves is in [sdlc.md](sdlc.md); this file is only the setup, in the order that lets you test each piece before
adding the next.

Do the whole setup **once per company**. Nothing here is shared between companies: each has its own Jira account, its
own Slack app, its own repositories and its own secrets.

**Not every piece is required.** The smallest setup that works is Jira, the flow turned on and a machine with the LLM
tool (steps 1 and 4): the cards are picked from the board by the intake (step 9) and people answer in the comments of
the card. Slack (steps 3 and 7), a runner (steps 2, 5 and 6) and the central dashboard (step 8) are added when the
team wants them.

| You want | Steps |
| --- | --- |
| Cards picked from Jira and developed on one machine, conversation on the card | 1, 4, 9 |
| The same, with the start and end of every execution in a Slack channel | + 3 |
| People driving the flow from the Slack thread | + 7 (the bridge needs an HTTPS address) |
| The flow on runners instead of one machine | + 2, 5, 6 |

**Contents**

<!-- toc -->

- [What talks to what](#what-talks-to-what)
- [What you need before starting](#what-you-need-before-starting)
- [Step 1 - Jira](#step-1---jira)
- [Step 2 - Artifacts repository](#step-2---artifacts-repository)
- [Step 3 - Slack app](#step-3---slack-app)
- [Step 4 - Turn the flow on and try it on your machine](#step-4---turn-the-flow-on-and-try-it-on-your-machine)
- [Step 5 - GitHub: tokens, workflows, variables and secrets](#step-5---github-tokens-workflows-variables-and-secrets)
- [Step 6 - First run on the runner, by hand](#step-6---first-run-on-the-runner-by-hand)
- [Step 7 - Slack bridge](#step-7---slack-bridge)
- [Step 8 - Central dashboard (optional)](#step-8---central-dashboard-optional)
- [Step 9 - Intake: cards picked from the board](#step-9---intake-cards-picked-from-the-board)
- [The first card, end to end](#the-first-card-end-to-end)
- [Where each credential goes](#where-each-credential-goes)
- [Troubleshooting](#troubleshooting)
- [Security checklist](#security-checklist)

<!-- /toc -->

<!-- steps -->

<p align="center"><sub>
<a href="#step-1---jira"><b>1</b> Jira</a> →
<a href="#step-2---artifacts-repository"><b>2</b> Artifacts repository</a> →
<a href="#step-3---slack-app"><b>3</b> Slack app</a> →
<a href="#step-4---turn-the-flow-on-and-try-it-on-your-machine"><b>4</b> Turn the flow on</a> →
<a href="#step-5---github-tokens-workflows-variables-and-secrets"><b>5</b> GitHub</a> →
<a href="#step-6---first-run-on-the-runner-by-hand"><b>6</b> First run on the runner</a> →
<a href="#step-7---slack-bridge"><b>7</b> Slack bridge</a> →
<a href="#step-8---central-dashboard-optional"><b>8</b> Central dashboard</a> →
<a href="#step-9---intake-cards-picked-from-the-board"><b>9</b> Intake</a>
</sub></p>

<!-- /steps -->

## What talks to what

<p align="center">
  <img src="assets/sdlc-integrations.png" alt="jarvis-sdlc: what talks to what" width="880">
  <br><sub><em>jarvis-sdlc: what talks to what</em></sub>
</p>

| Piece | What it is for | Where it runs |
| --- | --- | --- |
| Jira | Source of the card; receives comments and status changes | Jira Cloud of the company |
| Intake | Picks the cards of the board (board, assignee and column) and reads the answers written on them | The machine that runs Jarvis, on a schedule, or a runner |
| Slack app | Optional: the thread where people plan and approve; start and end message of every execution | Workspace of the company |
| Slack bridge | Optional: turns mentions to the bot into requests to the workflow; checks who approved | A small server you host (HTTPS) |
| Code repository | Where the workflows run, the branch is pushed and the pull request is opened | GitHub |
| Artifacts repository | Carries spec, plan, tasks and the state of each card from one job to the next | GitHub (private) |
| LLM tool | Runs each stage | Installed by the workflow on the runner |
| Central dashboard | Optional: one page with every card | A small server you host |

<p align="right"><a href="#top">↑ top</a></p>

## What you need before starting

| # | Item | Who usually provides it |
| --- | --- | --- |
| 1 | A Jira **service account** of the company (e-mail + API token) that can read the project, comment and move cards | Jira admin |
| 2 | The exact names of five statuses of the board: approved, in progress, in review, blocked, done | Whoever owns the board |
| 3 | Optional: a Slack app in the company's workspace, and the channel where the cards will be discussed | Slack admin |
| 4 | The people who may approve a card: name of each, plus the Slack user id (bridge) or the Atlassian account id (intake) | Tech lead |
| 5 | The code repository, with permission to add workflows, variables and secrets | Repository admin |
| 6 | An empty **private** repository for the artifacts | Repository admin |
| 7 | A GitHub token (GitHub App or fine-grained) for the pull request and the artifacts repository | Repository admin |
| 8 | Credentials of the LLM providers, by priority: at most one subscription and one API key per provider (Claude, Codex, Gemini, DeepSeek...) | Whoever manages the accounts |
| 9 | Only with the Slack bridge or a shared dashboard: a host with HTTPS (or a tunnel to the machine) | Infrastructure |
| 10 | The Jarvis IA repository reachable by the runner | Repository admin |

<p align="right"><a href="#top">↑ top</a></p>

## Step 1 - Jira

**Cards in GitHub Issues?** Skip this step. Configure the company with `"tracker": "github"` and its `github` block
(`python setups/setup.py --company acme --tracker github --github-repo owner/name`); the token is the GitHub token of
step 5, which then also needs **Issues** read/write on the repository of the issues. With a GitHub Projects board
(`--github-project <URL of the board>`), the statuses are its columns (`sdlc.github_status` instead of
`sdlc.jira_status`) and the token also needs the **Projects** permission of the board's owner; without a board they
become labels (`sdlc.github_labels`). Details: [github-issues.md](github-issues.md).

1. Create the API token of the service account at <https://id.atlassian.com/manage-profile/security/api-tokens>,
   signed in **as the service account**.
2. Make sure the board has the five statuses and that the workflow of the project allows the transitions the flow
   makes: approved → in progress → in review → done, and any of them → blocked.
3. Fill in the company in the usage file (`jarvis.config.json`):

```json
{
  "id": "acme",
  "jira": { "enabled": true, "base_url": "https://acme.atlassian.net", "email": "jarvis-bot@acme.com", "token": "", "store_token": false },
  "sdlc": {
    "jira_status": { "approved": "Approved", "in_progress": "In Progress", "in_review": "In Review", "blocked": "Blocked", "done": "Done" }
  }
}
```

4. Put the token in the variable `JIRA_API_TOKEN_ACME` (company id in upper case) and test:

```bash
python scripts/jira_client.py --company acme get ABC-123          # reads the card
python scripts/jira_client.py --company acme transitions ABC-123  # the transitions available from where it is
```

A status name that matches no available transition is recorded in the card's events (`jira_error`) and the flow goes
on without moving the card; a `jira_status` left `null` means "do not move the card at that point".

**What a card needs** to go through the flow: a description with acceptance criteria (a section called "Acceptance
criteria" / "Critérios de aceite", a Given/When/Then, or a checklist) and, at the moment the development starts, the
status configured as `approved`.

<p align="right"><a href="#top">↑ top</a></p>

## Step 2 - Artifacts repository

Create an empty private repository (for example `acme-org/acme-jarvis-artifacts`) and set it in the company:

```json
"sdlc": { "artifacts_repo": "https://github.com/acme-org/acme-jarvis-artifacts.git" }
```

Each job clones it at the start and pushes at the end. Without it a card planned in one job cannot be developed in the
next, because runners keep nothing. The specifications of the company are in this repository: keep it private and give write
access only to the token of step 5.

<p align="right"><a href="#top">↑ top</a></p>

## Step 3 - Slack app

Optional. Without Slack, each stop of a card that needs a person is written as a comment on the card, and people
answer there (step 9); skip to step 4.

1. Create an app at <https://api.slack.com/apps> ("From scratch") in the company's workspace.
2. **OAuth & Permissions** → bot token scopes: `chat:write` and `app_mentions:read`. Install the app and copy the bot
   token (`xoxb-...`).
3. **Basic Information** → copy the **Signing Secret** (used by the bridge in step 7).
4. Invite the bot to the channel (`/invite @jarvis`) and copy the **channel id** (channel details → bottom of the
   window; it starts with `C`).
5. Configure and test:

```json
"sdlc": { "slack": { "enabled": null, "channel": "C0123456789", "token": null, "webhook": null } }
```

```bash
export JARVIS_SLACK_TOKEN_ACME=xoxb-...
python scripts/slack_notify.py check --company acme
```

With Slack configured, every execution of a card posts a start and an end message. `"enabled": false` turns it off
without removing the configuration (`check` then answers `result=DISABLED`); off or not configured, the stops go to
comments on the card instead. An incoming webhook (`sdlc.slack.webhook`) also works, but it cannot reply in a thread -
each message becomes a new one in the channel - and the bridge needs the bot token anyway.

<p align="right"><a href="#top">↑ top</a></p>

## Step 4 - Turn the flow on and try it on your machine

Complete the `sdlc` block:

```json
"sdlc": {
  "enabled": true,
  "approvers": ["Maria Silva", "John Doe"],
  "attempts": 3,
  "run_decisions": null,
  "plan": { "max_questions": null },
  "artifacts_repo": "https://github.com/acme-org/acme-jarvis-artifacts.git",
  "branch": "feature/{key}",
  "worktree": { "enabled": null, "dir": null },
  "pr": { "enabled": true, "base": "main", "draft": false, "token": null },
  "slack": { "enabled": null, "channel": "C0123456789", "token": null, "webhook": null },
  "review": { "max_rounds": 3, "blocking": ["High"], "independent_tool": null },
  "jira_status": { "picked": null, "approved": "Approved", "in_progress": "In Progress", "in_review": "In Review", "blocked": "Blocked", "done": "Done" }
}
```

`approvers` holds the names exactly as they will be written in the approval. An empty list approves nobody.
`run_decisions` (`null` = `autonomous`) says who decides what the development needs after the OK: the run itself,
following the recommended answer and recording each decision in the pull request and on the card, or (`ask`) a person,
on a stop of the card. `plan.max_questions` (`null` = 4) is how many questions one stop of the planning may carry.
`worktree.enabled: true` runs each card in a worktree of its own, for several cards on one machine (self-hosted runner
or your own), and `review.independent_tool: true` keeps the review off the providers that wrote the code - both explained in
[sdlc.md](sdlc.md#llm-tools-and-providers).

Then, inside a clone of the code repository, with the LLM tool installed and signed in on your machine:

```bash
# planning only: the orchestrator sends nothing to Slack, does not move or comment on the card and does not use the artifacts repository
python <jarvis>/scripts/sdlc_run.py plan ABC-123 --company acme --root . --offline
python <jarvis>/scripts/sdlc_run.py status ABC-123 --company acme --root . --json
```

The first stage still reads the card from Jira, so keep `JIRA_API_TOKEN_ACME` set. The planning ends in
`AWAITING_APPROVAL` or in `NEEDS_INPUT` with a question; answer with `sdlc_run.py answer ... --text "..."`. This run
spends tokens of the LLM tool - use a small card.

<p align="right"><a href="#top">↑ top</a></p>

## Step 5 - GitHub: tokens, workflows, variables and secrets

**Tokens.** Create them from a service account or a GitHub App of the company, never a personal account.

| Token | Permissions | Used as |
| --- | --- | --- |
| Pull request and artifacts | Fine-grained or GitHub App: **Contents** and **Pull requests** read/write on the code repository; **Contents** read/write on the artifacts repository; with cards in GitHub Issues, also **Issues** read/write on the repository of the issues | secret `JARVIS_PR_TOKEN` |
| Dispatch (for the bridge) | Fine-grained: **Contents** read/write on the code repository only | `GITHUB_DISPATCH_TOKEN` of the bridge |
| Jarvis IA (only if its repository is private) | **Contents** read on the Jarvis IA repository | secret `JARVIS_REPO_TOKEN` |

**Workflows.** From a clone of Jarvis IA:

```bash
python setups/github/install.py --repo <path of the code repository> --dry-run   # shows what would be written
python setups/github/install.py --repo <path of the code repository>
```

Commit the five files it writes under `.github/workflows/` to the default branch of the code repository. The
scheduled one that picks cards (`jarvis-sdlc-intake`) stays off until the variable `JARVIS_INTAKE` is `true` (step 9).

**Repository variables** (Settings → Secrets and variables → Actions → Variables):

| Variable | Value |
| --- | --- |
| `JARVIS_COMPANY` | `acme` |
| `JARVIS_REPO` | `owner/name` of the Jarvis IA repository |
| `JARVIS_CONFIG_JSON` | The usage file as text, **without any secret**: keep `token`, `api_key`, `subscription` as `null`. `agents.order` gives the priority of the providers ([sdlc.md](sdlc.md#llm-tools-and-providers)) |
| `JARVIS_TOOL` | Optional: provider placed first in the order (default: `agents.default`, else the first of `agents.order`, else `claude`) |
| `JARVIS_REF`, `JARVIS_RUNNER`, `JARVIS_TOOL_INSTALL`, `JARVIS_BRANCH_PREFIX`, `JARVIS_CLOSE_ON_MERGE` | Optional - see [setups/github/README.md](../setups/github/README.md) |

`JARVIS_CONFIG_JSON` needs, for the company: `jira.base_url`, `jira.email`, and the `sdlc` block of step 4. The
`artifacts.dir` values are replaced by a directory of the runner. A company whose cards are GitHub issues needs
`tracker` instead of the `jira` values and, when the issues are not in the repository of the workflow, `github.repo`.

The workflows have `issues: write`, so without `JARVIS_PR_TOKEN` the job's own token can label, comment and close an
issue of the same repository; an issue in another repository needs `JARVIS_PR_TOKEN` with Issues on it.

**Repository secrets:**

| Secret | Value |
| --- | --- |
| `JARVIS_JIRA_TOKEN` | API token of the Jira service account (step 1); not needed when the cards are GitHub issues |
| `JARVIS_SLACK_TOKEN` | Bot token of the Slack app (step 3); not needed without Slack |
| `JARVIS_PR_TOKEN` | Token of the pull request, of its CI (checks and commit statuses read) and of the artifacts repository |
| `JARVIS_AGENT_KEYS` | Credentials of the LLM providers, a JSON object: `{"claude": {"subscription": "...", "api_key": "..."}, "codex": {"api_key": "..."}, "deepseek": {"api_key": "..."}}`. One subscription and one API key per provider at most; the API keys are used only when every subscription is at its limit |
| `JARVIS_REPO_TOKEN` | Only when the Jarvis IA repository is private |
| `JARVIS_DASHBOARD_TOKEN` | Only with the central dashboard (step 8) |
| `JARVIS_TEST_SECRETS` | Only with acceptance tests: a JSON object `{"<NAME>": "<value>"}` with the secrets the company's tests file names. The tests file itself travels in the artifacts repository (a relative `tests.file` is looked up there on the runner) |
| `JARVIS_MEMORY_TOKEN` | Only with ai-memory in remote mode ([memory.md](memory.md)): the token of the company's server |

For Claude Code, the subscription token is created with `claude setup-token`, signed in as the company's account. For
Copilot it is a fine-grained personal access token with the "Copilot Requests" permission. Codex (ChatGPT), Gemini and
DeepSeek run on a runner only with an API key: the subscriptions of Codex and Gemini are a login stored on the machine,
and DeepSeek has none. For unattended runs the providers recommend API keys or service accounts - check the terms of
each subscription before using it on a runner. Details per tool: [setups/github/README.md](../setups/github/README.md).

**Branch protection.** Protect the default branch (pull request required, at least one human review). The flow
never merges and never writes into `main`/`master`, and this makes sure nobody else's automation does either. Set
`pr.owners` and `pr.account` of the company, so that a token or a remote of another account stops the card.

<p align="right"><a href="#top">↑ top</a></p>

## Step 6 - First run on the runner, by hand

In the code repository: Actions → **jarvis-sdlc** → Run workflow → command `plan`, key `ABC-123`.

Expect, in order: a start message in the Slack channel; the job running the stages; an end message in the same
thread ("planning finished, waiting for the OK of an approver", or the question); a commit in the artifacts
repository; a green job. Without Slack, the end is a comment on the card that starts with `[jarvis-sdlc]`. A job that
ends red means a failed stage or a configuration error - the reason is in the last lines of the step and in the Slack
message (or in the comment on the card).

<p align="right"><a href="#top">↑ top</a></p>

## Step 7 - Slack bridge

Optional. The bridge is what lets people drive the flow from the thread, and the card goes on the moment somebody
answers; without it, people answer on the card and the intake reads the answer at its next execution (step 9). Full guide: [setups/slack/README.md](../setups/slack/README.md).

```bash
cp setups/slack/config.example.json bridge.json     # outside the repository, or it is ignored by .gitignore inside setups/slack/
export SLACK_SIGNING_SECRET=...  SLACK_BOT_TOKEN=xoxb-...  GITHUB_DISPATCH_TOKEN=...
python setups/slack/bridge.py --config bridge.json --check
python setups/slack/bridge.py --config bridge.json --host 127.0.0.1 --port 8790
```

```json
{
  "company": "acme",
  "repository": "acme-org/acme-app",
  "channel": "C0123456789",
  "approvers": { "U0AAAAAAAA": "Maria Silva", "U0BBBBBBBB": "John Doe" },
  "language": "en"
}
```

- The names in `approvers` must be the same as in `sdlc.approvers`; the keys are Slack **user ids** (profile → ⋮ →
  Copy member ID). The OK counts only when it comes from one of those ids.
- Publish the service behind a reverse proxy with TLS and set, in the Slack app, **Event Subscriptions** → request URL
  `https://<host>/slack/events`, subscribing to the bot event `app_mention`.

<p align="right"><a href="#top">↑ top</a></p>

## Step 8 - Central dashboard (optional)

One page with every card and its stage, for the cards that ran on runners. Guide:
[setups/dashboard/README.md](../setups/dashboard/README.md). In short: run `scripts/sdlc_dashboard.py` with
`JARVIS_DASHBOARD_TOKEN`, add `"dashboard": {"url": "https://..."}` to the configuration (and to
`JARVIS_CONFIG_JSON`) and create the secret `JARVIS_DASHBOARD_TOKEN`.

For a dashboard on the machine that runs the cards, opened by people through a tunnel, give both addresses:
`"dashboard": {"url": "http://127.0.0.1:8770", "public_url": "https://<address of the tunnel>"}`. The runs send to
`url`; the links in the Slack messages and in the notices on the card use `public_url`.

<p align="right"><a href="#top">↑ top</a></p>

## Step 9 - Intake: cards picked from the board

Optional, and the usual way to work without the Slack bridge. The intake picks the cards that meet the rules of the
company and reads the answers people write on the cards that stopped. It is a pull: Jira never calls the machine, so no
port is opened. How it behaves: [sdlc.md](sdlc.md#where-a-card-starts-and-where-people-answer).

**Cards in GitHub Issues?** The intake reads the company's GitHub Projects board instead: a rule names only the
assignee (a login, or `me`) and the column, the approvers are GitHub logins, and the prefix is `/jarvis`. Set it up
with [github-issues.md](github-issues.md#the-intake-on-a-github-board) and skip item 1 below.

1. Find what the rules need - the board, its columns and the accounts:

```bash
python scripts/jira_client.py --company acme board "https://acme.atlassian.net/jira/software/projects/ABC/boards/12"
python scripts/jira_client.py --company acme user me                    # the account of the company's token
python scripts/jira_client.py --company acme user maria@acme.com        # the account id of an approver
```

2. Configure the company. A card is picked only when it is on that board, assigned to that person and in that column:

```json
"sdlc": {
  "intake": {
    "enabled": true, "max_per_run": 1, "prefix": "@jarvis", "approval": "comment",
    "responders": [],
    "approvers": { "712020:1a2b3c4d-0000-0000-0000-000000000000": "Maria Silva" },
    "rules": [
      { "board": "https://acme.atlassian.net/jira/software/projects/ABC/boards/12", "assignee": "me",
        "column": "Ready for Jarvis", "jql": null, "root": "C:/repos/acme-app" }
    ]
  },
  "jira_status": { "picked": "In Analysis" }
}
```

| Property | Meaning |
| --- | --- |
| `rules[].board` | URL of the board, copied from the browser |
| `rules[].assignee` | Who the card must be assigned to: an e-mail, an account id, or `me` (the account of the company's Jira token) |
| `rules[].column` | Name of the column of the board the cards are picked from |
| `rules[].jql` | Optional extra filter, e.g. `labels = jarvis` |
| `rules[].root` | Local folder of the repository those cards are developed in (on a runner, the checkout is used) |
| `approval` | `comment`: an approver comments `@jarvis ok`. `column`: an approver moves the card to `jira_status.approved` |
| `approvers` | Atlassian account id of each approver → the name as in `sdlc.approvers` |
| `responders` | Account ids allowed to answer a question; empty = anybody who can comment on the card |
| `jira_status.picked` | Status a card goes to when its planning starts, so that it leaves the column it was picked from |

3. See what it would do, then schedule it:

```bash
python scripts/sdlc_run.py intake --company acme --dry-run
```

| Where | How |
| --- | --- |
| A Windows machine | `powershell -ExecutionPolicy Bypass -File setups\windows\schedule-intake.ps1` creates one task, every 5 minutes, for every company with the intake on (`-Minutes`, `-Status`, `-DryRun`, `-Remove`). It runs as the signed-in user, with that user's tokens and LLM login, and writes to `%LOCALAPPDATA%\Jarvis\intake\intake.log` |
| A runner | Set the repository variable `JARVIS_INTAKE` to `true`: `jarvis-sdlc-intake` runs every 10 minutes. On a hosted runner each execution spends Actions minutes even with no card - prefer a self-hosted runner or the Jira rule below |
| Right away, from Jira | An automation rule ("issue transitioned" to the column, or "issue commented") with the action **Send web request**: `POST https://api.github.com/repos/<owner>/<repo>/dispatches`, headers `Authorization: Bearer <dispatch token>` and `Accept: application/vnd.github+json`, body `{"event_type": "jarvis-sdlc", "client_payload": {"command": "intake", "key": "{{issue.key}}"}}`. The workflow checks that card against the same rules |

On the card, people then write:

| To | Comment |
| --- | --- |
| Answer a question | `@jarvis <the answer>` |
| Accept a result as it is, at a stop with a choice | `@jarvis proceed` |
| Approve the planning (`approval: "comment"`) | `@jarvis ok` |
| Plan again | `@jarvis replan` |
| Try again after a failure | `@jarvis resume` |

<p align="right"><a href="#top">↑ top</a></p>

## The first card, end to end

| # | Who | Does | What you see |
| --- | --- | --- | --- |
| 1 | Person | Writes `@jarvis plan ABC-123` in the channel | Bridge answers in a thread; the workflow starts; start message |
| 2 | Flow | Constitution, Specify, Plan | A question in the thread, or "waiting for the OK of an approver" |
| 3 | Person | Answers with `@jarvis <answer>` (as many times as there are questions) | The planning resumes |
| 4 | Approver | Reads spec and plan in the artifacts repository and writes `@jarvis ok` | Card → approved, then in progress; development starts |
| 5 | Flow | Tasks, Execute, Validation, push, Delivery, CI | Commits on `feature/ABC-123`; pull request opened as a draft and marked ready once its CI is green; card → in review |
| 6 | Flow | Rounds of agent review, with fixes | A comment per round on the pull request |
| 7 | Person | Reviews and merges the pull request | - |
| 8 | Pipeline or person | Runs `jarvis-sdlc-close` after the publication | Card → done; closing message in the thread |

A stop in the middle (a question after the approval, a blocking finding, every subscription and API key at its limit) is always reported in
the thread, and the card goes to the `blocked` status when the flow needs a person.

**Without Slack**, the same card: (1) it is moved to the column of the rule, assigned to the account of the rule, and
the intake picks it; (2-3) each question is a comment on the card, answered with a comment `@jarvis <answer>`; (4) the
approver comments `@jarvis ok` (or moves the card to the approved status); (5-8) as above, with the stops told on the
card instead of in the thread.

<p align="right"><a href="#top">↑ top</a></p>

## Where each credential goes

| Credential | On your machine (local test) | On the runner (GitHub secret) | In the bridge |
| --- | --- | --- | --- |
| Jira API token | `JIRA_API_TOKEN_<ID>` | `JARVIS_JIRA_TOKEN` | - |
| Slack bot token | `JARVIS_SLACK_TOKEN_<ID>` | `JARVIS_SLACK_TOKEN` | `SLACK_BOT_TOKEN` |
| Slack signing secret | - | - | `SLACK_SIGNING_SECRET` |
| GitHub token of the pull request / artifacts | `JARVIS_GITHUB_TOKEN_<ID>` | `JARVIS_PR_TOKEN` | - |
| GitHub dispatch token | - | - | `GITHUB_DISPATCH_TOKEN` |
| LLM subscription of a provider | the tool's own login, or `JARVIS_AGENT_<PROVIDER>_SUBSCRIPTION` | `JARVIS_AGENT_KEYS` | - |
| LLM API key of a provider | `JARVIS_AGENT_<PROVIDER>_API_KEY` | `JARVIS_AGENT_KEYS` | - |
| Dashboard token | `JARVIS_DASHBOARD_TOKEN` | `JARVIS_DASHBOARD_TOKEN` | - |
| ai-memory token | `JARVIS_MEMORY_TOKEN_<ID>` | `JARVIS_MEMORY_TOKEN` | - |

<p align="right"><a href="#top">↑ top</a></p>

## Troubleshooting

| Symptom | Cause | What to do |
| --- | --- | --- |
| Nothing arrives in Slack | No channel or no token, or `sdlc.slack.enabled` is `false`: the stops are going to comments on the card | Step 3; `slack_notify.py check --company <id>` |
| The intake picks nothing | The card misses one of the three criteria, already ran, or `sdlc.intake.enabled` is not `true` | `sdlc_run.py intake --company <id> --dry-run`; `jira_client.py --company <id> board <URL> --column "<name>" --assignee me` lists what the rule sees |
| `sdlc.intake.rules[N] has no ...` or `the board has no column '...'` | An incomplete rule, or a column name that is not on the board | Fill in board, assignee and column; `jira_client.py --company <id> board <URL>` prints the columns |
| A comment `@jarvis ok` does nothing, or the card answers that the person is not an approver | The account id of the author is not in `sdlc.intake.approvers`, or its name is not in `sdlc.approvers` | `jira_client.py --company <id> user <e-mail>`; add the id with the same name as in `approvers` |
| An answer on the card is not read | It does not start with the prefix, was written before the stop, or the intake has not run yet | Start the comment with `@jarvis`; `schedule-intake.ps1 -Status` shows the last execution and the log |
| `status=AWAITING_APPROVAL ... stop=card-not-ready` on `run` | Approval missing, approver not in the list, no acceptance criteria, or card not in the approved status | The reasons are printed and told in the thread (or on the card, without Slack); `card_ready.py <KEY> --company <id>` repeats the check. With the intake, `@jarvis resume` runs it again after the card is fixed |
| `result=REFUSED` on `approve` | The name is not in `sdlc.approvers` or the reference is empty | Fix the list or the names of the bridge (they must match) |
| Bridge answers "only an approver can give the OK" | The Slack user id is not in `approvers` of `bridge.json` | Add the id |
| Slack shows "Your URL didn't respond" | The bridge is not reachable, or the signing secret is wrong | `GET /healthz`; check `SLACK_SIGNING_SECRET` |
| Job ends with `stop=artifacts-sync` | The token cannot read or write the artifacts repository | `JARVIS_PR_TOKEN` with Contents read/write on it |
| `limit=true`, exit code 12 | Every subscription and every API key of `agents.order` reached its usage limit | Nothing: `jarvis-sdlc-retry` resumes the card (twice an hour). If it is frequent, add an API key or another provider to the order |
| The card stops with `agents.tools.<id>.credentials ... is no longer read` | A configuration of before 2.12 with a list of tokens | Move one token to `agents.tools.<id>.subscription` and remove `credentials` (one account per provider) |
| Pull request opened but its checks do not run | It was opened with the job's own token | Set `JARVIS_PR_TOKEN` |
| The card stops with `ci-red`, `ci-pending` or `ci-none` | The CI of the published commit failed after `ci.max_rounds` fix rounds, is still running after `ci.timeout_s` (these two only with `run_decisions: ask`; autonomous, the pull request is handed over as a draft), or does not exist with `ci.required` | Answer in the thread: "proceed" hands the pull request over as it is; any other answer gives one more round |
| The card stops with `push-protected`, `push-rejected`, `push-moved` or `push-blocked` | The push was refused: protected branch, refused by the remote, remote branch with commits of somebody else, or repository not in a state to be published | Fix what the question names and answer anything: the push runs again. No answer publishes to a protected branch nor forces a push |
| The card stops with `review-rounds` | The last review round still has a blocking finding (only with `run_decisions: ask`) | Answer "proceed" to end the review with the findings open (listed on the pull request and on the card), or anything else for one more round |
| The card stops with `base-conflict` | The branch conflicts with the base of the pull request (only with `run_decisions: ask`) | Bring the base into the card's branch (merge or rebase) and answer, or answer "proceed" to publish it as it is |
| `ci_status.py` ends with `NO_TOKEN` | No GitHub token for the company | `JARVIS_GITHUB_TOKEN_<ID>` locally, `JARVIS_PR_TOKEN` on the runner, or `gh auth login` on a developer's machine |
| The card does not change status | Status name different from the board's, or transition not allowed from the current status | `jira_client.py ... transitions <KEY>` |
| The GitHub issue keeps its label or is not closed | The token has no Issues write on the repository of the issues (403), or the issues are in another repository than the workflow's | `JARVIS_PR_TOKEN` with Issues read/write on it; `github_issues_client.py --company <id> get <KEY>` shows the error |
| The card fails with `autonomy-loop` | After the OK, a stage kept asking after 3 questions were answered with their recommendation | The question is in the error of the card; the decisions already taken are in the comment "[jarvis-sdlc] Autonomous decisions". Settle the question on the card (or in the Development Decisions) and run the card again from that stage (`--from`) |
| The pull request stayed a draft with a green CI | An autonomous decision left something open (the acceptance tests, the CI, a conflict, a guardrail finding) | The section "Autonomous decisions" of the pull request and the comment on the card say what; a person decides and marks it ready |
| An answer in the thread ends the job with a usage error | The card was not waiting for an answer | Answers are accepted only in `NEEDS_INPUT` |

<p align="right"><a href="#top">↑ top</a></p>

## Security checklist

- [ ] Service accounts for Jira and GitHub; no personal token anywhere.
- [ ] No secret in `JARVIS_CONFIG_JSON`, in `bridge.json` or in any versioned file.
- [ ] The dispatch token exists only in the bridge (and in the Jira automation rule, when one starts the intake):
      whoever can send a `repository_dispatch` can record an approval.
- [ ] `approvers` reviewed by the tech lead, in every place (`sdlc.approvers`, the bridge and `sdlc.intake.approvers`).
- [ ] With the intake: the rules name one board, one assignee and one column; whoever can assign a card to that account
      and move it to that column can start a planning (never a development - that needs the OK of an approver).
- [ ] Default branch protected, with human review required.
- [ ] Artifacts repository private, and written only by people who may choose what the runner executes: the tests
      file that travels in it names shell commands (`up`, `seed`, `down`) that run with the secrets of the job.
- [ ] With the intake on a board many people write on: `sdlc.intake.responders` set, since an answer reaches every
      stage that follows.
- [ ] Bridge and dashboard behind TLS; a dashboard behind a proxy or a tunnel started with `--trust-proxy` and with a
      read token.
- [ ] One set of all of the above per company.
