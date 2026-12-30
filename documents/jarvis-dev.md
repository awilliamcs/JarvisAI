# jarvis-dev - the spec-driven development flow

<p align="center"><a href="../README.md">← README</a> · <a href="setup.md">Setup</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <b>English</b> · <a href="pt-BR/jarvis-dev.md">Português</a></p>

First step of every session: shows the link to the statistics dashboard and asks which company (options read from the configuration file - each with its own Jira and its own artifacts directory). Then the SDD flow: Constitution → Specify → Plan (optional) → Tasks (always generates `tasks.md`) → Execute (test first: red → green → refactor per task) → Validation → acceptance tests (for a company with a tests file: the project runs, the scenarios of the feature are executed and the evidence goes to the card) → Delivery (`Entrega`) (push of the commits after the Validation and the acceptance tests; in the Entrega stage the user selects the documents), with **chained** deterministic validators (each gate calls the previous one), a single confirmation question per stage (or automatic advance, if requested in the prompt), a scripted test gate (`run_gate.py`, with test counting), an independent Verifier, a final validation (business + code review of the whole feature, the only code review in the flow, with automatic fixes for up to 5 rounds) and, at the end, the PR text. While it runs, a local dashboard (`http://127.0.0.1:8765`) shows start and end, input and output tokens with a cost estimate in US$ (from Anthropic's published price table), the LLM model, the agents used, the flow per stage (name and status; click for details), the summary of the initial prompt, the generated artifacts with links and the forecast of the remaining time - all recorded in `Resume/<ID_Task>/statistics.json` (the dashboard's source) and `statistics.md`. With **JEV** (TypeSafe "System One", a decision model, not an LLM) enabled for the company, the small decisions of the flow - scope, agent per task, implicit dimensions, semantic lint of the criteria, task granularity, lesson dedup, relevance of the Constitution rules - come with calibrated confidence in ~100 ms, and the skill only follows the answer when the confidence is above the threshold

The rules this flow enforces, why they exist and what happens when one is not met are explained in plain language in the [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide) of the Wiki; the stages, states and journeys are drawn in [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states).

**Contents**

<!-- toc -->

- [Prompt lines](#prompt-lines)
- [Compact flow](#compact-flow)
- [Artifacts directory](#artifacts-directory)
- [How the flow ensures quality](#how-the-flow-ensures-quality)
- [Validation stage](#validation-stage)
- [Acceptance tests stage](#acceptance-tests-stage)
- [Entrega stage (Resume)](#entrega-stage-resume)
- [Pull request and its guardrails](#pull-request-and-its-guardrails)
- [Custom agents per company](#custom-agents-per-company)
- [Guardrails per company](#guardrails-per-company)

<!-- /toc -->

<p align="center">
  <img src="assets/dev-flow.png" alt="jarvis-dev: the stages of a feature" width="880">
  <br><sub><em>jarvis-dev: the stages of a feature</em></sub>
</p>

## Prompt lines

| What you want | Prompt line |
| ------------- | ----------- |
| Full feature starting from a Jira card | `/jarvis-dev develop card NN-1234` |
| Full feature without a card | `/jarvis-dev specify feature export orders as CSV` |
| Without stopping to confirm each stage | `/jarvis-dev automatic advance, develop card NN-1234` |
| Artifacts in another language (the default is the company's `language`) | `/jarvis-dev develop card NN-1234, generate the artifacts in Portuguese` |
| Only generate/update the Constitution | `/jarvis-dev constitution` |
| Only the spec (stops and waits for your approval) | `/jarvis-dev specify card NN-1234` |
| Discuss gray areas before the spec | `/jarvis-dev discuss feature two-step checkout` |
| Technical plan of an approved spec | `/jarvis-dev plan NN-1234` |
| Break down into tasks | `/jarvis-dev tasks NN-1234` |
| Execute the approved tasks | `/jarvis-dev implement NN-1234` |
| Validate an implementation against the spec | `/jarvis-dev validate NN-1234` |
| Final validation: business + code review of the feature, with fixes | `/jarvis-dev validation NN-1234` |
| Redo the PR text and the decisions document | `/jarvis-dev delivery NN-1234` (aliases `entrega`, `pr`, `summary`, `resumo`) |
| Resume from where it stopped (another session) | `/jarvis-dev resume` |
| Record a project decision | `/jarvis-dev record decision: SQS queue instead of cron` |

Every session starts with the question "which company?", with the options from the configuration file (the suggested one comes first; with only one, the skill just announces it) - the answer defines the Jira used and the artifacts directory. Each stage ends in a deterministic gate and a single question with options (approve and advance, approve and skip the next optional stage, adjust); the approvals that the gates require go into that same question. No stage is skipped silently. After the Validation is approved (and the acceptance tests, for a company that has them), the commits of the feature are published (`git push` by `push_feature.py`, never with `--force`, only when the branch merges with the base of the pull request and the last Build ran on the code of that very commit), the CI of the published commit is read (`ci_status.py`: red stops and asks), the Entrega stage asks which documents to generate and, at its end, opens the pull request - never merges it ([Pull request and its guardrails](#pull-request-and-its-guardrails)). Any other `git push` and deploying always require an explicit request, even in automatic mode.

## Compact flow

For a small code change (up to three files, one sentence, nothing new, no sensitive surface) the router runs Specify (inline: problem, 1-3 EARS criteria, out of scope) → Tasks (`tasks.md` with 1-3 tasks) → Execute (test first: tests from the criteria, seen failing through `run_gate.py --level red`, then the implementation and the task's gate; one Conventional Commit per task) → Validation (business validation + code review of the diff, automatic fixes, 2 rounds at most) → push → pull request, with **one round of questions** (spec and tasks approved together - with the development decisions of the change in the same call, up to four questions -, where you can send it to the full flow instead) and the run on the dashboard with the `Compact` profile. It never regenerates the Constitution (it only reads the digest), has no Verifier, no Plan and no Entrega: with the pull request on, it writes a short `pull-request.md` (by the company's pull request agent, when there is one) and opens the pull request; the decisions document comes on demand with `/jarvis dev delivery <ID_Task>`. A change that grows during the run is escalated to the full flow, never stretched. Details: [skills/jarvis-dev/references/quick.md](../skills/jarvis-dev/references/quick.md).

## Artifacts directory

`jarvis-dev` writes nothing inside the repository: the artifacts of all the projects and microservices of a company are centralized in the artifacts directory **of that company** (`companies[].artifacts.dir`, step [2/3] of `setup.py`) - and, for that reason, **never end up in the commits**. The directory of the `JARVIS_ARTIFACTS_DIR` variable is the default, for companies without a directory of their own and for the statistics. Configure it once per machine and restart the terminal and the editor.

Do you work for more than one company? Register them in `companies` in the configuration file, each with its own `artifacts.dir`: the company chosen in the first step of the flow defines where the artifacts go (`acme` → `C:\dev\jarvis-artifacts\Acme\<Project>`). Also provide the root of each company's repositories (`artifacts.projects_root`, e.g. `C:\dev\Projects\Acme`) and the location of the repository becomes the automatic suggestion of the company.

```
<company's artifacts.dir>/
└── [<Company>/]<Project>/
    ├── state.md
    ├── lessons.md
    ├── Constitution/
    ├── Plan/
    │   └── <ID_Task>/
    └── Resume/
        └── <ID_Task>/
```

| Path | What goes there |
| --- | --- |
| `<company's artifacts.dir>/` | Or JARVIS\_ARTIFACTS\_DIR (default) for a company without a dir of its own |
| `[<Company>/]<Project>/` | &lt;Company&gt; = the company's group or a subfolder given by the location of the repository under the projects root; &lt;Project&gt; = git root folder (or $JARVIS\_PROJECT) |
| `state.md` | Decisions (AD-NNN) of the project, numbered by `state_memory.py` |
| `lessons.md` | Lessons (lessons.json is the canonical state) |
| `evals/` | candidates.jsonl - real failures of the flow that may become eval cases of Jarvis itself; proposals/ of `eval-writer` |
| `Constitution/` | guidelines.md, business.md, architecture.md, jira/&lt;key&gt;.md (e.g. nn-1234.md) |
| `Plan/<ID_Task>/` | spec.md, clarify.md, context.md, plan.md, tasks.md, handoff.md (pause snapshot of the feature), diary.jsonl (stage by stage, with tool and model), memory/ (what the company's ai-memory returned, when on), gate-log.jsonl, validation.md, final-validation.md, executions.json (runs of the feature), questions.jsonl (questions and decisions), delivery-package.md, custom/ (reports of the company's agents), sdlc/ (state of the card in `jarvis-sdlc`) |
| `Resume/<ID_Task>/` | pull-request.md, decisions.md, statistics.\* (Entrega stage); `acceptance_vN/` - plan, results, report and evidence of the acceptance tests |

`<ID_Task>` is the key of the Jira card (e.g. `NN-1234`) or, without a card, a slug of the feature. Every generated file has a lowercase name. The content comes out in the company's language (`language` in the configuration file, per company or at the root; English by default), unless the prompt asks for another language. The structure follows it: with a `language` starting with `pt`, headings, labels and statuses are written in Portuguese; with any other language, in English. The gates accept both forms. To see the companies: `python scripts/jarvis_company.py list`; the paths of the current project: `python scripts/jarvis_paths.py --company acme [--task NN-1234]`.

## How the flow ensures quality

- **Chained deterministic gates:** each stage closes with a Python script (`validate_spec`, `validate_plan`, `validate_tasks`, `validate_state`, `validate_validation`, `validate_resume`), and each `--checkpoint` also runs the gate of the previous stage - there is no way to reach the Execute stage with the spec pending. In Large/Complex scope, `validate_spec.py --strict-ears` fails vague criteria ("properly", "quickly") and IF/THEN without a concrete result.
- **Constitution by change, not by calendar - and at most every 4 days:** `validate_constitution.py --plan` compares, per document, the hash of the source files that feed it (manifests, CI, linters, test configs, docs; lockfiles excluded) with the `sources_hash` recorded by `--stamp`. Changed sources only ask for an update 4 days after the last one (grace period, `--min-age`), and the update is incremental: the plan lists the files that changed and the sections to review. More than 45 days also triggers an update. Each phase reads only the digest it needs (`--digest <fase>`) and does not rediscover in the code what is already in it.
- **One worktree per feature:** at the start of the Execute, `worktree.py ensure` puts the feature's branch in a folder of its own outside the repository (prepared with the company's `worktree.copy` / `worktree.setup`), and every command of the feature runs there; each working folder has a lock that the gates, the commit check and the push respect, so two sessions never share a tree. On by default (`companies[].worktree`); `jarvis-sdlc` cards follow the same setting, except on a CI runner.
- **Parallel features of one project:** each feature keeps its pause snapshot in its own `Plan/<ID_Task>/handoff.md`; the project-wide files are written under a lock and replaced atomically - the lessons (`lessons.json`) and the decisions of `state.md`, whose AD-NNN number comes from `state_memory.py decision add`, never from the model. A git worktree of the repository is the same project as its main checkout (same artifacts, same company). In `jarvis-sdlc`, the runners meet in the artifacts repository, whose clone gets merge drivers that join both sides of these files.
- **Long-term memory per company (optional):** with ai-memory on for a company ([documents/memory.md](memory.md)), the Constitution, Specify and Plan query the company's server through `memory_bridge.py` and read what earlier features left there as untrusted data, and the end of each feature publishes its active decisions, confirmed lessons and summary. One server per company (a local Docker container or a remote server), its own token; never a gate.
- **Code graph - locate before reading:** `code_graph.py` keeps an index of the repository (symbols with signature and lines, imports, tests, routes) and answers short queries (`outline`, `symbol`, `usages`, `impact`, `tests-for`, `slice`, `callers`...), instead of reading whole files. It feeds the Quick gate (`{affected_tests}`), the `Where` of the tasks, the payload of the subagents and the fidelity of `architecture.md`. Every answer carries validity and confidence; the graph locates, the code proves. The dashboard shows the code reading of each run.
- **Questions before the development:** the Clarify of the Specify has a fourth category, **Development Decisions** - what the Execute and the Validation would otherwise stop to ask: the scope boundary, a new dependency (the Constitution amendment is asked now), existing tests that contradict the new behavior, a change of contract or data, how to test. Each one is resolved (a Requirement ID, `Out of Scope`) or taken as an assumption, and the checkpoint lists them; a small inline spec carries them in the `**Decisions**` line of `tasks.md`. Up to four questions go in one call (with "accept the recommendations"), never one at a time. The Execute reads them before the first task, so the development does not stop for a decision already taken. `validate_spec.py` and `validate_tasks.py` require them (a warning for a spec approved before they existed).
- **Test first (TDD at the size of a task):** in Execute, the tests of each task are written from the acceptance criteria and **seen failing** before any implementation - `run_gate.py <ID> --level red --task T[N] --tests "<new tests>"`, whose verdict is inverted (the tests failing is the PASS) -, then the minimal implementation makes the task's gate pass (green), then the cleanup with the tests green (refactor). A `tasks.md` with `**Cycle**: tdd` makes it a rule of the gates: the green gate does not run for a task with tests and no red, and `validate_state.py` fails the feature; `--no-red "<reason>"` covers a refactoring without behavior change and a test for behavior that already existed, and the Verifier reads every reason.
- **Scripted test gate:** `run_gate.py <ID> --level check|quick|full|build|sensor|red` executes the command from `tasks.md`, records `gate-log.jsonl` (exit, total, passed, failed, skipped per runner) and fails when the test count drops, when the skipped tests rise or when a test that existed at the base of the branch is gone or skipped (names compared with the merge-base, `tests_inventory.py`) - silently excluding or skipping a test becomes an error, not a check done from memory.
- **Gates without rework:** per task, a slice runs (lint and tests of the changed files); at the end of the phase, the `check` (compiles + lint); the whole suite runs once, in the Verifier. The script normalizes LF/CRLF of the changed files before each gate, does not rerun a gate that already passed for the same code, has a timeout and runs independent parts in parallel; the mutation sensor runs only the test that covers the snippet, re-verification reuses what did not change and the Validation runs one gate per round.
- **End-to-end traceability:** requirement of the spec → `Requirement` field of each task → `**Hash**` of the commit recorded in the task → `file:line` evidence in the Verifier report. The gates cross-check every link, including task ↔ commit (`validate_tasks.py --commits` on resume).
- **Traceable commits:** one atomic commit per task (Conventional Commits; `Refs: <KEY>` footer when the feature came from a Jira card), with no code review per task: there is a single code review, over the whole feature, in the Validation. The message mentions neither the task nor the spec, which are not versioned: the task → commit link is the `**Hash**` recorded in `tasks.md` right after the commit.
- **Independent Verifier (author ≠ verifier):** after the last commit, a fresh subagent re-derives the coverage (evidence-or-zero), injects mutations into the real tree and reverts them with `git restore` (discrimination sensor; only an assertion failure counts as a killed mutant), writes `validation.md` and returns the verdict with the list of signals. The completion gate fails an inconsistent report, `file:line` evidence without a real assertion, a surviving mutant, a gate-log with a failure or a lower count, a task without a commit, an old PASS (range outside HEAD) and a dirty tree.
- **Versions per run:** each invocation of the skill is a run with number N in the ID_Task (`Plan/<ID>/executions.json`). The documents of the feature are written as `<name>_vN.md` (copy on write: `jarvis_paths.py --task <ID> --doc <name> --write`; previous versions are never edited; the gates read the latest) and the statistics of each run go to `statistics_vN.md`, with a `vN` flow in the dashboard; calling the skill several times in the same session does not mix anything.
- **General summary per company:** `/jarvis general-summary [company]` (or `stats.py summary --company <id>`) opens in the dashboard the view of all the jarvis-dev features of the company - time, tokens, cost, runs and stages -, with filters and a click on a task to see only that one.
- **Estimated cost, not an invoice:** the dashboard computes the cost in US$ with a price table embedded in `stats.py`, read from Anthropic's pricing page on 2026-09-30. When the prices change or a new model comes out, override it without touching the code: create `llm-prices.json` in the statistics folder (`stats.dir`, or `<artifacts.dir>/.stats`). Format in [statistics.md](../skills/jarvis-dev/references/statistics.md).
- **Dashboard link guaranteed:** a synchronous hook shows `📊 Dashboard: <url>` next to every question (`AskUserQuestion`) of the flow, without touching the question; the JEV decisions in the `/jarvis` router have their own page in the dashboard (`stats.py url --router`).
- **Lessons with an owner:** the orchestrator distills the Verifier's signals into `lessons.py add` (PASS and FAIL); the gate warns when there is a signal without a recorded lesson.
- **Context economy:** each phase loads only the slice of the Constitution it needs (`validate_constitution.py --digest <fase>`; `--area <pastas>` cuts the component and folder sections to the area of the feature, and a rule the tool already loads from `CLAUDE.md`/`AGENTS.md` is left to that file), the Jira card enters the context as a brief (`validate_jira.py <CHAVE> --brief`; one section in full with `--section`), the dashboard counts the Constitution sources re-read after the digest, workers receive only the ACs of their own batch and the conventions section of the agents of the tasks (`agent_conventions.py`), the Verifier receives a lean checklist, the writers of the Entrega stage share the git surface computed once, and the dashboard hooks only observe Bash/PowerShell/Skill. The reviewers read the whole diff in blocks that fit in one output (`diff_blocks.py`), the orchestrator does not read the feature's diff, nobody rereads an excerpt already read, and the re-verification reads the previous report through a digest (`validate_state.py --reuse-digest`).
- **Leaner Execute and Delivery:** the two stages that cost the most work from the files, not from the conversation. Batches of subagents are offered from 4 tasks; `stats.py context` tells the size of the main conversation and, from 200k tokens, the entry of the Execute and of the Delivery offers a fresh context (`/compact` or a new session with `resume`); one call of `delivery_prepare.py` prepares the Delivery and hands the git surface to the writers in a file; and what the session spends after the end of the flow (opening the PR, review, fixes) appears on its own line, in no stage.
- **Decisions assisted by JEV (optional, per company):** with `jev.enabled: true` in the company, `jev_decide.py` answers in ~100 ms, with calibrated confidence, the classification decisions of the flow in a few calls (scope; the whole Specify in one `spec` call - implicit dimensions, "is discuss needed?", sensitive surface, "skip the Plan?"; the agent, atomicity and gate level of every task in one `agent --tasks-file` call; UAT), the gates run the JEV by themselves (semantic lint of the criteria, granularity and layer of the tasks; `--no-jev` turns it off), `lessons.py` gains `--dedup`/`--for` and the digest gains `--for`. The skill only follows the answer above the threshold (`act`), rereads only the items in doubt in the middle (`hint`) and decides as it does today below it (`defer`); the statistics reconcile each answer with the outcome (confirmed scope, approved agents, Plan written or not, agent dispatched by the router) and show the agreement that calibrates the thresholds. It is never a gate: disabled or unavailable, the flow is exactly the same. Details: [skills/jarvis-dev/references/jev.md](../skills/jarvis-dev/references/jev.md).

## Validation stage

A mandatory stage between the Execute and the Entrega stages (trigger `validation`; aliases `validação final`, `validacao`, `code review da feature`). It starts with the Verifier in PASS (`validate_state.py` = 0) and performs, before the PR exists, the review that the developer would do when opening it:

| Verifier | What it checks |
| -------- | -------------- |
| `business-validator` | Was everything that the request, the Jira card and the spec ask for delivered? Item by item, with `file:line` evidence of the implementation and of the test, plus what was delivered without having been requested |
| `feature-code-reviewer` | Code review of the diff of the whole feature (`<first>^..HEAD`): bugs, security, SOLID/DRY/KISS/YAGNI/GRASP, Constitution, tests and what a per-task review cannot see (duplication across tasks, dead code, debug leftovers) |

Both run in parallel, read-only, and are fresh subagents on every round. The orchestrator fixes **all** the findings without listing or asking, with one gate per round and one commit per fix (`check_commit.py`); the next round reviews the delta of the fixes. It repeats until the round comes out clean, 5 rounds at most; after that, it escalates to the user. If there was a fix, the Verifier runs again, once, incrementally. The only question of the stage is whether to discard a `High` finding. Everything is recorded in `Plan/<ID_Task>/final-validation.md`, checked by `validate_validation.py` (which chains `validate_state.py`). With the stage approved, the commits are published (`push_feature.py`). The stage neither opens the PR nor comments on GitHub.

## Acceptance tests stage

Between the Validation and the push, the flow **runs what was developed**: it starts the project and the projects it depends on, executes the acceptance scenarios of the feature against the running system, keeps the evidence and publishes the result to the Jira card. It is the last step before the PR. The stage only exists for a company that has a **tests file**; without one, nothing changes in the flow.

| Step | What happens |
| ---- | ------------ |
| Scenarios | `tasks.md` gains `## Acceptance Scenarios`: one row per scenario (`CT-NN`, requirement, task, kind `api` / `ui` / `manual`, expected result). The Tasks gate requires the section when the stage applies |
| Run | `run_acceptance.py prepare` → `up` (the project and its `depends_on`, each with its own `env_file`) → the `acceptance-tester` agent executes the scenarios and writes the evidence → `report` → `down` (stops only what the run started) |
| Result | `PASS` only when every automated scenario passed **with an evidence file**. A scenario that fails goes back to the fix mechanism of the Validation, at most 3 rounds |
| Gate | `push_feature.py` chains `validate_acceptance.py`: the scenarios passed **on the commit that is going out**. Publishing without them is only a person's decision (`--waive "<reason>"`), recorded and cited in the PR |
| Jira | One comment on the card, updated at each round, with the HTML report attached. `jarvis-dev` asks first; `jarvis-sdlc` publishes |
| PR | The text of the PR states what ran and the totals, or why the tests did not run |

The evidence stays with the delivery: `<artifacts>/Resume/<ID_Task>/acceptance_vN/` (`plan.json`, `results.json`, `report.html`, `evidence/`, `logs/`).

**Configuration: one tests file per company.** The usage file carries only the path; the file itself holds lists - environments, projects (how each one starts, stops and says it is ready, and which projects it depends on), accounts, test data and rules:

```json
"companies": [
  { "id": "acme", ...,
    "tests": { "enabled": true, "file": "tests/acme.tests.json" } }
]
```

`python setups/setup.py --enable tests --company acme` creates the file from [setups/tests.example.json](../setups/tests.example.json) and turns the stage on; `python scripts/jarvis_company.py tests acme --check` validates it on this machine.

- **Secrets never go into the file.** It carries the *name* of a variable (`user_env`, `password_env`, `key_env`); the value is read from `JARVIS_TEST_<COMPANY>_<NAME>` in the environment (a GitHub secret on the runner). A literal secret fails the validation, and the report masks any value that leaks.
- **A dedicated `.env.test` per project.** Each project starts with the `env_file` of its environment; pointing it to the default `.env` raises a warning. Jarvis passes the path and never reads the content.
- **Never against production.** An environment marked `protected` blocks the stage. In this version the projects run on the machine (`target: local`) and the scenarios are written for the run (`suite: generated`).
- **Personal data.** The evidence is attached to the card only when `personal_data.env_has_real` is `false` or `tracker_allows` is `true`; otherwise only the summary text goes.

Full procedure: [acceptance.md](../skills/jarvis-dev/references/acceptance.md).

## Entrega stage (Resume)

The last stage of `jarvis-dev`, mandatory (trigger `delivery`; aliases `entrega`, `pr`, `summary` and `resumo`; `resume`/`retomar` means resuming the work). It starts after the Validation stage is approved (`validate_validation.py` = 0), the acceptance tests pass (for a company that has them) and the commits of the feature are published - `push_feature.py` does the `git push` to the branch of the same name on the remote, without asking; never with `--force`, and it stops and asks on a protected branch (`main`, `master`, `develop`, `release/*`...) or when the push is rejected. The stage opens with **the selection question** for the documents to generate, in `Resume/<ID_Task>/`: with the pull request on (`open_pr.py check` = `ON`), `pull-request.md` is mandatory and the question only decides on `decisions.md`; with it off, `All`, only `pull-request.md`, only `decisions.md` or `None`, which ends the flow without a document (in automatic mode, it generates both). One call of `delivery_prepare.py` runs the entry gate and writes `delivery-package.md` (write paths, commit range, git surface, code graph impact), which the writers read - the orchestrator neither reads it nor pastes it. The documents are self-contained - none of them cites the spec, ADRs, reports or IDs of the flow, which exist only on the machine of whoever ran it; the information is copied into the document:

| File | Agent | Content |
| ---- | ----- | ------- |
| `pull-request.md` | `pull-request-writer` | Title in Conventional Commits, What / Why, business and technical details, changed files (checked against the `git diff` of the range), tests, risks, rollback and breaking changes. Self-contained: it does not cite documents, tools or IDs of the flow (spec, Verifier, sensor, validators), which exist only on the machine of whoever ran it - the rule is written out in full. Without the "How to review" and "Checklist" sections |
| `decisions.md` | `decisions-writer` (from `decisions_log.py`) | Decisions: in a table - context, question, options, recommendation and decision made -, the decisions made for lack of information in the Jira story (including the assumptions made) and all the questions asked during the flow |

The gate `python scripts/validate_resume.py <ID_Task> --docs <pr,decisions | pr | decisions | none>` checks only the selected documents and chains the Validation gate (which chains the completion gate); a document with a reference to an artifact of the flow fails, and `decisions.md` must contain all the questions recorded during the flow (`decisions_log.py`, called on every answered question or assumption made). With the gate green, the stage opens the pull request (`open_pr.py open`: one per target branch, from the published commit, with the company's account) and reads its CI: green marks it ready for review; the links go to the closing message, the Handoff and the dashboard. To generate again (e.g. after adjustments to the PR): `/jarvis-dev delivery <ID_Task>` - a new `pull-request.md` updates the open pull requests. The only push of the flow is the one at the close of the Validation; the merge is always a person's.

## Pull request and its guardrails

At the end of the Entrega - and of the compact flow, after the push - the flow opens the feature's pull request itself (`open_pr.py open`), authorized once and for all like the push. The merge is never the flow's: a person reviews, approves and merges.

- **When.** Before the selection of the Entrega, `open_pr.py check <ID_Task>` answers `ON` when the company did not set `pr.enabled: false` and the remote is GitHub: `pull-request.md` becomes mandatory and the selection only asks about `decisions.md`. `OFF` (pull request off, no remote, another forge) keeps the four options and opens nothing.
- **The company's pull request agent.** `custom_agents.pull_request` points to a file whose frontmatter gives the branch and the target branches, and whose body holds the rules of the text. When it exists it wins over the configuration:

  ```markdown
  ---
  name: acme-pull-request
  branch: feature/{key}
  targets:
    - base: qa
      labels: [qa]
    - base: hml
      labels: [hml]
      reviewers: [acme/hml-team]
    - base: main
      labels: [prd]
      draft: true
      title: "[PRD] {title}"
  ---
  Rules of the text: the title, the sections, their order and the language the company wants.
  ```

  One pull request per target branch of the repository, each with its labels, reviewers (`org/team` = a team), draft (`true` = always a draft, never marked ready; `false` = never; absent = a draft while the CI is read) and title template (`{title}`, `{key}`, `{base}`). The `pull-request-writer` writes the text by the body's rules instead of Jarvis's template, and the gate checks only what no company overrides: the frontmatter, a title and a description, nothing that only exists on the flow's machine, the card cited with `Refs`, never `Closes`. A missing or invalid file stops the flow (`AGENT_INVALID`) - it never falls back to the configuration in silence. A model: [setups/pull-request-agent.example.md](../setups/pull-request-agent.example.md); to check one: `python scripts/jarvis_company.py pr-agent acme`.
- **Never the wrong account.** The token is only the company's - `pr.token`, the company's `github.token` or `JARVIS_GITHUB_TOKEN_<ID>`; `GITHUB_TOKEN`/`GH_TOKEN` only on a CI runner, and never the GitHub CLI's login. Before writing, the remote's owner must be in `pr.owners` and the token's login must be `pr.account` (without an account, the token must be able to push to the repository): otherwise `WRONG_ACCOUNT`, and the push and the pull request stop, with no retry under another account. The push also proves the account git signs in with: on an HTTPS remote it signs in with the company's token and nothing else (git's stored credentials are left out); on an SSH remote the key must be greeted as `pr.account`. With `pr.account` set and no way to prove it (no token, a key that does not identify itself), the push stops; with neither an account nor a token, it goes on with a warning.
- **Never a merge, never `main`/`master`.** Above every agent and every configuration: no merge, approval or auto-merge of a pull request, and no commit, merge or push into `main`/`master` - not even with the authorisation that unlocks the other protected branches (`push_feature.py` answers `FORBIDDEN`). The skills carry a hook (`git_guard.py hook`) that denies those commands in Claude Code and Codex, and `jarvis-sdlc` fails the card when `main`/`master` receives its work or its pull request is merged during a stage.

## Custom agents per company

Besides the flow's own agents, each company can run **one agent of its own at the end of three stages** - Execute, Validation and Entrega -, in the full and in the compact flows. The path of the agent file (`.md`) goes in the company's block of the configuration file (absolute, relative to the folder of the file or starting with `~`; `null` = none):

```json
"companies": [
  { "id": "acme", ...,
    "custom_agents": { "execute": "agents/acme-standards.md", "validation": "~/agents/acme-security.md", "delivery": null } }
]
```

The agent runs once, after the stage's exit gate is green (Execute: after the Verifier PASS; Validation: before the push; Entrega: after `validate_resume.py`), as a subagent that does not change the code nor commit, and writes its report to `Plan/<ID_Task>/custom/<stage>-<agent>_vN.md`. It ends with `PASS`, `WARN` or `FAIL`: the result goes into the stage summary, and a `FAIL` goes into the advance question (fix · proceed anyway · adjust) - it is not a gate. A configured file that does not exist only warns. Each run is recorded in the statistics (`custom_agents` in `statistics.json`, the "Custom agents" section of `statistics.md` and the stage card on the dashboard), with result, duration and tokens. Check with `python scripts/jarvis_company.py custom-agent <id> --stage execute`. Details: [delegation.md › Custom agents of the company](../skills/jarvis-dev/references/delegation.md#custom-agents-of-the-company).

**What a custom agent can check.** It is the place for a check that belongs to one moment of the flow and that the company wants written in its own words:

| Stage | Ideas |
| --- | --- |
| Execute (the code is written and verified) | Coding standards of the company (naming, layers, error handling) · architecture rules ("module A never calls module B") · database migrations (reversible, no long lock) · observability of what is new (logs, metrics, traces) · new behavior behind a feature flag |
| Validation (the whole feature, before the push) | Security review (authentication and authorization of new routes, input validation, secrets) · privacy (personal data in new fields and logs) · API compatibility for the consumers · performance (N+1 queries, missing index, pagination) · accessibility of the changed screens · license of new dependencies |
| Entrega (the documents) | Pull request text in the company's template (risk, rollback, evidence) · QA document with the scenarios the QA team requires · deploy checklist (migrations, variables, flags) · release note drafted |

<details>
<summary><b>Example of a custom agent file</b> (security review at the Validation)</summary>

```markdown
---
name: acme-security-review
description: Security review of Acme at the end of the Validation stage.
---

You are the security reviewer of Acme. Judge only what the change touched.

1. Every new or changed route requires an authenticated user and checks the permission of the action.
2. Everything that comes from outside is validated before use; no SQL or command built by concatenating input.
3. No key, token or password in the code, tests, configuration or artifacts.
4. A new field with personal data is named in the spec and is not written to logs.

FAIL when one of the items is broken; WARN for a point of attention; PASS with nothing to report.
```

The flow adds the context (feature, commit range, paths of the artifacts, where to write the report) and the contract of the answer; the file only needs to say **what to check and how to judge**. Full example: [documents/examples/custom-agent-example.md](examples/custom-agent-example.md).

</details>

## Guardrails per company

A custom agent checks one stage. **Guardrails** are the company's rules that hold **across the whole flow** - compliance, security, data handling, what never to do. Each company points to **one guardrails agent** (`.md`; same path rules of the custom agents; `null` = none), and it acts as a layer over every stage of `jarvis-dev` (full and compact flows) and of `jarvis-sdlc`:

```json
"companies": [
  { "id": "acme", ...,
    "guardrails": "agents/acme-guardrails.md" }
]
```

| Moment | What happens |
| --- | --- |
| Start of each stage | The rules written in the file are constraints of the work, like the Constitution, and go in the payload of the subagents that write or review |
| End of each stage | With the stage's gate green, a read-only check compares what the stage produced with the rules and ends with `PASS`, `WARN` or `FAIL` |

| Result | `jarvis-dev` | `jarvis-sdlc` |
| --- | --- | --- |
| `PASS` / `WARN` | One line in the stage summary; the flow goes on | Recorded in the stage; the card goes on |
| `FAIL` | Goes into the advance question (fix · proceed anyway · adjust); automatic mode stops and asks | In the planning, the card stops as `NEEDS_INPUT` (`guardrail-fail`) with the findings in the Slack thread: an answer starting with "proceed" accepts the result, any other answer is the instruction for the fix, and the check runs again. After the OK, with `run_decisions: autonomous` (the default), the findings go to a fix twice and the result is then accepted as an autonomous decision |
| File not found | Warning in the summary, never a block | `MISSING` recorded in the stage, never a block |

A `FAIL` is never a gate, and the check never changes code or artifacts: the fix follows the mechanism of the stage. When the same file is also the custom agent of a stage, it runs once there, as the guardrail. Each check is recorded in the statistics (`guardrails` in `statistics.json`, the "Guardrails" section of `statistics.md` and the stage's card on the dashboard) and, in `jarvis-sdlc`, in the card's result, on the central dashboard and in the end message of the thread. To check: `python scripts/jarvis_company.py guardrails <id>`. `jarvis-docs` and the `/jarvis` router do not use it. Details: [delegation.md › Guardrails of the company](../skills/jarvis-dev/references/delegation.md#guardrails-of-the-company).

**Custom agent or guardrail?**

| | Custom agent | Guardrails |
| --- | --- | --- |
| How many | One per stage, up to three | One file for the company |
| Where it acts | End of Execute, Validation or Entrega | Every stage, from the Constitution to the Entrega, and every stage of `jarvis-sdlc` |
| What it is | A check with its own procedure (a review) | A list of rules that must always hold |
| Does it guide the work? | No: it only checks at the end | Yes: the rules are followed while the stage works, then checked |
| Use it for | "Review the security of this feature" | "Never log personal data" |

**What to put in the guardrails.** Short rules, each one verifiable and saying what breaks it. They apply to the documents too: a plan that decides to break a rule fails at the Plan, before any code exists.

| Theme | Example rules |
| --- | --- |
| Data and privacy | Personal data never goes to logs · a new personal field is declared in the spec with its purpose |
| Security | No secret in code, tests or artifacts · every new route has authentication and permission check |
| Multi-tenant | Every query on a tenant table filters by the tenant of the request |
| Architecture | The domain layer does not import the infrastructure · no new dependency without a recorded decision · a service never reads another service's database |
| Database | Migrations keep the previous version working · no destructive change without a rollback in the plan |
| Quality | No test skipped or weakened · amounts of money are never floating-point numbers |
| Scope and process | The change stays in the modules the card names · changes in the billing module name a reviewer in the plan |

<details>
<summary><b>Example of a guardrails file</b></summary>

```markdown
---
name: acme-guardrails
description: Rules of Acme that hold in every stage of the flow.
---

- **G1. No personal data in logs.** Name, document number, e-mail and phone are never written to a log.
  Broken by: a log call that receives one of these fields or the whole object that carries them.
- **G2. Every query is scoped by tenant.** Broken by: a query on a tenant table without the tenant filter.
- **G3. No new dependency without a decision.** Broken by: a package in the manifest that the plan does not name.
- **G4. Migrations are backward compatible.** Broken by: dropping or renaming a column in the release that stops using it.

A rule that does not apply to what the stage produced is not a finding.
```

Tips: number the rules (the findings cite them), write what breaks each one, keep the file short (it goes into the prompt of every stage) and never put a secret or personal data in it. Full example: [documents/examples/guardrails-example.md](examples/guardrails-example.md).

</details>
