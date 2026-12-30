# Statistics and dashboard

**Goal**: show, while the skill runs, which stage the flow is in, how much time and how many tokens each stage spent and how much is left - in a local dashboard and in a `statistics.md` that stays next to the feature's delivery. The dashboard also shows start and end, input and output tokens, the LLM model, the agents used, the flow per stage (name and status; click for the details), the summary of the initial prompt and the generated artifacts, with links.

It is a passive resource. It is not a stage, it is not a gate and it does not change what the flow does: if any part fails, the skill carries on the same way and only the statistics end up incomplete.

```
jarvis-dev in use ──► hooks in the SKILL.md frontmatter (async, never block)
                          │  PostToolUse and PostToolUseFailure (Bash, PowerShell and Skill only) / SubagentStart / SubagentStop / UserPromptSubmit / Stop
                          ▼
                       scripts/stats.py hook ──► <stats>/sessions/<sid>.events.jsonl   (one file per session; `ex` = run, `tk` = feature)
                          │                       + transcript of the session and of the subagents (tokens)
                          ▼
                       <stats>/sessions/<sid>.<Projeto>.<ID_Task>.v<N>.statistics.json   (flow = run N of the skill on the feature)
                          ▼
                       <artefatos>/Resume/<ID_Task>/statistics_vN.md/.json   (the run)  +  statistics.md/.json   (aggregate of all of them)
                          ▼
                       scripts/stats_dashboard.py ──► http://127.0.0.1:8765  (SSE, localhost only)
```

---

## Runs

**Each invocation of the skill is a run** - `/jarvis-dev ...` typed again, the Skill tool or the `stats.py start` that opens every flow (the first step of the contract). The run has its own flow in the dashboard, its own timeline, its own tokens and its own `Resume/<ID_Task>/statistics_vN.md`; the N is the same as the `_vN` suffix of the documents ([artifacts.md › Versions per run](artifacts.md#versions-per-run)) and is recorded in `Plan/<ID_Task>/executions.json` on the run's first contact with the feature. Calling the skill several times in the **same session**, for the same ID_Task or not, mixes nothing: when the run opens, the feature in effect is reset, so the Constitution of a new feature (which runs before the ID_Task exists) never lands on the previous feature, and the previous run ends there (`superseded_by: "new run"`; `"nova execução"` in older JSON). The same invocation seen by the hook and by `stats.py start` within 3 minutes, still without a feature, is a single run. A new run inherits the stages that the previous ones completed (`inherited: true`) - except the ones it **redoes**: a gate that closes again, successfully, a stage from Specify onwards (`validate_spec/plan/tasks --checkpoint`, `validate_state`, `validate_validation`, `validate_resume`) cancels the inheritance of that stage and of the following ones, and the timeline shows the redone work. The Constitution, revalidated in every run, and the resumption (`--resuming`, `validate_tasks --commits`, commits that continue the Execute) cancel nothing (1.13; before that, a run that redid the Specify of a feature already taken to Validation showed the Validation as "Running"). Flows recorded before runs existed remain as session × feature and show up as run 1 (`legado`).

## General summary (per company)

A view of all the features that `jarvis-dev` developed for **one** company - never of all of them together. It only exists on command: `/jarvis general-summary [company]` (the skill asks for the company, with the options from the configuration file, when the prompt does not bring it) or `stats.py summary --company <id>`. The command reads the aggregated `Resume/<ID_Task>/statistics.json` files from the company's artifacts folder (and the features of the `<stats>/tasks/<id>/` index), writes `<stats>/resumo/<id>.json` and prints the link `http://127.0.0.1:8765/?view=geral&empresa=<id>`. The page shows the indicators (completed and in-progress tasks, runs, active and waiting time, tokens, estimated LLM cost, JEV), the charts (tokens and time per task, time per stage with average, tasks per project, weekly evolution) and the task table with filters by project, status, period and search, applied by the **Filter** (Filtrar) button (or Enter); **clicking a task filters the whole page to it** (stages, vN runs with the `statistics_vN.md` of each one, agents and models) and takes the filter to the URL (`&task=<Projeto>/<ID_Task>`), which can be shared. The **Filter** button also rebuilds the summary from the `statistics.json` files; to reconsolidate the features by rereading the transcripts, `stats.py summary --company <id> --recompute`.

**Running now** (Em execução agora; first block of the page, collapsible): one card per run of the company that is working or waiting for the user, with activity in the last 2 hours - current stage, %, stage bar, tasks x/y, tokens, active time and agents **of the run**, and "⚠ waiting for you" (aguardando você) when that is the case; clicking opens its dashboard. It comes from the **live** state of the dashboard (the same as `?sid=`), not from the summary: the summary's "in progress" includes features abandoned without Delivery (`Entrega`), and the block does not. It updates by itself (it does not depend on **Filter**) and follows only the project and search filters. The systems of a multi-system run each appear with their own card (marked "multi-system"); the orchestration does not become a card. It is the same card as the general dashboard of the multi-system mode.

**Graphs** (Grafos; a card right below the Summary, collapsible; it respects every filter except the task one: the selected task is highlighted and the others are dimmed, to give context):

- **Projects and tasks** (Projetos e tarefas) - radial tree workspace → projects → tasks. Node size by the metric chosen in "Size by" (tokens, active time or runs; square-root scale), task color by status, thickness of the project → task line by active time and an orange ring with the share of the time spent waiting for the user. It shows the N largest tasks by the metric ("Show", default 30); the rest of each project becomes a "+X tasks" node that opens the project when clicked. Clicking a project applies the Projeto filter; clicking a task, the task filter (as in the bars). With a task selected, the notice "Filtering by task…" stays at the top of the card (even when collapsed), and the **See all tasks** button clears all the filters, like "Clear filters".
- **Stage flow** (Fluxo de etapas) - the seven stages from left to right, size by the summed active time, label with the total and the average per task (the same calculation as the "Time per stage" card). The arrows are the observed transitions, with thickness by the number of tasks (a task counts once per transition, even across several runs). A skipped stage is a dashed curve; **going back to an earlier stage is a red curve (rework)**; the red loop on the Execute counts the tasks with rework commits after the Verifier/Validation (`execute.rework_commits`), which the path does not show because the Verifier is part of the Execute. The sequence comes from `sessions[].path` of the aggregate (`runs[].path` in the summary): the stages in the order of the timeline segments, with the Verifier inside the Execute and without consecutive repetition. Features consolidated before version 1.7 do not have the field: the graph draws the linear path of the stages with time, without going back, and says how many they are; `stats.py summary --company <id> --recompute` recovers the ones that still have `sessions/<sid>.events.jsonl`.
- **Code read** (Código lido) - radial tree workspace → folders (the last 2 levels of the path) → code files most read by the tasks (`leitura.top_files`). Size by the tokens read (estimated), line thickness by the number of reads; green = read once, orange = reread (more than one read or more than one agent). The note below the graph adds up the code navigation, the rereads, the code graph queries and the git diffs. With a task selected, it shows only the code read by that task. "Show" cuts at the N files with the most tokens.

All three have zoom (buttons, Ctrl + wheel or pinch), drag to move, **Center**, tooltip on hover and on keyboard focus, highlighting of the direct neighbors and **View as table**, with the same numbers. The data → nodes/edges transformation is pure JavaScript in `stats_dashboard.html` itself (`<script id="jarvis-graph-model">`, `JarvisGraph`), tested in Node by `tests/test_stats.py › GraphModelTest`; there is no graph library (the page runs offline and on `file://`).

## Code reading

How much of the context was spent **navigating the code**, per run and in the feature's aggregate (field `leitura` of `statistics.json`, section "Code reading" of `statistics.md` - "Leitura de código" in the Portuguese document and in the dashboard). It is the baseline and the proof of gain of the code graph.

| Field | What it counts |
| ----- | ----------- |
| `navigation` | sum of `code_read` (the Read tool on a code file), `shell` (cat, sed, grep, head, tail, ls... pointed at code), `search` (Grep/Glob) and `graph` - the total cost of finding and reading code |
| `rereads` | reads of a code file that had already been read before in the same flow, by any agent |
| `graph` | queries to `code_graph.py`; **it is already inside `navigation`**: the graph's output also enters the context, and it only pays off when the total drops |
| `graph_usage` | the same graph queries split `by_command` (the `code_graph.py` subcommand - `structure`, `outline`, `search`...; `?` when it cannot be read, e.g. a cache from before the field), `by_agent` (`main` = orchestrator, or the subagent type) and `by_stage`; each row `calls` and `tokens`. Tells whether the agents query the graph or only the automatic calls of the Constitution do |
| `diff` | `git diff`, `git show`, `git log` |
| `top_files` | the 12 most-read code files: reads, distinct agents and tokens |

Each item carries `calls` and `tokens`. The tokens are **estimated** from the size of the tool result (characters ÷ 3.6) and count the content's input once - the real cost is higher, because whatever enters stays in the context of the following turns. They come from the transcript of the session and of the subagents; a run prior to 1.10 stays without the field until `stats.py summary --company <id> --recompute` (only the ones that still have a transcript). How to compare: `navigation.tokens` and `rereads` of similar features, before and after; `graph.calls` at zero in a new feature indicates that the graph was not used. First measurement (repetition of a Medium feature, 1.10.1): navigation rose from 23.9k to 45.4k tokens on the same codebase, 16.5k of them output of the graph itself, and the subagents hardly queried it - which is why the output of `code_graph.py` was trimmed in 1.10.2 and its cost started to count here.

## Files

**`<stats>` is a single directory**, indexed by Claude Code session: `JARVIS_STATS_DIR` in the environment, otherwise `stats.dir` at the root of the configuration file (`python setups/setup.py --stats-dir <dir>` writes it), otherwise `<JARVIS_ARTIFACTS_DIR>/.stats`. It does not depend on company or project: sessions of any company write side by side, each in its own file.

| File | Owner | What it stores |
| ------- | ---- | ------------ |
| `<stats>/sessions/<sid>.events.jsonl` | machine | **One file per session, with all of its events** (before and after the ID_Task; switching feature is a `bind` event): session, prompt, stop, gate, commit, subagent, mark, scope, JEV. Each event carries `tk` (`<Projeto>/<ID_Task>`) of the feature in effect when it was recorded |
| `<stats>/sessions/<sid>.json` | machine | Session state: run in effect (`ex`, `inv`), project, current feature (`tk`) and its N (`n`), transcript; in multi-system mode, `raias` (the lanes of the run) and an empty `tk` |
| `<stats>/sessions/<sid>.orquestracao.<k>.statistics.json` | machine | Multi-system mode: the flow of the orchestration of run k (general dashboard), with the `multi` block (role, general dashboard, lanes and the summary of each one). The lanes have the same block, with `role: "sistema"` |
| `<stats>/sessions/<sid>.<Projeto>.<ID_Task>.v<N>.statistics.json` | machine | **Flow = run N of the skill on the feature** - it is what the dashboard shows (see [What `statistics.json` stores](#what-statisticsjson-stores)); `<sid>.statistics.json` is the provisional flow of the run that still has no ID_Task; `<sid>.<Projeto>.<ID_Task>.statistics.json` (without `v<N>`) are the flows from before runs existed |
| `<artefatos>/Plan/<ID_Task>/executions.json` | machine | Record of the feature's runs: N, `ex`, session, start - the source of the N of the statistics and of the documents |
| `<artefatos>/Resume/<ID_Task>/statistics_vN.md` / `.json` | machine | The statistics of run N, readable, next to the aggregate (do not edit by hand) |
| `<stats>/tasks/<Empresa>/<Projeto>/<ID_Task>.json` | machine | Index: runs (and, in the legacy format, sessions) that went through the feature (+ `project_dir`) - the basis of the aggregate and of the resumption |
| `<stats>/resumo/<empresa>.json` | machine | General summary of the company: one row per feature (status, times, tokens, cost, runs, stages, agents, JEV), generated only by `stats.py summary` or by the Filter button - the **Overall summary** (Resumo geral) page of the dashboard |
| `<stats>/router/router.jsonl` | machine | JEV decisions in the `/jarvis` router (outside any feature) - the **LLM / JEV Router** (Roteador LLM / JEV) page of the dashboard |
| `<stats>/cache/`, `history.json`, `dashboard.json`, `dashboard.log`, `errors.log`, `jev-cache/` | machine | Incremental reading of the transcripts; completed features (the basis of the forecast); PID/port/URL and log of the dashboard; errors swallowed by the hook and by the dashboard - the first place to look when something does not show up; JEV cache |
| `<artefatos>/Resume/[ID_Task]/statistics.json` | machine | Aggregate of all the sessions of the feature (same schema, `aggregate: true`, `sessions[]` table) |
| `<artefatos>/Resume/[ID_Task]/statistics.md` | machine | The aggregate for human reading, regenerated at every consolidation - it is what stays next to the delivery |

None of them is edited by hand or goes into a commit. Only numbers, stage names, model and agent names and the commands of this skill's scripts are recorded - never transcript content, prompts or code. The only exceptions are the **initial prompt**, the text the user typed when calling the skill (recorded once per run, with tokens, keys and passwords masked and at most 4,000 characters), the **Final prompt** (Prompt Final, the skill's summary), a short text written by the skill itself with `stats.py prompt`, and the **short labels** (`header`, up to 24 characters) of the questions the skill asks through `AskUserQuestion` - never the text of the question nor the answer.

**Language of `statistics.md`.** `statistics.md` and `statistics_vN.md` follow the language of the artifacts: the company's `language` from the configuration file, then the `language` at its root, English when none is set (`--language` - or its Portuguese alias `--idioma` - in a command of the skill, when the user asked for another language, wins). A language that starts with `pt` gives the Portuguese document; any other one (en, es, ...) gives the English document - headings, labels, table columns, statuses, sentences and the front matter keys. The language is resolved at the first consolidation and stored in the `language` field of `statistics.json`, so the later renderings (the feature's aggregate, `stats.py render`, `stats.py summary --recompute`) keep it, and `stats.py render --language <lang>` prints it in another one; statistics written before the field existed take the company's language. Only the Markdown changes: the texts inside `statistics.json` (statuses, labels, scope, bases of the forecast) are always English, and the dashboard (which has its own language selector) translates them. JSON written before the values became English carries them in Portuguese: `stats.py` converts them to English when it loads a stored statistics JSON (`LEGACY_VALUES` / `english_values()` - executions, aggregates, lanes, history, the general summary, and the dashboard server's `/api/geral`), so old features show the same in both languages, and the comparisons accept both spellings.

English document (the default), with the Portuguese name of each part:

```markdown
---
task: NN-1234
project: my-service                 # pt: projeto
updated_at: 2026-09-21T12:11:40     # pt: atualizado_em
status: completed                   # pt: concluída | em andamento (in progress)
sessions: 1                         # pt: sessoes
jarvis: <version>
---

# Statistics - NN-1234

**Status:** completed (completed) · **Current stage:** - · **Scope:** Medium (declared) · **Progress:** 100% of the process (completed)

**Active time:** 47m10s · **Waiting for the user:** 11m10s (between stages: 10m40s) · **Start:** 2026-09-21T11:13:20

**Tokens:** 41.6k - input 110 · output 4.1k · cache read 33k · cache written 4.4k (22 responses)
**End:** 2026-09-21T12:11:40 (completed) · **Model:** claude-... · **Agents:** verifier ×2, phase-batch-worker ×1

## Stages

| Stage | Status | Start | End | Active | Waiting | Tokens (input / output / cache) | Remaining forecast |
| ----- | ------ | ----- | --- | ------ | ------- | ------------------------------- | ------------------ |
| Specify | ✅ completed | 11:20 | 11:30 | 9m30s | 30s | 20 / 1.2k / 4.8k | - |
| Plan | ⏭ skipped | - | - | - | - | - | - |

## Execute
## Subagents
## Custom agents            (only when the company's custom agent ran)
## Guardrails               (only when the check of the company's guardrails ran)
## Gates
## Initial prompt
## Final prompt (summary by the skill)
## Artifacts
## JEV (TypeSafe)
## Code reading
## RTK
## Runs
```

| English | Portuguese (`pt*`) |
| ------- | ------------------ |
| `# Statistics - <ID_Task>` (`· run vN` in `statistics_vN.md`) | `# Estatísticas - <ID_Task>` (`· execução vN`) |
| `## Stages` / `## Subagents` / `## Initial prompt` / `## Final prompt (summary by the skill)` | `## Etapas` / `## Subagentes` / `## Prompt inicial` / `## Prompt Final (resumo da skill)` |
| `## Custom agents` | `## Agentes personalizados` |
| `## Guardrails` | `## Guardrails` |
| `## Artifacts` / `## Code reading` / `## Runs` | `## Artefatos` / `## Leitura de código` / `## Execuções` |
| `## Execute` / `## Gates` / `## JEV (TypeSafe)` / `## RTK` | the same |
| Stage status: `✅ completed`, `▶ in progress`, `⏭ skipped`, `✅ inside Execute`, `· pending` | `✅ concluída`, `▶ em andamento`, `⏭ pulada`, `✅ dentro do Execute`, `· pendente` |
| Scope: `Small`, `Medium`, `Large`, `Complex` (`declared` / `inferred from tasks.md`), `not set` | `Pequeno`, `Médio`, `Grande`, `Complexo` (`informado` / `inferido pelo tasks.md`), `não informado` |
| Profile: `Full`, `Compact` (the `profile` field: `full` / `quick` - `stats.py start --profile quick` or `stats.py profile quick`; a compact run of `/jarvis quick` has only Specify, Tasks, Execute and Validation; Constitution, Plan, Verifier and Entrega show `N/A` and the run finishes when the Validation ends) | `Completo`, `Compacto` |
| `n/a` | `n/d` |

The stage names (Constitution, Specify, Plan, Tasks, Execute, Validation, Resume), the script names and the file names are the same in both. The complete list of pairs is the `MD_PT` dictionary of `stats.py` (English is the source text; the Portuguese document is byte-identical to the one written before the two languages existed).

**Why JSON.** The dashboard needs a structured state, updated at every consolidation and read over SSE: `statistics.json` is the single source; `statistics.md` is a derived rendering for human reading (and to stay next to the delivery); `events.jsonl` is the raw, append-only log, from which everything is recalculated. Nothing is written as loose text.

### What `statistics.json` stores

| Field | Content | Where it comes from |
| ----- | -------- | ----------- |
| `language` | Language in which `statistics.md` / `statistics_vN.md` are written (see **Language of `statistics.md`** above). The texts of the other fields do not change with it | `--language` (alias `--idioma`) of a skill command, else the company's `language` (configuration file), else English |
| `totals.started` / `totals.ended` / `totals.ended_reason` | Start time (first signal of the session) and end time: `completed` (gate of the Resume) or `idle` - the instant the session became idle, updated at every new pause; empty while it works | hooks / transcript |
| `totals.tokens.input` / `.output` / `.cache_read` / `.cache_write` / `.cache_write_1h` | Input and output token indicators (and cache; `cache_write_1h` is the part of the cache written with a 1 h TTL) | `message.usage` of the transcript (`cache_creation.ephemeral_1h_input_tokens`) |
| `totals.cost` | Estimated LLM cost in US$: `input_usd`, `output_usd`, `cache_read_usd`, `cache_write_usd`, `total_usd`, tokens with and without a price and `unknown_models` (models outside the table, not added up) | tokens × price table (see [Estimated cost](#estimated-llm-cost)) |
| `pricing` | Origin and date of the price table, override file, basis of the written cache and the price key used per model | `stats.py › LLM_PRICES` + `.stats/llm-prices.json` |
| `model` / `models[]` | Main LLM model and all the models used, with tokens, who used them (main, subagents) and `cost` (the same breakdown as `totals.cost`; `null` without a price) | `message.model` of the transcript |
| `agents_used[]` | Agents used: name, runs, tokens and stages | SubagentStart/Stop + transcripts of the subagents |
| `stages[]` | One item per stage of the flow (seven): `name`, `status` (`pending`/`running`/`done`/`skipped`/`inline`), `status_label` (Queued / Running / Completed / Skipped - Na fila / Em execução / Finalizado / Pulada on the Portuguese dashboard), `start`, `end`, `active_s`, `waiting_s`, `tokens` (amount spent) and `cost_usd` (estimated cost of the stage). The Execute item includes the Verifier and carries the step separately in `verifier` (status, start, end, time, tokens, cost, segments) | gates, commits, subagents, transcript |
| `prompt` | `initial` = what the user typed when calling the skill (`text`, secrets masked, and `recorded`); `summary`, `files` and `recorded` = the Prompt Final (the skill's summary and the files/context considered) | `initial`: `user_prompt` event, recorded when the run opens; the rest: `stats.py prompt`, written by the skill |
| `artifacts[]` | Artifacts of the feature that exist on disk: `name`, `group` (Constitution, Plan, Resume, Memory), `file` (relative path, it is the dashboard's link), `path`, `updated` | scan of `<artefatos>/<Projeto>` at every consolidation |
| `company` / `project_dir` | Company (id from the configuration file) and directory of the task's artifacts | `--company` of the scripts / configuration file |
| `sid` / `task_key` / `aggregate` | Session of this file and key of the feature (`<Projeto>/<ID_Task>`); `aggregate: true` in the `statistics.json` of the task's folder (aggregate of the sessions) | hooks |
| `superseded_by` | Flow that the session left behind: the feature it moved on to (`<Projeto>/<ID_Task>`), or `null` while it is in it; the time and the model responses of the flow stop at the instant of the switch | `bind` |
| `steps` | The eight internal steps (Verifier separate) before they become the seven stages - the basis of the aggregate and of the resumption | gates |
| `stages[].inherited` | `true` when the stage was completed by another session of this feature before this one started (resumption): status `done`, zero time and tokens in this session | other sessions |
| `sessions[]` | In a session: the session itself. In the aggregate: one row per session (start, last activity, state, active, tokens, cost, model, stages completed in it, JEV decisions) | aggregate |
| `tokens_available` / `hooks_seen` | Whether the transcript was read (tokens) and whether **any** event came from the hooks (`tool`, `prompt`, `stop`, `gate`, `commit`, `skill`, subagent). `hooks_seen: false` with `prompt`/`jev` present = this skill's hooks did not arrive (harness without hooks, or the hook command failing) - the dashboard and `statistics.md` say so in place of "transcript unavailable" | hooks |
| `jev` | Decisions assisted by JEV (TypeSafe): `events`, `api_calls`, `cached`, input tokens, `cost_usd`, average latency, `actions` (seguidas/dicas/adiadas/sombra - followed/hints/deferred/shadow), LLM×JEV agreement in shadow mode (`compared`/`agreed`), versioned models and `by_decision[]` | `jev` events recorded by `jev.py` and `jev_decide.py` ([jev.md](jev.md)) |
| `rtk` | RTK savings in this run: `state` (`ativo`, `desabilitado`, `ausente`, `sem_leitura`), `commands`, `input_tokens` (what the commands would have returned), `output_tokens` (what they returned), `saved_tokens`, `savings_pct`, `cost_avoided_usd` (estimate), `oversized_excluded` (large outputs `rtk gain` leaves out of the count) and `final` (`true` when the run has already closed). In the feature's aggregate, the sum of the runs | two readings of `rtk gain -p -f json` ([RTK](#rtk)) |
| `jarvis_version` | Version of Jarvis IA that ran the run (in the aggregate, that of the most recent run; `jarvis_versions[]` lists all of them) | `VERSION` read by `jarvis_version.py` in `stats.py start` |
| `progress` | Percentage of the whole process already done (`pct`, 0-99 in progress, 100 completed), the basis of the weights (`basis`: history or initial estimate) and, per stage, weight in seconds, fraction done and status. Each stage weighs its forecast time; a completed one counts in full; an in-progress one, the fraction of the forecast already spent (Execute: completed tasks), capped at 95%; a skipped stage (or a Plan not started in a Small/Medium scope) stays out. It is what the label at the top of the dashboard shows ("working - 60% complete") | same estimates as the forecast |
| `custom_agents[]` | Runs of the company's custom agents (only Execute, Validation and Entrega; the key exists only when one ran): `stage` (`execute`/`validation`/`resume`), `name`, `path`, `result` (`PASS`/`WARN`/`FAIL`/`MISSING`; `null` while it runs or without the end event), `status`, `mode` (`subagent` / `inline` - the orchestrator ran it without subagents), `start`/`end`/`duration_s`, `tokens` (subagent only), `report`, `agent_id`. The `[custom]` subagent also appears in `subagents[]` (with `custom` = name) and in `agents_used[]` as `custom:<name>`; it never moves the timeline - its stage is the declared one. In the aggregate, the runs of all the sessions | `stats.py custom-agent` (start/end) + the subagent described as `[custom] <Stage> - <name>` ([delegation.md › Custom agents of the company](delegation.md#custom-agents-of-the-company)) |
| `guardrails[]` | Runs of the check of the company's guardrails (any stage but the Verifier; the key exists only when one ran): the same fields of `custom_agents[]`, with `stage` among `constitution`/`specify`/`plan`/`tasks`/`execute`/`validation`/`resume`. The subagent of a check carries `guardrail: <name>` in `subagents[]` and `guardrail:<name>` in `agents_used[]` | `stats.py custom-agent` (start/end) + the subagent described as `[custom] <Stage> - <name>` ([delegation.md › Custom agents of the company](delegation.md#custom-agents-of-the-company)) |
| `execute.tasks[].attempts[]` / `.hash` | The cycle of each task as the gates told it, one item per attempt: `red`, `gate`, `check`, `commit`, each `{status: done/running/failed, note}` (the note of `gate` is its level; of `commit`, the short hash git printed), `failed` when the attempt ended on a failed gate or commit check and `tokens` (what the owner of the attempt - the main thread or the subagent - spent from the end of its previous attempt or task to the end of this one). A failed attempt is followed by a new one that keeps the steps already done. `hash` is the commit of the task: the `**Hash**` written in `tasks.md`, else the one git printed. Tasks no gate told about have no `attempts` | `run_gate.py --level` / `check_commit.py --task T[N]` / `git commit` events (`task_steps`) |
| `execute.rework_tokens` | Tokens spent in attempts that ended on a failure (the sum of `tokens` of the `failed` attempts). Only the task cycle counts: the fix rounds of the Validation are not in it. Absent while no gate named a task or without the transcript | `apply_task_steps` |
| `events[]` | What happened in the flow, most recent first (at most 40): `kind` among `stage_start`, `stage_end`, `gate` (`task`, `level`, `ok`), `red`, `check`, `validator` (`script`, `checkpoint`, `ok`), `commit` (`task`, `hash`, `ok`), `ask` (`headers`), `permission` (`tool`), `sub_start`, `sub_stop` (`name`); `ts`, `at` and `status` (`failed`, or `waiting` on the question or permission the flow is stopped at). Names, levels and results only - never the content of a command, of a question or of a file | signals of the session (`flow_activity`) |
| `warnings[]` | Artifacts that are ahead of their gate (the key exists only when there is one): `stage` (the stage not closed), `artifact` (the file of a later stage that already exists, e.g. `tasks.md`) and `gate` (the command that closes the stage). Only a notice: a stage is never closed by it | artifacts on disk × stages closed (`stage_warnings`) |
| `self_reports` | Number of events the gates recorded by themselves (the key exists only in a session without hooks - see [Harness without hooks](#harness-without-hooks)) | `gate_signal.py` |
| `forecast`, `execute`, `subagents[]`, `gates[]`, `sessions[]`, `live` | Forecast, Execute progress, subagents, gates, sessions and live state | as before |

**Initial prompt and Prompt Final.** The dashboard shows the two side by side.
- **Initial prompt** (Prompt inicial) - what the user typed when calling the skill. It is recorded by itself when the run opens (`user_prompt` event): by the `UserPromptSubmit` hook when the prompt starts with `/jarvis-dev`; otherwise (Skill tool, routing through `/jarvis`, `stats.py start`) it is the last message typed in the session's transcript - the skill's hooks only apply after it loads, so the 1st invocation never goes through the hook. Internal messages are left out (skill content, `<system-reminder>`, IDE selection, task notifications, tool results); images become `[N image(s) attached]`. Before recording, `stats.py › redact_secrets` masks `Bearer`/`Basic`, Atlassian tokens (`ATATT…`), `sk-…`, GitHub, Slack, AWS, JWT, private keys, `senha=`/`password:`/`token=`/`api_key=` and `usuário:senha@` in URLs (as `[hidden]`), and the text is cut at 4,000 characters. The masking is by text pattern: a secret without a recognizable format gets through - do not paste secrets into the prompt.
- **Final prompt** (Prompt Final) - right after choosing the company and understanding the request (before the Constitution), the skill records a 2-4 sentence summary of what was asked and of the context considered (card, files, constraints): `stats.py prompt --company <id> --text "<resumo>" --files <a,b>`. It is text written by the skill: no code, no secrets, no literal excerpts.

**Before the ID_Task.** Without a Jira card, the ID is only born in the Specify. Until then the flow is provisional (the dashboard shows "session ... (no ID_Task)"). The association is automatic on the first command that reveals the ID - `jarvis_paths.py --task <ID>`, `validate_constitution.py --jira <CHAVE>` or a validator with the ID as its target - and records a `bind` event in the session's file (nothing is moved): the earlier events come to belong to that first feature, because the Constitution happens before the ID exists. `stats.py bind <ID_Task>` forces the association.

**More than one session - even at the same time.** Each Claude Code session writes to its own `<stats>/sessions/<sid>.events.jsonl` and has its own timeline, tokens, forecast and page in the dashboard; two or more sessions can work simultaneously on the same ID_Task without mixing (no lock between them). The feature is the aggregate: `statistics.json`/`statistics.md` in the task's folder add up time, tokens, cost, gates, agents and JEV of all of them, each stage stays at the most advanced status among the sessions and the forecast is recalculated over the aggregated stages. A session that resumes the feature inherits the stages that another session had already completed before it started (`inherited: true`: they appear as completed "in another session", with no time in this one). The interval between sessions counts neither as active nor as waiting.

**More than one feature in the same session** (e.g. a request that touches two repositories): the session follows **one feature at a time** - the switch is just a `bind` event in the same file (automatic when a script reveals another ID, or `stats.py bind <ID_Task> --company <id> --root <repositório>`). Each session × feature pair is a flow of its own in the dashboard; time and model responses are attributed by the instant of the switch (`superseded_by` marks the flow the session left). The skill runs one flow per repository, in sequence - except in multi-system mode, below.

### Several systems in parallel (multi-system mode)

When the user asks to execute several repositories **in parallel** ([multi-system.md](multi-system.md)), the skill runs `stats.py lanes --company <id> --task <ID_Task> --roots "<repo-1>,<repo-2>"` right at the beginning. From then on, **in the same run**:

- **One lane per system** = an ordinary flow (`<Projeto>/<ID_Task>#vN`, `Resume/<ID_Task>/statistics_vN.md`, feature aggregate, general summary), with its own dashboard at `?flow=<Projeto>/<ID_Task>%23vN`. The N comes from the `Plan/<ID_Task>/executions.json` of **that** system (the same `_vN` as its documents).
- **The orchestration** = the main thread and the subagents common to all the systems: `<stats>/sessions/<sid>.orquestracao.<k>.statistics.json`, key `orquestracao/<sid>#<k>`. It is the **general dashboard**: `?sid=<sessão>` opens on it, with one card per system (stage, %, tasks x/y, tokens, active time, agents, waiting alert) and the link to the dashboard of each one. The label at the top ("working - N% complete") is the **simple average of the systems' %** (each one weighs the same; `progress.systems`/`systems_done`) and becomes "finished" only with the Delivery (`Entrega`) of all of them - the orchestration has no stages of its own, so the % of its stages would mean nothing. It has no stages, tasks or Execute of its own; its tokens do not go into any feature - in the company's general summary it appears separately, in the **Multi-system orchestration** table (`orquestracoes` in `<stats>/resumo/<id>.json`), and goes into the token indicator ("tasks X + multi-system orchestration Y").
- **The session does not switch feature:** no automatic `bind`, `stats.py bind` warns and exits, and the session state stays without `tk` (`raias` stores the lanes of the run). A new invocation of the skill closes the lanes (final RTK reading of each repository) and goes back to the usual flow.

**How each thing finds its lane** (by content, never by time):

| What | Lane |
| ----- | ---- |
| Gate or commit of the main thread | The `--root`, the `--project`, the `git -C` or the last `cd` of the command (recorded by the hook in the event's `lane` field; in a reprocessed session, the command comes from the transcript through the `tool_use_id`). With none of them: orchestration |
| Subagent (and its tokens, gates, commits and code reads) | The `[<Projeto>]` prefix of the description (`[comum]` = orchestration); `jira-history` = orchestration; otherwise the directories it used (`cd`, `--root`, `git -C`, files read and written, folders searched) - more than 60% in one system and at most 2 systems touched; 3 or more = orchestration; without a directory, the project name in the description. It is stored in `subagents[].lane_by` |
| Stage of a subagent with no known type (fork) | The description: Constitution, Specify, Plan, Tasks, Execute/lote/correção, Verifier, Validation/code review, Entrega/PR/testes QA |
| Initial prompt, Prompt Final, prompt, end of turn, question, permission | All the lanes and the orchestration (the user answers for all the systems) |
| Response of the main thread (tokens), tool heartbeat, JEV without `--root` | Orchestration |
| `stats.py scope`/`mark`/`prompt` | The `--root` (or `--project`) of the command; without it, orchestration |
| RTK reading | One per repository (start at `stats.py lanes`, end at the system's Delivery (`Entrega`) or at the next run) |
| Stages inherited from previous runs of the feature | Only the ones the lane **does not redo**: any signal of its own for a stage (gate, subagent or commit) in this run cancels the inheritance of that stage and of the following ones. Outside multi-system mode the criterion is stricter (only a gate that closes the stage again - see [Runs](#runs)), so as not to get in the way of the resumption |

The **tokens** of each response go to a single flow: orchestration + lanes = session total. The **active time** of each lane is its own clock and runs in parallel with the others: the sum of the lanes exceeds the session time.

**Waiting in the orchestration.** The main thread often ends the turn only to wait for subagents and background commands that count in the systems. That is why each lane records in `busy` the periods in which it was occupied, that is, the interval of each of its subagents (up to now, if it is still running) and the background commands. The orchestration reads that field from the statistics.json of each lane, which is consolidated before it, and does not count those periods as "Waiting for the user". For the same reason, it does not show the stalled-flow alert while any unfinished system has a subagent or background command running (`multi.lanes[].subagents_running`/`background_running`, from a lane summary less than 20 min old). A question from the skill and a pending permission still raise the alert.

**Tasks with workers in parallel.** The `check_commit --task T[N]` → `git commit` pair that marks the task as finished is matched **within the same owner** (main thread or a subagent), in any mode: two interleaved workers no longer cross tasks. With one system at a time, without interleaving, the result is the same as before - the `FluxoUnicoInalteradoTest` test compares the complete scenario with the output recorded by 1.12.

**Right folder.** The manual commands (`prompt`, `scope`, `bind`, `mark`, `render`) and the hooks follow `--company <id>` and `--root <repositório>` to know the project and the folder of the feature's artifacts (where the `statistics.*` aggregate is written and `tasks.md` is read) - the same calculation as the validators. Without them, the project comes from the session's cwd: in a parent folder with several repositories, the name comes out wrong. The hooks also read the `--root` of the gates (even after a `cd <repo> &&`).

---

## How each number is obtained

### Stages

The stages are the **seven of the flow**: Constitution, Specify, Plan, Tasks, Execute, Validation and Resume - the data of the dashboard and of `statistics.json` is grouped into them. The Verifier is the closing step of the Execute: internally it is measured separately (for the forecast and the history), but it appears **inside the Execute** (`stages[execute].verifier`, and in the stage details in the dashboard), with time and tokens added to the Execute. What delimits the stages are the gates themselves, seen by the hook when Bash (or PowerShell) **executes** the script - the program of a segment of the command is `python`/`python3`/`py`/`uv run python` (or the script itself) and the first argument is the script; or `git commit`. **Mentioning the name is not a signal:** `grep`/`sed`/`cat` on `run_gate.py`, `printf`/`echo` with the text and a heredoc body do not change the stage (`run_gate.py --dry-run` does not either):

| Signal | Effect |
| ----- | ------ |
| `validate_constitution.py --plan`, `validate_jira.py`, `jira-history` subagent | Constitution in progress |
| `validate_constitution.py` without `--plan`, successful | End of the Constitution |
| `validate_spec.py` / `--checkpoint` successful | Specify in progress / end of the Specify |
| `validate_plan.py` / `--checkpoint` successful | Plan in progress / end of the Plan |
| `validate_tasks.py` / `--checkpoint` successful | Tasks in progress / end of the Tasks |
| `git commit` (without `--amend`), `run_gate.py`, `check_commit.py`, subagents `phase-batch-worker`, `code-reviewer-precommit` and `code-reviewer` | Execute in progress; each successful commit is a completed task (before the Tasks is approved, see **Tasks is mandatory**) |
| `verifier` subagent | Verifier in progress |
| Read of `references/validate.md` (or `validate-template.md`) by the main thread, seen in the transcript | Verifier in progress - the inline Verifier, in degraded mode, without a subagent. Weak signal: before the Tasks is approved it does not count, and inside the Validation (Verifier again after corrections) it does not change the stage |
| `validate_state.py <feature>` successful | End of the Verifier (without a subagent and without the read of the checklist, the Verifier appears as "inside Execute") |
| Subagents `business-validator` and `feature-code-reviewer` · `validate_validation.py <feature>` / successful (without `--no-chain`) | Validation in progress / end of the Validation. Correction commits, gates and the Verifier that runs again inside it count in the Validation (the commit adds to the Execute's rework) |
| `validate_resume.py <feature> [--docs ...]` / successful | Delivery (`Entrega`, Resume) in progress / end of the Delivery and of the feature (including with `--docs none`, the Delivery closed without documents) |
| `stats.py mark <etapa>` | Explicit start of the stage (harness without hooks, or manual correction) |
| `PreToolUse` on `AskUserQuestion` · `PermissionRequest` · `PostToolUse` on `AskUserQuestion` | Start of the wait for the user (question from the skill / pending permission) · end of the wait (question answered) - they do not change the stage |

Success and failure come from the event: `PostToolUse` = the command exited with 0; `PostToolUseFailure` = it exited with another code (`error: "Exit code N"`). Failures go into the gates table as rework.

- **Verdict of `run_gate.py`.** The last line of the script carries `result=PASS|FAIL`, and that is what counts for `run_gate` when it appears in the output: with the output piped (`run_gate.py ... | tail -4`), the shell's exit code is that of `tail` and a failure would pass as a success. Output without the line (old version of the script) = the exit code counts.
- **Gate in the background** (`run_in_background`, or sent to the background by the user). The hook only sees the launch: the gate signals the stage, but stays without a result until the end notice (`<task-notification>` in the transcript, with the same id as the task). Then what counts is the `result=` read from the task's output file, or, without it, the status and the exit code of the notice.

- **Between stages.** After an exit gate, the flow stays "waiting for confirmation to advance" until the next action of the user or of a tool. That time appears separately ("between stages") and does not inflate any stage.
- **Plan skipped.** The stage after the Specify starts as provisional and is corrected by the first real signal: `validate_tasks.py` before any `validate_plan.py` marks the Plan as skipped.
- **Tasks is mandatory.** The Tasks is never skipped, so the Execute only starts after `validate_tasks.py --checkpoint` (or after the Tasks was completed in a previous run). Before that, a **weak signal** of Execute, Verifier or Delivery is ignored: `run_gate.py`/`check_commit.py` without `--task T[N]` (baseline, inspection) and `validate_state.py`/`validate_resume.py` without the feature's ID. A **strong signal** opens the Execute even without the checkpoint, and then the Tasks appears as skipped, because that is what happened: a successful `git commit`, `--task T[N]`, an Execute subagent or `stats.py mark execute`. The rule also applies in the reconsolidation: false events recorded before this fix (e.g. `run_gate` without `--level`, coming from a `grep`) disappear from the timeline.
- **Verifier loop.** A commit after a Verifier with a failed `validate_state.py` opens a new segment of the Execute (rework) and a new Verifier after it; the dashboard shows `×2`.
- **Subagents.** The skill's hooks do not fire inside subagents. What the workers do (commits, gates) comes from the transcript of each subagent, in `<sessão>/subagents/agent-<id>.jsonl`, deduplicated by the `tool_use_id`.
- **End of the subagent.** The "completed" status comes from `"finished": true` in `<sessão>/subagents/agent-<id>.meta.json`. The other two signals stay only as reinforcement, because in practice they do not arrive: Claude Code no longer writes the final response (`stop_reason: end_turn`) to the subagent's transcript, which ends at the last `tool_result`, and the `SubagentStop` declared in the skill's frontmatter never produced a `sub_stop` in the events. Without any of the three, the subagent appears as "in progress" until the feature closes.

### Active and waiting time

- **Active**: from the first signal of work (prompt, tool, model response, subagent) until the `Stop` of the turn.
- **Waiting for the user**: from the `Stop` until the next `UserPromptSubmit`; **also** from a question of the skill (`PreToolUse` on `AskUserQuestion`) until the answer (`PostToolUse` of the same tool) and from a permission request (`PermissionRequest`) until the tool runs - in these two cases the turn does not end, so the `Stop` alone would not see the wait. `live.waiting_on` says which case it is (`stop`, `ask`, `permission`); of the question only the short labels (`header`) are kept, never the text.
- **Background command** (build, tests): from the launch to the end notice it is active time, even if the session ended the turn to wait. Servers and watchers (`npm run dev`, `dotnet watch`, `docker compose up`, `tail -f`...) do not count, because they do not end by themselves; a command without an end notice for more than 30 min also stops counting.
- More than 20 min without any signal while "active" = stalled session; more than 30 min waiting = pause. The excess counts in neither of the two.
- The time of each stage is the sum of the active/waiting intervals that fall inside it.

### Tokens

Sum of the `message.usage` of each model response in the session's transcript and in the subagents' transcripts - input, output, cache read and cache written. Claude Code writes the same response on several lines (one per content block), all with the same `usage`: each `message.id` counts once. Each response goes to the stage in which it was generated. Only the responses from the first event of the skill in the session onwards count.

The transcript format is not documented by Anthropic. If it changes or is not available (other harnesses), the tokens appear as `n/a` and the rest keeps working.

### Estimated LLM cost

The **Input tokens** and **Output tokens** cards, the models table, the details of each stage and `statistics.md` show an estimate in US$: tokens of each model × the price table published at <https://platform.claude.com/docs/en/about-claude/pricing> (embedded in `stats.py › LLM_PRICES`, with the date it was read in `pricing.as_of`). The calculation separates input, output, cache read and cache written; the written cache is charged at the 5 min price, except for the tokens that the transcript's `usage.cache_creation.ephemeral_1h_input_tokens` reports as 1 h cache (higher price). The model id is normalized (without date, provider prefix or version) and matches the longest key of the table: `claude-opus-4-1-20250805` → `claude-opus-4-1`.

- It is an **estimate**, not an invoice: discounts, Batch API, inference geography and fast mode are not included.
- A model outside the table is not added up and appears in `totals.cost.unknown_models` (the dashboard marks the total as partial). To add or update prices without touching the code, create `<JARVIS_ARTIFACTS_DIR>/.stats/llm-prices.json` with `{"claude-x": {"input": 5, "output": 25, "cache_write_5m": 6.25, "cache_write_1h": 10, "cache_read": 0.5}}` (US$ per million tokens; missing fields keep the embedded value).
- The JEV tokens and cost stay out of this calculation, in the `jev` block; the JEV card shows its share of the LLM cost.

### JEV (TypeSafe)

Each decision assisted by JEV ([jev.md](jev.md)) records a `jev` event in the feature's `events.jsonl`: decision, scope (company or router), versioned model that answered, summed API calls, input and output tokens, latency, cache, action taken (`act`, `hint`, `defer`, `shadow`), the per-item answers (`items`) and, in shadow mode or when the LLM recorded an override (`--llm-answer --why`), whether the LLM agreed (`agree`, `note`). When consolidating, the statistics also **reconcile the answer with the outcome**: the scope with the last `scope` event, the agents with the `Agent` lines of the approved `tasks.md`, "skip the Plan?" with the existence of `plan.md`, and, in the router, the dispatched agent with the first subagent started in the following 15 minutes - that is the LLM×JEV agreement of the dashboard, without shadow mode. The JEV tokens do **not** go into the LLM token indicators: they stay in the `jev` block, with the cost estimated at the published price (US$ 0.042 per million input tokens). The key is never recorded.

### RTK

With RTK active ([SKILL.md › RTK](../SKILL.md#rtk-token-savings)), `stats.py start` records the initial reading of `rtk gain -p -f json` (run in the repository's folder: `-p` filters the commands of that project, including subfolders) in an `rtk` event. When the run ends - new run, feature switch or Delivery completed - a second reading becomes the final `rtk` event. The run's savings are the difference between the two; while it is open, the dashboard reads the value live (60 s cache).

- `input_tokens` is what the commands would have returned without RTK; `output_tokens`, what they returned; `saved_tokens = input - output`.
- `cost_avoided_usd` is an **estimate**: tokens saved × input price of the flow's main model (each command output enters the context as input, once; rereads of the context are not counted).
- Two sessions at the same time **in the same repository** mix each other's savings (`rtk gain` does not separate by session). RTK retention (`history_days`) that deletes records in the middle of a run would give a negative difference: it becomes zero.
- `oversized_excluded`: outputs above the agent cap (~30k characters) that `rtk gain` leaves out of its totals (the agent would only read the first ~30k anyway). When it is above zero, the dashboard and `statistics.md` warn that the real savings are higher.
- RTK disabled, absent or without the initial reading (run prior to this version): `state` gives the reason and the dashboard shows the message in place of the numbers.

### Gates (`execute.gate_log`)

Read from `Plan/<ID_Task>/gate-log.jsonl`, which `run_gate.py` writes at every execution (it does not come from the hooks). It covers the whole feature, across all runs, and appears in the Execute block of the dashboard and of `statistics.md` as a `Gates: ...` line. `null` while there is no log.

| Field | What it is |
| ----- | ------- |
| `runs`, `time_s`, `failed` | Gates executed (without the sensor and the red runs), summed time and how many failed |
| `cached`, `cache_saved_s` | Gates that did not run because the same code had already passed (cache per tree) and the time this avoided - the duration of the original gate |
| `timeouts` | Gates interrupted at the level's time limit |
| `sensor_runs`, `sensor_time_s` | Executions of the Verifier's mutation sensor (`--level sensor`), separately: they are not gates |
| `red_runs`, `red_time_s`, `red_tasks`, `red_not_seen` | Red runs (`--level red`: the tests of a task seen failing before the implementation), their time, how many tasks have one whose tests failed and how many runs had the tests passing (a red that proved nothing). They are not gates, and their exit ≠ 0 is not a failure |
| `no_red` | Tasks whose gate ran with `--no-red`, each with the reason |
| `tasks[].tdd` (per task, in the Tasks section) | The red → green of the task: `state` (`red_green`, `red`, `red_not_seen`, `no_red`, `green_only`), `red_runs`, `red_kind`, `red_failed`, the `green` level and the `--no-red` `reason`. All the runs of the feature count; a task with `Tests: none` has no mark |
| `eol_fixed` | Changed files that had their line ending (LF/CRLF) normalized before a gate |
| `by_stage[]` | `stage`, `name`, `runs`, `time_s`, `failed` per stage that ran the gate: Execute, Verifier, Validation or "no stage" |

The stage comes from the `stage` field of the record (`--stage`; with `--task`, the default is `execute`; in the sensor, `verifier`). Records without the field: the ones that have a task count as Execute and the others stay in "no stage".

### Forecast

Remaining **active** time - the wait for the user is not predictable and stays out. Per stage not yet completed:

1. **History**: median of the active time of that stage in the completed features (`history.json`) of the same scope - of the same project when there are at least 2, otherwise of all of them.
2. **Execute**: with at least one task completed in this feature, active time of the Execute ÷ completed tasks × remaining tasks of `tasks.md`; before that, the per-task median of the history × total tasks.
3. **No history**: the initial estimate table of `stats.py` (`DEFAULT_MINUTES`), marked as "initial estimate".
4. Plan only goes into the forecast in a Large or Complex scope (in the smaller ones, the flow proposes skipping it).
5. A stage that has already gone past the forecast stays as "over the forecast" and counts 0 in the remainder.

The scope comes from `stats.py scope` (announcement of the sizing) or, without it, from the number of tasks in `tasks.md` (≤ 3 Small, ≤ 9 Medium, more than that Large). The command takes `Small`, `Medium`, `Large` or `Complex` (the Portuguese names `Pequeno`, `Médio`, `Grande` and `Complexo` are accepted too); `statistics.json` stores the English name, and the Portuguese `statistics.md` and dashboard show the Portuguese one.

---

## Dashboard

- It starts by itself on the first important event of the skill (activation, prompt, gate, commit, subagent - detached process; hooks of ordinary tools do not wake it) and `stats.py start` (the first action of every run) shows the address - the skill displays it in the **first message after it**, even before the company question, and the `ask-link` hook shows it along with every question asked with `AskUserQuestion`. One instance per machine, for all the projects, but **the page shows only the flow in question, and a flow is a session**: the URL comes with `?sid=<sessão>` and the dashboard follows that session (including when the ID_Task is born later or changes). Several sessions on the same ID_Task appear separately, each with its own numbers; the page lists the other sessions of the feature with links. `/?task=<Projeto>/<ID_Task>` opens the most recent session of that feature; without a parameter, the flow with the most recent activity. **Runs in parallel** (other sessions, projects or companies) do not need another port: each one gets its own URL with its own `sid` in the same dashboard, and the skill shows that URL to the user at the start of every run (`📊 Dashboard: <url>`). Only if port 8765 is taken by another program does the dashboard start on the next free one (up to 8784).
- **Subagents and background commands are not a wait for the user:** when the main thread ends the turn (`Stop`) only to wait for subagents that are still working (no end of turn in their transcript, with recent activity - model response or write to the file) or a background command still without an end notice (build, tests; not servers, up to 30 min), the state remains "working" (`live.subagents_running`, `live.background_running`), without an alert; the current stage shows how many are running. A question from the skill or a pending permission still raise the alert.
- **Two views:** *Live* (Ao vivo) - the summary, the Flow and the Tasks - and *Analysis* (Análise) - time and tokens per stage, Execute, JEV, RTK, code reading, the tables, the prompts and the artifacts. The choice is kept in the browser. The alerts stay above both.
- **Updated in place:** at every update only what changed on the page is touched (no full rewrite), so the hover, the focus, the scroll and the running animations survive; bars grow to their new value, percentages count up to it and nothing moves with `prefers-reduced-motion`. Before the first data the page shows a skeleton; when the connection drops, the label at the top says "reconnecting… · data from hh:mm" until it is back.
- **Summary:** the first card is the *Overall progress* (the percentage of `progress.pct` with a bar, the tasks done and "waiting for you" when the flow is stopped); *Tokens in failed attempts* shows `execute.rework_tokens` and its share of the total. The agents used are in the details of each stage and in the Subagents table.
- **Flow:** each stage shows its percentage and a bar (completed = 100%; in progress = the fraction of `progress.stages`), and the stage in progress is outlined when the flow waits for the user. While no stage has started none is highlighted and the current stage reads "Not started".
- **Tasks:** below the Flow, a board with the tasks of `tasks.md` (`execute.tasks[]`: id, title, phase, specification, Done when boxes) in three columns - *Queue*, *In progress* and *Done*, the last two wide enough for two cards side by side - with the status Completed (all the boxes checked, or a successful `git commit` after an approved `check_commit.py --task T[N]` - this is what shows the task as done during a batch, since the `phase-batch-worker` does not edit `tasks.md` and the boxes are only checked by the orchestrator at the end of the batch), Running (the one of the last `run_gate`/`check_commit --task`; without a gate, the first pending one while the Execute runs) or Queued. Tasks developed in parallel are in progress together: each owner (the main thread, each subagent) has the task of its last gate. A card moves to the next column with an animation and shows the steps of the cycle (Red → Gate → Check → Commit, from `attempts[]`), the attempt number after a failure with "↩ back to the implementation", the percentage (steps done of 4), the tokens of its attempts and, once committed, the short hash with a button that copies the whole hash. Clicking a card opens a popup with the phase, the steps of every attempt, the test-first line and the specification (Esc, the ✕ or a click outside closes it). The head of the block has the overall loading of the tasks (spinner while one runs, percentage of the steps done in all of them, bar; green at 100%; visible with the block collapsed), the **Events** button and Collapse. In jarvis-docs the cards are the documents of the run, without the steps.
- **Events:** the Events button opens a popup with `events[]`, most recent first - stages that started and ended, gates and their result, commit checks, commits (with the copy button of the hash), subagents, questions and permission requests; a failure is in the critical colour and what the flow waits for is marked.
- **Session without hooks:** with `hooks_seen: false` a notice at the top says that the page only sees what the gates tell, what is not seen and how to correct a stage; the percentage, the bars of the stages in progress and the forecast are hidden, since they depend on the times the hooks tell.
- **Artifact ahead of its gate:** each item of `warnings[]` is a notice at the top - "`tasks.md` exists, but the Specify stage was not closed by its gate" - with the command that closes the stage. It never changes a stage.
- **No money values:** the dashboard and `statistics.md` show only token amounts (`statistics.json` still carries the cost fields, not displayed). The top shows the project, not the company, and the remaining-forecast card no longer exists.
- **Flow stalled waiting for the user** (question from the skill via `AskUserQuestion`, pending permission, approval of the spec or of the tasks, confirmation to advance): the page shows an alert right below the top - "The flow is stopped: it needs an answer to the skill's question (Constitution)" / "your authorization for the tool Bash" / "your confirmation to advance to the next stage" / "a reply from you in the chat" - with the stage, since when it has been waiting and for how long, and the tab title gets "⚠ Waiting for you". The alert disappears by itself when the work restarts.
- It listens only on `127.0.0.1` (port 8765, or the next free one up to 8784) and refuses requests with a `Host` other than `127.0.0.1`/`localhost`.
- Every ~1.5 s it looks for changes in the events and in the transcripts and reconsolidates - which is why tokens and activity of a long worker appear even without any hook of the main agent.
- It shuts down by itself after 30 min without change; the next hook starts it again.
- The label at the top says "working - N% complete" (or "finished - 100% complete"), with the percentage of the whole process from the `progress` field; hover the mouse to see how it is calculated.
- It shows: start and end time (or "in progress"; when it becomes idle, the time of the pause), current stage, active and waiting time, forecast; the input and output token indicators with the estimate in US$ (input, cache read, cache written, output and total), the LLM model and a **JEV (TypeSafe)** summary card; the models table with the estimated cost per model and the total; the **JEV (TypeSafe) · assisted decisions** section, right after the Execute, with the JEV indicators (decisions, API calls and cache, charged input tokens and free output tokens, share of the LLM tokens, total and per-decision estimated cost at the published price, average latency, decisions followed by the skill, shadow mode and LLM×JEV agreement), the bar of where the decisions went (followed, hints, deferred, shadow), the bars of tokens per decision and the complete table per decision with total; the **flow** as a diagram (one box per stage with name and status - Queued, Running, Completed, Skipped; click a stage to see start, end, times, tokens spent and the chart of the agents of that stage, with duration and tokens); the Initial prompt (what the user typed) and the Final prompt (the skill's summary), side by side; the generated artifacts, with links (the dashboard serves the file at `/artifact?key=<tarefa>&file=<caminho>`, only `.md`/`.json`/`.jsonl`/`.txt` inside `<artefatos>/<Projeto>`); time and tokens per stage; Execute progress; subagents, models and gates; and the table with all the numbers.
- It discovers the flows by reading only `<stats>/sessions/*.events.jsonl` (it does not scan the artifacts tree); `?flow=<Projeto>/<ID_Task>#<sessão>` opens an exact flow; the page of a flow shows only its own session and, when they exist, the other sessions of the same feature only as links.
- **RTK · token savings** (section right after the JEV one): tokens saved and the percentage, commands that went through RTK and tokens before → after (tokens only, like the rest of the page; the estimated avoided cost stays in `statistics.json` and in the general summary); a message of its own when RTK is disabled (`rtk.enabled`), not installed or without commands in the run. The company's general summary adds up, per feature, the tokens saved and the estimated avoided cost. The top shows the version of Jarvis that ran the run (`Jarvis IA <versão>`, from the `jarvis_version` field).
- `scripts/stats_dashboard.mock.html` is the page with sample data embedded, to see the layout without running the skill. It is generated, never edited: `python setups/gen_dashboard_mock.py` writes it from the page, the sample data (`scripts/tests/fixtures/dashboard_mock.json`) and the simulation (`dashboard_mock_sim.js`), and a test fails when it is out of date. Only the example has the **Simulate** button (`?sim=1` starts it with the page), which steps through the sample data so the board, the indicators and the events can be seen moving; the dashboard page never carries it.

---

## Harness without hooks

Without hooks (GitHub Copilot, or Codex / Antigravity before their hooks are trusted) nothing watches the commands of the session. The scripts tell the dashboard themselves: once `stats.py start` opened the run, every gate (`validate_*.py`, `check_commit.py`, `run_gate.py`) and `jarvis_paths.py` records its own run when it ends (`scripts/gate_signal.py`) - the same record the hook would write, marked `src: self`. So the stages follow the gates in any tool, as long as the gates run as the skill says (with `--checkpoint` where it asks): **a gate that was skipped is a stage the dashboard does not see**.

- A gate run without an open run (by hand, in a test) records nothing.
- The self-reports are used only while the flow has no event from a real hook: the first one that arrives makes the consolidation ignore them, so nothing is counted twice. When the hooks are already registering the session, the gate does not even write.
- `statistics.json` says how the stages were learned: `hooks_seen: false` with `self_reports > 0` = by the gates; the dashboard shows a notice with what is not available in that case (tokens, model, subagents and the waits for the user come from the hooks and from the Claude Code transcript).
- A `git commit` is not a script of the skill: without hooks a task shows as completed when its boxes are checked in `tasks.md`.
- What no gate tells is marked by hand - it is what the compact flow and the documentation flow already do:

```bash
python3 <jarvis-root>/scripts/stats.py mark specify --task <ID_Task>   # corrects the stage from this point on
python3 <jarvis-root>/scripts/stats.py scope Medium
python3 <jarvis-root>/scripts/stats.py mark end
```

Each mark opens the stage; the next mark closes the previous one. In Claude Code do not run `mark` in the full flow: the hooks already tell the stages, and a manual mark creates one extra segment. The Copilot copy of the skill carries these rules right after its title (`setups/install.py › COPILOT_NOTES`), and `stats.py start` prints `no hooks in this session: ...` when no session of a tool with hooks is known.

---

## Commands

| Command | What for |
| ------- | -------- |
| `stats.py start` | **First action of every run**: opens the run in this session and prints the dashboard URL (second line: the run that was opened) |
| `stats.py summary --company <id> [--recompute]` | **General summary of a company** (on command only; through the skill: `/jarvis general-summary [company]`): reads the aggregated `statistics.json` files of its features, writes `<stats>/resumo/<id>.json` and prints the link `?view=geral&empresa=<id>` + one line with the numbers. `--recompute` reconsolidates each feature first (slow) |
| `stats.py url [--router]` | Starts the dashboard if needed and reprints this session's URL; `--router` = the page of the /jarvis router |
| `stats.py ask-link` | Synchronous hook of `AskUserQuestion`: returns the `systemMessage` with the dashboard link (do not run it by hand) |
| `stats.py render [--task ID] [--language L]` | Consolidates now and prints the feature's `statistics.md`, in the language stored in the statistics (or `--language`) (aggregate of all the sessions; with no associated task, the provisional session) |
| `stats.py bind <ID_Task>` | Associates the current session with a task (in multi-system mode it does not apply: it warns and exits with 0) |
| `stats.py lanes --company <id> --task <ID_Task> --roots "<repo-1>,<repo-2>"` | **Multi-system mode**: one lane (flow, `_vN`, dashboard) per repository in this run, plus the orchestration; prints the general dashboard and that of each system. Code 2 with fewer than 2 valid repositories (nothing written) - see [Several systems in parallel](#several-systems-in-parallel-multi-system-mode) |
| `stats.py scope <Small\|Medium\|Large\|Complex>` | Records the scope (improves the forecast); the Portuguese values `Pequeno`, `Médio`, `Grande` and `Complexo` are accepted too |
| `stats.py prompt --text "<resumo>" [--files a,b] [--task ID]` | Records the Prompt Final (the skill's summary: request, files and context) for the dashboard; `--file <arquivo>` in place of `--text`. Like `scope` and `bind`, it warns in one line (`warning: no hook ...`) when no hook has registered the Claude Code session up to that point |
| `stats.py custom-agent --stage <execute\|validation\|delivery> --agent <path> --phase start\|end [--result PASS\|WARN\|FAIL\|MISSING] [--report <path>] [--name N] [--task ID]` | Start and end of the company's custom agent of the stage (rule 13 of SKILL.md); `start` prints `report: <path>` (`Plan/<ID_Task>/custom/<stage>-<agent>_vN.md`); `end` requires `--result`. Other stages → code 2 |
| `stats.py guardrail --stage <constitution\|specify\|plan\|tasks\|execute\|validation\|delivery> --agent <path> --phase start\|end [--result PASS\|WARN\|FAIL\|MISSING] [--report <path>] [--name N] [--task ID]` | Start and end of the check of the company's guardrails of the stage (rule 14 of SKILL.md); `start` prints `report: <path>` (`Plan/<ID_Task>/guardrails/<stage>-<agent>_vN.md`); `end` requires `--result`. `verifier` → code 2 |
| `stats.py mark <etapa\|end> [--task ID]` | Marks the start of a stage (harness without hooks), or `end`; `delivery`/`summary`/`entrega`/`pr`/`resumo` are aliases of `resume` |
| `stats_dashboard.py [--port N] [--idle-minutes N]` | Runs the dashboard in the foreground (debugging) |

The former Portuguese names still work as aliases: `inicio`, `resumo`, `raias`, `escopo`, `agente-personalizado`; `--recalcular`, `--roteador`, `--escopo`, `--idioma`; `mark fim`.

Environment variables: `JARVIS_STATS=0` turns off the collection; `JARVIS_STATS_DASHBOARD=0` turns off only the dashboard; `JARVIS_STATS_PORT` changes the initial port.

## Common problems

| Symptom | Probable cause | What to do |
| ------- | -------------- | ----------- |
| Nothing is recorded | `JARVIS_ARTIFACTS_DIR` not set in the Claude Code environment | Run `setups/jarvis/set-artifacts-dir.ps1` and reopen the editor |
| Dashboard does not open | Port taken or Python blocked | `stats.py url`; see `<stats>/dashboard.log` and `<stats>/errors.log` |
| Tokens `n/a` | Transcript unavailable (harness) or the format changed | The rest works; update `scan_transcript` in `stats.py` if the format changed |
| Dashboard with prompt and JEV, but stages "Queued", tokens `n/a`, 0 commits, no subagent, no gate; `<stats>/errors.log` does not even exist | The hooks fire, but the **command** fails before reaching `stats.py` (e.g. wrong path - outside a plugin, `CLAUDE_PLUGIN_ROOT` points to the skill's own directory, and concatenating `.../skills/jarvis-dev` doubles the path). The final `true` hides the error | `stats.py prompt`/`scope`/`bind` warn (`warning: no hook ...`) and the dashboard shows "no hooks in this session". The hook's stderr stays in the `async_hook_response` records of the transcript (`~/.claude/projects/<projeto>/<sessão>.jsonl`). Reinstall (`py setups/setup.py --non-interactive`) and check the installed frontmatter: the command tests the candidates with `[ -f "$d/scripts/stats.py" ]` |
| `statistics.*` aggregate in `<base>/<Projeto>` instead of `<base>/<Empresa>/<Projeto>`, empty `company`, `tasks.md`/artifacts do not show up | Manual command without `--company`/`--root`, or the session's cwd in a parent folder with several repositories | Pass `--company <id> --root <repositório>` in all the scripts (the skill already does that); the hooks read the `--root` of the gates |
| Statistics of old sessions disappeared after changing `stats.dir` | The single directory changed; the session files stayed in the previous one | Move `<antigo>/sessions/*.events.jsonl` and `<antigo>/tasks/` to the new directory (or revert `stats.dir`); the `Resume/<ID_Task>/statistics.*` aggregates do not change place |
| Dashboard stuck on the first stage, or one stage behind | Session without hooks (GitHub Copilot) in a version before the gates reported themselves, or the model skipped a gate / its `--checkpoint` | Update Jarvis and reinstall; the dashboard shows "no hooks in this session" and, when the artifact of a later stage already exists, which gate is missing. Run the missing gate, or `stats.py mark <etapa>` |
| Wrong stage in the dashboard | Gate run in a way the hook does not recognize as an execution (e.g. interpreter outside the list) | `stats.py mark <etapa>` corrects it from that point on. There is no need to avoid mentioning `run_gate.py`/`check_commit.py`/`git commit` in `grep`, `printf` or a heredoc: a mention does not change the stage |
| Session appears as "(no ID_Task)" | No command has revealed the ID yet | Normal until the Specify; or `stats.py bind <ID_Task>` |
| Subagent of one system in the general dashboard (or in another system's) | Description without `[<Projeto>]` and directories of 3 or more systems in its transcript | Prefix the description; the `lane_by` field of each subagent in `statistics.json` says how the lane was decided (`prefix`, `paths`, `description`, `shared agent`, `several systems`, `no signal`; the Portuguese words in older JSON) |
