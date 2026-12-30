# Delegation to Subagents (orchestrator)

Orchestrator-side mechanics for the subagents used during the Execute and the Validation and Resume stages. Resolve each subagent according to the "Loading this skill's files" rule of `SKILL.md` (native agent → agent file → inline fallback). The instructions for each role live in the agent definitions:

- [agents/tools/phase-batch-worker.md](../../../agents/tools/phase-batch-worker.md) - phase-batch worker
- [agents/tools/verifier.md](../../../agents/tools/verifier.md) - independent Verifier
- [agents/tools/business-validator.md](../../../agents/tools/business-validator.md) - business verifier (Validation stage)
- [agents/tools/feature-code-reviewer.md](../../../agents/tools/feature-code-reviewer.md) - code verifier for the whole feature (Validation stage)
- [agents/tools/acceptance-tester.md](../../../agents/tools/acceptance-tester.md) - executor of the acceptance scenarios against the running system (closing of the Validation, [acceptance.md](acceptance.md))
- [agents/tools/pull-request-writer.md](../../../agents/tools/pull-request-writer.md) - PR text (Resume stage)
- [agents/tools/decisions-writer.md](../../../agents/tools/decisions-writer.md) - Decisions document: the questions of the flow and the decisions taken for lack of information in the story (Resume stage)

## Phase-Batch Workers

**Two layers - keep them distinct:**

- **Phase** = the semantic / dependency unit (Foundation → Core → Integration), defined during the Tasks. Indivisible.
- **Batch** = the execution / logistics unit - one or more *consecutive whole phases* assigned to a single worker.

Confusing the two (one worker per phase) is what fragments the execution: the number of dependency layers of a feature has nothing to do with the ideal workload per worker. Building batches by task budget separates the two concerns without breaking phases.

**Trigger:** count the total tasks across all the phases when closing the Tasks. With **4 tasks or more**, the offer of subagents per batch goes into the **same approval question as `tasks.md`** ([tasks.md](tasks.md) steps 6-7) and the answer is stored in the header (`**Execution**`; `**Execução**` in a Portuguese `tasks.md`) - a feature of 4 to ~8 tasks is one batch, in one worker. With up to 3 tasks, execute inline in the main window - no subagent is created.

**Why from 4 tasks.** When the Execute starts, the main window already carries the Constitution, the spec, the plan and the tasks, and every step of an inline task reads all of it again. In the measured runs a turn of the orchestrator in the Execute carried ~512 thousand tokens of context and a turn of a batch worker ~170 thousand: the same step costs about a third in a worker. The former threshold (more than ~8 tasks) left the features of 4 to 8 tasks paying the full window in every step.

**Batch-building algorithm (budget ≈ 7 tasks/worker, aligned to phases):**

The sweet spot measured in benchmark is ~7 tasks of context per worker (~20 tasks → 3 workers). Pack whole phases within that budget:

1. Count the total tasks `T`.
2. If `T ≤ 3` → inline, no subagents. If `4 ≤ T ≤ ~8` → one batch with all the phases, one worker.
3. Otherwise, walk through the phases **in order**, accumulating whole phases in the current batch. When the accumulated task count of the batch reaches ~7 **and** there are still phases left, close the batch and start the next one.
4. **Never split a phase** between workers - the cut only happens at a phase boundary. This preserves the dependency order and keeps the tasks of a phase + the shared context in a single worker.
5. If the last batch is an isolated leftover (1-2 tasks), merge it into the previous batch.

Result ≈ `ceil(T / 7)` workers, scaling linearly. Unevenness is absorbed by the greedy packing - the phases never need to divide exactly. Practical examples (20 tasks):

- Phases `[3,3,3,3,4,4]` → `{P1+P2=6, P3+P4=6, P5+P6=8}` = **3 workers**
- Phases `[8,2,2,8]` → `{P1=8, P2+P3=4, P4=8}` = **3 workers** (no exact division needed)
- Phases `[5,5,5,5]` → `{P1+P2=10, P3+P4=10}` = **2 workers** (phases too coarse to reach 3 - see below)

**Caveat about coarse phases:** since the cut only falls on phase boundaries, very coarse phases limit how finely it is possible to pack. If a single phase alone exceeds ~1.5× the budget (~10+ tasks), that is an authoring smell in the Tasks - split it into real subphases during the Tasks (at a genuine dependency/cohesion boundary), never at dispatch time.

**Offer and then confirm (never create automatically):** the recommended option of the task approval question says: "This feature has [T] tasks in [N] phases; I propose [K] subagent(s) (up to ~7 tasks each, whole phases per worker), in sequence, each one reporting a compact summary - each step runs in a window about a third of the size of this one". The user must accept explicitly (by choosing the option). If they decline, execute inline. In automatic mode, the proposal is announced and followed.

**Execution model - one worker per batch with a task budget, sequential:**

```
Phases 1+2 (7 tasks) ------→ Batch Worker 1 ------→ compact summary ------→ orchestrator updates tasks.md
Phases 3+4 (6 tasks) ------→ Batch Worker 2 ------→ compact summary ------→ orchestrator updates tasks.md
Phase 5    (7 tasks) ------→ Batch Worker 3 ------→ compact summary ------→ orchestrator updates tasks.md
...
```

**Language in the payload:** every subagent (worker, Verifier, Validation verifiers, Resume writers) receives the language of the artifacts - the company's `language` (shown by `jarvis_company.py resolve`), unless another language was requested in the prompt - and writes whatever it records in that language.

**Constitution in the payload:** every worker receives the **command** of the phase digest, complete, with `--company` and `--root` - `python3 <jarvis-root>/scripts/validate_constitution.py --digest execute --company <id> --root <repositório>` (the Verifier, `--digest verifier`; the Delivery (`Entrega`) writers, `--digest resume`; the `acceptance-tester`, `--digest tests`) - and runs it **once**, at the start, instead of opening the whole documents. The text is not pasted: pasting makes the orchestrator write the digest again, as output, on every dispatch, and in the measured runs no dispatch did it. One run per subagent: a second `--digest` in the same subagent is a repeated read (in the measurement, the batch workers ran it 1.6 times per batch). The Constitution is immutable context: workers never edit it.

**Spec/plan excerpt in the payload (context savings):** do not pass `spec.md` and `plan.md` whole. Include the `ID_Task`, the Jira card key when the feature came from a card (the worker uses it in the `Refs:` footer and in `check_commit.py --jira`), the path of `<artefatos>`, the working branch, the acceptance criteria **of the Requirement IDs cited in the batch's tasks**, the components/contracts of the plan that those tasks reference and the **development decisions** (the `## Development Decisions` table of `clarify.md`, or the `**Decisions**` line of an inline spec), pasted whole: they are what lets the worker go on without stopping. The worker's per-task cycle is in `references/implement-worker.md` (lean version of implement.md) - include that path in the payload, not the whole `implement.md`.

**Agents of the tasks:** if any task of the batch defines `Agent` (`Agente` in a Portuguese `tasks.md`) in `Tools`, include in the worker's payload **only** the conventions section of that agent - the output of `python3 <jarvis-root>/scripts/agent_conventions.py <nome>` (exit 1 = agent without the section; the script prints the `description` as a fallback). Never the whole definition. Index of the agents: `<skill-dir>/../../documents/agents-index.md`.

The batches run strictly in sequence: a batch never starts until the summary of the previous batch shows all of its tasks completed. What each worker receives, does and reports is in [agents/tools/phase-batch-worker.md](../../../agents/tools/phase-batch-worker.md).

## Several systems in parallel

Only in **multi-system mode** ([multi-system.md](multi-system.md)), after `stats.py lanes`: the parallelism is **between** systems - one subagent per system per stage, dispatched in the same turn -, never between the batches of the same system, which remain in sequence.

- **Subagent description:** it starts with `[<Projeto>]` (`[front-web] Execute lote 2`); `[comum]` for what serves all of them (cross-review, security, `jira-history`). That is what takes the subagent, its tokens and its commits to the system's dashboard; without the prefix, the dashboard deduces the system from the directories the subagent used, and a subagent that goes through 3 or more systems goes to the orchestration.
- **Payload per system:** the same as always (Constitution digest, spec/plan excerpt, agent conventions, language), only of that system, with its `--root <repositório>` in every script and the path of its artifacts. A document shared between the systems goes by path, never pasted.
- **Named agent, not fork:** the fork inherits the orchestrator's entire context - all the systems - and multiplies the tokens (in NN-388, 13M to 31M per Plan and 82M in the first batch of one system). Use the agent of the role or an ordinary subagent with the lean payload above.
- **Compact summary per system:** each subagent returns the usual summary; the orchestrator consolidates the N summaries into one question per stage ([multi-system.md › Orchestrator rules](multi-system.md#orchestrator-rules)).

**The role of the orchestrator agent during the Execute:**

1. Read `**Execution**` (`**Execução**`) in the header of `tasks.md` (decided at the approval of the tasks) and, with `batches` (`lotes`), pack the phases into batches of ~7 tasks
2. Dispatch the next batch to a `phase-batch-worker` worker (or execute inline if not using subagents)
3. Receive the compact summary
4. Update `tasks.md` with the results
5. If all the tasks of the summary are completed: dispatch the next batch
6. If a task failed: the worker has already stopped; decide between fixing/escalating before dispatching the next batch

**Failure handling:** the next batch does not start until the summary of the current batch shows all the tasks completed. The orchestrator decides: fix and re-execute, or escalate to the user.

**Context sizing signal:** if the task list of a batch is likely to take the worker's context beyond ~40k tokens, close the batch at an earlier phase boundary (fewer phases per worker). If a *single* phase alone blows the budget, that phase is too coarse - split it during the Tasks according to the granularity guidance in `references/tasks.md`.

---

## Verifier

**Always on, never asked - one per feature completion.** After the last task of the feature is committed, automatically dispatch a fresh `verifier` subagent ([agents/tools/verifier.md](../../../agents/tools/verifier.md)). It does **not** depend on the batch offer; it always runs. Do NOT ask the user whether to run the validation; it is mandatory.

**Verifier payload:** `ID_Task` + path of `<artefatos>` + `--company <id>`, `spec.md`, the path of `tasks.md` with the Gate Check Commands section, the commit range (ending at the current HEAD), the test files in scope, `validate.md` (checklist) and `validate-template.md` (template), the command `validate_constitution.py --digest verifier` (run once by the Verifier), the language of the artifacts. Details in [verifier.md](../../../agents/tools/verifier.md).

**On receiving the verdict (PASS or FAIL):** first distill the **SIGNALS** into lessons (`lessons.py add`, [lessons.md](lessons.md)) - this belongs to the orchestrator, never to the Verifier. Then, on FAIL, forward the ranked gaps of the verdict to an implementer as correction tasks and then redispatch the Verifier **including the iteration number, the previous list of gaps, the path of the previous report and the HEAD it verified** (the end of the `**Diff range**`): it reads that report through `validate_state.py --reuse-digest`, reuses the evidence of whatever was not touched since that HEAD and rederives the rest ([validate.md](validate.md) › Re-verification). The same payload applies to the Verifier that runs after the corrections of the Validation. This fix→reverify loop is limited to at most **3 iterations**. If gaps still remain after 3 iterations, escalate to the user.

**Without subagents:** follow the standalone fallback described in [agents/tools/verifier.md](../../../agents/tools/verifier.md).

---

## Validation

**Mandatory - after every Verifier PASS.** With `validate_state.py` = 0 and the advance to the Validation confirmed by the user (or automatic mode), dispatch in parallel, in each round, **fresh subagents** (never reuse the context of the previous round):

- `business-validator` → business table (request, card, spec × delivery), with `STATUS: MEETS | DOES_NOT_MEET`
- `feature-code-reviewer` → code review of the diff of the whole feature (`<primeiro>^..HEAD`), with `STATUS: APPROVED | FIX`

Both are read-only and receive the git surface computed once per round. The `business-validator` receives the user's request, the path of the card (it reads the brief, `validate_jira.py <CHAVE> --brief`), the feature's artifacts and the command of the resume digest; the `feature-code-reviewer` receives the command of the execute digest, the acceptance criteria and the previous findings with their resolution. Full payloads in [final-validation.md](final-validation.md).

**Correction by the orchestrator, without listing or asking:** each finding (High, Medium and Low) and each ⚠️/❌ item becomes a correction commit (a test when it changes behavior, `check_commit.py`), recorded in the Fixes table (`Correções` in a Portuguese report) of `final-validation.md`; the gate runs **once per round**, with all the corrections applied, before the commits, and the following round reviews the **delta of the corrections**. Discarding a High requires the user's approval, even in automatic mode. A new round until it is clean, **at most 5 rounds**; after that, escalate to the user. With any correction, a fresh `verifier` runs at the end, with the range up to the new HEAD.

**You do not read the feature's diff** - it is the reviewers' job. Their payload gets the git surface (`--stat`, `--name-status`, `log`); to fix a finding, open the cited `arquivo:linha` and, if needed, `git diff <intervalo> -- <arquivo>` of that file only ([final-validation.md](final-validation.md) › Git surface).

**Without subagents:** run the two roles yourself, in sequence, with the diff reread from scratch (in blocks, `scripts/diff_blocks.py`), and record the degradation in the report.

---

## Delivery (`Entrega`, Resume)

**The stage is mandatory; the documents are the ones the user selects.** With the Validation approved (`validate_validation.py` = 0) and the commits published (`push_feature.py`), the Delivery opens with the selection question ([resume.md](resume.md) step 2: `All` · `Only pull-request.md` · `Only decisions.md` · `None`; automatic mode = All). Before the question, the orchestrator records in the log every question of the conversation that is still unrecorded; then one call of `delivery_prepare.py` writes `delivery-package.md` (entry gate, write paths, range, git surface, code graph impact). Dispatch only the writers of the selected documents - in parallel when it is both -, without depending on the batch offer:

- `pull-request-writer` → `<artefatos>/Resume/[ID_Task]/pull-request.md`
- `decisions-writer` → `<artefatos>/Resume/[ID_Task]/decisions.md`

Both receive the **path of the same package** - `<artefatos>/Plan/[ID_Task]/delivery-package.md`, with the paths of `Plan/[ID_Task]/`, of the Constitution and of `state.md`, the language of the artifacts, the base branch, the feature branch, the commit range, the git surface and the write path of each document - and are read-only in the repository. The orchestrator does not read the package and pastes nothing in the payload. The documents are self-contained (they do not cite documents, tools or IDs of the flow - the information is copied, in full); each writer runs its own gate before returning. With `None`, no writer is dispatched. Details in [resume.md](resume.md).

**Failure handling:** run `validate_resume.py <ID_Task> --docs <seleção>`; return the errors of each file to the agent that generated it and run again, at most **3 iterations**. Pending items (something the agent did not find in the code) are not a gate failure: present them to the user in the final summary.

**Without subagents:** generate the selected documents yourself, one at a time, following the agent definitions and the templates of [resume.md](resume.md).

---

## Custom agents of the company

**What.** Each company may point, in the configuration file, to **one extra agent per stage, only for three stages**: `custom_agents.execute`, `custom_agents.validation` and `custom_agents.delivery` (path of an agent `.md` - absolute, relative to the folder of the configuration file or starting with `~`; `null` = none). It holds in the full flow and in the compact flow ([quick.md](quick.md)); no other stage has one. It is the company's own check (standards, security, compliance...): the flow does not know what it verifies - only when it runs, with what, and how its result is recorded.

**When - once per stage, after the stage's exit gate is green and before the summary and the advance question:**

| Stage | Full flow | Compact flow |
| ----- | --------- | ------------ |
| Execute | after the Verifier PASS and `validate_state.py` = 0 (and the UAT, when it runs) | after `validate_state.py` = 0 (quick profile), before the Validation |
| Validation | after `validate_validation.py` = 0, **before** `push_feature.py` | the same |
| Entrega | after `validate_resume.py --docs <seleção>` = 0, before the closing summary (also with `--docs none`) | only when the Entrega is requested (`/jarvis dev delivery <ID_Task>`) |

Never per task, per batch or per round. A stage inherited from another run (resumption) does not run it again.

**Procedure:**

1. `python3 <jarvis-root>/scripts/jarvis_company.py custom-agent <id> --stage <execute|validation|delivery>`:
   - exit `1` - no agent for the stage: nothing to do and nothing to announce;
   - exit `3` - the configured file does not exist: `stats.py custom-agent --stage <etapa> --agent "<caminho>" --result MISSING --company <id> --task <ID_Task>`, one line in the stage summary (`Custom agent: <caminho> not found - skipped`) and proceed. It never blocks the flow;
   - exit `0` - prints `agent` (name) and `path`: go on.
2. `python3 <jarvis-root>/scripts/stats.py custom-agent --stage <etapa> --agent "<path>" --phase start --company <id> --task <ID_Task> [--root <repositório>]` - records the start and prints `report: <caminho>` (`<artefatos>/Plan/<ID_Task>/custom/<etapa>-<agente>_vN.md`).
3. Read the agent file **in full** and dispatch a generic subagent (in Claude Code, `general-purpose`; apply the file's `model` when the harness allows) whose instructions are the body of the file followed by the payload below. **Description: `[custom] <Execute|Validation|Entrega> - <agent>`** (multi-system mode: `[<Projeto>] [custom] ...`, one dispatch per system) - it is by this description that the dashboard tells the custom agent apart; never a fork, never a native agent with the same name.
4. With the answer: `python3 <jarvis-root>/scripts/stats.py custom-agent --stage <etapa> --agent "<path>" --phase end --result <PASS|WARN|FAIL> --report "<report>" --company <id> --task <ID_Task> [--root <repositório>]`. An answer without the result line counts as `WARN`.

**Payload** (lean, only paths and the surface - the agent opens what it needs):

- always: company id, language of the artifacts, ID_Task, repository (`--root`), `<artefatos>` path, the stage, the profile (`full` / `quick`), the commit range `<primeiro>^..HEAD` and the git surface (`--stat`, `--name-status`, `log --oneline`) computed once, the report path from step 2;
- Execute: paths of `spec.md` (compact flow: the inline spec, pasted), `tasks.md`, `validation.md` (full flow) and the command `validate_constitution.py --digest execute`;
- Validation: plus the path of `final-validation.md`;
- Entrega: the paths of the generated documents (`Resume/<ID_Task>/`), or `none` when the selection was `None`.
- the contract, verbatim: *"You are the company's extra check at the end of the <stage> stage. Do not change the repository's code, do not commit, do not push and do not edit the flow's artifacts; write your report - findings with `arquivo:linha` (file:line) evidence - only to `<report>`. End the answer with the line `CUSTOM_AGENT: result=PASS|WARN|FAIL` (FAIL = something that must be fixed before advancing; WARN = points of attention)."*

**Result:**

- `PASS` / `WARN` - one line in the stage summary (`Custom agent <agent>: WARN - <n> points · <report>`; for WARN, the points in a short list) and the flow proceeds as usual.
- `FAIL` - **not a gate**: the findings go into the stage's advance question, with the options *fix (recommended)* · *proceed anyway* · *adjust*; the answer is recorded (`decisions_log.py add ... --kind flow`). In automatic mode, FAIL **stops and asks** (like the other exceptions of [Transitions](../SKILL.md#transitions-between-stages)).
- **Fixing follows the mechanism of the stage itself** - the custom agent never fixes: Execute → correction tasks in `tasks.md` and the incremental Verifier (compact flow: correction tasks and their gate); Validation → a new round (fixes in the `## Fixes` table, counted in the round limit); Entrega → regenerate the affected document and run `validate_resume.py` again. Then run the custom agent again, once, to confirm (a new start/end).

**Without subagents:** follow the agent file's instructions yourself, with the same contract, between `--phase start` and `--phase end` (the dashboard shows the run as inline).

**Never:** the custom agent does not replace a gate, the Verifier or the reviewers, does not decide the advance, does not receive secrets, and does not run in Constitution, Specify, Plan or Tasks (what must hold in every stage belongs to the [guardrails](#guardrails-of-the-company)).

---

## Pull request agent of the company

**What.** `custom_agents.pull_request` (same path rules as the other custom agents) points to the company's **pull request rules**. It is not an extra check of a stage: it decides how the company's pull requests are made, and it **wins over the configuration** (`pr`, `sdlc.pr`, `worktree.branch`, `sdlc.branch` - `scripts/pr_settings.py`). `python3 <jarvis-root>/scripts/jarvis_company.py pr-agent <id>` shows what the scripts read (exit 1 = none, 3 = file missing, 4 = invalid).

- **Frontmatter** (`scripts/pr_agent.py`; model: `setups/pull-request-agent.example.md`): `branch` (the feature's branch, with `{key}`) and `targets` - one pull request per target branch (QA, HML, PRD...), each with `base`, `labels`, `reviewers` (`org/team` = a team), `draft` (`true` = always a draft, `false` = ready at once, absent = a draft until the CI is green) and `title` (template with `{title}`, `{key}`, `{base}`).
- **Body**: the rules of the text (title format, sections, checklists, language). The `pull-request-writer` follows them instead of the template ([resume.md](resume.md)); the agent checks the text once at the end of the Entrega.
- **Where the frontmatter applies, deterministically:** the branch of the worktree (`worktree.py ensure`) and of jarvis-sdlc, the conflict check of `push_feature.py` against **every** target base, and `open_pr.py open` (one pull request per target, with labels, reviewers, draft and title); `ci_status.py ready` never promotes a target with `draft: true`.
- **An agent that is missing or invalid stops** the branch, the push and the pull request (`AGENT_INVALID` / `motivo=pr-agent`): its rules win over the configuration, so the flow never falls back to it in silence. Tell the user; the file is fixed by a person.

**Above every company agent (never overridden):** Jarvis never merges a pull request, never approves one, never turns on auto-merge, and never commits, merges or pushes into `main`/`master` (`scripts/git_guard.py`: the hook of the skills and agents, `push_feature.py` `FORBIDDEN`, the main/master check of jarvis-sdlc). Only the company's account writes on the forge (`pr.account`, `pr.owners`, the company's token - `WRONG_ACCOUNT` otherwise). A rule of a company agent that asks for any of this is not followed and is reported in the stage summary.

## Guardrails of the company

**What.** Each company may point, in the configuration file, to **one guardrails agent**: `guardrails` (path of an agent `.md` - absolute, relative to the folder of the configuration file or starting with `~`; `null` = none). The body of the file is the company's rules that hold **across the whole flow** (compliance, security, data, naming, what never to do...). It is a layer over **every stage** - Constitution, Specify, Plan, Tasks, Execute, Validation and Entrega - in the full flow and in the compact flow ([quick.md](quick.md): Specify, Tasks, Execute, Validation). The flow does not know what the rules are - only when they apply and how the result is recorded. `jarvis_company.py resolve` shows the `guardrails` line.

**Two moments in each stage:**

1. **At the start of the stage - the rules are constraints of the work.** Read the guardrails file **once per session** (do not reread it at each stage) and follow its rules while producing the stage's artifact or code, as you follow the Constitution. A rule that conflicts with the Constitution or with what the user asked is not settled silently: ask (it is a `gap` decision, rule 12 of SKILL.md). Add this line to the payload of **every** subagent that writes or reviews (workers, Verifier, `business-validator`, `feature-code-reviewer`, the writers of the Entrega, `jira-history`): `Guardrails of the company: read <path> and follow its rules; report in your answer any rule the work cannot satisfy.`
2. **At the end of the stage - the check.** Once per stage, when the stage's work passes its gate and **before** the summary and the advance question (in the stages whose exit gate carries the approval - Specify, Plan, Tasks -, it is the gate without `--checkpoint`; in Execute, after the Verifier PASS and `validate_state.py` = 0; in Validation, after `validate_validation.py` = 0 and before the push; in Entrega, after `validate_resume.py` = 0). It runs **before** the company's custom agent of the stage. Never per task, per batch or per round. A stage inherited from another run (resumption) does not run it again.

**Procedure of the check:**

1. `python3 <jarvis-root>/scripts/jarvis_company.py guardrails <id>` (once per session; keep the answer):
   - exit `1` - the company has no guardrails: nothing to do and nothing to announce, in any stage;
   - exit `3` - the configured file does not exist: in each stage, `stats.py guardrail --stage <etapa> --agent "<caminho>" --result MISSING --company <id> --task <ID_Task>`, one line in the stage summary (`Guardrails: <caminho> not found - skipped`) and proceed. It never blocks the flow;
   - exit `0` - prints `agent` (name) and `path` (and the line `same` when the file is also the custom agent of a stage): go on.
2. `python3 <jarvis-root>/scripts/stats.py guardrail --stage <constitution|specify|plan|tasks|execute|validation|delivery> --agent "<path>" --phase start --company <id> --task <ID_Task> [--root <repositório>]` - records the start and prints `report: <caminho>` (`<artefatos>/Plan/<ID_Task>/guardrails/<etapa>-<agente>_vN.md`; before the ID_Task exists there is no report file - the findings come in the answer).
3. Dispatch a generic subagent (in Claude Code, `general-purpose`; apply the file's `model` when the harness allows) whose instructions are the body of the file followed by the payload below. **Description: `[guardrail] <Constitution|Specify|Plan|Tasks|Execute|Validation|Entrega> - <agent>`** (multi-system mode: `[<Projeto>] [guardrail] ...`, one dispatch per system) - it is by this description that the dashboard tells the check apart; never a fork, never a native agent with the same name.
4. With the answer: `python3 <jarvis-root>/scripts/stats.py guardrail --stage <etapa> --agent "<path>" --phase end --result <PASS|WARN|FAIL> --report "<report>" --company <id> --task <ID_Task> [--root <repositório>]`. An answer without the result line counts as `WARN`.

**Payload** (lean, only paths and the surface): company id, language of the artifacts, ID_Task, repository (`--root`), `<artefatos>` path, the stage, the profile (`full` / `quick`), the report path from step 2 and **what the stage produced**:

| Stage | What the check receives |
| ----- | ----------------------- |
| Constitution | the paths of the Constitution files and of the card `jira/<chave>.md` (when there is one) |
| Specify | the paths of `spec.md`, `clarify.md` and `context.md` (compact flow: the inline spec, pasted) |
| Plan | the path of `plan.md` |
| Tasks | the path of `tasks.md` |
| Execute | the commit range `<primeiro>^..HEAD` and the git surface (`--stat`, `--name-status`, `log --oneline`) computed once, plus the paths of `tasks.md` and `validation.md` |
| Validation | the same range and surface, plus the path of `final-validation.md` |
| Entrega | the paths of the generated documents (`Resume/<ID_Task>/`), or `none` |

And the contract, verbatim: *"You are the company's guardrails check at the end of the <stage> stage. Judge only what this stage produced against the rules above. Do not change the repository's code, do not commit, do not push and do not edit the flow's artifacts; write your report - each broken rule with `arquivo:linha` (file:line) evidence - only to `<report>`. End the answer with the line `GUARDRAIL: result=PASS|WARN|FAIL` (FAIL = a rule is broken and must be fixed before advancing; WARN = points of attention)."*

**Result:**

- `PASS` / `WARN` - one line in the stage summary (`Guardrails <agent>: WARN - <n> points · <report>`; for WARN, the points in a short list) and the flow proceeds as usual.
- `FAIL` - **not a gate**: the findings go into the stage's advance question, with the options *fix (recommended)* · *proceed anyway* · *adjust*; the answer is recorded (`decisions_log.py add ... --kind flow`). In automatic mode, and in the transitions the flow makes without asking (compact flow, Execute → Validation), FAIL **stops and asks**. <!-- stop:guardrail-fail -->
- **Fixing follows the mechanism of the stage itself** - the check never fixes: Constitution, Specify, Plan, Tasks → adjust the artifact and run the stage's gate again; Execute → correction tasks in `tasks.md` and the incremental Verifier (compact flow: correction tasks and their gate); Validation → a new round (counted in the round limit); Entrega → regenerate the affected document and run `validate_resume.py` again. Then run the check again, once, to confirm (a new start/end).

**Same file as the custom agent of a stage** (the `same` line of step 1): in that stage it runs **once**, as the guardrail check; do not dispatch the custom agent, and say so in the summary.

**Without subagents:** check the stage's output against the rules yourself, with the same contract, between `--phase start` and `--phase end` (the dashboard shows the run as inline).

**Never:** the guardrails do not replace a gate, the Constitution, the Verifier or the reviewers, do not decide the advance, do not receive secrets, and never change code or artifacts.

---

## Code graph in the subagents' payload

Add this line to the payload of **every** subagent that reads code (workers, Verifier, `business-validator`, `feature-code-reviewer`, `pull-request-writer`, `jira-history`), with the `<skill-dir>`, the repository and the company already resolved:

```
Code graph: locate before reading - `python3 <jarvis-root>/scripts/code_graph.py <outline <arquivo> | symbol <Nome> | usages <Nome> | impact <arquivo> | tests-for <arquivo> | search <termos>> --root <repositório> --company <id>`. Read only the located excerpt; no whole file just to find a function. The graph LOCATES, it is never evidence: read the real code before editing, before citing file:line and when the answer is `by name`, `stale` or empty. Do not reread: an excerpt already read stays in your context; after Edit/Write do not reopen the file to confirm; to go back to a point, `grep -n` + Read with offset/limit.
```

Besides the line, each role receives what the orchestrator has already queried, so as not to repeat it:

| Role | Goes in the payload |
| ----- | -------------- |
| `phase-batch-worker` | the output of `slice <feature> --task T[N]` for each task of the batch (once, when building the batch) |
| `verifier` | `tests-for --range <primeiro>^..HEAD` (the tests that the range reaches) and, in the re-verification, `impact --range <HEAD verificado>..HEAD` |
| `feature-code-reviewer` | `callers --range <primeiro>^..HEAD` (in round 2+, of the delta of the corrections) |
| `business-validator` | nothing besides the line: it starts from the requirements, not from the diff |
| `jira-history` | `search <termos do card>` |

A query that fails or a language outside the index: do not add the role's block and carry on - no gate depends on the graph.

---

## RTK in the subagents' payload

The skill's hooks do not reach the subagents' commands. In Claude Code, the installer puts the same RTK hook in the frontmatter of every Jarvis agent, so the RTK line of `stats.py start` (or of `rtk_bridge.py status`) says how the subagents get RTK:

- `RTK active (...) - agents: hook` → the agents' own hook rewrites their commands: **add nothing** to the payload.
- `RTK active (...) - agents: payload line` (installation as a plugin, where Claude Code ignores hooks in the agents' frontmatter) **or a harness without hooks (Copilot)** → add the line below to the payload of **every** subagent (workers, Verifier, `business-validator`, `feature-code-reviewer`, `pull-request-writer`, `decisions-writer`).
- `RTK disabled ...` or `RTK enabled, but not installed ...` → add nothing.

The line:

```
RTK active: prefix with `rtk` the shell commands with long output (git status/log/branch, grep/rg, find, ls/tree, cat → `rtk read`, builds and tests outside the gate, docker, kubectl, gh). NEVER use RTK on: <items of rtk.exclude, default git diff and git show>, jarvis-dev scripts (run_gate.py, validate_*.py, check_commit.py, stats.py, jarvis_paths.py) and commands whose output is read by a script. Summarized output that hid something necessary: `rtk bypass <comando>`.
```

Reviewers and verifiers read the raw diff (`git diff`, `git show` stay out of RTK by default): `arquivo:linha` evidence and bug hunting depend on the whole diff. A diff larger than one output is read in blocks with `scripts/diff_blocks.py` (the same raw content, cut into whole files below ~24k characters), never as a single output that gets saved to a file. The gates run the tests on their own (`run_gate.py`), without RTK.

---

## Model Tier per Role

**Applies only if the harness can assign a model per subagent.** If it cannot, ignore this section and run everything on the default model - the workflow is correct either way. The idea is to spend high reasoning capacity where ambiguity and consequences are high, and a faster tier where the work is mechanical, instead of paying the cost of the highest tier uniformly.

Judge the tier by the work in front of the role, not by the name of the role:

| Role / work | Characteristic | Suggested tier |
| ---------------- | -------------- | ------------- |
| Plan phase | High ambiguity, structural decisions that are hard to reverse | High reasoning |
| Batch worker - core-domain or high-ambiguity phase | Non-obvious logic, tricky edge cases, novel integration | High reasoning |
| Batch worker - mechanical phase | Entities, DTOs, configuration, wiring, simple CRUD over an already established pattern | Faster / cheaper |
| Verifier | Adversarial reasoning: designs mutations, rederives the coverage, judges the precision of the results | Medium to high |
| Validation - `feature-code-reviewer` | Hunts bugs, security flaws and inconsistencies in the whole diff of the feature | High reasoning (the file pins `opus`) |
| Validation - `business-validator` | Cross-checks request, card and spec against the code, item by item, with evidence | Medium (the file pins `sonnet`) |
| Acceptance tests - `acceptance-tester` | Writes a disposable suite from the scenarios and the plan of the run, runs it and reports faithfully | Medium (the file pins `sonnet`) |
| Resume (`pull-request-writer`, `decisions-writer`) | Synthesis over already validated artifacts and the question log | Medium |
| Specify / Tasks authoring | Structured, but dependent on judgment | Medium to high |

**Rules of thumb:**

- When in doubt, raise the tier, do not lower it. An undersized worker on ambiguous logic produces gaps that the Verifier then has to catch - more expensive than paying for the reasoning once.
- The Verifier is never the cheapest tier; a weak Verifier nullifies the author ≠ verifier gate. That is why `agents/tools/verifier.md` pins `model: opus`.
- Set the tier per batch, based on the phases of that batch. A feature can mix tiers between batches. That is why `agents/tools/phase-batch-worker.md` uses `model: inherit` - the orchestrator chooses the model at dispatch.
- This is advisory metadata only. No gate, commit or verification stage depends on it.
