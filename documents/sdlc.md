# jarvis-sdlc - a Jira card from planning to pull request, unattended

<p align="center"><a href="../README.md">← README</a> · <a href="sdlc-setup.md">Setup guide</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <b>English</b> · <a href="pt-BR/sdlc.md">Português</a></p>

**In the Wiki.** What the unattended flow decides and why, in plain language: the rules of a card (planning, approval, stops, intake) in the [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide); every state a card goes through and how each stop is left in [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states); the features and use cases in the [Functional catalog](https://github.com/awilliamcs/JarvisAI/wiki/Functional-catalog).

`jarvis-sdlc` runs the same flow as `jarvis-dev` (Constitution → Specify → Plan → Tasks → Execute → Validation → acceptance
tests → push → Delivery) without a person at the keyboard. People stay where they matter: they answer the questions of
the planning - all of them, before the development starts -, a named approver gives the OK, and a person reviews the
pull request at the end. After the OK the development does not stop for a decision: it takes the recommended one and
says so in the pull request and on the card. The conversation happens
in a Slack thread or, for a company without Slack, in the comments of the card itself.

`jarvis-dev` and `jarvis-docs` do not change. `jarvis-sdlc` is a separate skill and a set of scripts; with nothing
configured, nothing of it runs.

**Contents**

<!-- toc -->

- [How it works](#how-it-works)
- [Where a card starts and where people answer](#where-a-card-starts-and-where-people-answer)
- [LLM tools and providers](#llm-tools-and-providers)
- [Configuration](#configuration)
- [Commands](#commands)
- [Installing the pieces](#installing-the-pieces)
- [What has and has not been exercised](#what-has-and-has-not-been-exercised)

<!-- /toc -->

## How it works

The flow is not conducted by the LLM. A Python program, `scripts/sdlc_run.py`, is the state machine: it calls the LLM
tool **once per stage, in a fresh session**, runs the same deterministic gates of `jarvis-dev` between the stages and
keeps the state in files. That is what makes it independent of the tool.

<p align="center">
  <img src="assets/sdlc-card-flow.png" alt="jarvis-sdlc: a card from planning to pull request" width="760">
  <br><sub><em>jarvis-sdlc: a card from planning to pull request</em></sub>
</p>

| Segment | Stages | Ends in |
| --- | --- | --- |
| `plan` | constitution, specify, plan (optional) | `NEEDS_INPUT` (a question for people) or `AWAITING_APPROVAL` |
| `run` | approve (writes the approval in the checkpoints), tasks, execute, validation, tests, push, delivery, pr, ci | `DONE` with the pull request open and its CI green |
| `review` | rounds of agent review, each with its fix and push | `DONE` (blocking findings left after the last round are accepted as an autonomous decision), or `NEEDS_INPUT` (`review-rounds`) with `run_decisions: ask` |

Rules that do not bend:

- **Only a named person's OK starts the development.** The approver must be in `sdlc.approvers`. The approval is written
  in the checkpoints as `sdlc (OK by <approver>, <reference>)`, where the reference is the link of the OK message.
- **The questions come before the OK; after it, the development decides.** The planning asks every decision the
  development could need - the Development Decisions of the Clarify: scope boundaries, a new dependency, existing tests
  in conflict, a contract or data change, how to test -, several at once (up to `sdlc.plan.max_questions`, 4, in one
  message, answered by number; "accept the recommendations" takes the recommended option of each). The ones taken as
  assumptions go with the request for the OK, so the approver sees what the development will apply. After the OK, with
  `sdlc.run_decisions: autonomous` (the default), no decision stops the card: the stage takes the Development Decision,
  else a person's earlier answer, else the most reasonable option, and records it as an autonomous decision. A question
  a stage writes anyway is answered with its recommendation (a stage that keeps asking after 3 answers fails the card),
  and each stop of the orchestrator below has a default. At the end of every execution - finished, stopped or failed -
  every autonomous decision, the orchestrator's and those a stage recorded itself, goes to one comment on the card
  (updated, not repeated), to a section of the pull request's description when there is one (a pull request merged in
  the meantime is left as it is), to the Slack end message and to the central dashboard; the notice of a stop on the
  card counts them. What one leaves open - acceptance tests or CI not green, a conflict with the base, a guardrail
  finding - keeps the pull request a draft. `run_decisions: ask` keeps each of those stops as a question for a person.
- **A red gate is never skipped.** The stage runs again with the gate's output, up to `sdlc.attempts` (default 3); then
  the card stops as `FAILED`.
- **Development is test first.** In `execute`, the tests of each task are written and seen failing
  (`run_gate.py --level red`) before the implementation, and the stage's gate fails a task with tests and no red run.
  The `tasks` gate fails a `tasks.md` without `**Cycle**: tdd` in the header, which is what turns that rule on. A task
  that cannot have a failing test (a refactoring that changes no behavior, a test for behavior that already existed)
  runs with `--no-red "<reason>"`; those tasks and their reasons go to the card's result (`no_red` of the stage
  `execute`, shown on the central dashboard) for a person to read. A fix of the validation or of a review round that
  changes behavior starts with its failing test too.
- **A card never stops in silence.** With Slack configured for the company, every execution posts a start and an end
  message in the card's thread, whatever the outcome. With Slack turned off (`sdlc.slack.enabled: false`) or not
  configured, nothing is refused: each stop that needs a person - a question, the planning waiting for the OK, a
  failure, the usage limit - becomes one comment on the card, starting with `[jarvis-sdlc]` and saying how to set the
  card going again. The comments are written only in that case; with Slack on, the card gets the comments it always got
  (pull request opened, review finished, acceptance tests).
- **The acceptance tests run before the push.** For a company with a tests file (`companies[].tests`) and a card whose
  `tasks.md` has acceptance scenarios, the stage `tests` starts the project and the projects it depends on, runs the
  scenarios in a fresh session, stops what it started and publishes the result with the report to the card. A scenario
  that fails gets a fix and a new round, at most 3; after that the card is published without them, the failed scenarios
  in the autonomous decision and the pull request a draft (the same when the tests cannot be prepared on the runner).
  With `run_decisions: ask` it stops with a question (`acceptance-rounds`) instead, and only a person's answer lets it
  go on without the tests - recorded with the person's name and cited in the pull request. A project whose authentication needs a person to sign in skips the stage in this flow. Without a tests
  file the stage is `skipped`. Each review round that changes code runs the scenarios again before its push.
- **What is reviewed is what was built and published.** The last Build that passed must have run on the code of the
  commit that is published (`validate_state.py` compares the tree of the Build with the tree of HEAD), the push
  confirms on the remote that the branch is at that commit and records it (`Plan/<KEY>/push.json`), and the pull
  request is opened only from it. The `tasks` gate requires the `## Pre-PR Coverage` of `tasks.md`: each step of the
  pull request's CI (Lint, Typecheck, Build, Tests) maps to the part of the Build command that runs it, or `n/a` with
  a reason.
- **The branch merges with the base before it is published.** The push stops when the branch conflicts with the base
  of the pull request: it is published as it is, as an autonomous decision, and the pull request stays a draft for a
  person to bring the base in. With `run_decisions: ask` it stops (`base-conflict`): a person brings the base in, or
  answers "proceed" to publish it as it is.
- **A refused push is never unlocked by an answer.** The flow does not force a push and does not publish to a
  protected branch. The stop says what a person has to fix - `push-protected` (the card's branch is a protected one),
  `push-rejected` (the remote refused it: rejected, credentials, network), `push-moved` (the branch on the remote has
  commits the card's branch does not have) or `push-blocked` (the repository is not in a state to be published) - and
  any answer runs the same push again.
- **The review rounds have an end.** When the last round (`review.max_rounds`) still has a blocking finding, the review
  ends with the findings open, as an autonomous decision listed on the pull request and on the card. With
  `run_decisions: ask` the card stops (`review-rounds`) instead: an answer starting with "proceed" or "accept" ends the review with the
  findings open - they are listed in a comment on the pull request and on the card, with who accepted - and any other
  answer gives one more round.
  With `companies[].ci.merged_build: true` and a base that moved, the Build also runs on the merge, in a throwaway
  worktree, as the pull request's CI would.
- **The CI of the published commit before a person reviews.** With `companies[].ci` on (the default) and a GitHub
  remote, the pull request is opened as a draft and the stage `ci` reads the checks and statuses of the published
  commit until they finish: green (or no CI, unless `ci.required`) marks the pull request ready for review; red goes to
  a fix with the failed checks, a push and a new read, up to `ci.max_rounds`, and then stops (`ci-red`). Still running
  after `ci.timeout_s` stops as `ci-pending`; no CI with `ci.required` stops as `ci-none`. An answer starting with
  "proceed" hands the pull request over as it is; any other answer gives one more round. With `run_decisions:
  autonomous` a CI still red after the rounds, or still running, is handed over as a draft - only `ci-none` stops.
- **Nobody merges, nothing goes into main/master.** The flow opens or updates the pull request and comments on it;
  the merge is a person's. Above every agent and every configuration, no stage merges, approves or turns on auto-merge,
  and nothing is committed, merged or pushed into `main`/`master` (`push_feature.py` answers `FORBIDDEN`, `push-forbidden`).
  The tools of the stages have no hooks, so the orchestrator checks it itself: when `main`/`master` received the card's
  work during a stage (`main-moved`) or a pull request of the card was merged during one (`pr-merged`), the card fails.
- **One pull request per target branch, by the company's rules.** With the company's pull request agent
  (`custom_agents.pull_request` - [jarvis-dev › Pull request and its guardrails](jarvis-dev.md#pull-request-and-its-guardrails)),
  its `branch` names the card's branch, its `targets` open one pull request per target branch (QA, HML, PRD...), each
  with its labels, reviewers, draft and title, and the delivery writes `pull-request.md` by its rules. A missing or
  invalid agent stops the card, never a silent fallback. Only the company's account writes: the remote's owner must be
  in `pr.owners`, the token's login `pr.account`, and git pushes with the company's token (HTTPS) or a key of
  `pr.account` (SSH), else `push-account`. A forge that cannot be read before or after an agent stage fails the card
  (`pr-merged`): the orchestrator does not go on without knowing whether the pull request was merged.
- **The session belongs to the card, not to the tool.** Each stage is a fresh session of whichever tool runs it, and
  the orchestrator gives every one the identity of the task: `JARVIS_RUN_ID` (one command on one card), `JARVIS_TASK`,
  `JARVIS_STAGE` and `JARVIS_ATTEMPT` (plus `JARVIS_SESSION_ID` for a tool that exports no session of its own). The
  sessions of one run share one execution number, so the documents of the run are one `_vN` whatever tool wrote them.
- **Several cards of one project at the same time.** Each card writes in its own folder (`Plan/<KEY>/`, with its own
  `handoff.md`); what the cards share is written under a lock - the lessons (`lessons.json`) and the decisions of
  `state.md`, whose AD-NNN number comes from `state_memory.py`. Runners on different machines meet in the artifacts
  repository, whose clone gets merge drivers that join both sides (lessons by key, decisions by number, renumbering a
  collision with a note; the `*.jsonl` logs by union), so a rebase does not stop on these files. A worktree of the
  repository is the same project as its main checkout: same artifacts, same company.
- **The company's guardrails hold in every stage.** With `companies[].guardrails` set, the rules of that file go into
  the prompt of every stage, and after the green gate of each stage that produces something (constitution, specify,
  plan, tasks, execute, validation, delivery and each fix round) a separate read-only session checks the result against
  them. `PASS` and `WARN` are recorded and the card goes on; `FAIL` stops the card as `NEEDS_INPUT` (`guardrail-fail`)
  with the findings in the thread - an answer starting with "proceed" accepts the result as it is, any other answer is
  the instruction for the fix, and the check runs again. After the OK, with `run_decisions: autonomous`, a `FAIL` goes
  to a fix with its findings twice and is then accepted, as an autonomous decision (the pull request a draft). A check that cannot run (file missing, no valid answer) is
  recorded and never blocks.
- **One company, one set of credentials.** Jira, Slack, GitHub and LLM credentials are read from the company's own
  block or variables and are never shared between companies.
- **Jira through the REST API.** The interactive skills prefer the Atlassian MCP of the tool
  ([atlassian-access.md](atlassian-access.md)); this flow does not: its orchestrator and gates are scripts on a
  runner, which cannot call the MCP of a tool and have no signed-in user. The card is read, commented and moved
  with the company's e-mail and token (`JIRA_API_TOKEN_<ID>`).
- **Or a GitHub issue.** For a company with `companies[].tracker = "github"`, the card is an issue of the company's
  repository, with the key `GH-<number>` (`#123`, `owner/repo#123` and the issue URL become `GH-123`). It is read and
  commented through the REST API with the company's GitHub token (`JARVIS_GITHUB_TOKEN_<ID>`), the statuses are the
  columns of the company's GitHub Projects board (`github.project`, `sdlc.github_status`) or, without a board, labels
  (`sdlc.github_labels`), `close` closes the issue, and the pull request cites it with `Refs`, never `Closes #N`.
  Only comments of the repository's owners, members and collaborators are read, and no label or comment approves a
  card. See [github-issues.md](github-issues.md).

### The pieces

| Piece | What it does |
| --- | --- |
| Orchestrator (`scripts/sdlc_run.py`) | A state machine in Python, not the LLM, conducts the flow. It calls the LLM tool once per stage in a fresh session, runs the same deterministic gates of `jarvis-dev` between the stages and keeps the state in files |
| Tool adapter (`scripts/agent_driver.py`) | Runs Claude Code (reference), Codex, GitHub Copilot CLI or Google Antigravity CLI (`agy`) behind one contract. What a tool lacks runs through a neutral path and is reported as `reduced` in the result |
| Providers and credentials (`scripts/agent_pool.py`) | One subscription and one API key per provider (Claude, Codex, Gemini, DeepSeek...). The subscriptions are used by the priority of `agents.order`; only when all are at their limit, the API keys in the same order. Accounts of the same provider are never switched |
| Approval (`scripts/card_ready.py`, `scripts/approval.py`) | Development starts only with the OK of a person listed in `sdlc.approvers`, recorded in the checkpoints as `sdlc (OK by <approver>, <link>)` |
| Integrations | Jira (`jira_client.py`: read, comment, move) or, for a company that plans in GitHub, the issue (`github_issues_client.py`: read, comment, labels or the column of its GitHub Projects board, close - [documents/github-issues.md](github-issues.md)), GitHub (`open_pr.py`: branch - one worktree per card - and pull request, opened as a draft and marked ready once the CI of the published commit is green - `ci_status.py` -, never merged), Slack, when the company has it (`slack_notify.py`: start and end message of every execution, in the card's thread; without it `card_notify.py` writes each stop as a comment on the card), artifacts carried between runners in a git repository (`artifacts_sync.py`) |
| Intake (`scripts/sdlc_intake.py`, `sdlc_run.py intake`) | Picks the cards in Jira - only the ones on the board, with the assignee and in the column of a rule of the company (`sdlc.intake.rules`) - and sets going again the ones that stopped, by the comments people write on them (`@jarvis <answer>`, `@jarvis ok` from an approver, `@jarvis resume`) or by an approver moving the card. One command for every company (`intake --all`), run on a schedule: `setups/windows/schedule-intake.ps1` or the `jarvis-sdlc-intake` workflow. Jira never calls the machine |
| Runner (`setups/github/`) | Five GitHub Actions workflows: the flow, the scheduled intake, the retry of cards that stopped at the usage limit, the closing after the publication and the placeholder of the future automated tests |
| Slack bridge (`setups/slack/`, optional) | Turns mentions to the bot into `plan`, `answer` and `approve`; accepts the OK only from the Slack user ids listed as approvers |
| Central dashboard (`setups/dashboard/`, optional) | One page with every card and its stage, fed by what the runs send; `dashboard.public_url` is the address of the links when the page is reached through a tunnel |

## Where a card starts and where people answer

Three ways, which can be combined. In all of them the state of the card is the same and so are the rules above.

| Way | A card starts when | People answer and approve | Needs |
| --- | --- | --- | --- |
| Commands | somebody runs `sdlc_run.py plan` (a terminal, or the `jarvis-sdlc` workflow by hand) | with `answer`, `approve`, `resume` | nothing else |
| Slack bridge | somebody mentions the bot with the card in a channel | in the thread; the card goes on at once | the bridge published on an address Slack can call ([setups/slack/README.md](../setups/slack/README.md)) |
| Intake | the card is on the board, with the assignee and in the column of a rule of the company | with comments on the card that start with `@jarvis`, or by moving the card | `sdlc.intake` and a schedule |

**The intake** (`sdlc_run.py intake`, `scripts/sdlc_intake.py`) is a pull: Jira never calls the machine that runs
Jarvis, so no port has to be opened. One execution does two things.

1. **Picks the new cards.** Each rule of `sdlc.intake.rules` names a board (its URL), an assignee (e-mail, account id
   or `me`, the account of the company's token) and a column of that board. A card is picked only when it meets the
   three, and it never ran before; a rule that misses one of them is a configuration error, never a wider search. The
   column is read from the board's configuration, so it follows the statuses the team mapped to it. A picked card goes
   through `plan` and moves to `sdlc.jira_status.picked` (when set), which takes it out of the column it was picked
   from. At most `max_per_run` new cards per execution (default 1); a card planned again (`replan`) does not count.
2. **Sets going again the cards that stopped.** They are found in the state Jarvis keeps of each card, not in a column:
   a picked card has already moved. For each one, the comments written after the stop are read, and only the ones that
   start with the prefix (`sdlc.intake.prefix`, default `@jarvis`) count:

| The card is | Comment on the card | What happens |
| --- | --- | --- |
| waiting for an answer (`NEEDS_INPUT`) | `@jarvis <the answer>` | `answer` and the card goes on; several comments are joined |
| stopped with a choice (guardrails, CI, acceptance tests, conflict with the base, review rounds) | `@jarvis proceed` or `@jarvis <instruction of the fix>` | accepts the result as it is, or runs the fix |
| waiting for the OK (`AWAITING_APPROVAL`), `approval: "comment"` | `@jarvis ok`, by an approver | `approve`, `run` and, when the development ends, `review` |
| waiting for the OK, `approval: "column"` | none: an approver moves the card to `jira_status.approved` | the same, with the entry of the card's history as the reference of the OK |
| waiting for the OK | `@jarvis replan` | the approval is dropped and the planning runs again from the Constitution |
| approved, but refused at `run` (`card-not-ready`: no acceptance criteria, card out of the approved status) | `@jarvis resume`, after fixing the card | `run` again, with the same approval |
| failed (`FAILED`) | `@jarvis resume` | `resume` |
| stopped at the usage limit | none | `resume` at the next execution |

Who approves is checked by the **Atlassian account id** of the author of the comment (or of the move), never by the
display name, which its owner can change: `sdlc.intake.approvers` maps each account id to the name listed in
`sdlc.approvers`. An OK from anybody else is not counted and is told once on the card. `sdlc.intake.responders` limits
who can answer a question; empty, anybody who can comment on the card answers - and an answer is repeated to every
stage that follows as a decision of a person, so limit `responders` on a board that many people can write on. An
answer is kept with its secrets masked and cut at 4,000 characters. A comment is acted on once (its id is
kept in the card's `intake.json`), the notices of the flow itself are never read as answers, and a card with a run in
progress is left alone. `python scripts/jira_client.py --company <id> user <e-mail>` prints an account id, and
`... board <board URL>` prints the columns of a board with their statuses.

**How fast it reacts** is the schedule. The intake is one command for every company - `sdlc_run.py intake --all` works
on each company with `sdlc.enabled` and `sdlc.intake.enabled` true, each with its own Jira credentials:

| Where Jarvis runs | Schedule |
| --- | --- |
| A Windows machine | `setups/windows/schedule-intake.ps1` creates one scheduled task (every 5 minutes by default) for all the companies of the configuration file; `-Status`, `-DryRun`, `-Remove` |
| A runner | the `jarvis-sdlc-intake` workflow (every 10 minutes), on only with the repository variable `JARVIS_INTAKE = true` |
| No waiting | a Jira automation rule that sends a `repository_dispatch` with the command `intake` and the key of the card, when a card enters the column or gets a comment: the same checks, on that card, right away |

`--dry-run` prints what an execution would do and does nothing. A card whose development takes hours holds the
execution it started in; the scheduled ones that come meanwhile are skipped, and the other cards wait for the next.

## LLM tools and providers

A **tool** is the program that runs a stage (Claude Code, Codex, Copilot, Antigravity). A **provider** is an entry of
`agents.tools` with its own credentials, run by one tool (`driver`; `null` = the provider's id). Gemini runs on the
Antigravity CLI, and DeepSeek on Claude Code pointed at DeepSeek's Anthropic-compatible API.

| Tool | State | Subscription on a runner | API key |
| --- | --- | --- | --- |
| Claude Code | Reference; exercised against the real tool | token of `claude setup-token` (`CLAUDE_CODE_OAUTH_TOKEN`) | `ANTHROPIC_API_KEY` |
| Codex | Written from the documentation; not yet run against the real tool | no: the ChatGPT login is a file the tool refreshes, used only as the machine's own login | `CODEX_API_KEY` |
| GitHub Copilot CLI | Written from the documentation; not yet run against the real tool | fine-grained token with "Copilot Requests" (`COPILOT_GITHUB_TOKEN`) | none exists |
| Google Antigravity CLI (`agy`) | Written from the documentation; not yet run against the real tool ([antigravity.md](antigravity.md)) | no: the login lives in the keyring, used only as the machine's own login | `GEMINI_API_KEY`, with `"modelProvider": "gemini"` in its `settings.json` |

| Provider | Tool (`driver`) | Subscription | API key |
| --- | --- | --- | --- |
| `claude` | claude | yes | yes |
| `codex` (ChatGPT / OpenAI) | codex | only the machine's own login | yes |
| `copilot` | copilot | yes | no |
| `gemini` | antigravity | only the machine's own login | yes |
| `deepseek` | claude, with `env.ANTHROPIC_BASE_URL = https://api.deepseek.com/anthropic` and `api_key_env = ANTHROPIC_AUTH_TOKEN` | no | yes |

What a tool does not do natively runs through a neutral path, and the result of the card says so in `reduced`:

| Feature | Claude Code | Codex | Copilot | Antigravity | Neutral path |
| --- | --- | --- | --- | --- | --- |
| Structured answer | yes | yes | no | no | `stage.json` written by the tool and checked by `sdlc_result.py` |
| Subagents | yes | no | no | no | one process per role |
| Resume a session | yes | yes | no | no | fresh session from the files |
| Tokens and cost | yes | yes | no | tokens, no cost | "not available" |
| Turn / spend limit | yes | no | no | no | time limit of the stage |
| Loads skills by itself | yes | no | no | no | the prompt cites the files |

`python scripts/agent_driver.py capabilities` prints this table from the code. The command and the arguments of a tool
are replaced in `agents.tools.<tool>.command` / `.args` without touching the code - for example, to narrow Copilot from
`--allow-all-tools` to `--allow-tool=...`.

**Fallback between providers** (`scripts/agent_pool.py`). Each provider has at most **one** subscription and **one** API
key: accounts of the same provider are never switched, only providers are. `agents.order` gives the priority:

1. The subscriptions, in the order of the providers. A provider with nothing configured runs with the login the machine
   already has, as its subscription - except a provider that sends its tool to another API (an `env` with a
   `*_BASE_URL`, such as DeepSeek), which needs its API key.
2. When every subscription reached its limit, the API keys, in the same order.
3. With nothing left, the card stops with `limit=true` (exit code 12) and the retry workflow resumes it later.

With `"order": ["claude", "codex", "gemini", "deepseek"]` on a runner: Claude subscription → Claude API key → Codex API
key → Gemini API key → DeepSeek API key. A stage that hits a limit starts again from its files with the next
credential; that does not count as an attempt. A credential at its limit stays aside for `agents.cooldown_s` (default
one hour) inside the run - after that the subscription is tried again before any API key. A new run tries it once more.

Every stage that ran on an API key is listed in the end message in Slack ("Ran on an API key"): it is billed per use.
The cost reported for a provider that sends its tool to another API is dropped (Claude Code prices tokens as Anthropic
does); the tokens stay. The environment of a stage carries only the chosen credential: every `JARVIS_AGENT_*` variable
and the credential variables of the other tools are removed, so the code of the repository the stage runs does not
read them. `python scripts/agent_pool.py status` shows the order of use, never a secret.

**One card, several providers.** `agents.roles` picks the provider of each stage (`constitution`, `specify`, `plan`,
`approve`, `tasks`, `execute`, `validation`, `tests`, `delivery`, and the `review`, `fix` and `guardrail` sessions) -
a tool of the table above or any provider of `agents.tools`, such as `gemini` or `deepseek`; a stage not listed uses
`agents.default`, and `--tool` on the command line wins over both. The provider of a stage goes first in the fallback
of that stage. Its model is `agents.tools.<provider>.models.<stage>` (else `.default`, else the tool's own). The result
of the card records the tool, the provider and the model of every stage.

**The card's diary.** No session remembers the previous one, and the previous one may have been another provider.
After every attempt of a stage the orchestrator appends one line to `Plan/<KEY>/diary.jsonl` - stage, attempt, tool,
provider, model, outcome (`done`, `retry`, `needs_input`, `failed`, `skipped`), the stage's own summary and, for a
retry, what stopped it - and the prompt of every following stage and attempt carries the brief of it (the newest
lines, about 3,000 characters). `python scripts/task_memory.py show <KEY> --company <id>` prints it whole.

**Independent reviewer (optional).** With `sdlc.review.independent_tool: true`, the agent review of the pull request
never runs on a provider that wrote code of the card (the providers recorded for `execute`, `validation`, `tests` and
every `fix-N`): it takes the provider asked for the review when that one wrote nothing, else the next one of
`agents.order`, and the fallback between providers skips the authors too. What counts is the provider, the model that
writes: DeepSeek on the Claude Code tool reviews code written by `claude`. When every provider at hand wrote code, the
card stops with `stop=review-tool`. The provider of each round is in the events (`review_tool`).

**Several cards on one machine.** With worktrees on, the plan and run segments and the review work in a worktree of
the card's own - `<dir>/<KEY>`, by default `<parent of the repository>/<repository>-worktrees/<KEY>`, never inside the
repository - instead of switching the repository to the card's branch. The main checkout is never touched (it does
not need to be clean), two cards run side by side, and the artifacts still resolve to the same project. A new worktree
gets the company's `worktree.copy` files and runs its `worktree.setup` (a shell command, run with the environment of
the process: whoever can change the configuration file chooses what runs); a card branch with no commits of its own is
brought up to its base when the card comes back to it (a card planned days before its approval starts from a fresh
base). `close` removes the worktree when nothing in it is uncommitted (the branch stays). `sdlc.worktree.enabled`
decides when it says `true` or `false`; `null` follows the company's `worktree.enabled` (on by default), except on a
CI runner (`CI` or `GITHUB_ACTIONS` set), whose checkout is already the card's alone. `review` always puts the
repository (or the worktree) on the card's branch first. Each working folder has a lock (`worktree.py`): the gates,
the commit check and the push refuse to work for another card in a folder whose lock is held.

## Configuration

Everything lives in the usage file (`jarvis.config.json`, outside the repository); every property starts as `null`.
The template is `setups/config_template.py`.

Root:

```json
"agents": {
  "default": null, "order": ["claude", "codex", "gemini", "deepseek"], "cooldown_s": 3600,
  "roles": { "execute": "codex", "review": "gemini" },
  "tools": {
    "claude":   { "subscription": null, "api_key": null, "timeout_s": 3600, "models": { "default": null } },
    "codex":    { "api_key": null },
    "gemini":   { "driver": "antigravity", "api_key": null },
    "deepseek": { "driver": "claude", "api_key": null, "api_key_env": "ANTHROPIC_AUTH_TOKEN",
                  "env": { "ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic" },
                  "models": { "default": "<a model name of DeepSeek's documentation>" } }
  }
},
"dashboard": { "url": null, "public_url": null, "token": null }
```

`agents.default` (or `--tool`) puts one provider first; `null` = the first of `order`, else `claude`. The template
already has the `gemini` and `deepseek` entries; they are used only when named in `order`. The old `credentials` list
and `wait_s` are no longer read: a `credentials` left in the file stops the card with a message that points to
`subscription`.

`dashboard.public_url` is the address people open the central dashboard at, when it is not the one the runs send to -
a dashboard on the machine that runs the cards (`url: http://127.0.0.1:8770`) published through a tunnel. With a
central dashboard configured, the Slack messages and the notices on the card carry the link of the card.

Per company:

```json
"sdlc": {
  "enabled": true,
  "approvers": ["Maria Silva"],
  "attempts": 3,
  "run_decisions": null,
  "plan": { "max_questions": null },
  "artifacts_repo": "https://github.com/acme-org/acme-artifacts.git",
  "branch": "feature/{key}",
  "worktree": { "enabled": null, "dir": null },
  "pr": { "enabled": true, "base": "main", "draft": false, "token": null },
  "slack": { "enabled": null, "channel": "C0123456789", "token": null, "webhook": null },
  "review": { "max_rounds": 3, "blocking": ["High"], "independent_tool": null },
  "intake": {
    "enabled": true, "max_per_run": 1, "prefix": "@jarvis", "approval": "comment",
    "responders": [],
    "approvers": { "712020:1a2b3c4d-0000-0000-0000-000000000000": "Maria Silva" },
    "rules": [
      { "board": "https://acme.atlassian.net/jira/software/projects/ABC/boards/12", "assignee": "me",
        "column": "Ready for Jarvis", "jql": null, "root": "C:/repos/acme-shop" }
    ]
  },
  "jira_status": { "picked": "In Analysis", "approved": "Approved", "in_progress": "In Progress", "in_review": "In Review", "blocked": "Blocked", "done": "Done" }
}
```

`pr`: the company's own `pr` block (`companies[].pr`: `enabled`, `base`, `draft`, `account`, `owners`, `token`) wins
over `sdlc.pr`, and the company's pull request agent wins over both. `draft: true` means always a draft: the pull
request is never marked ready for review, not even with a green CI. The token is only the company's (`pr.token`, the
company's `github.token`, `JARVIS_GITHUB_TOKEN_<ID>`, or the runner's `GITHUB_TOKEN`).

`run_decisions`: `null` or `autonomous` = after the OK the development takes its decisions by itself and records them
(pull request, card, Slack, dashboard); `ask` = every decision of the development stops the card for a person.
`plan.max_questions`: how many independent questions one stop of the planning carries (`null` = 4, at most 4).

`slack.enabled`: `null` or `true` = Slack is used when a channel and a token (or a webhook) are configured; `false` =
off, even when configured. Off or not configured, the stops of a card go to comments on it.

`intake`: `enabled` (`null` = off), `max_per_run` (new cards picked per execution; 1), `prefix` (`@jarvis`),
`approval` (`comment` or `column`; `column` needs `jira_status.approved`), `responders` (account ids allowed to
answer; empty = anybody who can comment), `approvers` (account id → name as in `sdlc.approvers`), `feedback` (`false` turns off the
[review feedback](pr-feedback.md) sweep: the people's comments on the pull requests the flow opened, distilled into
lessons on the cheaper model) and `rules`. Each rule
needs `board`, `assignee` and `column`; `jql` is an extra filter (a label, an issue type) and `root` is the local
folder of the repository those cards are developed in - required on a machine, replaced by the checkout on a runner.
`jira_status.picked` is where a card goes when its planning starts.

Next to `sdlc`, two blocks of the company, also read by `jarvis-dev`:

```json
"worktree": { "enabled": null, "dir": null, "branch": null, "copy": [".env.local"], "setup": "npm ci" },
"ci": { "enabled": null, "timeout_s": null, "interval_s": null, "appear_s": null, "required": null,
        "max_rounds": null, "ignore": null, "merged_build": null }
```

`worktree`: `enabled` (`null` = on), `dir` (folder of the worktrees), `branch` (with `{key}`; `null` = `feature/{key}`),
`copy` (files git does not carry that a new worktree needs, copied from the main checkout, never overwriting) and
`setup` (the command that prepares a new worktree; a text, or `{"<repository>": "<command>", "*": "<default>"}`).
`ci`: `enabled` (`null` = on), `timeout_s` (1800), `interval_s` (30), `appear_s` (how long to wait for the first check,
180), `required` (`true` = a commit with no CI stops the card), `max_rounds` (fix rounds of a red CI, 2), `ignore`
(names of checks to leave out, with `*`) and `merged_build` (`true` = the Build also runs on the merge with the base
before the push).

For a company whose cards are GitHub issues, `jira_status` gives way to `github_status` (the column of each status on
the company's board, `github.project`) or, without a board, to `github_labels` (the label of each status;
`null` = the default `jarvis:approved`, `jarvis:in-progress`, `jarvis:in-review`, `jarvis:blocked`, no label for
`done`; `false` = no label). `done` always closes the issue, and an `approved` column or label set explicitly is also
required by `card_ready.py` ([github-issues.md](github-issues.md#jarvis-sdlc-with-github-issues)).

**Long-term memory (optional).** With `companies[].memory` on ([memory.md](memory.md)), the orchestrator queries the
company's ai-memory server before the constitution, specify and plan stages (the prompt cites the file with the hits,
as untrusted data) and, when the card is done, publishes its active decisions, confirmed lessons and summary. A runner
needs a remote server (`mode: remote`) and the secret `JARVIS_MEMORY_TOKEN`. Nothing of it is a gate.

Secrets are better kept out of the file. Each has a variable named after the company (`<ID>` is the company id in
upper case):

| Secret | Variable |
| --- | --- |
| Jira token | `JIRA_API_TOKEN_<ID>` |
| Slack bot token / webhook | `JARVIS_SLACK_TOKEN_<ID>` / `JARVIS_SLACK_WEBHOOK_<ID>` |
| GitHub token of the pull request and of its CI (and of the issues, with `tracker = "github"`) | `JARVIS_GITHUB_TOKEN_<ID>` |
| Subscription / API key of a provider | `JARVIS_AGENT_<PROVIDER>_SUBSCRIPTION` / `JARVIS_AGENT_<PROVIDER>_API_KEY` |
| Central dashboard | `JARVIS_DASHBOARD_TOKEN` |

`artifacts_repo` is a git repository that carries the artifacts and the state of each card from one runner to the
next. Use one per company.

## Commands

```bash
python scripts/sdlc_run.py plan    ABC-123 --company acme        # planning, up to the question or the approval
python scripts/sdlc_run.py answer  ABC-123 --company acme --text "..." --by "Maria"
python scripts/sdlc_run.py approve ABC-123 --company acme --approver "Maria Silva" --reference <link of the OK>
python scripts/sdlc_run.py run     ABC-123 --company acme        # development, up to the pull request
python scripts/sdlc_run.py review  ABC-123 --company acme        # agent review rounds
python scripts/sdlc_run.py resume  ABC-123 --company acme        # continues from where it stopped
python scripts/sdlc_run.py close   ABC-123 --company acme        # after the merge
python scripts/sdlc_run.py status  ABC-123 --company acme [--json]
python scripts/sdlc_run.py pending --company acme                # cards stopped at the usage limit
python scripts/sdlc_run.py intake  --all [--dry-run]             # every company: picks the cards, reads the answers on them
python scripts/sdlc_run.py intake  --company acme [--key ABC-123] [--root <repo>]
```

Options: `--tool <provider>` (goes first in the order), `--from <stage>` (run again from a stage), `--offline` (no Jira, Slack,
GitHub or central dashboard: a local test).

The last line of the output is always `status=<STATUS> key=<KEY> ...`.

<p align="center">
  <img src="assets/sdlc-card-states.png" alt="jarvis-sdlc: the states of a card" width="880">
  <br><sub><em>jarvis-sdlc: the states of a card</em></sub>
</p>

| Status | Exit code | Meaning |
| --- | --- | --- |
| `DONE` | 0 | the segment finished |
| `NEEDS_INPUT` | 10 | a question waits for a person |
| `AWAITING_APPROVAL` | 11 | the planning waits for the OK |
| `FAILED` with `limit=true` | 12 | every subscription and every API key reached its usage limit (shown as `LIMIT` in Slack and in the job summary) |
| `FAILED` | 1 | a stage failed after its attempts, or a gate stayed red |
| configuration error | 2 | missing or invalid configuration, wrong usage |

The state of a card is in `<artifacts>/<Project>/Plan/<KEY>/sdlc/`: `result.json`, `events.jsonl`, `answers.jsonl`,
`approval.json`, `slack.json`, `intake.json` (the comments and moves the intake already acted on).

## Installing the pieces

Step-by-step setup of one company, with Jira, Slack and GitHub together: [sdlc-setup.md](sdlc-setup.md).

| Piece | Where | Guide |
| --- | --- | --- |
| Workflows of the code repository (`jarvis-sdlc`, intake, retry, close, test placeholder) | `setups/github/` | [setups/github/README.md](../setups/github/README.md) |
| Scheduled intake on a Windows machine | `setups/windows/` | `setups/windows/schedule-intake.ps1` (`Get-Help` shows its options) |
| Slack bridge (planning in the thread, approval) - optional | `setups/slack/` | [setups/slack/README.md](../setups/slack/README.md) |
| Central dashboard (optional) | `setups/dashboard/` | [setups/dashboard/README.md](../setups/dashboard/README.md) |

Suggested order for the first card: configure `sdlc` for one company → `python scripts/card_ready.py ABC-123 --company acme`
→ `sdlc_run.py plan ... --offline` on your machine → the intake with `--dry-run`, then scheduled → install the
workflows in a test repository (a runner) → Slack bridge and central dashboard, if wanted.

## What has and has not been exercised

The scripts are covered by the automated tests (fake LLM, Slack, GitHub and Jira; real git and a real local HTTP
server). Not yet done at the time of version 2.0:

- a card from end to end with a real LLM;
- the workflows on a real runner, and the suite on Linux (the CI job exists; its first run is pending);
- Slack, GitHub and Jira against the real services - including the intake (boards, account ids, history of a card)
  and the notices on the card, added in 2.16;
- the Codex, Copilot and Antigravity drivers against the real tools, including how each reports a reached limit;
- the acceptance tests stage (2.9) with a real LLM and on a real runner - there, the repositories of `depends_on` must
  sit next to the code or start from images.

Known limits: `jarvis-test` (automated tests of the card between the agent review and the person's review) is only a
placeholder workflow; the Slack bridge uses the Events API (no Socket Mode); an answer is accepted only while the card
waits for one; the intake reads Jira boards and GitHub Projects boards (a company whose cards are GitHub issues and
has no board starts its cards by command or by the bridge), and an execution of the intake works on one card at a time.
