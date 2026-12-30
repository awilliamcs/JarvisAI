# Compact flow (`/jarvis quick`)

**Goal**: implement a small code change with the protections of the `jarvis-dev` - Constitution digest, acceptance criteria, tests derived from them, scripted gate, one Conventional Commit per task, independent Validation (business + code review) and push - without the ceremony that a one-to-three-file change does not pay for: no Constitution regeneration, no `spec.md`/`clarify.md`/`plan.md`, no Verifier with discrimination sensor, no Entrega stage - only the pull request text, when the flow opens the pull request. Four stages, one moment of questions: the approval, with the development decisions that need a person asked in the same turn.

```
┌─────────┐  ┌─────────┐  ┌───────┐  ┌─────────┐  ┌────────────┐
│ COMPANY │→ │ SPECIFY │→ │ TASKS │→ │ EXECUTE │→ │ VALIDATION │→ push → pull request → end
└─────────┘  └─────────┘  └───────┘  └─────────┘  └────────────┘
 question°     inline       1-3       per task      2 rounds max
                spec       tasks     (no Verifier)  (same verifiers as the flow)
                └── ONE question: spec + tasks approved together ──┘
```

This file is run by the `jarvis` skill (the router): it reads this reference and follows it **without activating the `jarvis-dev` skill** - that is where the savings come from (the flow's `SKILL.md` does not enter the context on every turn). The scripts, templates and stage references are the ones of the `jarvis-dev` (`<flow-dir>` = `skills/jarvis-dev`, the directory next to the `jarvis` skill: `<skill-dir>/../jarvis-dev`). The scripts are the shared ones, in `<jarvis-root>/scripts/` (`<jarvis-root>` = `<skill-dir>/../..` of the `jarvis` skill, the folder that contains `skills/`, `agents/` and `scripts/`): run `python3 <jarvis-root>/scripts/<name>.py ...` - never from the consumer project.

## When it applies (and when it does not)

The compact flow is one of the three lanes of the router ([jarvis SKILL.md › Triage](../../jarvis/SKILL.md#triage---three-lanes)). It applies when **all** of these hold:

- the request **changes code of the repository** (a question, a review, an analysis, a diagram or a document goes to the direct lane: an agent);
- **at most three files**, one logical change describable in one sentence, 1 to 3 tasks;
- **no** new component, service, endpoint family, integration, queue, external call or database migration;
- **no** sensitive surface (authentication, authorization, secrets, PII, upload, payments) - those go to the full flow, which adds the `security-specialist`;
- the user did **not** ask for a spec, a plan, tasks, the "feature flow" or a document of the Entrega, and the request is not a Jira epic.

A Jira card is fine (a small bug or adjustment): the key becomes the ID_Task and the `Refs: <CHAVE>` footer of the commits. Everything else → `jarvis-dev`. **In doubt, the full flow**: a compact run that grows is escalated (below), never stretched.

## Contract (non-negotiable)

1. **Before anything else:** `python3 <jarvis-root>/scripts/stats.py start --profile quick` - opens the run with the compact profile (the dashboard shows only the four stages; Constitution, Plan, Verifier and Entrega appear as N/A). The first message after it starts with `📊 Dashboard: <url>` (failed? `📊 Dashboard: unavailable - <reason>`). Then the company, exactly as in the flow: `python3 <jarvis-root>/scripts/jarvis_company.py list --root <repositório>`; more than one → **ask** (options from the configuration file, the suggested one first; in Claude Code, `AskUserQuestion`); one → announce it in one line. Language: `jarvis_company.py language <id>` (the artifacts follow it; your messages follow the user's language). RTK: `rtk_bridge.py status` once; `RTK active (...) - agents: payload line` (plugin installation or Copilot) → the RTK line of [delegation.md](delegation.md#rtk-in-the-subagents-payload) goes into every subagent payload; `... - agents: hook` → nothing (the agents carry the hook).
2. **ID_Task** = the Jira key when the request carries one; otherwise a kebab-case slug of the request (`export-csv-limit`), as in the flow. Record the request: `stats.py prompt --company <id> --root <repositório> --task <ID_Task> --text "<resumo de 2-4 frases>" --files <a,b>` and the scope: `stats.py scope Small --company <id>`.
3. **Constitution is a precondition, never a stage.** `python3 <jarvis-root>/scripts/validate_constitution.py --company <id> --root <repositório> --resuming` must exit 0 (frozen: outdated or changed sources are a warning, announced in one line). The three documents **missing** (exit ≠ 0 for absence) → stop and offer, in one question: run the full flow (`/jarvis dev <pedido>`, which starts at the Constitution) · cancel. The compact flow never generates, updates or amends the Constitution; a conflict with it stops the run with the same offer. Every stage and every subagent reads the **digest** of its phase (`validate_constitution.py --digest <specify|execute|resume> --company <id>`), never the three documents.
4. **Stage marks for the dashboard.** The compact flow does not read the `specify.md`/`tasks.md` references, so it tells the dashboard where it is: `stats.py mark specify|tasks|execute|validation --company <id> --task <ID_Task>` at the start of each stage and `stats.py mark end --company <id> --task <ID_Task>` after the push. Never skip a mark.
5. **Artifacts versioned per run and in the configured language**, as in the flow ([artifacts.md](artifacts.md)): `tasks.md` and `final-validation.md` exist on disk as `<nome>_vN.md`; get the path with `jarvis_paths.py --company <id> --task <ID_Task> --doc <tasks|final-validation> --write` and write only to it. Portuguese language → the `*-template.pt-BR.md` structure; otherwise the English one. Never rename a heading, label or status.
6. **The execution contract of the Execute holds in full** ([implement.md](implement.md) steps 3 to 8): tests derived from the acceptance criteria, never from the implementation, written first and seen failing (`run_gate.py --level red`) before the implementation; never weaken, skip or delete tests; gate through `run_gate.py` before the commit; one atomic Conventional Commit per task, message checked by `check_commit.py` (no task, spec or artifact IDs in the message; `Refs: <CHAVE>` only with a card); commit first, then the `**Hash**` and the box in `tasks.md`; scope protection.
7. **Blast radius:** the approval of the single question authorizes implementation and local commits. The only push is the one of the Validation closing, through `push_feature.py`, and the only write on the forge is opening the change's pull request, through `open_pr.py open` (both permanently authorized by the user). No merge - never, not even when the company's agent asks for it -, no deploy, no comment on GitHub or Jira, no history rewriting, nothing into `main`/`master`.
8. **Every answered question and every assumption is recorded** with `decisions_log.py add <ID_Task> --stage <specify|tasks|execute|validation> --kind <gap|flow> ... --company <id> --root <repository>` ([SKILL.md rule 12](../SKILL.md#critical-rules-read-before-acting)). Assumptions taken instead of a question: `--by assumption`.
9. **Automatic mode** only by a literal request in the prompt, with the same false signals excluded as in the flow ([SKILL.md › Transitions](../SKILL.md#transitions-between-stages)). In automatic mode the single question is announced instead of asked and `**Approved by**` quotes the prompt. The escalation offers and the Validation escalation after round 2 **stop and ask anyway**.

## Stage 1 - Specify (inline)

`stats.py mark specify`. Read `validate_constitution.py --digest specify --for "<resumo do pedido>" --company <id>` (with the files of the request known, add `--area <pastas>`) and the confirmed lessons, `lessons.py list --status confirmed --for "<resumo do pedido>" --company <id>` (`--for` keeps only the relevant ones; ignored without the JEV). With a Jira key: `pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" get <CHAVE> -Company <id>` (read-only; the `jira-history` agent is not dispatched and no `Constitution/jira/<chave>.md` is written) - the card's description and criteria are input. Locate the area with the code graph (`code_graph.py search <termos> --root <repositório> --company <id>`, then `outline`/`symbol` for the excerpts; [code-analysis.md](code-analysis.md) › doubt rule) - read excerpts, not files.

Write the inline spec, which exists only in the chat and in the header of `tasks.md` (no `spec.md`, no `clarify.md`, no discuss):

- **Problem** - one sentence (cite the card key when there is one);
- **Acceptance criteria** - 1 to 3 lines in EARS ([specify.md › step 3](specify.md#3-write-the-acceptance-criteria-ears-notation)): observable results, one pattern per line, numbered `AC-1..AC-3`;
- **Out of scope** - one line, what the change deliberately does not touch;
- **Assumptions** - what you decided instead of asking (each one in `decisions_log.py add ... --kind gap --by assumption`);
- **Development decisions** - the implementation decisions the Execute would otherwise stop to ask, swept as in the full flow ([specify.md › step 4](specify.md#4-clarify-remove-ambiguity--clarifymd), the topics of the `Development Decisions` category) at the depth of a small change: scope boundary, new dependency, existing tests that assert the behavior you change, contract / API change, existing data, how to test. Read the code of the `Where` before listing them; a topic that does not arise is left out, and when none arises the line is `none - <reason>`. What the code and the card settle you decide (an assumption, recorded as above); what is a decision of the user becomes a question of stage 2. The result goes into the `**Decisions**` line of the `tasks.md` header, where the Execute reads it instead of asking.

**Sensitive surface by the JEV** (company with the JEV enabled; [SKILL.md › JEV-assisted decisions](../SKILL.md#jev-assisted-decisions)): with the inline spec written, run once `python3 <jarvis-root>/scripts/jev_decide.py sensitive --company <id> --text "<problema + critérios + fora de escopo>"`. `security_specialist: true` with `act` = the escalation criterion of "When it applies" is broken: go to the escalation check below (offer of the full flow); `hint` = reread only the flagged surfaces (`detail.review`) and decide; `defer`, `shadow` or unavailable = your own sweep, as today. The answer goes into the `**Security**` header of `tasks.md` (`none` when nothing is flagged and the run goes on).

Clarification that changes the result and that the code and the card do not answer, and the development decisions that belong to the user: questions asked in the same turn as the approval of stage 2, never in a turn of their own - **up to 4 questions per turn**, each with its options and the recommended one first.

**Escalation check.** If, while locating the change, the criteria of "When it applies" break (a fourth file, a new component or migration, a sensitive surface, more than three tasks), the compact flow does not go on: the single question of stage 2 is replaced by the offer of the full flow (recommended) · continue in the compact flow anyway, with the reason recorded (`--kind flow --by user`) · cancel.

## Stage 2 - Tasks and the single question

`stats.py mark tasks`. `jarvis_paths.py ... --doc tasks --write` → write `tasks.md` from [tasks-template.md](tasks-template.md) ([pt-BR](tasks-template.pt-BR.md)) following [tasks.md](tasks.md) › task format, Test Coverage Matrix and Gate Check Commands (the commands come from the Constitution digest: local execution and tests). Header specifics of the compact flow:

```markdown
**Spec**: inline - <problem sentence> · AC-1 <criterion> · AC-2 <criterion>
**Plan**: N/A - compact flow (no Plan)
**Profile**: quick                                  (Portuguese artifact: **Perfil**: compacto)
**Cycle**: tdd                                      (Portuguese artifact: **Ciclo**: tdd)
**Security**: none                                  (or the surfaces flagged in stage 1; Portuguese artifact: **Segurança**: nenhuma)
**Decisions**: <topic: decision> · <topic: decision>  (or `none - <reason>`; Portuguese artifact: **Decisões**; required - validate_tasks.py)
**Execution**: inline
```

1 to 3 tasks, each with `What`, `Where` (the `file:symbol` from the graph, checked against the real code), `Tests` (which criterion each test proves) and `Gate`. Phases: one. `Agent`: the stack's agent when its conventions matter (`agent_conventions.py <nome>` in the Execute), else NONE - with the JEV enabled, one call for all the tasks decides it, `python3 <jarvis-root>/scripts/jev_decide.py agent --company <id> --tasks-file <tasks.md>` (`act` = fill in the `Agent` lines; `hint` = decide only the tasks in `detail.review`; it also brings `atomic_warning` and the `gate_hint` of each task, which the `Gate` field confirms).

**The single question** (in Claude Code, `AskUserQuestion`; the hook shows the dashboard link next to it) presents, compactly: the problem sentence, the criteria, the out-of-scope line, the assumptions, the development decisions you took, the tasks (title · Where · tests) and the agent. The decisions that need the user go in the **same `AskUserQuestion` call** as questions of their own, before the approval question - 4 questions per call is the tool's limit, so the approval goes with up to 3 of them; with 4 decision questions, they go in one call and the approval question right after it, already written with their answers. Each answer goes to `decisions_log.py add ... --kind gap --by user` and into the `**Decisions**` line. Options, the recommended one first: **Approve and implement** · **Go through the full flow instead** (`jarvis-dev`, from the Constitution) · **Adjust** (the adjustment comes in the answer). **The question ends the turn.** With the approval: `**Status**: Approved`, `**Approved by**`, `**Date**`, `**Advance mode**` in the header, then the gate:

```bash
python3 <jarvis-root>/scripts/validate_tasks.py <ID_Task> --checkpoint --company <id> --root <repositório>
```

Exit 0 → Execute, without a new question (the inline spec is confirmed by the same approval; the checkpoint does not chain `validate_spec`; with the company's JEV enabled the gate also checks, by itself, that each task is one deliverable - `--no-jev` turns it off). Red → fix the file, run it again.

## Stage 3 - Execute (no Verifier)

`stats.py mark execute`. `worktree.py ensure <ID_Task> --company <id> --root <repositório>` once, before the first change (SKILL.md rule 15): from then on everything runs in the folder it prints (`--root <pasta>`). `validate_constitution.py --digest execute --company <id>` once. Per task, the cycle of [implement.md](implement.md) steps 3 to 8, always inline (no batches, no `phase-batch-worker`): state the plan in two lines → `code_graph.py slice <ID_Task> --task T[N]` and read the excerpts → write the tests of the criteria → **red**: `run_gate.py <ID_Task> --level red --task T[N] --tests "<the new tests>" --company <id> --root <repositório>` (`result=PASS` = they failed, as they must; [implement.md › 4a](implement.md#4a-red-see-the-tests-fail-before-any-implementation---mandatory)) → implement → `run_gate.py <ID_Task> --level quick --task T[N] --stage execute --company <id> --root <repositório>` (`full` when the task's `Gate` says so; it does not run without the red) → post-gate review with the refactor (step 6) → `check_commit.py --message "<msg>" --task T[N] [--jira <CHAVE>] --root <repositório>` → `git commit` → `**Hash**` and `- [x]` in `tasks.md`. Compact output: the result of the checks and the exceptions only.

**No Verifier and no sensor.** The Execute ends when the last task has its hash and the completion gate is green:

```bash
python3 <jarvis-root>/scripts/validate_state.py <ID_Task> --company <id> --root <repositório>
```

With `**Profile**: quick` in the header the gate does not require `validation.md`: it checks every task's hash against the range `<hash da primeira tarefa>^..HEAD`, the last gate of `gate-log.jsonl` (green; `quick`, `full` or `build`), the red run of every task with tests, the commit messages and the clean tree. Red → fix and run it again. Then the check of the company's guardrails, when configured ([delegation.md › Guardrails of the company](delegation.md#guardrails-of-the-company) - it also runs after the inline Specify and after the Tasks; a FAIL stops and asks), and the company's custom agent of `execute`, when configured ([delegation.md › Custom agents of the company](delegation.md#custom-agents-of-the-company)) - a FAIL is the only reason to ask here (fix with correction tasks · proceed anyway · adjust) -, and the Validation, **without asking** (as the flow advances after the Verifier PASS).

**Escalation during the Execute.** A fourth file, a new component, integration or migration, a sensitive surface, or a task that does not close after 3 gate attempts → stop with the tree clean (commit what is green, revert what is not), summarize what was done, and offer: full flow (`/jarvis dev <ID_Task>`, a new run that starts at the Constitution; the commits stay in the branch and the compact `tasks.md` stays as the record) · continue here with the reason recorded · stop. In automatic mode this offer is asked anyway.

## Stage 4 - Validation (2 rounds max)

`stats.py mark validation`. [final-validation.md](final-validation.md) in full, with these differences:

- **Entry gate:** the `validate_state.py` of stage 3 (quick profile). `jarvis_paths.py ... --doc final-validation --write` for the report path.
- **Rounds:** at most **2** (the flow allows 5). Round 2 not clean → fix what it brought and **escalate to the user**, even in automatic mode, with the same three paths of the flow (an authorized third round · manual adjustment · accept the risk on record), recorded in `**User decision**`.
- **Payloads** ([final-validation.md › step 3](final-validation.md#3-round-n-1-to-5)): the `business-validator` receives the user's request, the card text read in stage 1 (when there is one), the inline spec (problem, criteria, out of scope, assumptions), the path of `tasks.md`, the decisions of the run and the `resume` digest; where the flow passes the summary of `validation.md`, pass `none - quick profile (no Verifier)`. The `feature-code-reviewer` receives the `execute` digest, the criteria, the git surface (range `<primeiro>^..HEAD`), the callers (`code_graph.py callers --range`) and the round number. Fresh subagents every round; read-only.
- **Fixes:** all of them, without listing or asking; one gate for the round; one commit per fix through `check_commit.py`; hash in the `## Fixes` table.
- **Step 6 (Verifier again) does not apply:** `**Verifier re-run**: no - quick profile (no Verifier)` (`**Verifier reexecutado**: não - perfil compacto (sem Verifier)`), `**Rounds**: N/2`.
- **Lessons:** each High/Medium finding and each ⚠️/❌ business item becomes a lesson (`lessons.py add ... --feature <ID_Task> --company <id>`), as in the flow.
- **Gate, custom agent and push:** `validate_validation.py <ID_Task> --company <id> --root <repositório>` (it chains `validate_state.py`, which reads the quick profile), then the check of the company's guardrails and the company's custom agent of `validation`, when configured ([delegation.md › Custom agents of the company](delegation.md#custom-agents-of-the-company); FAIL → question, fixing = one more round within the limit of 2), then the [acceptance tests](acceptance.md) only when this `tasks.md` carries `## Acceptance Scenarios` (never required in the compact flow), then `push_feature.py <ID_Task> --company <id> --root <repositório>` and the `result=` table of [final-validation.md › step 8](final-validation.md#8-publish-the-commits-push-and-close) (`PROTECTED`/`REJECTED`/`REMOTE_MOVED`/`CONFLICT` stop and ask, even in automatic mode), then `ci_status.py wait <ID_Task>` and the table of [step 8.5](final-validation.md#85-the-ci-of-the-published-commit) (`RED` stops and asks).

## The pull request (after the push)

`open_pr.py check <ID_Task> --company <id> --root <repositório>` - `OFF` (pull request off, no remote, another forge): one line in the closing message with the reason, and the run ends. `AGENT_INVALID`: stop and ask. **`ON`**, without a question - the change's pull request is part of the run, and of the Validation on the dashboard (no new mark):

1. `delivery_prepare.py <ID_Task> --docs pr --company <id> --root <repositório>` (it accepts the quick profile) and dispatch the `pull-request-writer` with the path of the package - the same writer of the full flow, which writes **by the rules of the company's pull request agent** when there is one (the package carries them) and, for a change this small, a short text: what and why, the files, the tests, the risk.
2. `validate_resume.py <ID_Task> --docs pr --company <id> --root <repositório>`; with the company's pull request agent, its check of the text ([resume.md](resume.md) step 6b, first paragraph) - FAIL → regenerate once.
3. `open_pr.py open <ID_Task> --company <id> --root <repositório>` and the table and the CI of [resume.md › step 6c](resume.md#6c-open-the-pull-request-check-on): one pull request per target branch, `WRONG_ACCOUNT`/`NO_TOKEN`/`AGENT_INVALID`/`NOT_PUSHED`/`FAILED` stop and ask, even in automatic mode; never a merge.

## Closing

`stats.py mark end --company <id> --task <ID_Task>`, after the pull request. Then, in the user's language, only this - no Entrega question (the stage is not part of the compact flow):

```markdown
## Compact flow: [ID_Task] - done

- Change: [one sentence] · [N] task(s) · [N] file(s)
- Criteria: AC-1 ✅ · AC-2 ✅ (tests: `tests/x.spec.ts`)
- Validation: business [N] items ✅ · code review [N] round(s) · High [n] · Medium [n] · Low [n] · fixes [N] commit(s)
- Push: `<branch>` → `<remote>/<branch>` ([N] commits) | already published | no remote | not published - [reason]
- Guardrails: specify PASS | WARN | FAIL · tasks ... · execute ... · validation ...   (only when the company has them)
- Custom agents: execute `<agent>` PASS | WARN | FAIL · validation `<agent>` ...   (only when the company has them)
- Pull request: `<base>` ← <url> (draft | ready for review | always a draft), one line per target | not opened - [OFF reason | stop and its result]
- Report: `<artefatos>/Plan/[ID_Task]/final-validation.md` · Dashboard: <url>
- Decisions document, if needed: `/jarvis dev delivery [ID_Task]`
```

`/jarvis dev delivery <ID_Task>` generates the Entrega documents of a compact feature on demand (with the pull request on, `pull-request.md` already exists and a new version updates the open pull requests) (its entry gate, `validate_validation.py`, accepts the quick profile); the company's custom agent of `delivery` runs there, after `validate_resume.py` ([resume.md](resume.md) step 6b).

## Rules

- **Constitution immutable; digest only.** A finding that requires changing guidelines, business or architecture stops the run with the full-flow offer.
- **Only the change's diff**, in the reviewers and in the fixes. Code the change did not touch stays out.
- **Never two compact runs for one feature.** A change that needs a second round of tasks after the Validation is a feature: full flow.
- **Without subagents:** run the two Validation roles yourself, in sequence, rereading the diff from scratch (in blocks, `scripts/diff_blocks.py`); announce it in one line and record `**Verifiers**: orchestrator in degraded mode - no subagents` in the report.
- **Do the work; do not narrate the machinery.** Announce the lane in one line (`Lane: compact - 2 files, 1 task`), ask the single question, deliver.
