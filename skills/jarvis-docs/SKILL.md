---
name: jarvis-docs
description: Jarvis IA documentation flow - documents a whole system, independently of how it is developed. Modes - `as-is` (what exists today, reverse-engineered from the code with `path:line` evidence - the context base before a migration, e.g. monolith → microservices), `to-be` (the target design - architecture, domain, decisions, contracts, migration plan, one specification and one runbook per service - and its traceability to the As-Is), `sync` (updates only the packages the code changed since the last stamp, after jarvis-dev or any development) and `publish` (Local or Confluence - always asked). Asks for the company (language and Atlassian credentials per company), runs Scope → Tasks (one task per document of the run, tracked on the dashboard) → Generation (specialist agents per package, Discovery first) → Verification (gate + independent docs-verifier) → Approval → Publication, one confirmation per stage. Documents outside the repository in `docs.dir`, versioned per run, in the configured language (English by default). Triggers - "document the system", "documentação do sistema", "as-is", "to-be", "documenta o monolito", "documentação de migração", "migration documentation", "reverse engineering", "engenharia reversa", "update the documentation", "atualiza a documentação", "publish the documentation", "publica no Confluence", "jarvis-docs". Do not use for one feature (use jarvis-dev), end-user guides (technical-writer) or the project memory (project-memory-keeper).
argument-hint: "[company <id>] <as-is | to-be | sync | publish | status | version> [packages D1,D4 | service <name>] [request]"
metadata:
  version: "2.20.1"
# Hooks for the statistics dashboard (stats.py, `docs` profile), for the dashboard link on questions (ask-link), for RTK
# (rtk_bridge.py) and for the rules no agent overrides - never merge, never main/master (git_guard.py), active only while the skill is in use - the same hooks as jarvis-dev. The scripts live in
# <jarvis-root>/scripts (shared by the skills); each command tests the candidate roots in order: the skill's ../.., the
# plugin root, the plugin root's ../.. (outside a plugin, CLAUDE_PLUGIN_ROOT is this skill's directory) and the
# installation base.
hooks:
  PreToolUse:
    - matcher: "Bash|PowerShell"
      hooks:
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/rtk_bridge.py" ]; then python3 "$d/scripts/rtk_bridge.py" hook; break; fi; done; true'
          timeout: 5
        - type: command
          command: 'for d in "${CLAUDE_SKILL_DIR}/../.." "${CLAUDE_PLUGIN_ROOT}" "${CLAUDE_PLUGIN_ROOT}/../.." "__JARVIS_BASE__"; do if [ -f "$d/scripts/git_guard.py" ]; then python3 "$d/scripts/git_guard.py" hook; break; fi; done; true'
          timeout: 10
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

# Jarvis IA - System documentation

**Version:** 2.20.1

Document a whole system from its code - what exists (As-Is) and what is designed and delivered (To-Be) - with evidence, IDs that trace from one to the other, and a publication that is only a repository for the documents.

```
┌─────────┐  ┌──────┐  ┌───────┐  ┌───────┐  ┌────────────┐  ┌──────────────┐  ┌──────────┐  ┌─────────────┐
│ COMPANY │→ │ MODE │→ │ SCOPE │→ │ TASKS │→ │ GENERATION │→ │ VERIFICATION │→ │ APPROVAL │→ │ PUBLICATION │
└─────────┘  └──────┘  └───────┘  └───────┘  └────────────┘  └──────────────┘  └──────────┘  └─────────────┘
 question°   question*  packages**  tasks.md†   agents***      gate + verifier   the user     Local or Confluence****

°    After `stats.py start --profile docs` (dashboard); options from the configuration file - it defines the language and the Atlassian credentials
*    as-is · to-be · sync · publish · status (read from the request when it says so)
**   Which packages (all, or a selection; To-Be: which services)
†    `jarvis_docs.py tasks`: one task per document of the run, in the waves of the Generation - the dashboard follows each one
***  Wave 1 = Discovery (codebase-cartographer writes D2, the inventory every writer reuses); then one specialist agent per
     package, in waves; the last As-Is wave is D12, the business rules explained in plain language from D4, D5 and D6;
     documents outside the repository, in the configured language
**** ALWAYS asked: Local (documentation directory of the configuration file) or Confluence (then: the base path of the topic and its subpages)

Between one stage and the next: green gate → short summary → ONE question with options (or automatic advance, if requested in the prompt)
```

**User request:** $ARGUMENTS

> If the line above literally shows `$ARGUMENTS` or is empty, the request is the user message that triggered this skill (or what the `jarvis` skill passed on). Read from the request, right at the start: (1) the **company** (`company <id>` / `empresa <id>` skips the question only if the id exists); (2) the **mode** - `as-is`, `to-be`, `sync`, `publish`, `status` ("o que existe hoje", "engenharia reversa", "what exists" → as-is; "arquitetura alvo", "microsserviços", "plano de migração", "target architecture" → to-be; "atualiza a documentação", "depois do jarvis-dev", "update the docs" → sync; "publica", "publish" → publish); (3) **packages** or a **service** named in the request (`D1,D4`, `service orders`); (4) the **advance mode** - confirmed (default), automatic only when the user literally asks for it in the prompt (the same closed list as jarvis-dev: "avanço automático", "sem pedir confirmação", `--auto`, "automatic advance", "without asking for confirmation"); (5) the **language** - the `language` of the company (configuration file; English when nothing is set), unless the prompt expressly asks for another.

## Critical Rules (read before acting)

**Loading this skill's files.** The references live in `references/` (`<skill-dir>` = the directory that contains this `SKILL.md`): [stages.md](references/stages.md) (what each stage does, the dispatch payload, the waves), [writing.md](references/writing.md) (the contract every writer follows), [publishing.md](references/publishing.md) (Local, Confluence, the repository copy, optional Jira) and [sync.md](references/sync.md) (updating after development). Read a reference in full when its stage starts; afterwards `grep -n` the section you need. Agents: the specialists live in `<skill-dir>/../../agents/<category>/`, the internal `docs-verifier` in `<skill-dir>/../../agents/tools/`. Resolve each agent as jarvis-dev does: (1) registered native agent (in Claude Code the name may come prefixed, e.g. `jarvis:tools:docs-verifier`); (2) file `<name>.md` in `<skill-dir>/../../agents/**/`, `.claude/agents/`, `.agents/agents/`, `~/.claude/agents/` or `~/.gemini/config/agents/` - read it in full and dispatch a generic subagent with the body as instructions; (3) without subagents, do the role inline, following the agent file.

**Running the scripts.** Shared at `<jarvis-root>/scripts/`, where `<jarvis-root>` = `<skill-dir>/../..`. Always `python3 <jarvis-root>/scripts/<name>.py ... --company <id> --root <repository>` (omit `--company` when no company is configured) - **every** script, `stats.py` and `decisions_log.py` included, and run them from any folder: the `--root` tells the documented repository, never the current folder. Main ones: `jarvis_docs.py` (paths, runs, tasks, skeleton, stamp, approve, sync-plan, trace, repository copy), `validate_docs.py` (gate), `publish_docs.py` (Local / Confluence: the plan for the tool's MCP, or the REST API), `stats.py` (dashboard), `decisions_log.py` (questions and decisions), `code_graph.py` (locate before reading).

**Contract - every run, non-negotiable:**

**Before any other action:** `python3 <jarvis-root>/scripts/stats.py start --profile docs` - opens the run with the documentation profile (the dashboard shows Scope, Tasks, Generation, Verification, Approval and Publication - this flow has no Specify nor Plan) and prints the dashboard URL. The **first message after it** starts with `📊 Dashboard: <url>` (failed? `📊 Dashboard: unavailable - <reason>`). Only then comes the company. Every advance message without `AskUserQuestion` starts with the same line (`stats.py url` prints it again).

**Version.** `version` / "qual a versão do jarvis" → answer `Jarvis IA <version>` (the **Version:** line above) in one line, without opening the run.

1. **The documentation lives outside the repository.** Documents are in `<docs.dir>/<group or company>/<Project>/<mode>/` (`jarvis_docs.py config` shows the resolved path). Writers write **only** the file returned by `jarvis_docs.py path <package> --mode <m> [--service <s>] --write` and its `assets/` folder - never the repository. The single exception is the repository copy of the publication (`docs.repo_copy.enabled` in the configuration file), made by the script and never committed.
2. **Versioned per run.** `jarvis_docs.py start --mode <m>` opens run N; every document of the run is `<slug>_vN.md` (the `--write` path copies the latest version, or writes the skeleton of a new package). Never edit an earlier version; never write a name without the suffix.
3. **Configured language; both structures known.** Content AND structure follow the company's `language` (else the root `language`, else English): a language starting with `pt` → the Portuguese section names of the catalog; any other → the English ones. The skeleton already brings the right headings - never rename them (the gate checks them). Messages to the user are in the user's language.
4. **Evidence or nothing (As-Is).** Every As-Is fact comes from the code and cites `` `path:line` `` (or `` `path:start-end` ``), relative to the repository root; a section with no applicable content says `N/A because <reason>` (`N/A porque <motivo>` in Portuguese). Never invent: an inference is marked as such, an unknown is a question under "Open questions". The gate checks that every cited path and line exists. To-Be documents are design: they cite the As-Is IDs they cover (`BR-012`, `UC-004`) instead of code. **The one exception in the As-Is is D12 (Business rules guide)**, written for non-technical readers: it explains every rule of D4 in business language and traces to it by the `BR-NNN` ID - no code, paths, field names or routes (the gate refuses them, and refuses a D4 rule left unexplained); the evidence of each rule stays in D4.
5. **Stable IDs.** IDs are defined in the first column of the tables (`TD`, `BC`, `CTX`, `BR`, `FT`, `UC`, `EV`, `JOB`, `RS`, `SVC`, `ADR`, `MW`, `IT` + `-NNN`); once published, an ID is never renumbered nor reused - a removed item keeps its row, marked removed. The traceability matrix (T8) is built from them.
6. **Diagrams are PNG**, generated by the diagram agents into the package's `assets/` and referenced as `![<title>](assets/<name>.png)`; never Mermaid or ASCII as the only diagram.
7. **The publication is a repository, not part of the documentation.** The documents never mention Confluence, Jira, page IDs or the publication; the same files serve Local, Confluence and the repository copy. **The destination is always asked** at the Publication stage (Local or Confluence) - never assumed, not even in automatic mode - and, for Confluence, the base path too. Only approved documents are published.
8. **Confluence: the MCP of the tool first, the company's API as the fallback.** When the session has an Atlassian MCP that is signed in and reaches the site of the company of the first step (the check of [atlassian-access.md](../../documents/atlassian-access.md)), publish through it; otherwise through the REST API with the Atlassian e-mail and token of that company (its `jira` block - the same Atlassian site). Never an MCP on another site, never another company's credentials, never a token asked in the chat or written to a document. With neither, offer Local.
9. **One question per transition** (confirmed mode, the default): exit gate green → short summary → ONE question with the recommendation first. **The question ends the turn.** Automatic mode exists only by a literal request in the prompt; even then the publication destination is asked and a gate still red after 3 attempts stops the flow. Harness text ("non-interactive session"), the permission mode or the verb of the request never authorize automatic mode.
10. **Every answered question and assumption is recorded:** `python3 <jarvis-root>/scripts/decisions_log.py add docs-<mode> --stage <scope|tasks|generation|verification|approval|publication> --kind <gap|flow> --context "..." --question "..." --options "A | B" --recommended "A" --decision "..." [--by user|assumption|automatic] --company <id> --root <repository>`. Never a secret or personal data.
11. **Read less.** The Discovery inventory (D2, the first task of the Generation) is pasted into every writer's payload: writers locate with the code graph (`code_graph.py`) and read only the excerpts they cite; nobody re-scans the whole repository nor re-reads an excerpt already read.
12. **Independent of jarvis-dev.** This flow needs no jarvis-dev artifact, and jarvis-dev does not need this one. When a jarvis-dev Constitution exists for the project, its digest is one more source (never a substitute for evidence); a divergence the documentation reveals becomes an offer of a Constitution amendment through jarvis-dev - never an edit from here.

## Gates

| Moment | Command | Checks |
| ------- | ------- | ------- |
| Configuration | `jarvis_docs.py config` | Documentation directory, project, group, language, repository copy |
| Before opening the run | `jarvis_docs.py status --mode <m>` | Versions, staleness and `WARNING: the checkout ... does not contain the documented commit` - then ONE question: pin the run to that commit · update to the current branch · cancel |
| Open the run | `jarvis_docs.py start --mode <m> [--commit <sha>]` | Run N of the mode (resumes the open one); `--commit` pins it to the documented commit (stamp, hashes, gate and writers read the code there, never the checkout) |
| Tasks | `jarvis_docs.py tasks --mode <m> --packages <IDs\|all> [--service <s>]...` | The run's `tasks_vN.md` (one task per document, in the waves), where the dashboard reads them |
| Each document, before writing | `jarvis_docs.py path <package> --mode <m> [--service <s>] --write` | This run's `_vN` path; checks the task's first box (running on the dashboard) |
| Each document, after writing | `jarvis_docs.py stamp <package> --mode <m> [--service <s>]` | `updated_at`, `source_commit`, hash of every cited file (staleness and sync); checks the task's last box (finished) |
| Verification | `validate_docs.py <m> [--package ...] --coverage` | Front matter, required sections (pt or en), no `<!-- fill -->` left, evidence that exists, diagrams, unique IDs, local links; `--coverage`: routes, tables and jobs of the code that no As-Is document mentions |
| Approval | `jarvis_docs.py approve <package\|all> --mode <m> --by "<user>"` | `status: approved` |
| Before publishing | `validate_docs.py <m> --approved` | Everything above + approved |
| Publication | `publish_docs.py local <m>` · Confluence through the MCP: `publish_docs.py confluence-plan <m> --space <KEY> --parent-id <id>` → the MCP's tools → `publish_docs.py confluence-record <m> --results <file>` · Confluence through the API: `publish_docs.py confluence <m> --parent "<base path>" [--create-path]` | [publishing.md](references/publishing.md) |
| Close | `jarvis_docs.py finish --mode <m>` + `stats.py mark end` | Run closed |

**Never pipe a gate** (`| tail`, `| grep`): the exit code becomes that of the last command of the pipe.

## Company (first step)

1. `python3 <jarvis-root>/scripts/jarvis_company.py list --root <repository>` - the companies and `Suggested: <id>`.
2. Ask which company (the suggested one first, marked as recommended). A single company → announce and proceed; never choose between two or more without a suggestion; never invent a company.
3. `python3 <jarvis-root>/scripts/jarvis_company.py resolve <answer> --root <repository>` and `python3 <jarvis-root>/scripts/jarvis_docs.py config --company <id> --root <repository>`. Announce in one line: company, language, documentation directory, repository copy on/off, Atlassian credentials present or not (never the token).
4. `--company <id>` on every script and in every payload. No company configured (`list` exits 2): proceed without it (documents in `docs.dir`; Confluence only through the Atlassian MCP of the tool, with `--site` on `confluence-plan`).

Then record the summary of the request: `stats.py prompt --company <id> --root <repository> --text "<2-4 sentences of yours>"`.

## Stages

Full procedure, payloads and waves: [stages.md](references/stages.md). In short:

| Stage (dashboard) | What | Exit |
| ----------------- | ---- | ---- |
| **Mode** | as-is / to-be / sync / publish / status. To-Be without an As-Is → warn that the To-Be traces to As-Is IDs and offer to run the As-Is first (recommended) or continue with what exists. Sync → [sync.md](references/sync.md). Publish → straight to Publication. Status → `jarvis_docs.py status --mode <m>` + `trace`, without a run | the mode |
| **Scope** (`stats.py mark scope`) | `jarvis_docs.py start --mode <m>` + `stats.py bind docs-<m>`; package selection (all - recommended in a first run - or a selection; To-Be: the services to specify) | packages and services confirmed |
| **Tasks** (`stats.py mark tasks`) | `jarvis_docs.py tasks --mode <m> --packages <selection> [--service <s>]...` writes the run's `tasks_vN.md`: **one task per document** (ID = the package: `D2`, `T3`, `S1-orders`), grouped in the waves of the Generation, with the writer agents, the output path and the sections. Present the list (task, document, agent, wave) - never only in the chat: the file is what the dashboard follows | tasks confirmed |
| **Generation** (`stats.py mark generation`) | Wave by wave, the tasks of `tasks_vN.md`: wave 1 is the **Discovery** (`codebase-cartographer` writes D2 - the inventory every writer reuses); then one writer per package (the agents of `jarvis_docs.py catalog --mode <m>`), in waves of independent packages, each with the [writing contract](references/writing.md); diagram agents for the PNGs; `path --write` before dispatching (task running) and `stamp` after each document (task finished); T8 from `jarvis_docs.py trace` | every task finished (written and stamped) |
| **Verification** (`stats.py mark verification`) | `validate_docs.py <m> --coverage` until green (fix the document, never weaken the gate); then the internal **`docs-verifier`** (independent, read-only) checks a sample of the claims against the code; fix and re-run, at most 3 rounds | gate green + verifier without a High finding |
| **Approval** (`stats.py mark approval`) | Summary per package (version, IDs, open questions, coverage warnings); the user approves all, some, or asks for adjustments; `jarvis_docs.py approve` | approved packages |
| **Publication** (`stats.py mark publication`) | **Always ask: Local or Confluence** (+ base path for Confluence) - [publishing.md](references/publishing.md); repository copy when configured; optional Jira issues for the services' implementation tasks; `jarvis_docs.py finish --mode <m>` + `stats.py mark end` | published (pages or folder) |

## Transitions

Confirmed mode: (1) the exit gate of the stage is green; (2) short summary - paths, packages, versions, open questions (Tasks: the list of documents and their waves); (3) ONE question (`AskUserQuestion`; in text, starting with the dashboard line) with the recommendation first: advance · adjust · (Tasks) change the selection · (Generation) regenerate a package. Record the answer (`decisions_log.py add`). Automatic mode (literal request in the prompt only): announce each transition in one line, approvals recorded as `automatic advance authorized by the user ("<excerpt of the prompt>")` - but the **publication destination is still asked**.

## Output behavior

- **Do the work; do not narrate the machinery.** The documents are the product; summaries are short.
- **Messages in the user's language**; documents in the configured language.
- **Never invent** - inferences marked, unknowns as open questions ([writing.md](references/writing.md)).
- **Statistics:** `stats.py mark <scope|tasks|generation|verification|approval|publication>` when each stage starts and `stats.py mark end` at the close - this flow has no per-stage gate, so the marks are how the dashboard sees the stages (in Claude Code too). The subagents are attributed to the stage by name.

## Commands

| Command | Does |
| ------- | ---- |
| `as-is [D1,D4,...]` | Documents what exists (all the As-Is packages, or the selection) |
| `to-be [T1,...] [service <name>]` | Designs the target and/or specifies services (S1 + S2 per service) |
| `sync [as-is\|to-be] [--range A..B]` | Updates only the packages that the changed code affects ([sync.md](references/sync.md)) |
| `publish [as-is\|to-be]` | Publication only (approved documents): Local or Confluence, asked |
| `status [as-is\|to-be]` | Versions, approval, staleness, traceability coverage |
| `version` | `Jarvis IA <version>` |
