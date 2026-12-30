# Tasks

**Goal**: Break the work down into GRANULAR, ATOMIC tasks. Clear dependencies. The right tools. A sequential execution plan by phases.

**Mandatory phase, in every scope.** Tasks is never skipped and always writes `<artefatos>/Plan/[ID_Task]/tasks.md` - even in a Small feature, with one or two tasks. The scope changes the size of the file, not its existence. Execute only starts with the `tasks.md` approved by the user and `validate_tasks.py <feature> --checkpoint` = 0. A request to "go straight to the code" is answered by explaining that the phase is mandatory and offering the leanest possible `tasks.md`.

**Structure names:** the section, field and status names cited here are the English structure of [tasks-template.md](tasks-template.md). When the artifacts' language is Portuguese, use the Portuguese names of [tasks-template.pt-BR.md](tasks-template.pt-BR.md) (`Protocolo de Execução`, `Aprovado por`, `Data`, `Modo de avanço`, `Idioma`, `Empresa`, `Perfil: completo | compacto`, `Ciclo: tdd`, `Execução: inline | lotes`, `Agente`, `Desvio da spec`, `(modificar)`); the names that are English in both (`Test Coverage Matrix`, `Gate Check Commands`, `Acceptance Scenarios` and its columns, `Not covered`, `Execution Plan`, `Task Breakdown`, `What`, `Where`, `Depends on`, `Tests`, `Gate`, `Hash`, `Status: Draft | Approved | In Progress | Done`) do not change. `validate_tasks.py` accepts both.

## Why granular tasks?

| Vague task (BAD)    | Granular tasks (GOOD)                       |
| ------------------- | ------------------------------------------- |
| "Create form"       | T1: Create email input component            |
|                     | T2: Add email validation function           |
|                     | T3: Create submit button                    |
|                     | T4: Add state management                    |
|                     | T5: Connect form to the API                 |
| "Implement auth"    | T1: Create login form                       |
|                     | T2: Create sign-up form                     |
|                     | T3: Add token storage utility               |
|                     | T4: Create auth API service                 |
|                     | T5: Add route protection                    |

**Benefits of granularity:**

- **Agents do not get it wrong** - Single focus, no ambiguity
- **Easy to test** - Each task = one verifiable outcome
- **Clean commits** - Each task = one atomic, reversible commit
- **Isolated errors** - One failure does not block everything else

**Rule**: One task = ONE of these:

- One component
- One function
- One API endpoint
- One file change

---

## Process

### 1. Review the Plan

**Entry gate:**

- With `plan.md`: `python3 <jarvis-root>/scripts/validate_plan.py <feature> --checkpoint` must pass (the Architectural Review was approved). If it fails, go back to [Plan](plan.md) - do not break an unreviewed plan into tasks.
- Plan skipped (with the user's confirmation): `python3 <jarvis-root>/scripts/validate_spec.py <feature> --checkpoint` must pass. Small inline spec: the one-line spec confirmed in the chat goes into the header of the `tasks.md` (`**Spec**: inline - <sentence>`), together with its development decisions (`**Decisions**: <topic: decision> · ...`, or `none - <reason>`; `**Decisões**` in a Portuguese one): with no `clarify.md`, that line is where the Execute finds them. `validate_tasks.py` requires it for an inline spec.
- Plan missing without the user having confirmed the skip: stop and ask - do not go on in silence.

**Inputs of the phase (read them before creating the tasks):**

- `<artefatos>/Plan/[ID_Task]/spec.md` - the **Requirement Traceability** sections and the acceptance criteria: every requirement in the spec must become at least one task (`Requirement` field), and `validate_tasks.py` cross-checks the two.
- `<artefatos>/Plan/[ID_Task]/plan.md` (when it exists): its components, API contracts, data models and dependencies become tasks.
- `<artefatos>/Plan/[ID_Task]/context.md` (when Discuss ran): the **Implementation Decisions** and **Feature Boundary** sections constrain the tasks - especially with Plan skipped, this is where the user's decisions reach Tasks.
- `<artefatos>/state.md` › **Decisions** section (active AD-NNN entries): project constraints the tasks must respect - especially with Plan skipped.
- Confirmed lessons: `python3 <jarvis-root>/scripts/lessons.py list --status confirmed --for "<resumo da feature>" --company <id>` (`--for` keeps only the relevant ones; ignored without the JEV) - signals such as `surviving_mutant` and `ac_gap` guide the Test Coverage Matrix and the assertions.
- The sensitive surface decided in the Specify (`detail.sensitive` of `jev_decide.py spec`, or your own sweep) and confirmed in the Plan: it becomes the `**Security**` header of `tasks.md` (`none`, or the surfaces, e.g. `auth, payments`); with any surface, the tasks that touch it name the `security-specialist` in `Tools` and the Execute consults it.
- The Constitution digest for the phase - `python3 <jarvis-root>/scripts/validate_constitution.py --digest tasks --company <id>` (Test strategy, Definition of Done, Environments and CI/CD): each task follows the testing strategy and the DoD, and no task introduces a dependency outside the allowed list.

### 1.5. Generate the Test Coverage Matrix (ALWAYS)

This step ALWAYS runs - there is no precondition. Decide which of the two paths to follow and then generate the sections below: the Test Coverage Matrix, the Gate Check Commands and the [Pre-PR Coverage](#pre-pr-coverage) (each CI step of a pull request mapped to the part of the Build that runs it).

**Step 0 - Read the project's quality/testing guidelines (ALWAYS, before anything else).**

**Primary source: the Constitution.** `guidelines.md › Test strategy` (test types, tool, minimum coverage) and `architecture.md › Environments and CI/CD` (CI commands) were already generated by scanning these same sources - `python3 <jarvis-root>/scripts/validate_constitution.py --digest tasks` prints exactly the sections needed. Start from them.

Then scan the project **only for what the Constitution does not cover** (e.g. a test location glob, a new command that is not there yet). Stack-agnostic sources (illustrative, not exhaustive):

- Convention files for agents/AI, if the repository has any: `AGENTS.md` (the vendor-neutral standard) and any tool-specific rules file or directory the project uses
- Contribution guides: `CONTRIBUTING.md`, `docs/` (sub-documents on testing, quality or standards), the testing section of the README
- Tool configuration: coverage thresholds in the test runner configuration (e.g. `jest.config.*`, `vitest.config.*`, `pytest.ini`, `.nycrc`, coverage targets in the `Makefile`, coverage gates in CI)

If the scan reveals that the Constitution is out of date (a command that no longer exists, diverging coverage), record it as an amendment proposal - do not silence the difference.

**If guidelines are found:** the Coverage Expectation (see the matrix below) follows those guidelines. The samples of existing tests fill gaps only in style/location/framework. Cite the specific files found in the matrix's provenance note.

**If no guideline is found:** apply the strong default - cover every spec AC and every listed edge case; domain/business logic maps 1:1 to the spec's ACs; routes/e2e cover happy path + edge cases + error paths. This default may exceed the repository's current depth, and that is intentional.

**Decision:**

- **There are tests in the repository** → infer the matrix and the gate commands by sampling the codebase.
- **There are no tests at all** → first read the development decisions (the `How to test` topic of the `## Development Decisions` of `clarify.md`, or the `**Decisions**` line of an inline spec): when they already say which tests and commands, use them without asking. Otherwise ask the user: "Which test types will this project use (unit / integration / e2e / none)? Which commands run them?" <!-- stop:no-tests -->

**How to infer (path 1 - existing tests):**

1. **Sample test files.** Locate 5-10 existing test files. Map each file's location relative to its source file to identify which code layers are exercised and at which level (unit, integration, e2e). Use these samples for style, location patterns, framework and test type - and as a **floor** (never produce tests less thorough than the existing ones for the same layer). The existing tests are NOT a thoroughness ceiling; the thoroughness target comes from the spec's ACs, the listed edge cases and the guidelines (or the strong default). The Coverage Expectation column records the target per layer.
2. **Discover the commands from the repository.** Do NOT invent commands and do NOT assume an ecosystem. Read the project's own build/task manifests, test configuration and CI workflows to extract the real commands - for example: `package.json` / `project.json` (JS/TS), `Makefile`, `pyproject.toml` / `tox.ini` / `pytest` (Python), `Cargo.toml` (Rust), `go test` invocations (Go), `pom.xml` / `build.gradle` (Java/Kotlin), `Gemfile` / `Rakefile` (Ruby), `composer.json` (PHP), `.github/workflows` / `.gitlab-ci.yml`. The list is illustrative; detect what this repository actually uses. Also capture the **linter/formatter** command (e.g. the configured `lint`/`format`/`typecheck` script, or a `.pre-commit-config`, `.golangci.yml`, `ruff`/`eslint`/`biome` configuration) and how to run it **on just a few files** - it goes into the Quick (changed files), the Check and the Build.

**Output contract - render these two sections literally in `tasks.md`** (the exact headings the following phases refer to):

---

## Test Coverage Matrix

> Generated from the codebase, the project guidelines and the spec - confirm before Execute. Guidelines found: [list the files, e.g. `AGENTS.md`, `jest.config.ts` - or "none - strong defaults applied"].

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| [layer] | [unit/integration/e2e/none] | [depth target for this layer] | [glob or path pattern] | [command] |

**Coverage Expectation values** - set them from the guidelines first; use the strong defaults when no guideline applies:

| Layer type | Strong default (no guideline) |
| ---------- | ----------------------------- |
| Domain / business logic (service, use-case, domain model) | All branches; 1:1 with the spec's ACs; every listed edge case has a test |
| Route / controller / e2e / integration | All the routes in scope: happy path + every listed edge case + error/failure paths |
| Repository / data access | Main query paths + error handling; infer from the existing repository tests |
| Entity / config / schema | none - `check` gate only |

These defaults may exceed the repository's current depth. That is intentional - they are a **target**, not a reflection of what already exists.

*Example (filled in):*

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Service | unit | All branches; 1:1 with the spec's ACs; all listed edge cases | `src/**/__test__/*.spec.ts` | `yarn test:unit` |
| Repository | integration | Main query paths + error paths | `src/**/__test__/*.e2e-spec.ts` | `yarn test:e2e` |
| Controller/Resolver | e2e | All routes: happy + edge + error | `src/**/__test__/*.e2e-spec.ts` | `yarn test:e2e` |
| Entity / Config | none | - (`check` gate only) | - | `check` gate only |

## Gate Check Commands

> Generated from the codebase - confirm before Execute.

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Check | End of each phase and tasks without tests (config/entity) | [project compilation/typecheck + lint, WITHOUT tests] |
| Quick | After tasks with unit tests only | [lint/typecheck of the changed files + the tests related to them] |
| Full | After tasks with e2e/integration tests | [unit + e2e tests of the areas the feature touches] |
| Build | Once, at the end of Execute (Verifier) | [build + lint + all the tests] |
| Sensor | Each mutation of the Verifier's sensor and the red run of each task (the new tests, before the implementation) | [test runner only on `{tests}`] |

> **Who runs what:** each task runs the gate in its `Gate` field; the **last task of each phase** runs,
> in addition to it, the **Check** (the whole project compiles and passes lint, without repeating the suite); a task without tests runs only
> the Check. The full **Build** (build + lint + whole suite) runs once, in the Verifier, after the last commit.
> A task with tests runs, before its implementation, the **red** (`--level red --tests "<new tests>"`): the Sensor row on the tests
> it has just written, expected to fail; the task's gate does not run without it.
> See [implement.md](implement.md) › Tiered gates.
>
> **Execution:** the gates run through `python3 <jarvis-root>/scripts/run_gate.py <ID_Task> --level <check|quick|full|build|sensor|red>`,
> which executes the command from this table, records `Plan/[ID_Task]/gate-log.jsonl` and fails a lower test count, more skipped tests and a test of the base of the branch that is gone or skipped.
> The commands must run from the repository root and exit with a code ≠ 0 on failure.

**How to write the commands (this is where Execute's time is won or lost).** The numbers from 51 features: the Build is 64% of the gate time and, in frontends, a "Quick" that runs almost the whole suite takes minutes per task; three out of every four failed Builds went down because of lint or compilation, not because of a test.

1. **Quick is a slice, not the suite.** Use the `run_gate.py` markers, which become the changed and not yet committed files (with a clean tree, those of the last commit): `{changed}`, `{changed:ts,tsx}` (by extension), `{changed_dirs}` and `{changed_dirs:go}` (folders, in the `./dir` format); and `{affected_tests}`, `{affected_tests:ts,tsx}` and `{affected_test_dirs:go}`, which become the **tests the code graph reaches** from the changed files (the test itself, those in the same package, those that import the file up to 2 levels away and the neighbors with the same name; more than 60 become their folders). A segment between `&&` whose marker comes out empty is skipped. Never `./...`, never the runner without a path - `validate_tasks.py` warns.
2. **Static checking first, and already in the Quick.** Lint and typecheck of the changed files run before the tests: a lint error shows up in seconds, not in a Build that takes minutes.
3. **Check = the project compiles and passes lint.** Project typecheck/compilation and incremental lint (`--new-from-rev=<base>` in golangci-lint, eslint cache), without tests.
4. **Build is the only one with the whole suite** and the only place for `-count=1` (Go) or equivalent: at the other levels the runner's test cache is welcome.
5. **Independent parts in parallel:** separate them with ` +++ ` (e.g. `npm run lint +++ npm run build +++ npx vitest run`); the first one that fails takes the others down. Use it only when the parts do not compete for the same artifact; if the machine runs out of CPU, go back to `&&`.
6. **Sensor = the runner only on the test that covers the mutation**, with `{tests}` (the Verifier passes `--tests "<arquivo ou filtro>"`). The same row serves the **red** of each task (`--level red --tests "<the task's new tests>"`), so keep it free of lint and build steps that would fail for another reason; a project that needs a different command for it adds a `Red` row.
7. **Line endings are not the commands' business:** `run_gate.py` normalizes LF/CRLF of the changed files before running and `check_commit.py` checks the stage.

*Examples (adjust to the repository's real scripts - do not invent commands):*

| Stack | Check | Quick | Build | Sensor |
| ----- | ----- | ----- | ----- | ------ |
| TS + Vitest | `npx tsc -b +++ npm run lint` | `npx eslint {changed:ts,tsx} && npx vitest related --run {changed:ts,tsx}` | `npm run lint +++ npm run build +++ npx vitest run` | `npx vitest run {tests}` |
| Go | `go build ./... && go vet ./... && golangci-lint run --new-from-rev=<base> ./...` | `go vet {changed_dirs:go} && go test {changed_dirs:go}` | `go build ./... && go vet ./... && golangci-lint run ./... && go test -count=1 -v ./...` | `go test -count=1 {tests}` |
| Python | `ruff check . && mypy .` | `ruff check {changed:py} && pytest {changed_dirs:py}` | `ruff check . && mypy . && pytest` | `pytest {tests}` |

`vitest related` and `jest --findRelatedTests` run the tests that import the changed files; in Go, `{changed_dirs:go}` runs the touched packages (dependents are left for the Build). When the runner has no "related" (pytest, `go test`, mocha) or you also want the packages that depend on the changed one, use `{affected_tests...}`: `pytest {affected_tests:py}`, `go test {affected_test_dirs:go}`, `npx vitest run {affected_tests:ts,tsx}`. Without a graph for the language, the marker covers only the tests that are among the changed files - the Verifier's Build still catches the rest. The Quick with a marker is recorded as `scoped`: its test count does not enter the "lower count fails" rule (each task runs a different slice); the rule still applies to the Full and the Build.


## Pre-PR Coverage

The Build runs once, in the Verifier, on the commit that is published - `validate_state.py` refuses a closing whose Build did not pass on the code of HEAD. So the Build **is** the local CI: whatever the project's CI runs on a pull request has to be in it, or nobody ran it before the pull request. This section proves it, step by step:

| Step | Covered by |
| ---- | ---------- |
| Lint | `npm run lint` |
| Typecheck | `npx tsc -b` |
| Build | `npm run build` |
| Tests | `npx vitest run` |

- Take the steps from the CI the Constitution recorded (`architecture.md` › CI / the pipeline of `guidelines.md`) and from the repository's scripts - never invent a command.
- `Covered by` is a **literal part of the Build command** (`validate_tasks.py` checks it). A step the CI runs and the Build does not: add it to the Build.
- A step the project does not have: `n/a - <reason>` (e.g. `n/a - Go: the compiler is the typecheck, covered by go build`). `n/a` without a reason fails.
- Mandatory in a new tasks.md (Draft) and always in the unattended flow (`--require-ci-parity`); an approved tasks.md older than the section only warns; the compact flow (`Profile: quick`) does not need it.
- The remote CI is still checked: after the push, `ci_status.py` reads the checks of the published commit ([final-validation.md](final-validation.md)).

---

**Co-located tests, written first:** Every task that creates or modifies a code layer with a required test type MUST include writing/updating those tests in the same task - and, in Execute, before its implementation: the tests are written, seen failing (the red) and only then the code is written (the green). Tests are NOT separate tasks, and a "write the tests" task after the implementation is the anti-pattern this rule prevents. The header `**Cycle**: tdd` records it and the gates require the red run of every task with tests. The tests must satisfy the layer's **Coverage Expectation** in the matrix - it is not enough for them to exist.

| The task creates...                           | The Done when must include...                                                                                      |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| Code layer with a "unit" requirement          | Unit tests written satisfying the layer's Coverage Expectation (e.g. 1:1 mapping to the ACs for domain logic; all listed edge cases covered) + quick gate passes |
| Code layer with an "e2e" requirement          | E2E tests written satisfying the layer's Coverage Expectation (e.g. every route the task adds: happy path + edge + error paths) + full gate passes |
| Code layer with an "integration" requirement  | Integration tests written satisfying the layer's Coverage Expectation + full gate passes                           |
| Code layer with a "none" requirement          | `check` gate passes (compilation + lint, without tests)                                                            |

### 2. Break into atomic tasks

**Task = ONE deliverable**. Examples:

- ✅ "Create the UserService interface" (one file, one concept)
- ❌ "Implement user management" (too vague, several files)

### 3. Define dependencies

What MUST be ready before this task can start?

### 4. Create the execution plan

Group the tasks into ordered phases. Each phase depends on the previous ones; the tasks are executed sequentially within a phase.

**Size the phases close to the worker budget.** During Execute, the phases are packed into batches with a task budget (~7 tasks per subagent, whole phases - see [delegation.md](delegation.md)). Since a batch cut can only fall on a phase boundary, a phase much larger than the budget forces an oversized worker. Keep each phase from exceeding the budget by much:

- If a phase has **more than ~10 tasks (≈1.5× the budget)**, split it into cohesive sub-phases at a genuine dependency/cohesion seam - not at an arbitrary task index.
- Only leave a phase oversized when its tasks are a tight dependency chain that genuinely cannot be split. That is a legitimate (if fat) single-worker phase, not a smell.

This keeps the phase boundaries meaningful while allowing the packing to hit the target number of workers.

### 4.5. Map the acceptance scenarios

The acceptance tests stage runs the feature after the Validation - the project up, with the ones it depends on - and proves each scenario with evidence. The scenarios are mapped **here**, while the tasks are being cut, so that what is tested is what was asked for and not what happened to be built.

**Does the stage apply?** `python3 <jarvis-root>/scripts/jarvis_company.py tests <id> --project <repo> --root <repository>`: exit `0` = it runs for this repository (the profile printed says which kinds of scenario the project accepts - `kinds` - and which data and recipes exist); `1` = it does not (no tests file, turned off, or the repository has no entry) - write the section anyway when the feature has behavior observable from outside, it costs a few lines and the scenarios are ready the day the stage is turned on; `3` / `4` = the tests file is missing or invalid: say so in the summary of the stage and go on.

**Render this section literally in `tasks.md`**, after the Gate Check Commands:

## Acceptance Scenarios

| ID | Scenario | Requirement | Task | Kind | Expected result |
| -- | -------- | ----------- | ---- | ---- | --------------- |
| CT-01 | Paying an approved order registers the invoice | PAY-01 | T4, T5 | api | `201` and the invoice shows up in `GET /orders/{id}` |
| CT-02 | An order already paid is refused | PAY-02 | T4 | api | `409` with the code `ORDER_ALREADY_PAID`; no second invoice |
| CT-03 | The order screen shows the invoice after the payment | PAY-03 | T6 | ui | The "Invoice" block appears with the number and the date |
| CT-04 | The printed receipt carries the invoice number | PAY-04 | T6 | manual - needs the fiscal printer of the store | The number on paper matches the screen |

**Not covered**: PAY-05 - audit log line; nothing to observe from outside (covered by the unit tests of T5)

How to write them:

1. **From the spec, not from the code.** One scenario per acceptance criterion that can be observed from outside (an API response, a screen, a file, a message), plus the listed edge cases and error paths that a caller can provoke. The unit and integration tests of the tasks stay where they are: a scenario is what a person testing the delivery would do.
2. **`Requirement` and `Task` are the map.** Every scenario names the requirement of the spec it proves and the task(s) that deliver it; a requirement without a scenario goes to `**Not covered**: <ID> - <reason>`, never silently.
3. **`Kind`** is `api` (a call and its response), `ui` (a screen in the browser) or `manual - <reason>` (it cannot be automated: a physical device, a third party without a test environment). A kind the project does not accept (`kinds` of its profile) is written as `manual - the project runs no <kind> scenarios`.
4. **`Expected result` is checkable**: a status, a field, a text on the screen, a record that exists afterwards. "Works correctly" passes or fails nothing.
5. **Data**: when a scenario needs a record in a given state, prefer what the profile already offers (`data`, `recipes`) and name it in the scenario; a scenario that writes creates its own data.
6. **Nothing observable from outside** (internal refactoring, a library with no caller in this repository): replace the table with `N/A - <reason>`.

`validate_tasks.py` checks the section whenever it is present (IDs, kinds, expected results, tasks and requirements that exist) and, when the stage applies to the repository, fails a Draft `tasks.md` without it.

### 5. Validate before presenting (MANDATORY)

Before showing the tasks to the user, run ALL three pre-approval checks. They are NOT optional - they are gates. If any check fails, restructure the tasks and run again until all of them pass.

**Deterministic backing (run it, do not trust your eyes).** `python3 <jarvis-root>/scripts/validate_tasks.py <tasks-path-or-feature> --company <id>` enforces the structural half of these checks so that they do not drift (with the company's JEV enabled it also asks, by itself, whether each task is a single deliverable and whether its code layer calls for tests - `--no-jev` turns that off): it flags a `Where` that cites several files (granularity smell, Check 1), a diagram edge without a matching `Depends on` within a phase and vice versa (Check 2), a task without the `Tests` or `Gate` field, a `Tests: none` to confirm against the matrix (Check 3), any dependency pointing to a later phase, and the `Acceptance Scenarios` (step 4.5: a scenario without an ID, a kind, an expected result, or citing a task or a requirement that does not exist; the section missing while the acceptance tests stage applies to the repository). A non-zero exit code means restructuring before presenting. The script checks the structure; you still build the two tables below (the layer-test co-location judgment is yours). With JEV enabled for the company, add `--jev`: for each task it warns when the deliverable looks multiple (granularity) and when `Tests: none` falls on a layer that normally requires tests (domain, route, repository) - warnings that support Checks 1 and 3 (`--strict-jev` turns them into errors; unavailable = one `INFO` line). If no code execution tool is available, do the checks by reading the `tasks.md`.

**Check 1: Task granularity** - check that each task is atomic (see the Task granularity check section).

**Check 2: Diagram-definition cross-check** - check that the execution diagram matches the `Depends on` field of each task (see the Diagram-definition cross-check section). Build the cross-check table and include it in the output.

**Check 3: Test co-location validation** - check that the `Tests` field of each task matches the **Test Coverage Matrix** generated above (see the Test co-location validation section). Build the validation table and include it in the output.

**Show both tables together with the tasks** so that the user sees the validation results. Any ❌ means you MUST restructure before presenting - do not show failed tasks to the user asking for approval.

**Note on the generated matrix:** The two sections (`Test Coverage Matrix`, `Gate Check Commands`) are provisional - generated by sampling the codebase or from user input and included in this file for the user's confirmation as part of the approval of the tasks. They become authoritative when the user approves the tasks.

**`Where` checked against the repository.** With `--root` in a git repository, `validate_tasks.py` cross-checks each task's `Where` with the code graph: a file marked as existing - `(modify)`, `(update)`, `(existing)`; in Portuguese `(modificar)`, `(alterar)`, `(existente)` - that does not exist, and a partial path that matches more than one file, become a warning (fix the path; `python3 <jarvis-root>/scripts/code_graph.py search <nome>` finds the right one). A file without the mark that does not exist is a new file. The line `INFO Where: N existentes, M novos; K dependentes` gives the blast radius and the number for the `--files-touched` of `jev_decide.py scope`. Always mark `(modify)` in the `Where` of a file that already exists.

### 6. Tools, agents and execution mode (filled in by you, confirmed at approval)

Do not open a round just for this. Fill in the `Tools` block of each task with your suggestion - MCPs and Skills available in the project/user, and the specialist **Agent** from the index `<skill-dir>/../../documents/agents-index.md` (columns "In one sentence" and "Phase in jarvis-dev"; read the full `agents.md` only to break a tie) - and show a summary table together with the tasks: `T | Agent | MCP/Skill`. Mechanical or trivial tasks stay with `Agent: NONE`.

**With JEV enabled, do not open the index up front** ([SKILL.md › JEV-assisted decisions](../SKILL.md#jev-assisted-decisions)): write the draft of `tasks.md` with the `Agent` lines empty and run **once** `python3 <jarvis-root>/scripts/jev_decide.py agent --company <id> --tasks-file <tasks.md>` - every task in one call (never one call per task). `detail.tasks[]` brings, per task, the `agent` (or `NONE`) with its `action`, `atomic_warning` (the task looks like more than one deliverable: split it now, before the gate says so), the code `layer` and a `gate_hint` (`check`/`quick`/`full`, the level that layer normally takes - confirm it in the `Gate` field). Global `act` = fill in every `Agent`; `hint` = fill in the settled ones and, for the tasks in `detail.review`, open only the index rows of the suggested agent and of the competitors in `top` and decide; `defer`, `shadow` or unavailable = the index as today. Record in the `T | Agent | MCP/Skill` table where each choice came from (JEV or you) - the user confirms everything at approval, as always; a task whose agent you or the user changed is counted by the statistics as a disagreement, which is what calibrates the threshold.

Also decide the **execution mode**: count the tasks and pack the phases into batches of ~7 ([delegation.md](delegation.md)); 4 tasks or more = propose subagents per batch (4 to ~8 tasks = one batch, one worker); up to 3 tasks = inline. Record it in the header `**Execution**: inline | batches (N workers, ~7 tasks each)`. The header `**Cycle**` is always `tdd` (`validate_tasks.py` fails another value and warns when it is missing). The header `**Profile**` is `full` in this flow (`quick` only in a `tasks.md` written by the compact flow, [quick.md](quick.md); `validate_state.py` reads it to know whether a Verifier report is required).

### 7. Approval and checkpoint (MANDATORY - exit gate, a single question)

1. Write the `tasks.md` with `**Status**: Draft`, run `validate_tasks.py`, then the check of the company's guardrails, when configured ([delegation.md › Guardrails of the company](delegation.md#guardrails-of-the-company) - a FAIL goes into the question of item 2), and present: the tasks, the two validation tables, the agents/tools table and the proposed execution mode.
2. Ask **one** question with options (in Claude Code, `AskUserQuestion`): "Approve the tasks and advance to Execute [inline | in N batches]" (recommended) · "Approve, but execute [inline | in batches]" · "Adjust before approving". Adjustments to agents or tools come in as a note in the same answer. **The question ends the turn**: no action of yours until the user answers. <!-- stop:transition-tasks -->
   **Fresh context (offer, in the same call).** The Execute works from the files (`tasks.md`, the spec, the plan, the digest), not from the conversation of the planning stages - and every step of every task reads the whole conversation again. Before the question, run `python3 <jarvis-root>/scripts/stats.py context <ID_Task>`; when it answers `offer: yes`, add a second question to the same `AskUserQuestion` call - "The conversation is at ~[N]k tokens of context, which every step of the Execute pays again. Start the Execute how?": **Continue in this session** · **Fresh context first** (with the approval of item 3 recorded, write `Next step: Execute - task T1` and the execution mode in the feature's Handoff (`handoff.md`), tell the user to type `/compact` and then `continue`, or to open a new session with `/jarvis-dev resume <ID_Task>`, and end the turn). It is an offer, never a rule: with `offer: no`, without the answer of `context`, with the execution in batches approved for the whole feature (the workers already start from a fresh context) or in automatic mode, do not ask.
3. With the approval, fill in `**Status**: Approved`, `**Approved by**`, `**Date**` and `**Execution**` in the header and run:

   ```
   python3 <jarvis-root>/scripts/validate_tasks.py <feature> --checkpoint
   ```

   The `--checkpoint` also **chains the gates of the previous phases**: it runs `validate_spec --checkpoint` (unless the spec is inline) and, when the `**Plan**` header is not `N/A`, `validate_plan --checkpoint`. A failed chained gate fails the checkpoint - there is no way to reach Execute with the spec or the plan pending.

4. With the checkpoint clean, go on to [Execute](implement.md) without a new question - the approval above is already the advance confirmation required by the transition rule in SKILL.md. In the automatic mode literally requested by the user, `**Approved by**` = `automatic advance authorized by the user ("<literal excerpt of the prompt>")`, `**Advance mode**` = `automatic ("<excerpt>")` - the `--checkpoint` fails the forms without a quote and presumed justifications, such as "non-interactive session" - and the transition is only announced.

The Tasks phase only ends with that command clean; Execute does not start without it.

---

## Templates

The `tasks.md` template is in [tasks-template.md](tasks-template.md) (English structure) or in [tasks-template.pt-BR.md](tasks-template.pt-BR.md) when the artifacts' language is Portuguese. Read it in full when creating the files; when editing an existing artifact, read only the affected section. **Where to write:** in this run's version - `python3 <jarvis-root>/scripts/jarvis_paths.py --company <id> --task <ID_Task> `--doc tasks` --write` prints the path (`<nome>_vN.md`, created as a copy of the last version); never edit an earlier version ([artifacts.md › Versions per run](artifacts.md#versions-per-run)). In Execute, marking tasks also changes the `tasks.md`: the first marking of each run gets the path with `--write`.


---

## Phase execution map

Visual representation of the order of the tasks. The phases run in sequence, and the tasks within a phase run in order:

```
Phase 1 → Phase 2 → Phase 3

Phase 1:  T1 ------→ T2 ------→ T3
Phase 2:  T4 ------→ T5 ------→ T6 ------→ T7
Phase 3:  T8 ------→ T9
```

Execution is strictly sequential - there is no parallelism within a phase. A single agent (or batch worker) works on one task at a time, in order.

**How phase-based execution works:** in Execute, the phases are packed into **batches** of ~7 tasks (whole phases, never split) and each batch goes to a `phase-batch-worker`, in sequence; a feature of up to 3 tasks runs inline; from 4 tasks on the batches are offered, and 4 to ~8 tasks are a single batch. The decision is recorded in the header (`**Execution**`) when the tasks are approved. Packing algorithm, worker payload, compact summary, failure handling and the orchestrator's role: [delegation.md](delegation.md).

---

## Task granularity check

Before approving the tasks, check that they are granular enough:

| Task                                   | Scope           | Status            |
| -------------------------------------- | --------------- | ----------------- |
| T1: Create email input                 | 1 component     | ✅ Granular       |
| T2: Add validation function            | 1 function      | ✅ Granular       |
| T3: Create form with all the fields    | 5+ components   | ❌ Split!         |
| T4: Connect to the API                 | 1 function      | ✅ Granular       |

**Granularity check**:

- ✅ 1 component / 1 function / 1 endpoint = Good
- ⚠️ 2-3 related things in the same file = OK if cohesive
- ❌ Several components or files = MUST be split

---

## Diagram-definition cross-check

Before approving the tasks, check that the execution diagram is consistent with the task definitions. They are independent artifacts that can diverge - the diagram is drawn for visual clarity, while the task bodies are written for precision. Both must agree.

For each task, check:

| Task | Depends On (task body) | The diagram shows | Status |
| ---- | ---------------------- | ----------------- | ------ |
| T[N] | [deps from the body] | [deps from the diagram arrows] | ✅ Matches or ❌ Diverges |

**Rules:**

- Every `Depends on` in a task's body must have a matching arrow in the diagram.
- Every arrow in the diagram must match a `Depends on` in the body of the target task.
- A task must never depend on a task from a later phase - dependencies point backwards or within the same phase only.

---

## Test co-location validation

Before approving the tasks, check that the `Tests` field of EVERY task is consistent with the **Test Coverage Matrix** generated above. This is a hard gate - tasks that fail this check MUST be fixed.

For each task, check: does the task create or modify a code layer that has a required test type in the coverage matrix? If so, the task's `Tests` field MUST match.

| Task | Code layer created/modified | The matrix requires | The task says | Status |
| ---- | --------------------------- | ------------------- | ------------- | ------ |
| T[N]: [name] | [layer from the coverage matrix] | [test type] | [the task's Tests field] | ✅ OK or ❌ VIOLATION |

**Rules:**

- "Tested in another task" is NOT a valid justification for `Tests: none`. That is test deferral - exactly the anti-pattern this validation prevents.
- `Tests: none` is only valid when the coverage matrix says "none" for that code layer.
- If a task creates SEVERAL code layers (e.g. service + controller), use the HIGHEST test type required by any of them.
- Any ❌ VIOLATION → restructure the task to include the required tests before proceeding.

**Resolving compilation dependencies:**

When a task creates code that cannot be tested until a later task is done (e.g. a controller that needs the module wiring before its e2e tests can run), do NOT defer the tests to a separate task. Instead, restructure:

1. **Merge forward:** Move the tests of the untestable task to the first task in which they become runnable (e.g. the wiring task includes the wiring + the e2e tests of the controller it enables).
2. **Merge backward:** Absorb the blocking dependency into the current task so that it becomes self-testable (e.g. the controller task includes its own registration in the module).

Choose the option that keeps the tasks atomic and cohesive. The goal: no task produces unverified code. If the code cannot be tested in the task that creates it, the task boundaries are wrong.

---

## Tips

- **Phases are ordered** - Each phase finishes before the next one; the tasks run in order within a phase
- **Reuses = Token savings** - Always reference existing code
- **Tools per task** - MCPs and Skills prevent wrong approaches
- **Dependencies are gates** - Make clear what blocks what
- **Done when = Testable** - If you cannot verify it, rewrite it
- **Requirement ID = Traceable** - Every task points back to a requirement in the spec
- **One commit per task** - Plan the commit message format in advance

---

## Task verification standards

Every task MUST follow the `Done when` + `Tests` + `Gate` fields defined in the **Task Breakdown** template above. Each `Done when` item must be specific, testable (binary pass/fail) and reference the gate check command from the `Gate Check Commands` section. A task whose tests prove new or changed behavior carries the `Red seen` box before the gate box (a refactoring task, which has no red, does not). Include the expected test count to prevent silent deletions.
