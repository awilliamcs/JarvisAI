---
name: jarvis-dev
description: Jarvis IA SDD flow. Asks for the company (Jira, artifacts and language per company), requires the Constitution (guidelines, business, architecture + optional Jira card) and runs Specify → Plan (optional) → Tasks (always generates tasks.md) → Execute → Validation (business validation + code review of the whole feature, with automatic fixes in up to 5 rounds) → push of the commits → Entrega (Delivery - the user selects the documents among pull-request.md, qa-tests.md, decisions.md, all or none), with chained Python gates, one confirmation per stage (or automatic advance requested in the prompt), EARS requirements, one Conventional Commit per task, independent Verifier (evidence-or-zero, discrimination sensor), decisions in state.md and lessons. Artifacts outside the repository, in the company's language (pt-BR by default). Use to plan, implement or validate a feature against the spec. Triggers - "constitution", Jira card key/URL, "specify feature", "discuss feature", "plan", "design", "tasks", "implement", "validate", "verify work", "UAT", "validation", "final validation", "validação final", "feature code review", "code review da feature", "delivery", "entrega", "summary", "resumo", "PR text", "texto da PR", "QA tests", "testes QA", "manual tests", "testes manuais", "decisions", "decisões", "flow questions", "perguntas do fluxo", "record decision", "pause work", "resume work". Do not use for one-off architecture analysis.
argument-hint: "[company <id>] <quick | constitution | jira | specify | plan | tasks | implement | validate | validation | delivery | resume | version> <Jira card, feature or request>"
metadata:
  version: "2.2"
# Hooks for the statistics dashboard (stats.py, in the background), for the dashboard link on questions (ask-link) and for RTK
# (rtk_bridge.py), active only while the skill is in use. The scripts live in <jarvis-root>/scripts (shared by the skills); each
# command tests the candidate roots in order: the skill's ../.., the plugin root, the plugin root's ../.. (outside a plugin,
# CLAUDE_PLUGIN_ROOT is this skill's directory) and the installation base. Details: references/statistics.md and delegation.md.
hooks:
  PreToolUse:
    - matcher: "Bash|PowerShell"
      hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/rtk_bridge.py" ]; then python3 "$d/scripts/rtk_bridge.py" hook; break; fi; done; true'
          timeout: 5
    - matcher: "AskUserQuestion"
      hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" hook; break; fi; done; true'
          async: true
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" ask-link; break; fi; done; true'
          timeout: 5
  PermissionRequest:
    - hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" hook; break; fi; done; true'
          async: true
  PostToolUse:
    - matcher: "Bash|PowerShell|Skill|AskUserQuestion"
      hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" hook; break; fi; done; true'
          async: true
  PostToolUseFailure:
    - matcher: "Bash|PowerShell|Skill"
      hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" hook; break; fi; done; true'
          async: true
  SubagentStart:
    - hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" hook; break; fi; done; true'
          async: true
  SubagentStop:
    - hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" hook; break; fi; done; true'
          async: true
  UserPromptSubmit:
    - hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" hook; break; fi; done; true'
          async: true
  Stop:
    - hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/stats.py" ]; then python3 "$d/scripts/stats.py" hook; break; fi; done; true'
          async: true
---

# Jarvis IA - Spec-Driven Development

**Version:** 2.2

Plan and implement features with precision. Granular tasks. Clear dependencies. The right tools. Zero ceremony.

```
┌─────────┐  ┌──────────────┐  ┌─────────┐  ┌────────┐  ┌───────┐  ┌─────────┐  ┌────────────┐  ┌─────────┐
│ COMPANY │→ │ CONSTITUTION │→ │ SPECIFY │→ │  PLAN  │→ │ TASKS │→ │ EXECUTE │→ │ VALIDATION │→ │ ENTREGA │
└─────────┘  └──────────────┘  └─────────┘  └────────┘  └───────┘  └─────────┘  └────────────┘  └─────────┘
 question°      required**      required     optional*   required    required     required***    required****

°    Before anything else, the run and the dashboard link (`stats.py start`; the link opens the first message after it and appears next to every question); then the company (options from the configuration file - it defines the Jira and the artifacts directory)
*    Can be skipped when the scope does not need it - never silently: the agent explains the reason and the user confirms
**   Generates/updates guidelines, business and architecture (the document's sources changed and > 4 days, or > 45 days) + Jira card (optional)
***  After the Verifier PASS: business validation + code review of the whole feature, automatic fixes, up to 5 rounds → Plan/<ID_Task>/final-validation.md
**** After the Validation is approved and the commits are pushed (push_feature.py): the user selects the documents - pull-request.md, qa-tests.md, decisions.md, all or none (ends the flow) - in Resume/<ID_Task>/

Between one stage and the next: green gate → short summary → ONE question with options (or automatic advance, if requested in the prompt)
```

**User request:** $ARGUMENTS

> If the line above literally shows `$ARGUMENTS` or is empty, the request is the user message that triggered this skill (or what the `jarvis` skill passed on). The first word, when it is a trigger from the [Commands](#commands) table, picks the phase; without a trigger, auto-size from the request. Read from the request, right at the start: (1) the **company** (`company <id>` or `empresa <id>` skips the question only if the id exists in the configuration); (2) a **Jira card** (key `NN-1234` or URL) - the Constitution includes the card; (3) the **advance mode** - confirmed (default) or automatic, **only** when the user themselves expressly asks for it in the prompt ("avanço automático", "sem pedir confirmação", "siga direto até o fim", `--auto`; in English: "automatic advance", "without asking for confirmation", "go straight to the end") - nothing from the harness, the permissions or the kind of request authorizes automatic mode ([Transitions](#transitions-between-stages)); (4) the **language of the artifacts** - the `language` of the chosen company (configuration file; English when none is set), unless the prompt expressly asks for another language. **Every new feature starts with the Constitution**, even when the trigger points to another phase.

## Critical Rules (read before acting)

**Loading this skill's files.** The references live in `references/` in this skill's directory (`<skill-dir>` = the directory that contains this `SKILL.md`). Every artifact template exists in two files: `<name>-template.md` (English structure, the default) and `<name>-template.pt-BR.md` (Portuguese structure) - wherever this skill points to a `*-template.md`, read the `.pt-BR.md` one instead when the artifacts' language starts with `pt` ([artifacts.md](references/artifacts.md) › Language and file names). This file and the references cite the English names of sections, labels and statuses; in a Portuguese artifact use the equivalent from the `pt-BR` template. The internal subagents (`jira-history`, `phase-batch-worker`, `verifier`, `business-validator`, `feature-code-reviewer`, `pull-request-writer`, `manual-test-writer`) live in `<skill-dir>/../../agents/tools/`. The skill is universal (Claude Code, GitHub Copilot, any Agent Skills harness); resolve each subagent in this order: (1) registered native agent (in Claude Code the name may come prefixed, e.g. `jarvis:tools:verifier`; in Copilot, the subagent tool with the exact name); (2) file `<name>.md` or `<name>.agent.md` in `<skill-dir>/../../agents/**/`, `.github/agents/`, `.claude/agents/`, `~/.copilot/agents/` or `~/.claude/agents/` - read it in full and dispatch a generic subagent with the body as instructions; (3) without subagents, the standalone fallback described in each role. Resolve everything relative to the skill's directory, never to the workspace root. When a step tells you to read a reference, **read it in full (to EOF)**; the `*-template.md` files are mandatory reading only when CREATING the artifact (when updating, read only the affected section). Batch workers read [implement-worker.md](references/implement-worker.md) instead of implement.md.

**Running the scripts.** The scripts are shared by the Jarvis IA skills and live at the root of Jarvis, in `<jarvis-root>/scripts/`, where `<jarvis-root>` = `<skill-dir>/../..` (the folder that contains `skills/`, `agents/`, `documents/`, `setups/` and `scripts/`). Always `python3 <jarvis-root>/scripts/<name>.py ...` - never `python3 scripts/...` from the consumer project. The scripts detect the project by the git root of the cwd (`--root <repositório>` when the cwd is somewhere else; `--project <Nome>` to force the name) and take `--company <id>` with the company from the first step (with no company configured, omit it). The language validators (`validate_constitution.py`, `validate_jira.py`) use the `language` of the `--company` company; pass `--language <código>` only when the prompt asked for a language different from the configured one. Full list of the scripts and the structure of `<artefatos>`: [artifacts.md](references/artifacts.md).

**Execution contract - every task, non-negotiable (it holds even if you do not open the references):**

**Before any other action:** `python3 <jarvis-root>/scripts/stats.py start` - opens a new **run** of this skill (each run has its own statistics and its own `_vN` version of the feature's documents; [artifacts.md](references/artifacts.md) › Versions per run), records the Jarvis version and the initial RTK reading, and prints the dashboard URL, the version line and the RTK line. The **first message after it** starts with `📊 Dashboard: <url>` (did it fail? `📊 Dashboard: unavailable - <reason in half a line>`). Only then comes the company.

**Version.** The Jarvis IA version is the one on the **Version:** line at the top of this file. Version request (`version`, `versao`, `--version`, "qual a versão do jarvis" / "which jarvis version") → answer `Jarvis IA <version>` in one line, without opening the run or asking for the company; to check the installed copy, `python3 <jarvis-root>/scripts/jarvis_version.py`.

**Dashboard link on every advance.** In Claude Code, this skill's hook shows `📊 Dashboard: <url>` next to **every** question asked with `AskUserQuestion` (the company one and the transition ones) - do not repeat the link inside the question. Every advance message **without** `AskUserQuestion` - a question in text, a transition announcement in automatic mode, a resumption, a harness without hooks (Copilot) - starts with the line `📊 Dashboard: <url>`, the same URL of this run (`stats.py url` prints it again; it is instantaneous). No exception: the user follows the flow through the dashboard.

0. **Constitution first and immutable.** Each phase and subagent reads the **digest** of its phase (`validate_constitution.py --digest <fase>`), not the three documents. Its rules beat general preferences; no dependency outside the ones allowed in `architecture.md`; no phase edits the Constitution - changes only through the Constitution stage, with the user's approval (amendment).
1. The tests derive from the spec's acceptance criteria and verify results defined by the spec - they never mirror the implementation. Never weaken, skip or delete tests.
2. The gate runs through the `run_gate.py` script and must pass before the task is completed - the test runner decides, and a lower test count fails. **Per task, its own gate runs** (`quick`/`full`, a slice by the changed files; `check` without tests); **at the end of each phase, plus the `check`**; the full **`build` runs once, in the Verifier**. The script normalizes the line endings (LF/CRLF) of the changed files before running, does not repeat a gate that already passed for the same code (`(cache)`) and kills a hung command at the timeout - none of this is done by hand ([Gate speed](#gate-speed)).
3. One atomic commit per task (Conventional Commits; footer `Refs: <CHAVE>` when the feature came from a Jira card), with no code review per task: there is a single code review, over the whole feature, in the Validation (rule 5). The message never mentions the task, spec IDs or artifacts, which are not versioned. **Commit first, then record the `**Hash**` and mark the task in `tasks.md`** (outside the repository). Never group tasks.
4. After the LAST task, a **new Verifier always runs automatically** (author ≠ verifier): coverage anchored in the spec + discrimination sensor. It is the closing step of the Execute, never optional, never asked about. On receiving the verdict, **the orchestrator distills the SIGNALS into lessons** (`lessons.py add`).
5. **Validation after the Verifier PASS, always.** With `validate_state.py` = 0, the [Validation](references/final-validation.md) stage dispatches in parallel two new, read-only verifiers:
   - `business-validator`: was everything that the request, the card and the spec ask for delivered?
   - `feature-code-reviewer`: code review of the diff of the whole feature, the same one as the PR.

   The orchestrator **fixes all the findings without listing or asking**: it applies the round's fixes, runs **one gate for the round** and only then makes **one commit per fix** (`check_commit.py`); the following round reviews the delta of the fixes. The hash goes into the Fixes table of `final-validation.md`. A new round, with new reviewers, runs until it is clean, for a **maximum of 5 rounds**; after that, escalate to the user. If there was a fix, the Verifier runs again, once, at the end - incremental: only what the fixes touched is re-derived. The only question of the stage is whether to discard a High finding. Gate: `validate_validation.py` = 0. **With the gate green, publish the commits** - `push_feature.py <feature>`, without asking, in both advance modes; protected branch (`PROTECTED`) or a push that fails (`REJECTED`) = stop and ask - and only then enter the Entrega. Opening the PR remains manual.
6. **Delivery (`Entrega`) closes every feature, with the documents the user selects.** With the Validation approved (`validate_validation.py` = 0) and the commits published, the [Entrega](references/resume.md) stage opens with **the selection question**: `All` · `Select` (multiple choice: `pull-request.md`, `qa-tests.md`, `decisions.md`) · `None`, which ends the flow without a document. Only the selected ones are generated, in `<artefatos>/Resume/[ID_Task]/`. The stage is mandatory (the question is always asked; in automatic mode, announce and generate all), never before the Validation; the feature is only completed with `validate_resume.py <feature> --docs <seleção>` = 0 (`--docs none` when the user wanted no document). **The three documents are self-contained:** none mentions documents, tools or IDs of the flow (spec, ADRs, reports, Verifier, sensor, validators, `BR-NN`, `AD-NN`, requirement IDs...), which stay only on the machine of whoever ran it - the information is copied into the document, spelled out, and the gate fails the reference. The `pull-request.md` is for whoever reviews the PR; the `qa-tests.md` is shared and must be enough to test what was developed (business rules, changed endpoints with example request and response, detailed manual test script); the `decisions.md` lists, in a table, all the questions asked during the flow and the decisions made for lack of information in the story (context, question, options, recommendation, decision), from the log of rule 12.
7. **Blast radius:** approving a spec or tasks authorizes only implementation and local commits. `git push`, force-push, opening the PR, deploy, changes in production and other remote/destructive operations require explicit authorization for that action - even in automatic mode. **Single exception, permanently authorized by the user:** the push of the feature's commits at the closing of the Validation, always through `push_feature.py` (Validation gate green, clean tree, branch of the same name on the remote, never `--force`, never on a protected branch without asking). No other push: not during the Execute, not by workers, not a direct `git push`.
8. **No stage is skipped silently.** Every stage goes through the entry gate and the exit gate; when closing a stage, present the result and ask **one** advance question; to skip an optional stage (Plan, Discuss), the question carries the reason. Mandatory stages (Constitution, Specify, Tasks, Execute, Validation, Entrega) cannot be skipped, not even on request. Only advance without asking in automatic mode. **The advance question ends the turn**: after it, no action of yours until the user's answer. Automatic mode only exists by a literal request of the user in the prompt - never inferred ([Transitions](#transitions-between-stages)).
9. **Tasks is mandatory and always generates `tasks.md`**, in every scope (a Small feature has 1-3 tasks). The Execute does not start without `validate_tasks.py <feature> --checkpoint` = 0.
10. **File names in lowercase; content AND structure in the configured language** (the company's `language`, else the `language` at the root of the configuration file, else English). Language starting with `pt` → Portuguese headings, labels and statuses, from the `*-template.pt-BR.md` files; any other language → the English ones, from the `*-template.md` files. Within the chosen structure, never rename a heading, label or status: the gates check them (they accept both structures; the pairs are in `scripts/labels/`). Details in [artifacts.md](references/artifacts.md).
11. **Feature documents versioned per run.** Each invocation of this skill is a run, with a number N in the ID_Task. `spec.md`, `clarify.md`, `context.md`, `plan.md`, `tasks.md`, `validation.md`, `final-validation.md`, `pull-request.md`, `qa-tests.md`, `decisions.md` and the card `jira/<chave>.md` are logical names: on disk they exist as `<nome>_vN.md`. Before creating or changing one of them in this run, get the path with `python3 <jarvis-root>/scripts/jarvis_paths.py --company <id> --task <ID_Task> --doc <nome> --write` (creates this run's version as a copy of the latest one) and write only to it; to read, `--doc <nome>` (the latest version; the validators already use it). Never edit an earlier version nor write a name without the suffix ([artifacts.md › Versions per run](references/artifacts.md#versions-per-run)).
12. **Every answered question and every assumed assumption is recorded** - on the spot, with `python3 <jarvis-root>/scripts/decisions_log.py add <ID_Task> --stage <etapa> --kind <gap|flow> --context "<por que surgiu>" --question "<a pergunta>" --options "<A> | <B> | <C>" --recommended "<a recomendada>" --decision "<o que foi decidido>" [--by user|assumption|automatic] --company <id> --root <repository>` (the stage, why it came up, the question, the options, the recommended one and what was decided). `gap` = the story / the Jira card did not carry the information (requirement clarification, edge case, business rule, technical choice, and the assumptions made without asking); `flow` = how the flow is conducted (company, sizing, stage approval, skipping the Plan, inline/batches, discarding a High finding, push on a protected branch, Entrega selection). A question with several decisions embedded becomes one entry per decision. The questions asked before the ID_Task exists (company, sizing) are recorded as soon as it exists. It is from this log (`Plan/<ID_Task>/questions.jsonl`, which spans sessions) that the `decisions.md` of the Entrega comes: a question that was not recorded does not appear there. Never record a secret or personal data.
13. **Custom agent of the company - only at the end of Execute, Validation and Entrega.** When the company points an agent to the stage (`custom_agents.execute|validation|delivery` in the configuration file), it runs **once, after the stage's exit gate is green** and before the summary and the advance question - in the full and in the compact flow: `jarvis_company.py custom-agent <id> --stage <etapa>` → `stats.py custom-agent --phase start` → generic subagent described as `[custom] <Etapa> - <agente>` → `stats.py custom-agent --phase end --result PASS|WARN|FAIL`. It does not change code nor commit; its result goes into the stage summary; FAIL is not a gate - it enters the advance question (fix · proceed anyway · adjust; automatic mode stops and asks) and the fix follows the mechanism of the stage. A configured file that does not exist = warning + `--result MISSING`, never a block. Full procedure: [delegation.md › Custom agents of the company](references/delegation.md#custom-agents-of-the-company).
14. **Guardrails of the company - in every stage.** When the company has a guardrails agent (`guardrails` in the configuration file; `jarvis_company.py guardrails <id>`: exit 1 = none, 3 = file missing), its rules hold across the whole flow, full and compact: (a) read the file once per session and follow its rules in every stage, and pass its path in the payload of every subagent that writes or reviews; (b) at the end of **each** stage, when the stage's work passes its gate and before the summary and the advance question (and before the custom agent of rule 13), run the check: `stats.py guardrail --stage <etapa> --phase start` → generic subagent described as `[guardrail] <Etapa> - <agente>` → `stats.py guardrail --phase end --result PASS|WARN|FAIL`. It does not change code nor artifacts; its result goes into the stage summary; FAIL is not a gate - it enters the advance question (fix · proceed anyway · adjust; automatic mode and the transitions made without asking stop and ask) and the fix follows the mechanism of the stage. A configured file that does not exist = warning + `--result MISSING`, never a block. Full procedure: [delegation.md › Guardrails of the company](references/delegation.md#guardrails-of-the-company).

## Deterministic gates

They run before the human review - never from memory. Exit code different from zero = STOP and fix. **Never pipe a gate** (`| tail`, `| head`, `| grep`): the exit code becomes that of the last command of the pipe and a failure passes as green - the scripts' output is already short (that of `run_gate.py` ends in `result=PASS|FAIL`). Skip a script only when there is no code execution tool; in that case do the same checks by reading the artifact. All of them take `--company <id>` (and `--root <repositório>` when needed).

| Moment | Command | Checks |
| ------- | ------- | ------- |
| Start of the Constitution | `validate_constitution.py --plan [--jira <CHAVE>]` | GENERATE / UPDATE / KEEP per document (hash of the document's sources, grace period of 4 days, age > 45 days); on UPDATE, lists the files that changed and the sections to review |
| On finishing each document | `validate_constitution.py --stamp <doc>.md` | Writes `updated_at` and `sources_hash` (+ hash per file in `Constitution/.sources.json`) |
| Before the Specify | `validate_constitution.py [--jira <CHAVE>]` | Three documents with header, sections, security, coverage, DoD, AI rules, BR-NNN, versions, dependencies; fidelity of `architecture.md` to the repository (cited paths exist, folders with code are cited - warning); card via `validate_jira.py` |
| Before confirming the spec | `validate_spec.py <feature>` | EARS with SHALL, assumptions, IDs, sections; `clarify.md` closed; `context.md` when it exists; vague terms (warning) |
| End of the Specify | `validate_spec.py <feature> --checkpoint [--strict-ears]` | Checkpoint `Approved` with verifier and date; `--strict-ears` on Large/Complex |
| End of the Plan (when it runs) | `validate_plan.py <feature> --checkpoint` | Blueprint filled in, every requirement with a destination, dependencies in the Constitution, review `Approved` |
| Before presenting the tasks | `validate_tasks.py <feature>` | Granularity, diagram ↔ `Depends on`, `Tests` + `Gate`, spec requirements covered; `Where` checked against the repository (file marked as existing that does not exist, ambiguous path) |
| End of the Tasks | `validate_tasks.py <feature> --checkpoint` | `Approved` + approver + date; **chains** `validate_spec --checkpoint` and, with Plan, `validate_plan --checkpoint` |
| Each task | `run_gate.py <feature> --level <check\|quick\|full> --task T[N]` | Normalizes the line endings of the changed files, executes the command from `tasks.md`, writes `gate-log.jsonl`, fails a lower test count; does not repeat a gate that already passed on the same tree |
| End of each phase | `run_gate.py <feature> --level check --task T[N]` | The project compiles and passes lint (without tests); a `tasks.md` without the Check line falls back to Build |
| Each commit | `check_commit.py --message "<msg>" --task T[N] [--jira <CHAVE>]` | Conventional Commits, with no reference to the task or to the spec; with `--jira`, requires `Refs: <CHAVE>`; line endings (LF/CRLF) of the staged files |
| Verifier | `run_gate.py <feature> --level build --stage verifier` · `--level sensor --tests "<teste>"` | The whole suite, once, on the final HEAD; each mutation of the sensor runs only the test that covers it |
| Resumption | `validate_tasks.py <feature> --commits` | Marked tasks ↔ `**Hash**` in HEAD; unrecorded commits with the probable task |
| End of the Execute (Verifier) | `validate_state.py <feature>` | `validation.md` PASS consistent, real `arquivo:linha` (file:line) evidence with an assertion, sensor with no survivor, gate-log green, commit per task, range in HEAD, **clean tree** |
| Each round of the Validation (cross-check) | `validate_validation.py <feature> --no-chain` | Partial report: business table, rounds, resolutions, commits of the fixes |
| End of the Validation | `validate_validation.py <feature>` | `final-validation.md` APPROVED: business without ⚠️/❌ and with real evidence, at most 5 rounds, the last one with no High/Medium, every finding resolved (High discarded only with the user's approval), fixes in the range, range in HEAD; **chains** `validate_state.py` (Verifier on HEAD) |
| After the Validation is approved | `push_feature.py <feature>` | Chains `validate_validation.py`; clean tree; `git push` to the branch of the same name on the remote, without `--force`; `result=PUSHED\|UP_TO_DATE\|NO_REMOTE` (0) proceeds, `PROTECTED` (3) and `REJECTED` (4) stop and ask |
| Each answered question / assumed assumption | `decisions_log.py add <feature> --stage ... --kind gap\|flow ...` | Writes context, question, options, recommendation and decision to `Plan/<ID_Task>/questions.jsonl` (source of `decisions.md`) |
| End of Execute, Validation and Entrega (after the stage's exit gate) | `jarvis_company.py custom-agent <id> --stage <execute\|validation\|delivery>` · `stats.py custom-agent --stage <etapa> --agent <path> --phase start\|end [--result PASS\|WARN\|FAIL\|MISSING]` | The company's custom agent of the stage (exit 1 = none; 3 = file missing → `MISSING`, proceed); start and result recorded in the statistics. Not a gate: FAIL goes into the advance question (rule 13) |
| End of every stage (when the stage's work passes its gate, before the custom agent) | `jarvis_company.py guardrails <id>` · `stats.py guardrail --stage <etapa> --agent <path> --phase start\|end [--result PASS\|WARN\|FAIL\|MISSING]` | The check of the company's guardrails (exit 1 = none; 3 = file missing → `MISSING`, proceed); start and result recorded in the statistics. Not a gate: FAIL goes into the advance question (rule 14) |
| End of the Entrega | `validate_resume.py <feature> --docs <pr,tests,decisions\|...\|none>` | Only the selected documents, all without reference to artifacts of the flow: `pull-request.md` complete, consistent with the diff and without "How to review"/"Checklist"; `qa-tests.md` with business rules, endpoints with example request/response, execution script, scenarios and coverage; `decisions.md` with the two tables and all the recorded questions; chains `validate_validation.py` (and, through it, `validate_state.py`) |

### Gate speed

Build, tests and verifiers were a third of the active time of the features (measured on 51 of them). What the flow does to avoid reprocessing - without removing any verification:

| What | How | Where |
| ----- | ---- | ---- |
| Whole suite only once | `build` only in the Verifier; per task, its own gate; at the end of the phase, the `check` | [implement.md](references/implement.md) › Tiered gates |
| Gate per task in seconds | `quick` = lint/typecheck and tests **of the changed files** (`{changed...}`); independent parts in parallel (` +++ `) | [tasks.md](references/tasks.md) › Gate Check Commands |
| Only the tests that the changed code reaches | `{affected_tests}` / `{affected_test_dirs}` in the command: the tests that import the changed files, by the code graph | [tasks.md](references/tasks.md) › Gate Check Commands |
| Never the same code twice | cache per tree in `run_gate.py`: PASS already recorded for the same HEAD + changes = `(cache)` | automatic; `--no-cache` forces it |
| Line endings (LF/CRLF) | normalized on the changed files before each gate; checked on the stage before each commit | automatic (`check_eol.py`); never a separate step |
| Hung command | timeout per level; the gate fails instead of waiting for hours | automatic; `--timeout <s>` |
| Mutation sensor | each mutation runs only the test that covers it (`--level sensor --tests`) | [validate.md](references/validate.md) step 5 |
| Re-verification | the Verifier reuses the evidence of what has not changed since the HEAD already verified | [validate.md](references/validate.md) › Re-verification |
| Validation fixes | one gate per round (not per fix); the following round reviews the delta | [final-validation.md](references/final-validation.md) step 4 |

The dashboard shows the gate time per stage, what the cache avoided, the timeouts and the sensor (`execute.gate_log`).

## Company (first step)

**0. Run and dashboard, before anything else.** `python3 <jarvis-root>/scripts/stats.py start` (does not depend on the company): opens the run and prints the URL; the first message after it starts with `📊 Dashboard: <url>`; if it fails, `📊 Dashboard: unavailable - <reason>` and proceed without a dashboard. Details in [statistics.md](references/statistics.md).

This skill is used in projects of **different companies**, each with its own Jira and its own artifacts directory. Before the Constitution, any subagent and any script that writes to `<artefatos>`:

1. **List:** `python3 <jarvis-root>/scripts/jarvis_company.py list --root <repositório>` - prints the companies of the configuration file (id, name, artifacts directory, group, language of the artifacts, Jira URL, e-mail, origin of the token - never the token) and `Suggested: <id> (<reason>)` (the suggested company and why) when it can be inferred (`JARVIS_COMPANY`, single company, position of the repository in a company's `projects_root`).
2. **Ask** which company, with exactly the listed options, the suggested one first and marked as recommended (in Claude Code, `AskUserQuestion`). Accept id, name or number. Exceptions: **a single company** → announce it in one line and proceed; **automatic mode with a suggestion** → announce it and proceed; without a suggestion, ask anyway. Never choose by yourself between two or more companies without a suggestion; never invent a company.
3. **Confirm:** `python3 <jarvis-root>/scripts/jarvis_company.py resolve <resposta> --root <repositório>` (code 2 = not found: show the options again). Announce in one line: "Company: Acme (`acme`) - Jira at <url>, artifacts in <directory from resolve>, language <language>, JEV <`jev` line from resolve>, <RTK line from `stats.py start`>" - plus `, custom agents <the custom agents line of resolve>` only when the company has one (rule 13) and `, guardrails <the guardrails line of resolve>` only when the company has them (rule 14). The language shown by `resolve` is the language of the artifacts of this session (the prompt may ask for another). The `jev` line says whether the [JEV-assisted decisions](#jev-assisted-decisions) apply in this session: `enabled (...)`, `enabled (..., shadow mode)` or `disabled` - when disabled, follow the flow exactly as it is, without calling the JEV. An incomplete Jira does not block: say that API access will be unavailable and point to `python setups/setup.py --company <id>`.
4. **Use the id everywhere:** `--company <id>` on **all** the scripts of this skill and in the payload of every subagent that talks to Jira (`jira.ps1 -Company <id>`). Record it in the header of `tasks.md` (`**Company**`) and in the `## Handoff` of `state.md`.

**With no company configured** (`list` exits with 2): announce it and proceed without `--company` (artifacts in the default directory; no Jira through the API - `jira-history` will try the Atlassian MCP or ask for the card's content). With a card in the request, explain how to configure (`companies` in the usage file pointed to by `JARVIS_CONFIG` - it takes effect immediately - or `python setups/setup.py --company <id>`). Never ask for credentials in the chat nor write a token to an artifact. **Switching company** in the middle of the session = a new first step; a feature in progress stays in the company it started in.

Right after the company, the recording of the request (`stats.py prompt`, in [Output behavior](#output-behavior)) confirms that the dashboard hooks are arriving: if it prints `warning: no hook ...`, pass the warning on in one line (the dashboard will have no stages and tokens in this session) and proceed.

## Auto-sizing

**Complexity determines depth, not a fixed pipeline.** After the Constitution gate, announce in a few lines the estimated scope and the expected path, record `python3 <jarvis-root>/scripts/stats.py scope <Small|Medium|Large|Complex>` and confirm with the user before the Specify (the Constitution confirmation and the sizing confirmation are the same question). With the JEV enabled, the estimate comes from `jev_decide.py scope` ([JEV-assisted decisions](#jev-assisted-decisions)).

| Scope | What | Specify | Plan | Tasks | Execute |
| ------ | ----- | ------- | ---- | ----- | ------- |
| **Small** | ≤3 files, one sentence | One-line spec (inline) | Propose skipping | Lean `tasks.md` (1-3 tasks) | Implement + verify per task |
| **Medium** | Clear feature, <10 tasks | Brief spec + clarify | Propose skipping (inline plan) | Complete `tasks.md` | Implement + verify per task |
| **Large** | Several components | Complete spec + IDs | Blueprint + architectural review | Complete breakdown + dependencies | Implement + verify per task |
| **Complex** | Ambiguity, new domain | Complete spec + [discuss](references/discuss.md) | [Research](references/plan.md) + blueprint + review | Breakdown + phase plan | Implement + [interactive UAT](references/uat.md) |

- **Constitution, Specify, Tasks, Execute, Validation and Entrega are always mandatory**, in every scope. The scope changes the depth, never the existence of the stage. A **Small** scope that also fits the compact flow (up to 3 files, 1-3 tasks, nothing new, no sensitive surface - [references/quick.md](references/quick.md) › When it applies) gets, in the sizing question, the extra option "run it as the compact flow (`/jarvis quick`)": with that answer, close this run (`stats.py mark end`) and hand the request to the `jarvis` skill's `quick` command; the compact flow has no Verifier and no Entrega, and records `**Profile**: quick` in its `tasks.md`. Constitution documents that are up to date - or updated 4 days ago or less (grace period) - are not regenerated nor searched for again in the code: the cost on small features is validating and reading the digest.
- **Plan can be skipped** when the change is straightforward (no architectural decisions, no new patterns) - proposed in the closing question of the Specify, with the reason. When it runs, it ends at the Architectural Review checkpoint.
- **Discuss** runs inside the Specify when there are product gray areas or implicit requirement dimensions (persistence, external calls, authentication, payments, concurrency, state transitions); when it is not needed, say why and confirm in the same question.
- **Interactive UAT** runs inside the Execute, by the orchestrator, only for user-facing features with complex behavior.

## Transitions between stages

No stage starts, ends or is skipped without the user knowing. The rule applies to the orchestrator; workers and the Verifier follow what it decided.

**Confirmed mode (default) - one question per transition.** When closing each stage: (1) run the exit gate - red = fix it, do not ask about advancing; then the check of the company's guardrails, when configured (rule 14, every stage) - its result goes into the summary and a FAIL into the question; at the end of Execute, Validation and Entrega, then the company's custom agent of the stage, when configured (rule 13) - its result goes into the summary and a FAIL into the question; (2) show a short summary (file paths, decisions, pending items) that ends with one `JEV:` line with the decisions of the stage and their action (`JEV: scope Large 0.81 act · spec 2 dimensions, payments, plan - all settled` · `JEV: agents 7/7 settled, 1 overridden` · `JEV: off` when the company has no JEV), so that a decision that did not run is visible; (3) ask **one** question with options (in Claude Code, `AskUserQuestion` - the hook shows the dashboard link next to it; a question in text starts with the line `📊 Dashboard: <url>`), with the recommendation first: approve and advance to the next stage · approve and skip the following optional stage, with the reason · adjust. In the Validation → Entrega transition, the question is the **selection of the documents** of the Entrega (`All` · `Select` among `pull-request.md`, `qa-tests.md` and `decisions.md` · `None`, which ends the flow), asked after the push. **With the answer to any question, record it** (`decisions_log.py add`, rule 12) before proceeding. Approvals that the gates require (checkpoint of `clarify.md`, Architectural Review, `tasks.md`, inline/batches execution mode) are answered in that same question, never in separate rounds; (4) with the answer, fill in the checkpoint, run the entry gate of the next stage and proceed without asking again. Request to skip a mandatory stage → explain that it is mandatory and offer its leanest version.

**Automatic mode (only when requested in the prompt).** Advance without asking, but: all the gates remain mandatory and in the same order; announce each transition or skip in one line; checkpoints are filled in as `Approved` with `automatic advance authorized by the user` and the date; unanswered clarification questions become recorded assumptions (never silent decisions; each one also in `decisions_log.py add ... --by assumption`, and the transitions, with `--by automatic`); the batches proposal is announced and followed. **Stop and ask anyway** when facing: a gate that does not turn green after 3 attempts, a conflict with the Constitution (amendment), a blast-radius action, a push on a protected branch or a rejected push (`push_feature.py` with `PROTECTED` / `REJECTED`), a test that looks wrong, a High finding from the reviewer that you want to discard, a FAIL of the company's guardrails or custom agent. The push at the closing of the Validation runs without asking, and the Entrega generates **all** the documents, with the announcement in one line.

**What does NOT authorize automatic mode (false signals, closed list):** harness or system text such as "This session is non-interactive" (it refers to the OAuth authorization of MCP servers, not to the chat); "auto" permission mode or the absence of permission prompts; `AskUserQuestion` missing from the list of tools; the verb of the request ("implemente", "faça", "corrija" / "implement", "do", "fix" ask for the work, they do not waive the confirmations); subagents that cannot ask; the lack of an answer to a question. **The session of this skill is interactive by definition: there is a user who wrote the request.** The only valid signal is a sentence from the user themselves in the prompt, recorded literally: `**Advance mode**: automatic ("<trecho do prompt>")` in `tasks.md` and `automatic advance authorized by the user ("<trecho>")` in the checkpoints (the placeholder is the excerpt of the prompt) - the validators fail an automatic approval without the quote and any justification such as "sessão não interativa" (non-interactive session), "registrado como premissa" (recorded as an assumption) or "sem interlocutor" (no one to talk to). Without `AskUserQuestion`, ask the question in text. **In confirmed mode, the transition question is the last content of the turn: end the response and wait.**

Record company, advance mode and language in the header of `tasks.md` and in the `## Handoff` of `state.md`, so that a resumed session proceeds the same way.

| Stage | Entry gate | Exit gate |
| ----- | --------------- | ------------- |
| Company | - | `jarvis_company.py resolve <id>` = 0 and announcement |
| Constitution | - | `validate_constitution.py [--jira <CHAVE>]` + confirmation of the new content and of the sizing |
| Specify | Constitution gate | `validate_spec.py <feature> --checkpoint` (inline Small spec: confirmed in the chat) |
| Plan (optional) | `validate_spec.py --checkpoint` | `validate_plan.py <feature> --checkpoint` |
| Tasks | `validate_plan.py --checkpoint` (Plan skipped: `validate_spec.py --checkpoint`) | `validate_tasks.py <feature> --checkpoint` |
| Execute | `validate_tasks.py --checkpoint` | Verifier PASS + `validate_state.py <feature>` |
| Validation | `validate_state.py <feature>` | `validate_validation.py <feature>` + `push_feature.py <feature>` (push of the commits) |
| Entrega | `validate_validation.py <feature>` + the selection of the documents | `validate_resume.py <feature> --docs <seleção>` |

## Workflow

**New feature:** (0) Dashboard and company; (1) Constitution ([constitution.md](references/constitution.md)): `--plan`, Jira card if given ([jira.md](references/jira.md)), generate/update what the plan indicates (code first, questions later), `--stamp`, confirm and run the gate; (2) announce the sizing and confirm; (3) Specify → (Plan) → Tasks → Execute, with one question per transition; (4) Validation ([final-validation.md](references/final-validation.md)) after the Verifier PASS, closing with the push of the commits (`push_feature.py`); (5) Entrega ([resume.md](references/resume.md)) after the push: selection question for the documents and generation of only the selected ones.

**Several repositories in the same request:** by default, one flow per repository, in sequence (Constitution → Validation → Entrega of the first, then the next one), each with its own ID_Task and its own transition questions; when starting the next one, `python3 <jarvis-root>/scripts/stats.py bind <ID_Task> --company <id> --root <repositório>` takes the dashboard to it (a session follows one ID_Task at a time). **In parallel** only when the user asks for it (or accepts the offer): **multi-system mode** - `python3 <jarvis-root>/scripts/stats.py lanes --company <id> --task <ID_Task> --roots "<repo-1>,<repo-2>"` before the first subagent per system (one dashboard per system + the overall dashboard), one subagent per system per stage with the description starting with `[<Projeto>]`, `--root <repositório>` on every script, named agents with a lean payload instead of forks and one question per stage for all the systems. Full rules: [multi-system.md](references/multi-system.md). Never improvise parallelism without `stats.py lanes`: the statistics of all the systems get mixed into a single dashboard.

**Starting from a Jira card:** the company comes first (the credentials come from it); in the Constitution, dispatch `jira-history` with the key, the company id and the complete prompt → `<artefatos>/Constitution/jira/[chave].md`; the gate runs with `--jira <CHAVE>`; the Specify uses the card file as the primary input and the "Gaps and questions" become questions; the `pull-request.md` carries the key and the link.

**Amendment to the Constitution** (the feature requires changing guidelines, business or architecture): stop the phase, explain the conflict, get the approval, update through the Constitution stage (`--stamp`, history), run the gate and only then resume.

**Resuming work:** (0) Dashboard and company; check that the `**Company**` of the Handoff matches the chosen one; (1) `validate_constitution.py --resuming` (Constitution frozen during the feature: outdated or changed sources become a warning); (2) read `<artefatos>/state.md` (Handoff + Decisions, advance mode and language); (3) reconcile with git (`branch`, `status --porcelain`, `validate_tasks.py <feature> --commits`) - the evidence beats the snapshot; (4) propose the next step and wait for the confirmation (in recorded automatic mode, announce and proceed). Procedure: [memory.md](references/memory.md).

## Context loading strategy

**Always:** the Constitution digest of the phase - `python3 <jarvis-root>/scripts/validate_constitution.py --digest <specify|plan|tasks|execute|verifier|resume|testes> --company <id>` - pasted into the payload of workers, reviewer, Verifier, Validation verifiers (`resume` for the `business-validator`, `execute` for the `feature-code-reviewer`) and writers (`testes` is the one for the `manual-test-writer`). Never the three whole documents. With the JEV enabled, in the `specify` and `resume` phases add `--for "<resumo da feature>"` (a summary of the feature): the irrelevant BR rules and glossary terms leave the digest (the list of what was omitted is at the end of the section).

**The Constitution is the first source of facts about the project, in every phase** - that is why it is the first stage. Stack and versions, components, folders, integrations, data, CI and local execution commands, code and test patterns are already in the digest: do not rediscover them in the code. The code comes in only for what the digest does not answer (the files the feature touches, the neighboring tests, the exact signature of a function); a divergence found becomes an amendment proposal, never a silent fix ([knowledge-chain.md](references/knowledge-chain.md)).

**On demand (only what the current task needs):** `state.md` › Decisions (Plan, resumption) and Handoff (resumption only); confirmed lessons (`lessons.py list --status confirmed --for "<resumo da feature>" --company <id>`, in the Specify, Plan and Tasks - never candidates; `--for` keeps only the relevant ones and is ignored without the JEV); `Constitution/jira/[chave].md` (Specify; Plan for the enrichment from the code); `spec.md`; `clarify.md` (Specify; afterwards only for the reasoning of an edge case); `context.md`; `plan.md` (Tasks, Execute); `tasks.md` (Execute); the `*-template.md` only when creating the artifact; `documents/agents-index.md` (Tasks) and the complete `agents.md` only to break a tie - with the JEV enabled, the index is only opened for the tasks that `jev_decide.py agent --tasks-file` leaves in `detail.review`.

**Code: locate before reading.** Before opening a code file, ask the [code graph](#code-graph-read-less-locate-first) where what you need is and read only the excerpt. A whole file read to find a function, blind `cat`/`sed` and the same file reread by several agents were 38% of the content of the features.

**Do not reread.** What you have read in this session is still in your context: do not open the same excerpt again. After an `Edit`/`Write`, do not reread the file to confirm - the tool fails when the change does not apply, and the gate is what proves the code. To go back to a point of a file, `grep -n` it and `Read` with `offset`/`limit` around it, never the whole file again. A reference of this skill already read in the stage is not reopened whole: `grep -n` the section you need. After a context compaction, rereading what you need is not a reread. The same excerpt read twice was 36% of what the orchestrator read (22-47% in the subagents).

**Never load simultaneously** several specs or several architecture documents. **Target:** <40k tokens of total context; show the status when it goes beyond that ([context-limits.md](references/context-limits.md)).

## JEV-assisted decisions

The JEV (TypeSafe "System One") is a decision model, not an LLM: it returns an option, a level or a probability with calibrated confidence, in ~100 ms and for a fraction of the cost of one of your turns. It **only exists in this session if the chosen company has `jev.enabled: true` and a key** (the `jev` line of `resolve` shows that); the `/jarvis` router has its own block, at the root of the configuration. Disabled, without a key or without network = the flow is exactly today's; **no gate depends on it**. Mechanics, questions, thresholds and calibration: [jev.md](references/jev.md).

**Single rule, on every decision:** run `python3 <jarvis-root>/scripts/jev_decide.py <decisão> --company <id> ...`, read the JSON and follow the `action` field:

| `action` | What to do |
| -------- | ----------- |
| `act` | Follow the answer without deliberating; announce it in one line ("JEV: `<resposta>`, confidence 0.8x"). |
| `hint` | Use it as a hint; the decision remains yours, and you say in one line whether you followed it. |
| `defer` | Decide as you do today. |
| `shadow` | Shadow mode (calibration): decide as you do today and then run the same decision with `--llm-answer "<sua resposta>"` (your answer), which records the agreement. |
| `unavailable` (exit 3) | Decide as you do today; do not repeat the call in the same stage. |

| Moment | Decision / flag | What it replaces |
| ------- | -------------- | ------------------- |
| Constitution, before announcing the scope | `scope --request "<resumo>" [--card-file <jira/<chave>.md>] --files-touched <N>` (`N` = files found by `code_graph.py search` for the terms of the request) | the guess of Small/Medium/Large/Complex (record it with `stats.py scope`; if the user changes it in the sizing question, record the confirmed one with `stats.py scope` again) |
| Closing of the Specify, **one call** | `spec --spec-file <spec.md>` | four sweeps at once: the 9 implicit dimensions, "is discuss needed?", the sensitive surface (auth, secrets, PII, upload, payments → `security-specialist`) and "skip the Plan?"; `detail.review` lists the only items you reread the spec for |
| Specify gate | `validate_spec.py <feature>` - the JEV lint of the criteria runs by itself whenever the company's JEV is enabled (`--strict-jev` on Large/Complex; `--no-jev` turns it off) | the regex lint for vague terms (it keeps running) |
| Plan and Tasks, sensitive surface | the `sensitive` part of `spec`, carried in the `**Security**` header of `tasks.md`; `sensitive --file <plan.md>` again only when the Plan added an integration, a data store or a channel the spec did not have | detecting the surface again in every phase |
| Tasks, agents of **all** the tasks | `agent --tasks-file <tasks.md>` - one call: agent (or `NONE`), atomic?, code layer and gate hint per task | one call per task; reading `agents-index.md` and `agents.md` |
| Tasks gate | `validate_tasks.py <feature>` - the JEV check of granularity and layer runs by itself (`--no-jev` turns it off) | the "several files in the `Where`" heuristic (it keeps running) |
| Execute, after the PASS | `uat --spec-file <spec.md>` | judging whether the feature calls for interactive UAT |
| Lessons | `lessons.py add ... --dedup` · `lessons.py list --status confirmed --for "<resumo>"` (the canonical form of the command in the Specify, Plan and Tasks) | exact dedup by text; loading all the lessons |
| Digest | `validate_constitution.py --digest specify\|resume --for "<resumo>"` | the digest with all the BR rules and glossary terms |

**Per-item decisions** (`spec`, `agent --tasks-file`, `dimensions`, `sensitive`) bring an `action` per item, and the global `action` is `act` when no item is in the doubt band: with `act`, follow every item; with `hint`, reread the spec (or the task) **only for the items in `detail.review`** - never redo the whole sweep. **Record your overrides:** when you, or the user at the confirmation, end up with a different answer from an `act` or `hint`, run the same command again with `--llm-answer "<resposta final>" --why "<uma linha>"` (the cache makes it free). The statistics also reconcile the scope (`stats.py scope`), the agents (the approved `tasks.md`) and the Plan (`plan.md`) with what the JEV answered, so that the dashboard shows the LLM×JEV agreement per decision without shadow mode; the thresholds are recalibrated from it ([jev.md › Calibration](references/jev.md#calibration-shadow-mode-and-outcomes)).

Rules: only text from artifacts and from the request goes to the JEV (never source code, diffs, secrets or tokens); one call per decision per stage (and one `spec` / one `agent --tasks-file` call instead of several); the JEV never writes anything - `N/A because ...`, lessons and rewritten criteria are yours; announce what it decided in the `JEV:` line of the transition summary ([Transitions](#transitions-between-stages)). The statistics add up the JEV's tokens and cost separately (`statistics.md › JEV` and the dashboard card).

## Subagents and delegation

Full mechanics in [delegation.md](references/delegation.md); roles in `agents/tools/`.

- **Task batches (`phase-batch-worker`):** > ~8 tasks → propose subagents per batch (~7 tasks, whole phases) **in the approval question of `tasks.md`**; the answer goes in the `**Execution**` header. Batches run in sequence; each worker receives the execute digest, the spec/plan slice of the batch and only the conventions section of the agents of the tasks (`agent_conventions.py`), and returns a compact summary. Workers never create subagents. ≤ ~8 tasks or refusal → inline.
- **Verifier (`verifier`):** always, never asked about, after the last commit; it receives the verifier digest, [validate.md](references/validate.md) and the commit range; it returns verdict + SIGNALS + gaps. FAIL → lessons, fix tasks, redispatch with the previous report and the verified HEAD (incremental re-verification); max. 3 iterations before escalating.
- **Validation (`business-validator` + `feature-code-reviewer`):** always, after the Verifier PASS, in parallel, read-only, subagents **new on every round** (at most 5), with the git surface computed once per round; the `business-validator` receives the user's request, the card, the feature's artifacts and the resume digest; the `feature-code-reviewer`, the execute digest and the range `<primeiro>^..HEAD`. The one who fixes is the orchestrator, without listing or asking, with one gate per round; from round 2 onwards the reviewer receives the delta of the fixes; with a fix, a new Verifier (incremental) runs once, at the end ([final-validation.md](references/final-validation.md)).
- **Entrega (`pull-request-writer` + `manual-test-writer`):** only the writers of the documents the user selected (in parallel when it is both; none with `None`), read-only, with the git surface computed once; the `decisions.md` is written by the orchestrator itself, from `decisions_log.py list <ID_Task> --md`; the resume digest goes to the `pull-request-writer` and the testes digest (local execution, integrations, data, security) to the `manual-test-writer`; `validate_resume.py --docs <seleção>` at the end.
- **Custom agents of the company:** at most one per stage, only in Execute, Validation and Entrega, after the exit gate; generic subagent described as `[custom] <Etapa> - <agente>`, read-only in the repository, report in `Plan/<ID_Task>/custom/` ([delegation.md › Custom agents of the company](references/delegation.md#custom-agents-of-the-company)).
- **Guardrails of the company:** one agent for every stage; its rules go in the payload of the subagents that write or review, and its check runs after each stage as a generic subagent described as `[guardrail] <Etapa> - <agente>`, read-only, report in `Plan/<ID_Task>/guardrails/` ([delegation.md › Guardrails of the company](references/delegation.md#guardrails-of-the-company)).
- **Several systems in parallel (multi-system mode):** after `stats.py lanes`, one subagent per system per stage, dispatched together, with the description `[<Projeto>] <Etapa>` (`[comum]` for what serves all of them) and the payload of that system only (Constitution digest, spec/plan slice, its paths and `--root`); never a fork, which inherits the context of all the systems. Within a system, the batches go on in sequence ([multi-system.md](references/multi-system.md)).
- **Model level per role** (only if the harness allows it): high reasoning in the Plan, in core-domain batches, in the Verifier and in the `feature-code-reviewer`; cheaper in mechanical batches; medium in the Entrega. Advisory; no gate depends on it.
- **Without subagents:** execute each role yourself, in order, following the role's file (the Verifier in degraded mode, announced and recorded in the report). The dashboard recognizes the inline Verifier when you read `references/validate.md`; do not run `stats.py mark`.

Specialist agents per phase and how to consult them: [specialists.md](references/specialists.md).

## Code graph (read less, locate first)

`python3 <jarvis-root>/scripts/code_graph.py <consulta> --root <repositório> --company <id>` keeps an index of the repository (symbols with signature and lines, imports, tests, routes) and answers in a few lines. It updates itself on every query; stdlib only; **no gate depends on it** - if it fails or the language is outside the index (Go, TS/JS and Python complete; C#, Java and Kotlin approximate), the flow is the usual one, with `rg`/`grep`. Full table and examples: [code-analysis.md](references/code-analysis.md).

| Stage | Query | What for |
| ----- | -------- | -------- |
| Constitution | `structure --md` · the `--plan` and the gate already use the graph | Components and folders of `architecture.md` come from the code; a new folder, dependency between folders or route calls for the review of those sections; the gate warns about a cited path that does not exist and a folder with code outside the document |
| Jira card and Specify | `search <termos>` · `features <arquivo>` | Find the feature's area without sweeping; see which previous features touched it (spec and decisions) |
| Plan | `impact <arquivo>` · `outline` · `usages` | Blast radius, what to reuse and the risks, with `arquivo:linha` |
| Tasks | `validate_tasks.py` checks the `Where` · `{affected_tests}` in the Quick | A wrong path shows up before the Execute; the gate runs only the tests reached |
| Execute | `slice --where` in the worker's payload · `outline` / `symbol` before reading | The worker starts knowing where to change and reads only the excerpt |
| Verifier | `tests-for <arquivo>` · `impact --range` | Test of each mutation of the sensor; what to re-derive in the re-verification |
| Validation | `callers --range <primeiro>^..HEAD` in the reviewer's payload | Broken contract between layers without grep |
| Entrega | `structure` (routes) · `impact --range` | Endpoints and affected areas for the test script |

**Rule of doubt (applies to all agents).** Every answer carries the validity (`current` / `stale`) and the confidence (`exact` / `by name`). The graph **locates; it is never evidence**. Read the real code before editing an excerpt, before citing `arquivo:linha`, when the answer is `by name`, `stale` or empty (absence from the graph does not prove absence from the code) and when the graph contradicts the Constitution. If the next step is deciding where to look, use what you have; if it is writing code or asserting a fact, consult the code.

**Subagents** receive the line from [delegation.md › Code graph](references/delegation.md#code-graph-in-the-subagents-payload). The dashboard shows, per run, the navigation in the code, the rereads and the queries to the graph ([statistics.md › Code reading](references/statistics.md#code-reading)).

## RTK (token savings)

RTK summarizes the output of shell commands before it enters the context. It only applies when the RTK line of `stats.py start` (`RTK active (...)`, `RTK disabled ...` or `RTK enabled, but not installed ...`) says **active** (`rtk.enabled: true` in the configuration file and `rtk` on the PATH; `python3 <jarvis-root>/scripts/rtk_bridge.py status` checks it). Disabled or absent = the flow is exactly the usual one; **no gate depends on it**.

- **Main agent (Claude Code):** this skill's hook rewrites the Bash/PowerShell commands by itself (`git status` → `rtk git status`). Do not add the prefix by hand.
- **Subagents** (workers, reviewers, Verifier, Validation verifiers, writers) do not go through that hook; they have the same hook in the frontmatter of the agent (put there by the installer). RTK line `... - agents: hook` → add nothing to the payload; `... - agents: payload line` (plugin installation, where Claude Code ignores hooks of agents) → add to the payload of each one the line from [delegation.md › RTK](references/delegation.md#rtk-in-the-subagents-payload).
- **Harness without hooks (Copilot):** you prefix the long-output commands with `rtk` yourself, following the same line.
- **Never through RTK:** the items of `rtk.exclude` (default `git diff` and `git show`: a review reads the whole diff), this skill's scripts (`run_gate.py`, `validate_*.py`, `check_commit.py`, `stats.py` - their output is read by you and by the gates) and any command whose output will be read by a script. Summarized output that hid something you need: run it again unfiltered with `rtk bypass <comando>` (or `rtk recall <hash>`, when RTK points to the omitted excerpt).
- **Savings:** the dashboard shows, per run, the tokens that RTK saved (difference between two readings of `rtk gain -p`), and `statistics.md` carries the same block ([statistics.md › RTK](references/statistics.md#rtk)).
- **`rtk init -g`:** never (global hook, outside the skills and the agents). The "No hook installed" warning of RTK is turned off by `setup.py --enable rtk` (`rtk_bridge.py quiet`); if it shows up, ignore it.

## Commands

| Trigger in the request | Reference |
| ----------------- | ---------- |
| `company <id>` (alias `empresa <id>`), "para qual empresa" / "for which company", switching company (always the first step) | [Company](#company-first-step) · `scripts/jarvis_company.py` |
| `quick` (aliases `compact`, `compacto`, `rapido`), small code change (up to three files, one sentence, nothing new, no sensitive surface) | **Compact flow**: read [quick.md](references/quick.md) and follow it (Specify inline → Tasks → Execute → Validation, one question), the same way the `jarvis` router runs it with `/jarvis quick`; everything else in this table is the full flow |
| `constitution`, project principles, guidelines, business rules, project architecture (princípios do projeto, regras de negócio, arquitetura do projeto) | [constitution.md](references/constitution.md) · templates in [constitution-templates.md](references/constitution-templates.md) ([pt-BR](references/constitution-templates.pt-BR.md)) |
| key `NN-1234` or Jira URL, `jira <CHAVE>` (part of the Constitution) | [jira.md](references/jira.md) |
| `specify`, define requirements (definir requisitos) | [specify.md](references/specify.md) · [specify-template.md](references/specify-template.md) ([pt-BR](references/specify-template.pt-BR.md)) |
| `discuss`, capture context, "how should this work" (capturar contexto, "como isso deveria funcionar") | [discuss.md](references/discuss.md) · [discuss-template.md](references/discuss-template.md) ([pt-BR](references/discuss-template.pt-BR.md)) |
| `plan`, technical blueprint, `design`, API contracts (contratos de API) | [plan.md](references/plan.md) · [plan-template.md](references/plan-template.md) ([pt-BR](references/plan-template.pt-BR.md)) |
| `tasks`, break into tasks (quebrar em tarefas) | [tasks.md](references/tasks.md) · [tasks-template.md](references/tasks-template.md) ([pt-BR](references/tasks-template.pt-BR.md)) |
| `implement`, build, execute (executar) | [implement.md](references/implement.md) (workers: [implement-worker.md](references/implement-worker.md)) |
| `validate`, `verify`, test (testar), `UAT`, "walk me through this" ("me guie por isso") | [validate.md](references/validate.md) · [validate-template.md](references/validate-template.md) ([pt-BR](references/validate-template.pt-BR.md)) · [uat.md](references/uat.md) |
| `validation` (aliases `validação final`, `validacao`, `code review da feature`), "does it meet what was asked?" ("atende ao que foi pedido?"), reviewing the whole feature before the PR; push of the feature's commits | [final-validation.md](references/final-validation.md) · [final-validation-template.md](references/final-validation-template.md) ([pt-BR](references/final-validation-template.pt-BR.md)) · `scripts/push_feature.py` |
| `delivery` (aliases `entrega`, `pr`, `summary`, `resumo`), PR text/description (texto/descrição da PR), QA tests (testes QA), manual test script (roteiro de testes manuais), decisions / flow questions (decisões / perguntas do fluxo); also on demand for a feature of the compact flow (`**Profile**: quick` in its `tasks.md` - the gates accept the profile) | [resume.md](references/resume.md) · [resume-template.md](references/resume-template.md) ([pt-BR](references/resume-template.pt-BR.md)) |
| several repositories/systems in the same request, "in parallel", "you can parallelize" ("em paralelo", "pode paralelizar"), one dashboard per system | [multi-system.md](references/multi-system.md) · `scripts/stats.py lanes` |
| `record decision`, project-level decision · `pause work`, I need to stop (preciso parar) · `resume work`, `resume` (alias `retomar`), continue from where we stopped (continuar de onde paramos) | [memory.md](references/memory.md) |
| load/record lessons, what we learned (carregar/registrar lições, o que aprendemos) | [lessons.md](references/lessons.md) |
| JEV, TypeSafe, assisted decisions, shadow mode, "is the JEV on?" (decisões assistidas, modo sombra, "o JEV está ligado?") | [jev.md](references/jev.md) · `scripts/jev.py status --company <id>` · `scripts/jev_decide.py catalog` |
| code graph, "where is", "who calls", "what does this impact", code map (grafo de código, "onde fica", "quem chama", "o que isso impacta", mapa do código) | [Code graph](#code-graph-read-less-locate-first) · [code-analysis.md](references/code-analysis.md) · `scripts/code_graph.py` |
| RTK, "is RTK on?" ("o RTK está ligado?"), token savings of the commands | [RTK](#rtk-token-savings) · `scripts/rtk_bridge.py status` · `scripts/rtk_bridge.py gain` |
| `version` (alias `versao`), `--version`, "qual a versão do jarvis" / "which jarvis version" | Answer `Jarvis IA <version from the **Version:** line>` ([Version](#critical-rules-read-before-acting)) · `scripts/jarvis_version.py` |

## Output behavior

- **Dashboard link on every advance:** through the hook, next to every `AskUserQuestion` question; in the other advance messages (first message after `stats.py start`, question in text, automatic mode, resumption, harness without hooks), the first line is `📊 Dashboard: <url>`.
- **Messages to the user are written in the user's language** (the language of the conversation): summaries, announcements, questions and their options. The sample wording in this file and in the references is English; translate it when the user writes in another language. Lines printed by the scripts and by the hook (`📊 Dashboard: <url>`, gate messages) are shown as they come.
- **Do the work; do not narrate the machinery.** Produce the artifact of the phase instead of narrating each step. The exception is the transitions: short summary + the single question (or the one-line announcement, in automatic mode) are mandatory.
- **Compact output in the Execute.** Per task, record the result of the checks and only the exceptions; the complete evidence belongs to the Verifier (`validation.md`). Output tokens are the most expensive of the cycle.
- **Match the effort to the work.** Light steps do not need top-tier reasoning; heavy steps (complex plan, ambiguous feature) do. Mention this at most once per session, and only if it helps.
- **Plain, decisive voice** in the artifacts, commits and summaries ([coding-principles.md](references/coding-principles.md)): start with the verdict, definitive decisions, no rambling.
- **Never invent.** Research through the [knowledge verification chain](references/knowledge-chain.md); uncertainty is always preferable to invention. Search tools, with the code graph first: [code-analysis.md](references/code-analysis.md).
- **Statistics:** after the company and as soon as you understand the request, record `stats.py prompt --company <id> --root <repositório> [--task <ID>] --text "<resumo de 2-4 frases>" --files <a,b>` (a summary of yours in 2-4 sentences, never the literal prompt, code or secrets - it is the "Prompt Final (resumo da skill)" of the dashboard; the text the user typed is recorded by itself when the run is opened, with the secrets masked; `--company` and `--root` are what puts the statistics in the right folder of the artifacts). If the command prints `warning: no hook ...`, pass it on in one line. Harness without hooks: `stats.py mark <etapa>` when starting each stage and `mark fim` when closing the Entrega (in Claude Code do not run `mark`). Never edit `statistics.*` or `events.jsonl`; none of this is a gate.
