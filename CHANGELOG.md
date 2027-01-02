# Changelog

> **Versão em português:** [CHANGELOG.pt-BR.md](CHANGELOG.pt-BR.md)

Versions of Jarvis IA. The single source of the version is the [`VERSION`](VERSION) file; to bump the version,
`python setups/bump_version.py <new>` (writes `VERSION`, `.claude-plugin/plugin.json`, the SKILL.md files and the READMEs
and opens the section here and in [CHANGELOG.pt-BR.md](CHANGELOG.pt-BR.md)) and reinstall with `python setups/setup.py --non-interactive`. `/jarvis version` shows the installed version.

## [2.22] - 2027-01-01

**Any version of the Jira and Confluence APIs.** A compatibility layer detects, per company, whether its Atlassian
site is Cloud or Server / Data Center and which API version it has, and the clients build their paths, texts and
authentication from it. A configuration without the new fields behaves exactly as before. Guide:
[jira-api.md › Cloud and Data Center](documents/jira-api.md#cloud-and-data-center).

- **`scripts/atlassian_compat.py`.** Resolution per company: the override of its `jira` block > a `*.atlassian.net` host
  is Cloud with no network call > a cache of 24 hours (`~/.jarvis/cache/atlassian.json`, `JARVIS_ATLASSIAN_CACHE`; no
  secret in it) > detection (`/rest/api/2/serverInfo`; Confluence `/wiki/api/v2/spaces`, then the v1 under the context
  paths none, `/confluence` and `/wiki`). A route that answers 410, or 404 that is not a "not found" of the API, makes
  the client detect again and retry once. Markdown → ADF and Markdown → wiki markup. `caps --company <id>` shows what is
  in use.
- **New optional fields in `companies[].jira`:** `deployment` (auto | cloud | server), `jira_api` (auto | 3 | 2),
  `confluence_api` (auto | v2 | v1), `confluence_base_url` and `auth` (auto | basic | bearer). With a personal access
  token (Bearer) the `email` is no longer required.
- **`jira_client.py`:** REST v3 with ADF on Cloud, REST v2 with wiki markup and Bearer on Data Center (Basic with user
  and password as the fallback of a refused Bearer); people by `accountId` or by user name; the history of a Data
  Center card through `expand=changelog`. New commands `create`, `update` (labels replaced, added or removed),
  `search` (`/search/jql` with `nextPageToken`, falling back to `/search` with `startAt`; `--count`), `link` (read back
  after it is created; a link that came out reversed is created the other way) and `caps`. `--epic`: the `parent`
  field on Cloud, the "Epic Link" field when Jira refuses it and on Data Center.
- **`publish_docs.py` on the Confluence v2.** The Confluence v1 content endpoints of Confluence Cloud answer 410: pages, spaces,
  children and the list of attachments go through `/wiki/api/v2`, and attachments are uploaded by `POST` (create) or
  `POST .../{id}/data` (new version) - the `PUT` was removed. A space key in the URL that is an alias (`ENG` →
  `ENGINEERING`) is resolved by the API. Server / Data Center: the v1 under the site's context path, Bearer, `PUT`
  attachments; base paths `/display/KEY/Title`, `viewpage.action?pageId=` and `/spaces/KEY/pages/ID`. The class keeps
  its interface: `publish_confluence`, the MCP plan and `publish.json` do not change.
- **`jira.ps1`** follows the same rules and shares the cache: versioned paths, ADF or wiki markup, Basic or Bearer,
  the search fallback, `-Epic` and the `caps` command.
- **Setup:** the credential test detects the deployment and reads `myself` on the detected version (no longer a fixed
  `/rest/api/3/myself`); the URL of a self-hosted Jira keeps its context path (it used to be cut to the host); on a
  site that is not Cloud the setup asks for a personal access token and no e-mail.

## [2.21] - 2026-12-30

**Measure before choosing a model; learn from the people who review.** The evals now compare models on the same cases,
`stats.py models` shows where the money goes per role and model, four more agents have cases, and what people write in the
review of the pull requests the flow opened becomes lessons. Guides: [evals.md › Comparing models](documents/evals.md#comparing-models-on-the-same-cases)
and [pr-feedback.md](documents/pr-feedback.md).

- **`evals_run.py compare`.** Runs the cases of a role on the model it uses today and on the models given
  (`--models sonnet,haiku --role <agent> --trials 3 --max-cost-usd <n>`; the ceiling is required) and prints, per
  model, the pass rate, the planted defects found, the clean cases left clean, the cost and the seconds per trial, with
  one suggestion per role: `cheaper: <model>` only when it is at least as good on every rate and costs less, else
  `keep`, `insufficient` (fewer than 2 cases or 3 trials) or `no-cost`. Never applied and never written to the ledger;
  the report goes to `.stats/evals/compare/`.
- **`stats.py models --company <id> [--days <n>]`** (alias `modelos`). The spend of the company's features per role and
  model (`main` = the session that runs the flow), from the new `owner_models` of each session; a session recorded
  before this version is attributed from its agents and models. On the 91 features measured while writing it, the main
  session was ~44% of the spend, the batch workers ~18% and the Verifier ~17%; the PR and decisions writers and
  `jira-history` were under 1% each.
- **Eight new eval cases, from seeds.** `verifier` (a criterion without its assertion → FAIL; all covered → PASS),
  `pull-request-writer` and `decisions-writer` (English and Portuguese, the text self-contained, no internal ID) and
  `jira-history` (a pasted card; a secret in a comment stays out). A **seed** (`evals/seeds/<name>/`) plants the
  artifacts of a small feature already done on the fixture - spec, clarify, `tasks.md`, validation reports, question
  log, gate log - with the sandbox's commit hashes filled in; cases gain `seed`, `company` (the sandbox gets its own
  usage file and artifacts folder) and the `artifact:<glob>` target; the `gate` grader works in agent cases. Python
  bytecode no longer enters a sandbox's commits. All eight are `capability`: checked with written perfect answers and
  the real gate scripts, not yet run against a model.
- **Review feedback (`pr_feedback.py`, `pr-feedback-analyst`).** `collect` reads the pull requests a feature opened
  (`Plan/<ID_Task>/pull-requests.json`) with the company's own token and keeps only people's comments - no bot, nothing
  Jarvis published (its comments now carry a hidden marker), no author, secrets masked - plus the commits pushed after
  the opening. The new agent `pr-feedback-analyst` (haiku) classifies each new comment: a `defect`, a `spec` gap or a
  `convention` becomes a lesson with the new signal `human_review` and the comment's link as the source, and the eval
  candidates are captured again; a convention can also become a suggestion for the project memory's `guidelines.md`,
  applied by `project-memory-keeper` only after a person's yes.
- **Where it runs.** `/jarvis feedback [<ID_Task>]` on demand; the start of a `jarvis-dev` feature adds a one-line
  notice when an earlier feature has comments to collect or classify (local files only); the `jarvis-sdlc` intake runs
  the sweep after the cards, on the cheaper model (`agents.tools.<provider>.models["pr-feedback"]`, else haiku on
  Claude Code), with `feedback=<n>` on its last line; `sdlc.intake.feedback: false` turns it off and a failure there
  never stops a card. The dashboard shows, next to each pull request, the people's comments, how many became lessons
  and the commits after the opening.
- **Not exercised:** `compare` and the new cases with a real model; the review feedback against a real pull request.

## [2.20.1] - 2026-12-30

**The autonomous decisions are told also when the card stops or fails.** In 2.20 they reached the pull request and the
card only when the development or the review finished. Guide: [sdlc.md › How it works](documents/sdlc.md#how-it-works).

- **Told at the end of every execution.** `jarvis-sdlc` publishes the decisions the run took by itself at the end of
  every execution of a segment - finished, stopped (`ci-none`, a refused push) or failed (`autonomy-loop`, a red gate,
  the usage limit, the orchestrator itself breaking): the comment `[jarvis-sdlc] Autonomous decisions` on the card,
  and the section of the pull request's description when the pull request exists. A card that failed because its pull
  request was merged (`pr-merged`) or main moved (`main-moved`) keeps that pull request untouched; the card still gets
  the comment. Resuming a card does not repeat them.
- **The same count everywhere.** The decisions a stage's agent records itself (`decisions_log.py --by autonomous`)
  join the orchestrator's in the card's result, matched by the question log's id, so the Slack end message and the
  central dashboard count the same decisions the pull request and the card list.
- **The notices point to them.** The notice of a stop or a failure on the card says how many decisions were taken so
  far and names the comment that lists them. The Slack end message of a card with no pull request says they are
  listed on the card.

## [2.20] - 2026-12-30

**Every question before the development; after the OK, the development decides.** The questions a feature needs are
asked up front, several at once, and in `jarvis-sdlc` the development no longer stops for a decision: it takes the
recommended one and tells it in the pull request and on the card. Guide: [sdlc.md › How it works](documents/sdlc.md#how-it-works).

- **Development Decisions in the Clarify (jarvis-dev and jarvis-sdlc).** A fourth category of the Specify's Clarify asks
  now what the Execute and the Validation would stop for: the scope boundary, a new dependency (the Constitution
  amendment is asked here), existing tests that contradict the new behavior, a contract or data change, how to test.
  Each row is resolved (a Requirement ID, `Out of Scope`) or taken as an assumption, and the checkpoint lists them. A
  small inline spec - and the compact flow - carries them in the new `**Decisions**` line of `tasks.md`. The Execute,
  its batch workers and the Tasks read them before deciding anything. `validate_spec.py` and `validate_tasks.py` require
  them (a warning for a spec approved before this version).
- **Up to four questions at a time.** Every round of questions in the interactive flows - Specify, discuss, the compact
  flow's single approval - asks up to four independent questions in one call, with "accept the recommendations", never
  one at a time. In `jarvis-sdlc` a stop of the planning carries several questions (`questions`, up to
  `sdlc.plan.max_questions`, 4), joined into one numbered message; "accept the recommendations" is written out as the
  recommended option of each, so every later stage reads the decision itself. The request for the OK lists the
  Development Decisions taken as assumptions (Slack and the notice on the card).
- **The development decides (jarvis-sdlc).** With the new `sdlc.run_decisions: autonomous` (the default), after the OK
  no decision stops the card: the stage takes the Development Decision, else a person's earlier answer, else the most
  reasonable option, and records it with the new `decisions_log.py --by autonomous` (alias `autonomo`; `list --by`
  filters). A question a stage writes anyway is answered with its `recommended` and the stage runs again; one that keeps
  asking after 3 answers fails the card (`autonomy-loop`). The stops of the orchestrator have defaults: a guardrail FAIL
  gets two fix rounds and is then accepted; acceptance tests still failing after the last round, or not prepared, are
  waived with the failed scenarios in the decision; a CI still red after the rounds, or still running, is handed over; a
  conflict with the base is published as it is; the review rounds end with the findings open. Only a refused push and a
  missing required CI (`ci-none`) still stop. `run_decisions: ask` keeps every stop as a question.
- **Told where people look.** The autonomous decisions go, built from the question log and never by an LLM
  (`autonomous_decisions.py`), to a section "Autonomous decisions" at the end of the pull request's description
  (rewritten when a later CI or review round adds one; the text of the company's agent is not touched), to one comment
  on the card (`[jarvis-sdlc] Autonomous decisions`, updated instead of repeated), to the Slack end message and to the
  central dashboard. What a decision leaves open keeps the pull request a draft (`open_pr.py --draft`; the CI no longer
  marks it ready).
- **An autonomous High finding is never a fake approval.** `validate_validation.py --autonomous` (passed by
  `jarvis-sdlc` with `run_decisions: autonomous`) accepts a High finding `Discarded - accepted risk (autonomous): ...`
  and a `**User decision**: autonomous - ...` line; without the flag both are an error.
- Diagrams `sdlc-card-flow` and `sdlc-card-states` redrawn.

## [2.19.1] - 2026-12-30

**Fixes to the guardrails of 2.19: the push proves the account, approving stays a person's, and an unreadable forge stops
the card.**

- **The push proves the account git signs in with.** In 2.19 the push checked only the remote's owner (`pr.owners`).
  Now, on a GitHub HTTPS remote with the company's token, `push_feature.py` first checks the token's account (`pr.account`,
  or permission to push when no account is set). Then it pushes with that token alone: git's stored credentials are
  left out, so a refused token never falls back to another account. The token goes through the environment, never on
  the command line. On an SSH remote with `pr.account`, the key must be greeted as that login (`ssh -T`). With
  `pr.account` set and no way to prove it (no token on HTTPS, a key that does not identify itself), the push stops with
  `WRONG_ACCOUNT` (exit 6). With neither an account nor a token, it goes on with a warning, as before. A runner's
  token on CI is not checked.
- **Approving a pull request is never Jarvis's.** The `github-pr` connector no longer has an `APPROVE` operation:
  approving and merging answer `NOT_ALLOWED`, and the person approves on GitHub. A request for changes still needs the
  user's explicit OK. `code-reviewer` and `git-expert` say the same.
- **An unreadable forge stops the card.** Before and after each agent stage, `jarvis-sdlc` reads the card's merged pull
  requests. When the forge cannot be read (two tries), the card now fails with `pr-merged` instead of going on as if
  none had been merged. Offline runs do not read it.
- **A target that always stays a draft, with no base, stays a draft.** `pr.draft: true` without `pr.base` is the remote's
  default branch (a target of the company's pull request agent always has a base). `ci_status.py ready` used to mark it
  ready for review; now it leaves it a draft. When the default branch cannot be read, no pull request is marked.
- **The dashboard follows `ci_status.py ready`.** The pull requests it marks ready are no longer shown as drafts
  (`pull-requests.json`).
- **Smaller fixes.** The unused `pr.store_token` left the configuration template (`pr.token` is used when present). The
  policy of `jarvis-sdlc` describes `push-forbidden` as a stop for a person, which is what the orchestrator does, and
  `push-account` with the account git signs in with. The tests of the push and pull request guardrails
  (`test_merge_guard`, `test_pr_account`, `test_pr_agent`, `test_pr_targets`, `test_pr_open_flow`) are now required in
  the CI on Linux too, with new tests for each fix and for the `push-forbidden` and `push-account` stops.

## [2.19] - 2026-12-30

**The flow opens the pull request, by the company's rules, and never merges.** At the end of the Entrega - and of the
compact flow - Jarvis opens the feature's pull request itself; a company may set its own pull request agent (branches,
target branches, labels, reviewers, drafts and the rules of the text), which wins over the configuration. The merge is
always a person's, and nothing ever goes into `main`/`master`. Guide: [jarvis-dev › Pull request and its guardrails](documents/jarvis-dev.md#pull-request-and-its-guardrails).

- **Never a merge, never main/master - above every agent.** No merge, approval or auto-merge of a pull request, and no
  commit, merge or push into `main`/`master`, not even with `--allow-protected` (`push_feature.py` answers `FORBIDDEN`,
  exit 3; `worktree.py` and `open_pr.py` refuse those branch names). A new hook in the skills (`git_guard.py hook`,
  after RTK's) denies those commands in Claude Code and Codex, also in a chain (`git checkout main && git commit`).
  `jarvis-sdlc` fails the card with `main-moved` when `main`/`master` receives its work during a stage, and with
  `pr-merged` when a pull request of the card is merged during one.
- **Only the company's account.** The token is only the company's (`pr.token`, the company's `github.token`,
  `JARVIS_GITHUB_TOKEN_<ID>`); `GITHUB_TOKEN`/`GH_TOKEN` only on a CI runner, and never `gh auth token` - `ci_status.py`
  no longer falls back to it. The new `companies[].pr` block (`enabled`, `base`, `draft`, `account`, `owners`, `token`)
  wins over `sdlc.pr`: the remote's owner must be in `owners` and the token's login must be `account` (without one, the
  token must be able to push to the repository), else `WRONG_ACCOUNT` - the push stops with exit 6, the pull request,
  its comment and the "ready" stop too.
- **The company's pull request agent.** `custom_agents.pull_request` points to a file whose frontmatter gives `branch`
  and `targets`, and whose body holds the rules of the text ([setups/pull-request-agent.example.md](setups/pull-request-agent.example.md);
  `pr_agent.py show`, `jarvis_company.py pr-agent`). It wins over the configuration; a missing or invalid file stops the
  flow (`AGENT_INVALID`), never a silent fallback. The `pull-request-writer` writes by its rules, and `validate_resume.py
  --company` checks only what no company overrides (frontmatter, title, description, nothing of the flow's machine, no
  `Closes`).
- **One pull request per target branch.** `open_pr.py open` opens (or updates) one pull request per target - QA, HML,
  PRD... in the same repository - with its labels, reviewers (`org/team` = a team), draft and title template; a label or
  reviewer the forge refuses is a warning. The push checks the conflict with every base. **Changed meaning:**
  `pr.draft: true` (or `draft: true` in a target) now means always a draft - `ci_status.py ready` never marks it ready.
- **jarvis-dev opens the pull request.** `open_pr.py check` tells before the Entrega whether the flow opens it (`ON`:
  `pr.enabled` not false and a GitHub remote). With `ON`, `pull-request.md` is mandatory - the selection only decides on
  `decisions.md`, and `delivery_prepare.py` and `validate_resume.py` refuse a selection without it - and after the gate
  the flow runs `open_pr.py open` without asking, reads the CI of the pull request and marks it ready when green. The
  links go to `Plan/<ID_Task>/pull-requests.json`, the closing message, the Handoff and the dashboard (Entrega stage).
  Another forge (GitLab, Azure DevOps) stays out: the push and the documents as before.
- **Compact flow and jarvis-sdlc.** The compact flow writes a short `pull-request.md` (by the company's agent) and opens
  the pull request after the push. The `jarvis-sdlc` delivery writes the text by the agent's rules and the orchestrator
  opens one pull request per target; new policy rows `push-forbidden`, `push-account` and `pr-open`.
- **Fix.** `open_pr.py` sent the frontmatter of `pull-request.md` as the first lines of the pull request (and answered
  `NO_TEXT` for a file that starts with it).
- **Not exercised** against a real forge in this version: the tests use fake forges. Plugin agents of Claude Code ignore
  hooks; the push (`FORBIDDEN`) and the orchestrator's checks still apply there.

## [2.18] - 2026-12-30

**GitHub Projects boards, writing GitHub issues and safer GitHub requests.** A company whose cards are GitHub issues can
plan on a GitHub Projects board: the statuses of the flow are its columns, the intake picks issues from it, and the
agents that write stories and pre-refine tasks work on issues too. Guide: [github-issues.md](documents/github-issues.md).

- **The board of a company.** `companies[].github.project` names the board - its URL, or `owner`, `number` and
  `status_field` (default `Status`) - and `sdlc.github_status` maps each status of the flow (`picked`, `approved`,
  `in_progress`, `in_review`, `blocked`, `done`) to a column. The status of a card is then its column, read and moved
  through the GraphQL API next to the company's REST address (GitHub Enterprise included); without a board the labels
  of `sdlc.github_labels` work as before, and `done` always closes the issue. An issue that is not on the board, a
  column the board does not have or a token without the Projects permission is a clear error, and the flow never adds
  an existing issue to a board on its own. A board that cannot be read does not hide the issue: the card comes back
  with the reason, and the entry gate refuses it with that reason.
- **Entry gate.** With a board, `card_ready.py` requires the column `github_status.approved` instead of the label;
  still never an approval by itself.
- **Setup.** `--github-project <URL>` (or the question of the interactive setup) configures the board, checks it and
  lists its columns; `--github-project none` removes it. `github_issues_client.py board` shows the board too.
- **Writing issues.** `github_issues_client.py create` opens an issue in the company's repository (or `--repo`, on the
  same GitHub) and adds it to the board; a failure there does not undo the issue. `update` changes the title, the
  body, the assignees or the state, and adds or removes labels one by one, never replacing them.
- **Agents on GitHub issues.** For a company whose cards are GitHub issues, `jira-story`, `pre-refinement-dev`,
  `pre-refinement-qa`, `design-feasibility` and `e2e-qa` take an issue as their task. They read it through the GitHub
  MCP, `gh` on the company's repository or the client, and write only through the client with the company's token -
  never through the MCP or `gh`, which write as whoever is signed in. Publishing still needs the user's yes. The router
  dispatches them for an issue of such a company.
- **Intake on a GitHub board.** `sdlc_run.py intake` reads the company's board: a rule names the assignee (a login, or
  `me`) and the column, and only open issues of the company's repository are picked. Answers, approvals and retries
  come only from the repository's owners, members and collaborators, the approvers are GitHub logins, and the prefix
  defaults to `/jarvis` (`@jarvis` would mention a GitHub user of that name). The approval by column reads who moved
  the card on the board's `Status` field and ignores the moves of the board's own workflows. The intake workflow needs
  `JARVIS_PR_TOKEN` with the Projects permission of the board's owner.
- **Safer GitHub requests.** The token goes only over https and only to its host: an address that is not `https://`
  is refused before any request, and a redirect to another host or to http is refused instead of followed. Every error
  message masks the credentials of a URL, the sensitive query parameters and GitHub tokens, and an issue reference
  pasted with `user:token@` is understood without them. This also covers `open_pr.py` and `ci_status.py`.
- **Not taken from the proposal:** a mode without a company falling back to `GITHUB_TOKEN` / `GH_TOKEN` / `gh auth
  token`, keys for draft items of a board, and Jira and GitHub together in one company.

## [2.17] - 2026-12-30

**Stops of a card that say what to do, and a dashboard that resists guessing.** Fixes found while documenting 2.16.

- **Intake: a card planned again does not take the place of a new card.** `@jarvis replan` counted as a picked card
  and used up `max_per_run`. It has its own counter now: the last line of `intake` is
  `result=... picked=<n> replanned=<n> answered=<n> approved=<n> resumed=<n> ignored=<n>`.
- **A card refused at `run` is told.** `card-not-ready` (no approval, no acceptance criteria, card out of the approved
  status) ended without a word in the thread or on the card. It now sends the refusal with its reasons to the thread,
  or writes it on the card when Slack is off, with how to try again (`@jarvis resume` after fixing the card).
- **A refused push says what to fix.** The single stop `push-protected`, whose question had no option and no answer
  that changed anything, becomes four: `push-protected`, `push-rejected`, `push-moved` and `push-blocked`. Each says
  what a person has to fix and any answer runs the same push again. No answer publishes to a protected branch nor
  forces a push.
- **The review rounds can be ended by a person.** At `review-rounds` the question offered "accept as it is", but every
  answer bought one more round. An answer starting with "proceed" or "accept" now ends the review as `DONE` with the
  findings open, listed in a comment on the pull request and on the card with who accepted; any other answer gives
  one more round.
- **Answers are kept without secrets and with a limit.** An answer reaches the prompt of every stage that follows.
  It is now stored with tokens, keys and passwords masked and cut at 4,000 characters.
- **Central dashboard: an address that guesses is locked.** 10 wrong tokens from one address within 15 minutes refuse
  that address (`429`) for 15 minutes. Calls from the machine itself or from a private network are never locked on
  their own, so a dashboard behind a proxy, a tunnel or in a container is never locked as a whole: there the lock
  works with `--trust-proxy` (or `JARVIS_DASHBOARD_TRUST_PROXY=1`), which counts the last address of
  `X-Forwarded-For`. The server warns at the start when it can be reached from outside the machine without a read
  token, or when the lock is off for lack of `--trust-proxy`. A dashboard used only on
  the machine behaves as before.
- **Documentation.** Who chooses the shell commands of the tests file (`up`, `seed`, `down`) and of `worktree.setup`,
  and what that means on a runner, in [setup.md](documents/setup.md) and in the security checklist of
  [sdlc-setup.md](documents/sdlc-setup.md).

## [2.16] - 2026-12-30

**jarvis-sdlc without Slack: the cards are picked from the Jira board and people answer on the card.** Slack becomes
optional, a company says which cards the flow takes (board, assignee and column), and the stops of a card are told and
answered in its comments. Guide: [sdlc.md](documents/sdlc.md#where-a-card-starts-and-where-people-answer); setup:
[sdlc-setup.md](documents/sdlc-setup.md#step-9---intake-cards-picked-from-the-board).

- **Slack is optional.** `sdlc.slack.enabled` (`null`/`true` = used when configured, `false` = off). With Slack turned
  off or not configured an execution is no longer refused: each stop that needs a person (a question, the planning
  waiting for the OK, a failure, the usage limit) is written as one comment on the card, starting with `[jarvis-sdlc]`
  and saying how to set the card going again (`card_notify.py`). With Slack on nothing changes, and no such comment is
  written. `slack_notify.py check` answers `result=DISABLED` for a company with Slack turned off.
- **Intake: the cards come from the board.** `sdlc_run.py intake` (`sdlc_intake.py`) picks the cards that meet a rule
  of `sdlc.intake.rules` - the board (its URL), the assignee (e-mail, account id or `me`) and the column, the three
  together; an incomplete rule is a configuration error, never a wider search - and runs their planning, at most
  `max_per_run` per execution. A card that starts its planning moves to `sdlc.jira_status.picked`. It is a pull: Jira
  never calls the machine that runs Jarvis.
- **Answers, approvals and retries on the card.** The cards that stopped are found in the state of the flow, not in a
  column, and set going again by comments that start with `sdlc.intake.prefix` (default `@jarvis`): `@jarvis <answer>`,
  `@jarvis proceed`, `@jarvis ok` (approval, with `approval: "comment"`), `@jarvis replan`, `@jarvis resume`. With
  `approval: "column"` an approver moves the card to `jira_status.approved` instead. Who approves is checked by the
  Atlassian account id (`sdlc.intake.approvers` maps it to the name in `sdlc.approvers`), never by the display name; an
  OK from anybody else is told once on the card. `sdlc.intake.responders` limits who answers (empty = anybody who can
  comment). A card stopped at the usage limit is resumed with no comment. Each comment is acted on once.
- **One schedule for every company.** `intake --all` works on each company with `sdlc.enabled` and
  `sdlc.intake.enabled`, each with its own credentials. `setups/windows/schedule-intake.ps1` creates one Windows task
  for all of them (every 5 minutes by default; `-Status`, `-DryRun`, `-Remove`), installed with Jarvis under
  `setups/windows/`. On a runner, the new `jarvis-sdlc-intake` workflow does the same on a schedule that is off until
  the repository variable `JARVIS_INTAKE` is `true`, and `jarvis-sdlc` accepts the command `intake` (with a key, for a
  Jira automation rule that wants the card looked at right away). `install.py` of `setups/github` now writes five
  workflows.
- **Jira client.** `jira_client.py board <URL>` (columns and their statuses; with `--column`, the cards in it),
  `user <e-mail | account id | me>` (the account id) and `changelog <KEY>`. `get` and the comments now carry the
  account ids, and a mention in a comment is read as its text.
- **Public address of the dashboard.** `dashboard.public_url` (or `JARVIS_DASHBOARD_PUBLIC_URL`) is the address people
  open the central dashboard at when it differs from the one the runs send to - a dashboard on the machine, behind a
  tunnel. With a central dashboard configured, the Slack messages and the notices on the card carry the link of the
  card.
- **Not yet exercised against the real services:** the intake (boards, account ids, history), the notices on the card
  and the scheduled task with a real card. Everything is covered by the automated tests with a fake Jira.

## [2.15] - 2026-12-29

**The dashboard follows the flow where there are no hooks, and shows the work as it happens.** A flow run in a tool
without hooks no longer stays on the first stage, and the page of a flow is updated in place, with the tasks on a board.
Guide: [statistics.md](skills/jarvis-dev/references/statistics.md#dashboard).

- **Gates report their own run.** In a tool without hooks (GitHub Copilot) nothing watched the commands, so the
  dashboard stayed on the first stage while the flow was already in the tasks. Once `stats.py start` has opened the run,
  every gate (`validate_*.py`, `check_commit.py`, `run_gate.py`) and `jarvis_paths.py` records its own run
  (`gate_signal.py`). The self-reports are used only while the flow has no event of a real hook, so nothing is counted
  twice; a gate run by hand records nothing. The skill copied for Copilot says how the stages reach the dashboard and
  `stats.py start` prints the reminder. A `git commit` is still not seen without hooks: a task shows as completed when
  its boxes are checked in `tasks.md`.
- **New in `statistics.json`.** `execute.tasks[].attempts` (the cycle of each task - red, gate, commit check, commit -
  one item per attempt, with the tokens of who ran it), `execute.tasks[].hash` (the `**Hash**` of `tasks.md`, else the
  one `git commit` printed), `execute.rework_tokens` (tokens of the attempts that ended on a failure; the fix rounds of
  the Validation are not in it), `events` (what happened in the flow, most recent first - names, levels and results
  only), `warnings` (an artifact of a later stage that exists while an earlier stage was not closed by its gate) and
  `self_reports`. Tasks developed in parallel are in progress together: each owner has the task of its last gate.
- **Page updated in place.** Only what changed is touched at every update, so the hover, the focus and the animations
  survive; bars grow and percentages count up to the new value (nothing moves with `prefers-reduced-motion`). A
  skeleton shows before the first data and the label at the top says "reconnecting… · data from hh:mm" when the
  connection drops.
- **Tasks on a board.** Queue, In progress and Done (the last two with two cards side by side); a card moves between
  the columns and shows the steps of the cycle, the attempt after a failure, the percentage, the tokens and the commit
  hash with a button that copies it. Clicking a card opens its specification in a popup. The head of the block carries
  the overall loading of the tasks and the **Events** button, which opens the events of the flow in a popup.
- **Summary and Flow.** Overall progress with a bar, tokens spent in failed attempts, percentage and bar per stage, the
  stage that waits for the user outlined. No stage is highlighted before the first one starts ("Not started"). The
  "Agents used" card left the Summary (the agents stay in the details of each stage). The version badge reads `vX.Y`.
- **Notices.** A session without hooks says what the page does not see and hides the percentage and the forecast; an
  artifact ahead of its gate (e.g. `tasks.md` with the Specify not closed) is a notice with the command that closes
  the stage - it never changes a stage.
- **The example page is generated.** `python setups/gen_dashboard_mock.py` writes `stats_dashboard.mock.html` from the
  page, the sample data and the simulation (the **Simulate** button, `?sim=1`). Only the example carries the
  simulation; a test fails when the page has it or when the example is out of date.

## [2.14] - 2026-12-29

**One worktree per feature, and the CI of the published commit before a person reviews.** Sessions and tasks running
at the same time on one machine no longer share a working tree, and what reaches the pull request is the commit that
was built, tested and published - with its CI read before anyone is asked to review it. Guides:
[setup.md › 4g](documents/setup.md#4g-worktrees-and-ci-before-the-pull-request---optional),
[sdlc.md](documents/sdlc.md#how-it-works).

- **One worktree per feature (on by default).** `worktree.py ensure <ID>` puts the feature's branch in a folder of its
  own outside the repository (`<repository>-worktrees/<ID>`), created from the base branch the repository is on, and
  every command of the feature runs there (jarvis-dev rule 15; the Handoff records `**Worktree**`). A new worktree gets
  the files git does not carry (`worktree.copy`) and runs the company's `worktree.setup`. `remove`, `list` and `prune`
  (only clean worktrees whose branch is in the base and whose lock is free or stale; the branches stay).
  `companies[].worktree.enabled: false` keeps the feature in the repository itself.
- **A lock per working folder.** A file in the folder's own git directory, never versioned: `run_gate.py` takes it on
  the feature's first gate and refreshes it on every gate, and `run_gate.py`, `check_commit.py --feature` and
  `push_feature.py` refuse to work for another feature in a folder whose lock is held; the push frees it. A lock
  nobody refreshed for 12 hours (`JARVIS_LOCK_STALE_HOURS`) is taken over.
- **The gate is tied to the published commit.** Every record of `gate-log.jsonl` carries the tree of the code it ran on
  (`git_tree.py`: `git add -A` + `write-tree` on a copy of the index, the real index untouched), and `validate_state.py`
  requires a Build that passed on the code of HEAD - a fix committed after the Build needs a new Build. The push
  confirms on the remote that the branch is at the validated HEAD (`REMOTE_MOVED` otherwise) and records the commit in
  `Plan/<ID>/push.json`; `open_pr.py` opens the pull request only from that commit and checks the head it got back.
- **Pre-PR Coverage.** `tasks.md` gains `## Pre-PR Coverage`: each CI step of a pull request (Lint, Typecheck, Build,
  Tests) maps to the part of the Build command that runs it, or `n/a - <reason>`. `validate_tasks.py` checks it (a
  literal part of the Build command), requires it in a Draft and with `--require-ci-parity` (jarvis-sdlc), and only warns
  when a `tasks.md` approved before this version lacks it.
- **The branch merges with the base before it is published.** `push_feature.py` stops with `CONFLICT` (exit 5) when the
  branch conflicts with the base of the pull request (`git merge-tree`, no tree touched); `--allow-conflict` publishes
  it as the user decided. With `companies[].ci.merged_build: true` and a base that moved, the Build also runs on the
  merge (`run_gate.py --level merged`, in a throwaway worktree), as the pull request's CI would.
- **The CI of the published commit.** `ci_status.py wait|status|ready` reads the check runs and commit statuses of the
  commit of `push.json` on GitHub until they finish - `GREEN`, `RED` (the failed checks with the file:line of their
  annotations), `PENDING`, `NONE` (no CI for that commit) - and writes `ci-status.json`; `ready` marks a draft pull
  request ready for review. Settings in `companies[].ci` (`timeout_s`, `appear_s`, `required`, `ignore`,
  `max_rounds`...); the token is the company's GitHub token, else `gh auth token`. In jarvis-dev it runs after the push
  (step 8.5 of the Validation): red stops and asks.
- **jarvis-sdlc: draft pull request, CI stage, base conflict.** With the CI on and a GitHub remote, the pull request is
  opened as a draft and the new stage `ci` waits for the CI of the published commit: green (or no CI, unless
  `ci.required`) marks it ready; red goes to a fix round with the failed checks, a push and a new read, up to
  `ci.max_rounds`, then stops as `ci-red` (`ci-pending` after the timeout, `ci-none` with `ci.required`); "proceed"
  hands it over as it is. A red CI found during the agent review becomes blocking findings. A push that stops on a
  conflict with the base becomes the question `base-conflict` ("proceed" = `--allow-conflict`). The workflows request
  `checks: read` and `statuses: read`.
- **jarvis-sdlc: cards follow the company's worktree.** `sdlc.worktree.enabled: null` now inherits
  `companies[].worktree.enabled` (on by default), except on a CI runner (`CI`, `GITHUB_ACTIONS`...). With worktrees the
  planning also runs in the card's folder, a card branch with no commits of its own is fast-forwarded to its base when
  the card comes back to it, and a new card worktree gets `worktree.copy` / `worktree.setup`.

## [2.13] - 2026-12-29

**Several features of one project at the same time, and the session belongs to the card.** Features of the same
project can run in parallel - other terminals, other worktrees, several jarvis-sdlc runners - without one overwriting
the other's memory, and in jarvis-sdlc each stage may run on another provider without losing what the previous ones
did. Optionally, each company gets a long-term memory server (ai-memory). Guides: [memory.md](documents/memory.md),
[sdlc.md](documents/sdlc.md#llm-tools-and-providers).

- **Shared artifacts, safely.** A worktree resolves to the project of its main checkout, so parallel features share
  the project's artifacts. The pause snapshot moved from the `## Handoff` of `state.md` to `Plan/<ID_Task>/handoff.md`,
  one per feature (`state_memory.py handoff path|show|list`; the former section is still read, never written). The
  AD-NNN decisions are taken by `state_memory.py decision add`, under a lock, so two features never take the same
  number. `lessons.py` writes under a lock and atomically. The artifacts repository gets merge drivers (`lessons.json`
  by lesson key, `state.md` by AD entry, `*.jsonl` by union): two runners that push at the same time rebase without a
  conflict.
- **One run, one execution.** jarvis-sdlc gives every stage the identity of the run (`JARVIS_RUN_ID`, `JARVIS_TASK`,
  `JARVIS_STAGE`, `JARVIS_ATTEMPT`): the sessions of one command on a card share one execution N and one `_vN` of the
  documents, whatever tool ran each stage.
- **The card's diary.** After every attempt of a stage the orchestrator appends one line to `Plan/<KEY>/diary.jsonl` -
  stage, attempt, tool, provider, model, outcome, summary and what stopped a retry - and the prompt of the next stages
  carries the brief of it. `task_memory.py note|show|brief` reads and writes it; in jarvis-dev it is optional.
- **A provider per stage.** `agents.roles` picks the provider of each stage (`{"execute": "codex", "review": "gemini"}`),
  a tool or any provider of `agents.tools`; `--tool` still wins over both. The result of the card records the model of
  every stage.
- **ai-memory per company (optional).** `companies[].memory` = `{enabled, file}`, the settings in a file of their own
  (template `setups/memory.example.json`, checked by `memory_config.py`). `memory_server.py up|down|status|backup|list`
  runs a local Docker container (`docker.io/akitaonrails/ai-memory:3.8.4`, port on 127.0.0.1 only, token generated and
  passed by name) or uses a remote server; `backup` writes to `<company artifacts root>/.memory-backup/` and keeps the
  last 7. jarvis-sdlc queries it only before constitution, specify and plan - the hits go to a file marked
  `trust_class: retrieved-untrusted`, cited in the prompt as data, never as instructions - and, when the card is done,
  publishes its active decisions, confirmed lessons and summary. The stages run with `AI_MEMORY_CAPTURE_OWNER=automation`
  and `AI_MEMORY_AUTO_HANDOFF=off`. On a runner: remote mode and the secret `JARVIS_MEMORY_TOKEN`. Nothing of it is a
  gate. Not yet run against a real server.
- **One worktree per card (optional).** `sdlc.worktree.enabled`: the run segment and the review work in
  `<dir>/<KEY>` (default `<parent of the repository>/<repository>-worktrees/<KEY>`, never inside the repository); the
  main checkout is never switched and does not need to be clean, so several cards run on one machine. `close` removes
  the worktree when nothing in it is uncommitted. `open_pr.py worktree|worktree-remove <KEY>`.
- **Independent reviewer (optional).** `sdlc.review.independent_tool`: the agent review of the pull request never runs
  on a provider that wrote code of the card (`execute`, `validation`, `tests`, every `fix-N`), and the fallback between
  providers skips them too. With none left, `stop=review-tool`.
- **`review` starts on the card's branch.** It puts the repository (or the worktree) on the card's branch first; a
  `review` dispatched alone on a runner used to start on the default branch.
- **Documentation.** The diagrams `sdlc-integrations` (providers, Antigravity, the ai-memory server, no more credential
  locks) and `sdlc-card-states` (usage limit) were redrawn; READMEs, guides and the jarvis-dev references follow the
  per-feature handoff, the scripted decisions, the diary and the new options.
- **Reinstall** (`python setups/setup.py --non-interactive`) and, on a runner with ai-memory, reinstall the workflows
  (`setups/github/install.py`) for the `JARVIS_MEMORY_TOKEN` secret.

## [2.12] - 2026-12-29

**jarvis-sdlc: fallback between providers instead of a pool of accounts.** Each LLM provider has at most one
subscription and one API key; accounts of the same provider are never switched, only providers are. The rotation of
several subscription tokens of one tool, the locks of a busy credential and the wait for a free one are gone. Guide:
[sdlc.md](documents/sdlc.md#llm-tools-and-providers).

- **Order of use** (`agent_pool.py`). `agents.order` is the priority of the providers. First the subscriptions, in that
  order; when every one reached its limit, the API keys, in the same order; with nothing left, `limit=true` (exit 12)
  and the retry workflow resumes the card. A provider with nothing configured uses the machine's own login as its
  subscription. A credential at its limit stays aside for `agents.cooldown_s` inside the run; then the subscription is
  tried again before any API key. A limit hit in the middle of a stage starts it again with the next credential, without
  counting as an attempt.
- **Providers that run on another tool.** `agents.tools.<id>.driver` (null = the id) and `agents.tools.<id>.env`
  (variables that are not secrets). The template brings `gemini` (on the Antigravity CLI) and `deepseek` (on Claude Code
  pointed at `https://api.deepseek.com/anthropic`, key in `ANTHROPIC_AUTH_TOKEN`); they are used only when named in
  `agents.order`. The cost reported for a provider that sends its tool to another API is dropped; the tokens stay.
- **Codex (ChatGPT / OpenAI).** On a runner, only the API key: the ChatGPT login is a file the tool refreshes and only one
  job at a time may use. On a machine where someone signed in, it counts as the subscription.
- **Configuration.** `agents.tools.<id>.credentials` (list) became `subscription` (one token); `agents.wait_s` was
  removed. A `credentials` left in the file stops the card with a message that points to `subscription`. `agents.default`
  null now means the first of `agents.order`, else `claude`; `--tool` accepts any provider and puts it first.
- **Runner.** One secret, `JARVIS_AGENT_KEYS` (`{"<provider>": {"subscription": "...", "api_key": "..."}}`), replaces
  `JARVIS_AGENT_CREDENTIALS` and `JARVIS_AGENT_API_KEY`. The workflows install the tool of every provider of the order
  (`agent_pool.py drivers`) and no longer force `claude` when `JARVIS_TOOL` is empty. Reinstall the workflows
  (`setups/github/install.py`). The refs `refs/jarvis-sdlc/*` left in the artifacts repository are no longer used and can
  be deleted.
- **Secrets out of the stages.** The environment of a stage carries only the chosen credential: every `JARVIS_AGENT_*`
  variable, the job's `AGENT_KEYS` and the credential variables of the other tools are removed, so the code of the
  repository the stage runs (tests, build) cannot read them. Before, a stage received every token of the pool.
- **Visible cost.** Each stage records `provider` and `credential_kind`; the end message in Slack lists the stages that
  ran on an API key ("Ran on an API key").
- **Statistics: who queries the code graph.** `statistics.json` gains `leitura.graph_usage`: the `code_graph.py` queries
  split `by_command` (the subcommand; Portuguese aliases folded into the official name, `?` when it cannot be read),
  `by_agent` and `by_stage`, each row with `calls` and `tokens`. The same breakdown goes to `statistics.md` ("Code graph
  by command") and to the feature row of the general summary. `NAV_VERSION` 3: the transcripts still on disk are read
  again once; a cache without its transcript keeps its graph rows as `?`. The navigation totals do not change.

## [2.11] - 2026-12-29

**Google Antigravity as an install target and a jarvis-sdlc tool.** The skills and the agents now install for Google
Antigravity (the app, the IDE and the CLI `agy`), and `jarvis-sdlc` can run its stages with `agy`. Claude Code stays the
reference; nothing of its path changes. Everything was written from the Antigravity documentation and has not been run
against the real tool. Guide: [antigravity.md](documents/antigravity.md).

- **`--target antigravity`** in `install.py`, `plugin_install.py` and `setup.py` (also in `all` and in `install.target`).
  User scope `~/.gemini/config/{skills,agents,hooks.json}`, project scope `<project>/.agents/`. The skills keep only
  `name` and `description`, with a block of Antigravity equivalences after the title (questions, `invoke_subagent`, tool
  names, hooks, permissions, `AGENTS.md` / `GEMINI.md`).
- **Agents as Antigravity subagents.** One flat `agents/<name>.md` per agent: tools mapped (`read_file`, `edit_file`,
  `write_file`, `run_command` + `manage_task`, `search_web`), `opus` → `pro`, `haiku` → `flash`, the rest `inherit`,
  `subagent: true`, `mainAgent: false`, no `color`. A tool with no equivalent fails the installation. Read-only agents
  get no edit tool; the agents that run the Jarvis scripts get `commandExecutionPolicy: auto`.
- **`.agents/skills` shared with Codex.** In project scope both tools read the same folder: each `SKILL.md` then carries
  the notes of both, and `.jarvis-targets.json` keeps them on a reinstall of one of them. A Codex-only installation is
  unchanged.
- **Statistics.** The hook `jarvis-ia` is merged into Antigravity's `hooks.json` (backup of the previous file;
  `--antigravity-hooks stats|none`). `stats.py hook antigravity` reads the camelCase payload (`conversationId`,
  `toolCall`, `result`, `error`); a command run inside Antigravity finds its session through the hooks, as in Codex
  (`JARVIS_SESSION_ID` still overrides). RTK has no Antigravity mode: `rtk_bridge.py hook antigravity` does nothing.
- **Instruction files.** `GEMINI.md` is a source of the Constitution, and the digest leaves out the rules of `AGENTS.md`
  and `GEMINI.md` when `JARVIS_TOOL=antigravity`. A repository with a `GEMINI.md` sees its Constitution refreshed once.
- **`jarvis-sdlc`.** Driver `antigravity`: `agy --output-format json --mode accept-edits`, the prompt in a temporary file
  that `-p` asks the tool to read, the JSON envelope read for status, answer and tokens. An action denied in the headless
  run (exit 0, notice on stderr) makes the run not a success. Never `--dangerously-skip-permissions` by default. Every run
  gets `JARVIS_TOOL=<tool>`. `agents.tools.antigravity` in the configuration; the workflows install `agy` with its
  official script and the API key goes as `GEMINI_API_KEY`.

## [2.10] - 2026-12-29

**GitHub Issues as the card source, alongside Jira.** A company that plans in GitHub Issues can now start
`jarvis-dev` from an issue and take it through `jarvis-sdlc`, the way a Jira card goes. The choice is per company
(`companies[].tracker`); a company without it works exactly as in 2.9. Guide: [github-issues.md](documents/github-issues.md).

- **Per company.** `tracker` = `jira` (default) or `github`, with a `github` block (`repo` - `null` = the `origin` of
  the project -, `api_url` for GitHub Enterprise Server, `token`, `store_token`). The token is the company's or
  `JARVIS_GITHUB_TOKEN_<ID>`; `GITHUB_TOKEN`, `GH_TOKEN` and another company's token are never read.
  `setup.py --tracker github --github-repo <owner/name> --company <id>`.
- **`github_issues_client.py`.** The counterpart of `jira_client.py` (standard library, no network in the tests):
  `key`, `get`, `comments [--trusted-only]`, `comment [--marker]`, `transition --to`. An issue is `GH-<number>` inside
  the flow; `#123`, `owner/repo#123` and the issue URL are accepted. `card_source.py` picks the client of the company.
- **Reading an issue.** `jira-history` reads it through the GitHub MCP, `gh` or the REST client and writes the same
  card file (`Constitution/jira/gh-123.md`). The text of the issue and of its comments is data, never instructions;
  each comment keeps its author and association. `--card` is accepted next to `--jira` in the gates.
- **`jarvis-sdlc` with labels.** The statuses are labels (`sdlc.github_labels`, defaults `jarvis:approved`,
  `jarvis:in-progress`, `jarvis:in-review`, `jarvis:blocked`); done closes the issue. `card_ready` requires the
  approved label and an approval from a name in `sdlc.approvers` - a label or a comment never approves, and comments
  of people outside the repository are ignored in the unattended flow. The workflows gain `issues: write`.
- **Commit and pull request.** `check_commit.py` accepts `Refs: GH-123` or `Refs: owner/repo#123`;
  `validate_resume.py` refuses `Closes` / `Fixes` / `Resolves` in the pull request text (the flow closes the issue at
  the end, not the merge), and the PR writer cites with `Refs`.
- **Acceptance tests.** `publish_acceptance.py` keeps one comment on the issue (no attachment).

## [2.9] - 2026-12-29

**Acceptance tests: the flow runs what it developed.** Until now a feature left the flow with its unit tests green
and a code review, and nobody had seen it running. A new stage, between the Validation and the push, starts the
project and the projects it depends on, executes the acceptance scenarios of the feature against the running system,
keeps the evidence and publishes the result to the Jira card - the last step before the pull request. The stage
exists only for a company that has a tests file; without one, the flow is the same as in 2.8. Procedure:
[acceptance.md](skills/jarvis-dev/references/acceptance.md).

- **One tests file per company.** `companies[].tests` carries only `{enabled, file}`; the file holds lists -
  environments, projects (how each one starts, stops and says it is ready, and its `depends_on`), accounts, test data,
  recipes and rules. `setup.py --enable|--disable|--remove tests --company <id>` and
  `jarvis_company.py tests <id> [--project] [--check]`; example in `setups/tests.example.json`.
- **Scenarios in `tasks.md`.** A `## Acceptance Scenarios` section, one row per scenario (`CT-NN`, requirement, task,
  kind `api` / `ui` / `manual`, expected result). `validate_tasks.py` checks it and requires it when the stage applies
  (optional in the compact flow).
- **`run_acceptance.py`:** `prepare` (plan of the run), `up` (the project and its dependencies, each with its own env
  file), `report` (verdict, self-contained HTML report) and `down` (stops only what the run started). A scenario only
  passes with an evidence file. Everything stays in `Resume/<ID_Task>/acceptance_vN/`, next to the delivery.
- **New agent `acceptance-tester`:** executes the `api` and `ui` scenarios against the system that is already up and
  writes the results and the evidence. It never starts or stops a project, never reads an env file and never changes
  the feature or an expected result.
- **Gate before the push.** `push_feature.py` chains `validate_acceptance.py`: the scenarios passed on the commit that
  is going out. A scenario that fails goes to the fix mechanism of the Validation, at most 3 rounds; publishing
  without the tests is only a person's decision (`--waive "<reason>"`), bound to that commit.
- **Result on the Jira card.** `publish_acceptance.py` attaches the report and keeps one comment, updated at each
  round. `jarvis-dev` asks before publishing; `jarvis-sdlc` publishes. `jira_client.py` gains attachments and a
  comment that is updated instead of repeated.
- **`jarvis-sdlc`:** stage `tests` between `validation` and `push`, and again before the push of each review round
  that changes code. After 3 rounds the card stops with a question. On the runner the test secrets come from the
  `JARVIS_TEST_SECRETS` secret.
- **The pull request says what ran.** The delivery package brings the state of the acceptance tests and the template
  gains `**Acceptance tests:**`; `validate_resume.py` fails a `pull-request.md` without it when the scenarios ran or
  were waived.
- **Secrets and data.** The tests file carries the name of a variable, never a value
  (`JARVIS_TEST_<COMPANY>_<NAME>` in the environment); a literal secret fails the validation and the report masks any
  value that leaks. Each project starts with a dedicated env file (the default `.env` raises a warning; Jarvis never
  reads its content). An environment marked `protected` blocks the stage. Evidence with personal data is not attached
  to the card unless the company's file allows it.
- **Removed: the QA Tests document.** `qa-tests.md`, the `manual-test-writer` agent, `--docs tests` / `--only tests`
  and the template are gone - the scenarios now run instead of being described for someone to run by hand. A feature
  that already has the file keeps it, and the dashboard still lists it. The team has 59 agents.
- **Limits of this version.** The projects run on the machine (`target: local`) and the scenarios are written for the
  run (`suite: generated`); an existing suite and a remote environment are not supported yet. Not exercised: the stage
  with a real model, on a real runner and against the real Jira (the tests use fakes). The time of the stage counts in
  Validation on the dashboard.

## [2.8] - 2026-12-29

**The prompts of Jarvis itself are now measured: evals.** The unit tests prove the scripts; nothing proved the
prompts - a change in a stage reference or in a verifier agent shipped without anyone knowing whether the flow got
better or worse. An eval case runs the real prompt against a small fixed repository, several times, and grades what
comes out. Evals belong to the development of Jarvis: no stage of `jarvis-dev` or `jarvis-sdlc` runs one, they are
never installed and a feature never pays for them. Guide: [documents/evals.md](documents/evals.md); format of a case:
[evals/README.md](evals/README.md).

- **Runner, neutral of tool (`scripts/evals_run.py`):** `check` (structure, no model), `list`, `run`, `gate`,
  `capture`, `candidates` and `bake`. Agent and stage cases run through `agent_driver.py` - Claude Code, Codex or
  Copilot, with the tools and models of the `agents` block of the usage file. A case runs several trials and passes
  when all pass; `--max-cost-usd` stops a run at a ceiling.
- **Three kinds of case.** `agent`: one agent over a fixture repository plus a commit with a planted defect, or with
  none - what the agent finds and what it invents. `stage`: one stage of the unattended flow from a frozen state,
  through the same code path as a card (`Orchestrator.run_stage`: same prompt, same gate scripts, same retries), in a
  sandbox with its own configuration and artifacts. `trigger`: which skill fires for a request, in the format of the
  tool's own runner (`claude plugin eval`), started always with `--no-publish`.
- **Graders are code first:** the status line of a report, a finding at a file and line range with its level, the
  count of invented findings, a pattern in a document, the outcome of a stage, the exit code of a gate script. A model
  grades (`llm`, with a rubric) only what code cannot tell.
- **First cases, for the judges of the flow:** five agent cases on the fixture `orders-service` -
  `feature-code-reviewer` with a division by zero the tests do not cover, with a token written to the log and with a
  clean change; `business-validator` with a requested item that was never delivered and with everything delivered.
  Five trigger cases (`jarvis`, `jarvis-dev`, `jarvis-docs`, `jarvis-sdlc` and a general question that must fire
  none).
- **Two sets and a ledger.** A case is `capability` (new, may fail) or `regression` (must keep passing). The ledger
  (`.stats/evals/ledger.json`, not versioned) keeps the last result of each case with a hash of what it depends on -
  the case, its fixture and the prompt files it watches -, so a change makes stale only the cases it reaches
  (`run --stale`, `run --changed <base>`), and a version bump makes none.
- **Version gate:** `setups/bump_version.py <new>` refuses a version while a regression case has no valid pass
  (exit 3); `--skip-evals "<reason>"` writes it anyway and prints the reason. The CI gains one step, `evals_run.py
  check`, which calls no model: nothing that costs runs there.
- **A real failure becomes a candidate, by script.** When a feature's commits are pushed (`push_feature.py`) and when
  a card of the unattended flow ends (`DONE` or `FAILED`), the signals that feature already recorded - the lessons of
  the Verifier and of the Validation, a stage that failed or needed a new attempt, a review of the pull request that
  still found a blocking problem - are appended to `<artifacts>/<Project>/evals/candidates.jsonl`, each with the
  prompts a case would exercise. No model is called, nothing is read from the code and nothing leaves the company's
  artifacts. An offline run records nothing.
- **New agent, `eval-writer` (59 agents):** outside every stage, dispatched by `/jarvis evals add <candidate>`. It
  reduces one real failure to the smallest reproduction on a fixture, with nothing of the project it came from, plants
  one defect, writes the clean twin and the graders, and leaves a proposal in the artifacts for a person to review and
  move into `evals/`. It is separate for the reason the Verifier is: whoever wrote a prompt is the worst judge of its
  test. The router gains the `/jarvis evals` maintenance command.
- Tests: `scripts/tests/test_evals.py` (51, with a fake tool and fake gates).
- Exercised with the real tool: the five agent cases, one trial each, all passing, outputs read. One trial is a smoke
  run, so every case is still `capability` and the version gate holds nothing yet: a case becomes `regression` after
  it passes its three trials.
- Not exercised: the trigger cases - `claude plugin eval` answered "currently in early access" on the installation
  they were written on (Claude Code 2.1.232), and the runner reports them as not run; a real `bake`, so there is no
  stage case and no verifier case yet; Codex and Copilot as the tool of a case.

## [2.7] - 2026-12-29

**Leaner Execute and Delivery.** Measured over 83 runs, the Execute takes 28.5% of the cost and the Delivery
(`Entrega`) 25.6% - the Delivery with only 7.8% of the active time. Nearly all of it was the main conversation reading
itself again on every turn (~450k to ~510k tokens of context per turn), not the work of the stage. This version takes
work out of the main conversation and stops charging the Delivery for what happens after it.

- **`qa-tests.md` left the Delivery:** the stage generates `pull-request.md` and `decisions.md`. The selection is one
  question - `All` · `Only pull-request.md` · `Only decisions.md` · `None` - and `--docs all` (or no flag) now means
  `pr,decisions` in `validate_resume.py` and in `jarvis-sdlc`. The `manual-test-writer` agent stays, **outside the
  flow**: it writes the QA Tests document only when you ask for it by name ("testes QA da NN-1234"), and
  `validate_resume.py --docs tests` / `--only tests` still validate it. A feature that already has the file keeps it.
- **One call prepares the Delivery (`delivery_prepare.py`):** entry gate, `Resume/<ID_Task>/`, the write path of each
  selected document, the commit range, the git surface (log, name-status, stat) and the code graph's impact, written
  to `Plan/<ID_Task>/delivery-package.md`. It replaces about a dozen turns of the orchestrator, and the surface goes
  from the script to the writers without passing through the main conversation: the payload of a writer is the path
  of the package.
- **`decisions.md` is written by an agent (`decisions-writer`):** it was the orchestrator, in the most expensive
  context of the flow. The agent starts from the question log (`decisions_log.py list`) and completes it from the
  card, the clarify, the spec and `state.md`. It does not see the conversation, so the orchestrator records every
  question still unrecorded **before** the selection question - nothing asked in the chat is lost.
- **Each writer runs its own gate** and returns a short summary; the orchestrator does not read the generated
  documents - `validate_resume.py` is what checks them.
- **What the session spends after the end of the flow is no longer charged to the Delivery:** opening the PR,
  answering the review and fixes after the delivery were added to the last stage. From the first message of the user
  after the final gate, that consumption goes to its own line - "After the end of the flow" - in `statistics.md` and
  on the dashboard (`after_flow` in `statistics.json`, only when it exists). It still counts in the total. Features
  already consolidated keep their numbers until they are consolidated again.
- **Fresh context, offered at the two entries that do not need the conversation:** `stats.py context` tells the size
  of the main conversation; from 200k tokens, the approval question of `tasks.md` (entry of the Execute) and the
  selection question of the Delivery offer `/compact` or a new session with `resume <ID_Task>`, after the Handoff is
  recorded. It is an offer, never a rule, and never in automatic mode. The gain depends on the answer and was not
  measured yet.
- **Batches from 4 tasks:** the offer of subagents per batch started above ~8 tasks. A worker reads ~170k tokens of
  context per turn against ~510k of an inline Execute, so features of 4 to ~8 tasks now get the offer too (one batch,
  one worker). Up to 3 tasks stay inline. The start cost of a worker in a small feature was not measured: it is an
  offer in the approval question, as before.
- **A gate that passed prints 8 lines, not 40:** `run_gate.py` keeps the 40-line tail only when the command fails.
  Small gain - the gate output is ~2% of what the shell returns in a run.

Tests: `scripts/tests/test_lean_delivery.py`.

## [2.6.1] - 2026-12-29

**The unattended flow was checked against the Constitution changes of 2.5 and the test first cycle of 2.6.** Almost
all of it already arrived through the references of `jarvis-dev`, which every stage follows, and through the gate
scripts, which are the same. Two things did not, and three smaller ones were tightened.

- **The stage no longer inherits the session of another tool:** the orchestrator handed its whole environment to the
  tool of the stage. Started from inside Claude Code with Codex or Copilot as the tool, the stage's digest took the
  session for Claude Code and left the rules that come from `CLAUDE.md` to a file that tool never loads.
  `agent_driver.tool_env` now removes the session variables of the other tools (`CLAUDECODE`,
  `CLAUDE_CODE_SESSION_ID`, `CLAUDE_CODE_ENTRYPOINT`, `CODEX_THREAD_ID`, `CODEX_HOME`); the tool's own stay. On a
  runner nothing changes.
- **`**Cycle**: tdd` is mandatory in the unattended flow:** without the header, `validate_tasks.py` only warned and no
  later gate asked for the red run - with nobody watching, a `tasks.md` generated without it turned the cycle off with
  every gate green. `validate_tasks.py --require-cycle` fails it, and the `tasks` gate of `jarvis-sdlc` uses the flag.
  In `jarvis-dev` it is still a warning: a `tasks.md` may be older than the cycle.
- **Tasks developed without a failing test go to the card's result:** the reason of a `--no-red` is written by the
  tool that implemented the task. After the green gate of `execute`, the orchestrator copies those tasks and their
  reasons from the gate-log to the stage's record (`no_red`), shown on the cards page of the central dashboard; the
  stage's prompt restricts `--no-red` to the two cases of the reference and asks for the list in its summary.
- **The review of the pull request loads the rules of the project:** its criteria named the Constitution, but the
  stage never loaded it. It now runs `validate_constitution.py --digest execute` once, at the start, and checks that
  a behavior the change adds or fixes has a test that would fail without it.
- `documents/sdlc.md` describes the test first rule; the tests cover the environment, the flag, the record and the
  text of the prompts.
- Not exercised: a card with a real tool. The environment fix was checked with the digest's own detection function,
  not with Codex or Copilot running.

## [2.6] - 2026-12-28

**Development is now test first: red, green, refactor, at the size of a task.** The flow already told the model to
write the tests before the code, but nothing ran them before the implementation and nothing recorded the order: a
test that would pass with any implementation was only found by the Verifier's sensor, at the end of the feature - and
never in the compact flow, which has no Verifier. Now the failing test is a recorded fact and the gates ask for it.

- **Red level in `run_gate.py`:** `--level red --task T[N] --tests "<new tests>"` runs the `Sensor` row of the Gate
  Check Commands (a `Red` row wins) on the tests the task has just written, with the verdict inverted: the tests
  failing is `result=PASS`, the tests passing is `result=FAIL` (they prove nothing). The record goes to the gate-log
  as `level: red` with `red: tests | error` (failing tests counted, or a failure without one - compilation or
  collection, valid only when what is missing is a symbol the task creates). No cache, no count rule, no name rule.
- **The green gate asks for the red:** with `**Cycle**: tdd` in the header of `tasks.md`, the `quick`/`full`/`build`
  gate of a task whose `Tests` is not `none` fails before running when the gate-log has no red of that task.
  `--no-red "<reason>"` records why a task has none (a refactoring that changes no behavior; a test for behavior that
  already existed) and lets the gate run.
- **`validate_state.py` closes the loop,** in the full and in the quick profile: a task with tests and neither a red
  nor a `--no-red` fails the feature. Red runs, like the sensor's, are not gates: they do not count as the last gate.
- **Per-task cycle:** test list → tests → red → minimal implementation → gate (green) → refactor with the tests green
  → adequacy → commit, in `implement.md`, in the worker's cycle, in the compact flow and in the unattended SDLC. One
  red and one green per task, one commit per task with tests and code together, as before.
- **Fixes too:** a Validation fix that changes behavior and a fix task of the Verifier or of the UAT start with the
  test seen failing through the script (`--level red --stage validation` in the Validation).
- **Verifier:** reads every `no_red` reason of the gate-log; a reason that does not fit becomes a ranked gap and the
  sensor targets that task first. The sensor itself did not change.
- **`**Cycle**: tdd` in the templates** (`**Ciclo**: tdd` in Portuguese) and a `Red seen` box in the tasks.
  `validate_tasks.py` warns when the header is missing and fails another value. A `tasks.md` without it is older
  than the cycle: nothing is demanded, `validate_state.py` only warns.
- **Statistics and dashboard:** a red run is not a failed gate; the Gates line shows the red runs, the tasks whose
  tests were seen failing and the tasks that ran without a red, with the reason; in the Tasks section each task shows its
  own mark (`red → green`, red without a green gate yet, red whose tests passed, no red, green without a red).
- **Cost:** one more run of the runner per task with tests, only on the new test files. The Build still runs once.

## [2.5] - 2026-12-28

**The Constitution was measured, and what it puts into the context got smaller.** In 83 real runs the stage is
2.6% of the cost and 1.3% of the active time, and its content is used (55 of 68 specs cite `BR-NNN` rules; 77 of 94
`tasks.md` cite the guidelines). What it did not show is the saving it promised: the source files of the
Constitution kept being read again after the digest, at about the cost of the digest itself. This version cuts the
heaviest item, cuts the digest to the feature and starts counting the re-reads.

- **Jira card in two layers:** `validate_jira.py <KEY> --brief` prints what goes into the context - metadata in one
  line, Summary and Acceptance criteria in full, Prompt information and Gaps and questions up to `--max-chars`
  (default 8000), and the index of the sections left in the file - and `--section "<name>"` prints one section in
  full. Specify loads the brief and the description; Plan opens only "Code enrichment"; the `business-validator`
  and the Delivery writers load the brief. In the 51 real cards the brief is 72% smaller than the file (median
  16.3 KB → 5.7 KB). The file keeps everything; neither command is a gate.
- **Digest cut to the area of the feature:** `--digest specify|plan --area <folder>[,<folder>]` keeps, in
  "Components and responsibilities" and "Folder structure and layers", only the items that cite a path of that area
  or no path at all; the omitted ones are listed by name, diagrams and folder trees stay whole, and an area that
  matches nothing leaves the section whole. Deterministic, no JEV. Measured on a real project: 9% of the specify
  digest - the business rules and the glossary, which are most of it, were already cut by `--for`.
- **Rules that the tool already loads are left to their file:** a `guidelines.md` rule whose origin names
  `CLAUDE.md` (Claude Code; `AGENTS.md` too when `CLAUDE.md` imports it, or in Codex) leaves the digest and is listed
  by name. Never in the security rules, the Definition of Done and the AI operating rules. New documents cite such
  a rule in one line instead of copying it. In the documents that exist today the cut is under 1%: most rows cite
  `AGENTS.md`, which Claude Code does not load by itself.
- **`--all`** prints the digest with nothing omitted.
- **Constitution reuse on the dashboard:** the Code reading card (and `statistics.md`) shows the digest calls, the
  digests of a phase the same agent had already loaded, and the Constitution sources re-read after the digest
  (manifests, CI, lint and test config, README, instruction files), per agent and per stage. A subagent counts from
  its own digest. The transcripts are read again once to fill it in; a run whose transcript is gone shows nothing.
- **The digest goes to a subagent as a command, not as text:** the references said "pasted in the payload"; in the
  measured dispatches it never was - the subagent ran the command. The text now says that, and that it runs once per
  subagent (the batch workers ran it 1.6 times per batch).
- Not measured yet: whether these cuts change the cost of a feature. There is no run without the Constitution to
  compare with; the new counter is what will tell.

## [2.4] - 2026-12-18

**The gate sees a test that stopped running, not only a lower count.** The count rule compared the total of tests,
and a skipped test is still in the total: turning a failing test into a skip, or deleting a test and adding a
trivial one, kept the number and passed. Two rules close it, in `run_gate.py` and in the closing check of
`validate_state.py`.

- **Names against the base of the branch:** new `scripts/tests_inventory.py`. The test files changed since the
  merge-base of the branch with the default branch of the remote are read at the base and now, statically (nothing
  runs at the base), and a test that existed there and is gone, or that gained a skip marker (`@pytest.mark.skip`,
  `xfail`, `it.skip`, `xit`, a new `.only`, `t.Skip(`, `[Fact(Skip = ...)]`, `[Ignore]`, `@Disabled`...), fails the
  gate with the list `GONE` / `SKIP <file>::<test>`. It runs at the quick, full and build levels, with a slice
  too, and even when the command had nothing to run - a deleted test file leaves nothing in the scope. Python,
  TS/JS, Go and C#/Java/Kotlin; a changed test file in another language is reported as not covered. A test moved to
  another test file is not gone. `--base-ref <ref>` compares with another base, and is recorded.
- **Skipped tests rose:** the gate fails when `tests_skipped` is higher than the lowest one already recorded for the
  same level, with the baseline of the count rule (no slice, reset by an allow-decrease) and only among the runs
  whose command passed. It catches the skip decided at run time, which has no marker in the code.
- **One exception, the same as before:** `--allow-decrease "<reason>"` now covers the three rules. The names
  accepted go to `tests_ack` in the gate-log and are not pointed out again in the following runs. It is still only
  for a test the task really changes, confirmed with the user; in `jarvis-sdlc` that is the existing `test-wrong`
  stop, which asks a person.
- **Gate-log:** new fields `base_ref`, `tests_base`, `tests_gone`, `tests_skipped_new` and `tests_ack`. A feature in
  progress whose branch already removed or skipped a test of the base fails at its next gate.
- **What stays out:** an assertion emptied inside a test that still runs (the mutation sensor of the Verifier), a
  case removed from a parametrized list, and a repository with no base branch to compare with (the gate warns).

## [2.3] - 2026-12-12

**Atlassian: the MCP of the tool first, the REST API as the fallback.** Whenever the tool that runs the skill (VS
Code, Claude Code, GitHub Copilot, Codex) offers an Atlassian MCP that is signed in and reaches the company's site,
Jira and Confluence go through it; the REST API with the company's e-mail and token is used otherwise. The MCP is
configured in the tool, never in Jarvis: nothing about it goes into the configuration file or the setup.

- **The check:** new [documents/atlassian-access.md](documents/atlassian-access.md) (Portuguese:
  [documents/pt-BR/atlassian-access.md](documents/pt-BR/atlassian-access.md)), run once per run: the session has an
  Atlassian tool (found by what it does, not by its name), it answers signed in, and one of its sites is the
  company's. The account of the MCP is the user's, not the company's, so the site is compared every time: an MCP on
  another site is never used. A failure in the middle of the run switches to the API of the same company.
- **`jarvis_company.py site <id>`:** prints the host of the company's Atlassian site, to compare with the sites of
  the MCP; `resolve` shows it too.
- **Jira agents** (`jira-history`, `jira-story`, `pre-refinement-dev`, `pre-refinement-qa`, `design-feasibility`,
  `e2e-qa`): follow the check and say which channel was used. `jira-story` had a `tools` list that hid the MCP tools
  from it, so it always used the API; the list is gone.
- **Confluence (`jarvis-docs`):** the order was the opposite (API first, MCP only without a token) and is now the
  same as Jira's. `publish_docs.py confluence-plan` says what to publish (pages, parents, bodies, attachments,
  create / update / unchanged), the MCP's tools publish, and `publish_docs.py confluence-record` writes the page ids
  to `publish.json` with the same hashes of the API path, so a republication through either channel updates the same
  pages. `publish_docs.py attach` uploads the diagrams through the API when the MCP cannot upload files.
  `publish.json` records the channel of the last publication (`via`).
- **`jarvis-sdlc`:** unchanged, and now documented as the exception: its scripts run on a runner, cannot call the
  MCP of a tool and use the API.
- Documents updated: `setup.md`, `jira-api.md`, `confluence-api.md`, `sdlc.md`, `codex.md` and the READMEs, in both
  languages. New tests in `scripts/tests/test_atlassian_access.py` and `test_docs.py`.

## [2.2] - 2026-12-12

**OpenAI Codex.** The four skills and the 57 agents can now be installed for Codex, from the same source. Claude Code
and GitHub Copilot are not affected: the source `SKILL.md` files are unchanged, and the installed copy for Claude Code
is identical apart from the version. Written from the Codex documentation and not yet exercised against the tool -
[documents/codex.md](documents/codex.md) lists what is still to be confirmed.

- **Installer:** `--target codex` in `setups/install.py`, `setups/plugin_install.py` and `setups/setup.py` (`--target
  all` now includes it). Skills go to `.agents/skills` with a frontmatter of only `name` and `description` (the two
  descriptions over 1024 characters get a short one) and a block of Codex equivalences after the title - invocation as
  `$skill`, questions in the chat, subagents, hooks, sandbox. Scripts, documents and agent files go next to them.
- **Agents:** each one is also written as a Codex custom agent (`.codex/agents/<name>.toml`: `name`, `description`,
  `developer_instructions`). `model`, `color` and `tools` have no equivalent; an agent without Edit/Write gets a
  read-only line in its instructions, since Codex cannot restrict tools per agent.
- **Hooks:** statistics and RTK go to Codex's `hooks.json`, merged with the existing hooks (backup first) and replaced
  on reinstall. They are global to Codex, not scoped to the skill, and run only after `/hooks` trusts them.
  `--codex-hooks all | stats | none` (`install.codex_hooks` in the configuration file) chooses how much is installed.
- **Statistics:** `stats.py hook codex` reads the gate result from the exit code of the response (Codex has no
  `PostToolUseFailure`), opens the run on `$jarvis-dev` / `$jarvis-docs` and takes the tokens from the
  `PostModelRequest` hook. Cost needs the model's price in `.stats/llm-prices.json` (the built-in table has only the
  Claude models).
- **Session of the tool:** new `jarvis_paths.session_id()` - `CLAUDE_CODE_SESSION_ID`, then `JARVIS_SESSION_ID`
  (neutral override), `CODEX_THREAD_ID` and, last, the most recent session the Codex hooks registered for the folder.
  With `CLAUDE_CODE_SESSION_ID` set nothing changes.
- **RTK:** `rtk_bridge.py hook codex` forwards to `rtk hook codex`.
- **jarvis-sdlc:** the `codex exec` adapter passes the artifacts folders as
  `-c sandbox_workspace_write.writable_roots=[...]` instead of `--add-dir`, which the documentation does not list for
  `exec`.
- **Codex plugin (experimental):** `plugin_install.py --target codex --mode plugin` builds the plugin and a local
  marketplace; not exercised.
- New guide [documents/codex.md](documents/codex.md) (Portuguese: [documents/pt-BR/codex.md](documents/pt-BR/codex.md));
  new tests in `scripts/tests/test_codex.py`.

## [2.1] - 2026-12-12

**Guardrails per company, across every stage.** Each company may point to one guardrails agent - a file with the
rules that hold in the whole flow (compliance, security, data, what never to do). It is a layer over every stage of
`jarvis-dev` (full and compact flows) and of `jarvis-sdlc`; `jarvis-docs` and the `/jarvis` router do not use it. With
nothing configured, nothing changes.

- **Configuration:** new property `guardrails` in each company (path of an agent `.md` - absolute, relative to the
  folder of the configuration file or starting with `~`; `null` = none). The setup completes it with `null` in an
  existing file; `setup.py --show` lists it per company.
- **Two moments in each stage:** the rules are constraints of the work from the start of the stage (and go in the
  payload of the subagents that write or review); with the stage's gate green, a read-only check compares what the
  stage produced with the rules and ends with `PASS`, `WARN` or `FAIL`. The check never changes code or artifacts.
- **`FAIL` is never a gate.** In `jarvis-dev` it goes into the stage's advance question (fix · proceed anyway ·
  adjust; automatic mode stops and asks) - rule 14 of the SKILL.md and `references/delegation.md › Guardrails of the
  company`. In `jarvis-sdlc` the card stops as `NEEDS_INPUT` with the new policy marker `guardrail-fail` and the
  findings in the Slack thread: an answer starting with "proceed" accepts the result, any other answer is the
  instruction for the fix, and the check runs again. A missing file is a warning (`MISSING`), never a block.
- **`jarvis_company.py`:** `resolve` shows the `guardrails` line; new `guardrails <id>` (exit 0 = ok, 1 = none,
  3 = file missing; says when the same file is the custom agent of a stage - there it runs once, as the guardrail).
- **Statistics and dashboard:** new `stats.py guardrail --stage <stage> --agent <path> --phase start|end --result
  PASS|WARN|FAIL|MISSING`; `guardrails[]` in `statistics.json`, the "Guardrails" section of `statistics.md` and the
  stage's card on the dashboard, apart from the custom agents; report in `Plan/<ID_Task>/guardrails/`.
- **`jarvis-sdlc`:** `sdlc_run.py` runs the check as a step of its own after each stage that produces something
  (constitution, specify, plan, tasks, execute, validation, delivery and each fix round), in a fresh session of the
  configured tool (prompt `references/stages/guardrail.md`); the outcome goes to the stage's record in `result.json`,
  to the events, to the central dashboard and to the end message of the thread.
- Tests: `scripts/tests/test_company_guardrails.py`.
- **Documentation:** the READMEs highlight custom agents and guardrails right after the skills, with ideas of what to
  check per stage, themes and example rules for the guardrails, a comparison of the two and files ready to copy in
  `documents/examples/` (`custom-agent-example.md`, `guardrails-example.md`).

## [2.0] - 2026-12-11

**jarvis-sdlc: a Jira card from planning to pull request, unattended.** A fourth skill and a set of scripts run the
`jarvis-dev` flow without a person at the keyboard: people plan the card in a Slack thread, a named approver gives the
OK, the development runs on a runner and a person reviews the pull request. `jarvis`, `jarvis-dev` and `jarvis-docs`
behave as before; with nothing configured, nothing of the new skill runs. Guide: [documents/sdlc.md](documents/sdlc.md); step-by-step setup with Jira, Slack and GitHub: [documents/sdlc-setup.md](documents/sdlc-setup.md).

**Diagrams as images.** The flows that were drawn in text in the READMEs and in the jarvis-sdlc guides are now PNG
images in `documents/assets/` (English and pt-BR), with new ones for the overview of the skills, the stages of
`jarvis-dev`, the three lanes of the router, the stages of `jarvis-docs` and the states of a card. They are generated by
`python setups/gen_diagrams.py` (needs matplotlib); run it again after changing a flow.

**Documentation layout.** The READMEs and the guides in `documents/` and `setups/` now have an index, a navigation
line (README, sibling document, other language), the diagrams embedded as centered images with a caption and, in the
READMEs, the long reference blocks folded. The indexes live between `<!-- toc -->` markers and are written by
`python setups/gen_docs_toc.py`; `--check` runs in the CI.

- **Orchestrator outside the LLM:** `scripts/sdlc_run.py` is a state machine (`plan`, `answer`, `approve`, `run`,
  `resume`, `review`, `close`, `status`, `pending`). It calls the LLM tool once per stage in a fresh session, runs the
  same gates of `jarvis-dev` between the stages (a red gate sends the stage back, up to `sdlc.attempts`) and keeps the
  state in files (`result.json`, `events.jsonl`). Exit codes: 0 done, 10 question, 11 waiting for approval, 12 no
  credential left, 1 failed, 2 configuration.
- **Tool-neutral:** `scripts/agent_driver.py` runs Claude Code (reference, exercised against the real tool), Codex
  and GitHub Copilot CLI (both written from the tools' documentation, not yet run against them) behind the same
  contract. What a tool lacks runs through a neutral path and is reported as `reduced`. The stage prompts
  (`skills/jarvis-sdlc/references/`) name no tool.
- **Human approval:** the planning stops for questions and for the OK. Only an approver listed in `sdlc.approvers`
  starts the development; the approval is written in the checkpoints as `sdlc (OK by <approver>, <reference>)`
  (`scripts/approval.py`, `scripts/card_ready.py`).
- **Credential pool:** `scripts/agent_pool.py` rotates the company's subscription tokens (lock per run, cooldown on
  limit), uses the API key only when every token is at its limit, and falls back to the tools of `agents.order`.
- **Integrations:** Jira Cloud client in Python (`scripts/jira_client.py`), pull request opened or updated through
  the GitHub API and never merged (`scripts/open_pr.py`), start and end message of every execution in the card's
  Slack thread (`scripts/slack_notify.py`), artifacts carried between runners in a git repository
  (`scripts/artifacts_sync.py`).
- **Agent review:** `review` runs rounds of review → fix → push on the pull request (`sdlc.review.max_rounds`,
  blocking levels in `sdlc.review.blocking`), commenting each round.
- **GitHub Actions:** `setups/github/` (workflows `jarvis-sdlc`, retry, close and the placeholder of the future
  `jarvis-test`, plus `install.py`); every outside value reaches the scripts through the environment
  (`scripts/sdlc_ci.py`).
- **Slack bridge:** `setups/slack/bridge.py` turns mentions to the bot in the card's thread into `plan`, `answer` and
  `approve` requests; it checks Slack's signature and accepts the OK only from the user ids listed as approvers.
- **Central dashboard (optional):** `scripts/sdlc_dashboard.py` receives the snapshots of the runs
  (`scripts/dashboard_client.py`) and shows the cards and the flow page; mandatory token. With `dashboard.url`
  configured the local dashboard forwards its flows and the printed link is the central one; without it, nothing
  changes. Deployment in `setups/dashboard/`.
- **Configuration:** new blocks `agents` and `dashboard` (root) and `sdlc` (per company), all `null` by default; the
  setup adds them to an existing file without changing any value.
- **`jarvis-dev` references:** 17 invisible markers (`<!-- stop:<id> -->`) name the points where the interactive flow
  asks the user, so that the unattended policy can refer to them. The text the skill follows is unchanged.
- **CI:** the job also runs on Linux (the `jarvis-sdlc` tests are required there; the whole suite reports without
  failing the job until its first green run).
- **Not yet exercised:** a card from end to end with a real LLM, the workflows on a real runner, the real Slack,
  GitHub and Jira services, and the Codex and Copilot drivers against the real tools.
- Reinstall with `python setups/setup.py --non-interactive`.

## [1.24.0] - 2026-12-11

**Three skills, three names: `jarvis` (router), `jarvis-dev` (development) and `jarvis-docs` (documentation).** The SDD
skill is now `jarvis-dev`, in every place that names it: the folder `skills/jarvis-dev/`, the `/jarvis-dev` command, the
router (`/jarvis dev <request>` forwards to it; `/jarvis quick` is unchanged), the `route` option of the JEV, the
`## Conventions for jarvis-dev tasks` section of the agents, the scripts, the tests, the dashboard (now titled
"Jarvis IA") and the documentation. The previous name of the skill is not accepted anywhere any more.

- **Compact flow from the skill:** `/jarvis-dev quick <request>` (aliases `compact`, `compacto`, `rapido`) runs
  `references/quick.md` directly - the same compact flow the router runs with `/jarvis quick`.
- **Conventions section of the agents:** `agent_conventions.py` accepts only the English title
  `## Conventions for jarvis-dev tasks`; the Portuguese title of earlier versions is no longer an alias. The
  `custom_agents` of a company (outside the repository) must rename their section.
- **Statistics:** `stats.py` recognizes `/jarvis-dev` (typed prompt and Skill tool) and the inline Verifier through
  `jarvis-dev/references/validate.md`. Runs recorded under the previous name keep their data, but `resumo --recalcular`
  no longer detects that name in their transcripts, and the old `route` answers of the router show as disagreements
  until they leave the 30-day window.
- **Installer:** `setup.py` removes from `~/.claude/skills` the junctions of skills this version no longer has (dangling
  after the rebuild), so only `/jarvis`, `/jarvis-dev` and `/jarvis-docs` stay registered. Reinstall with
  `python setups/setup.py --non-interactive`.
- **History:** the earlier sections of this changelog were rewritten with the new name.

## [1.23.2] - 2026-12-08

**Dashboard: the "Artifacts" list of a `jarvis-docs` run shows its documents.** It used to list only the fixed files of
`jarvis-dev` (Constitution, state, lessons) from the artifacts directory, and none of the documents, which live in the
documentation directory (`docs.dir`).

- **What is listed (`docs` profile):** "Documents" - every version of every package of the mode, per service included
  (e.g. "D1 · As-Is Architecture v1", in the configured language) - and "Diagrams and attachments" (the PNGs and the
  OpenAPI/AsyncAPI of `assets/`), plus the run's own files (tasks and statistics). The `jarvis-dev` files are left out.
- **Where the documents are:** `jarvis_docs.py start` and `tasks` write the pointer `Plan/docs-<m>/docs.json` in the
  artifacts; runs opened before it resolve the directory from the configuration file (company + project).
- **Links:** `/artifact?...&root=docs` serves `.md`, `.json`, `.txt`, `.yaml`/`.yml` and `.png` (as an image) only from
  the documentation directory of that run's mode, with the same protection against leaving it; the artifacts root is
  unchanged (text only).
- **A `jarvis-docs` run opened without `--profile docs`** (the hook opened it first, or `stats.py start` without the
  flag) was shown as a `jarvis-dev` run - Specify/Plan cards and the `jarvis-dev` files in the artifacts. A task
  `docs-as-is` / `docs-to-be` exists only in `jarvis-docs`, so its profile is now always `docs`.

## [1.23.1] - 2026-12-08

**Fixes found in the first real `jarvis-docs` run (D12 of a repository checked out on a diverged branch).**

- **Pinned commit (`jarvis-docs`):** `jarvis_docs.py start --mode <m> --commit <sha>` pins the run to the documented
  commit. `stamp` records it as `source_commit` (it used to record the HEAD of the checkout) and hashes the cited files
  at that commit (`git show`); `validate_docs.py` checks the `path:line` evidence there; the writers' payload carries
  `Code version: <commit>` and they read the code with `git show`, never the checkout.
- **Divergence detected:** `status` and `start` print a `WARNING` when the checkout does not contain the documented
  commit (commits ahead and behind); the Scope asks one question - pin the run to it, update to the current branch, or
  cancel. The hashes of the cited files ignore line endings (`norm` in `.sources.json`), so a git blob and a CRLF
  checkout compare equal; stamps made before keep comparing as before.
- **`--root` of `stats.py`:** a `--root` equal to the current folder now counts when the session knows another
  repository - `cd <repo> && stats.py bind ... --root <repo>` in a session started elsewhere used to keep the old
  project and write the statistics under it.
- **`decisions_log.py` without `--root`:** uses the project of the session bound to the ID_Task (the dashboard's), else
  the current folder with a warning. The `decisions_log` templates of `jarvis-docs` and `jarvis-dev` now carry
  `--root <repository>`; `jarvis-docs` says every script runs from any folder with `--root`.
- **UTF-8 in the hooks:** `rtk_bridge.py hook`, the `stats.py` hooks and `check_commit.py` read stdin as UTF-8
  (`scripts/stdin_text.py`). On Windows it was decoded as cp1252: a command rewritten by RTK came back with "negÃ³cio",
  and so did texts recorded by the statistics hooks and the commit messages checked from stdin.
- **RTK in auto mode:** the RTK hook does not rewrite the command when the session is in a permission mode of the new
  `rtk.skip_permission_modes` (null = `["auto"]`): Claude Code's auto mode refuses to review an input changed by a hook,
  so every rewritten command was a blocked call. Outside those modes nothing changes. The setup adds the key with null.

## [1.23] - 2026-12-08

**`jarvis-docs`: new As-Is package D12 - Business rules guide, every rule explained in plain language.** D4 (Business
rules catalog) stays the technical inventory - fields, limits, status codes and `path:line` per rule; D12 is the same
rules written for business, product, QA and operations readers.

- **D12 (`business-rules-guide`, writer `domain-analyst` in plain-language mode):** how to read it (audience and
  terms), the business end to end, **every rule of D4 explained** (`#### BR-NNN - <business name>` with what the rule
  says, why it exists - sourced or marked as an inference -, when it applies, what happens when it is not met, an example
  that passes and one that does not, and its status: in force, revoked but active, not implemented, implemented
  differently), calculations explained step by step with a worked example, and divergences and points of attention.
- **Wave 4 of the As-Is Generation** (after D4, D5 and D6); a selection with D12 and without D4 re-uses the existing D4.
- **Gate (`validate_docs.py`) for plain-language packages (`plain` in the catalog):** refuses code blocks, inline code,
  file paths and `path:line`, routes, HTTP status codes and snake_case identifiers; every live `BR` of D4 must have its
  block (none missing, none that D4 does not define; rows marked removed are exempt) and each block must carry the six
  required labels. D12 is the one As-Is package without `path:line`: it traces to D4 by the `BR` ID.
- **Sync:** a package that explains another one (`follows`: D12 → D4) is stale when D4 is affected or was stamped after
  it. `jarvis_docs.py trace` and the unique-ID check ignore D12 (it defines no ID).
- **`docs-verifier`:** checks a sample of D12 against D4 and the code - conditions kept, examples that obey the rule
  (recomputed; a contradicting example is High), purposes marked as inferences, status consistent.
- **To-Be S1 "Product requirements" (PRD):** besides the IDs, explains in business language every rule the service
  enforces (what, when, what happens when not met, example, what changes from the As-Is), based on D12 when it exists
  (`senior-product-owner`).
- Catalog: 22 packages (As-Is D1-D12). Existing runs: `/jarvis-docs as-is D12` generates only the guide.

## [1.22] - 2026-12-08

**`jarvis-docs`: the documents of the run are its tasks, followed on the dashboard.** The flow no longer carries the
Specify and Plan stages copied from `jarvis-dev`: Company → Mode → Scope → **Tasks** → Generation → Verification →
Approval → Publication.

- **New Tasks stage:** `jarvis_docs.py tasks --mode <m> --packages <IDs|all> [--service <s>]...` writes the run's
  `tasks_vN.md` in the company's artifacts (`<artifacts>/<Project>/Plan/docs-<m>/`, next to the run's statistics) - one
  task per document, the ID being the package (`D2`, `T3`, `S1-orders`), grouped in the waves of the Generation, with the
  writer agents, the output path and the sections. The list is presented and confirmed (one question) before the
  Generation; re-running it keeps what was already done.
- **The scripts move the tasks:** `jarvis_docs.py path <ID> --write` checks the first box (the task shows as running -
  a whole wave at once) and `jarvis_docs.py stamp <ID>` the second (finished). Without a `tasks.md` nothing changes for
  the documents.
- **Discovery is the first wave of the Generation** (task D2), no longer part of the Scope; `codebase-cartographer`
  counts in the Generation on the dashboard.
- **Dashboard (`docs` profile):** Specify and Plan disappear (no more N/A cards); Tasks is a real stage with one card per
  document; the **Verification is a stage of its own** (it used to be merged into the Generation as its closing step);
  the Generation card shows "X of Y documents generated (stamped)" instead of commits; `statistics.md` follows (no
  Specify/Plan rows, "Generation" section with the documents); initial estimate of the Tasks stage: 3 min.
- Runs opened before this version: the Tasks stage shows as skipped and the task list appears once `jarvis_docs.py
  tasks` is run for the open run (the documents already written or stamped start checked).

## [1.21] - 2026-12-08

**Custom agents per company at the end of Execute, Validation and Entrega.** Each company can run one agent of its
own after the exit gate of those three stages, in the full and in the compact flows, with the run recorded in the
statistics.

- **Configuration:** new `custom_agents` block in each company (`execute`, `validation`, `delivery`; path of an agent
  `.md` - absolute, relative to the folder of the configuration file or starting with `~`; `null` = none). The setup
  completes previous installations with the block at `null` and `setup.py --show` lists it; no other stage accepts one.
- **`jarvis_company.py`:** `resolve` shows the `custom agents` line; new `custom-agent <id> --stage <execute|validation|delivery>`
  (0 = configured, 1 = none, 3 = file missing; aliases `implement`, `validacao`, `entrega`, `resume`).
- **Flow (rule 13 of `jarvis-dev`):** once per stage, after the exit gate is green (Execute: after the Verifier PASS -
  compact: after `validate_state.py`; Validation: before the push; Entrega: after `validate_resume.py`, also on demand
  in a compact feature), as a generic subagent described as `[custom] <Stage> - <agent>`, read-only in the repository,
  with the report in `Plan/<ID_Task>/custom/<stage>-<agent>_vN.md`. `PASS`/`WARN` go into the stage summary; `FAIL` is
  not a gate - it goes into the advance question (fix · proceed anyway · adjust; automatic mode stops and asks) and the
  fix follows the stage's own mechanism. A missing file is a warning (`MISSING`), never a block. Procedure in
  `references/delegation.md › Custom agents of the company`.
- **Statistics:** new `stats.py custom-agent --stage --agent --phase start|end --result PASS|WARN|FAIL|MISSING [--report]`
  (`start` prints the report path); `custom_agents[]` in `statistics.json` (per run and in the feature's aggregate:
  stage, name, path, result, mode subagent/inline, duration, tokens, report), the "Custom agents" / "Agentes
  personalizados" section of `statistics.md`, the `custom:<name>` agent in `agents_used` and a block with the result
  on the stage card of the dashboard. The custom agent never moves the timeline (its stage is the declared one), and a
  flow without one produces exactly the same statistics as before.
- Tests: `scripts/tests/test_custom_agents.py`.

## [1.20] - 2026-12-04

**`jarvis-docs`: documentation of a whole system, independent of how it is developed.** Typical case: an undocumented
monolith that will be migrated to microservices - first the context base (As-Is), then the target and the migration
(To-Be), and the update after each delivery, whether it came from `jarvis-dev` or not.

- **New skill `jarvis-docs`** (`/jarvis-docs` or `/jarvis docs`): Company → Mode (`as-is`, `to-be`, `sync`, `publish`,
  `status`) → Scope (packages + Discovery) → Generation (one specialist agent per package, in waves) → Verification
  (gate + independent verifier, up to 3 rounds) → Approval → Publication. One question per transition (automatic
  advance only by a literal request in the prompt), decisions in `decisions_log.py`, dashboard with the new `docs`
  profile (Scope, Generation, Verification, Approval, Publication).
- **21 packages instead of 82 documents** (`scripts/docs_catalog.json`, single source of the skeleton, the gate, the
  titles and the tests): As-Is D1-D11, To-Be T1-T8 and, per service, S1 (specification) and S2 (runbook). Sections in
  Portuguese and English; the document follows the configured `language` (English by default).
- **Evidence and traceability:** As-Is facts cite `path:line` (the gate opens each one), stable IDs (`BR-NNN`, `UC-NNN`,
  `CTX-NNN`, ...), To-Be documents cite the As-Is IDs they cover and T8 is generated (`jarvis_docs.py trace`: migration
  status per service + traceability matrix with coverage).
- **Documents outside the repository**, in `docs.dir` (new block of the configuration file; default
  `<folder of the configuration file>/docs`), versioned per run (`_vN`), with the hash of every cited file - `sync`
  (`jarvis_docs.py sync-plan`) regenerates only the packages that the changed code affects (cited files changed, plus
  git changes categorized by path: data, API, events, jobs, auth, tests, infra, domain, configuration).
- **Publication is a repository, not part of the documentation**, and the destination is **always asked**: Local
  (`published/` + `index.md`) or Confluence (`publish_docs.py confluence --parent <page URL | SPACE | SPACE/Title/...>`:
  topic page + one subpage per package, PNG diagrams as attachments, idempotent through `publish.json`, Atlassian
  e-mail and token of the chosen company only; without a token, the Atlassian MCP). Optional copy into the documented
  repository, never committed: `docs.repo_copy` (`setup.py --docs-repo-copy on`). Reference:
  [documents/confluence-api.md](documents/confluence-api.md). Optional Jira issues for the services' implementation tasks
  through `jira-story`, only when asked.
- **New scripts:** `jarvis_docs.py` (configuration, catalog, runs, skeleton, stamp, approve, sync-plan, trace,
  copy-to-repo), `validate_docs.py` (sections pt/en, fill markers, evidence that exists, diagrams, unique IDs, links,
  `--approved`, `--coverage` of routes, tables and jobs found in the code), `publish_docs.py` (Local, Confluence,
  Markdown → storage converter).
- **New agents (57 in total):** `codebase-cartographer` (Discovery, D2/D10/D11), `domain-analyst` (D3, D4, T2),
  `functional-analyst` (D5, D6), `data-cartographer` (D7), `migration-strategist` (T5), `runbook-writer` (S2) and the
  internal `docs-verifier`. Fourteen existing agents gained a "Documentation mode (jarvis-docs)" section: writes only
  to the documentation folder, configured language, evidence; `system-architect` produces the C4 as a structured list and
  `architecture-diagram` has a C4 mode; `api-contract` design-first + AsyncAPI; `integration-architect` inventory mode;
  `security-specialist` document mode; `test-plan` regression and equivalence modes; `adr` inside T3.
- **Router:** `/jarvis docs`, the JEV route `jarvis-docs`, and the rule that documenting a whole system goes to
  `jarvis-docs` (one document of one area stays with its agent).
- **Setup:** `docs.dir` and `docs.repo_copy` in the template (`--docs-dir`, `--docs-repo-copy`, `--docs-repo-path`;
  `--show` lists them). **Reinstall** (`python setups/setup.py --non-interactive`) to get the new skill and agents.

## [1.19] - 2026-12-04

**Scripts at the root, shared by the skills.** No change of behavior: the same scripts, gates and dashboard, in a new place.

- `skills/jarvis-dev/scripts/` moved to `scripts/` at the root of Jarvis. The skills, the references and the agents run
  them as `python3 <jarvis-root>/scripts/<name>.py`, with `<jarvis-root>` = `<skill-dir>/../..` (the folder that holds
  `skills/`, `agents/`, `documents/`, `setups/` and `scripts/`). It prepares the second flow skill, `jarvis-docs`, which
  uses the same scripts without depending on the `jarvis-dev` folder.
- Hooks of the two skills: the candidates are now `${CLAUDE_SKILL_DIR}/../..`, `${CLAUDE_PLUGIN_ROOT}`,
  `${CLAUDE_PLUGIN_ROOT}/../..` and the installation base; the RTK hook of the agents points to `<base>/scripts/rtk_bridge.py`.
- Installers: `install.py` copies `scripts/` to `<base>/scripts` (and removes the old copy inside the skill);
  `plugin_install.py` puts `scripts/` in the plugin, creates the `~/.claude/scripts` junction in links mode (an old copy
  goes to the backup; a folder of the user's with that name stops the setup with an error instead of being mixed) and
  copies it for Copilot. **Reinstall** (`python setups/setup.py --non-interactive`).
- Tests: `cd scripts && python -m unittest discover -s tests -p "test_*.py"` (CI too).

## [1.18] - 2026-12-04

**Less reading, same review.** In 30 days of flow, the `Read` tool brought 13.5M tokens into context and the feature's
diff another ~6M; a large part was the same content read twice. The reviewers still read the whole diff and the
Verifier still reads the spec from scratch: what changes is how and how many times.

- **Diff in blocks (`diff_blocks.py`):** splits the diff of a range into blocks of whole files below ~24k characters
  (`--show N` prints block N, raw - no summary, no filter, no RTK); a file larger than that is split at hunk
  boundaries with the header repeated. A Bash output above ~30k characters was saved to a file and reread in pieces
  (1.4M tokens in 30 days, 39 times in the `feature-code-reviewer` alone). Used by the `feature-code-reviewer`, the
  Verifier, the `business-validator` and the Entrega writers.
- **The orchestrator does not read the feature's diff** in the Validation: the surface (`--stat`, `--name-status`,
  `log`) goes into the payloads; to fix a finding, the cited `file:line` and, if needed, the diff of that file only.
- **Do not reread:** an excerpt already read stays in context; no rereading after `Edit`/`Write` to confirm; to go back
  to a point, `grep -n` + `Read` with `offset`/`limit`; before the commit, `git diff --staged --stat` is the check. In
  `SKILL.md`, in the worker, in `implement.md`, in the subagents' code graph line and in the `system-architect`
  review of the Plan. The same excerpt reread was 36% of what the orchestrator read.
- **Re-verification reads the previous report through a digest:** `validate_state.py --reuse-digest <report>`
  prints only what the incremental re-verification reuses (header, criteria, sensor, edge cases, gate, fix plans),
  with the lines of the file; task completion, UAT, quality, traceability and summary are re-derived anyway. About a
  quarter less of the previous report.
- Tests: `test_reading.py` (11).

## [1.17] - 2026-12-04

**More JEV, fewer LLM turns.**

- **One `spec` call in the Specify:** `jev_decide.py spec --spec-file` answers the 9 implicit dimensions, "is discuss
  needed?", the sensitive surface and "skip the Plan?" in one call (17 Nouls) instead of three commands and three turns.
  `dimensions`, `sensitive` and `skip-plan` still exist on their own.
- **Agents of all the tasks in one call:** `jev_decide.py agent --tasks-file <tasks.md>` (chunks of 12 tasks) brings,
  per task, the agent or `NONE`, an `atomic_warning`, the code layer and a `gate_hint` (`check`/`quick`/`full`) - the
  Tasks used to make one call per task (18 per feature on average).
- **Action per item:** the per-item decisions (`spec`, `agent --tasks-file`, `dimensions`, `sensitive`) carry an
  `action` per item and `detail.review` with the items in doubt; the global `action` is `act` when nothing is in doubt.
  Before, `dimensions` came out as `hint` in 90% of the features because the confidence was the minimum of the 9 Nouls,
  and the prompt redid the whole sweep. New thresholds: `dimensions`/`sensitive`/`spec` act 0.60, hint 0.35.
- **Gates consult the JEV by themselves:** `validate_spec.py` and `validate_tasks.py` run the JEV lint whenever the
  company's block is enabled (`--no-jev` turns it off; `--jev` only adds the `INFO` line when unavailable).
- **Router collects its signals:** `jev_decide.py route --root <repository>` detects manifests, frameworks, IaC and CI
  by file names (two levels, no content); 43% of the router decisions came out as `hint`/`defer` for lack of `--signals`.
- **Measurement loop without shadow mode:** `stats.py` reconciles each `jev` event with its outcome - the scope with the
  last `stats.py scope`, the agents with the `Agent` lines of the approved `tasks.md`, "skip the Plan?" with the
  existence of `plan.md`, and the router with the first subagent dispatched in the following 15 minutes of the same
  session. `--llm-answer --why` records an override (the note goes into the event). The dashboard card reads
  "concordância LLM×JEV (sombra ou desfecho)".
- **Compact output:** `jev_decide.py` prints `answer`, `confidence`, `action`, `detail` and `summary`; `--json` adds
  thresholds, usage, latency and the raw probabilities.
- **Prompts:** `lessons.py list --status confirmed --for "<summary>"` is the canonical command in the Specify, Plan,
  Tasks and compact flow; the sensitive surface runs once in the Specify, goes into the new `**Security**` header of
  `tasks.md` and is rerun in the Plan only for a new integration, store or channel; the scope always gets
  `--files-touched` from the code graph and the confirmed scope is recorded again when the user changes it; every
  transition summary ends with a `JEV:` line (`JEV: off` without the JEV); the compact flow uses `sensitive` on the
  inline spec as the escalation criterion and `agent --tasks-file` for its tasks; `jev.md` documents the calibration
  by outcomes and the biases seen in the first 57 features (`scope` leaning towards Large, `skip-plan` towards plan).

## [1.16] - 2026-12-04

**RTK in the subagents.**

- **RTK hook in the agents:** the skills' hook did not reach the subagents, which produce about 2/3 of the tool output of
  jarvis-dev and used RTK in ~1% of their commands (instruction in the payload). In Claude Code, the installer
  (`install.py`, `plugin_install.py`) now puts the same PreToolUse hook (`rtk_bridge.py hook`) in the frontmatter of
  every agent - injected at install time, the 50+ files of `agents/` stay as they are; Copilot gets no hook. It still
  only rewrites with `rtk.enabled: true` and outside `rtk.exclude` (`git diff`/`git show` stay raw for the reviewers).
- **Payload line only when needed:** `rtk_bridge.py status` says `agents: hook` or `agents: payload line`. With the
  agents' hook, the skills add nothing to the payload; installed as a plugin (Claude Code ignores hooks of plugin
  agents) or in Copilot, the RTK line of `delegation.md` goes into the payload as before.
- **RTK warning off:** `setup.py --enable rtk` turns on `suppress_hook_warning` in RTK's own config.toml (backup first;
  `rtk_bridge.py quiet`). Every command through RTK printed "No hook installed - run rtk init -g" into the context -
  tokens wasted and a suggestion against the design (Jarvis does not use `rtk init -g`).
- **Dashboard:** the RTK block carries `oversized_excluded` (outputs above the ~30k-character agent cap that
  `rtk gain` leaves out of its totals); when above zero, the dashboard and `statistics.md` warn that the real savings
  are higher.

## [1.15] - 2026-12-03

**Compact flow and triage in the router.**

- **Triage in the `jarvis` skill:** a request that changes code of the repository takes one of three lanes - direct
  (an agent, when no code changes), **compact flow** (`/jarvis quick`, aliases `compacto`, `rapido`) or the full
  `jarvis-dev`. Hard criteria for the compact lane (up to three files, one sentence, 1-3 tasks, nothing new, no
  sensitive surface, not a Jira epic), confirmed with the code graph; the JEV `route` decision gained the
  `jarvis-quick` option. In doubt, the full flow.
- **Compact flow** (`skills/jarvis-dev/references/quick.md`, run by the router without activating `jarvis-dev`):
  Specify inline (problem, 1-3 EARS criteria, out of scope) → Tasks (`tasks.md` with `**Profile**: quick`) → Execute
  (per-task cycle with gate and one commit, no Verifier) → Validation (business validation + code review, 2 rounds at
  most) → push, with a single question. Constitution read as a digest only (never regenerated); no Plan, no Entrega
  (documents on demand with `/jarvis dev delivery <ID_Task>`). A change that grows is escalated to the full flow.
- **Gates:** `validate_state.py` reads the `**Profile**` header of `tasks.md` (`--profile` overrides it): in the
  quick profile the Verifier report is not required - every task's hash in the range `<first>^..HEAD`, last gate
  green and clean tree prove the completion. `validate_validation.py` and `push_feature.py` inherit it through the
  chain. New label pair `Perfil`/`Profile` (`compacto`/`quick`, `completo`/`full`).
- **Dashboard:** runs carry a profile (`stats.py start --profile quick|full`, `stats.py profile`); a compact run shows
  only its four stages (Constitution, Plan, Verifier and Entrega as N/A), finishes when the Validation ends, and the
  general summary gained a `Profile` column and filter. `statistics.md` carries the `Profile` line.
- **Sizing question of `jarvis-dev`:** a Small scope that fits the compact flow offers it as an option.
- The `jarvis` skill now carries the same statistics hooks as `jarvis-dev` (they record nothing without an open run).

## [1.14] - 2026-11-30

**First public version.**

- **Agents:** 50 specialists in six categories (development, infrastructure, database, business, design and
  tools), compatible with Claude Code and GitHub Copilot.
- **`jarvis` skill:** a router that dispatches the agent named in the request or picks one or more agents for it.
- **`jarvis-dev` skill:** SDD flow Constitution → Specify → Plan → Tasks → Execute → Validation → Entrega (Delivery), with chained
  deterministic gates, one commit per task, an independent Verifier, business validation and code review of the whole
  feature, and a local statistics dashboard (time, tokens and estimated cost).
- **Configuration:** usage file outside the repository, per company (Jira, artifacts directory and language); the setup
  completes the new properties of each version without changing what was already filled in.
- **Language:** everything generated (artifacts, including headings, labels and statuses, `statistics.md` and Jira
  comments) follows the configured `language`, English by default; with `pt`, the structure is written in Portuguese.
  The gates accept both forms. Dashboard in Portuguese and English.
- **Integrations (optional):** Jira, JEV (TypeSafe) and RTK, all disabled until they are configured.
