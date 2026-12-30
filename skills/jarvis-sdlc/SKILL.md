---
name: jarvis-sdlc
description: Jarvis IA unattended SDLC flow - takes one Jira card through the jarvis-dev flow without a terminal, driven by a Python orchestrator (sdlc_run.py) that calls an LLM tool (Claude Code, Codex, Copilot, Antigravity) one stage at a time and runs the same deterministic gates of jarvis-dev between stages. Planning (Constitution, Specify, Plan) keeps people in the loop - every doubt becomes a question to a person - and development only starts after a named approver gives the OK; from there Tasks, Execute, Validation, the acceptance tests, push and Delivery run without questions, taking the recommended decision and listing it in the pull request and on the card. Use to plan a card with the team, record an approval, run or resume the unattended development of an approved card, or see its status. Triggers - "jarvis-sdlc", "sdlc plan", "sdlc run", "sdlc status", "roda o card sem intervenção", "run the card unattended", "aprova o card", "approve the card". Do not use for interactive development with one confirmation per stage (use jarvis-dev) or for system documentation (use jarvis-docs).
metadata:
  version: "2.21"
---

# jarvis-sdlc - one card (Jira or GitHub issue) through the flow, without a terminal

**Version:** 2.21

Request: $ARGUMENTS

This skill does not conduct the flow: the orchestrator does. Your part is to run the command the person asked for and report its result. The orchestrator is `<jarvis-root>/scripts/sdlc_run.py`, where `<jarvis-root>` is the folder two levels above the directory of this file (the one that contains `scripts/` and `skills/`).

## What the person can ask

| Request | Command |
| ------- | ------- |
| Plan a card with people in the loop | `python3 <jarvis-root>/scripts/sdlc_run.py plan <KEY> --company <id> --root <repository>` |
| Answer the pending question of a card | `python3 <jarvis-root>/scripts/sdlc_run.py answer <KEY> --company <id> --text "<answer>" --by "<who answered>"` |
| Record the OK of an approver | `python3 <jarvis-root>/scripts/sdlc_run.py approve <KEY> --company <id> --approver "<name>" --reference "<link or id of the OK message>"` |
| Run the unattended development of an approved card | `python3 <jarvis-root>/scripts/sdlc_run.py run <KEY> --company <id> --root <repository>` |
| Have agents review the card's pull request, with fix rounds | `python3 <jarvis-root>/scripts/sdlc_run.py review <KEY> --company <id> --root <repository>` |
| Close a card after its publication | `python3 <jarvis-root>/scripts/sdlc_run.py close <KEY> --company <id> --root <repository>` |
| List the cards that stopped for lack of a credential | `python3 <jarvis-root>/scripts/sdlc_run.py pending --company <id> --root <repository>` |
| Continue a card that stopped | `python3 <jarvis-root>/scripts/sdlc_run.py resume <KEY> --company <id> --root <repository>` |
| See where a card is | `python3 <jarvis-root>/scripts/sdlc_run.py status <KEY> --company <id> --root <repository>` |
| Pick the cards of the company's board and read the answers written on the cards that stopped (the intake) | `python3 <jarvis-root>/scripts/sdlc_run.py intake --company <id>` (every company with the intake on: `--all`; one card: `--key <KEY>`; nothing done, only shown: `--dry-run`) |

The company is mandatory in every command: the Jira credentials and the artifacts directory are per company. This flow reaches Jira through the REST API with the company's token, never through the Atlassian MCP of the tool (its scripts run on a runner, with no signed-in user): do not offer the MCP as a substitute for a missing token here. **Cards in GitHub Issues:** for a company with `tracker = "github"` the card is an issue, key `GH-<number>` (`#123`, `owner/repo#123` and the issue URL are accepted and become `GH-123`); it is read and moved with the company's token (`JARVIS_GITHUB_TOKEN_<ID>`), the statuses are the columns of the company's GitHub Projects board (`github.project`, `sdlc.github_status`) or, without a board, labels (`sdlc.github_labels`), and `close` closes the issue. A column, a label or a comment on the issue never approves a card: only `approve`, with a person of `sdlc.approvers`. The intake of such a company reads its board: a rule names the assignee (login or `me`) and the column, only the comments of the repository's owners, members and collaborators count, the approvers are GitHub logins and the prefix is `/jarvis`. When the person did not name it, list the companies with `python3 <jarvis-root>/scripts/jarvis_company.py list --root <repository>` and ask which one.

## Rules

1. **Never run the stages yourself.** Do not write the spec, the tasks or the code of the card in this session: run the command and let the orchestrator call the tool for each stage. The gates between stages are what make the result trustworthy.
2. **Never record an approval on your own.** `approve` is run only when a person told you, in this conversation, who approved and where the OK message is. The name and the reference go exactly as given. A refused approval (`result=REFUSED`) is reported, never worked around.
3. **Never answer a pending question for the person.** `answer` carries the words of a person; when the question is open and nobody answered, show the question and stop.
4. **Every execution reports where people will see it.** With Slack configured for the company, `plan`, `run` and `resume` send a start and an end message to the card's thread. With Slack turned off (`sdlc.slack.enabled: false`) or not configured, nothing is sent to Slack and every stop that needs a person (a question, the planning waiting for the OK, a failure, the usage limit) is written as a comment on the card, saying how to set it going again. A card never stops in silence. `--offline` (no Slack, no Jira, no artifacts repository) is for a local test only: use it only when the person asked for it.
5. **Read the result from the last line**, never from the amount of output: `status=<STATUS> key=<KEY> ...`. Do not pipe the command through `tail`, `head` or `grep`: the exit code would be lost.
6. **The intake carries what people wrote on the card, nothing else.** `intake` picks a card only when it meets a rule of the company (board, assignee and column, the three together) and acts on a stopped card only by a comment that starts with the company's prefix (`@jarvis` by default) or by an approver moving the card; who approves is checked by the Atlassian account. Never write such a comment on a card yourself, never move a card to the approved status, and never widen a rule to make a card be picked: when the intake picks nothing, show `intake --dry-run` and the rule. Its last line is `result=<OK|LIMIT|ERROR> companies=<n> picked=<n> replanned=<n> answered=<n> approved=<n> resumed=<n> ignored=<n> feedback=<n>`. The same execution collects the review comments of the pull requests the flow opened and turns them into lessons on the cheaper model (`pr_feedback.py`, `sdlc.intake.feedback`); a guideline suggestion it leaves stays pending for a person - never apply one to the project memory yourself.

## Reporting the result

| `status=` | Exit | What to tell the person |
| --------- | ---- | ----------------------- |
| `DONE` | 0 | The link of the pull request (`pr_url` in `status --json`), the result of its CI (stage `ci`: green, no CI, or handed over by a person with a red one), the stages that ran, the tool used, and the features that ran in reduced mode (`reduced`) and the tasks that were developed without a failing test first, each with its reason (`no_red` of the stage `execute`). The decisions the development took by itself (`autonomous_decisions` in `status --json`, also listed in the pull request and on the card) and what they left open (`open_items` - the pull request then stays a draft). The pull request is never merged by the flow: its review is a person's |
| `AWAITING_APPROVAL` | 11 | Planning finished: show the paths of the spec and of the plan, and say that an approver must give the OK. With `stop=card-not-ready`, list the reasons printed |
| `NEEDS_INPUT` | 10 | Show the question and its options exactly as recorded (`status --json`, field `question`). The stops of the publication: `base-conflict` (the branch conflicts with the base of the pull request), `push-forbidden` (the card's branch is main/master: never published) / `push-account` (the remote is not of the company's owners, `pr.owners`) / `push-protected` / `push-rejected` / `push-moved` / `push-blocked` (the push was refused: the question says what a person has to fix, and no answer unlocks it - any answer runs the same push again), `ci-red` (the CI of the published commit is still red after the fix rounds), `ci-pending` (still running after `ci.timeout_s`), `ci-none` (no CI with `ci.required`); "proceed" accepts, any other answer is one more try. Only `ci-none` and the refused pushes stop a card in the development when `sdlc.run_decisions` is `autonomous` (the default); `base-conflict`, `ci-red`, `ci-pending`, `review-rounds`, `acceptance-rounds` and a guardrail FAIL stop it only with `ask` |
| `FAILED` | 1 | The stage, the reason (`error`) and `stop`. With `limit=true` (exit 12), every subscription and every API key of the providers of `agents.order` reached its usage limit. With `stop=artifacts-sync`, the artifacts repository could not be read or written. With `stop=branch`, the card's branch (or its worktree) could not be prepared. With `stop=review-tool`, `sdlc.review.independent_tool` found no provider that wrote none of the card's code. With `stop=autonomy-loop`, a stage of the development kept asking after 3 of its questions were answered with their recommendation: show the question in `error`. With `stop=main-moved`, an agent stage put the card's work straight into main/master; with `stop=pr-merged`, an agent stage merged the card's pull request - Jarvis never does either (the merge is always a person's): a person undoes it and decides, no new attempt runs |

On a runner the same commands are started by the workflows of `<jarvis-root>/setups/github/` (see its `README.md`), through `scripts/sdlc_ci.py`.

Details of the flow, of the result files and of each stage: [references/contract.md](references/contract.md), [references/policy.md](references/policy.md) and `references/stages/`. Those files are the instructions the orchestrator gives to the tool in each stage; you do not need to load them to run a command.
