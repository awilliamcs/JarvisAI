#!/usr/bin/env python3
"""
stats.py - jarvis-dev execution statistics (time, tokens and forecast per stage).

The hooks declared in the SKILL.md frontmatter call `stats.py hook` on every session event
(PostToolUse, PostToolUseFailure, SubagentStart, SubagentStop, Stop, UserPromptSubmit). The script
writes one event per line and consolidates everything into three files per task:

  <stats>/                                      # the SINGLE statistics directory, indexed by session: JARVIS_STATS_DIR,
  │                                             # else `stats.dir` of the configuration file, else <JARVIS_ARTIFACTS_DIR>/.stats
  ├── sessions/<sid>.events.jsonl               # ALL the session events (before and after the ID_Task; switching feature = `bind`)
  ├── sessions/<sid>.json                       # session state: project, current feature (tk), transcript
  ├── sessions/<sid>.statistics.json            # provisional flow (session without an ID_Task yet)
  ├── sessions/<sid>.<Project>.<ID_Task>.statistics.json   # flow = session × feature: this is what the dashboard shows
  ├── tasks/<Company>/<Project>/<ID_Task>.json  # index: sessions that went through the feature (+ project_dir)
  ├── cache/<hash>.json                         # incremental read of each transcript
  ├── history.json                              # finished features (basis of the forecast)
  ├── locks/, dashboard.json, dashboard.log, errors.log, jev-cache/

  <JARVIS_ARTIFACTS_DIR>/<Company>/<Project>/Resume/<ID_Task>/
  ├── statistics.json                           # aggregate of all the sessions of the feature (same schema; `aggregate: true`)
  └── statistics.md                             # the readable aggregate - kept next to the delivery; do NOT edit by hand

The collection unit is the Claude Code SESSION (one event file per session, in the single directory); the analysis
unit is the EXECUTION: each invocation of the skill (/jarvis-dev, the Skill tool or `stats.py start`) opens an
execution `ex` = <sid>#<k>, and each event carries the `ex` and the feature (`tk`) in force. Flow = execution × feature,
with the execution number N in the ID_Task (Plan/<ID_Task>/executions.json, the same N as the _vN of the documents):
its own timeline, tokens and forecast, in sessions/<sid>.<Project>.<ID_Task>.v<N>.statistics.json and in
Resume/<ID_Task>/statistics_vN.md/.json. The events before the first `bind` of an execution belong to the
first feature bound IN IT (the Constitution happens before the ID_Task exists) - never to the feature of a
previous execution. The feature is the aggregate of all the executions; an execution inherits the stages the previous
ones finished. Events older than the executions (without `ex`) follow the old model, session × feature.

Where each piece of data comes from:
  - Stages: the gates of this skill (validate_*.py, check_commit.py, run_gate.py) and the commits EXECUTED in Bash
    (hook in the main agent; transcript of the subagents) - quoting the name in a grep/printf does not count -, the
    internal subagents (verifier, phase-batch-worker...), the read of the Verifier checklist (references/validate.md,
    inline Verifier) and the `stats.py mark` marks. Tasks is mandatory:
    before its checkpoint, only a strong signal (commit, --task T[N], Execute subagent, mark) opens the Execute.
  - Active time / waiting for the user: UserPromptSubmit and Stop, plus the activity in the transcript; a background
    command (backgroundTaskId → <task-notification>) is work, not waiting.
  - Tokens: message.usage of each response in the transcript (once per message.id), including the
    subagent transcripts in <session>/subagents/agent-<id>.jsonl.
  - LLM model: message.model of each response (aggregated per model, with who used it).
  - Agents used: SubagentStart/SubagentStop and the subagent transcripts.
  - Start / end: first signal of the session; the end is the moment the session became idle
    (updated on every new pause) or the final gate of the Resume (finished).
  - Initial prompt: what the user typed when calling the skill (`user_prompt` event, when the execution opens; secrets
    masked by redact_secrets, up to USER_PROMPT_MAX). Final prompt: the summary the skill records with `stats.py prompt`.
  - Artifacts: the feature files in <artifacts> (Constitution, Plan, Resume, state, lessons),
    discovered on disk at every consolidation, with the path for the dashboard to open.

Golden rule: statistics never get in the way of the skill. The hooks run in the background (async);
`stats.py hook` always exits with 0, writes nothing to stdout and swallows any error (logged in
.stats/errors.log). It only records numbers, stage names and commands of this skill's scripts -
never transcript content nor code.

Usage:
  stats.py hook                                   # called by the hooks (payload on stdin)
  stats.py start [--profile quick|full]           # opens a new execution of the skill and shows the dashboard URL
                                                  # (profile: full = the whole flow; quick = Specify → Tasks → Execute → Validation)
  stats.py profile <quick|full> [--task ID]       # declares the profile of the run already open (alias: perfil; --perfil in start)
  stats.py bind <ID_Task>                         # binds the current session to the task
  stats.py mark <stage> [--task ID] [--scope S]   # start of a stage (harness without hooks), or `end`
  stats.py scope <Small|Medium|Large|Complex> [--task ID]
  stats.py prompt --text "<summary>" [--files a,b] [--task ID]   # Final prompt: summary of the request (written by the skill)
  stats.py render [--task ID] [--language L]      # consolidates now and shows the summary
  stats.py url [--router]                         # starts the dashboard if needed and shows the URL
  stats.py lanes --task ID --roots a,b            # multi-system mode: one lane per repository
  stats.py summary --company <id> [--recompute]   # general summary of one company
Portuguese aliases still accepted: inicio, escopo, raias, resumo; --escopo, --roteador, --recalcular, --idioma;
`mark fim`; scope values Pequeno, Médio, Grande, Complexo; profile values completo, compacto.

Stages: constitution, specify, plan, tasks, execute, verifier, validation (aliases: validacao, review), resume
(aliases: delivery, summary, resumo, entrega, pr; and `end`/`fim` in mark). Internally the
Verifier is measured apart (forecast and history), but in statistics.json, in statistics.md and on the dashboard the
stages are the SEVEN of the flow: the Verifier is the closing step of the Execute and shows inside it
(stages[execute].verifier); its time and tokens add to the Execute. In the Validation stage, the fix commits and
the Verifier that runs again count in the Validation itself.
Profile: `full` (default) runs the whole flow; `quick` is the compact flow (Specify → Tasks → Execute → Validation): the
Constitution, Plan, Verifier and Resume are not applicable (status `na`, label N/A) - never pending, never in the progress
nor in the forecast - and the run finishes when the Validation ends. Runs without the event (older ones included) are `full`.
RTK: with RTK active (rtk_bridge.py), each execution records the `rtk gain -p` reading when it opens (`rtk` event of kind
inicio) and when it ends (kind fim: new execution, feature switch or Delivery gate approved); the saving of the execution
is the difference (`rtk` block of statistics.json). While the execution is open, the value is read live (60 s cache).
Version: the `execucao` event carries the Jarvis version (`jv`, from jarvis_version.py) -> `jarvis_version` field.
Variables: JARVIS_STATS=0 turns the collection off; JARVIS_STATS_DASHBOARD=0 turns only the dashboard off.
Exit codes: 0 ok (always, in the hook), 2 invalid argument or JARVIS_ARTIFACTS_DIR missing.
"""

# Heavy imports (argparse, traceback, socket, subprocess) stay inside the functions that use them:
# the hook runs on every tool call and has to start fast.
import copy
import datetime
import hashlib
import json
import os
import re
import shlex
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jarvis_paths  # noqa: E402
from stdin_text import read_stdin  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

SCHEMA_VERSION = 4  # 4: statistics per session (sessions/<sid>.*, aggregate per task); 3: 1 h cache; 2: model, prompt, artifacts
PROMPT_MAX = 1500   # maximum size of the Final prompt, the summary written by the skill (characters)
USER_PROMPT_MAX = 4000  # maximum size of the prompt the user typed when calling the skill (secrets already masked)
USER_PROMPT_SCAN = 4 * 1024 * 1024  # bytes from the end of the transcript read to find that prompt
TASKS_DIRNAME = "tasks"         # <stats>/tasks/<Company>/<Project>/<ID_Task>.json: index feature -> sessions that went through it

STAGES = [
    ("constitution", "Constitution"),
    ("specify", "Specify"),
    ("plan", "Plan"),
    ("tasks", "Tasks"),
    ("execute", "Execute"),
    ("verifier", "Verifier"),
    ("validation", "Validation"),
    ("resume", "Resume"),
]
STAGE_KEYS = [k for k, _ in STAGES]
STAGE_NAMES = dict(STAGES)
IDX = {k: i for i, k in enumerate(STAGE_KEYS)}
STAGE_ALIASES = {
    "constitution": "constitution", "jira": "constitution",
    "specify": "specify", "discuss": "specify", "clarify": "specify",
    "plan": "plan", "design": "plan",
    "tasks": "tasks",
    "execute": "execute", "implement": "execute",
    "verifier": "verifier", "validate": "verifier",
    "validation": "validation", "validacao": "validation", "validação": "validation", "review": "validation",
    "code-review": "validation",
    "resume": "resume", "delivery": "resume", "summary": "resume", "resumo": "resume", "entrega": "resume", "pr": "resume",
    # stages of the jarvis-docs flow (`docs` profile), mapped onto the same slots (PROFILE_STAGE_NAMES renames them)
    "scope": "constitution", "escopo": "constitution", "discovery": "constitution",
    "generation": "execute", "geracao": "execute", "geração": "execute",
    "verification": "verifier", "verificacao": "verifier", "verificação": "verifier",
    "approval": "validation", "aprovacao": "validation", "aprovação": "validation",
    "publication": "resume", "publicacao": "resume", "publicação": "resume", "publish": "resume",
}
MARK_END = ("end", "fim", "done")  # `stats.py mark end` (`fim` is the Portuguese alias): the flow is finished
# Run profile: `full` runs the whole flow; `quick` (compact flow) runs only Specify → Tasks → Execute → Validation. The
# stages a profile does not run are "not applicable" (status `na`): never pending, never counted in the progress nor in the
# forecast, never opened provisionally. The run finishes when its final stage ends (or with `stats.py mark end`).
# `docs` is the jarvis-docs flow (Scope → Tasks → Generation → Verification → Approval → Publication): it reuses the
# slots of Constitution, Tasks, Execute, Verifier, Validation and Resume under its own names (PROFILE_STAGE_NAMES); the
# flow has no gates of jarvis-dev, so its stages come from `stats.py mark <stage>` (aliases scope, tasks, generation,
# verification, approval, publication) and from its agents (AGENT_STAGE). Its tasks are the documents of the run (one per
# package, `jarvis_docs.py tasks`), its Verification is a stage of its own (not the closing step of the Execute) and the
# stages it does not have are hidden from the dashboard (PROFILE_HIDDEN) instead of shown as N/A.
PROFILES = ["full", "quick", "docs"]
DEFAULT_PROFILE = "full"
PROFILE_ALIASES = {"full": "full", "quick": "quick", "complete": "full", "compact": "quick",
                   "completo": "full", "compacto": "quick",  # Portuguese aliases, accepted on input
                   "docs": "docs", "documentation": "docs", "documentacao": "docs", "documentação": "docs"}
PROFILE_NA = {"full": frozenset(), "quick": frozenset({"constitution", "plan", "verifier", "resume"}),
              "docs": frozenset({"specify", "plan"})}
PROFILE_HIDDEN = {"docs": frozenset({"specify", "plan"})}  # not applicable AND left out of the dashboard and statistics.md
PROFILE_OWN_VERIFIER = frozenset({"docs"})  # profiles whose Verifier slot is a stage of its own (public_view does not merge it)
PROFILE_FINAL = {"full": "resume", "quick": "validation", "docs": "resume"}  # the stage whose end finishes the run
PROFILE_LABEL = {"full": "Full", "quick": "Compact", "docs": "Documentation"}  # statistics.md and dashboard (translated there)
PROFILE_STAGE_NAMES = {"docs": {"constitution": "Scope", "execute": "Generation", "verifier": "Verification",
                                "validation": "Approval", "resume": "Publication"}}
SCOPES = ["Small", "Medium", "Large", "Complex"]
LEGACY_SCOPES = ["Pequeno", "Médio", "Grande", "Complexo"]  # Portuguese aliases, still accepted on input
# Feature status (statistics.json `status`) and the end reason of the totals. The texts written in statistics.json are
# English; the dashboard and statistics.md translate them. JSON written before carries the Portuguese values: see
# LEGACY_VALUES / english_values(), applied when stats.py loads a stored JSON.
DONE, IN_PROGRESS, IDLE = "completed", "in progress", "idle"
NEW_EXECUTION = "new run"  # superseded_by of a flow whose session opened another execution
# Stage labels on the dashboard (per flow): queued, running, finished (+ skipped).
STATUS_PT = {"pending": "Queued", "running": "Running", "done": "Completed", "inline": "Completed", "skipped": "Skipped",
             "na": "N/A"}  # `na`: stage not applicable to the profile of the run (quick) - never pending
# Feature artifacts the dashboard lists (path relative to <artifacts>/<Project>, name, group). A file that had a Portuguese
# name (jarvis_paths.LEGACY_NAMES) is listed under the name the feature uses (list_artifacts).
ARTIFACTS = [
    ("Constitution/guidelines.md", "Guidelines", "Constitution"),
    ("Constitution/business.md", "Business", "Constitution"),
    ("Constitution/architecture.md", "Architecture", "Constitution"),
    ("Constitution/jira/{task_lc}.md", "Card {task}", "Constitution"),
    ("Plan/{task}/spec.md", "Spec", "Plan"),
    ("Plan/{task}/clarify.md", "Clarify", "Plan"),
    ("Plan/{task}/context.md", "Context", "Plan"),
    ("Plan/{task}/plan.md", "Plan (blueprint)", "Plan"),
    ("Plan/{task}/tasks.md", "Tasks", "Plan"),
    ("Plan/{task}/validation.md", "Verifier (validation)", "Plan"),
    ("Plan/{task}/final-validation.md", "Final validation", "Plan"),
    ("Resume/{task}/pull-request.md", "Pull request", "Resume"),
    ("Resume/{task}/qa-tests.md", "QA tests", "Resume"),  # no longer generated; listed in older features
    ("Resume/{task}/decisions.md", "Decisions", "Resume"),
    ("Resume/{task}/testes-manuais.md", "Manual tests", "Resume"),  # former name, read only (older features)
    ("Resume/{task}/statistics.md", "Statistics", "Resume"),
    ("state.md", "State (decisions and handoff)", "Memory"),
    ("lessons.md", "Lessons", "Memory"),
]
# The scope arrives in English or in Portuguese (alias); in statistics.json it is the English one.
SCOPE_ALIASES = {"small": "Small", "medium": "Medium", "large": "Large", "complex": "Complex",
                 "pequeno": "Small", "medio": "Medium", "médio": "Medium", "grande": "Large", "complexo": "Complex"}

# Internal subagents -> stage they indicate (match by a fragment of the name, in order: the most
# specific first - "feature-code-reviewer" contains "code-reviewer").
AGENT_STAGE = [
    ("jira-history", "constitution"),
    ("business-validator", "validation"),
    ("feature-code-reviewer", "validation"),
    ("acceptance-tester", "validation"),  # the acceptance tests run at the closing of the Validation
    ("phase-batch-worker", "execute"),
    ("code-reviewer", "execute"),
    ("verifier", "verifier"),
    ("pull-request-writer", "resume"),
    ("decisions-writer", "resume"),
    ("manual-test-writer", "resume"),   # agent removed; kept for the transcripts of older runs
    # jarvis-docs (`docs` profile): discovery in Scope, the writers in Generation, the verifier in Verification
    ("docs-verifier", "verifier"),
    ("codebase-cartographer", "execute"),  # Discovery (D2) is the first wave of the Generation
    ("domain-analyst", "execute"),
    ("functional-analyst", "execute"),
    ("data-cartographer", "execute"),
    ("migration-strategist", "execute"),
    ("runbook-writer", "execute"),
]

# Custom agents of the company (`custom_agents` in the configuration file; jarvis_company.py custom-agent): an extra agent
# run at the end of Execute, Validation or Entrega, in the full and in the compact flows. The orchestrator dispatches it as
# a generic subagent with the description `[custom] <Stage> - <name>` (after the `[<Project>]` prefix in multi-system mode)
# and records the start and the result with `stats.py custom-agent`. It never moves the timeline: the stage is the declared
# one, not the moment it ran (it runs after the stage's exit gate).
CUSTOM_STAGES = ("execute", "validation", "resume")  # internal keys; `delivery`/`entrega` are aliases of resume
CUSTOM_RESULTS = ("PASS", "WARN", "FAIL", "MISSING")
CUSTOM_DESC_RE = re.compile(r"\[custom\]\s*([^\s\-–—:]+)\s*[-–—:]?\s*(.*)$", re.IGNORECASE)
# Guardrails of the company (`guardrails` in the configuration file; jarvis_company.py guardrails): ONE agent whose rules
# apply to every stage; its read-only check runs after the exit gate of each stage, dispatched as a generic subagent with
# the description `[guardrail] <Stage> - <name>` and recorded with `stats.py guardrail`. Same mechanics of the custom
# agents (it never moves the timeline), in a record of its own: `guardrails` in statistics.json.
GUARDRAIL_STAGES = ("constitution", "specify", "plan", "tasks", "execute", "validation", "resume")
GUARDRAIL_DESC_RE = re.compile(r"\[guardrails?\]\s*([^\s\-–—:]+)\s*[-–—:]?\s*(.*)$", re.IGNORECASE)

# Intervals: above these limits the time stops counting as active / waiting.
ACTIVE_CAP = 20 * 60      # no signal at all for 20 min while "active" = session stopped
WAIT_CAP = 30 * 60        # waiting for the user for more than 30 min = pause (does not count)
BG_CAP = 30 * 60          # a background command with no end notice for more than 30 min stops counting as work
TOOL_HEARTBEAT = 15       # writes at most one "tool" event every 15 s per session
CONSOLIDATE_EVERY = 5     # hooks without an important event consolidate at most every 5 s

# Initial estimates (active minutes) while there is no history yet. Execute is per task.
DEFAULT_MINUTES = {
    "Small": {"constitution": 3, "specify": 4, "plan": 0, "tasks": 3, "execute_task": 5, "verifier": 5, "validation": 5, "resume": 5},
    "Medium": {"constitution": 5, "specify": 8, "plan": 0, "tasks": 6, "execute_task": 7, "verifier": 8, "validation": 8, "resume": 7},
    "Large": {"constitution": 8, "specify": 15, "plan": 15, "tasks": 10, "execute_task": 8, "verifier": 12, "validation": 12, "resume": 10},
    "Complex": {"constitution": 10, "specify": 25, "plan": 25, "tasks": 15, "execute_task": 10, "verifier": 15, "validation": 15, "resume": 12},
}
DEFAULT_TASKS = {"Small": 2, "Medium": 6, "Large": 12, "Complex": 18}
# Initial estimates of the compact flow (`quick` profile): the Small row, with the stages it does not run at 0.
QUICK_MINUTES = {k: (0 if k in PROFILE_NA["quick"] else v) for k, v in DEFAULT_MINUTES["Small"].items()}
# Initial estimates of the jarvis-docs flow (`docs` profile): scope, tasks (the documents of the run), generation (per
# document, in execute_task - Discovery included), verification, approval and publication.
DOCS_MINUTES = {"constitution": 10, "specify": 0, "plan": 0, "tasks": 3, "execute_task": 12, "verifier": 15, "validation": 5,
                "resume": 5}
BIG_SCOPES = ("Large", "Complex")  # scopes whose flow normally runs the Plan

# Prices of the Claude models, in US$ per million tokens, from the official table
# https://platform.claude.com/docs/en/about-claude/pricing (read on LLM_PRICING_DATE):
# (input, output, 5 min cache write, 1 h cache write, cache read).
# The transcript id (e.g. claude-opus-4-1-20250805) is normalized and matches the longest key.
# To update or add a model without touching the code: <JARVIS_ARTIFACTS_DIR>/.stats/llm-prices.json
# with {"claude-x": {"input": 5, "output": 25, "cache_write_5m": 6.25, "cache_write_1h": 10, "cache_read": 0.5}}.
LLM_PRICING_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
LLM_PRICING_DATE = "2026-09-30"
LLM_PRICES_FILE = "llm-prices.json"
PRICE_FIELDS = ("input", "output", "cache_write_5m", "cache_write_1h", "cache_read")
LLM_PRICES = {
    "claude-fable-5-1": (10, 50, 12.5, 20, 0.25),
    "claude-mythos-5-1": (10, 50, 12.5, 20, 0.25),
    "claude-fable-5": (10, 50, 12.5, 20, 1),
    "claude-mythos-5": (10, 50, 12.5, 20, 1),
    "claude-opus-5-5": (4, 20, 5, 8, 0.20),
    "claude-opus-5": (5, 25, 6.25, 10, 0.5),
    "claude-opus-4-8": (5, 25, 6.25, 10, 0.5),
    "claude-opus-4-7": (5, 25, 6.25, 10, 0.5),
    "claude-opus-4-6": (5, 25, 6.25, 10, 0.5),
    "claude-opus-4-5": (5, 25, 6.25, 10, 0.5),
    "claude-opus-4-1": (15, 75, 18.75, 30, 1.5),
    "claude-opus-4": (15, 75, 18.75, 30, 1.5),
    "claude-sonnet-5-5": (2, 10, 2.5, 4, 0.2),
    "claude-sonnet-5": (2, 10, 2.5, 4, 0.2),
    "claude-sonnet-4-6": (3, 15, 3.75, 6, 0.3),
    "claude-sonnet-4-5": (3, 15, 3.75, 6, 0.3),
    "claude-sonnet-4": (3, 15, 3.75, 6, 0.3),
    "claude-haiku-4-5": (1, 5, 1.25, 2, 0.1),
    "claude-haiku-3-5": (0.8, 4, 1, 1.6, 0.08),
}


def normalize_model_id(model):
    """Model id as the transcript records it -> table key: without provider prefix, date, version or dots."""
    m = str(model or "").strip().lower()
    m = re.sub(r"^(?:[a-z]{2}\.)?anthropic\.", "", m)   # anthropic.claude-x / us.anthropic.claude-x (Bedrock)
    m = m.split("@")[0]                                   # claude-opus-4-5@20251101 (Vertex)
    m = re.sub(r"-v\d+(?::\d+)?$", "", m)                 # -v1:0 (Bedrock)
    m = re.sub(r"-\d{8}$", "", m)                         # -20250805
    return m.replace(".", "-")


def load_prices(store=None):
    """Price table in force: the built-in one, overridden/extended by .stats/llm-prices.json when it exists."""
    prices = {k: dict(zip(PRICE_FIELDS, v)) for k, v in LLM_PRICES.items()}
    if store is not None:
        extra = read_json(os.path.join(store.dir, LLM_PRICES_FILE)) or {}
        if isinstance(extra, dict):
            for key, val in extra.items():
                if not isinstance(val, dict):
                    continue
                row = prices.setdefault(normalize_model_id(key), {})
                for f in PRICE_FIELDS:
                    try:
                        if f in val:
                            row[f] = float(val[f])
                    except (TypeError, ValueError):
                        pass
    return prices


def price_for(model, prices=None):
    """Price of the model (dict with PRICE_FIELDS + 'key'), by the longest key that matches the normalized id; None = no price."""
    prices = prices if prices is not None else load_prices()
    mid = normalize_model_id(model)
    if not mid:
        return None
    best = None
    for key in prices:
        if (mid == key or mid.startswith(key + "-")) and (best is None or len(key) > len(best)):
            best = key
    if best is None:
        return None
    return dict(prices[best], key=best)


def cost_of(tokens, price):
    """Estimated cost (US$) of a block of tokens at a price; None without a price.

    Cache writes are charged at the 1 h price for the tokens the transcript reports as 1 h
    (`usage.cache_creation.ephemeral_1h_input_tokens`) and at the 5 min price for the rest.
    """
    if not price:
        return None
    cw1h = int(tokens.get("cache_write_1h") or 0)
    cw5m = max(0, int(tokens.get("cache_write") or 0) - cw1h)
    c = {
        "input_usd": tokens.get("input", 0) * price.get("input", 0) / 1e6,
        "output_usd": tokens.get("output", 0) * price.get("output", 0) / 1e6,
        "cache_read_usd": tokens.get("cache_read", 0) * price.get("cache_read", 0) / 1e6,
        "cache_write_usd": (cw5m * price.get("cache_write_5m", 0) + cw1h * price.get("cache_write_1h", 0)) / 1e6,
    }
    c["total_usd"] = sum(c.values())
    c = {k: round(v, 6) for k, v in c.items()}
    c["price_key"] = price.get("key")
    return c


def rec_cost(rec, price):
    """Cost (US$) of a transcript response ([ts, in, out, cache_read, cache_write, model, cache_write_1h, ...])."""
    tokens = {"input": rec[1], "output": rec[2], "cache_read": rec[3], "cache_write": rec[4],
              "cache_write_1h": rec[6] if len(rec) > 6 and isinstance(rec[6], int) else 0}
    c = cost_of(tokens, price)
    return c["total_usd"] if c else 0.0


def sum_costs(costs):
    keys = ("input_usd", "output_usd", "cache_read_usd", "cache_write_usd", "total_usd")
    return {k: round(sum((c or {}).get(k, 0) for c in costs), 6) for k in keys}


def fmt_usd(v):
    if v is None:
        return "-"
    return "US$ " + (f"{v:.2f}" if v >= 1 else (f"{v:.3f}" if v >= 0.01 else f"{v:.5f}"))

GATE_SCRIPTS = ("validate_constitution", "validate_jira", "validate_spec", "validate_plan",
                "validate_tasks", "validate_state", "validate_validation", "validate_resume", "check_commit", "run_gate")
SKILL_SCRIPTS = set(GATE_SCRIPTS) | {"jarvis_paths"}
# Cheap pre-filter (hook and transcript read): the command MENTIONS a script of this skill or `git ... commit`. What
# decides whether it was EXECUTED is `invocations()` - a mention is not a stage signal.
INTEREST_RE = re.compile(r"(validate_\w+|check_commit|run_gate|jarvis_paths)\.py|\bgit\b[^|&;\n]*\bcommit\b")
STATS_CMD_RE = re.compile(r"\bstats\.py\b")
VALUE_OPTS = {"--root", "--project", "--base", "--language", "--idioma", "--jira", "--card", "--message", "-m", "--file", "--task", "--group", "--company",
              "--level", "--allow-decrease", "--base-ref", "--docs", "--only", "--range"}
ID_RE = re.compile(r"^[\w.-]{1,80}$")
SHELL_TOOLS = ("Bash", "PowerShell")
# Code reading (dashboard panel "Code reading"): what entered the context to NAVIGATE the code - Read of a code
# file, read/search shell (cat, sed, grep...), Grep/Glob and the code graph queries (code_graph.py) -
# plus the git diffs. The graph output COUNTS in the navigation: it exists to reduce the other three, and only pays off
# when the total drops (in the first real measurement the total went up, and the separate graph was hiding that).
# Estimated tokens: characters / 3.6.
NAV_SRC_EXT = {".go", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".py", ".cs", ".java", ".kt", ".sql", ".rb", ".php",
               ".rs", ".scss", ".css", ".html"}
NAV_SHELL_RE = re.compile(r"(?:^|[\s;&|(])(?:rtk\s+)?(rg|grep|sg|ast-grep|find|cat|head|tail|sed|awk|ls|tree|wc|Get-ChildItem|Select-String|Get-Content)\b")
NAV_SRC_RE = re.compile(r"\.(?:go|tsx?|jsx?|py|cs|java|kt|vue|sql)\b|(?:^|[\s/\"'])(?:src|internal|pkg|cmd|app|lib|modules)/|--include|\s-t\s")
NAV_DIFF_RE = re.compile(r"\bgit\b[^|&;\n]*\b(?:diff|show|log)\b")
NAV_GRAPH_RE = re.compile(r"\bcode_graph\.py\b")
# Which graph command each query ran (`leitura.graph_usage`): the subcommand right after the script name, Portuguese aliases
# folded into the official name. Anything else (a mention, --help, a placeholder of the skill text) counts as "?".
NAV_GRAPH_CMD_RE = re.compile(r"\bcode_graph\.py[\"']?\s+([\w-]+)")
# The script kept in a shell variable (`G="python $S/code_graph.py"; $G search ...`): the subcommand follows `$G`.
NAV_GRAPH_VAR_RE = re.compile(r"\b(\w+)=[\"']?[^\"'\n;&|]*\bcode_graph\.py\b")
GRAPH_COMMANDS = {"build", "outline", "symbol", "usages", "impact", "tests-for", "search", "slice", "callers", "features",
                  "structure", "check"}
GRAPH_COMMAND_ALIASES = {"simbolo": "symbol", "usos": "usages", "impacto": "impact", "testes-de": "tests-for", "buscar": "search",
                         "recorte": "slice", "chamadores": "callers", "estrutura": "structure", "conferir": "check"}
# Constitution reuse (dashboard: "Constitution sources re-read"): the digest calls and the reads of a source file of
# the Constitution - the files it was generated from, so a fact of theirs is already in the digest. Both stay OUT of
# `navigation` (they were never in it). NAV_VERSION: a transcript cache from before these two is read again once.
NAV_DIGEST_RE = re.compile(r"validate_constitution(?:\.py)?\b[^|&;\n]*?--digest[\s=]+[\"']?(\w+)")
NAV_CONFIG_RE = re.compile(
    r"(?i)(?:^|[\\/\s\"'=(])(package\.json|go\.mod|pom\.xml|build\.gradle(?:\.kts)?|Gemfile|requirements[\w.-]*\.txt"
    r"|pyproject\.toml|[\w.-]+\.csproj|Directory\.Build\.props|Makefile|Dockerfile[\w.-]*|docker-compose[\w.-]*\.ya?ml"
    r"|\.editorconfig|\.eslintrc[\w.]*|eslint\.config\.\w+|\.prettierrc[\w.]*|ruff\.toml|\.golangci\.ya?ml"
    r"|tsconfig[\w.-]*\.json|(?:jest|vitest|vite|playwright|cypress)\.config\.\w+|\.env\.example"
    r"|appsettings[\w.-]*\.json|launchSettings\.json|README[\w.-]*|CONTRIBUTING[\w.-]*|CLAUDE\.md|AGENTS\.md|GEMINI\.md"
    r"|copilot-instructions\.md|azure-pipelines\.ya?ml|\.gitlab-ci\.yml|workflows[\\/][\w.-]+\.ya?ml)"
    r"(?=$|[\s\"'|;:)])")
NAV_VERSION = 3   # 3: the graph rows carry the command (graph_usage)
NAV_CATS = {"r": "code_read", "s": "shell", "g": "search", "d": "diff", "q": "graph", "c": "config_read", "k": "digest"}
READ_CHARS_PER_TOKEN = 3.6
READ_TOP_FILES = 12


def nav_class(name, tin):
    """[category, file] of a tool call that navigates the code, or None. Categories in NAV_CATS."""
    if name == "Read":
        fp = str(tin.get("file_path") or "").replace("\\", "/")
        if os.path.splitext(fp)[1].lower() in NAV_SRC_EXT:
            return ["r", "/".join(fp.split("/")[-5:])]
        m = NAV_CONFIG_RE.search(fp)
        return ["c", m.group(1)] if m else None
    if name in ("Grep", "Glob"):
        return ["g", ""]
    if name in SHELL_TOOLS:
        cmd = str(tin.get("command") or "")
        m = NAV_DIGEST_RE.search(cmd)
        if m:
            return ["k", m.group(1).lower()]
        if NAV_GRAPH_RE.search(cmd):
            return ["q", graph_command(cmd)]
        if INTEREST_RE.search(cmd) or STATS_CMD_RE.search(cmd):
            return None
        if NAV_DIFF_RE.search(cmd):
            return ["d", ""]
        if NAV_SHELL_RE.search(cmd) and NAV_SRC_RE.search(cmd):
            return ["s", ""]
        m = NAV_CONFIG_RE.search(cmd) if NAV_SHELL_RE.search(cmd) else None
        if m:
            return ["c", m.group(1)]
    return None


def graph_command(cmd):
    """Official name of the first code_graph.py subcommand of a shell command, or "?"."""
    cmd = cmd or ""
    found = [(m.start(), m.group(1)) for m in NAV_GRAPH_CMD_RE.finditer(cmd)]
    for v in NAV_GRAPH_VAR_RE.finditer(cmd):
        found += [(m.start(), m.group(1)) for m in re.finditer(r"\$\{?" + v.group(1) + r"\}?\s+([\w-]+)", cmd)]
    for _, word in sorted(found):
        name = GRAPH_COMMAND_ALIASES.get(word.lower(), word.lower())
        if name in GRAPH_COMMANDS:
            return name
    return "?"


GRAPH_USAGE_LISTS = (("by_command", "command"), ("by_agent", "agent"), ("by_stage", "stage"))


def _graph_usage_zero():
    return {k: [] for k, _ in GRAPH_USAGE_LISTS}


def _constitution_zero():
    return {"digest_repeats": {"calls": 0, "tokens": 0}, "sources_after_digest": {"calls": 0, "tokens": 0},
            "by_stage": [], "by_agent": []}


def _reading_zero():
    out = {k: {"calls": 0, "tokens": 0} for k in NAV_CATS.values()}
    out.update(available=False, navigation={"calls": 0, "tokens": 0}, rereads={"calls": 0, "tokens": 0}, files=0, top_files=[],
               constitution=_constitution_zero(), graph_usage=_graph_usage_zero())
    return out


def _bump(rows, key, name, tok):
    """Adds one call to the row of `name` in a by_stage / by_agent list (created on first use)."""
    row = next((r for r in rows if r[key] == name), None)
    if row is None:
        row = {key: name, "calls": 0, "tokens": 0}
        rows.append(row)
    row["calls"] += 1
    row["tokens"] += tok


def summarize_reading(rows, stage_at=None, owner_name=None):
    """Code reading of a flow. rows: (ts, category, characters, file, owner). `navigation` = code Read +
    read/search shell + Grep/Glob + code graph queries (the total cost of finding and reading code; `graph`
    is the graph share); `rereads` = reads of a code file that had already been read before in the same flow,
    by any agent.

    `constitution` = how much the digest is reused: `sources_after_digest` are the reads of a source file of the
    Constitution (config_read) made by a thread - the main one or a subagent - AFTER that same thread loaded a
    digest (a subagent has its own context: what the orchestrator read does not count for it), with the split
    `by_stage` (stage_at(ts) -> stage key) and `by_agent` (owner_name(owner) -> agent type; "main" = orchestrator);
    `digest_repeats` are the digests of a phase that the same thread had already loaded.

    `graph_usage` = who queries the code graph and how: the graph calls split `by_command` (the code_graph.py subcommand;
    "?" when unknown, e.g. a row cached before the command was recorded), `by_agent` and `by_stage`."""
    out = _reading_zero()
    files = {}
    digests = {}   # owner -> {phase}
    con = out["constitution"]
    gu = out["graph_usage"]
    for ts, cat, chars, key, owner in sorted(rows, key=lambda r: r[0]):
        name = NAV_CATS.get(cat)
        if not name:
            continue
        tok = int(round((chars or 0) / READ_CHARS_PER_TOKEN))
        out[name]["calls"] += 1
        out[name]["tokens"] += tok
        if cat == "k":
            seen = digests.setdefault(owner, set())
            if key in seen:
                con["digest_repeats"]["calls"] += 1
                con["digest_repeats"]["tokens"] += tok
            seen.add(key)
        elif cat == "c" and owner in digests:
            con["sources_after_digest"]["calls"] += 1
            con["sources_after_digest"]["tokens"] += tok
            _bump(con["by_stage"], "stage", (stage_at(ts) if stage_at else None) or "?", tok)
            _bump(con["by_agent"], "agent", (owner_name(owner) if owner_name else None) or owner or "?", tok)
        elif cat == "q":
            _bump(gu["by_command"], "command", key or "?", tok)
            _bump(gu["by_stage"], "stage", (stage_at(ts) if stage_at else None) or "?", tok)
            _bump(gu["by_agent"], "agent", (owner_name(owner) if owner_name else None) or owner or "?", tok)
        if cat in ("r", "s", "g", "q"):
            out["navigation"]["calls"] += 1
            out["navigation"]["tokens"] += tok
        if cat == "r" and key:
            f = files.setdefault(key, {"file": key, "reads": 0, "tokens": 0, "owners": set()})
            if f["reads"]:
                out["rereads"]["calls"] += 1
                out["rereads"]["tokens"] += tok
            f["reads"] += 1
            f["tokens"] += tok
            f["owners"].add(owner)
    for k in ("by_stage", "by_agent"):
        con[k].sort(key=lambda r: (-r["tokens"], str(r.get("stage") or r.get("agent"))))
    for k, field in GRAPH_USAGE_LISTS:
        gu[k].sort(key=lambda r: (-r["calls"], -r["tokens"], str(r[field])))
    out["available"] = bool(rows)
    out["files"] = len(files)
    top = sorted(files.values(), key=lambda f: (-f["tokens"], f["file"]))[:READ_TOP_FILES]
    out["top_files"] = [{"file": f["file"], "reads": f["reads"], "tokens": f["tokens"], "agents": len(f["owners"])} for f in top]
    return out


def _merge_rows(acc, rows, field):
    """Adds the {field, calls, tokens} rows into the acc list (rows of the same name are summed)."""
    for r in rows or []:
        row = next((x for x in acc if x[field] == r.get(field)), None)
        if row is None:
            row = {field: r.get(field), "calls": 0, "tokens": 0}
            acc.append(row)
        row["calls"] += int(r.get("calls") or 0)
        row["tokens"] += int(r.get("tokens") or 0)


def _merge_reading(parts):
    """Adds up the code reading of the executions of the feature."""
    out = _reading_zero()
    files = {}
    for p in parts:
        if not p or not p.get("available"):
            continue
        out["available"] = True
        for k in list(NAV_CATS.values()) + ["navigation", "rereads"]:
            for m in ("calls", "tokens"):
                out[k][m] += int((p.get(k) or {}).get(m) or 0)
        con, pc = out["constitution"], p.get("constitution") or {}   # absent in a run from before the counter
        for k in ("digest_repeats", "sources_after_digest"):
            for m in ("calls", "tokens"):
                con[k][m] += int((pc.get(k) or {}).get(m) or 0)
        for k, field in (("by_stage", "stage"), ("by_agent", "agent")):
            _merge_rows(con[k], pc.get(k), field)
            con[k].sort(key=lambda r: (-r["tokens"], str(r[field])))
        gu, pg = out["graph_usage"], p.get("graph_usage") or {}   # absent in a run from before the counter
        for k, field in GRAPH_USAGE_LISTS:
            _merge_rows(gu[k], pg.get(k), field)
            gu[k].sort(key=lambda r: (-r["calls"], -r["tokens"], str(r[field])))
        out["files"] = max(out["files"], int(p.get("files") or 0))
        for f in p.get("top_files") or []:
            acc = files.setdefault(f.get("file"), {"file": f.get("file"), "reads": 0, "tokens": 0, "agents": 0})
            acc["reads"] += int(f.get("reads") or 0)
            acc["tokens"] += int(f.get("tokens") or 0)
            acc["agents"] = max(acc["agents"], int(f.get("agents") or 0))
    out["top_files"] = sorted(files.values(), key=lambda f: (-f["tokens"], f["file"]))[:READ_TOP_FILES]
    return out
# Background command (Bash/PowerShell with `run_in_background`, or sent to the background by the user): the
# tool response carries `backgroundTaskId` and the end arrives in a <task-notification> message with the same id.
TASK_NOTE_RE = re.compile(r"<task-notification>(.*?)</task-notification>", re.S)
NOTE_FIELDS = {k: re.compile(rf"<{k}>(.*?)</{k}>", re.S) for k in ("task-id", "tool-use-id", "output-file", "status", "summary")}
EXIT_CODE_RE = re.compile(r"exit code (-?\d+)", re.I)
BG_LAUNCH_RE = re.compile(r"(?:running in background|backgrounded by user) with ID: (\w+)", re.I)
# Servers and watchers do not end by themselves: in the background, they do not hold the waiting-for-the-user alert.
SERVER_RE = re.compile(r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:dev|start|serve|watch|preview)\b|\bdotnet\s+(?:run|watch)\b"
                       r"|\bdocker[- ]compose\b[^|;&]*\bup\b|\b(?:uvicorn|gunicorn|nodemon|http\.server|runserver)\b"
                       r"|\bflask\s+run\b|\bnext\s+dev\b|\bng\s+serve\b|\bvite\b|\btail\s+-f\b|--watch\b", re.I)
# Verdict printed by run_gate.py on the last line. It holds even with piped output (`| tail -4`): there the shell
# exit code is the one of the last command of the pipe, not the gate's.
GATE_RESULT_RE = re.compile(r"^run_gate: level=\S+ exit=\S+ .*?\bresult=(PASS|FAIL)\b", re.M)
COMMIT_LINE_RE = re.compile(r"^\[[^\]\n]*?\b([0-9a-f]{7,40})\]", re.M)  # `[branch abc1234] subject` printed by git commit
TASK_HASH_RE = re.compile(r"^\*{0,2}Hash\*{0,2}\s*:\s*`?([0-9a-fA-F]{7,40})`?\s*$", re.M | re.I)  # `**Hash**: abc1234` of a task
# Verifier checklist read by the main thread = inline Verifier (degraded mode, without a subagent).
VERIFIER_DOC_RE = re.compile(r"jarvis-dev[\\/]+references[\\/]+validate(?:-template)?\.md$", re.I)
# Events only the hooks write (the manual ones are prompt_summary, scope, mark, jev, bind, session): if none
# shows up, the hooks of this skill did not arrive - harness without hooks or the hook command failing.
HOOK_EVENT_TYPES = {"tool", "prompt", "stop", "sub_start", "sub_stop", "skill", "gate", "commit", "ask", "answer", "permission",
                    "usage"}
# Events that open a wait for the user: end of the turn (Stop), pending skill question (AskUserQuestion) and
# pending permission request - in the last two the turn does NOT end, so the Stop alone would not be enough.
WAIT_EVENTS = {"stop", "ask", "permission"}
HOOK_WAIT_S = 2.0           # how long a manual command waits for the async hooks before warning they did not arrive
# `cd <dir> &&` before the script: a relative --root counts from that directory, not from the session cwd.
CD_RE = re.compile(r"(?:^|&&|\|\||;)\s*cd\s+(\"[^\"]+\"|'[^']+'|\S+)")
MSYS_DRIVE_RE = re.compile(r"^/([a-zA-Z])(/.*)?$")
# Variable assigned with a literal in the command itself (`R="C:/repo"; cd "$R" && ... --root "$R"`; in PowerShell,
# `$R = "C:/repo"`): the skill usually passes the repository this way, and without resolving the variable the --root is not seen.
SHELL_ASSIGN_RE = re.compile(r"(?:^|[;&|\n(]|\bexport\s)\s*\$?([A-Za-z_]\w*)\s*=\s*(\"[^\"$`\n]*\"|'[^'\n]*'|[^\s;&|\"'$`()]+)")
SHELL_VAR_RE = re.compile(r"\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))")


# --------------------------------------------------------------------------- utilities

def now():
    return time.time()


def iso(ts, seconds=True):
    if ts is None:
        return None
    return datetime.datetime.fromtimestamp(ts).isoformat(timespec="seconds" if seconds else "minutes")


def parse_ts(value):
    """ISO timestamp of the transcript (UTC with Z) -> epoch."""
    if not value:
        return None
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _replace(tmp, path, tries=20):
    """os.replace with retries: on Windows it fails (PermissionError) while another process - a hook or the
    dashboard - is reading the destination. Without this the write was lost and the dashboard got stuck in the previous state."""
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == tries - 1:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            time.sleep(0.05)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    _replace(tmp, path)


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    _replace(tmp, path)


def read_jsonl(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                ln = ln.strip()
                if ln:
                    try:
                        out.append(json.loads(ln))
                    except ValueError:
                        continue
    except OSError:
        pass
    return out


def append_jsonl(path, records):
    if not records:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


class FileLock:
    """Lock between processes through an exclusive file. A stale lock (> stale s) is discarded."""

    def __init__(self, path, timeout=2.0, stale=15.0):
        self.path, self.timeout, self.stale = path, timeout, stale
        self.acquired = False

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        deadline = now() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                self.acquired = True
                return self
            except FileExistsError:
                try:
                    if now() - os.path.getmtime(self.path) > self.stale:
                        os.remove(self.path)
                        continue
                except OSError:
                    continue
                if now() > deadline:
                    return self  # goes on without the lock: a duplicated record is better than a stuck hook
                time.sleep(0.02)

    def __exit__(self, *exc):
        if self.acquired:
            try:
                os.remove(self.path)
            except OSError:
                pass
        return False


def fmt_dur(seconds):
    if seconds is None:
        return "-"
    s = int(round(seconds))
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m}m{s:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}m"


def fmt_tok(n):
    if n is None:
        return "n/a"
    if n < 1000:
        return str(int(n))
    if n < 1_000_000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return f"{n / 1_000_000:.2f}M"


def zero_tokens():
    return {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cache_write_1h": 0, "total": 0, "messages": 0}


def add_tokens(acc, rec):
    acc["input"] += rec[1]
    acc["output"] += rec[2]
    acc["cache_read"] += rec[3]
    acc["cache_write"] += rec[4]
    acc["cache_write_1h"] = acc.get("cache_write_1h", 0) + (rec[6] if len(rec) > 6 and isinstance(rec[6], int) else 0)
    acc["total"] += rec[1] + rec[2] + rec[3] + rec[4]
    acc["messages"] += 1


def normalize_stage(name):
    return STAGE_ALIASES.get((name or "").strip().lower())


def normalize_profile(name):
    """Run profile as the user writes it (English or Portuguese alias, any case) -> `full` | `quick` | `docs`; None if unknown."""
    return PROFILE_ALIASES.get(str(name or "").strip().lower())


def profile_of(data):
    """Profile of a run from its statistics or history entry: `full` for everything written before the field existed."""
    return normalize_profile((data or {}).get("profile")) or DEFAULT_PROFILE


def normalize_scope(name):
    return SCOPE_ALIASES.get((name or "").strip().lower())


# ---- JSON written before the English values (legacy): old Portuguese value -> English value.
# This is the ONLY place the legacy values are converted: english_values() runs whenever stats.py (and the dashboard server)
# loads a stored statistics JSON - executions, aggregates, lanes, history, general summary - and at the entry of render_md.
# The dashboard page therefore only receives English values (its comparisons still accept both spellings).
LEGACY_VALUES = {
    # feature / subagent status and end reason
    "concluída": DONE, "concluído": DONE, "em andamento": IN_PROGRESS, "ociosa": IDLE,
    # stage and task labels
    "Finalizada": "Completed", "Finalizado": "Completed", "Em execução": "Running", "Na fila": "Queued", "Pulada": "Skipped",
    "Concluída": "Completed", "Entre etapas": "Between stages",
    # scope and where it came from
    "Pequeno": "Small", "Médio": "Medium", "Grande": "Large", "Complexo": "Complex",
    "informado": "declared", "inferido pelo tasks.md": "inferred from tasks.md",
    # forecast / progress basis, gate stage
    "estimativa inicial": "initial estimate", "estimativa inicial (sem histórico)": "initial estimate (no history)",
    "sem etapa": "no stage",
    # models
    "principal": "main", "desconhecido": "unknown",
    # artifacts (name and group)
    "Validação final": "Final validation", "Testes QA": "QA tests", "Decisões": "Decisions", "Testes manuais": "Manual tests",
    "Estatísticas": "Statistics", "State (decisões e handoff)": "State (decisions and handoff)", "Lições": "Lessons",
    "Memória": "Memory",
    # multi-system mode
    "Orquestração": "Orchestration", "nova execução": NEW_EXECUTION,
    "5 min, salvo os tokens que o transcript informa como cache de 1 h":
        "5 min, except the tokens the transcript reports as 1 h cache",
    "prefixo": "prefix", "agente comum": "shared agent", "vários sistemas": "several systems", "caminhos": "paths",
    "descrição": "description", "sem sinal": "no signal",
}
LEGACY_PATTERNS = [  # values with a variable part
    (re.compile(r"^histórico \((\d+) feature\(s\)\)$"), r"history (\1 feature(s))"),
    (re.compile(r"^histórico \((\d+) execuç(?:ão|ões) anteriores\)$"), r"history (\1 previous run(s))"),
    (re.compile(r"^média dos (\d+) sistemas$"), r"average of the \1 systems"),
]
LEGACY_KEY_PATTERNS = {  # only under these keys
    "phase": [(re.compile(r"^Fase (\d+)"), r"Phase \1")],
    "errors": [(re.compile(r"^orquestração "), "orchestration ")],
}
# Keys whose string value (or list of strings) may hold one of the values above.
LEGACY_KEYS = {"status", "status_label", "scope", "scope_source", "scope_used", "superseded_by", "ended_reason", "basis",
               "phase", "name", "group", "owners", "lane_by", "stage", "project", "errors", "cache_write_basis"}
VERSION_SUFFIX_RE = re.compile(r"^(.*) (v\d+)$")  # "Estatísticas v2": the artifact name of one execution


def legacy_value(value, key=None):
    """English value of an old Portuguese one (LEGACY_VALUES, with the ` vN` of an artifact kept); others unchanged."""
    if not isinstance(value, str):
        return value
    if value in LEGACY_VALUES:
        return LEGACY_VALUES[value]
    m = VERSION_SUFFIX_RE.match(value)
    if m and m.group(1) in LEGACY_VALUES:
        return f"{LEGACY_VALUES[m.group(1)]} {m.group(2)}"
    for rx, repl in LEGACY_PATTERNS + LEGACY_KEY_PATTERNS.get(key, []):
        if rx.match(value):
            return rx.sub(repl, value)
    return value


def english_values(data):
    """A stored statistics JSON (execution, aggregate, lane, general summary, history or dashboard state) with the
    Portuguese values written before converted to English (LEGACY_VALUES). New data passes through unchanged."""
    if isinstance(data, list):
        return [english_values(x) for x in data]
    if not isinstance(data, dict):
        return data
    out = {}
    for k, v in data.items():
        if k in LEGACY_KEYS and isinstance(v, str):
            out[k] = legacy_value(v, k)
        elif k in LEGACY_KEYS and isinstance(v, list) and all(isinstance(x, str) for x in v):
            out[k] = [legacy_value(x, k) for x in v]
        else:
            out[k] = english_values(v)
    return out


def read_stats(path, default=None):
    """read_json of a stored statistics JSON, with the legacy values converted (english_values)."""
    data = read_json(path, default)
    return english_values(data) if data is not None else data


def _owner_order(owner):
    """Sort key of the owners of a model: the main thread ("main") keeps the place it had as "principal"."""
    return "principal" if owner == "main" else owner


def is_done(status):
    """Feature (or lane) finished? Accepts the English value and the legacy Portuguese one."""
    return legacy_value(status) == DONE


# --------------------------------------------------------------------------- locations

class Store:
    """Where the statistics files live: a SINGLE directory (`dir`), indexed by session, plus the artifacts base.

    `dir` comes from JARVIS_STATS_DIR, else from `stats.dir` of the configuration file, else <base>/.stats. The `base`
    (default artifacts directory) is still used to resolve projects without a company.
    """

    def __init__(self, base, stats_dir=None):
        self.base = os.path.abspath(base)
        self.dir = os.path.abspath(stats_dir) if stats_dir else os.path.join(self.base, ".stats")
        self.sessions = os.path.join(self.dir, "sessions")
        self.tasks = os.path.join(self.dir, TASKS_DIRNAME)
        self.cache = os.path.join(self.dir, "cache")
        self.locks = os.path.join(self.dir, "locks")
        self.history = os.path.join(self.dir, "history.json")
        self.dashboard = os.path.join(self.dir, "dashboard.json")
        self.errors = os.path.join(self.dir, "errors.log")

    @classmethod
    def from_env(cls, base=None, stats_dir=None):
        base = base or jarvis_paths.default_base()
        if not base:
            return None
        return cls(base, stats_dir or jarvis_paths.stats_dir(base))

    def session_state(self, sid):
        return os.path.join(self.sessions, f"{_safe(sid)}.json")

    def session_events(self, sid):
        """The session event file - all its flows, before and after the ID_Task."""
        return os.path.join(self.sessions, f"{_safe(sid)}.events.jsonl")

    pending_events = session_events  # old name: the "provisional" events live in the same file

    def pending_stats(self, sid):
        """Provisional flow: the session without an ID_Task yet."""
        return os.path.join(self.sessions, f"{_safe(sid)}.statistics.json")

    def flow_stats(self, sid, project, task):
        """Session × feature flow (legacy, older than the executions)."""
        return os.path.join(self.sessions, f"{_safe(sid)}.{_safe(project)}.{_safe(task)}.statistics.json")

    def exec_stats(self, sid, project, task, n):
        """Flow = execution N of the skill on this feature (one invocation, in one session): what the dashboard shows."""
        return os.path.join(self.sessions, f"{_safe(sid)}.{_safe(project)}.{_safe(task)}.v{int(n)}.statistics.json")

    def orch_stats(self, sid, ex):
        """Multi-system mode: the ORCHESTRATION flow of the execution `ex` (main thread + shared subagents)."""
        return os.path.join(self.sessions, f"{_safe(sid)}.orquestracao.{_safe(str(ex).split('#')[-1])}.statistics.json")

    def lock(self, key):
        return FileLock(os.path.join(self.locks, hashlib.sha1(key.encode("utf-8")).hexdigest()[:16] + ".lock"))

    def cache_file(self, transcript):
        return os.path.join(self.cache, hashlib.sha1(os.path.normcase(transcript).encode("utf-8")).hexdigest()[:20] + ".json")

    def log_error(self, where, exc):
        import traceback
        try:
            os.makedirs(self.dir, exist_ok=True)
            with open(self.errors, "a", encoding="utf-8") as f:
                f.write(f"{iso(now())} [{where}] {exc!r}\n{traceback.format_exc(limit=4)}\n")
        except OSError:
            pass


def _safe(name):
    return re.sub(r"[^\w.-]", "_", str(name))[:120]


class Target:
    """A FLOW = one EXECUTION of the skill on a feature (or the execution without an ID_Task yet), read from the
    session event file.

    Each invocation of the skill is an execution (`ex` = <sid>#<k>, opened by `stats.py start` or by the hooks), with a
    number N per ID_Task (Plan/<ID_Task>/executions.json - the same N as the _vN suffix of the documents). Flow key:
    `<Project>/<ID_Task>#v<N>`; numbers in sessions/<sid>.<Project>.<ID_Task>.v<N>.statistics.json and, readable,
    in Resume/<ID_Task>/statistics_vN.md/.json. Flows older than the executions (without `ex`) stay as
    session × feature (`<Project>/<ID_Task>#<sid>`). The feature aggregate (statistics.json/.md) adds them all up.
    """

    def __init__(self, store, project=None, project_dir=None, task=None, sid=None, ex=None, n=None, orch=False):
        self.store, self.project, self.project_dir, self.task = store, project, project_dir, task
        self.sid = sid or "manual"
        self.ex, self.n = ex, (int(n) if n else None)
        self.orch = bool(orch and ex)
        self.events = store.session_events(self.sid)
        self.md = self.resume_json = None  # execution: Resume/<ID_Task>/statistics_vN.*; the .md without suffix is the aggregate
        if self.orch:  # multi-system mode: the orchestration of the execution (general dashboard), without a feature of its own
            self.task, self.n = None, None
            self.dir = store.sessions
            self.tk = None
            self.json = store.orch_stats(self.sid, ex)
            self.task_key = None
            self.key = f"orquestracao/{ex}"
        elif task and self.ex and self.n:
            self.dir = task_dir_of(project_dir, task)
            self.tk = f"{project}/{task}"
            self.json = store.exec_stats(self.sid, project, task, self.n)
            self.task_key = self.tk
            self.key = f"{self.tk}#v{self.n}"
            self.md = os.path.join(self.dir, f"statistics_v{self.n}.md")
            self.resume_json = os.path.join(self.dir, f"statistics_v{self.n}.json")
        elif task:
            self.dir = task_dir_of(project_dir, task)
            self.tk = f"{project}/{task}"
            self.json = store.flow_stats(self.sid, project, task)
            self.task_key = self.tk
            self.key = f"{self.tk}#{self.sid}"
        else:
            self.dir = store.sessions
            self.tk = None
            self.json = store.pending_stats(self.sid)
            self.task_key = None
            self.key = f"sessao/{self.sid}"

    def lock(self):
        return self.store.lock(f"sessao/{self.sid}")  # one writer per session file


def task_dir_of(project_dir, task):
    return os.path.join(project_dir, jarvis_paths.RESUME, jarvis_paths._sanitize(task))


def _exec_flow_events(all_events, target):
    """flow_events() of an execution: only the events with its `ex`; the ones before the first `bind` of the execution (the
    Constitution) belong to the first feature bound in it. The flow ends when the session moves on to another
    feature or opens another execution."""
    in_ex = [e for e in all_events if e.get("ex") == target.ex]
    binds = [e for e in in_ex if e.get("t") == "bind" and e.get("tk")]
    first_tk = binds[0]["tk"] if binds else None
    if target.tk is None:
        mine, first_flow = ([] if first_tk else in_ex), True
    else:
        first_flow = first_tk == target.tk
        mine = [e for e in in_ex if e.get("tk") == target.tk or (e.get("tk") is None and first_flow)]
    if not mine:
        return mine, None, None, first_flow
    last_ts = max((e.get("ts") or 0) for e in mine)
    later = [e for e in all_events if (e.get("ts") or 0) > last_ts
             and (e.get("ex") not in (None, target.ex) or (e.get("ex") == target.ex and e.get("tk") not in (None, target.tk)))]
    if not later:
        return mine, None, None, first_flow
    nxt = min(later, key=lambda e: e.get("ts") or 0)
    return mine, nxt.get("ts"), (nxt.get("tk") if nxt.get("ex") == target.ex else NEW_EXECUTION), first_flow


def _lane_flow_events(all_events, target):
    """Multi-system mode: all the events of the execution (except the `bind` ones) - consolidate separates what belongs to
    each lane after reading the transcripts (the command of each gate and the system of each subagent). The lanes run in
    parallel: none supersedes the other; the flow only ends when the session opens another execution."""
    in_ex = [e for e in all_events if e.get("ex") == target.ex and e.get("t") != "bind"]
    if not in_ex:
        return in_ex, None, None, True
    last_ts = max((e.get("ts") or 0) for e in in_ex)
    later = [e for e in all_events if (e.get("ts") or 0) > last_ts and e.get("ex") not in (None, target.ex)]
    if not later:
        return in_ex, None, None, True
    return in_ex, min(later, key=lambda e: e.get("ts") or 0).get("ts"), NEW_EXECUTION, True


def flow_events(all_events, target):
    """(events of the flow, moment the session moved on to another feature or None, next feature or None, is it the 1st flow?).

    Inside the session file, each event carries the `tk` (<Project>/<ID_Task>) of the feature in force when it was
    written. The ones before the first `bind` have no `tk` and belong to the FIRST feature of the session - the
    Constitution happens before the ID_Task exists. The provisional flow (without a feature) only exists while the
    session has made no `bind`.
    """
    if target.ex:
        lanes = exec_lanes(all_events, target.ex)
        if lanes and (target.orch or target.tk in lane_keys(lanes)):
            return _lane_flow_events(all_events, target)
        if target.orch:
            return [], None, None, True
        return _exec_flow_events(all_events, target)
    all_events = [e for e in all_events if not e.get("ex")]  # legacy: only the events older than the executions
    binds = [e for e in all_events if e.get("t") == "bind" and e.get("tk")]
    first_tk = binds[0]["tk"] if binds else None
    if target.tk is None:
        return ([] if first_tk else list(all_events)), None, first_tk, True
    first_flow = first_tk == target.tk  # the first flow of the session inherits what came before the bind (and the start slack)
    mine = [e for e in all_events if e.get("tk") == target.tk or (e.get("tk") is None and first_flow)]
    last_ts = max((e.get("ts") or 0) for e in mine) if mine else 0
    later = [e for e in all_events if (e.get("ts") or 0) > last_ts and e.get("tk") not in (None, target.tk)]
    if not later:
        return mine, None, None, first_flow
    nxt = min(later, key=lambda e: e.get("ts") or 0)
    return mine, nxt.get("ts"), nxt.get("tk"), first_flow


# --------------------------------------------------------------------------- index feature -> sessions

def index_path(store, project, project_dir, task, company=None):
    """<stats>/tasks/<Company>/<Project>/<ID_Task>.json (the company comes from the configuration file through project_dir)."""
    company = company or company_for(project_dir) or "sem-empresa"
    return os.path.join(store.tasks, _safe(company), _safe(project), f"{_safe(jarvis_paths._sanitize(task))}.json")


def index_add(store, project, project_dir, task, sid, ts=None, company=None, ex=None, n=None):
    """Records the execution (or, in the legacy model, the session) among the ones that went through the feature (basis of the aggregate and of the resumption)."""
    path = index_path(store, project, project_dir, task, company)
    with store.lock("index:" + path):
        idx = read_json(path) or {"project": project, "task": task, "sessions": {}}
        idx.update(project=project, project_dir=project_dir, task=task, company=company or company_for(project_dir))
        if ex:
            idx.setdefault("execucoes", {}).setdefault(ex, {"sid": sid, "n": n, "ts": iso(ts or now())})
        else:
            idx.setdefault("sessions", {}).setdefault(sid, iso(ts or now()))
        write_json(path, idx)


def index_sessions(store, project, project_dir, task):
    """Sessions that went through the feature: the index; without it, the `bind` events of the session files (slower)."""
    idx = read_json(index_path(store, project, project_dir, task)) or {}
    sids = list((idx.get("sessions") or {}).keys())
    if sids:
        return sids
    import glob
    want = os.path.normcase(os.path.abspath(project_dir or ""))
    out = []
    for path in sorted(glob.glob(os.path.join(glob.escape(store.sessions), "*.events.jsonl"))):
        for e in read_jsonl(path):
            if (e.get("t") == "bind" and e.get("task") == task and not e.get("ex")
                    and os.path.normcase(os.path.abspath(e.get("project_dir") or "")) == want):
                out.append(os.path.basename(path)[:-len(".events.jsonl")])
                break
    return out


def task_targets(store, project, project_dir, task):
    """One flow (Target) per execution of the feature (Plan/<ID_Task>/executions.json, completed by the index) and, in the
    legacy model, per session older than the executions. Executions without an event file (e.g. the "legado" execution of
    the migration, or documents written without statistics) do not become a flow."""
    out = [Target(store, project, project_dir, task, sid) for sid in index_sessions(store, project, project_dir, task)]
    execs = {}
    reg = jarvis_paths.read_executions(os.path.join(project_dir or "", jarvis_paths.PLAN, jarvis_paths._sanitize(task)))
    for e in reg.get("execucoes") or []:
        if e.get("ex") and e.get("n"):
            execs[e["ex"]] = (e.get("sid") or e["ex"].split("#")[0], e["n"])
            for alias in e.get("aliases") or []:  # other sessions of the same jarvis-sdlc run: same N
                if alias.get("ex"):
                    execs[alias["ex"]] = (alias.get("sid") or alias["ex"].split("#")[0], e["n"])
    for ex, v in ((read_json(index_path(store, project, project_dir, task)) or {}).get("execucoes") or {}).items():
        if ex not in execs and v.get("n"):
            execs[ex] = (v.get("sid") or ex.split("#")[0], v["n"])
    for ex, (sid, n) in sorted(execs.items(), key=lambda kv: kv[1][1]):
        if os.path.exists(store.session_events(sid)):
            out.append(Target(store, project, project_dir, task, sid, ex=ex, n=n))
    return out


def legacy_execution(project_dir, task):
    """N under which the flows older than the executions show up (the "legado" execution created by the migration; else None)."""
    reg = jarvis_paths.read_executions(os.path.join(project_dir or "", jarvis_paths.PLAN, jarvis_paths._sanitize(task)))
    return next((int(e["n"]) for e in reg.get("execucoes") or [] if e.get("ex") == "legado" and e.get("n")), None)


def inherited_stages(target, before_ts):
    """Stages finished by OTHER sessions of the same feature before this one started (resumption): the timeline of this
    session starts from them, instead of marking them as skipped."""
    if not target.task:
        return set()
    done = set()
    for other in task_targets(target.store, target.project, target.project_dir, target.task):
        if other.key == target.key:  # another execution (same session or not) also hands on what it finished before
            continue
        for step in (read_json(other.json) or {}).get("steps") or []:
            end = step.get("end_ts") if step.get("end_ts") is not None else step.get("start_ts")
            if step.get("status") in ("done", "inline") and end is not None and end <= before_ts:
                done.add(step["key"])
    return done


# --------------------------------------------------------------------------- commands

def _tokens(args):
    try:
        return shlex.split(args.replace("\\", "/"), posix=True)
    except ValueError:
        return args.replace("\\", "/").split()


def _id_from_token(tok):
    tok = tok.strip().strip("\"'")
    if "/" in tok or tok.endswith(".md"):
        p = tok.rstrip("/")
        if p.endswith(".md"):
            p = os.path.dirname(p)
        tok = os.path.basename(p)
    return tok if tok and ID_RE.match(tok) else None


def _positional(args):
    toks, skip = _tokens(args), False
    for t in toks:
        if skip:
            skip = False
            continue
        if t.startswith("-"):
            skip = t in VALUE_OPTS
            continue
        return t
    return None


def _opt(args, name):
    toks = _tokens(args)
    for i, t in enumerate(toks):
        if t == name and i + 1 < len(toks):
            return toks[i + 1]
        if t.startswith(name + "="):
            return t.split("=", 1)[1]
    return None


# A gate, commit or `jarvis_paths --task` only counts when it is EXECUTED: the program of a command segment is the
# Python interpreter (or the script itself) with the script of this skill as the first argument, or `git commit`.
# Quoting the name is not a signal - `grep`/`sed`/`cat` on run_gate.py, `printf`/`echo` with the text, heredoc body.
# (If the mention counted, a `grep` on run_gate.py during Tasks would open a false Execute and Tasks would become "Pulada".)
PY_PROG_RE = re.compile(r"^(?:python(?:\d+(?:\.\d+)*)?|py)(?:\.exe)?$", re.IGNORECASE)
PY_VALUE_FLAGS = {"-X", "-W", "-Q"}
UV_VALUE_FLAGS = {"--with", "--python", "-p", "--project", "--directory", "--package", "--group", "--extra", "--env-file"}
GIT_VALUE_FLAGS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
CMD_PREFIXES = {"time", "exec", "nohup", "command", "builtin", "env", "sudo", "call",
                "if", "then", "else", "elif", "do", "while", "until", "!", "{"}
# With RTK on, the skill hook rewrites `git commit ...` to `rtk git commit ...`: the `rtk` (with a path or .exe)
# is just a prefix - what the segment executes is the command that follows.
RTK_PROGS = {"rtk", "rtk.exe"}
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_]\w*=")
REDIRECT_RE = re.compile(r"^\d*(?:>>?|<<?<?|>&|<&)(.*)$")
HEREDOC_RE = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][\w.-]*)\1")
SEGMENT_SEPS = set(";&|\n()`")


def _strip_heredocs(command):
    """Removes the body of the heredocs (<<EOF ... EOF): it is data (text, inline script), not a command."""
    lines, out, i = command.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for m in HEREDOC_RE.finditer(line):
            while i < len(lines) and lines[i].strip() != m.group(2):
                i += 1
            i += 1  # the delimiter line
    return "\n".join(out)


def _segments(command):
    """Simple segments of the command: split by ; & | && || ( ) ` and line break OUTSIDE quotes.
    The `&` also covers the PowerShell call operator (`& python ...`)."""
    text = _strip_heredocs((command or "").replace("\\\r\n", " ").replace("\\\n", " "))
    segs, buf, quote, i = [], [], None, 0
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\" and quote == '"' and text[i + 1:i + 2] in ('"', "\\", "$", "`"):
                buf.append(text[i:i + 2])
                i += 2
                continue
            if c == quote:
                quote = None
            buf.append(c)
        elif c in "\"'":
            quote = c
            buf.append(c)
        elif c == "\\" and text[i + 1:i + 2] in ('"', "'", "\\", " "):
            buf.append(text[i:i + 2])
            i += 2
            continue
        elif c in SEGMENT_SEPS:
            segs.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    segs.append("".join(buf))
    return [s for s in (x.strip() for x in segs) if s]


def _seg_tokens(seg):
    """Words of a segment, without the redirections (`> file`, `2>`, `<<'EOF'`). Windows paths become `/`."""
    s = re.sub(r"\\(?![\"'\\$`])", "/", seg)
    try:
        toks = shlex.split(s, posix=True)
    except ValueError:
        toks = s.split()
    out, skip = [], False
    for t in toks:
        if skip:
            skip = False
            continue
        m = REDIRECT_RE.match(t)
        if m:
            skip = not m.group(1)  # `>` alone: the next word is the file
            continue
        out.append(t)
    return out


def _base(tok):
    return tok.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()


def _invocation(toks):
    """What the segment EXECUTES: ("run_gate", arguments) for a script of this skill, ("git-commit", arguments) for
    `git commit`, None for the rest (grep, cat, sed, printf, echo, python -c/-m, other programs)."""
    i, n = 0, len(toks)
    while i < n and (ENV_ASSIGN_RE.match(toks[i]) or toks[i].lower() in CMD_PREFIXES or _base(toks[i]) in RTK_PROGS):
        i += 1
    if i >= n:
        return None
    prog = _base(toks[i])
    if prog in ("uv", "uv.exe") and i + 1 < n and toks[i + 1] == "run":
        i += 2
        while i < n and toks[i].startswith("-"):
            i += 2 if toks[i] in UV_VALUE_FLAGS else 1
        if i >= n:
            return None
        prog = _base(toks[i])
    if PY_PROG_RE.match(prog):
        i += 1
        while i < n and toks[i].startswith("-") and toks[i] != "-":
            if toks[i] in ("-c", "-m"):
                return None
            i += 2 if toks[i] in PY_VALUE_FLAGS else 1
        if i >= n:
            return None
        prog = _base(toks[i])
    if prog in ("git", "git.exe"):
        i += 1
        while i < n and toks[i].startswith("-"):
            i += 2 if toks[i] in GIT_VALUE_FLAGS else 1
        return ("git-commit", toks[i + 1:]) if i < n and toks[i] == "commit" else None
    name = prog[:-3] if prog.endswith(".py") else None
    return (name, toks[i + 1:]) if name in SKILL_SCRIPTS else None


def invocations(command):
    """Scripts of this skill and `git commit` the command executes, in order: [(name, arguments)]."""
    out = []
    for seg in _segments(command):
        inv = _invocation(_seg_tokens(seg))
        if inv:
            out.append(inv)
    return out


def _join(toks):
    return " ".join(shlex.quote(t) for t in toks)


def classify(command):
    """Gates and commits the command EXECUTES (not the ones it only mentions), in the order they appear."""
    found = []
    for script, rest in invocations(command):
        if script == "git-commit":
            if "--amend" not in rest and "--dry-run" not in rest:
                found.append({"t": "commit"})
            continue
        if script not in GATE_SCRIPTS or (script == "run_gate" and "--dry-run" in rest):
            continue  # jarvis_paths is not a gate; run_gate --dry-run neither executes nor records
        args = _join(rest)
        g = {"t": "gate", "script": script, "cp": "--checkpoint" in rest, "planmode": "--plan" in rest}
        if script == "validate_constitution":
            jira = _opt(args, "--jira") or _opt(args, "--card")
            g["target"] = _id_from_token(jira) if jira else None
        elif script in ("validate_spec", "validate_plan", "validate_tasks", "validate_state", "validate_validation", "validate_resume"):
            pos = _positional(args)
            g["target"] = _id_from_token(pos) if pos else None
        elif script == "run_gate":  # run_gate.py <ID_Task> --level check|quick|full|build|sensor|red: Execute gate
            pos = _positional(args)
            g["target"] = _id_from_token(pos) if pos else None
            g["level"] = (_opt(args, "--level") or "").strip("\"'").lower() or None
        if script == "validate_validation":  # --no-chain: check in the middle of the rounds, does not close the stage
            g["nochain"] = "--no-chain" in rest
        if script in ("run_gate", "check_commit"):  # --task T[N]: the task running on the dashboard
            tk = (_opt(args, "--task") or "").strip("\"'").upper()
            g["task"] = tk if re.match(r"^T\d+$", tk) else None
        found.append(g)
    return found


def _paths_task(command):
    """ID_Task of a `jarvis_paths.py --task <ID>` EXECUTED in the command (quoted in a grep does not count)."""
    for script, rest in invocations(command):
        if script == "jarvis_paths":
            v = _opt(_join(rest), "--task")
            if v:
                return _id_from_token(v)
    return None


BOGUS_TASK_RE = re.compile(r"^(T\d+|.*\.(py|md|json|jsonl|txt|go|ts|js|cs))$", re.IGNORECASE)


def known_task(st, task, command):
    """May the ID_Task revealed by the command switch the feature of the session? `jarvis_paths.py --task` (which creates
    the folder) always may; the target of a validator only when the feature already exists in the artifacts (Plan/<ID> or the
    card). Never a task number (T3) nor a file name - they used to split the statistics of the real feature into false flows."""
    if not task or BOGUS_TASK_RE.match(task):
        return False
    if _paths_task(command):
        return True
    pd = st.get("project_dir")
    if not pd:
        return False
    return (os.path.isdir(os.path.join(pd, jarvis_paths.PLAN, jarvis_paths._sanitize(task)))
            or os.path.isfile(os.path.join(pd, jarvis_paths.CONSTITUTION, jarvis_paths.JIRA, jarvis_paths.jira_filename(task))))


def task_from_command(command):
    """ID_Task the command reveals when it EXECUTES: jarvis_paths --task, target of a validator or --jira."""
    if not command or STATS_CMD_RE.search(command):
        return None
    task = _paths_task(command)
    if task:
        return task
    for g in classify(command):
        if g.get("target"):
            return g["target"]
    return None


def gate_effect(ev):
    """(stage signalled, stage closed) of a gate/commit event."""
    t, ok = ev.get("t"), ev.get("ok", True)
    if t == "commit":
        return "execute", None
    s = ev.get("script")
    if s == "validate_constitution":
        return "constitution", (None if ev.get("planmode") or not ok else "constitution")
    if s == "validate_jira":
        return "constitution", None
    if s in ("validate_spec", "validate_plan", "validate_tasks"):
        stage = {"validate_spec": "specify", "validate_plan": "plan", "validate_tasks": "tasks"}[s]
        return stage, (stage if ev.get("cp") and ok else None)
    if s in ("check_commit", "run_gate"):
        return "execute", None  # Execute in progress (atomic commit / Quick-Full-Build gate); does not close a stage
    if s == "validate_state":
        return None, ("verifier" if ok else None)
    if s == "validate_validation":
        return "validation", ("validation" if ok and not ev.get("nochain") else None)
    if s == "validate_resume":
        return "resume", ("resume" if ok else None)
    return None, None


def gate_strength(ev):
    """Does the gate prove the Execute (or later) has started? run_gate/check_commit only with --task T[N] (the task cycle);
    validate_state/validate_validation/validate_resume only with the feature ID. Without that it is a weak signal: before Tasks
    is approved, the timeline ignores it (Timeline._held). The gates up to Tasks do not go through this guard."""
    s = ev.get("script")
    if s in ("run_gate", "check_commit"):
        return bool(ev.get("task"))
    if s in ("validate_state", "validate_validation", "validate_resume"):
        return bool(ev.get("target"))
    return True


def agent_stage(agent_type):
    a = (agent_type or "").lower()
    for needle, stage in AGENT_STAGE:
        if needle in a:
            return stage
    return None


def custom_stage(name):
    """Internal stage of a custom agent (execute, validation, resume) from a name or alias; None when not accepted."""
    stage = normalize_stage(name)
    return stage if stage in CUSTOM_STAGES else None


def custom_desc(desc):
    """(stage, name) of a custom-agent subagent from its description (`[custom] Execute - acme-standards`); None otherwise."""
    m = CUSTOM_DESC_RE.search(str(desc or ""))
    if not m:
        return None
    stage = custom_stage(m.group(1))
    return (stage, m.group(2).strip() or None) if stage else None


def guardrail_stage(name):
    """Internal stage of a guardrail check (every stage but the Verifier) from a name or alias; None when not accepted."""
    stage = normalize_stage(name)
    return stage if stage in GUARDRAIL_STAGES else None


def guardrail_desc(desc):
    """(stage, name) of a guardrail subagent from its description (`[guardrail] Specify - acme-guardrails`); None otherwise."""
    m = GUARDRAIL_DESC_RE.search(str(desc or ""))
    if not m:
        return None
    stage = guardrail_stage(m.group(1))
    return (stage, m.group(2).strip() or None) if stage else None


def _custom_key(name):
    return re.sub(r"[^a-z0-9]+", "", str(name or "").lower())


def custom_agent_runs(events, agents, finished=None, kind="custom_agent"):
    """Runs of the company's custom agents in the flow: the `custom_agent` events (`stats.py custom-agent`, start and end
    with the result) matched to the `[custom]` subagents (tokens and duration). A run without a subagent was executed
    inline by the orchestrator (harness without subagents); a subagent without events still appears, with no result.
    `kind="guardrail"`: the same for the guardrail checks (`stats.py guardrail` events and `[guardrail]` subagents)."""
    runs = []
    agents = {k: a for k, a in agents.items() if a.get("extra_kind", "custom_agent") == kind}
    for e in events:
        if e.get("t") != kind:
            continue
        stage, name = e.get("stage"), e.get("agent")
        if e.get("phase") == "start":
            runs.append({"stage": stage, "name": name, "path": e.get("path"), "start_ts": e.get("ts"), "end_ts": None,
                         "result": None, "report": e.get("report"), "aid": None, "sid": e.get("sid")})
            continue
        r = next((r for r in reversed(runs) if r["end_ts"] is None and r["stage"] == stage
                  and _custom_key(r["name"]) == _custom_key(name)), None)
        if r is None:
            r = {"stage": stage, "name": name, "path": e.get("path"), "start_ts": None, "end_ts": None, "result": None,
                 "report": None, "aid": None, "sid": e.get("sid")}
            runs.append(r)
        r.update(end_ts=e.get("ts"), result=e.get("result"), report=e.get("report") or r["report"],
                 path=e.get("path") or r["path"])
    for a in sorted((a for a in agents.values() if a.get("custom_stage")), key=lambda a: a.get("start") or 0):
        r = next((r for r in runs if r["aid"] is None and r["stage"] == a["custom_stage"] and r["result"] != "MISSING"
                  and (not a.get("custom") or _custom_key(r["name"]) == _custom_key(a["custom"]))
                  and (r["end_ts"] is None or r["end_ts"] >= (a.get("start") or 0) - 5)), None)
        if r is None:
            r = {"stage": a["custom_stage"], "name": a.get("custom"), "path": None, "start_ts": None, "end_ts": None,
                 "result": None, "report": None, "aid": None, "sid": a.get("sid")}
            runs.append(r)
        r["aid"], r["tokens"] = a["id"], a["tokens"]
        r["name"] = r["name"] or a.get("custom")
        if a.get("start"):
            r["start_ts"] = min(r["start_ts"] or a["start"], a["start"])
        if r["end_ts"] is None and (a.get("ended") or finished):
            r["end_ts"] = a.get("last") or a.get("start")
    out = []
    for r in runs:
        start, end = r["start_ts"], r["end_ts"]
        done = r["result"] is not None or end is not None or bool(finished)
        out.append({
            "stage": r["stage"], "stage_name": STAGE_NAMES.get(r["stage"], r["stage"]),
            "name": r["name"] or "-", "path": r["path"], "report": r["report"],
            "result": r["result"], "status": DONE if done else IN_PROGRESS,
            "mode": "subagent" if r["aid"] else "inline", "agent_id": r["aid"], "sid": r["sid"],
            "start": iso(start), "end": iso(end), "start_ts": start, "end_ts": end,
            "duration_s": round(end - start, 1) if start and end else None,
            "tokens": r.get("tokens"),
        })
    out.sort(key=lambda r: (r["start_ts"] or r["end_ts"] or 0))
    return out


# --------------------------------------------------------------------------- transcripts

def text_of(content):
    """Text of a transcript content: string or list of {type: text} blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def tool_output(resp):
    """Output of a shell tool: `tool_response` of the hook or `toolUseResult` of the transcript."""
    if isinstance(resp, dict):
        return "\n".join(str(resp.get(k) or "") for k in ("stdout", "stderr", "output"))
    return text_of(resp)


def background_id(resp, output=""):
    """Task id when the tool went to the background (the result arrives later, in a <task-notification>)."""
    if isinstance(resp, dict) and resp.get("backgroundTaskId"):
        return str(resp["backgroundTaskId"])
    m = BG_LAUNCH_RE.search(output or "")
    return m.group(1) if m else None


def gate_verdicts(output):
    """`result=PASS|FAIL` verdicts of each run_gate.py run in the output, in order (True = PASS)."""
    return [v == "PASS" for v in GATE_RESULT_RE.findall(output or "")]


def apply_gate_verdicts(gates, verdicts):
    """The `ok` of each run_gate becomes the verdict printed by the script itself: with piped output, the shell exit
    code is the one of the last command of the pipe. Output cut in the middle matches by the last ones. Without the line
    (old run_gate version, missing output), the exit code stays."""
    runs = [g for g in gates if g.get("t") == "gate" and g.get("script") == "run_gate"]
    if not verdicts or len(verdicts) > len(runs):
        return gates
    for g, v in zip(runs[len(runs) - len(verdicts):], verdicts):
        g["ok"] = v
    return gates


def task_notes(text):
    """End notices of background tasks (<task-notification>) inside a text."""
    out = []
    for body in TASK_NOTE_RE.findall(text or ""):
        f = {}
        for k, rx in NOTE_FIELDS.items():
            m = rx.search(body)
            f[k] = m.group(1).strip() if m else None
        if f["task-id"]:
            out.append(f)
    return out


def read_tail(path, limit=8192):
    """End of an output file (the one of a background task), without failing."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - limit))
            return f.read().decode("utf-8", "replace")
    except (OSError, TypeError, ValueError):
        return ""


RECENT_SHELL = 64  # recent shell commands kept in the cache (to know what went to the background)


def _fresh_cache(path):
    return {"v": SCHEMA_VERSION, "path": path, "off": 0, "recs": {}, "cmds": [], "pend": {},
            "first": None, "last": None, "stop": None, "bg": {}, "recent": {}, "vreads": [], "nav": [], "navp": {}, "navv": NAV_VERSION,
            "dirs": {}}


DIRS_CAP = 500  # distinct directories kept per transcript (basis of the lane of a subagent in multi-system mode)


def _tool_dirs(name, tin):
    """Absolute directories a tool call reveals: `cd`/--root/`git -C` of a shell command, the folder
    of the file read or written (Read/Edit/Write/NotebookEdit) and the folder of a search (Grep/Glob)."""
    if name in SHELL_TOOLS:
        return _cmd_dirs(str(tin.get("command") or ""))
    out = []
    for k in ("file_path", "notebook_path", "path"):
        p = tin.get(k)
        if not isinstance(p, str) or not p.strip():
            continue
        p = _native_path(p.strip().replace("\\", "/"))
        if _is_abs(p):
            out.append(os.path.dirname(p) if k != "path" else p)
    return out


def scan_transcript(store, path):
    """Reads the transcript from the last point read and returns the updated cache.

    Cache: off (bytes read), recs {message.id: [ts, in, out, cache_read, cache_write]},
    cmds [[ts, tool_use_id, command, ok, run_gate verdicts]], pend {tool_use_id: [ts, command]}, first, last, stop,
    bg {task_id: {start, tuid, cmd, gate, end, status}} (background commands), recent {tool_use_id: [ts, command]},
    vreads [ts] (reads of the Verifier checklist), nav [[ts, category, characters of the result, file]] (code
    reading, nav_class) and navp {tool_use_id: [category, file]} (calls without a result yet).
    """
    cpath = store.cache_file(path)
    cache = read_json(cpath) or {}
    # a cache without "bg" is from before the background commands: re-reads the transcript from scratch (once)
    if cache.get("v") != SCHEMA_VERSION or cache.get("path") != path or "bg" not in cache:
        cache = _fresh_cache(path)
    try:
        size = os.path.getsize(path)
    except OSError:
        return cache
    # a cache without "nav"/"dirs" is from before the code reading / the multi-system mode: re-reads from scratch (once), only
    # with the transcript still on disk (without it, the old cache stays valid - tokens are not lost)
    if size < cache["off"] or "nav" not in cache or "dirs" not in cache or cache.get("navv") != NAV_VERSION:  # file recreated
        cache = _fresh_cache(path)
    if size == cache["off"]:
        return cache
    with open(path, "rb") as f:
        f.seek(cache["off"])
        chunk = f.read()
    end = chunk.rfind(b"\n")
    if end < 0:
        return cache
    for raw in chunk[: end + 1].splitlines():
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        ts = parse_ts(d.get("timestamp"))
        if ts:
            cache["first"] = cache["first"] or ts
            cache["last"] = max(cache["last"] or ts, ts)
        msg = d.get("message") if isinstance(d.get("message"), dict) else {}
        content = msg.get("content") if isinstance(msg.get("content"), list) else []
        if d.get("type") == "assistant":
            usage = msg.get("usage")
            if isinstance(usage, dict) and msg.get("id"):
                creation = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
                cache["recs"][msg["id"]] = [
                    ts or 0,
                    int(usage.get("input_tokens") or 0),
                    int(usage.get("output_tokens") or 0),
                    int(usage.get("cache_read_input_tokens") or 0),
                    int(usage.get("cache_creation_input_tokens") or 0),
                    str(msg.get("model") or "") or None,
                    int(creation.get("ephemeral_1h_input_tokens") or 0),  # share of the cache writes charged at the 1 h price
                ]
            if msg.get("stop_reason"):
                cache["stop"] = msg.get("stop_reason")
            for b in content:
                if not isinstance(b, dict) or b.get("type") != "tool_use":
                    continue
                tin = b.get("input") if isinstance(b.get("input"), dict) else {}
                dirs = cache["dirs"]
                for dd in _tool_dirs(b.get("name"), tin):
                    if dd in dirs or len(dirs) < DIRS_CAP:
                        dirs[dd] = dirs.get(dd, 0) + 1
                nav = nav_class(b.get("name"), tin)
                if nav:
                    cache["navp"][b.get("id")] = nav
                if b.get("name") in SHELL_TOOLS:
                    cmd = str(tin.get("command") or "")
                    if INTEREST_RE.search(cmd):
                        cache["pend"][b.get("id")] = [ts or 0, cmd[:600]]
                    recent = cache["recent"]
                    recent[b.get("id")] = [ts or 0, cmd[:300]]
                    for k in list(recent)[:max(0, len(recent) - RECENT_SHELL)]:
                        del recent[k]
                elif b.get("name") == "Read" and VERIFIER_DOC_RE.search(str(tin.get("file_path") or "")):
                    cache["vreads"].append(ts or 0)
        elif d.get("type") == "user":
            tur = d.get("toolUseResult")
            for b in content:
                if not isinstance(b, dict) or b.get("type") != "tool_result":
                    continue
                tuid = b.get("tool_use_id")
                nav = cache["navp"].pop(tuid, None)
                if nav:
                    cache["nav"].append([ts or 0, nav[0], len(text_of(b.get("content"))), nav[1]])
                output = tool_output(tur) + "\n" + text_of(b.get("content"))
                bid = background_id(tur, output) if tuid in cache["recent"] else None
                if bid:  # went to the background: the result (and the gate verdict) arrives in the <task-notification>
                    pend = cache["pend"].pop(tuid, None)
                    cache["bg"][bid] = {"start": ts or 0, "tuid": tuid, "cmd": cache["recent"][tuid][1],
                                        "gate": pend[1] if pend else None, "end": None, "status": None}
                elif tuid in cache["pend"]:
                    t0, cmd = cache["pend"].pop(tuid)
                    cache["cmds"].append([ts or t0, tuid, cmd, not b.get("is_error"), gate_verdicts(output)])
        # end of a background task: it enters the queue (queue-operation) and then becomes a user message - the 1st one counts
        note_text = d.get("content") if d.get("type") == "queue-operation" else (
            text_of(msg.get("content")) if d.get("type") == "user" else "")
        if isinstance(note_text, str) and "<task-notification>" in note_text:
            for n in task_notes(note_text):
                job = cache["bg"].get(n["task-id"])
                if not job or job["end"] is not None:
                    continue
                job["end"], job["status"] = ts or job["start"], (n["status"] or "").lower() or None
                if job.get("gate"):
                    m = EXIT_CODE_RE.search(n["summary"] or "")
                    ok = job["status"] == "completed" and (not m or int(m.group(1)) == 0)
                    verdicts = gate_verdicts(read_tail(n["output-file"])) if n["output-file"] else []
                    cache["cmds"].append([job["end"], job["tuid"], job["gate"], ok, verdicts, True])
    cache["off"] += end + 1
    try:
        write_json(cpath, cache)
    except OSError:
        pass
    return cache


def subagent_files(transcript_path):
    """Subagent transcripts of a session: <session>/subagents/agent-<id>.jsonl."""
    if not transcript_path:
        return []
    d = os.path.join(transcript_path[:-6] if transcript_path.endswith(".jsonl") else transcript_path, "subagents")
    try:
        names = os.listdir(d)
    except OSError:
        return []
    return [os.path.join(d, n) for n in sorted(names) if n.startswith("agent-") and n.endswith(".jsonl")]


# --------------------------------------------------------------------------- timeline

class Timeline:
    """Segments per stage, from the signals (marks, gates, commits, subagents, activity)."""

    def __init__(self, scope=None, profile=None):
        self.segs = []          # {"stage", "start", "end", "prov"}
        self.cur = None         # open segment
        self.last_end = None    # last stage closed by a gate ("between stages" state)
        self.done = set()       # stages closed by a gate
        self.inline = set()     # stages that ran inside another one (e.g. Verifier without a subagent)
        self.scope = scope
        self.profile = normalize_profile(profile) or DEFAULT_PROFILE
        self.na = PROFILE_NA[self.profile]          # stages not applicable to the profile: ignored, status `na`
        self.final = PROFILE_FINAL[self.profile]    # the stage whose end finishes the run
        self.first = next(k for k in STAGE_KEYS if k not in self.na)  # first provisional stage (activity before any signal)
        self.finished = None    # ts when the final stage (Resume; Validation in the quick profile) was approved

    def _open(self, stage, ts, prov=False):
        self.cur = {"stage": stage, "start": ts, "end": None, "prov": prov}
        self.segs.append(self.cur)

    def _close(self, ts):
        if self.cur:
            self.cur["end"] = max(ts, self.cur["start"])
            self.cur = None

    def _next_after(self, stage):
        if stage == "specify":
            nxt = "plan" if self.scope in BIG_SCOPES else "tasks"
        elif stage in ("execute", "verifier") and not (stage == "execute" and self.profile in PROFILE_OWN_VERIFIER):
            nxt = "validation"
        else:
            i = IDX[stage] + 1
            nxt = STAGE_KEYS[i] if i < len(STAGE_KEYS) else None
        while nxt in self.na:  # the profile does not run it: the next applicable one
            i = IDX[nxt] + 1
            nxt = STAGE_KEYS[i] if i < len(STAGE_KEYS) else None
        return nxt

    def _released(self):
        """May the Execute start already? Tasks is mandatory (it always generates and approves tasks.md): what releases it
        is the Tasks checkpoint (or the Tasks inherited from another execution) or a later stage already started/finished."""
        t = IDX["tasks"]
        return any(IDX[k] >= t for k in self.done) or any(IDX[s["stage"]] > t for s in self.segs)

    def _held(self, stage, explicit, strong):
        """A WEAK signal of Execute, Verifier or Delivery before Tasks is approved is ignored: run_gate/check_commit without
        --task (baseline, inspection) or a validator without an ID neither open the Execute nor mark Tasks as skipped.
        Strong = successful git commit, --task T[N], feature ID, Execute subagent or `stats.py mark`."""
        return IDX[stage] > IDX["tasks"] and not (explicit or strong) and not self._released()

    def signal(self, stage, ts, explicit=False, rework=False, strong=True):
        if stage is None or stage in self.na or self._held(stage, explicit, strong):
            return
        if self.cur:
            s = self.cur["stage"]
            if s == stage:
                self.cur["prov"] = False  # a signal of the stage itself confirms the provisional segment
                return
            floor = IDX[self.last_end] if self.last_end else -1
            if self.cur["prov"] and IDX[stage] > floor:
                self.cur["stage"], self.cur["prov"] = stage, False
                return
            if IDX[stage] > IDX[s] or explicit or rework:
                self._close(ts)
                self._open(stage, ts)
            return
        if self.finished and not explicit:
            return
        if self.last_end is None or IDX[stage] > IDX[self.last_end] or explicit or rework:
            self._open(stage, ts)

    def end(self, stage, ts, explicit=False, strong=True):
        if stage in self.na or self._held(stage, explicit, strong):
            return
        if self.cur:
            if self.cur["prov"] and IDX[stage] >= IDX[self.cur["stage"]]:
                self.cur["stage"], self.cur["prov"] = stage, False
            s = self.cur["stage"]
            if IDX[stage] < IDX[s]:
                return  # gate of an earlier stage run again (e.g. when resuming): does not touch the timeline
            if stage != s and stage == "verifier":
                self.inline.add("verifier")
            self._close(ts)
            self.done.update({s, stage})
        elif self.last_end is None or IDX[stage] >= IDX[self.last_end]:
            self.done.add(stage)
        else:
            return
        self.last_end = stage
        if stage == self.final:
            self.finished = ts

    def activity(self, ts, strong=True):
        """Activity without a defined stage. Between stages, only a strong signal (user or tool) opens the next one."""
        if self.cur or not strong or self.finished:
            return
        if self.last_end is None:
            self._open(self.first, ts, prov=True)
        else:
            nxt = self._next_after(self.last_end)
            if nxt:
                self._open(nxt, ts, prov=True)

    def current(self):
        return self.cur["stage"] if self.cur else None

    def status(self, stage):
        if stage in self.na:
            return "na"
        if self.cur and self.cur["stage"] == stage:
            return "running"
        if stage in self.inline:
            return "inline"
        ran = any(s["stage"] == stage for s in self.segs)
        if ran or stage in self.done:
            return "done"
        later = [s for s in self.segs if IDX[s["stage"]] > IDX[stage]]
        if later:
            return "skipped"
        return "pending"


def build_intervals(points, live_until):
    """Points (ts, 'a'|'w', sid) -> intervals (start, end, kind) with kind active/waiting."""
    pts = sorted(points, key=lambda p: p[0])
    out = []
    for i, (ts, kind, sid) in enumerate(pts):
        if i + 1 < len(pts):
            nts, _, nsid = pts[i + 1]
            if nsid != sid:
                continue  # session switch: the interval between them is "out of session"
        elif live_until:
            nts = live_until
        else:
            continue
        dt = max(0.0, nts - ts)
        cap = ACTIVE_CAP if kind == "a" else WAIT_CAP
        span = min(dt, cap)
        if span > 0:
            out.append((ts, ts + span, "active" if kind == "a" else "waiting"))
    return out


def busy_as_active(intervals, windows):
    """A wait that falls inside a running background command (build, tests) becomes active time: the session
    ended the turn only to wait for the command, not for the user."""
    if not windows:
        return intervals
    out = []
    for s, e, k in intervals:
        if k != "waiting":
            out.append((s, e, k))
            continue
        cur = s
        for a, b in sorted((max(s, ws), min(e, we)) for ws, we in windows if we > s and ws < e):
            if a > cur:
                out.append((cur, a, "waiting"))
            if b > max(a, cur):
                out.append((max(a, cur), b, "active"))
            cur = max(cur, b)
        if cur < e:
            out.append((cur, e, "waiting"))
    return out


def background_working(job):
    """Background command that is work of the flow: not servers/watchers, which never end by themselves."""
    return not SERVER_RE.search(job.get("cmd") or "")


def overlap(intervals, start, end, kind):
    total = 0.0
    for s, e, k in intervals:
        if k == kind and e > start and s < end:
            total += min(e, end) - max(s, start)
    return total


TASK_BODY_MAX = 6000  # characters of the body of each task sent to the dashboard
# Task IDs of the tasks.md: T[N] in jarvis-dev; in the jarvis-docs flow (`docs` profile) the ID of the package the task
# generates - D2, T3, S1-orders (a per-service package carries the service slug; `jarvis_docs.py tasks` writes them).
TASK_ID_RE = r"T\d+"
DOC_TASK_ID_RE = r"[DTS]\d+(?:-[a-z0-9][a-z0-9-]*)?"


def _task_id(raw, profile=None):
    """Canonical task ID: T[N] in upper case; a package ID with its prefix in upper case and the service slug in lower."""
    if profile == "docs":
        head, _, svc = raw.partition("-")
        return head.upper() + ("-" + svc.lower() if svc else "")
    return raw.upper()


def parse_tasks(project_dir, task, profile=None):
    """Tasks of tasks.md in execution order (phases in sequence, tasks in order inside the phase - the file
    order): id, title, phase, specification text and Done when boxes checked/total. `docs` profile: the IDs are the
    package IDs (DOC_TASK_ID_RE)."""
    if not task:
        return []
    path = jarvis_paths.latest(os.path.join(project_dir, jarvis_paths.PLAN, jarvis_paths._sanitize(task)), "tasks.md")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    id_re = DOC_TASK_ID_RE if profile == "docs" else TASK_ID_RE
    head = re.compile(r"^#{2,4}\s+(" + id_re + r")\s*:\s*(.*)$", re.IGNORECASE)
    # IDs in the Execution Plan: `T1-T3` names two tasks in jarvis-dev; a package ID may carry `-<service>` itself.
    phase_ids = re.compile(r"(?<![\w-])(" + DOC_TASK_ID_RE + r")(?![\w-])") if profile == "docs" else re.compile(r"\b(T\d+)\b")
    section = re.compile(r"^#{1,4}\s+")
    phase_re = re.compile(r"^#{2,4}\s+(?:Phase|Fase)\s+(\d+)\s*[:.-]?\s*(.*)$", re.IGNORECASE)
    phase_of, cur_phase = {}, None
    for ln in lines:  # Execution Plan: "### Phase N: name" followed by the diagram with the T[N]
        m = phase_re.match(ln.strip())
        if m:
            cur_phase = f"Phase {m.group(1)}" + (f" - {m.group(2).strip()}" if m.group(2).strip() else "")
            continue
        if cur_phase:
            if ln.strip().startswith("## ") and not phase_re.match(ln.strip()):
                cur_phase = None
                continue
            for tid in re.findall(phase_ids, ln):
                phase_of.setdefault(_task_id(tid, profile), cur_phase)
    out, cur = [], None
    for ln in lines:
        m = head.match(ln.strip())
        if m:
            cur = {"id": _task_id(m.group(1), profile), "title": m.group(2).strip(), "body": []}
            out.append(cur)
            continue
        if cur is not None:
            if section.match(ln.strip()) or ln.strip() == "---":
                cur = None
                continue
            cur["body"].append(ln)
    seen, tasks = set(), []
    for t in out:
        if t["id"] in seen:
            continue
        seen.add(t["id"])
        body = "\n".join(t["body"]).strip()
        boxes = re.findall(r"^\s*[-*]\s+\[([ xX])\]", body, re.M)
        tasks.append({"id": t["id"], "title": t["title"], "phase": phase_of.get(t["id"]),
                      "spec": body[:TASK_BODY_MAX] + ("\n…" if len(body) > TASK_BODY_MAX else ""),
                      "checked": sum(1 for b in boxes if b.lower() == "x"), "boxes": len(boxes)})
        written = TASK_HASH_RE.search(body)
        if written:  # the commit of the task, as the orchestrator wrote it in tasks.md
            tasks[-1]["hash"] = written.group(1).lower()
    return tasks


def committed_tasks(signals):
    """T[N] already committed: an approved `check_commit --task T[N]` followed by a successful `git commit` (signals in order).
    In the batch Execute the worker does not edit tasks.md - the boxes are only checked by the orchestrator at the end of the
    batch -, so it is this pair that shows the task finished right after the commit. A failed commit does not count; the
    check_commit stays valid for the next commit attempt. The pair is matched inside the SAME owner (main thread or a
    subagent): parallel workers interleave check_commit and commit, and a crossed pair would mark the wrong task."""
    done, pending = set(), {}
    for e in signals:
        if e.get("pending"):  # in the background, no result yet
            continue
        owner = e.get("owner") or "main"
        if e.get("t") == "gate" and e.get("script") == "check_commit":
            m = re.match(r"^(T\d+)$", str(e.get("task") or ""), re.IGNORECASE)
            pending[owner] = m.group(1).upper() if m and e.get("ok", True) else None
        elif e.get("t") == "commit" and pending.get(owner) and e.get("ok", True):
            done.add(pending[owner])
            pending[owner] = None
    return done


def doc_task_list(project_dir, task):
    """Tasks of the jarvis-docs flow (`docs` profile): one per document of the run, the state in its own Done when boxes,
    which jarvis_docs.py checks - `path --write` (document opened for writing) and `stamp` (written and stamped). All
    checked = finished; some = running (a whole wave runs in parallel: several at once); none = queued."""
    tasks = parse_tasks(project_dir, task, "docs")
    labels = {"done": "Completed", "running": "Running", "pending": "Queued"}
    for t in tasks:
        t["status"] = "done" if t["boxes"] and t["checked"] == t["boxes"] else "running" if t["checked"] else "pending"
        t["status_label"] = labels[t["status"]]
    return tasks


def task_list(project_dir, task, gate_tasks, committed, execute_status, profile=None, parallel=None):
    """Tasks with status: finished (all the Done when boxes checked, or a successful commit after the check_commit
    approved with --task T[N] - see committed_tasks), running
    (the one of the last gate/check_commit not finished yet; without a gate, the first pending one while the Execute runs) or queued.
    `docs` profile: doc_task_list."""
    if profile == "docs":
        return doc_task_list(project_dir, task)
    tasks = parse_tasks(project_dir, task)
    for t in tasks:
        done = (t["boxes"] and t["checked"] == t["boxes"]) or t["id"] in committed
        t["status"] = "done" if done else "pending"
    pending = [t for t in tasks if t["status"] == "pending"]
    running = None
    for tid in reversed(gate_tasks):
        cand = next((t for t in pending if t["id"] == tid), None)
        if cand:
            running = cand
            break
    if running is None and execute_status == "running" and pending:
        running = pending[0]
    if running is not None:
        running["status"] = "running"
    # Tasks developed in parallel: each owner (the main thread, each worker) has its own current task - the one of its
    # last gate. `gate_tasks` alone tells only the most recent of all of them.
    for tid in parallel or ():
        cand = next((t for t in tasks if t["id"] == tid and t["status"] == "pending"), None)
        if cand:
            cand["status"] = "running"
    labels = {"done": "Completed", "running": "Running", "pending": "Queued"}
    for t in tasks:
        t["status_label"] = labels[t["status"]]
    return tasks


TASK_STEPS = ("red", "gate", "check", "commit")  # the cycle of a task: tests seen failing, gate, commit check, commit
EVENTS_MAX = 40   # events of the flow kept in statistics.json (`events`, most recent first)


def _task_of(e):
    m = re.match(r"^(T\d+)$", str(e.get("task") or ""), re.IGNORECASE)
    return m.group(1).upper() if m else None


def task_steps(signals, usage=(), starts=None, t_now=None):
    """The cycle of each task as the gates told it: {T[N]: {"owner", "attempts": [{step: {"status", "note"}, ...}]}}.

    Steps (TASK_STEPS): `red` (run_gate --level red), `gate` (run_gate at any other level; the note is the level),
    `check` (check_commit) and `commit` (the successful git commit after the approved check_commit of the same owner).
    A gate or a commit check that fails closes the attempt; what comes after it opens the next one, which carries the
    steps already done before the failure. Each attempt has `ts` (when it ended, None while open), `failed` (it ended on
    a failure) and, with `usage`, `tokens`: what its owner (the main thread or the subagent that ran it) spent between
    the end of its previous attempt or task and the end of this one - `starts` gives where each owner begins counting.
    """
    tasks, pending_commit, order = {}, {}, {}

    def attempt(tid, owner, ts):
        t = tasks.setdefault(tid, {"owner": owner, "attempts": []})
        t["owner"] = owner
        if not t["attempts"] or t["attempts"][-1].get("ts") is not None:
            prev = t["attempts"][-1] if t["attempts"] else None
            new = {"ts": None, "owner": owner}
            if prev:  # the steps done before the failure stay done in the new attempt
                for k in TASK_STEPS:
                    if (prev.get(k) or {}).get("status") != "done":
                        break
                    new[k] = dict(prev[k])
            t["attempts"].append(new)
            order.setdefault(owner, []).append(new)
        return t["attempts"][-1]

    for e in signals:
        if e.get("pending"):
            continue
        owner, ts, ok = e.get("owner") or "main", e.get("ts") or 0, e.get("ok", True)
        if e.get("t") == "gate" and e.get("script") in ("run_gate", "check_commit"):
            tid = _task_of(e)
            if e["script"] == "check_commit":
                pending_commit[owner] = tid if ok else None
            if not tid or (e["script"] == "run_gate" and not e.get("level")):
                continue
            a = attempt(tid, owner, ts)
            if e["script"] == "run_gate" and e.get("level") == "red":
                a["red"] = {"status": "done" if ok else "failed", "note": None}
                continue  # a red that did not see the tests fail is told by the gate itself; it does not close the attempt
            step = "check" if e["script"] == "check_commit" else "gate"
            a[step] = {"status": "done" if ok else "failed", "note": e.get("level") if step == "gate" else None}
            if not ok:
                a["ts"], a["failed"] = ts, True
        elif e.get("t") == "commit" and pending_commit.get(owner):
            tid = pending_commit[owner]
            a = attempt(tid, owner, ts)
            a["commit"] = {"status": "done" if ok else "failed", "note": (e.get("hash") or None) if ok else None}
            if ok:
                a["ts"] = ts
                pending_commit[owner] = None
    if usage:
        by_owner = {}
        for u in usage:
            by_owner.setdefault(u[7], []).append(u)
        for owner, atts in order.items():
            rows = sorted(by_owner.get(owner) or [], key=lambda u: u[0] or 0)
            since = (starts or {}).get(owner) or 0
            for a in atts:
                until = a["ts"] if a["ts"] is not None else (t_now or float("inf"))
                acc = zero_tokens()
                for u in rows:
                    if since < (u[0] or 0) <= until:
                        add_tokens(acc, u)
                a["tokens"] = acc["total"]
                since = until
    return tasks


def apply_task_steps(exec_tasks, steps, with_tokens):
    """Writes `attempts` in each task of execute.tasks[] (only the tasks a gate told about) and returns the tokens spent
    in attempts that ended on a failure (None without tokens). The step in progress of a running task is marked: the
    first one after the last step told; a failed attempt with nothing after it means the work is back at the implementation."""
    rework = 0
    for x in exec_tasks:
        info = steps.get(x["id"])
        if not info:
            continue
        atts = []
        for a in info["attempts"]:
            row = {k: dict(a[k]) for k in TASK_STEPS if a.get(k)}
            if a.get("failed"):
                row["failed"] = True
            if with_tokens and "tokens" in a:
                row["tokens"] = a["tokens"]
                if a.get("failed"):
                    rework += a["tokens"]
            atts.append(row)
        if x["status"] == "running" and atts:
            last = atts[-1]
            if last.get("failed"):  # nothing after the failure yet: the next attempt is being implemented
                nxt = {}
                for k in TASK_STEPS:
                    if (last.get(k) or {}).get("status") != "done":
                        nxt[k] = {"status": "running", "note": None}
                        break
                    nxt[k] = dict(last[k])
                atts.append(nxt)
            else:
                told = [i for i, k in enumerate(TASK_STEPS) if k in last]
                nxt = (max(told) + 1) if told else 0
                if nxt < len(TASK_STEPS):
                    last[TASK_STEPS[nxt]] = {"status": "running", "note": None}
        if x["status"] == "done" and atts and "commit" not in atts[-1] and not atts[-1].get("failed"):
            atts[-1]["commit"] = {"status": "done", "note": None}  # finished by the boxes of tasks.md: the commit was not seen
        seen = next((a["commit"]["note"] for a in reversed(atts) if (a.get("commit") or {}).get("note")), None)
        if seen and not x.get("hash"):  # tasks.md has no Hash yet: the one git printed
            x["hash"] = seen
        x["attempts"] = atts
    return rework if with_tokens else None


def flow_activity(signals, segs, agents, profile, live, limit=EVENTS_MAX):
    """What happened in the flow, most recent first (`events` of statistics.json; the dashboard list "Events"): stages
    that started and ended, gates with their result, commits, subagents, questions and permission requests. Only names,
    levels and results - never the content of a command, of a question or of a file."""
    names = dict(STAGE_NAMES, **PROFILE_STAGE_NAMES.get(profile, {}))
    out, pending_commit = [], {}
    for sg in segs:
        if not sg.get("prov"):
            out.append({"ts": sg["start"], "kind": "stage_start", "name": names.get(sg["stage"], sg["stage"])})
        if sg.get("end") and sg["end"] > sg["start"]:
            out.append({"ts": sg["end"], "kind": "stage_end", "name": names.get(sg["stage"], sg["stage"])})
    for e in signals:
        t, ts, ok = e.get("t"), e.get("ts") or 0, e.get("ok", True)
        owner = e.get("owner") or "main"
        if e.get("pending"):
            continue
        if t == "gate":
            tid = _task_of(e)
            if e.get("script") == "check_commit":
                pending_commit[owner] = tid if ok else None
            if e.get("script") == "run_gate" and not e.get("level"):
                continue
            row = {"ts": ts, "ok": bool(ok)}
            if e.get("script") == "run_gate":
                row.update(kind="red" if e.get("level") == "red" else "gate", level=e.get("level"))
            elif e.get("script") == "check_commit":
                row.update(kind="check")
            else:
                row.update(kind="validator", script=e.get("script"), checkpoint=bool(e.get("cp")))
            if tid:
                row["task"] = tid
            out.append(row)
        elif t == "commit":
            row = {"ts": ts, "kind": "commit", "ok": bool(ok)}
            if ok and e.get("hash"):
                row["hash"] = e["hash"]
            if pending_commit.get(owner):
                row["task"] = pending_commit[owner]
                if ok:
                    pending_commit[owner] = None
            out.append(row)
        elif t == "ask":
            out.append({"ts": ts, "kind": "ask", "headers": list(e.get("headers") or [])})
        elif t == "permission":
            out.append({"ts": ts, "kind": "permission", "tool": e.get("name")})
    for a in agents.values():
        name = (f"{a.get('custom')}" if a.get("custom_stage") else _agent_short(a.get("type"))) or "subagent"
        if a.get("start"):
            out.append({"ts": a["start"], "kind": "sub_start", "name": name})
        if a.get("ended") and a.get("last"):
            out.append({"ts": a["last"], "kind": "sub_stop", "name": name})
    out.sort(key=lambda r: r["ts"], reverse=True)
    out = out[:limit]
    waiting = live.get("waiting_on") if live.get("state") in ("waiting", "between", "paused") else None
    for r in out:
        if r.get("ok") is False:
            r["status"] = "failed"
        r["at"] = iso(r["ts"])
    if waiting in ("ask", "permission"):  # the question (or the permission) the flow is stopped on
        pend = next((r for r in out if r["kind"] == waiting), None)
        if pend:
            pend["status"] = "waiting"
    return out


# An artifact that only exists after a stage was approved, and the gate that approves that stage.
AHEAD_RULES = (
    ("constitution", "spec.md", "validate_constitution.py"),
    ("specify", "tasks.md", "validate_spec.py --checkpoint"),
    ("tasks", "validation.md", "validate_tasks.py --checkpoint"),
)


def stage_warnings(project_dir, task, timeline, profile, tasks_started=False, since=None):
    """Artifacts that are ahead of the gates: the file of a later stage exists (or a task of the Execute already has a
    gate) while an earlier stage was never approved by its gate - the model skipped the gate or its --checkpoint, and the
    dashboard would stay one stage behind without saying why. [{"stage", "artifact", "gate"}]; only for jarvis-dev.
    Only a file written since this run started (`since`) counts: the documents of a previous run of the feature are not
    ahead of anything."""
    if not task or profile == "docs":
        return []
    plan_dir = os.path.join(project_dir, jarvis_paths.PLAN, jarvis_paths._sanitize(task))
    out = []
    for stage, artifact, gate in AHEAD_RULES:
        if stage in timeline.na or stage in timeline.done:
            continue
        try:
            ahead = jarvis_paths.has_doc(plan_dir, artifact) and (
                since is None or os.path.getmtime(jarvis_paths.latest(plan_dir, artifact)) >= since - 1)
        except OSError:
            ahead = False
        if stage == "tasks" and tasks_started:
            ahead, artifact = True, "tasks.md"  # a task already has its gate: the Execute started without the Tasks checkpoint
        if ahead:
            out.append({"stage": stage, "artifact": artifact, "gate": gate})
    return out


GATE_STAGE_LABEL = {"execute": "Execute", "verifier": "Verifier", "validation": "Validation", None: "no stage"}


def gate_log_records(project_dir, task):
    """Records of the feature's gate-log.jsonl, in the order they were written ([] without a log)."""
    if not task or not project_dir:
        return []
    path = os.path.join(project_dir, jarvis_paths.PLAN, jarvis_paths._sanitize(task), "gate-log.jsonl")
    records = []
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                try:
                    rec = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    records.append(rec)
    except OSError:
        return []
    return records


TESTS_NONE_RE = re.compile(r"^\*{0,2}Tests\*{0,2}\s*:\s*[\[`*]*(?:none|nenhum|n/a)\b", re.IGNORECASE | re.MULTILINE)
GREEN_LEVELS = ("quick", "full", "build")


def task_tdd(project_dir, task):
    """Test first, per task, from the gate-log: {T[N]: {"state", "red_runs", "red_kind", "red_failed", "green", "reason"}}.

    state: `red_green` (the tests were seen failing and the task's gate passed afterwards), `red` (seen failing, no
    green gate yet), `red_not_seen` (the red ran and the tests passed: it proved nothing), `no_red` (the gate ran
    with --no-red; `reason`) and `green_only` (a green gate and no red at all - a tasks.md older than the cycle).
    All the runs of the feature count, as in validate_state.py: a task resumed in a later run keeps its red."""
    out = {}
    for r in gate_log_records(project_dir, task):
        tid = str(r.get("task") or "").upper()
        if not re.match(r"^T\d+$", tid):
            continue
        t = out.setdefault(tid, {"red_runs": 0, "red_seen": False, "red_kind": None, "red_failed": None, "green": None, "reason": None})
        if r.get("level") == "red":
            t["red_runs"] += 1
            if r.get("result") == "PASS":
                t.update(red_seen=True, red_kind=r.get("red"), red_failed=r.get("tests_failed"))
        elif r.get("level") in GREEN_LEVELS:
            if r.get("no_red"):
                t["reason"] = str(r["no_red"])
            if r.get("result") == "PASS" or (r.get("result") is None and r.get("exit") == 0):
                t["green"] = r.get("level")
    for t in out.values():
        seen = t.pop("red_seen")
        t["state"] = (("red_green" if t["green"] else "red") if seen else "no_red" if t["reason"]
                      else "red_not_seen" if t["red_runs"] else "green_only" if t["green"] else None)
    return {tid: t for tid, t in out.items() if t["state"]}


def gate_log_summary(project_dir, task):
    """Summary of the feature's gate-log.jsonl (written by run_gate.py): how much time the gates took and where it came
    from - per stage (`stage` of the record), with the ones the per-tree cache avoided, the timeouts, the runs of the
    mutation sensor, the red runs of the tasks (tests seen failing before the implementation; the tasks that ran
    without one, with the reason) and the files with normalized line endings. None without a log."""
    records = gate_log_records(project_dir, task)
    if not records:
        return None

    def secs(rs):
        return round(sum(float(r.get("duration_s") or 0) for r in rs), 1)

    def stage_of(r):  # record older than the `stage` field: a gate with a task belongs to the Execute
        st = r.get("stage") if r.get("stage") in GATE_STAGE_LABEL else None
        return st or ("execute" if r.get("task") else None)

    # sensor and red: runs whose command is expected to fail - recorded in the log, but not gates
    gates = [r for r in records if r.get("level") not in ("sensor", "red")]
    sensor = [r for r in records if r.get("level") == "sensor"]
    red = [r for r in records if r.get("level") == "red"]
    no_red = {}
    for r in gates:
        if r.get("no_red"):
            no_red[str(r.get("task") or "?").upper()] = str(r["no_red"])

    def failed(r):  # a red fails when the tests passed (result FAIL); its exit != 0 is the expected one
        if r.get("level") == "red":
            return r.get("result") == "FAIL"
        return r.get("level") != "sensor" and bool(r.get("exit") or r.get("result") == "FAIL")
    cached = [r for r in gates if r.get("cached")]
    saved = 0.0
    by_ts = {r.get("ts"): r for r in gates if not r.get("cached")}
    for r in cached:  # what the cache avoided: the duration of the gate that had already passed on this tree
        saved += float((by_ts.get(r.get("cached_from")) or {}).get("duration_s") or 0)
    stages = []
    for key in ("execute", "verifier", "validation", None):
        rs = [r for r in records if stage_of(r) == key]
        if rs:
            stages.append({"stage": key, "name": GATE_STAGE_LABEL[key], "runs": len(rs), "time_s": secs(rs),
                           "failed": sum(1 for r in rs if failed(r))})
    return {
        "runs": len(gates), "time_s": secs(gates),
        "failed": sum(1 for r in gates if r.get("exit") or r.get("result") == "FAIL"),
        "cached": len(cached), "cache_saved_s": round(saved, 1),
        "timeouts": sum(1 for r in gates if r.get("timeout")),
        "sensor_runs": len(sensor), "sensor_time_s": secs(sensor),
        "red_runs": len(red), "red_time_s": secs(red),
        "red_tasks": len({str(r.get("task") or "").upper() for r in red if r.get("result") == "PASS" and r.get("task")}),
        "red_not_seen": sum(1 for r in red if r.get("result") == "FAIL"),
        "no_red": [{"task": t, "reason": no_red[t]} for t in sorted(no_red)],
        "eol_fixed": sum(int(r.get("eol_fixed") or 0) for r in gates),
        "by_stage": stages,
    }


def gate_log_line(g, language="pt-BR"):
    """One line with the summary of the gates (statistics.md), in the language of the document."""
    parts = [_t("{runs} run(s), {time}", language, runs=g["runs"], time=fmt_dur(g["time_s"]))]
    if g.get("failed"):
        parts.append(_t("{n} failed", language, n=g["failed"]))
    if g.get("cached"):
        parts.append(_t("{n} avoided by the cache (~{time})", language, n=g["cached"], time=fmt_dur(g["cache_saved_s"])))
    if g.get("timeouts"):
        parts.append(f"{g['timeouts']} timeout(s)")
    if g.get("sensor_runs"):
        parts.append(_t("sensor: {runs} run(s), {time}", language, runs=g["sensor_runs"], time=fmt_dur(g["sensor_time_s"])))
    if g.get("red_runs"):
        parts.append(_t("red: {runs} run(s), {time}, {tasks} task(s) with the tests seen failing", language,
                        runs=g["red_runs"], time=fmt_dur(g["red_time_s"]), tasks=g.get("red_tasks") or 0))
    if g.get("no_red"):
        parts.append(_t("without a red: {tasks}", language, tasks=", ".join(f"{x['task']} ({x['reason']})" for x in g["no_red"])))
    if g.get("eol_fixed"):
        parts.append(_t("{n} file(s) with normalized line endings", language, n=g["eol_fixed"]))
    stages = " · ".join(f"{_tv(s['name'], language)} {fmt_dur(s['time_s'])} ({s['runs']})" for s in g.get("by_stage") or [])
    return "- Gates: " + " · ".join(parts) + (_t(" - per stage: {stages}", language, stages=stages) if stages else "")


def count_tasks(project_dir, task, profile=None):
    """Total number of tasks (### Tn:; `docs` profile: ### <package ID>:) in the feature's tasks.md."""
    if not task:
        return None
    path = jarvis_paths.latest(os.path.join(project_dir, jarvis_paths.PLAN, jarvis_paths._sanitize(task)), "tasks.md")
    rx = re.compile(r"^#{2,4}\s+(" + (DOC_TASK_ID_RE if profile == "docs" else TASK_ID_RE) + r")\s*:", re.IGNORECASE)
    try:
        with open(path, encoding="utf-8") as f:
            ids = {m.group(1).upper() for m in (rx.match(ln.strip()) for ln in f) if m}
    except OSError:
        return None
    return len(ids) or None


def infer_scope(tasks_total):
    if not tasks_total:
        return None
    if tasks_total <= 3:
        return "Small"
    if tasks_total <= 9:
        return "Medium"
    return "Large"


def _agent_short(agent_type):
    return str(agent_type or "").split(":")[-1] or None


def company_for(project_dir):
    """Company whose artifacts.dir contains the project_dir (configuration file); None when it cannot be known."""
    try:
        import jarvis_company
        _, _, comps = jarvis_company.load()
    except Exception:  # noqa: BLE001 - without a configuration file there is no company to infer
        return None
    pd = os.path.normcase(os.path.abspath(project_dir or ""))
    for c in comps:
        d = c["artifacts"]["dir"]
        if d and pd.startswith(os.path.normcase(os.path.abspath(d)) + os.sep):
            return c["id"]
    return None


def _artifact_file(folder, filename):
    """Name the document has in this feature folder: the English one or, in a feature that started with it, the former
    Portuguese one (jarvis_paths.LEGACY_NAMES). Read-only former names (testes-manuais.md) have their own entry."""
    legacy = [n for n in (getattr(jarvis_paths, "LEGACY_NAMES", {}).get(filename) or ())
              if n not in getattr(jarvis_paths, "LEGACY_READ_ONLY", set())]
    for name in [filename] + legacy:
        if jarvis_paths.versions(folder, name):
            return name
    return filename


DOCS_POINTER = "docs.json"  # Plan/docs-<mode>/docs.json, written by jarvis_docs.py: where the documents of the mode live
DOCS_PROCESS_ARTIFACTS = ("tasks.md", "statistics.md")  # of the artifacts list, the files of a jarvis-docs run itself


def docs_mode_of(task):
    """`as-is` / `to-be` of a jarvis-docs run (its ID_Task is docs-<mode>); None for anything else."""
    m = re.match(r"^docs-(as-is|to-be)$", str(task or ""))
    return m.group(1) if m else None


def docs_location(project_dir, task, company=None, project=None):
    """(documentation directory of the mode, language) of a jarvis-docs run: the pointer jarvis_docs.py writes next to the
    run's tasks.md; without it (runs opened before it existed), resolved from the configuration file by the company and
    the project. (None, None) when it cannot be found."""
    mode = docs_mode_of(task)
    if not mode:
        return None, None
    try:
        with open(os.path.join(project_dir, jarvis_paths.PLAN, task, DOCS_POINTER), encoding="utf-8") as f:
            ptr = json.load(f)
        if ptr.get("dir") and os.path.isdir(ptr["dir"]):
            return ptr["dir"], ptr.get("language")
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        import jarvis_docs
        dp = jarvis_docs.resolve(".", company or None, project or os.path.basename(project_dir or ""))
        d = dp.mode_dir(mode)
        return (d, dp.language) if os.path.isdir(d) else (None, None)
    except Exception:  # noqa: BLE001 - no configuration, unknown company: the list just does not have the documents
        return None, None


def list_doc_artifacts(project_dir, task, company=None, project=None):
    """Artifacts of a jarvis-docs run (`docs` profile): the documents of the mode (every version of every package, the
    per-service ones included) and their diagrams and attachments (assets/), from the documentation directory - with
    `root: docs`, the dashboard serves them from there -, plus the run's own files (tasks, statistics) from the artifacts.
    The jarvis-dev files (Constitution, state, lessons) are not part of this flow and are left out."""
    out = []
    docs_dir, language = docs_location(project_dir, task, company, project)
    if docs_dir:
        import jarvis_docs
        mode = docs_mode_of(task)
        language = language or jarvis_paths.resolve_language(company or None)
        svc_root = os.path.join(docs_dir, jarvis_docs.SERVICES_DIR)
        try:
            services = sorted(n for n in os.listdir(svc_root) if os.path.isdir(os.path.join(svc_root, n)))
        except OSError:
            services = []

        def add(path, name, group, n=None):
            try:
                st = os.stat(path)
            except OSError:
                return
            out.append({"name": name + (f" v{n}" if n else ""), "file": os.path.relpath(path, docs_dir).replace(os.sep, "/"),
                        "path": path, "group": group, "version": n or None, "updated": iso(st.st_mtime),
                        "size": st.st_size, "root": "docs"})

        for pkg in jarvis_docs.packages(mode):
            for svc in (services if pkg.get("service") else [None]):
                folder = os.path.join(svc_root, svc) if svc else docs_dir
                for n, path in jarvis_paths.versions(folder, jarvis_docs.filename(pkg)):
                    add(path, f"{pkg['id']} · {jarvis_docs.title(pkg, language, svc)}", "Documents", n)
        for folder in [docs_dir] + [os.path.join(svc_root, s) for s in services]:
            assets = os.path.join(folder, jarvis_docs.ASSETS_DIR)
            try:
                names = sorted(os.listdir(assets))
            except OSError:
                continue
            for name in names:
                if os.path.isfile(os.path.join(assets, name)):
                    add(os.path.join(assets, name), name, "Diagrams and attachments")
    return out + [a for a in list_artifacts(project_dir, task)
                  if re.sub(r"_v\d+(?=\.md$)", "", a["file"].rsplit("/", 1)[-1]) in DOCS_PROCESS_ARTIFACTS]


def list_artifacts(project_dir, task, profile=None, company=None, project=None):
    """Feature files that exist in <artifacts>/<Project>: name, relative path (for the dashboard link), group, date.
    `docs` profile: list_doc_artifacts."""
    if profile == "docs":
        return list_doc_artifacts(project_dir, task, company, project)
    out = []
    if not project_dir:
        return out
    task = jarvis_paths._sanitize(task) if task else None
    for rel, name, group in ARTIFACTS:
        if "{task" in rel and not task:
            continue
        rel = rel.format(task=task, task_lc=(task or "").lower())
        folder, filename = os.path.split(os.path.join(project_dir, *rel.split("/")))
        filename = _artifact_file(folder, filename)
        versioned = rel.startswith(("Plan/", "Resume/", "Constitution/jira/"))  # feature documents: one per version
        found = jarvis_paths.versions(folder, filename) if versioned else [(0, os.path.join(folder, filename))]
        if versioned and filename == "statistics.md":  # the aggregate + one statistics file per execution (statistics_vN.md)
            found = [(0, os.path.join(folder, filename))] + [v for v in found if v[0]]
        for n, path in found:
            try:
                st = os.stat(path)
            except OSError:
                continue
            label = name.format(task=task) + (f" v{n}" if n else "")
            out.append({"name": label, "file": os.path.relpath(path, project_dir).replace(os.sep, "/"), "path": path,
                        "group": group, "version": n or None, "updated": iso(st.st_mtime), "size": st.st_size})
    return out


# --------------------------------------------------------------------------- consolidation

JEV_USD_PER_MTOK = 0.042  # input price published by TypeSafe (output free) - only to show the cost on the dashboard


def _tasks_outcome(project_dir, task):
    """(approved, {task_id: agent}) from the latest tasks.md of the feature - the agents the user approved."""
    if not project_dir or not task:
        return False, {}
    path = jarvis_paths.latest(os.path.join(project_dir, jarvis_paths.PLAN, jarvis_paths._sanitize(task)), "tasks.md")
    if not os.path.isfile(path):
        return False, {}
    try:
        import artifact_labels as al
        import jev_decide
        text = al.read(path, "tasks")
        rows = jev_decide.read_tasks_file(path)
    except (SystemExit, Exception):  # noqa: BLE001 - a tasks.md the parser cannot read is not an outcome
        return False, {}
    m = re.search(r"^\*\*Status\*\*\s*:\s*(.+)$", text, re.MULTILINE)
    approved = bool(m) and re.match(r"(approved|in progress|done|aprovad|em andamento|conclu)", m.group(1).strip().lower()) is not None
    return approved, {r["id"]: r["agent"] for r in rows if r.get("agent")}


def _same_agent(a, b):
    return str(a or "").strip().strip("`").lower() == str(b or "").strip().strip("`").lower()


def reconcile_jev(events, project_dir=None, task=None):
    """Copies of the `jev` events with the agreement filled in from the FINAL OUTCOME of the flow, when the event has
    none (shadow mode and --llm-answer already record it): `scope` against the scope declared with `stats.py scope`
    (the one the user confirmed); `skip-plan` (and the plan part of `spec`) against the existence of plan.md once
    tasks.md is approved; `agent --tasks-file` against the `Agent` of each task of the approved tasks.md (per task).
    This is what makes the LLM×JEV agreement measurable without shadow mode and without an extra turn of the LLM."""
    if not any(e.get("t") == "jev" for e in events):
        return events
    declared = None
    for e in events:
        if e.get("t") == "scope" and e.get("scope"):
            declared = normalize_scope(e["scope"]) or declared
    approved, agents = _tasks_outcome(project_dir, task)
    plan_exists = None
    if approved:
        plan_exists = jarvis_paths.has_doc(os.path.join(project_dir, jarvis_paths.PLAN, jarvis_paths._sanitize(task)), "plan.md")
    out = []
    for e in events:
        if e.get("t") != "jev" or e.get("agree") is not None:
            out.append(e)
            continue
        d, ans = str(e.get("decision") or ""), str(e.get("answer") or "")
        if d == "scope" and declared and normalize_scope(ans):
            e = dict(e, agree=normalize_scope(ans) == declared, agree_by="outcome", outcome=declared)
        elif d in ("skip-plan", "spec") and plan_exists is not None:
            m = re.search(r"plan:\s*(plan|skip)", ans) if d == "spec" else re.match(r"(plan|skip)$", ans.strip())
            if m:
                e = dict(e, agree=(m.group(1) == "plan") == plan_exists, agree_by="outcome",
                         outcome="plan" if plan_exists else "skip")
        elif d == "agent" and approved and isinstance(e.get("items"), dict):
            cmp = [(tid, a) for tid, a in e["items"].items() if tid in agents]
            if cmp:
                n = sum(1 for tid, a in cmp if _same_agent(a, agents[tid]))
                e = dict(e, agree=n == len(cmp), agree_n=n, compared_n=len(cmp), agree_by="outcome")
        out.append(e)
    return out


def summarize_jev(events):
    """Summary of the `jev` events (decisions assisted by JEV/TypeSafe, written by jev.py and jev_decide.py).

    Each event is one decision (it may add up several API calls): input tokens, latency, action
    taken (act/hint/defer/shadow...) and whether the LLM/user ended up with the same answer as JEV (`agree`:
    recorded in shadow mode or with --llm-answer, or reconciled from the outcome by reconcile_jev; `agree_n` /
    `compared_n` when one event covers several items, such as the tasks of `agent --tasks-file`).
    """
    rows = [e for e in events if e.get("t") == "jev"]
    actions, by = {}, {}
    inp = out = lat = api_calls = cached = compared = agreed = 0
    models = set()
    for e in rows:
        action = str(e.get("action") or "raw")
        actions[action] = actions.get(action, 0) + 1
        i, o = int(e.get("input_tokens") or 0), int(e.get("output_tokens") or 0)
        inp += i
        out += o
        lat += int(e.get("latency_ms") or 0)
        api_calls += int(e.get("calls") or 1)
        cached += 1 if e.get("cached") else 0
        if e.get("model"):
            models.add(str(e["model"]))
        agree = e.get("agree")
        cn = an = 0
        if agree is not None:
            cn = int(e.get("compared_n") or 1)
            an = int(e["agree_n"]) if e.get("agree_n") is not None else (1 if agree else 0)
            compared += cn
            agreed += an
        name = str(e.get("decision") or "?")
        d = by.setdefault(name, {"decision": name, "events": 0, "input_tokens": 0, "act": 0, "hint": 0, "defer": 0,
                                 "shadow": 0, "compared": 0, "agree": 0, "last_answer": None, "last": None})
        d["events"] += 1
        d["input_tokens"] += i
        if action in ("act", "hint", "defer", "shadow"):
            d[action] += 1
        if agree is not None:
            d["compared"] += cn
            d["agree"] += an
        d["last_answer"] = e.get("answer")
        d["last"] = iso(e.get("ts")) if e.get("ts") else None
    return {
        "events": len(rows), "api_calls": api_calls, "cached": cached,
        "input_tokens": inp, "output_tokens": out, "cost_usd": round(inp / 1_000_000 * JEV_USD_PER_MTOK, 8),
        "latency_ms_avg": round(lat / len(rows)) if rows else 0,
        "actions": actions, "compared": compared, "agreed": agreed, "models": sorted(models),
        "by_decision": sorted(by.values(), key=lambda d: (-d["events"], d["decision"])),
    }


SUMMARY_DIR = "resumo"   # <stats>/resumo/<company>.json: general summary, generated only on command (stats.py summary)
COMPANY_ID_RE = re.compile(r"^[\w-]{1,60}$")


def summary_path(store, company):
    return os.path.join(store.dir, SUMMARY_DIR, f"{_safe(company)}.json")


def _company_task_files(store, comp):
    """The aggregate statistics.json files of the company's features: its artifacts folder + the index <stats>/tasks/<id>/."""
    found = {}
    base = comp["artifacts"]["dir"] or jarvis_paths.default_base()
    root = os.path.join(base, comp["group"]) if comp.get("group") else base
    own_dir = bool(comp["artifacts"]["dir"])  # without a folder of its own, the base is shared: only the aggregates tagged with the company
    import glob
    for path in glob.glob(os.path.join(glob.escape(root), "*", jarvis_paths.RESUME, "*", "statistics.json")):
        found[os.path.normcase(os.path.abspath(path))] = (path, own_dir)
    for idx in glob.glob(os.path.join(glob.escape(store.tasks), _safe(comp["id"]), "*", "*.json")):
        i = read_json(idx) or {}
        if i.get("project_dir") and i.get("task"):
            path = os.path.join(task_dir_of(i["project_dir"], i["task"]), "statistics.json")
            if os.path.exists(path):
                found.setdefault(os.path.normcase(os.path.abspath(path)), (path, False))
    return [(p, own) for p, own in found.values()]


def _summary_task(s, path):
    """One task in the general summary: only the numbers and labels (no literal prompt nor code)."""
    tot = s.get("totals") or {}
    tok = tot.get("tokens") or {}
    cost = tot.get("cost") or {}
    jev = s.get("jev") or {}
    rtk = s.get("rtk") or {}
    lei = s.get("leitura") or {}
    return {
        "key": s.get("task_key") or f"{s.get('project')}/{s.get('task')}",
        "project": s.get("project"), "task": s.get("task"), "status": s.get("status"),
        "scope": s.get("scope"), "profile": profile_of(s), "current_stage": s.get("current_stage"),
        "started": tot.get("started"), "started_ts": tot.get("started_ts"),
        "ended": tot.get("ended"), "ended_ts": tot.get("ended_ts"), "ended_reason": tot.get("ended_reason"),
        "last_activity": tot.get("last_activity"), "last_activity_ts": tot.get("last_activity_ts"),
        "active_s": float(tot.get("active_s") or 0), "waiting_s": float(tot.get("waiting_s") or 0),
        "tokens_available": bool(s.get("tokens_available")),
        "tokens": {k: int(tok.get(k) or 0) for k in ("input", "output", "cache_read", "cache_write", "total", "messages")},
        "cost_usd": float(cost.get("total_usd") or 0),
        "execucoes": int(s.get("execucoes_count") or 0), "sessions": int(s.get("sessions_count") or len(s.get("sessions") or [])),
        "runs": [{"execucao": r.get("execucao"), "sid": (r.get("sid") or "")[:8], "start": r.get("start"), "last": r.get("last"),
                  "status": r.get("status"), "live": r.get("live"), "profile": profile_of(r), "active_s": r.get("active_s"),
                  "tokens": r.get("tokens"), "cost_usd": r.get("cost_usd"), "stages_done": r.get("stages_done") or [],
                  "path": r.get("path")}
                 for r in sorted(s.get("sessions") or [], key=lambda r: (r.get("execucao") or 0, r.get("start") or ""))],
        "stages": [{"key": r.get("key"), "name": r.get("name"), "status": r.get("status"), "active_s": float(r.get("active_s") or 0),
                    "waiting_s": float(r.get("waiting_s") or 0), "tokens": int((r.get("tokens") or {}).get("total") or 0),
                    "cost_usd": r.get("cost_usd")} for r in s.get("stages") or []],
        "execute": {k: (s.get("execute") or {}).get(k) for k in ("tasks_total", "done", "commits", "rework_commits")},
        "agents": [{"name": a.get("name"), "runs": a.get("runs")} for a in s.get("agents_used") or []],
        "models": [{"name": m.get("name"), "tokens": int((m.get("tokens") or {}).get("total") or 0),
                    "cost_usd": float((m.get("cost") or {}).get("total_usd") or 0)} for m in s.get("models") or []],
        "jev": {"events": int(jev.get("events") or 0), "input_tokens": int(jev.get("input_tokens") or 0),
                "cost_usd": float(jev.get("cost_usd") or 0), "actions": jev.get("actions") or {}},
        "rtk": {"state": rtk.get("state") or "sem_leitura", "commands": int(rtk.get("commands") or 0),
                "input_tokens": int(rtk.get("input_tokens") or 0), "saved_tokens": int(rtk.get("saved_tokens") or 0),
                "cost_avoided_usd": float(rtk.get("cost_avoided_usd") or 0)},
        "leitura": {"available": bool(lei.get("available")),
                    **{k: {m: int((lei.get(k) or {}).get(m) or 0) for m in ("calls", "tokens")}
                       for k in ("navigation", "code_read", "shell", "search", "diff", "graph", "rereads")},
                    "files": int(lei.get("files") or 0),
                    "graph_usage": {k: [{field: r.get(field), "calls": int(r.get("calls") or 0), "tokens": int(r.get("tokens") or 0)}
                                        for r in ((lei.get("graph_usage") or {}).get(k) or [])]
                                    for k, field in GRAPH_USAGE_LISTS},
                    "top_files": [{"file": f.get("file"), "reads": int(f.get("reads") or 0), "tokens": int(f.get("tokens") or 0),
                                   "agents": int(f.get("agents") or 0)} for f in (lei.get("top_files") or [])[:READ_TOP_FILES]]},
        "jarvis_version": s.get("jarvis_version"),
        "gates": [{"script": g.get("script"), "runs": g.get("runs"), "fails": g.get("fails")} for g in s.get("gates") or []],
        "file": path,
    }


def _company_orchestrations(store, company, recalc=False, t_now=None, errors=None):
    """Multi-system mode: the orchestration of each execution with lanes of the company (main thread + shared subagents).
    It belongs to no feature, so it stays in its own list of the general summary - otherwise those tokens would vanish."""
    import glob
    out = []
    for path in sorted(glob.glob(os.path.join(glob.escape(store.sessions), "*.orquestracao.*.statistics.json"))):
        s = read_stats(path) or {}
        m = s.get("multi") or {}
        if s.get("company") != company or m.get("role") != "orquestracao":
            continue
        if recalc and s.get("ex") and s.get("sid"):
            try:
                t = Target(store, None, s.get("project_dir"), None, s["sid"], ex=s["ex"], orch=True)
                with t.lock():
                    s = consolidate(t, t_now) or s
                m = s.get("multi") or m
            except Exception as e:  # noqa: BLE001
                if errors is not None:
                    errors.append(f"orchestration {s.get('ex')}: {e}")
                store.log_error("resumo:orquestracao", e)
        tot = s.get("totals") or {}
        tok = tot.get("tokens") or {}
        out.append({
            "key": s.get("key"), "sid": (s.get("sid") or "")[:8], "ex": s.get("ex"), "task": m.get("task"),
            "projects": [lane.get("project") for lane in m.get("lanes") or []],
            "status": s.get("status"), "started": tot.get("started"), "started_ts": tot.get("started_ts"),
            "ended": tot.get("ended"), "ended_reason": tot.get("ended_reason"),
            "active_s": float(tot.get("active_s") or 0), "waiting_s": float(tot.get("waiting_s") or 0),
            "tokens_available": bool(s.get("tokens_available")),
            "tokens": {k: int(tok.get(k) or 0) for k in ("input", "output", "cache_read", "cache_write", "total", "messages")},
            "cost_usd": float(((tot.get("cost") or {}).get("total_usd")) or 0),
            "agents": [{"name": a.get("name"), "runs": a.get("runs")} for a in s.get("agents_used") or []],
        })
    out.sort(key=lambda o: o.get("started_ts") or 0, reverse=True)
    return out


def build_summary(store, company, recalc=False, t_now=None):
    """General summary of ONE company: one row per feature, from the aggregates Resume/<ID_Task>/statistics.json.

    recalc=True first reconsolidates each execution and the feature aggregate (slow: re-reads the transcripts). It never
    runs by itself - only through the `stats.py summary` command or the "Filter" button of the dashboard.
    """
    import jarvis_company
    comp = jarvis_company.resolve(company)
    t_now = t_now or now()
    tasks, errors = [], []
    for path, own_dir in sorted(_company_task_files(store, comp)):
        s = read_stats(path)
        if not s or not s.get("aggregate"):
            continue
        if s.get("company") not in ((comp["id"], None, "") if own_dir else (comp["id"],)):
            continue
        if recalc and s.get("project_dir") and s.get("task"):
            try:
                for t in task_targets(store, s["project"], s["project_dir"], s["task"]):
                    with t.lock():
                        consolidate(t, t_now, aggregate=False)
                s = aggregate_task(store, s["project"], s["project_dir"], s["task"], t_now) or s
            except Exception as e:  # noqa: BLE001 - one broken feature does not bring the summary down
                errors.append(f"{s.get('project')}/{s.get('task')}: {e}")
                store.log_error("resumo:recalcular", e)
        tasks.append(_summary_task(s, path))
    tasks.sort(key=lambda t: t.get("started_ts") or 0, reverse=True)
    orqs = _company_orchestrations(store, comp["id"], recalc, t_now, errors)
    snap = {"kind": "geral", "version": SCHEMA_VERSION, "company": {"id": comp["id"], "name": comp.get("name") or comp["id"]},
            "generated": iso(t_now), "generated_ts": t_now, "recalculado": bool(recalc), "errors": errors,
            "stages": [{"key": k, "name": STAGE_NAMES[k]} for k in STAGE_KEYS if k != "verifier"],
            "tasks": tasks, "orquestracoes": orqs}
    write_json(summary_path(store, comp["id"]), snap)
    return snap


def _legacy_owner_models(s):
    """owner x model rows of a feature recorded before the detail existed: an agent whose tokens went to one model only
    is that model's; what is left of each model goes to its remaining owners, joined with "+" when more than one."""
    models = [m for m in s.get("models") or [] if m.get("name")]
    left = {m["name"]: dict(zero_tokens(), **{k: int(v or 0) for k, v in (m.get("tokens") or {}).items() if k in zero_tokens()})
            for m in models}
    owners = {m["name"]: list(m.get("owners") or []) for m in models}
    rows = []
    for a in s.get("agents_used") or []:
        found = [m["name"] for m in models if a.get("name") in (m.get("owners") or [])]
        if len(found) != 1:
            continue
        rows.append({"owner": a["name"], "model": found[0], "tokens": a.get("tokens")})
        for k in left[found[0]]:
            left[found[0]][k] = max(0, left[found[0]][k] - int((a.get("tokens") or {}).get(k) or 0))
        owners[found[0]] = [o for o in owners[found[0]] if o != a["name"]]
    for name, tok in left.items():
        if tok["total"] > 0:
            rows.append({"owner": "+".join(owners[name]) or "?", "model": name, "tokens": tok})
    return rows


def build_models_view(store, company, days=None, t_now=None):
    """Spend of ONE company per role (main thread or agent) x model, from the feature aggregates: where comparing models
    (`evals_run.py compare`) pays off first. A feature recorded before the owner x model detail existed is attributed by
    its model rows: a model used by one owner only goes to that owner, else to the owners joined with "+"."""
    import jarvis_company
    comp = jarvis_company.resolve(company)
    t_now = t_now or now()
    since = t_now - days * 86400 if days else None
    prices = load_prices(store)
    groups, features, legacy = {}, 0, 0
    for path, own_dir in sorted(_company_task_files(store, comp)):
        s = read_stats(path)
        if not s or not s.get("aggregate"):
            continue
        if s.get("company") not in ((comp["id"], None, "") if own_dir else (comp["id"],)):
            continue
        started = (s.get("totals") or {}).get("started_ts")
        if since and (not started or started < since):
            continue
        features += 1
        rows = s.get("owner_models")
        if rows is None:
            legacy += 1
            rows = _legacy_owner_models(s)
        key_feature = f"{s.get('project')}/{s.get('task')}"
        for r in rows:
            g = groups.setdefault((r["owner"], r["model"]), {"owner": r["owner"], "model": r["model"], "tokens": zero_tokens(),
                                                             "features": set()})
            _merge_tokens(g["tokens"], r.get("tokens"))
            g["features"].add(key_feature)
    out = owner_model_list(groups.values(), prices)
    for r in out:
        r["features"] = len(groups[(r["owner"], r["model"])]["features"])
    total = sum((r["cost"] or {}).get("total_usd", 0) for r in out)
    for r in out:
        r["share"] = round((r["cost"] or {}).get("total_usd", 0) / total, 4) if total else None
    out.sort(key=lambda r: (-((r["cost"] or {}).get("total_usd") or 0), -r["tokens"]["total"]))
    return {"company": comp["id"], "days": days, "generated": iso(t_now), "features": features,
            "features_without_detail": legacy, "cost_usd": round(total, 4), "rows": out}


ROUTER_DIR = "router"
ROUTER_FILE = "router.jsonl"
ROUTER_DAYS = 30        # the router dashboard shows the last 30 days
ROUTER_RECENT = 40      # and the last 40 decisions


def router_path(store):
    return os.path.join(store.dir, ROUTER_DIR, ROUTER_FILE)


def record_router(record, store=None):
    """Records a decision of the /jarvis router (`jev` event of the root block). Best effort; True = recorded."""
    try:
        store = store or Store.from_env()
        if store is None:
            return False
        rec = dict(record, ts=record.get("ts") or now(), sid=record.get("sid") or jarvis_paths.session_id())
        os.makedirs(os.path.dirname(router_path(store)), exist_ok=True)
        with store.lock("router"):
            append_jsonl(router_path(store), [rec])
        ensure_dashboard(store, wait=0.0)
        return True
    except Exception as e:  # noqa: BLE001 - statistics never get in the way of the decision
        if store:
            store.log_error("router", e)
        return False


ROUTE_OUTCOME_WINDOW = 900  # seconds after a `route` decision in which the dispatch counts as its outcome


def reconcile_router(store, events):
    """Copies of the router's `route` events with the agreement filled in from what the session did next: the first
    subagent started (sub_start, agent name after the last `:`), the jarvis-dev skill or a compact run
    (`execucao` with the quick profile) within ROUTE_OUTCOME_WINDOW. Nothing found, or the answer `none` = not compared."""
    cache = {}
    out = []
    for e in events:
        sid = e.get("sid")
        if e.get("decision") != "route" or e.get("agree") is not None or not sid:
            out.append(e)
            continue
        if sid not in cache:
            p = store.session_events(sid)
            cache[sid] = sorted(read_jsonl(p), key=lambda s: s.get("ts") or 0) if os.path.isfile(p) else []
        ts, ans, got = e.get("ts") or 0, str(e.get("answer") or ""), None
        for s in cache[sid]:
            sts = s.get("ts") or 0
            if sts <= ts:
                continue
            if sts > ts + ROUTE_OUTCOME_WINDOW:
                break
            t = s.get("t")
            if t == "sub_start" and s.get("atype"):
                got = str(s["atype"]).split(":")[-1].strip()
                break
            if t == "skill" and "jarvis-dev" in str(s.get("skill") or ""):
                got = "jarvis-dev"
                break
            if t == "skill" and "jarvis-docs" in str(s.get("skill") or ""):
                got = "jarvis-docs"
                break
            if t == "execucao" and str(s.get("profile") or "") == "quick":
                got = "jarvis-quick"
                break
            if t == "execucao" and str(s.get("profile") or "") == "docs":
                got = "jarvis-docs"
                break
        if got and ans and ans != "none":
            e = dict(e, agree=_same_agent(got, ans), agree_by="outcome", outcome=got)
        out.append(e)
    return out


def router_snapshot(store, t_now=None):
    """Summary of the /jarvis router for the dashboard: the same `jev` block of the flows + the recent decisions. None without records."""
    path = router_path(store)
    if not os.path.exists(path):
        return None
    t_now = t_now or now()
    events = [e for e in read_jsonl(path) if e.get("t") == "jev" and (e.get("ts") or 0) >= t_now - ROUTER_DAYS * 86400]
    if not events:
        return None
    events.sort(key=lambda e: e.get("ts") or 0)
    events = reconcile_router(store, events)
    recent = [{"ts": iso(e.get("ts")), "decision": e.get("decision"), "answer": e.get("answer"), "action": e.get("action"),
               "confidence": e.get("confidence"), "input_tokens": int(e.get("input_tokens") or 0),
               "cached": bool(e.get("cached")), "sid": (e.get("sid") or "")[:8]} for e in events[-ROUTER_RECENT:]][::-1]
    return {"key": "roteador", "kind": "router", "days": ROUTER_DAYS, "jev": summarize_jev(events), "recent": recent,
            "first": iso(events[0].get("ts")), "last": iso(events[-1].get("ts")), "generated": iso(t_now),
            "generated_ts": t_now, "sessions": len({e.get("sid") for e in events if e.get("sid")}),
            "jarvis_version": jarvis_version()}


def consolidate(target, t_now=None, aggregate=True):
    """Reads the events and the transcript of ONE session, writes its statistics.json and returns the dictionary.

    With `aggregate` (default) and a bound task, it then regenerates the feature aggregate
    (statistics.json/.md in the task folder) - see aggregate_task().
    """
    t_now = t_now or now()
    store = target.store
    all_events = read_jsonl(target.events)
    all_events.sort(key=lambda e: e.get("ts", 0))
    events, flow_end, next_tk, first_flow = flow_events(all_events, target)
    # A gate reporting its own run (gate_signal.py) is the fallback of a session without hooks: once a hook of the tool
    # has written to this flow, the hooks tell everything and the self-reports are left out (nothing counted twice).
    hooks_seen = any(from_hooks(e) for e in events)
    self_reports = sum(1 for e in events if e.get("src") == SELF_SRC and e.get("t") == "gate")
    if hooks_seen:
        events = [e for e in events if e.get("src") != SELF_SRC]

    sessions = {}
    for e in events:
        sid = e.get("sid") or "manual"
        s = sessions.setdefault(sid, {"sid": sid, "tp": None, "first": e.get("ts"), "last": e.get("ts")})
        s["last"] = max(s["last"] or 0, e.get("ts") or 0)
        if e.get("tp"):
            s["tp"] = e["tp"]
    # transcript: the session state keeps the most recent path; the `session`/`bind` events are the fallback
    state_tp = (read_json(store.session_state(target.sid)) or {}).get("tp")
    any_tp = next((e.get("tp") for e in all_events if e.get("tp")), None)
    for s in sessions.values():
        s["tp"] = state_tp or s["tp"] or any_tp

    latest_ts = max((s["last"] or 0) for s in sessions.values()) if sessions else None

    # ---- multi-system mode: is this flow a lane (one system) or the orchestration? Without `raias` in the execution,
    # `lanes_rec` is None and nothing below changes (the one-system-at-a-time flow stays the same).
    lanes_rec = exec_lanes(all_events, target.ex) if target.ex else None
    if lanes_rec and not (target.orch or target.tk in lane_keys(lanes_rec)):
        lanes_rec = None
    want_lane = (target.tk or "") if lanes_rec else None   # "" = orchestration
    lane_list = (lanes_rec or {}).get("lanes") or []
    lane_cwd = (lanes_rec or {}).get("cwd")
    agent_lane, main_cmd = {}, {}

    def lane_ok(lane):
        return want_lane is None or lane == "*" or (lane or "") == want_lane

    def cmd_lane(cmd):
        return lane_of_command(cmd, lane_cwd, lane_list, store) or ""

    # ---- transcripts: tokens, activity and commands of the subagents
    usage = []          # (ts, in, out, cr, cw, owner, sid)
    t_cmds = []         # (ts, tuid, command, ok, sid, run_gate verdicts, came from a background task, owner)
    bg_jobs = []        # background commands (main thread and subagents)
    v_reads = []        # (ts, sid): Verifier checklist read by the main thread
    nav_rows = []       # (ts, category, characters, file, owner): code reading (summarize_reading)
    agents = {}
    tokens_available = False

    def take_cmds(scan, sid, lo, hi=None, bounded=True, owner="main"):
        lane_filter = lanes_rec is not None and owner == "main"  # subagent: its lane has already been decided
        for row in scan["cmds"]:
            ts, tuid, cmd, ok = row[:4]
            if lane_filter:
                main_cmd[tuid] = cmd
                if not lane_ok(cmd_lane(cmd)):
                    continue
            if not bounded or (ts >= lo and (hi is None or ts <= hi)):
                t_cmds.append((ts, tuid, cmd, ok, sid, row[4] if len(row) > 4 else [], bool(row[5]) if len(row) > 5 else False, owner))
        for job in (scan.get("bg") or {}).values():
            if lane_filter:
                main_cmd.setdefault(job.get("tuid"), job.get("gate") or job.get("cmd") or "")
                if not lane_ok(cmd_lane(job.get("gate") or job.get("cmd") or "")):
                    continue
            if job.get("start") and (not bounded or (job["start"] >= lo and (hi is None or job["start"] <= hi))):
                bg_jobs.append(dict(job, sid=sid))
    for s in sessions.values():
        tp = s["tp"]
        if not tp or not os.path.exists(tp):
            continue
        tokens_available = True
        lo = (s["first"] or 0) - (2 if first_flow else 0)  # the next flow starts exactly at the `bind`
        # did the session move on to another feature? the responses after that belong to the next flow
        hi = flow_end if flow_end else (None if s["last"] == latest_ts else (s["last"] or 0) + 120)
        main = scan_transcript(store, tp)
        main_here = lane_ok("")  # multi-system: the main thread is the orchestration
        if main_here:
            for rec in main["recs"].values():
                if rec[0] >= lo and (hi is None or rec[0] <= hi):
                    usage.append((*rec, "main", s["sid"]))
        take_cmds(main, s["sid"], lo, hi)
        if main_here:
            v_reads.extend((ts, s["sid"]) for ts in main.get("vreads") or [] if ts >= lo and (hi is None or ts <= hi))
            nav_rows.extend((*row[:4], "main") for row in main.get("nav") or [] if row[0] >= lo and (hi is None or row[0] <= hi))
        for fpath in subagent_files(tp):
            aid = os.path.basename(fpath)[len("agent-"):-len(".jsonl")]
            sub = scan_transcript(store, fpath)
            if not sub["first"] or sub["first"] < lo or (hi is not None and sub["first"] > hi):
                continue
            meta = read_json(fpath[:-len(".jsonl")] + ".meta.json") or {}
            lane_by = None
            if lanes_rec is not None:  # each subagent belongs to ONE lane (or to the orchestration), never to several
                lane, lane_by = lane_of_agent(meta, sub, lane_list)
                agent_lane[aid] = lane or ""
                if not lane_ok(lane or ""):
                    continue
            # End of the subagent: the `finished` of the .meta.json is the reliable signal. Claude Code no longer writes the
            # final response (stop_reason end_turn) to the subagent transcript, and the SubagentStop of the skill hook does not arrive.
            done = meta.get("finished") is True or sub.get("stop") == "end_turn"
            a = agents.setdefault(aid, {"id": aid, "type": meta.get("agentType"), "description": meta.get("description"),
                                        "start": sub["first"], "last": sub["last"], "tokens": zero_tokens(),
                                        "ended": done, "sid": s["sid"]})
            if lane_by:
                a["lane"], a["lane_by"] = agent_lane[aid] or None, lane_by
            a["last"] = sub["last"]
            try:
                a["fmtime"] = os.path.getmtime(fpath)
            except OSError:
                pass
            a["ended"] = a.get("ended") or done
            for rec in sub["recs"].values():
                usage.append((*rec, aid, s["sid"]))
                add_tokens(a["tokens"], rec)
            nav_rows.extend((*row[:4], aid) for row in sub.get("nav") or [])
            take_cmds(sub, s["sid"], lo, bounded=False, owner=aid)

    if lanes_rec is not None:  # only the events of this lane (or of the orchestration) and the ones that apply to all
        events = [e for e in events if lane_ok(event_lane(e, main_cmd, agent_lane, lane_list, lane_cwd, store))]

    for e in events:
        if e.get("t") in ("sub_start", "sub_stop") and e.get("aid"):
            a = agents.setdefault(e["aid"], {"id": e["aid"], "type": e.get("atype"), "description": None,
                                             "start": e["ts"], "last": e["ts"], "tokens": zero_tokens(),
                                             "ended": False, "sid": e.get("sid")})
            a["type"] = a["type"] or e.get("atype")
            if e["t"] == "sub_start":
                a["start"] = min(a["start"] or e["ts"], e["ts"])
            else:
                a["ended"] = True
                a["last"] = max(a["last"] or e["ts"], e["ts"])
    for e in events:  # Codex: the tokens come from its PostModelRequest hook (`usage` events), not from a transcript
        if e.get("t") != "usage":
            continue
        rec = (e.get("ts") or 0, int(e.get("in") or 0), int(e.get("out") or 0), int(e.get("cr") or 0), int(e.get("cw") or 0),
               e.get("model") or None, 0)
        owner = e["aid"] if e.get("aid") in agents else "main"
        usage.append((*rec, owner, e.get("sid") or "manual"))
        if owner != "main":
            add_tokens(agents[owner]["tokens"], rec)
        tokens_available = True
    for a in agents.values():  # the company's custom agents (description `[custom] <Stage> - <name>`)
        cd = custom_desc(a.get("description"))
        if cd:
            a["custom_stage"], a["custom"] = cd
            continue
        gd = guardrail_desc(a.get("description"))  # the guardrail check: same treatment, a record of its own
        if gd:
            (a["custom_stage"], a["custom"]), a["extra_kind"] = gd, "guardrail"

    # ---- initial prompt (typed by the user, `initial`), skill summary (`stats.py prompt`) and company
    prompt, company, language = None, None, None
    for e in events:
        if e.get("t") == "prompt_summary" and e.get("text"):
            prompt = {**(prompt or {}), "summary": e["text"], "files": list(e.get("files") or []), "recorded": iso(e.get("ts"))}
        if e.get("t") == "user_prompt" and e.get("text") and not (prompt or {}).get("initial"):
            prompt = {**(prompt or {}), "initial": {"text": e["text"], "recorded": iso(e.get("ts"))}}
        if e.get("company"):
            company = e["company"]
        if e.get("language"):  # --language (or --idioma) in a skill command: the user asked for another language
            language = e["language"]
    company = company or company_for(target.project_dir)
    if not language:  # the stored one holds while the company is the same (the company may arrive after the first event)
        prev = read_json(target.json) or {}
        language = resolve_md_language(company, stored=prev.get("language") if prev.get("company") == company else None)
    jev_summary = summarize_jev(reconcile_jev(events, target.project_dir, target.task))

    # ---- signals in order
    def classified(cmd, ok, verdicts):
        gates = classify(cmd)
        for i, g in enumerate(gates):
            g["ok"] = ok if i == len(gates) - 1 else True
        return apply_gate_verdicts(gates, verdicts)

    # Gate that went to the background: the hook only saw the launch; the result comes from the <task-notification>.
    bg_done = {tuid: classified(cmd, ok, verd) for ts, tuid, cmd, ok, sid, verd, bg, owner in t_cmds if bg}
    seen_tuids = {e.get("tuid") for e in events if e.get("tuid")}
    signals, used = [], {}
    for e in events:
        d = dict(e)
        if d.get("t") in ("gate", "commit") and (d.get("bg") or d.get("tuid") in bg_done):
            done = bg_done.get(d.get("tuid"))
            if done is None:
                d["ok"], d["pending"] = True, True  # still running: signals the stage, counting neither success nor failure
            else:
                k = used[d["tuid"]] = used.get(d["tuid"], -1) + 1
                d["ok"] = done[k]["ok"] if k < len(done) else d.get("ok", True)
        signals.append(d)
    for ts, tuid, cmd, ok, sid, verd, bg, owner in t_cmds:
        if tuid in seen_tuids:
            continue
        seen_tuids.add(tuid)
        for g in classified(cmd, ok, verd):
            g.update(ts=ts, sid=sid, src="transcript", owner=owner)
            signals.append(g)
    for job in bg_jobs:  # background gate still running, without a hook (harness without hooks in the session)
        if job.get("gate") and job["end"] is None and job["tuid"] not in seen_tuids:
            seen_tuids.add(job["tuid"])
            for g in classify(job["gate"]):
                g.update(ts=job["start"], sid=job["sid"], ok=True, pending=True, src="transcript")
                signals.append(g)
    for ts, sid in v_reads:
        signals.append({"t": "vread", "ts": ts, "sid": sid, "src": "transcript"})
    for a in agents.values():
        if not any(e.get("t") == "sub_start" and e.get("aid") == a["id"] for e in events) and a.get("start"):
            signals.append({"t": "sub_start", "ts": a["start"], "aid": a["id"], "atype": a.get("type"),
                            "sid": a.get("sid"), "src": "transcript"})
    signals.sort(key=lambda e: e.get("ts", 0))

    scope, scope_src = None, None
    for e in signals:
        if e.get("t") == "scope" and e.get("scope"):
            scope, scope_src = normalize_scope(e["scope"]) or e["scope"], "declared"  # events of before: Portuguese scope
    # Run profile: `stats.py start --profile` writes it in the `execucao` event; `stats.py profile` (any time after) in a
    # `profile` event - the last one wins. Without any of them (older runs included): full.
    exec_ev = next((e for e in all_events if e.get("t") == "execucao" and e.get("ex") == target.ex), None) if target.ex else None
    profile = normalize_profile((exec_ev or {}).get("profile")) or DEFAULT_PROFILE
    for e in signals:
        if e.get("t") == "profile" and normalize_profile(e.get("profile")):
            profile = normalize_profile(e["profile"])
    if docs_mode_of(target.task):  # docs-as-is / docs-to-be only exist in jarvis-docs: a run opened without --profile docs
        profile = "docs"            # (the hook opened it first, or `start` without the flag) is still a documentation run
    tasks_total = count_tasks(target.project_dir, target.task, profile) if target.task else None
    if not scope and tasks_total:
        scope, scope_src = infer_scope(tasks_total), "inferred from tasks.md"

    # Resumption: stages another session of this feature finished before this one started are born finished.
    prior = inherited_stages(target, min((e.get("ts") or t_now) for e in events) if events else t_now)
    if prior:
        # An execution that REDOES a stage does not inherit it (nor the following ones) from the previous executions -
        # otherwise its signals would be ignored (e.g. a new Specify on a feature another execution already took to Validation).
        # - Multi-system: any signal of the stage itself in the lane (gate, subagent or commit).
        # - One system at a time: only a gate that CLOSES again, successfully, a stage from Specify onwards. The resumption
        #   (validate_constitution --retomada, validate_tasks --commits, commits that continue the Execute) does not close a
        #   stage already finished, and the Constitution is revalidated in every execution - neither cancels the inheritance.
        redone = set()
        for e in signals:
            if lanes_rec is not None:
                if e.get("t") == "gate" and not (e.get("script") == "run_gate" and not e.get("level")):
                    redone.add(gate_effect(e)[0])
                elif e.get("t") == "commit":
                    redone.add("execute")
                elif e.get("t") == "sub_start" and not (agents.get(e.get("aid")) or {}).get("custom_stage"):
                    redone.add(agent_stage(e.get("atype")) or stage_from_description((agents.get(e.get("aid")) or {}).get("description")))
            elif e.get("t") == "gate" and e.get("ok", True) and not e.get("pending"):
                fin = gate_effect(e)[1]
                if fin and fin != "constitution":
                    redone.add(fin)
        redone = [IDX[s] for s in redone if s in IDX]
        if redone:
            prior = {k for k in prior if IDX[k] < min(redone)}
    tl = Timeline(scope, profile)
    if prior:
        tl.done.update(prior)
        tl.last_end = max((k for k in prior if k != tl.final and k not in tl.na), key=IDX.get, default=None)
    gates = {}
    commits_ok, rework_commits = 0, 0
    for e in signals:
        ts, t = e.get("ts", 0), e.get("t")
        if t == "mark":
            st = e.get("stage")
            if st in MARK_END:  # `end` (and `fim`, written before): the final stage of the profile
                tl.end(tl.final, ts, explicit=True)
            elif st in IDX:
                tl.signal(st, ts, explicit=True)
        elif t in ("gate", "commit"):
            if t == "gate" and e.get("script") == "run_gate" and not e.get("level"):
                continue  # run_gate requires --level: without it, the event came from a mention (grep/printf)
            sig, fin = gate_effect(e)
            if e.get("pending"):  # in the background, no result yet: only shows the stage in progress
                tl.signal("execute" if t == "commit" else sig, ts, strong=True if t == "commit" else gate_strength(e))
                continue
            if t == "commit":
                if e.get("ok", True):
                    commits_ok += 1
                    if tl.current() == "verifier" or "verifier" in {s["stage"] for s in tl.segs}:
                        rework_commits += 1
                tl.signal("execute", ts, rework=tl.current() == "verifier", strong=e.get("ok", True))
            else:
                g = gates.setdefault(e["script"], {"script": e["script"], "runs": 0, "fails": 0, "last_ok": None})
                g["runs"] += 1
                if not e.get("ok", True):
                    g["fails"] += 1
                else:
                    g["last_ok"] = ts
                strong = gate_strength(e)
                tl.signal(sig, ts, strong=strong)
                if fin:
                    tl.end(fin, ts, strong=strong)
        elif t == "sub_start":
            stg = agent_stage(e.get("atype"))
            if (agents.get(e.get("aid")) or {}).get("custom_stage"):
                stg = None  # custom agent: runs after the exit gate of its stage - it does not move the timeline
            elif stg is None and lanes_rec is not None:  # multi-system: fork without a type - the stage comes from the description
                stg = stage_from_description((agents.get(e.get("aid")) or {}).get("description"))
            tl.signal(stg, ts)
            tl.activity(ts)
        elif t == "vread":
            # Inline Verifier (degraded mode): the main thread opened the Verifier checklist. Weak signal - before Tasks
            # is approved it does not count; inside the Validation (Verifier again after fixes) it does not change the stage either.
            tl.signal("verifier", ts, strong=False)
        elif t in ("prompt", "tool", "skill"):
            tl.activity(ts)

    # ---- active / waiting intervals
    points = []
    for e in events:
        if e.get("t") in WAIT_EVENTS:
            points.append((e["ts"], "w", e.get("sid") or "manual"))
        elif e.get("t") not in ("session",):
            points.append((e["ts"], "a", e.get("sid") or "manual"))
    for u in usage:
        if u[0]:
            points.append((u[0], "a", u[8]))  # u = (*rec[0..6], owner, sid)
    for job in bg_jobs:  # the end notice of a background command wakes the model up: it is activity
        if job["end"] is not None and background_working(job):
            points.append((job["end"], "a", job["sid"]))
    finished = tl.finished
    live_until = None if finished else (flow_end or t_now)  # a flow superseded by the next feature stops at the `bind`
    if latest_ts and not finished and t_now - latest_ts > 6 * 3600:
        live_until = None
    intervals = build_intervals(points, live_until)
    bg_windows = []
    for job in bg_jobs:
        if background_working(job):
            stop = job["end"] if job["end"] is not None else min(live_until or job["start"], job["start"] + BG_CAP)
            if stop > job["start"]:
                bg_windows.append((job["start"], stop))
    # Multi-system mode, orchestration: the main thread ends the turn to wait for the subagents and the commands
    # of the systems, which count in the lane of each one. The busy periods of the lanes are not a wait for the user either.
    lane_snaps = lane_stats(store, target, lanes_rec) if lanes_rec is not None and target.orch else {}
    for snap in lane_snaps.values():
        for ws, we in snap.get("busy") or []:
            we = min(we, live_until) if live_until else we
            if we > ws:
                bg_windows.append((ws, we))
    intervals = busy_as_active(intervals, bg_windows)

    # ---- aggregates per stage
    horizon = finished or t_now
    stage_rows = []
    per_stage_tokens = {k: zero_tokens() for k in STAGE_KEYS}
    ordered = sorted(tl.segs, key=lambda s: s["start"])

    def stage_at(ts):
        for sg in reversed(ordered):  # on the boundary between two stages the one that is starting wins
            if sg["start"] <= ts <= (sg["end"] or horizon):
                return sg["stage"]
        prev = [sg for sg in ordered if sg["start"] <= ts]
        if prev:
            return prev[-1]["stage"]
        return ordered[0]["stage"] if ordered else tl.first

    # After the end of the flow the session often goes on (opening the PR, answering the review, a fix after the PR).
    # That consumption belongs to no stage: before, it all fell on the last one and made it look far more expensive
    # than it is. The boundary is the first message of the user after the final gate - the closing turn of the stage
    # (summary, Handoff) still belongs to it. A stage opened again after the end (delivery on demand) keeps its own.
    after_since = min((e["ts"] for e in events if finished and e.get("t") == "prompt" and (e.get("ts") or 0) > finished),
                      default=None)
    reopened = [sg for sg in ordered if finished and sg["start"] > finished]

    def after_flow(ts):
        if after_since is None or not ts or ts < after_since:
            return False
        return not any(sg["start"] <= ts <= (sg["end"] or t_now) for sg in reopened)

    total_tokens = zero_tokens()
    prices = load_prices(store)
    per_stage_cost = {k: 0.0 for k in STAGE_KEYS}
    after = {"tokens": zero_tokens(), "cost_usd": 0.0, "messages": 0, "since": iso(after_since), "since_ts": after_since}
    for u in usage:
        add_tokens(total_tokens, u)
        if after_flow(u[0]):
            add_tokens(after["tokens"], u)
            after["cost_usd"] += rec_cost(u, price_for(u[5], prices))
            after["messages"] += 1
            continue
        stage_key = stage_at(u[0] or horizon)
        add_tokens(per_stage_tokens[stage_key], u)
        per_stage_cost[stage_key] += rec_cost(u, price_for(u[5], prices))
    after["cost_usd"] = round(after["cost_usd"], 6)
    for a in agents.values():
        a["stage"] = a.get("custom_stage") or stage_at(a["start"] or horizon)

    # ---- models (message.model), estimated cost per model and agents used
    models = {}
    for u in usage:
        m = models.setdefault(u[5] or "unknown", {"name": u[5] or "unknown", "tokens": zero_tokens(), "owners": set()})
        add_tokens(m["tokens"], u)
        m["owners"].add("main" if u[7] == "main" else (_agent_short(agents.get(u[7], {}).get("type")) or u[7]))
    model_rows = sorted(({"name": m["name"], "tokens": m["tokens"], "owners": sorted(m["owners"], key=_owner_order),
                          "cost": cost_of(m["tokens"], price_for(m["name"], prices))} for m in models.values()),
                        key=lambda m: -m["tokens"]["total"])
    owner_models = {}  # who (main thread or agent) spent how much on which model: the base of `stats.py models`
    for u in usage:
        owner = "main" if u[7] == "main" else (_agent_short(agents.get(u[7], {}).get("type")) or u[7])
        g = owner_models.setdefault((owner, u[5] or "unknown"), {"owner": owner, "model": u[5] or "unknown", "tokens": zero_tokens()})
        add_tokens(g["tokens"], u)
    owner_model_rows = owner_model_list(owner_models.values(), prices)
    total_cost = sum_costs([m["cost"] for m in model_rows if m["cost"]])
    total_cost["priced_tokens"] = sum(m["tokens"]["total"] for m in model_rows if m["cost"])
    total_cost["unpriced_tokens"] = sum(m["tokens"]["total"] for m in model_rows if not m["cost"])
    total_cost["unknown_models"] = [m["name"] for m in model_rows if not m["cost"]]
    total_cost["cache_write_1h_tokens"] = total_tokens["cache_write_1h"]
    main_models = [m for m in model_rows if "main" in m["owners"]]
    primary_model = (main_models or model_rows)[0]["name"] if model_rows else None
    agents_used = {}
    for a in agents.values():
        short = f"{'guardrail' if a.get('extra_kind') == 'guardrail' else 'custom'}:{a.get('custom') or '-'}" if a.get("custom_stage") else (_agent_short(a.get("type")) or a["id"])
        g = agents_used.setdefault(short, {"name": short, "runs": 0, "tokens": zero_tokens(), "stages": set()})
        g["runs"] += 1
        for k in g["tokens"]:
            g["tokens"][k] += a["tokens"][k]
        if a.get("stage"):
            g["stages"].add(a["stage"])
    agents_rows = sorted(({"name": g["name"], "runs": g["runs"], "tokens": g["tokens"], "stages": sorted(g["stages"], key=IDX.get)}
                          for g in agents_used.values()), key=lambda g: (-g["runs"], g["name"]))

    in_stage_wait = 0.0
    for key, name in STAGES:
        segs = [s for s in ordered if s["stage"] == key]
        active = sum(overlap(intervals, s["start"], s["end"] or horizon, "active") for s in segs)
        waiting = sum(overlap(intervals, s["start"], s["end"] or horizon, "waiting") for s in segs)
        in_stage_wait += waiting
        wall = sum((s["end"] or horizon) - s["start"] for s in segs)
        status = tl.status(key)
        stage_rows.append({
            "key": key, "name": PROFILE_STAGE_NAMES.get(profile, {}).get(key, name), "status": status, "status_label": STATUS_PT.get(status, status),
            "start": iso(segs[0]["start"]) if segs else None,
            "end": iso(segs[-1]["end"]) if segs and segs[-1]["end"] else None,
            "start_ts": segs[0]["start"] if segs else None,
            "end_ts": segs[-1]["end"] if segs else None,
            "segments": len(segs), "provisional": bool(segs and segs[-1]["prov"]),
            "inherited": key in prior and not segs,  # finished in another session of this feature
            "active_s": round(active, 1), "waiting_s": round(waiting, 1), "wall_s": round(wall, 1),
            "tokens": per_stage_tokens[key],
            "cost_usd": round(per_stage_cost[key], 6),
            # a stage the profile does not have at all (docs: Specify, Plan): left out of the dashboard and statistics.md
            **({"hidden": True} if key in PROFILE_HIDDEN.get(profile, ()) else {}),
        })

    total_active = sum(e - s for s, e, k in intervals if k == "active")
    total_wait = sum(e - s for s, e, k in intervals if k == "waiting")
    first_ts = min((s["first"] or 0) for s in sessions.values()) if sessions else None

    # ---- live state
    last_point = max(points, key=lambda p: p[0]) if points else None
    if finished:
        live = {"state": "done", "since": iso(finished)}
    elif not last_point:
        live = {"state": "idle", "since": None}
    else:
        idle = t_now - last_point[0]
        if last_point[1] == "w":
            state = "waiting" if idle <= WAIT_CAP else "paused"
        else:
            state = "active" if idle <= ACTIVE_CAP else "offline"
        if tl.cur is None and state in ("waiting", "paused") and tl.last_end:
            state = "between" if state == "waiting" else state
        live = {"state": state, "since": iso(last_point[0]), "since_ts": last_point[0]}
        if last_point[1] == "w":  # what is missing: end of turn, skill question or pending permission
            wait_ev = next((e for e in reversed(events) if e.get("t") in WAIT_EVENTS and e.get("ts") == last_point[0]), None)
            live["waiting_on"] = (wait_ev or {}).get("t") or "stop"
            if live["waiting_on"] == "ask":
                live["ask_headers"] = list((wait_ev or {}).get("headers") or [])
            elif live["waiting_on"] == "permission":
                live["permission_tool"] = (wait_ev or {}).get("name")
    # Subagents still working (no end of turn in the transcript, with recent activity - response line or
    # write to the file) and background commands without an end notice (build, tests - not servers): the main
    # thread is only waiting for them. It is not a wait for the user: no alert.
    running_subs = [a for a in agents.values() if not a.get("ended")
                    and t_now - max(a.get("last") or 0, a.get("fmtime") or 0, a.get("start") or 0) <= ACTIVE_CAP]
    running_bg = [j for j in bg_jobs if j["end"] is None and background_working(j) and t_now - j["start"] <= BG_CAP]
    if running_subs:
        live["subagents_running"] = len(running_subs)
    if running_bg:
        live["background_running"] = len(running_bg)
    if ((running_subs or running_bg) and not finished and live.get("state") in ("waiting", "between", "paused", "offline")
            and live.get("waiting_on", "stop") == "stop"):
        live["state"] = "active"
        live.pop("waiting_on", None)
        last_busy = max([max(a.get("last") or 0, a.get("fmtime") or 0) for a in running_subs] + [j["start"] for j in running_bg])
        live["since"], live["since_ts"] = iso(last_busy), last_busy
    # Orchestration: subagents and background commands running in the systems (freshly consolidated summary of each
    # lane) also hold the alert - the main thread only waits for them.
    busy_lanes = [s["live"] for s in lane_snaps.values()
                  if not is_done(s.get("status")) and t_now - (s.get("generated_ts") or 0) <= ACTIVE_CAP
                  and ((s.get("live") or {}).get("subagents_running") or (s.get("live") or {}).get("background_running"))]
    if (busy_lanes and not finished and live.get("state") in ("waiting", "between", "paused", "offline")
            and live.get("waiting_on", "stop") == "stop"):
        live["state"] = "active"
        live.pop("waiting_on", None)
        last_busy = max(lv.get("since_ts") or 0 for lv in busy_lanes)
        if last_busy:
            live["since"], live["since_ts"] = iso(last_busy), last_busy
    # Lane (one system in multi-system mode): periods in which its subagents and background commands worked,
    # so that the orchestration does not count that time as a wait for the user (lane_stats).
    lane_busy = None
    if lanes_rec is not None and not target.orch:
        running_ids = {a["id"] for a in running_subs}
        lane_busy = [[round(a["start"], 3), round(t_now if a["id"] in running_ids else max(a.get("last") or 0, a["start"]), 3)]
                     for a in agents.values() if a.get("start")]
        lane_busy += [[round(ws, 3), round(we, 3)] for ws, we in bg_windows]
        lane_busy = sorted(w for w in lane_busy if w[1] > w[0])
    live["stage"] = tl.current() or (tl.last_end if not finished else tl.final)
    live["step"] = live["stage"]  # internal step (seven); `stage` becomes the public stage in public_view

    # ---- end: the final gate (finished) or the moment the session became idle (updated on every pause)
    last_activity_ts = last_point[0] if last_point else None
    if finished:
        ended_ts, ended_reason = finished, DONE
    elif live["state"] == "active" or last_activity_ts is None:
        ended_ts, ended_reason = None, None
    else:
        ended_ts, ended_reason = last_activity_ts, IDLE

    gate_tasks = [e["task"] for e in signals if e.get("t") == "gate" and e.get("task")]
    exec_status = tl.status("execute") if tl.status("verifier") != "running" else "running"
    # The cycle of each task (red, gate, commit check, commit; one line per attempt) and who is running what: every owner
    # still working (the main thread, each worker that has not ended) has its own current task.
    exec_start = min((s["start"] for s in ordered if s["stage"] == "execute"), default=None)
    steps = task_steps(signals, usage if tokens_available else (),
                       dict({a["id"]: a.get("start") for a in agents.values()}, main=exec_start), t_now)
    busy_owners = {"main"} | {a["id"] for a in agents.values() if not a.get("ended")}
    parallel = [tid for tid, info in steps.items() if info["owner"] in busy_owners and info["attempts"]
                and "commit" not in info["attempts"][-1]] if exec_status == "running" else []
    exec_tasks = (task_list(target.project_dir, target.task, gate_tasks, committed_tasks(signals), exec_status, profile, parallel)
                  if target.task else [])
    rework_tokens = apply_task_steps(exec_tasks, steps, tokens_available) if profile != "docs" else None
    if exec_tasks and profile != "docs":  # test first: the red -> green of each task, read from the gate-log
        tdd = task_tdd(target.project_dir, target.task)
        for x in exec_tasks:
            if x["id"] in tdd and not TESTS_NONE_RE.search(x.get("spec") or ""):
                x["tdd"] = tdd[x["id"]]
    execute = {
        "tasks": exec_tasks,
        "tasks_total": tasks_total,
        # docs profile: documents generated (stamped), not commits - the flow does not commit
        "done": (sum(1 for x in exec_tasks if x["status"] == "done") if profile == "docs"
                 else min(commits_ok, tasks_total) if tasks_total else commits_ok),
        "commits": commits_ok,
        "rework_commits": rework_commits,
        "gate_log": gate_log_summary(target.project_dir, target.task),
    }
    if rework_tokens is not None and steps:  # tokens spent in attempts of a task that ended on a failed gate or commit check
        execute["rework_tokens"] = rework_tokens
    warnings = stage_warnings(target.project_dir, target.task, tl, profile, tasks_started=bool(steps),
                              since=min((e.get("ts") or t_now) for e in events) if events else None)

    rtk_summary = summarize_rtk(store, events, open_flow=not finished and not next_tk, model=primary_model)
    jv = (exec_ev or {}).get("jv") or None
    stats = {
        "version": SCHEMA_VERSION,
        "key": target.key,
        "project": target.project,
        "project_dir": target.project_dir,
        "task": target.task,
        "company": company,
        "language": language,  # language of statistics.md (the artifacts' one); the texts of this JSON do not change with it
        "pending_task": target.task is None,
        "sid": target.sid,
        "task_key": target.task_key,
        "ex": target.ex,
        # execution number in the ID_Task (the _vN of the documents); flow older than the executions = the "legado" execution
        "execucao": target.n or (legacy_execution(target.project_dir, target.task) if target.task else None),
        "aggregate": False,
        "superseded_by": next_tk,  # the session moved on to this feature (None = still in this flow)
        "generated": iso(t_now),
        "generated_ts": t_now,
        "status": DONE if finished else IN_PROGRESS,
        "live": live,
        # what happened, most recent first (dashboard list "Events"): stages, gates, commits, subagents, questions
        "events": flow_activity(signals, ordered, agents, profile, live),
        # an artifact of a later stage exists while an earlier stage was never approved by its gate - only when there is one
        **({"warnings": warnings} if warnings else {}),
        "current_stage": tl.current(),
        "scope": scope,
        "scope_source": scope_src,
        "profile": profile,  # full | quick (compact flow); runs without the event are full
        "tokens_available": tokens_available,
        "hooks_seen": hooks_seen,
        # gates that told their own run (session without hooks; gate_signal.py) - only when there is one
        **({"self_reports": self_reports} if self_reports and not hooks_seen else {}),
        "model": primary_model,
        "models": model_rows,
        "owner_models": owner_model_rows,
        "agents_used": agents_rows,
        "prompt": prompt,
        "jev": jev_summary,
        "rtk": rtk_summary,
        "leitura": summarize_reading(nav_rows, stage_at, lambda o: "main" if o == "main" else (agents.get(o) or {}).get("type") or "subagent"),
        "jarvis_version": jv,
        "artifacts": list_artifacts(target.project_dir, target.task, profile, company, target.project),
        # docs profile: the documentation directory of the mode - the second root the dashboard serves the artifacts from
        **({"docs_dir": docs_location(target.project_dir, target.task, company, target.project)[0]}
           if profile == "docs" else {}),
        "totals": {
            "started": iso(first_ts), "started_ts": first_ts,
            "ended": iso(ended_ts), "ended_ts": ended_ts, "ended_reason": ended_reason,
            "last_activity": iso(last_activity_ts), "last_activity_ts": last_activity_ts,
            "active_s": round(total_active, 1), "waiting_s": round(total_wait, 1),
            "between_stages_s": round(max(0.0, total_wait - in_stage_wait), 1),
            "wall_s": round(horizon - first_ts, 1) if first_ts else 0,
            "tokens": total_tokens,
            "cost": total_cost,
        },
        "pricing": {
            "source": LLM_PRICING_SOURCE, "as_of": LLM_PRICING_DATE,
            "override_file": os.path.join(store.dir, LLM_PRICES_FILE),
            "cache_write_basis": "5 min, except the tokens the transcript reports as 1 h cache",
            "models": {m["name"]: (m["cost"] or {}).get("price_key") for m in model_rows},
        },
        "stages": stage_rows,
        "path": stage_path(ordered, profile),
        "execute": execute,
        "subagents": sorted(
            ({"id": a["id"], "type": a.get("type"), "description": a.get("description"), "stage": a.get("stage"),
              "start": iso(a.get("start")), "duration_s": round((a.get("last") or a["start"]) - a["start"], 1) if a.get("start") else None,
              "status": DONE if a.get("ended") or finished else IN_PROGRESS, "tokens": a["tokens"],
              **({"lane_by": a["lane_by"]} if a.get("lane_by") else {}),
              **({"guardrail" if a.get("extra_kind") == "guardrail" else "custom": a.get("custom") or "-"}
                 if a.get("custom_stage") else {})}
             for a in agents.values()),
            key=lambda a: a["start"] or ""),
        "gates": sorted(gates.values(), key=lambda g: GATE_SCRIPTS.index(g["script"])),
        "sessions": [{"sid": s["sid"], "start": iso(s["first"]), "last": iso(s["last"])} for s in sessions.values()],
    }
    if after["messages"]:  # only when the session went on after the end: without it, statistics.json stays as before
        stats["after_flow"] = after
    custom_runs = custom_agent_runs(events, agents, finished)
    if custom_runs:  # only with a custom agent in the flow: without one, statistics.json stays exactly as before
        stats["custom_agents"] = custom_runs
    guardrail_runs = custom_agent_runs(events, agents, finished, kind="guardrail")
    if guardrail_runs:  # only with a guardrails agent in the flow
        stats["guardrails"] = guardrail_runs
    history = read_stats(store.history, []) or []
    stats["forecast"] = forecast(stats, history, target.project, t_now)
    stats["progress"] = progress(stats, history, target.project)  # % of the whole process (label at the top of the dashboard)
    stats["steps"] = copy.deepcopy(stats["stages"])  # the eight internal steps: basis of the feature aggregate and of the resumption
    public_view(stats)  # eight internal steps -> seven stages of the flow (Verifier inside the Execute)
    if lanes_rec is not None:  # multi-system mode: role of this flow, general dashboard and the lanes
        stats["multi"] = multi_info(store, target, lanes_rec, lane_snaps)
        if lane_busy is not None:
            stats["busy"] = lane_busy
        if target.orch:
            stats["project"], stats["artifacts"] = "Orchestration", []  # the artifacts stay on the dashboard of each system
            # The orchestration has no stages of its own: its progress is the one of the systems (simple average - each system
            # weighs the same, the same sum one checks on the cards). While a system has no data yet, it counts 0%.
            lanes_ = stats["multi"]["lanes"]
            done_n = sum(1 for x in lanes_ if is_done(x.get("status")))
            pcts = [100 if is_done(x.get("status")) else int(x.get("progress") or 0) for x in lanes_]
            stats["progress"] = {"pct": round(sum(pcts) / len(pcts)) if pcts else 0, "stages": {},
                                 "basis": f"average of the {len(pcts)} systems", "systems_done": done_n, "systems": len(pcts)}

    write_json(target.json, stats)
    if target.md:  # execution: Resume/<ID_Task>/statistics_vN.md/.json, next to the aggregate
        write_text(target.md, render_md(stats))
        write_json(target.resume_json, stats)
    if aggregate and target.task:  # the feature is the aggregate of the sessions (statistics.json/.md of the task, history)
        aggregate_task(store, target.project, target.project_dir, target.task, t_now)
    return stats


# --------------------------------------------------------------------------- forecast

def _median(values):
    vals = sorted(v for v in values if v and v > 0)
    if not vals:
        return None
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def _estimator(stats, history, project):
    """Common basis of the forecast and of the progress: (scope, history samples, initial estimates, estimate(stage), median per task).

    History of the same project when there are at least 2 features, else of all of them; filtered by the scope
    when possible. estimate(stage) = median of the history or the initial estimate in seconds.
    """
    scope = normalize_scope(stats.get("scope")) or "Medium"
    profile = profile_of(stats)
    same_proj = [h for h in history if h.get("project") == project]
    pool = same_proj if len(same_proj) >= 2 else history
    pool = [h for h in pool if profile_of(h) == profile] or pool  # runs of the same profile first, when there are any
    scoped = [h for h in pool if normalize_scope(h.get("scope")) == scope] or pool  # history of before: Portuguese scope
    defaults = QUICK_MINUTES if profile == "quick" else DOCS_MINUTES if profile == "docs" else DEFAULT_MINUTES[scope]

    def estimate(stage):
        v = _median([h.get("stages", {}).get(stage) for h in scoped])
        return v if v else defaults[stage] * 60

    return scope, scoped, defaults, estimate, _median([h.get("per_task_s") for h in scoped])


def progress(stats, history, project):
    """Percentage of the whole process already done, weighted by the forecast time of each stage.

    Each stage weighs its forecast time (history or initial estimate; the Execute weighs the estimate per
    task × total of tasks). A finished stage counts in full; the one in progress counts the fraction of the forecast
    already spent (in the Execute, the fraction of finished tasks) capped at 95% - a stage only closes through the gate;
    a skipped stage, or the Plan not started yet in a scope that normally skips it, stays out of the sum. 100% only with
    the feature finished (Delivery gate).
    """
    if is_done(stats["status"]):
        return {"pct": 100, "basis": DONE, "stages": {}}
    scope, scoped, defaults, estimate, per_task_hist = _estimator(stats, history, project)
    per_task = per_task_hist or defaults["execute_task"] * 60
    ex = stats["execute"]
    rows = {r["key"]: r for r in stats["stages"]}
    total_w = done_w = 0.0
    detail = {}
    for key in STAGE_KEYS:
        row = rows[key]
        st = row["status"]
        if st in ("skipped", "na") or (key == "plan" and st == "pending" and scope not in BIG_SCOPES):
            continue
        if key == "execute":
            total = ex.get("tasks_total") or DEFAULT_TASKS[scope]
            weight = per_task * total
            if st in ("done", "inline"):
                frac = 1.0
            elif st == "running":
                done = min(ex.get("done") or 0, total)
                frac = done / total if total else 0.0
                if frac <= 0 and weight:
                    frac = row["active_s"] / weight
                frac = min(0.95, frac)
            else:
                frac = 0.0
        else:
            weight = estimate(key)
            if st in ("done", "inline"):
                frac = 1.0
            elif st == "running":
                frac = min(0.95, row["active_s"] / weight) if weight else 0.0
            else:
                frac = 0.0
        total_w += weight
        done_w += weight * frac
        detail[key] = {"weight_s": round(weight, 1), "progress": round(frac, 3), "status": st}
    pct = int(round(100 * done_w / total_w)) if total_w else 0
    basis = f"history ({len(scoped)} feature(s))" if scoped else "initial estimate"
    return {"pct": max(0, min(99, pct)), "basis": basis, "stages": detail}


def forecast(stats, history, project, t_now):
    """Remaining active time per stage: history (same project, then all) or initial estimate."""
    if is_done(stats["status"]):
        return {"remaining_s": 0, "eta": None, "per_stage": {}, "basis": DONE, "samples": 0, "overrun": []}
    scope, scoped, defaults, estimate, per_task_hist = _estimator(stats, history, project)
    samples = len(scoped)
    ex = stats["execute"]
    rows = {r["key"]: r for r in stats["stages"]}
    per_stage, overrun = {}, []
    for key in STAGE_KEYS:
        row = rows[key]
        if row["status"] in ("done", "skipped", "inline", "na"):
            continue
        elapsed = row["active_s"] if row["status"] == "running" else 0.0
        if key == "plan" and row["status"] == "pending":
            if scope not in BIG_SCOPES:
                continue
        if key == "execute":
            total = ex.get("tasks_total") or DEFAULT_TASKS[scope]
            done = min(ex.get("done") or 0, total)
            if done >= 1 and elapsed > 0:
                per_task = elapsed / done
            else:
                per_task = per_task_hist or defaults["execute_task"] * 60
            est_total = elapsed + per_task * (total - done) if done >= 1 else per_task * total
        else:
            est_total = estimate(key)
        rem = est_total - elapsed
        if rem < 0:
            overrun.append(key)
            rem = 0.0
        per_stage[key] = round(rem, 1)
    remaining = sum(per_stage.values())
    return {
        "remaining_s": round(remaining, 1),
        "eta": iso(t_now + remaining),
        "eta_ts": t_now + remaining,
        "per_stage": per_stage,
        "basis": f"history ({samples} previous run(s))" if samples else "initial estimate (no history)",
        "samples": samples,
        "scope_used": scope,
        "overrun": overrun,
    }


def record_history(store, stats):
    with store.lock("history"):
        history = read_json(store.history, []) or []
        stages = {r["key"]: r["active_s"] for r in stats["stages"] if r["status"] in ("done", "inline") and r["active_s"] > 0}
        ex = stats["execute"]
        entry = {
            "project": stats["project"], "task": stats["task"], "scope": stats.get("scope"), "profile": profile_of(stats),
            "finished": stats["live"].get("since"), "stages": stages,
            "tasks_total": ex.get("tasks_total"),
            "per_task_s": round(stages["execute"] / ex["tasks_total"], 1) if stages.get("execute") and ex.get("tasks_total") else None,
            "active_s": stats["totals"]["active_s"], "tokens": stats["totals"]["tokens"]["total"],
            "cost_usd": (stats["totals"].get("cost") or {}).get("total_usd"),
        }
        history = [h for h in history if not (h.get("project") == entry["project"] and h.get("task") == entry["task"])]
        history.append(entry)
        write_json(store.history, history[-200:])


# --------------------------------------------------------------------------- public view: seven stages

PUBLIC_STAGE_KEYS = [k for k in STAGE_KEYS if k != "verifier"]


def _public_key(key, profile=None):
    return "execute" if key == "verifier" and profile not in PROFILE_OWN_VERIFIER else key


def stage_path(segs, profile=None):
    """Sequence of the stages the execution went through, in the order of the timeline segments, already in the seven
    public stages (the Verifier counts as Execute) and without consecutive repetition. A step back (e.g. Validation -> Execute)
    shows as an earlier stage after a later one: it is what the "Stage flow" graph of the general summary draws."""
    out = []
    for sg in sorted(segs, key=lambda s: s["start"]):
        k = _public_key(sg["stage"], profile)
        if not out or out[-1] != k:
            out.append(k)
    return out


def public_view(stats):
    """Groups the data into the seven stages of the flow: the Verifier becomes the closing step of the Execute (except
    in the profiles whose Verifier slot is a stage of its own - PROFILE_OWN_VERIFIER: docs, the Verification).

    Runs after the forecast and the history (which use the internal steps). The public Execute adds up
    time, tokens and period of the Verifier and keeps the step in `verifier`; forecast, subagents, agents
    used and current stage are remapped (`current_step` preserves the internal step).
    """
    profile = profile_of(stats)
    rows = {r["key"]: r for r in stats["stages"]}
    ex, ve = rows["execute"], rows["verifier"]
    merged = dict(ex)
    if ve["status"] == "running":
        merged["status"] = "running"
    merged["status_label"] = STATUS_PT.get(merged["status"], merged["status"])
    if ex["start_ts"] is None:
        merged["start"], merged["start_ts"] = ve["start"], ve["start_ts"]
    if ve["status"] == "running":
        merged["end"], merged["end_ts"] = None, None
    elif ve["end_ts"] is not None:
        merged["end"], merged["end_ts"] = ve["end"], ve["end_ts"]
    for k in ("active_s", "waiting_s", "wall_s"):
        merged[k] = round(ex[k] + ve[k], 1)
    merged["tokens"] = {k: ex["tokens"][k] + ve["tokens"][k] for k in ex["tokens"]}
    merged["cost_usd"] = round(ex.get("cost_usd", 0.0) + ve.get("cost_usd", 0.0), 6)
    merged["verifier"] = {k: ve[k] for k in ("status", "status_label", "start", "end", "start_ts", "end_ts",
                                            "segments", "active_s", "waiting_s", "tokens", "cost_usd")}
    if profile not in PROFILE_OWN_VERIFIER:  # docs: the Verification is a stage of its own, nothing is merged
        stats["stages"] = [merged if r["key"] == "execute" else r for r in stats["stages"] if r["key"] != "verifier"]

    fc = stats["forecast"]
    fc["per_step"] = dict(fc["per_stage"])
    per_stage = dict(fc["per_stage"])
    if profile not in PROFILE_OWN_VERIFIER:
        v = per_stage.pop("verifier", None)
        if v is not None:
            per_stage["execute"] = round(per_stage.get("execute", 0.0) + v, 1)
    fc["per_stage"] = per_stage
    fc["overrun"] = sorted({_public_key(k, profile) for k in fc.get("overrun", [])}, key=IDX.get)

    for a in stats["subagents"]:
        a["step"] = a.get("stage")
        a["stage"] = _public_key(a.get("stage"), profile)
    for g in stats["agents_used"]:
        g["stages"] = sorted({_public_key(k, profile) for k in g["stages"]}, key=IDX.get)
    stats["current_step"] = stats["current_stage"]
    stats["current_stage"] = _public_key(stats["current_stage"], profile)
    stats["live"]["stage"] = _public_key(stats["live"].get("stage"), profile)


# --------------------------------------------------------------------------- feature aggregate (all the sessions)

STATUS_RANK = {"na": -1, "pending": 0, "skipped": 1, "running": 2, "inline": 3, "done": 3}


def owner_model_list(groups, prices):
    """Rows {owner, model, tokens, cost} sorted by tokens, from groups {owner, model, tokens}."""
    return sorted(({"owner": g["owner"], "model": g["model"], "tokens": g["tokens"],
                    "cost": cost_of(g["tokens"], price_for(g["model"], prices))} for g in groups),
                  key=lambda r: (-r["tokens"]["total"], r["owner"], r["model"]))


def _merge_tokens(acc, t):
    for k in acc:
        acc[k] += int((t or {}).get(k) or 0)


def _empty_step(key):
    return {"key": key, "name": STAGE_NAMES[key], "status": "pending", "status_label": STATUS_PT["pending"], "start": None,
            "end": None, "start_ts": None, "end_ts": None, "segments": 0, "provisional": False, "inherited": False,
            "active_s": 0, "waiting_s": 0, "wall_s": 0, "tokens": zero_tokens(), "cost_usd": 0.0}


def _merge_step(rows):
    """One stage row from the rows of the same stage in each session: most advanced status, times and tokens added up."""
    best = max(rows, key=lambda r: STATUS_RANK.get(r["status"], 0))
    status = best["status"]
    starts = [r["start_ts"] for r in rows if r.get("start_ts") is not None]
    ends = [r["end_ts"] for r in rows if r.get("end_ts") is not None]
    out = {
        "key": best["key"], "name": best["name"], "status": status, "status_label": STATUS_PT.get(status, status),
        "start_ts": min(starts) if starts else None,
        "end_ts": None if status == "running" else (max(ends) if ends else None),
        "segments": sum(r.get("segments", 0) for r in rows), "provisional": any(r.get("provisional") for r in rows),
        "inherited": False,
        "active_s": round(sum(r.get("active_s", 0) for r in rows), 1),
        "waiting_s": round(sum(r.get("waiting_s", 0) for r in rows), 1),
        "wall_s": round(sum(r.get("wall_s", 0) for r in rows), 1),
        "tokens": zero_tokens(), "cost_usd": round(sum(r.get("cost_usd", 0.0) for r in rows), 6),
    }
    out["start"], out["end"] = iso(out["start_ts"]), iso(out["end_ts"])
    for r in rows:
        _merge_tokens(out["tokens"], r.get("tokens"))
    return out


def _merge_jev(parts):
    acc = {"events": 0, "api_calls": 0, "cached": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0,
           "latency_ms_avg": 0, "actions": {}, "compared": 0, "agreed": 0, "models": set(), "by_decision": {}}
    lat = 0
    for j in parts:
        if not j or not j.get("events"):
            continue
        for k in ("events", "api_calls", "cached", "input_tokens", "output_tokens", "compared", "agreed"):
            acc[k] += int(j.get(k) or 0)
        acc["cost_usd"] += float(j.get("cost_usd") or 0)
        lat += int(j.get("latency_ms_avg") or 0) * int(j.get("events") or 0)
        for a, n in (j.get("actions") or {}).items():
            acc["actions"][a] = acc["actions"].get(a, 0) + int(n or 0)
        acc["models"].update(j.get("models") or [])
        for d in j.get("by_decision") or []:
            m = acc["by_decision"].setdefault(d["decision"], {
                "decision": d["decision"], "events": 0, "input_tokens": 0, "act": 0, "hint": 0, "defer": 0, "shadow": 0,
                "compared": 0, "agree": 0, "last_answer": None, "last": None})
            for k in ("events", "input_tokens", "act", "hint", "defer", "shadow", "compared", "agree"):
                m[k] += int(d.get(k) or 0)
            if (d.get("last") or "") >= (m["last"] or ""):
                m["last_answer"], m["last"] = d.get("last_answer"), d.get("last")
    acc["latency_ms_avg"] = round(lat / acc["events"]) if acc["events"] else 0
    acc["cost_usd"] = round(acc["cost_usd"], 8)
    acc["models"] = sorted(acc["models"])
    acc["by_decision"] = sorted(acc["by_decision"].values(), key=lambda d: (-d["events"], d["decision"]))
    return acc


def pull_requests_of(project_dir, task):
    """The pull requests the flow opened for the feature (Plan/<ID_Task>/pull-requests.json, written by open_pr.py):
    [{base, url, number, draft, always_draft, result}]; [] when none was opened."""
    try:
        with open(os.path.join(project_dir, "Plan", task, "pull-requests.json"), encoding="utf-8") as f:
            rows = json.load(f).get("pull_requests")
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    keep = ("base", "url", "number", "draft", "always_draft", "result")
    out = [{k: r.get(k) for k in keep} for r in rows if isinstance(r, dict) and r.get("url")] if isinstance(rows, list) else []
    reviews = pr_reviews_of(project_dir, task)
    for row in out:
        if row["url"] in reviews:
            row["review"] = reviews[row["url"]]
    return out


def pr_reviews_of(project_dir, task):
    """What people said in the review of each pull request (Plan/<ID_Task>/pr-feedback.json, written by
    pr_feedback.py): {url: {state, comments, learned, rework_commits}}; {} before the first collection. `learned` = the
    comments classified as a defect, a spec gap or a convention (they became lessons)."""
    try:
        with open(os.path.join(project_dir, "Plan", task, "pr-feedback.json"), encoding="utf-8") as f:
            rows = json.load(f).get("pull_requests")
    except (OSError, ValueError, AttributeError, TypeError):
        return {}
    out = {}
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not r.get("url"):
            continue
        comments = [c for c in r.get("comments") or [] if isinstance(c, dict)]
        out[r["url"]] = {"state": r.get("state"), "comments": len(comments),
                         "learned": sum(1 for c in comments if c.get("category") in ("defect", "spec", "convention")),
                         "rework_commits": r.get("rework_commits") or 0}
    return out


def aggregate_task(store, project, project_dir, task, t_now=None):
    """Aggregates the sessions of a feature into Resume/<ID_Task>/statistics.json and statistics.md (same schema as a session).

    Reads sessions/<sid>.statistics.json of each session (consolidating the ones that do not have it yet); adds up times,
    tokens, cost, gates, agents and JEV; each stage takes the most advanced status among the sessions; forecast and progress
    are recomputed over the aggregated stages; `live`, `current_stage` and `model` come from the active session (or from the
    most recent one). Writes the history (basis of the forecast) when the feature is finished. Returns the aggregate (None without sessions).
    """
    t_now = t_now or now()
    sessions = []
    for t in task_targets(store, project, project_dir, task):
        s = read_stats(t.json)
        if not s or s.get("version") != SCHEMA_VERSION or not s.get("steps"):
            with t.lock():
                s = consolidate(t, t_now, aggregate=False)
        sessions.append(s)
    if not sessions:
        return None
    sessions.sort(key=lambda s: (s["totals"].get("started_ts") or 0, s.get("sid") or ""))
    active = [s for s in sessions if s["live"].get("state") == "active"]
    finished = [s for s in sessions if is_done(s.get("status"))]
    primary = max(active or sessions, key=lambda s: (s["live"].get("since_ts") or 0, s.get("generated_ts") or 0))

    by_key = {}
    for s in sessions:
        for r in s["steps"]:
            by_key.setdefault(r["key"], []).append(r)
    steps = [_merge_step(by_key[k]) if k in by_key else _empty_step(k) for k in STAGE_KEYS]
    # Profile of the feature: the one of the latest session (each session keeps its own). A stage the profile does not run
    # and that no session ran is not applicable (never pending/skipped); a session that did run it keeps its status.
    profile = "docs" if docs_mode_of(task) else profile_of(sessions[-1])
    for r in steps:
        if r["key"] in PROFILE_NA[profile] and r["status"] in ("pending", "skipped", "na"):
            r["status"], r["status_label"] = "na", STATUS_PT["na"]
        r["name"] = PROFILE_STAGE_NAMES.get(profile, {}).get(r["key"], r["name"])
        if r["key"] in PROFILE_HIDDEN.get(profile, ()):
            r["hidden"] = True

    tot = {"active_s": 0.0, "waiting_s": 0.0, "between_stages_s": 0.0}
    tokens = zero_tokens()
    for s in sessions:
        for k in tot:
            tot[k] += float(s["totals"].get(k) or 0)
        _merge_tokens(tokens, s["totals"].get("tokens"))
    costs = [s["totals"].get("cost") or {} for s in sessions]
    cost = sum_costs(costs)
    cost["priced_tokens"] = sum(int(c.get("priced_tokens") or 0) for c in costs)
    cost["unpriced_tokens"] = sum(int(c.get("unpriced_tokens") or 0) for c in costs)
    cost["unknown_models"] = sorted({m for c in costs for m in (c.get("unknown_models") or [])})
    cost["cache_write_1h_tokens"] = tokens["cache_write_1h"]

    after_parts = [s["after_flow"] for s in sessions if s.get("after_flow")]
    after = None
    if after_parts:
        after = {"tokens": zero_tokens(), "cost_usd": round(sum(float(a.get("cost_usd") or 0) for a in after_parts), 6),
                 "messages": sum(int(a.get("messages") or 0) for a in after_parts),
                 "since_ts": min((a["since_ts"] for a in after_parts if a.get("since_ts")), default=None)}
        after["since"] = iso(after["since_ts"])
        for a in after_parts:
            _merge_tokens(after["tokens"], a.get("tokens"))

    started_ts = min((s["totals"].get("started_ts") for s in sessions if s["totals"].get("started_ts")), default=None)
    last_activity_ts = max((s["totals"].get("last_activity_ts") for s in sessions if s["totals"].get("last_activity_ts")), default=None)
    if finished:
        ended_ts = max((s["totals"].get("ended_ts") for s in finished if s["totals"].get("ended_ts")), default=last_activity_ts)
        ended_reason = DONE
    elif active or last_activity_ts is None:
        ended_ts, ended_reason = None, None
    else:
        ended_ts, ended_reason = last_activity_ts, IDLE

    if active:
        live = dict(primary["live"])
    elif finished:
        live = {"state": "done", "since": iso(ended_ts), "since_ts": ended_ts, "step": PROFILE_FINAL[profile]}
    else:
        live = dict(primary["live"])
    live["stage"] = live.get("step") or live.get("stage")
    live["sid"] = primary.get("sid")

    prices = load_prices(store)
    models = {}
    for s in sessions:
        for m in s.get("models") or []:
            g = models.setdefault(m["name"], {"name": m["name"], "tokens": zero_tokens(), "owners": set()})
            _merge_tokens(g["tokens"], m.get("tokens"))
            g["owners"].update(m.get("owners") or [])
    model_rows = sorted(({"name": g["name"], "tokens": g["tokens"], "owners": sorted(g["owners"], key=_owner_order),
                          "cost": cost_of(g["tokens"], price_for(g["name"], prices))} for g in models.values()),
                        key=lambda m: -m["tokens"]["total"])
    owner_models = {}
    for s_ in sessions:
        for m in s_.get("owner_models") or []:
            g = owner_models.setdefault((m["owner"], m["model"]), {"owner": m["owner"], "model": m["model"], "tokens": zero_tokens()})
            _merge_tokens(g["tokens"], m.get("tokens"))
    owner_model_rows = owner_model_list(owner_models.values(), prices) if any("owner_models" in s_ for s_ in sessions) else None
    main_models = [m for m in model_rows if "main" in m["owners"]]
    model = primary.get("model") or ((main_models or model_rows)[0]["name"] if model_rows else None)

    agents_used = {}
    for s in sessions:
        for a in s.get("agents_used") or []:
            g = agents_used.setdefault(a["name"], {"name": a["name"], "runs": 0, "tokens": zero_tokens(), "stages": set()})
            g["runs"] += int(a.get("runs") or 0)
            _merge_tokens(g["tokens"], a.get("tokens"))
            g["stages"].update(a.get("stages") or [])
    agents_rows = sorted(({"name": g["name"], "runs": g["runs"], "tokens": g["tokens"], "stages": sorted(g["stages"], key=IDX.get)}
                          for g in agents_used.values()), key=lambda g: (-g["runs"], g["name"]))
    subagents = []
    for s in sessions:
        for a in s.get("subagents") or []:
            a = dict(a)
            a["sid"], a["stage"] = s.get("sid"), a.get("step") or a.get("stage")  # internal step; public_view remaps it
            subagents.append(a)
    subagents.sort(key=lambda a: a.get("start") or "")
    custom_agents = []
    for s in sessions:
        for r in s.get("custom_agents") or []:
            custom_agents.append(dict(r, sid=r.get("sid") or s.get("sid"), execucao=s.get("execucao")))
    custom_agents.sort(key=lambda r: (r.get("start_ts") or r.get("end_ts") or 0))
    guardrails = []
    for s in sessions:
        for r in s.get("guardrails") or []:
            guardrails.append(dict(r, sid=r.get("sid") or s.get("sid"), execucao=s.get("execucao")))
    guardrails.sort(key=lambda r: (r.get("start_ts") or r.get("end_ts") or 0))
    gates = {}
    for s in sessions:
        for g in s.get("gates") or []:
            m = gates.setdefault(g["script"], {"script": g["script"], "runs": 0, "fails": 0, "last_ok": None})
            m["runs"] += int(g.get("runs") or 0)
            m["fails"] += int(g.get("fails") or 0)
            if g.get("last_ok") is not None:
                m["last_ok"] = max(m["last_ok"] or 0, g["last_ok"])
    gate_rows = sorted(gates.values(), key=lambda g: GATE_SCRIPTS.index(g["script"]) if g["script"] in GATE_SCRIPTS else 99)

    tasks_total = count_tasks(project_dir, task, profile)
    commits = sum(int((s.get("execute") or {}).get("commits") or 0) for s in sessions)
    rework = sum(int((s.get("execute") or {}).get("rework_commits") or 0) for s in sessions)
    scope, scope_src, prompt, company, language = None, None, None, None, None
    for s in sessions:
        language = s.get("language") or language
        if s.get("scope"):
            scope, scope_src = s["scope"], s.get("scope_source")
        sp = s.get("prompt") or {}
        if sp.get("summary") and not (prompt or {}).get("summary"):
            prompt = {**(prompt or {}), **{k: sp[k] for k in ("summary", "files", "recorded") if k in sp}}
        if sp.get("initial") and not (prompt or {}).get("initial"):
            prompt = {**(prompt or {}), "initial": sp["initial"]}
        company = company or s.get("company")
    if not scope and tasks_total:
        scope, scope_src = infer_scope(tasks_total), "inferred from tasks.md"
    company = company or company_for(project_dir)
    session_rows = [{
        "sid": s.get("sid"), "execucao": s.get("execucao"), "key": s.get("key"),
        "start": s["totals"].get("started"), "last": s["totals"].get("last_activity"),
        "status": s.get("status"), "live": s["live"].get("state"), "stage": s.get("current_stage") or s["live"].get("stage"),
        "profile": profile_of(s),
        "active_s": s["totals"].get("active_s", 0), "waiting_s": s["totals"].get("waiting_s", 0),
        "tokens": (s["totals"].get("tokens") or {}).get("total", 0) if s.get("tokens_available") else None,
        "cost_usd": (s["totals"].get("cost") or {}).get("total_usd"), "model": s.get("model"),
        "hooks_seen": s.get("hooks_seen"), "jev_events": (s.get("jev") or {}).get("events", 0),
        "rtk_saved": (s.get("rtk") or {}).get("saved_tokens") if (s.get("rtk") or {}).get("state") == "ativo" else None,
        "jarvis_version": s.get("jarvis_version"),
        "stages_done": [r["key"] for r in s.get("stages") or [] if r["status"] in ("done", "inline") and not r.get("inherited")],
        "path": s.get("path"),  # None = execution consolidated before the field existed (see stage_path)
    } for s in sessions]

    agg = {
        "version": SCHEMA_VERSION,
        "key": f"{project}/{task}", "task_key": f"{project}/{task}", "sid": None, "aggregate": True,
        "project": project, "project_dir": project_dir, "task": task, "company": company,
        "language": language or resolve_md_language(company),  # the one of the most recent execution; old data: the company's
        "pending_task": False,
        "generated": iso(t_now), "generated_ts": t_now,
        "status": DONE if finished else IN_PROGRESS,
        "live": live,
        "current_stage": primary.get("current_step") if (active or not finished) else None,
        "scope": scope, "scope_source": scope_src,
        "profile": profile,
        "tokens_available": any(s.get("tokens_available") for s in sessions),
        "hooks_seen": any(s.get("hooks_seen") for s in sessions),
        **({"self_reports": sum(s.get("self_reports") or 0 for s in sessions)}
           if any(s.get("self_reports") for s in sessions) else {}),
        "model": model, "models": model_rows, "agents_used": agents_rows,
        **({"owner_models": owner_model_rows} if owner_model_rows is not None else {}),
        "prompt": prompt,
        "jev": _merge_jev([s.get("jev") for s in sessions]),
        "rtk": _merge_rtk([s.get("rtk") for s in sorted(sessions, key=lambda x: x.get("execucao") or 0)]),
        "leitura": _merge_reading([s.get("leitura") for s in sessions]),
        "jarvis_version": next((s.get("jarvis_version") for s in sorted(sessions, key=lambda x: -(x.get("execucao") or 0))
                                if s.get("jarvis_version")), None),
        "jarvis_versions": sorted({s["jarvis_version"] for s in sessions if s.get("jarvis_version")}),
        "artifacts": list_artifacts(project_dir, task, profile, company, project),
        **({"docs_dir": docs_location(project_dir, task, company, project)[0]} if profile == "docs" else {}),
        "totals": {
            "started": iso(started_ts), "started_ts": started_ts,
            "ended": iso(ended_ts), "ended_ts": ended_ts, "ended_reason": ended_reason,
            "last_activity": iso(last_activity_ts), "last_activity_ts": last_activity_ts,
            "active_s": round(tot["active_s"], 1), "waiting_s": round(tot["waiting_s"], 1),
            "between_stages_s": round(tot["between_stages_s"], 1),
            "wall_s": round(((ended_ts if finished and ended_ts else t_now) - started_ts), 1) if started_ts else 0,
            "tokens": tokens, "cost": cost,
        },
        "pricing": primary.get("pricing"),
        "stages": steps, "execute": {"tasks_total": tasks_total,
                                     # docs profile: documents generated (stamped), not commits
                                     "done": (sum(1 for x in doc_task_list(project_dir, task) if x["status"] == "done")
                                              if profile == "docs" else min(commits, tasks_total) if tasks_total else commits),
                                     "commits": commits, "rework_commits": rework,
                                     "gate_log": gate_log_summary(project_dir, task)},
        **({"after_flow": after} if after else {}),
        "subagents": subagents, "gates": gate_rows,
        "sessions": session_rows, "sessions_count": len(sessions),
        "execucoes_count": len({s.get("execucao") for s in sessions if s.get("execucao")}),
    }
    if custom_agents:
        agg["custom_agents"] = custom_agents
    if guardrails:
        agg["guardrails"] = guardrails
    prs = pull_requests_of(project_dir, task)
    if prs:
        agg["pull_requests"] = prs
    history = read_stats(store.history, []) or []
    agg["forecast"] = forecast(agg, history, project, t_now)
    agg["progress"] = progress(agg, history, project)
    if finished:
        record_history(store, agg)
    agg["steps"] = copy.deepcopy(agg["stages"])
    public_view(agg)
    tdir = task_dir_of(project_dir, task)
    with store.lock(f"{project}/{task}"):
        write_json(os.path.join(tdir, "statistics.json"), agg)
        write_text(os.path.join(tdir, "statistics.md"), render_md(agg))
    return agg


# --------------------------------------------------------------------------- statistics.md

STATUS_LABEL = {"done": "✅ completed", "running": "▶ in progress", "skipped": "⏭ skipped",
                "inline": "✅ inside Execute", "pending": "· pending", "na": "N/A"}
LIVE_LABEL = {"active": "working", "waiting": "waiting for the user", "between": "waiting for confirmation to advance",
              "paused": "paused", "offline": "session stopped", "done": "completed", "idle": "no activity"}


def _tok_cell(t, available):
    if not available:
        return "n/a"
    return f"{fmt_tok(t['input'])} / {fmt_tok(t['output'])} / {fmt_tok(t['cache_read'] + t['cache_write'])}"


RTK_MD_STATE = {
    "desabilitado": "RTK disabled in the configuration (`rtk.enabled`): no savings to measure.",
    "ausente": "RTK enabled, but not installed (`rtk` not in the PATH): the commands ran without it.",
    "sem_leitura": "No RTK reading in this run (`rtk gain` did not respond).",
}

# ---- language of statistics.md
# The document follows the language of the artifacts: Portuguese when the language starts with `pt`, English otherwise (default).
# English is the source - the text stays in the code - and the Portuguese comes from this dictionary, with the same {name}
# fields. statistics.json does NOT change language: its values are English (the dashboard translates them).
MD_DEFAULT_LANGUAGE = "en"
MD_PT = {
    # header (frontmatter) and title
    "project": "projeto",
    "updated_at": "atualizado_em",
    "sessions": "sessoes",
    "# Statistics - {task}": "# Estatísticas - {task}",
    " · run v{n}": " · execução v{n}",
    "> Generated by `scripts/stats.py` from the hooks and the session transcript. Do not edit by hand: the canonical "
    "state is in `statistics.json`, next to this file.":
        "> Gerado por `scripts/stats.py` a partir dos hooks e do transcript da sessão. Não edite à mão: o estado "
        "canônico fica em `statistics.json`, ao lado deste arquivo.",
    # summary at the top
    "**Status:** {status} ({live}) · **Current stage:** {stage} · **Scope:** {scope}":
        "**Status:** {status} ({live}) · **Etapa atual:** {stage} · **Escopo:** {scope}",
    "not set": "não informado",
    " · **Progress:** {pct}% of the process ({basis})": " · **Progresso:** {pct}% do processo ({basis})",
    "**Active time:** {active} · **Waiting for the user:** {waiting} (between stages: {between}) · **Start:** {start}":
        "**Tempo ativo:** {active} · **Aguardando o usuário:** {waiting} (entre etapas: {between}) · **Início:** "
        "{start}",
    "**Tokens:** {total} - input {input} · output {output} · cache read {cache_read} · cache written {cache_write} "
    "({messages} responses)":
        "**Tokens:** {total} - entrada {input} · saída {output} · cache lido {cache_read} · cache gravado "
        "{cache_write} ({messages} respostas)",
    "**Tokens:** n/a - no hook of this skill arrived in this session (harness without hooks, or the hook command of "
    "SKILL.md failing - see references/statistics.md › Common problems); stages, gates, commits and subagents were not "
    "seen either":
        "**Tokens:** n/d - nenhum hook desta skill chegou nesta sessão (harness sem hooks, ou o comando do hook do "
        "SKILL.md falhando - veja references/statistics.md › Problemas comuns); etapas, gates, commits e subagentes "
        "também não foram vistos",
    "**Tokens:** n/a - transcript unavailable in this harness": "**Tokens:** n/d - transcript indisponível neste harness",
    "n/a": "n/d",
    "none": "nenhum",
    "**End:** {end} · **Model:** {model} · **Agents:** {agents}":
        "**Fim:** {end} · **Modelo:** {model} · **Agentes:** {agents}",
    "**Runs:** {n} - aggregate view of the feature (every run of the skill on this ID_Task); each run N has its own "
    "`statistics_vN.md`, next to this file, and the dashboard shows one run at a time (table at the end).":
        "**Execuções:** {n} - visão agregada da feature (todas as execuções da skill neste ID_Task); cada execução N "
        "tem o seu `statistics_vN.md`, ao lado deste arquivo, e o painel mostra uma execução por vez (tabela no fim).",
    "**Run:** v{n} - one invocation of the skill; the aggregate of all the runs is in `statistics.md`.":
        "**Execução:** v{n} - uma invocação da skill; o agregado de todas as execuções está em `statistics.md`.",
    "**Remaining forecast:** ~{remaining} of active work (ends around {eta}, not counting the wait for the user) - "
    "basis: {basis}":
        "**Previsão restante:** ~{remaining} de trabalho ativo (termina por volta de {eta}, sem contar a espera pelo "
        "usuário) - base: {basis}",
    "Over the forecast: {stages}.": "Acima do previsto: {stages}.",
    # stages
    "## Stages": "## Etapas",
    "**After the end of the flow:** {tokens} tokens · {cost} in {n} response(s) since {since} - opening the PR, review "
    "answers and fixes after the delivery; counted in the total, in no stage.":
        "**Depois do fim do fluxo:** {tokens} tokens · {cost} em {n} resposta(s) desde {since} - abertura da PR, respostas "
        "da revisão e correções depois da entrega; entram no total, em nenhuma etapa.",
    "| Stage | Status | Start | End | Active | Waiting | Tokens (input / output / cache) | Remaining forecast |":
        "| Etapa | Status | Início | Fim | Ativo | Aguardando | Tokens (entrada / saída / cache) | Previsão restante |",
    # Execute
    "- Tasks: {done}/{total} completed (commits)": "- Tarefas: {done}/{total} concluídas (commits)",
    "- Documents: {done}/{total} generated (stamped)": "- Documentos: {done}/{total} gerados (carimbados)",
    "- Documents: the list appears once the Tasks stage writes `tasks.md`":
        "- Documentos: a lista aparece quando a etapa Tasks gravar o `tasks.md`",
    "- Task commits: {commits} (total number of tasks still unknown - `tasks.md` not found)":
        "- Commits de tarefa: {commits} (total de tarefas ainda desconhecido - `tasks.md` não encontrado)",
    "- Rework: {commits} commit(s) after the Verifier (fixes from the Verifier and from the Validation)":
        "- Retrabalho: {commits} commit(s) depois do Verifier (correções do Verifier e da Validation)",
    "{runs} run(s), {time}": "{runs} execução(ões), {time}",
    "{n} failed": "{n} reprovado(s)",
    "{n} avoided by the cache (~{time})": "{n} evitado(s) pelo cache (~{time})",
    "sensor: {runs} run(s), {time}": "sensor: {runs} execução(ões), {time}",
    "{n} file(s) with normalized line endings": "{n} arquivo(s) com fim de linha normalizado",
    "red: {runs} run(s), {time}, {tasks} task(s) with the tests seen failing": "red: {runs} execução(ões), {time}, {tasks} tarefa(s) com os testes vistos falhando",
    "without a red: {tasks}": "sem red: {tasks}",
    " - per stage: {stages}": " - por etapa: {stages}",
    " - {start} → {end} · {active} active · {tokens} tokens": " - {start} → {end} · {active} ativo · {tokens} tokens",
    "- Verifier (closing step of Execute): {status}{detail}{segments}":
        "- Verifier (passo de encerramento do Execute): {status}{detail}{segments}",
    # subagents and gates
    "## Subagents": "## Subagentes",
    "| Agent | Stage | Status | Start | Duration | Tokens |": "| Agente | Etapa | Status | Início | Duração | Tokens |",
    "No subagent so far.": "Nenhum subagente até agora.",
    "## Custom agents": "## Agentes personalizados",
    "_The company's extra agents (`custom_agents` in the configuration file), run after the exit gate of the stage._":
        "_Agentes extras da empresa (`custom_agents` no arquivo de configuração), executados depois do gate de saída da etapa._",
    "## Guardrails": "## Guardrails",
    "_The company's guardrails agent (`guardrails` in the configuration file): its rules apply to every stage and a read-only check runs after each exit gate._":
        "_Agente de guardrails da empresa (`guardrails` no arquivo de configuração): as regras valem para todas as etapas e uma checagem somente leitura roda depois de cada gate de saída._",
    "| Agent | Stage | Result | Mode | Start | Duration | Tokens | Report |":
        "| Agente | Etapa | Resultado | Modo | Início | Duração | Tokens | Relatório |",
    "subagent": "subagente",
    "running": "em execução",
    "no result": "sem resultado",
    "| Script | Runs | Failures |": "| Script | Execuções | Falhas |",
    "No gate run so far.": "Nenhum gate executado até agora.",
    # prompts
    "## Initial prompt": "## Prompt inicial",
    "_What the user typed when calling the skill (secrets masked), recorded at {recorded}._":
        "_O que o usuário digitou ao chamar a skill (segredos mascarados), registrado em {recorded}._",
    "Not recorded (saved automatically when the run of the skill opens).":
        "Não registrado (gravado automaticamente quando a execução da skill abre).",
    "## Final prompt (summary by the skill)": "## Prompt Final (resumo da skill)",
    "Files and context: ": "Arquivos e contexto: ",
    "_Recorded at {recorded} by `stats.py prompt`._": "_Registrado em {recorded} por `stats.py prompt`._",
    "Not recorded (the skill saves the summary with `stats.py prompt` at the start of the flow).":
        "Não registrado (a skill grava o resumo com `stats.py prompt` no início do fluxo).",
    # artifacts
    "## Artifacts": "## Artefatos",
    "| Artifact | Group | File | Updated |": "| Artefato | Grupo | Arquivo | Atualizado |",
    "No artifact written yet.": "Nenhum artefato gravado ainda.",
    # JEV
    "- Assisted decisions: {events} ({api_calls} API call(s), {cached} from the cache) · input tokens {tokens} · "
    "average latency {latency} ms":
        "- Decisões assistidas: {events} ({api_calls} chamada(s) à API, {cached} do cache) · tokens de entrada "
        "{tokens} · latência média {latency} ms",
    " · model(s): {models}": " · modelo(s): {models}",
    "- Actions: followed {act} · hints {hint} · deferred {defer} · shadow {shadow}":
        "- Ações: seguidas {act} · dicas {hint} · adiadas {defer} · sombra {shadow}",
    " · LLM×JEV agreement (shadow or outcome): {agreed}/{compared}": " · concordância LLM×JEV (sombra ou desfecho): {agreed}/{compared}",
    "| Decision | Events | Tokens | Followed | Hints | Deferred | Shadow | Agreement | Last answer |":
        "| Decisão | Eventos | Tokens | Seguidas | Dicas | Adiadas | Sombra | Concordância | Última resposta |",
    "No decision assisted by JEV in this feature (JEV disabled for the company, or not triggered).":
        "Nenhuma decisão assistida pelo JEV nesta feature (JEV desabilitado para a empresa, ou não acionado).",
    # code reading
    "## Code reading": "## Leitura de código",
    "- Navigation (code Read, read/search shell, Grep/Glob and graph queries): {calls} calls, ~{tokens} tokens · file "
    "re-reads: {rereads} (~{reread_tokens}) · git diffs: {diffs} (~{diff_tokens})":
        "- Navegação (Read de código, shell de leitura/busca, Grep/Glob e consultas ao grafo): {calls} chamadas, "
        "~{tokens} tokens · releituras de arquivo: {rereads} (~{reread_tokens}) · diffs do git: {diffs} "
        "(~{diff_tokens})",
    "- By type: Read {read} (~{read_tokens}) · shell {shell} (~{shell_tokens}) · Grep/Glob {search} (~{search_tokens}) "
    "· code graph {graph} (~{graph_tokens}) · {files} code file(s) read":
        "- Por tipo: Read {read} (~{read_tokens}) · shell {shell} (~{shell_tokens}) · Grep/Glob {search} "
        "(~{search_tokens}) · grafo de código {graph} (~{graph_tokens}) · {files} arquivo(s) de código lidos",
    "| Most read file | Reads | Agents | Tokens (est.) |": "| Arquivo mais lido | Leituras | Agentes | Tokens (est.) |",
    "- Constitution: digest {digests} call(s) (~{digest_tokens}), {repeats} repeated in the same thread "
    "(~{repeat_tokens}) · Constitution sources re-read after the digest: {after} (~{after_tokens})":
        "- Constitution: digest {digests} chamada(s) (~{digest_tokens}), {repeats} repetida(s) no mesmo agente "
        "(~{repeat_tokens}) · fontes da Constitution relidas depois do digest: {after} (~{after_tokens})",
    "- Code graph by command: {rows}": "- Grafo de código por comando: {rows}",
    "  - By agent: {rows}": "  - Por agente: {rows}",
    "  - By stage: {rows}": "  - Por etapa: {rows}",
    "No code reading recorded (transcript unavailable).": "Sem leitura de código registrada (transcript indisponível).",
    # RTK
    "- Tokens saved: {saved} ({pct}%) · commands through RTK: {commands} · command output {before} → {after}":
        "- Tokens economizados: {saved} ({pct}%) · comandos via RTK: {commands} · saída dos comandos {before} → {after}",
    " · run in progress (live reading)": " · execução em andamento (leitura ao vivo)",
    "- {n} large outputs (above the ~30k-character agent cap) are left out of this count by `rtk gain`: the real savings are higher.":
        "- {n} saídas grandes (acima do limite de ~30 mil caracteres do agente) ficam fora desta conta no `rtk gain`: a economia real é maior.",
    "RTK disabled in the configuration (`rtk.enabled`): no savings to measure.":
        "RTK desabilitado na configuração (`rtk.enabled`): sem economia a medir.",
    "RTK enabled, but not installed (`rtk` not in the PATH): the commands ran without it.":
        "RTK habilitado, mas não instalado (`rtk` fora do PATH): os comandos rodaram sem ele.",
    "No RTK reading in this run (`rtk gain` did not respond).":
        "Sem leitura do RTK nesta execução (o `rtk gain` não respondeu).",
    # executions
    "## Runs": "## Execuções",
    "| Run | Session | Start | Last activity | State | Active | Tokens | Stages completed in it |":
        "| Execução | Sessão | Início | Última atividade | Estado | Ativo | Tokens | Etapas concluídas nela |",
    # values of statistics.json (English) and labels of the code
    "completed": "concluída",
    "in progress": "em andamento",
    "idle": "ociosa",
    "✅ completed": "✅ concluída",
    "▶ in progress": "▶ em andamento",
    "⏭ skipped": "⏭ pulada",
    "✅ inside Execute": "✅ dentro do Execute",
    "· pending": "· pendente",
    "working": "trabalhando",
    "waiting for the user": "aguardando o usuário",
    "waiting for confirmation to advance": "aguardando confirmação para avançar",
    "paused": "pausada",
    "session stopped": "sessão parada",
    "no activity": "sem atividade",
    "Small": "Pequeno",
    "Medium": "Médio",
    "Large": "Grande",
    "Complex": "Complexo",
    " · **Profile:** {profile}": " · **Perfil:** {profile}",
    "Full": "Completo",
    "Compact": "Compacto",
    "Documentation": "Documentação",
    "Scope": "Escopo",
    "Generation": "Geração",
    "Verification": "Verificação",
    "Approval": "Aprovação",
    "Publication": "Publicação",
    "declared": "informado",
    "inferred from tasks.md": "inferido pelo tasks.md",
    "initial estimate": "estimativa inicial",
    "initial estimate (no history)": "estimativa inicial (sem histórico)",
    "no stage": "sem etapa",
    "Final validation": "Validação final",
    "QA tests": "Testes QA",
    "Decisions": "Decisões",
    "Manual tests": "Testes manuais",
    "Statistics": "Estatísticas",
    "State (decisions and handoff)": "State (decisões e handoff)",
    "Lessons": "Lições",
    "Memory": "Memória",
}
# The same English value with another Portuguese word, by context: (value, context) -> Portuguese.
MD_PT_CONTEXT = {(DONE, "agent"): "concluído"}  # a subagent is "concluído"; the feature, "concluída"
# Values of statistics.json with a variable part: (pattern in English, text in Portuguese).
MD_PT_PATTERNS = [
    (re.compile(r"^history \((\d+) feature\(s\)\)$"), lambda m: f"histórico ({m.group(1)} feature(s))"),
    (re.compile(r"^history \((\d+) previous run\(s\)\)$"),
     lambda m: f"histórico ({m.group(1)} execuç{'ão' if m.group(1) == '1' else 'ões'} anteriores)"),
    (re.compile(r"^average of the (\d+) systems$"), lambda m: f"média dos {m.group(1)} sistemas"),
]
VERSION_LABEL_RE = VERSION_SUFFIX_RE  # "Statistics v2": the artifact name of one execution


def md_portuguese(language):
    return str(language or "").strip().lower().startswith("pt")


def resolve_md_language(company=None, stored=None, explicit=None):
    """Language of statistics.md: the one explicitly requested (--language), the one already stored in the statistics, the
    company's (or the default of the configuration file, through jarvis_paths.resolve_language); with none, English."""
    for value in (explicit, stored):
        if value and str(value).strip():
            return str(value).strip()
    try:
        return str(jarvis_paths.resolve_language(company or None, None) or "").strip() or MD_DEFAULT_LANGUAGE
    except Exception:  # noqa: BLE001 - without a readable configuration, the default
        return MD_DEFAULT_LANGUAGE


def md_language(s):
    """Language the statistics `s` are written in: their `language` field; in old data, the company's."""
    return resolve_md_language(s.get("company"), stored=s.get("language"))


def _t(text, language, **fields):
    """Fixed text of statistics.md in the language: `text` is the English (the source); the {name} fields go in afterwards."""
    if md_portuguese(language):
        text = MD_PT.get(text, text)
    return text.format(**fields) if fields else text


def _tv(value, language, context=None):
    """A value that came from statistics.json (status, scope, forecast basis...) in the language of the document. A value
    written before the English values (Portuguese) is converted first (legacy_value)."""
    if not isinstance(value, str):
        return value
    value = legacy_value(value)
    if not md_portuguese(language):
        return value
    if (value, context) in MD_PT_CONTEXT:
        return MD_PT_CONTEXT[(value, context)]
    if value in MD_PT:
        return MD_PT[value]
    for rx, repl in MD_PT_PATTERNS:
        m = rx.match(value)
        if m:
            return repl(m)
    return value


def _artifact_label(name, language):
    """Name of an artifact of the list (`ARTIFACTS`), with the ` vN` of the execution preserved."""
    m = VERSION_LABEL_RE.match(str(name))
    return f"{_tv(m.group(1), language)} {m.group(2)}" if m else _tv(name, language)


def render_md(s, language=None):
    lang = language or md_language(s)

    def tr(text, **fields):
        return _t(text, lang, **fields)

    def tv(value, context=None):
        return _tv(value, lang, context)

    tot, fc, ex = s["totals"], s["forecast"], s["execute"]
    avail = s["tokens_available"]
    cur = STAGE_NAMES.get(s.get("current_stage") or "", "-") + (" › Verifier" if s.get("current_step") == "verifier" else "")
    lines = [
        "---",
        f"task: {s['task']}",
        f"{tr('project')}: {s['project']}",
        f"{tr('updated_at')}: {s['generated']}",
        f"status: {tv(s['status'])}",
        f"{tr('sessions')}: {len(s['sessions'])}",
        f"jarvis: {s.get('jarvis_version') or '-'}",
        "---",
        "",
        tr("# Statistics - {task}", task=s["task"])
        + (tr(" · run v{n}", n=s["execucao"]) if s.get("execucao") and not s.get("aggregate") else ""),
        "",
        tr("> Generated by `scripts/stats.py` from the hooks and the session transcript. Do not edit by hand: the "
           "canonical state is in `statistics.json`, next to this file."),
        "",
        tr("**Status:** {status} ({live}) · **Current stage:** {stage} · **Scope:** {scope}", status=tv(s["status"]),
           live=tv(LIVE_LABEL.get(s["live"]["state"], s["live"]["state"])), stage=cur,
           scope=tv(s["scope"]) if s.get("scope") else tr("not set"))
        + (f" ({tv(s['scope_source'])})" if s.get("scope_source") else "")
        # profile of the run, next to the scope; statistics written before the field keep their document unchanged
        + (tr(" · **Profile:** {profile}", profile=tv(PROFILE_LABEL[profile_of(s)])) if s.get("profile") else "")
        + (tr(" · **Progress:** {pct}% of the process ({basis})", pct=s["progress"]["pct"], basis=tv(s["progress"]["basis"]))
           if s.get("progress") else ""),
        "",
        tr("**Active time:** {active} · **Waiting for the user:** {waiting} (between stages: {between}) · **Start:** "
           "{start}",
           active=fmt_dur(tot["active_s"]), waiting=fmt_dur(tot["waiting_s"]), between=fmt_dur(tot["between_stages_s"]),
           start=tot["started"] or "-"),
        "",
    ]
    if avail:
        t = tot["tokens"]
        lines.append(tr("**Tokens:** {total} - input {input} · output {output} · cache read {cache_read} · cache "
                        "written {cache_write} ({messages} responses)",
                        total=fmt_tok(t["total"]), input=fmt_tok(t["input"]), output=fmt_tok(t["output"]),
                        cache_read=fmt_tok(t["cache_read"]), cache_write=fmt_tok(t["cache_write"]), messages=t["messages"]))
    elif s.get("hooks_seen") is False:
        lines.append(tr("**Tokens:** n/a - no hook of this skill arrived in this session (harness without hooks, or "
                        "the hook command of SKILL.md failing - see references/statistics.md › Common problems); "
                        "stages, gates, commits and subagents were not seen either"))
    else:
        lines.append(tr("**Tokens:** n/a - transcript unavailable in this harness"))
    end_txt = (tot.get("ended") or "-") + (f" ({tv(tot['ended_reason'])})" if tot.get("ended_reason") else "")
    others = [m["name"] for m in (s.get("models") or []) if m["name"] != s.get("model")]
    model_txt = (s.get("model") or tr("n/a")) + (f" (+ {', '.join(others)})" if others else "")
    agents_txt = ", ".join(f"{a['name']} ×{a['runs']}" for a in (s.get("agents_used") or [])) or tr("none")
    lines.append(tr("**End:** {end} · **Model:** {model} · **Agents:** {agents}", end=end_txt, model=model_txt, agents=agents_txt))
    lines.append("")
    if s.get("aggregate"):
        lines.append(tr("**Runs:** {n} - aggregate view of the feature (every run of the skill on this ID_Task); "
                        "each run N has its own `statistics_vN.md`, next to this file, and the dashboard shows one "
                        "run at a time (table at the end).",
                        n=s.get("execucoes_count") or len(s["sessions"])))
        lines.append("")
    elif s.get("execucao"):
        lines.append(tr("**Run:** v{n} - one invocation of the skill; the aggregate of all the runs is in "
                        "`statistics.md`.",
                        n=s["execucao"]))
        lines.append("")
    if not is_done(s["status"]):
        lines.append(tr("**Remaining forecast:** ~{remaining} of active work (ends around {eta}, not counting the "
                        "wait for the user) - basis: {basis}",
                        remaining=fmt_dur(fc["remaining_s"]), eta=(fc.get("eta") or "-")[11:16], basis=tv(fc["basis"])))
        if fc.get("overrun"):
            lines.append(tr("Over the forecast: {stages}.", stages=", ".join(STAGE_NAMES[k] for k in fc["overrun"])))
        lines.append("")

    lines += [tr("## Stages"), "",
              tr("| Stage | Status | Start | End | Active | Waiting | Tokens (input / output / cache) | Remaining "
                 "forecast |"),
              "| ----- | ------ | ------ | --- | ----- | ---------- | -------------------------------- | ----------------- |"]
    for r in (r for r in s["stages"] if not r.get("hidden")):  # docs: Specify and Plan do not exist in the flow
        rem = fc["per_stage"].get(r["key"])
        name = r["name"] + (f" (×{r['segments']})" if r["segments"] > 1 else "")
        lines.append(
            f"| {name} | {tv(STATUS_LABEL.get(r['status'], r['status']))} | {(r['start'] or '-')[11:16] or '-'} | "
            f"{(r['end'] or '-')[11:16] or '-'} | {fmt_dur(r['active_s']) if r['start'] else '-'} | "
            f"{fmt_dur(r['waiting_s']) if r['start'] else '-'} | {tv(_tok_cell(r['tokens'], avail)) if r['start'] else '-'} | "
            f"{('~' + fmt_dur(rem)) if rem is not None else '-'} |")
    lines.append("")
    af = s.get("after_flow")
    if af and af.get("messages"):
        lines += [tr("**After the end of the flow:** {tokens} tokens · {cost} in {n} response(s) since {since} - opening "
                     "the PR, review answers and fixes after the delivery; counted in the total, in no stage.",
                     tokens=fmt_tok((af.get("tokens") or {}).get("total") or 0), cost=fmt_usd(af.get("cost_usd") or 0),
                     n=af["messages"], since=(af.get("since") or "-")[:16].replace("T", " ")), ""]

    docs = profile_of(s) == "docs"
    lines += ["## " + (tr("Generation") if docs else "Execute"), ""]
    if docs:  # jarvis-docs: the tasks are the documents of the run, finished when stamped (no commits)
        lines.append(tr("- Documents: {done}/{total} generated (stamped)", done=ex["done"], total=ex["tasks_total"])
                     if ex.get("tasks_total") else tr("- Documents: the list appears once the Tasks stage writes `tasks.md`"))
    elif ex.get("tasks_total"):
        lines.append(tr("- Tasks: {done}/{total} completed (commits)", done=ex["done"], total=ex["tasks_total"]))
    else:
        lines.append(tr("- Task commits: {commits} (total number of tasks still unknown - `tasks.md` not found)",
                        commits=ex["commits"]))
    if ex.get("rework_commits"):
        lines.append(tr("- Rework: {commits} commit(s) after the Verifier (fixes from the Verifier and from the "
                        "Validation)",
                        commits=ex["rework_commits"]))
    if ex.get("gate_log"):
        lines.append(gate_log_line(ex["gate_log"], lang))
    ver = next((r.get("verifier") for r in s["stages"] if r["key"] == "execute"), None)
    if ver:
        detail = ""
        if ver.get("start"):
            detail = tr(" - {start} → {end} · {active} active · {tokens} tokens", start=(ver["start"] or "")[11:16],
                        end=(ver["end"] or "-")[11:16] or "-", active=fmt_dur(ver["active_s"]),
                        tokens=fmt_tok(ver["tokens"]["total"]) if avail else tr("n/a"))
        segs = f" (×{ver['segments']})" if ver.get("segments", 1) > 1 else ""
        lines.append(tr("- Verifier (closing step of Execute): {status}{detail}{segments}",
                        status=tv(STATUS_LABEL.get(ver["status"], ver["status"])), detail=detail, segments=segs))
    lines.append("")

    lines += [tr("## Subagents"), ""]
    if s["subagents"]:
        lines += [tr("| Agent | Stage | Status | Start | Duration | Tokens |"), "| ------ | ----- | ------ | ------ | ------- | ------ |"]
        for a in s["subagents"]:
            lines.append(f"| {str(a.get('type') or a['id']).split(':')[-1]} | {STAGE_NAMES.get(a.get('stage'), '-')} | {tv(a['status'], 'agent')} | "
                         f"{(a.get('start') or '-')[11:16]} | {fmt_dur(a.get('duration_s'))} | {tv(fmt_tok(a['tokens']['total']))} |")
    else:
        lines.append(tr("No subagent so far."))
    lines.append("")

    if s.get("custom_agents"):
        lines += [tr("## Custom agents"), "",
                  tr("_The company's extra agents (`custom_agents` in the configuration file), run after the exit gate of the stage._"),
                  "", tr("| Agent | Stage | Result | Mode | Start | Duration | Tokens | Report |"),
                  "| ------ | ----- | --------- | ---- | ------ | ------- | ------ | --------- |"]
        for r in s["custom_agents"]:
            result = r.get("result") or (tr("no result") if is_done(r.get("status")) else tr("running"))
            tok = fmt_tok(r["tokens"]["total"]) if r.get("tokens") else "-"
            report = f"`{r['report']}`" if r.get("report") else "-"
            lines.append(f"| {r.get('name') or '-'} | {STAGE_NAMES.get(r.get('stage'), r.get('stage') or '-')} | {result} | "
                         f"{tr(r.get('mode') or 'inline')} | {(r.get('start') or r.get('end') or '-')[11:16] or '-'} | "
                         f"{fmt_dur(r.get('duration_s')) if r.get('duration_s') is not None else '-'} | {tok} | {report} |")
        lines.append("")

    if s.get("guardrails"):
        lines += [tr("## Guardrails"), "",
                  tr("_The company's guardrails agent (`guardrails` in the configuration file): its rules apply to every stage and a read-only check runs after each exit gate._"),
                  "", tr("| Agent | Stage | Result | Mode | Start | Duration | Tokens | Report |"),
                  "| ------ | ----- | --------- | ---- | ------ | ------- | ------ | --------- |"]
        for r in s["guardrails"]:
            result = r.get("result") or (tr("no result") if is_done(r.get("status")) else tr("running"))
            tok = fmt_tok(r["tokens"]["total"]) if r.get("tokens") else "-"
            report = f"`{r['report']}`" if r.get("report") else "-"
            lines.append(f"| {r.get('name') or '-'} | {STAGE_NAMES.get(r.get('stage'), r.get('stage') or '-')} | {result} | "
                         f"{tr(r.get('mode') or 'inline')} | {(r.get('start') or r.get('end') or '-')[11:16] or '-'} | "
                         f"{fmt_dur(r.get('duration_s')) if r.get('duration_s') is not None else '-'} | {tok} | {report} |")
        lines.append("")

    lines += ["## Gates", ""]
    if s["gates"]:
        lines += [tr("| Script | Runs | Failures |"), "| ------ | --------- | ------ |"]
        for g in s["gates"]:
            lines.append(f"| `{g['script']}.py` | {g['runs']} | {g['fails']} |")
    else:
        lines.append(tr("No gate run so far."))
    lines.append("")

    p = s.get("prompt") or {}
    lines += [tr("## Initial prompt"), ""]
    if p.get("initial"):
        lines += ["~~~~text", p["initial"]["text"], "~~~~", ""]  # ~ fence: the prompt may contain ```
        lines.append(tr("_What the user typed when calling the skill (secrets masked), recorded at {recorded}._",
                        recorded=p["initial"].get("recorded") or "-"))
    else:
        lines.append(tr("Not recorded (saved automatically when the run of the skill opens)."))
    lines += ["", tr("## Final prompt (summary by the skill)"), ""]
    if p.get("summary"):
        lines.append(p["summary"])
        if p.get("files"):
            lines.append("")
            lines.append(tr("Files and context: ") + ", ".join(f"`{f}`" for f in p["files"]))
        lines.append("")
        lines.append(tr("_Recorded at {recorded} by `stats.py prompt`._", recorded=p.get("recorded") or "-"))
    else:
        lines.append(tr("Not recorded (the skill saves the summary with `stats.py prompt` at the start of the flow)."))
    lines.append("")

    lines += [tr("## Artifacts"), ""]
    if s.get("artifacts"):
        lines += [tr("| Artifact | Group | File | Updated |"), "| -------- | ----- | ------- | ---------- |"]
        for a in s["artifacts"]:
            lines.append(f"| {_artifact_label(a['name'], lang)} | {tv(a['group'])} | [{a['file']}]({a['file'].replace(' ', '%20')}) | "
                         f"{(a.get('updated') or '-')[:16].replace('T', ' ')} |")
    else:
        lines.append(tr("No artifact written yet."))
    lines.append("")

    lines += ["## JEV (TypeSafe)", ""]
    j = s.get("jev") or {}
    if j.get("events"):
        acts = j.get("actions") or {}
        lines.append(tr("- Assisted decisions: {events} ({api_calls} API call(s), {cached} from the cache) · input "
                        "tokens {tokens} · average latency {latency} ms", events=j["events"], api_calls=j["api_calls"],
                        cached=j["cached"], tokens=fmt_tok(j["input_tokens"]), latency=j["latency_ms_avg"])
                     + (tr(" · model(s): {models}", models=", ".join(j["models"])) if j.get("models") else ""))
        lines.append(tr("- Actions: followed {act} · hints {hint} · deferred {defer} · shadow {shadow}", act=acts.get("act", 0),
                        hint=acts.get("hint", 0), defer=acts.get("defer", 0), shadow=acts.get("shadow", 0))
                     + (tr(" · LLM×JEV agreement (shadow or outcome): {agreed}/{compared}", agreed=j["agreed"], compared=j["compared"])
                        if j.get("compared") else ""))
        lines += ["", tr("| Decision | Events | Tokens | Followed | Hints | Deferred | Shadow | Agreement | Last "
                         "answer |"),
                  "| ------- | ------- | ------ | -------- | ----- | ------- | ------ | ------------ | --------------- |"]
        for d in j.get("by_decision") or []:
            conc = f"{d['agree']}/{d['compared']}" if d.get("compared") else "-"
            lines.append(f"| {d['decision']} | {d['events']} | {fmt_tok(d['input_tokens'])} | {d['act']} | {d['hint']} | {d['defer']} | "
                         f"{d['shadow']} | {conc} | {str(d.get('last_answer') or '-')[:40]} |")
    else:
        lines.append(tr("No decision assisted by JEV in this feature (JEV disabled for the company, or not "
                        "triggered)."))
    lines.append("")

    lines += [tr("## Code reading"), ""]
    lei = s.get("leitura") or {}
    if lei.get("available"):
        nav = lei["navigation"]
        lines.append(tr("- Navigation (code Read, read/search shell, Grep/Glob and graph queries): {calls} calls, "
                        "~{tokens} tokens · file re-reads: {rereads} (~{reread_tokens}) · git diffs: {diffs} "
                        "(~{diff_tokens})",
                        calls=nav["calls"], tokens=fmt_tok(nav["tokens"]), rereads=lei["rereads"]["calls"],
                        reread_tokens=fmt_tok(lei["rereads"]["tokens"]), diffs=lei["diff"]["calls"],
                        diff_tokens=fmt_tok(lei["diff"]["tokens"])))
        lines.append(tr("- By type: Read {read} (~{read_tokens}) · shell {shell} (~{shell_tokens}) · Grep/Glob "
                        "{search} (~{search_tokens}) · code graph {graph} (~{graph_tokens}) · {files} code file(s) "
                        "read",
                        read=lei["code_read"]["calls"], read_tokens=fmt_tok(lei["code_read"]["tokens"]), shell=lei["shell"]["calls"],
                        shell_tokens=fmt_tok(lei["shell"]["tokens"]), search=lei["search"]["calls"],
                        search_tokens=fmt_tok(lei["search"]["tokens"]), graph=lei["graph"]["calls"],
                        graph_tokens=fmt_tok(lei["graph"]["tokens"]), files=lei["files"]))
        gu = lei.get("graph_usage") or {}
        if gu.get("by_command"):
            for k, field, label in (("by_command", "command", "- Code graph by command: {rows}"),
                                    ("by_agent", "agent", "  - By agent: {rows}"), ("by_stage", "stage", "  - By stage: {rows}")):
                if gu.get(k):
                    lines.append(tr(label, rows=" · ".join(
                        f"{r[field]} {r['calls']} (~{fmt_tok(r['tokens'])})" for r in gu[k][:8])))
        con = lei.get("constitution") or {}
        if (lei.get("digest") or {}).get("calls"):
            after, rpt = con.get("sources_after_digest") or {}, con.get("digest_repeats") or {}
            lines.append(tr("- Constitution: digest {digests} call(s) (~{digest_tokens}), {repeats} repeated in the same "
                            "thread (~{repeat_tokens}) · Constitution sources re-read after the digest: {after} "
                            "(~{after_tokens})",
                            digests=lei["digest"]["calls"], digest_tokens=fmt_tok(lei["digest"]["tokens"]),
                            repeats=int(rpt.get("calls") or 0), repeat_tokens=fmt_tok(int(rpt.get("tokens") or 0)),
                            after=int(after.get("calls") or 0), after_tokens=fmt_tok(int(after.get("tokens") or 0))))
            if con.get("by_agent"):
                lines.append(tr("  - By agent: {rows}", rows=" · ".join(
                    f"{r['agent']} {r['calls']} (~{fmt_tok(r['tokens'])})" for r in con["by_agent"][:6])))
            if con.get("by_stage"):
                lines.append(tr("  - By stage: {rows}", rows=" · ".join(
                    f"{r['stage']} {r['calls']} (~{fmt_tok(r['tokens'])})" for r in con["by_stage"][:8])))
        if lei.get("top_files"):
            lines += ["", tr("| Most read file | Reads | Agents | Tokens (est.) |"), "| ----------------- | -------- | ------- | ------------- |"]
            for f in lei["top_files"][:8]:
                lines.append(f"| `{f['file']}` | {f['reads']} | {f['agents']} | {fmt_tok(f['tokens'])} |")
    else:
        lines.append(tr("No code reading recorded (transcript unavailable)."))
    lines.append("")

    lines += ["## RTK", ""]
    r = s.get("rtk") or {}
    if r.get("state") == "ativo":
        lines.append(tr("- Tokens saved: {saved} ({pct}%) · commands through RTK: {commands} · command output "
                        "{before} → {after}",
                        saved=fmt_tok(r["saved_tokens"]), pct=r["savings_pct"], commands=r["commands"],
                        before=fmt_tok(r["input_tokens"]), after=fmt_tok(r["output_tokens"]))
                     + ("" if r.get("final") else tr(" · run in progress (live reading)")))
        if r.get("oversized_excluded"):
            lines.append(tr("- {n} large outputs (above the ~30k-character agent cap) are left out of this count by "
                            "`rtk gain`: the real savings are higher.", n=r["oversized_excluded"]))
    else:
        lines.append(tr(RTK_MD_STATE.get(r.get("state"), RTK_MD_STATE["sem_leitura"])))
    lines.append("")

    lines += [tr("## Runs"), "",
              tr("| Run | Session | Start | Last activity | State | Active | Tokens | Stages completed in it |"),
              "| -------- | ------ | ------ | ---------------- | ------ | ----- | ------ | ---------------------- |"]
    for se in sorted(s["sessions"], key=lambda r: (r.get("execucao") or 0, r.get("start") or "")):
        state = tv(LIVE_LABEL.get(se.get("live"), se.get("live") or "-")) if se.get("live") else "-"
        done = ", ".join(STAGE_NAMES.get(k, k) for k in se.get("stages_done") or []) or "-"
        lines.append(f"| {('v' + str(se['execucao'])) if se.get('execucao') else '-'} | `{str(se.get('sid') or '-')[:8]}` | "
                     f"{se.get('start') or '-'} | {se.get('last') or '-'} | {state} | "
                     f"{fmt_dur(se['active_s']) if se.get('active_s') is not None else '-'} | "
                     f"{fmt_tok(se['tokens']) if se.get('tokens') is not None else tr('n/a')} | {done} |")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- session and bind

def load_session(store, sid, cwd=None, tp=None):
    st = read_json(store.session_state(sid))
    fresh = st is None
    if fresh:
        st = {"sid": sid, "tp": tp, "cwd": cwd, "project": None, "project_dir": None, "task": None,
              "created": now(), "last_tool": 0, "last_consolidate": 0}
    if tp and not st.get("tp"):
        st["tp"] = tp
    if not st.get("project") and (cwd or st.get("cwd")):
        try:
            paths = jarvis_paths.resolve(root=cwd or st["cwd"], base=None if st.get("company") else store.base,
                                         group=st.get("group") or None, company=st.get("company") or None)
            if not bad_project_dir(paths.project, paths.project_dir):
                st["project"], st["project_dir"] = paths.project, paths.project_dir
        except jarvis_paths.PathError:
            pass
    return st, fresh


def _native_path(p):
    """Git Bash path (/c/Users/...) -> C:/Users/... on Windows; the others stay as they are."""
    m = MSYS_DRIVE_RE.match(p or "")
    if m and os.name == "nt":
        return f"{m.group(1).upper()}:{m.group(2) or '/'}"
    return p


def _is_abs(p):
    """Absolute for the shell: C:/..., \\\\server, or starting with / (POSIX and Git Bash; ntpath does not count the latter)."""
    return os.path.isabs(p) or p.startswith("/") or bool(re.match(r"^[a-zA-Z]:/", p))


def _expand_vars(cmd):
    """Replaces $VAR/${VAR} with the literal assigned in the command itself. A variable without a literal assignment, or
    assigned with different values (loop, reassignment), stays as it is - and still cannot be resolved."""
    cmd = cmd or ""
    if "$" not in cmd:
        return cmd
    values, ambiguous = {}, set()
    for m in SHELL_ASSIGN_RE.finditer(cmd):
        name, value = m.group(1), m.group(2).strip("\"'")
        if values.setdefault(name, value) != value:
            ambiguous.add(name)
    values = {k: v for k, v in values.items() if k not in ambiguous}
    if not values:
        return cmd
    return SHELL_VAR_RE.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), cmd)


def _shell_dir(cmd, base):
    """Directory in force when the script runs: the last `cd <dir>` of the command, starting from the session cwd."""
    cur = base or "."
    cmd = _expand_vars(cmd)
    for m in CD_RE.finditer(cmd or ""):
        d = _native_path(m.group(1).strip("\"'").replace("\\", "/"))
        if "$" in d:
            continue
        cur = d if _is_abs(d) else os.path.join(cur, d)
    return cur


SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
SKILLS_DIR = os.path.join(os.path.dirname(SCRIPTS_DIR), "skills")  # <jarvis-root>/skills: never a project
# Artifact folders that are never a project: a --root or a project_dir that falls in them comes from a command
# run INSIDE the artifacts (e.g. `cd <artifacts>/<Project>/Constitution && ... --root .`).
ARTIFACT_SUBDIRS = {"constitution", "plan", "resume", "jira", ".stats"}
PROJECT_NAME_RE = re.compile(r"^[\w][\w.-]*$")


def _inside(path, parent):
    try:
        rel = os.path.relpath(os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(parent)))
    except ValueError:  # Windows: different drives
        return False
    return rel == "." or not rel.startswith("..")


_ARTIFACT_ROOTS = None


def _artifact_roots(store=None):
    """Directories that are never a repository: the artifacts base (and the one of each company), the statistics and the skill."""
    global _ARTIFACT_ROOTS
    if _ARTIFACT_ROOTS is None:  # company directories: read once per process
        try:
            import jarvis_company
            _ARTIFACT_ROOTS = [c["artifacts"]["dir"] for c in jarvis_company.load_companies()[1] if c["artifacts"]["dir"]]
        except Exception:  # noqa: BLE001 - without configuration: only the base and the skill
            _ARTIFACT_ROOTS = []
    roots = [SKILLS_DIR, SCRIPTS_DIR, jarvis_paths.default_base()] + _ARTIFACT_ROOTS + ([store.base, store.dir] if store else [])
    return [r for r in roots if r]


def valid_repo_root(path, store=None):
    """Does the directory work as --root (project repository)? Only a directory outside the artifacts (of any
    company), the statistics directory and the skill itself. Avoids the phantom projects ("Constitution",
    "NN-87", "Acme", "jarvis-dev") created when a command runs with --root pointing at those folders."""
    if not path or not os.path.isdir(path):
        return False
    return not any(_inside(path, parent) for parent in _artifact_roots(store))


def bad_project_dir(project, project_dir):
    """True when the resolved project is, in fact, an artifacts folder or an invalid name."""
    if not project or not PROJECT_NAME_RE.match(project) or project.lower() in ARTIFACT_SUBDIRS:
        return True
    parts = [p.lower() for p in os.path.normpath(project_dir or "").split(os.sep)]
    return any(p in ARTIFACT_SUBDIRS for p in parts[-3:-1])  # parent and grandparent: <Project>/Plan/<ID>, <Project>/Constitution


def _has_nested_repos(top):
    """Does the folder contain git repositories right below it (and they are not declared submodules)?"""
    try:
        if os.path.exists(os.path.join(top, ".gitmodules")):
            return False
        return any(os.path.exists(os.path.join(top, d, ".git")) for d in os.listdir(top))
    except OSError:
        return False


def umbrella_project(st):
    """True when the session project is only the name of the parent folder: the cwd falls in a git repository that holds the
    repositories of the systems (e.g. repos/Acme, with one repository per system) and no --root/--project has pointed at the
    system yet. Binding the feature at that point creates the phantom project "<Company>/<Company>"; the caller waits for the
    first command that reveals the repository (the events until then stay with the first feature bound)."""
    cwd = st.get("cwd")
    if not cwd or not st.get("project") or os.environ.get(jarvis_paths.ENV_PROJECT, "").strip():
        return False
    top = jarvis_paths.repo_root(cwd) or cwd
    if os.path.basename(os.path.normpath(top)) != st["project"]:
        return False  # the project came from --project: explicit choice
    return _has_nested_repos(top)


def _clean_opt(value):
    return (value or "").strip().strip("\"'`").strip() or None


def _root_from_command(cmd, base, store=None):
    """--root <dir> of the command as a valid repository (absolute or relative to the `cd`); None without a resolvable --root."""
    cmd = _expand_vars(cmd)
    root = _clean_opt(_opt(cmd, "--root"))
    if root is None:
        return None
    root = _native_path(root)
    if "$" in root:
        return None  # shell variable (e.g. --root "$B"): cannot be resolved
    cand = os.path.abspath(root if _is_abs(root) else os.path.join(_shell_dir(cmd, base), root))
    return cand if valid_repo_root(cand, store) else None


# --------------------------------------------------------------------------- multi-system mode (lanes)
#
# A request with several systems executed IN PARALLEL (one subagent per system per stage) becomes, inside the same
# execution, one LANE per system - each one a regular flow (`<Project>/<ID_Task>#v<N>`, statistics_vN.md, feature
# aggregate) - plus the ORCHESTRATION flow (main thread and shared subagents), which is the general dashboard of the session.
# It only exists after `stats.py lanes` (`raias` event in the execution): without it, nothing here is called and the
# one-system-at-a-time flow goes on exactly as before. The lane of each thing comes from the content, not from the moment:
#   - gate/commit of the main thread: the `--root`, the `cd` or the `git -C` of the command;
#   - subagent: the `[<Project>]` prefix of the description; without it, the majority of the directories it used (repository
#     or artifacts folder of the system); without a clear majority, the orchestration;
#   - prompt, end of turn, question, permission: they apply to all (the user answers for all the systems).

LANE_PREFIX_RE = re.compile(r"^\s*\[([^\]]+)\]")
LANE_SHARED_NAMES = {"shared", "orchestration", "all", "general", "comum", "orquestração", "orquestracao", "todos", "geral", "*"}
LANE_SHARED_AGENTS = ("jira-history",)        # the Jira card serves all the systems
LANE_MAJORITY = 0.6                           # minimum share of the directories of a subagent to settle the lane
LANE_CROSS = 3                                # touched 3+ systems = shared work (review of all the plans etc.)
LANE_SHARED_EVENTS = {"prompt", "stop", "ask", "answer", "permission", "execucao", "user_prompt", "prompt_summary", "raias"}
# Stage of a subagent without a known type (fork) from the description - only in multi-system mode (order matters).
DESC_STAGE = [
    (re.compile(r"(?i)constitution"), "constitution"),
    (re.compile(r"(?i)\bverifier\b"), "verifier"),
    (re.compile(r"(?i)validation|valida[cç][aã]o|code.?review|validator|revis[aã]o da feature"), "validation"),
    (re.compile(r"(?i)\bentrega\b|\bresume\b|pull.?request|testes?.qa"), "resume"),
    (re.compile(r"(?i)\bspecify\b|\bspec\b|\bclarify\b"), "specify"),
    (re.compile(r"(?i)\bplan\b|\bplano\b"), "plan"),
    (re.compile(r"(?i)\btasks?\b|\btarefas\b"), "tasks"),
    (re.compile(r"(?i)\bexecute\b|\blote\b|\bimplement|\bcorre[cç]"), "execute"),
]


def exec_lanes(all_events, ex):
    """The last `raias` event of the execution `ex` (multi-system mode), or None."""
    rec = None
    for e in all_events:
        if e.get("t") == "raias" and e.get("ex") == ex and e.get("lanes"):
            rec = e
    return rec


def lane_keys(lanes_rec):
    return {lane["tk"] for lane in (lanes_rec or {}).get("lanes") or []}


def active_lanes(st):
    """Lanes of the execution in force in the session (`raias` state), or None - outside multi-system mode."""
    r = st.get("raias") if isinstance(st, dict) else None
    if isinstance(r, dict) and r.get("lanes") and r.get("ex") and r.get("ex") == st.get("ex"):
        return r
    return None


def _cmd_dirs(cmd):
    """Absolute directories a shell command reveals: the `cd <dir>` ones, the --root and the `git -C <dir>`."""
    cmd = _expand_vars(cmd or "")
    out = []
    for m in CD_RE.finditer(cmd):
        out.append(m.group(1))
    out += [v for v in (_opt(cmd, "--root"), _opt(cmd, "-C")) if v]
    res = []
    for d in out:
        d = _native_path(str(d).strip().strip("\"'`").replace("\\", "/"))
        if d and "$" not in d and _is_abs(d):
            res.append(d)
    return res


def _lane_match_dir(path, lanes):
    """Lane (tk) whose repository or artifacts folder contains `path`; None outside all of them."""
    if not path:
        return None
    best = None
    for lane in lanes:
        for base in (lane.get("root"), lane.get("project_dir")):
            if base and _inside(path, base) and (best is None or len(base) > best[0]):
                best = (len(base), lane["tk"])  # the most specific folder wins (nested repositories)
    return best[1] if best else None


def _lane_by_name(name, lanes):
    name = (name or "").strip().casefold()
    if not name:
        return None
    exact = [lane["tk"] for lane in lanes if lane["project"].casefold() == name]
    if exact:
        return exact[0]
    partial = [lane["tk"] for lane in lanes if name in lane["project"].casefold()]
    return partial[0] if len(partial) == 1 else None


def lane_of_command(cmd, cwd, lanes, store=None):
    """Lane of a main thread command: --root, --project, `git -C` or the `cd`; None without a signal (orchestration)."""
    if not cmd:
        return None
    cmd = _expand_vars(cmd)
    root = _root_from_command(cmd, cwd, store)
    hit = _lane_match_dir(root, lanes) if root else None
    if hit:
        return hit
    hit = _lane_by_name(_clean_opt(_opt(cmd, "--project")), lanes)
    if hit:
        return hit
    for d in reversed(_cmd_dirs(cmd)):  # the last `cd` is the directory in force
        hit = _lane_match_dir(d, lanes)
        if hit:
            return hit
    return None


def lane_of_agent(meta, scan, lanes):
    """(lane, reason) of a subagent: `[<Project>]` prefix of the description; shared agent (jira-history); majority of the
    directories it used; the system name in the description. lane None = orchestration."""
    desc = str((meta or {}).get("description") or "")
    m = LANE_PREFIX_RE.match(desc)
    if m:
        name = m.group(1).strip()
        if name.casefold() in LANE_SHARED_NAMES:
            return None, "prefix"
        hit = _lane_by_name(name, lanes)
        if hit:
            return hit, "prefix"
    atype = str((meta or {}).get("agentType") or "")
    if any(a in atype for a in LANE_SHARED_AGENTS):
        return None, "shared agent"
    votes = {}
    for d, c in ((scan or {}).get("dirs") or {}).items():
        hit = _lane_match_dir(d, lanes)
        if hit:
            votes[hit] = votes.get(hit, 0) + int(c or 0)
    if votes:
        top = max(votes, key=votes.get)
        if len(votes) >= LANE_CROSS:  # a subagent of one system touches its own and, at most, one shared folder
            return None, "several systems"
        if votes[top] >= LANE_MAJORITY * sum(votes.values()):
            return top, "paths"
        return None, "several systems"
    low = desc.casefold()
    named = [lane["tk"] for lane in lanes if lane["project"].casefold() in low]
    if len(named) == 1:
        return named[0], "description"
    return None, "no signal"


def stage_from_description(desc):
    """Stage of a subagent without a known type (e.g. fork) from the description given by the orchestrator; None without a clue."""
    for rx, stage in DESC_STAGE:
        if rx.search(desc or ""):
            return stage
    return None


def event_lane(e, main_cmd, agent_lane, lanes, cwd, store=None):
    """Lane of a session event in multi-system mode: "*" = all (prompt, end of turn, question, permission),
    "" = orchestration, or the tk of the lane. The `lane` written by the hook wins; without it (reprocessed execution), the
    gate command through the tool_use_id and the subagent through the agent_id."""
    t = e.get("t")
    if t in LANE_SHARED_EVENTS:
        return "*"
    if "lane" in e:
        return e.get("lane") or ""
    if t in ("gate", "commit"):
        return lane_of_command(main_cmd.get(e.get("tuid")), cwd, lanes, store) or ""
    if t in ("sub_start", "sub_stop"):
        return agent_lane.get(e.get("aid")) or ""
    if t == "jev":
        return (_lane_match_dir(e.get("root"), lanes) if e.get("root") else None) or _lane_by_name(e.get("project"), lanes) or ""
    return ""  # tool, skill, bind, session, rtk without a lane, mark, scope: orchestration


def lane_target(store, sid, lanes_rec, lane):
    return Target(store, lane["project"], lane["project_dir"], lanes_rec.get("task"), sid, ex=lanes_rec["ex"], n=lane["n"])


def lane_targets(store, st):
    """The flows of the lanes and the orchestration one of the execution in force (empty outside multi-system mode)."""
    lanes = active_lanes(st)
    if not lanes:
        return []
    out = [lane_target(store, st["sid"], lanes, lane) for lane in lanes["lanes"]]
    out.append(Target(store, st.get("project"), st.get("project_dir"), None, st["sid"], ex=st["ex"], orch=True))
    return out


def lane_stats(store, target, lanes_rec):
    """Orchestration: tk of the lane -> its statistics.json (the lanes are consolidated before the orchestration)."""
    out = {}
    for lane in lanes_rec["lanes"]:
        if lane.get("n"):
            s = read_stats(store.exec_stats(target.sid, lane["project"], lanes_rec.get("task"), lane["n"])) or {}
            if s:
                out[lane["tk"]] = s
    return out


def multi_info(store, target, lanes_rec, snaps=None):
    """`multi` block of statistics.json in multi-system mode: the role of the flow (orchestration or system), the link of
    the general dashboard and the lanes - in the orchestration, with the summary of each one (read from the lane's statistics.json)."""
    if target.orch and snaps is None:
        snaps = lane_stats(store, target, lanes_rec)
    rows = []
    for lane in lanes_rec["lanes"]:
        row = {"tk": lane["tk"], "project": lane["project"], "n": lane.get("n"), "root": lane.get("root"),
               "key": f"{lane['tk']}#v{lane['n']}" if lane.get("n") else None}
        if target.orch and lane.get("n"):
            s = (snaps or {}).get(lane["tk"]) or {}
            if s:
                stages = s.get("stages") or []
                cur = next((x for x in stages if x.get("status") == "running"), None)
                tasks = (s.get("execute") or {}).get("tasks") or []
                live = s.get("live") or {}
                row.update(status=s.get("status"), live=live.get("state"), waiting_on=live.get("waiting_on"),
                           subagents_running=live.get("subagents_running") or 0,
                           background_running=live.get("background_running") or 0,
                           stage=(cur or {}).get("name") or ("Completed" if is_done(s.get("status")) else "Between stages"),
                           stages=[{"key": x.get("key"), "name": x.get("name"), "status": x.get("status")} for x in stages],
                           progress=(s.get("progress") or {}).get("pct"),
                           tasks_done=sum(1 for x in tasks if x.get("status") == "done"), tasks_total=len(tasks),
                           tokens=((s.get("totals") or {}).get("tokens") or {}).get("total"),
                           active_s=(s.get("totals") or {}).get("active_s"),
                           agents=sum(a.get("runs") or 0 for a in s.get("agents_used") or []),
                           generated=s.get("generated"))
        rows.append(row)
    return {"role": "orquestracao" if target.orch else "sistema", "ex": lanes_rec["ex"], "task": lanes_rec.get("task"),
            "hub": f"orquestracao/{lanes_rec['ex']}", "since": iso(lanes_rec.get("ts")), "lanes": rows}


def register_lanes(store, st, task, roots, ts=None, company=None, rtk=True, cwd=None):
    """Turns the multi-system mode on in the execution in force: one lane per repository (its own execution N in the
    system's Plan/<ID_Task>/executions.json and in the feature index), the `raias` event and the initial RTK reading
    of each lane. Returns (lanes, errors); with fewer than 2 valid lanes it writes nothing.

    Reprocessing an old session: `ts` = start of the execution, `rtk=False` (the reading of now does not hold for the past)
    and `cwd` = directory the session opened in (base of the relative --root values)."""
    ts = ts or now()
    if not st.get("ex"):
        open_execution(store, st, ts - 0.001, "raias")
    task = jarvis_paths._sanitize(task)
    company = company or st.get("company") or None
    lanes, errors, seen = [], [], set()
    for r in roots:
        raw = str(r or "").strip().strip("\"'")
        if not raw:
            continue
        cand = os.path.abspath(_native_path(raw.replace("\\", "/")))
        if not valid_repo_root(cand, store):
            errors.append(f"{raw}: not a valid repository directory (outside the artifacts and the skill)")
            continue
        try:
            paths = jarvis_paths.resolve(root=cand, base=None if company else store.base,
                                         group=st.get("group") or None, company=company)
        except jarvis_paths.PathError as e:
            errors.append(f"{raw}: {e}")
            continue
        if bad_project_dir(paths.project, paths.project_dir):
            errors.append(f"{raw}: invalid project ({paths.project})")
            continue
        tk = f"{paths.project}/{task}"
        if tk in seen:
            continue
        seen.add(tk)
        try:
            n = jarvis_paths.execution_number(os.path.join(paths.project_dir, jarvis_paths.PLAN, task), st["ex"], sid=st["sid"],
                                              ts=ts, floor=jarvis_paths.existing_max_version(paths.project_dir, task))
        except Exception as e:  # noqa: BLE001
            store.log_error("raias:execucao", e)
            n = None
        if not n:
            errors.append(f"{raw}: could not register the execution in {paths.project_dir}")
            continue
        index_add(store, paths.project, paths.project_dir, task, st["sid"], ts, company, ex=st["ex"], n=n)
        lanes.append({"tk": tk, "project": paths.project, "project_dir": paths.project_dir, "root": cand, "n": n})
    if len(lanes) < 2:
        return lanes, errors + ["multi-system mode needs at least 2 valid repositories - nothing was written"]
    cwd = cwd or st.get("cwd")
    rec = {"t": "raias", "ts": ts, "sid": st["sid"], "ex": st["ex"], "task": task, "company": company,
           "cwd": cwd, "lanes": lanes}
    recs = [rec] + ([dict(rtk_record(st, ts, "inicio", rtk_snapshot(lane["root"]), ex=st["ex"], tk=lane["tk"]), lane=lane["tk"])
                     for lane in lanes] if rtk else [])
    with store.lock(f"sessao/{st['sid']}"):
        append_jsonl(store.session_events(st["sid"]), recs)
    st["raias"] = {"ex": st["ex"], "task": task, "cwd": cwd, "lanes": lanes, "ts": ts}
    for k in ("task", "tk", "tk_dir", "n"):  # the session no longer follows a single feature: it follows the lanes
        st[k] = None
    if company:
        st["company"] = company
    try:
        os.remove(store.pending_stats(st["sid"]))
    except OSError:
        pass
    return lanes, errors


def apply_scope(store, st, cmd):
    """--company/--group/--root/--project revealed in a skill command realign the project and the statistics folder.

    The skill passes --company <id> (company of the first step) and --root <repository> to all the scripts: the `group`
    of the company changes the artifacts folder (<base>/<Company>/<Project>) and the --root defines the project when the
    session cwd is a parent folder with several repositories. The statistics have to go to the same folder the
    validators use. Returns True when the destination changed (the caller reopens the task binding).
    """
    cmd = _expand_vars(cmd)
    company, group = _clean_opt(_opt(cmd, "--company")), _clean_opt(_opt(cmd, "--group"))
    root, project = _root_from_command(cmd, st.get("cwd"), store), _clean_opt(_opt(cmd, "--project"))
    if project and not PROJECT_NAME_RE.match(project):
        project = None
    if company is None and group is None and root is None and project is None:
        return False
    company = company if company is not None else st.get("company") or ""
    group = group if group is not None else st.get("group") or ""
    try:
        # With a company, the base comes from its artifacts.dir (or from the default); without a company, from the store.
        # With --root, the project is detected in that repository; without it, the project the session already knows stays.
        paths = jarvis_paths.resolve(root=root or st.get("cwd") or ".", project=project or (None if root else st.get("project")),
                                     base=None if company else store.base, group=group or None, company=company or None)
    except jarvis_paths.PathError:
        return False
    if bad_project_dir(paths.project, paths.project_dir):
        return False
    if (company, group, paths.project, paths.project_dir) == (st.get("company") or "", st.get("group") or "",
                                                              st.get("project"), st.get("project_dir")):
        return False
    st["company"], st["group"] = company, group
    st["project"], st["project_dir"] = paths.project, paths.project_dir
    if root:
        st["cwd"] = root
    return True


EXEC_FIELDS = ("inv", "ex", "ex_ts", "task", "tk", "tk_dir", "n")


def save_session(store, st):
    """Writes the session state. Hooks (async) and manual commands write the same file: if another process has already
    opened a newer execution, its execution fields win (the in-memory copy of this one is stale)."""
    cur = read_json(store.session_state(st["sid"])) or {}
    if int(cur.get("inv") or 0) > int(st.get("inv") or 0):
        for k in EXEC_FIELDS:
            st[k] = cur.get(k)
    # `stats.py lanes` wrote the multi-system mode while this process (a hook) held an old copy of the state
    if active_lanes(cur) and not active_lanes(st) and cur.get("ex") == st.get("ex"):
        st["raias"] = cur["raias"]
        for k in ("task", "tk", "tk_dir", "n"):
            st[k] = None
    write_json(store.session_state(st["sid"]), st)


def target_for(store, st):
    if active_lanes(st):  # multi-system mode: what does not belong to a lane belongs to the orchestration (the general dashboard)
        return Target(store, st.get("project"), st.get("project_dir"), None, st["sid"], ex=st.get("ex"), orch=True)
    return Target(store, st.get("project"), st.get("project_dir"), st.get("task"), st["sid"], ex=st.get("ex"), n=st.get("n"))


def _stamp(st, records):
    """Stamps the records with the execution (`ex`) and the feature (`tk`) in force in the session; before the bind only the execution."""
    tk, ex = st.get("tk"), st.get("ex")
    for r in records:
        if tk:
            r.setdefault("tk", tk)
        if ex:
            r.setdefault("ex", ex)
    return records


# --------------------------------------------------------------------------- RTK and Jarvis version

RTK_LIVE_TTL = 60  # s: cache of the live `rtk gain` reading (the dashboard reconsolidates every ~1.5 s)
RTK_LIVE_FILE = "rtk-live.json"


def jarvis_version():
    """Jarvis IA version (VERSION of the installation) or None; never raises."""
    try:
        import jarvis_version as jv
        return jv.version()
    except Exception:  # noqa: BLE001 - statistics never get in the way of the skill
        return None


def rtk_snapshot(root):
    """RTK reading in the repository folder: {"state": ativo|desabilitado|ausente|sem_leitura, "root", "gain"}.
    `gain` = totals of `rtk gain -p -f json` (None outside the ativo state). Never raises."""
    try:
        import rtk_bridge
        info = rtk_bridge.status(with_version=False)
        gain = rtk_bridge.gain(root) if info["state"] == "ativo" else None
    except Exception:  # noqa: BLE001
        return {"state": "sem_leitura", "root": root, "gain": None}
    state = info["state"] if info["state"] != "ativo" or gain is not None else "sem_leitura"
    return {"state": state, "root": root, "gain": gain}


def rtk_record(st, ts, kind, snap=None, ex=None, tk=None):
    """`rtk` event (kind = inicio | fim). Without explicit `ex`/`tk`, _stamp sets the session ones."""
    snap = snap if snap is not None else rtk_snapshot(st.get("rtk_root") or st.get("cwd"))
    rec = {"t": "rtk", "ts": ts, "sid": st["sid"], "kind": kind, **snap}
    if ex:
        rec["ex"] = ex
    if tk:
        rec["tk"] = tk
    return rec


def rtk_live(store, root):
    """Live `rtk gain` reading (open execution), with an RTK_LIVE_TTL cache per folder."""
    path = os.path.join(store.dir, RTK_LIVE_FILE)
    key = os.path.normcase(os.path.abspath(root or "."))
    cache = read_json(path) or {}
    hit = cache.get(key) if isinstance(cache, dict) else None
    if hit and now() - float(hit.get("ts") or 0) < RTK_LIVE_TTL:
        return hit.get("snap")
    snap = rtk_snapshot(root)
    try:
        cache = cache if isinstance(cache, dict) else {}
        cache[key] = {"ts": now(), "snap": snap}
        write_json(path, cache)
    except Exception as e:  # noqa: BLE001
        store.log_error("rtk:cache", e)
    return snap


def _rtk_zero(state, final=False):
    return {"state": state, "commands": 0, "input_tokens": 0, "output_tokens": 0, "saved_tokens": 0,
            "savings_pct": 0.0, "cost_avoided_usd": 0.0, "oversized_excluded": 0, "final": final}


def summarize_rtk(store, events, open_flow, model=None):
    """RTK saving in a flow: final reading (`rtk` event fim, or live with the flow open) - initial reading.
    `cost_avoided_usd` is an estimate: tokens saved × input price of the main model."""
    rows = [e for e in events if e.get("t") == "rtk"]
    start = next((e for e in rows if e.get("kind") == "inicio"), None)
    if not start:
        return _rtk_zero("sem_leitura", final=not open_flow)
    if start.get("state") != "ativo" or not start.get("gain"):
        return _rtk_zero(start.get("state") or "sem_leitura", final=not open_flow)
    end = next((e for e in rows if e.get("kind") == "fim" and (e.get("ts") or 0) >= (start.get("ts") or 0)), None)
    if end:
        snap, final = end, True
    elif open_flow:
        snap, final = rtk_live(store, start.get("root")), False
    else:
        return _rtk_zero("sem_leitura", final=True)
    g0, g1 = start["gain"], (snap or {}).get("gain")
    if not g1:
        return _rtk_zero((snap or {}).get("state") or "sem_leitura", final=final)
    d = {k: max(0, int(g1.get(k) or 0) - int(g0.get(k) or 0))
         for k in ("total_commands", "total_input", "total_output", "total_saved", "oversized_excluded")}
    saved = d["total_saved"] or max(0, d["total_input"] - d["total_output"])
    price = price_for(model, load_prices(store)) if model else None
    return {"state": "ativo", "commands": d["total_commands"], "input_tokens": d["total_input"],
            "output_tokens": d["total_output"], "saved_tokens": saved,
            "savings_pct": round(saved / d["total_input"] * 100, 1) if d["total_input"] else 0.0,
            "cost_avoided_usd": round(saved * float(price["input"]) / 1e6, 6) if price and price.get("input") else 0.0,
            # outputs above the agent cap (~30k chars): `rtk gain` leaves them out of the totals, so the savings are higher
            "oversized_excluded": d["oversized_excluded"], "final": final}


def _merge_rtk(parts):
    """Adds up the RTK saving of the executions of the feature; state = ativo if any execution had RTK active."""
    parts = [r for r in parts if r]
    if not parts:
        return _rtk_zero("sem_leitura", final=True)
    active = [r for r in parts if r.get("state") == "ativo"]
    acc = _rtk_zero("ativo" if active else parts[-1].get("state") or "sem_leitura", final=all(r.get("final") for r in parts))
    for r in active:
        for k in ("commands", "input_tokens", "output_tokens", "saved_tokens", "oversized_excluded"):
            acc[k] += int(r.get(k) or 0)
        acc["cost_avoided_usd"] += float(r.get("cost_avoided_usd") or 0)
    acc["savings_pct"] = round(acc["saved_tokens"] / acc["input_tokens"] * 100, 1) if acc["input_tokens"] else 0.0
    acc["cost_avoided_usd"] = round(acc["cost_avoided_usd"], 6)
    return acc


EXEC_DEDUP_S = 180  # hook of the invocation + `stats.py start` of the same invocation: a single execution
SKILL_PROMPT_RE = re.compile(r"^\s*/(?:[\w-]+:)*jarvis-(?:dev|docs)(?![\w-])")  # jarvis-docs: `docs` profile
SKILL_NAME_RE = re.compile(r"jarvis-(?:dev|docs)(?![\w-])")

# ---- Initial prompt: what the user typed when calling the skill (dashboard panel "Initial prompt"). The skill hooks only
# apply after it loads, so in the 1st invocation the text comes from the transcript; always with the secrets masked.
SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"), "[private key hidden]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}"), r"\1 [hidden]"),
    (re.compile(r"\bATATT[A-Za-z0-9_=-]{16,}"), "[hidden]"),                                     # Atlassian API token
    (re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}"), "[hidden]"),                             # Anthropic, OpenAI, Stripe
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), "[hidden]"),  # GitHub
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), "[hidden]"),                                # Slack
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[hidden]"),                                          # AWS
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), "[hidden]"),  # JWT
    (re.compile(r"(?i)\b(password|passwd|pwd|senha|secret|segredo|token|api[_-]?key|apikey|client[_-]?secret|access[_-]?key)"
                r"(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1\2[hidden]"),
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@"), r"\1[hidden]@"),       # user:password in a URL
]
# "User" messages in the transcript that were not typed by the user
NOT_TYPED_RE = re.compile(r"^\s*(?:<local-command-|<task-notification>|<bash-input>|<bash-stdout>|<user-memory-input>|"
                          r"\[Request interrupted|Caveat: )")
INJECTED_TAGS_RE = re.compile(r"<(system-reminder|ide_[a-z_]+)>[\s\S]*?</\1>")
SLASH_CMD_RE = re.compile(r"<command-name>\s*(.*?)\s*</command-name>")
SLASH_ARGS_RE = re.compile(r"<command-args>([\s\S]*?)</command-args>")


def redact_secrets(text):
    """Masks tokens, keys and passwords in free text (never raises)."""
    for rx, rep in SECRET_PATTERNS:
        text = rx.sub(rep, text)
    return text


def clean_user_prompt(text):
    """Typed prompt -> storable text: readable slash command, without injected tags, secrets masked, limited."""
    text = str(text or "")
    cmd = SLASH_CMD_RE.search(text)
    if cmd:  # "/jarvis-dev NN-1234 ..." arrives as <command-name>/<command-args> in the transcript
        args = SLASH_ARGS_RE.search(text)
        text = f"{cmd.group(1)} {args.group(1).strip() if args else ''}".strip()
    text = INJECTED_TAGS_RE.sub("", text).strip()
    text = redact_secrets(text)
    if len(text) > USER_PROMPT_MAX:
        text = text[:USER_PROMPT_MAX].rstrip() + " […]"
    return text


def find_transcript(sid):
    """Session transcript (~/.claude/projects/*/<sid>.jsonl) when the hook has not given the path yet."""
    try:
        import glob
        base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
        hits = glob.glob(os.path.join(base, "projects", "*", f"{sid}.jsonl"))
        return max(hits, key=os.path.getmtime) if hits else None
    except (OSError, ValueError):
        return None


def last_user_prompt(path, before=None):
    """Last message TYPED by the user in the transcript (up to `before`), or None. Ignores internal messages
    (isMeta, skill content), tool results, harness notices and task notifications."""
    if not path:
        return None
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - USER_PROMPT_SCAN))
            lines = f.read().splitlines()
    except (OSError, TypeError, ValueError):
        return None
    for raw in reversed(lines):
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("type") != "user" or d.get("isMeta") or d.get("isSidechain") or d.get("isCompactSummary"):
            continue
        ts = parse_ts(d.get("timestamp"))
        if before and ts and ts > before + 1:
            continue
        msg = d.get("message") if isinstance(d.get("message"), dict) else {}
        content = msg.get("content")
        blocks = content if isinstance(content, list) else []
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in blocks):
            continue
        text = text_of(content)
        images = sum(1 for b in blocks if isinstance(b, dict) and b.get("type") == "image")
        if NOT_TYPED_RE.match(text) or not (INJECTED_TAGS_RE.sub("", text).strip() or images):
            continue
        if images:
            text = (text + "\n" if text.strip() else "") + f"[{images} image(s) attached]"
        return text
    return None


def open_execution(store, st, ts, source, root=None, prompt_text=None, profile=None):
    """Opens a new EXECUTION of the skill in this session (one invocation: /jarvis-dev, Skill or `stats.py start`).

    Closes the flow of the previous execution, clears the feature in force (the events until the next `bind` - the
    Constitution - belong to this execution, never to the previous feature) and writes the `execucao` event. The same
    invocation seen twice (hook + `start` within EXEC_DEDUP_S, with no feature bound yet) does not open another. True = opened.
    """
    if st.get("ex") and st.get("ex_ts") and ts - float(st["ex_ts"]) < EXEC_DEDUP_S and not st.get("task"):
        return False
    prev = ((st["tk"].split("/", 1)[0], st["tk_dir"], st["task"], st.get("ex"), st.get("n"))
            if st.get("tk") and st.get("tk_dir") and st.get("task") else None)
    prev_lanes = lane_targets(store, st)  # multi-system mode: the lanes and the orchestration end here
    prev_lanes_rec = active_lanes(st)
    prev_tk, prev_root = st.get("tk"), st.get("rtk_root")
    root = root or st.get("cwd")
    snap = rtk_snapshot(root)  # final reading of the previous execution and initial one of this (same moment)
    recs = []
    for lane in (prev_lanes_rec or {}).get("lanes") or []:
        recs.append(dict(rtk_record(st, ts - 0.001, "fim", rtk_snapshot(lane["root"]), ex=prev_lanes_rec["ex"], tk=lane["tk"]),
                         lane=lane["tk"]))
    st.pop("raias", None)
    if prev and prev[3]:
        same = os.path.normcase(os.path.abspath(prev_root or root or ".")) == os.path.normcase(os.path.abspath(root or "."))
        # 1 ms before the opening: the previous flow ends BEFORE the `execucao` event (which marks the switch)
        recs.append(rtk_record(st, ts - 0.001, "fim", snap if same else rtk_snapshot(prev_root), ex=prev[3], tk=prev_tk))
    st["inv"] = int(st.get("inv") or 0) + 1
    st["ex"], st["ex_ts"] = f"{st['sid']}#{st['inv']}", ts
    for k in ("task", "tk", "tk_dir", "n"):
        st[k] = None
    st["rtk_root"] = root
    recs.append({"t": "execucao", "ts": ts, "sid": st["sid"], "ex": st["ex"], "source": source, "jv": jarvis_version(),
                 **({"profile": profile} if profile else {})})  # `stats.py start --profile`; absent = full
    try:  # what the user typed to call the skill: from the hook (UserPromptSubmit) or from the transcript (Skill, `start`)
        typed = prompt_text if prompt_text else last_user_prompt(st.get("tp") or find_transcript(st["sid"]), before=ts)
        typed = clean_user_prompt(typed) if typed else ""
        if typed:
            recs.append({"t": "user_prompt", "ts": ts, "sid": st["sid"], "ex": st["ex"], "text": typed})
    except Exception:  # noqa: BLE001 - statistics never get in the way of the skill
        pass
    recs.append(rtk_record(st, ts, "inicio", snap, ex=st["ex"]))
    target = target_for(store, st)
    with target.lock():
        append_jsonl(target.events, recs)
    try:
        os.remove(store.pending_stats(st["sid"]))
    except OSError:
        pass
    if prev:  # the previous execution ends here
        try:
            consolidate(Target(store, prev[0], prev[1], prev[2], st["sid"], ex=prev[3], n=prev[4]), ts)
        except Exception as e:  # noqa: BLE001 - statistics never get in the way of the skill
            store.log_error("execucao:anterior", e)
    for t in prev_lanes:  # lanes first, orchestration last (it reads the summary of each lane)
        try:
            consolidate(t, ts)
        except Exception as e:  # noqa: BLE001
            store.log_error("execucao:raias-anteriores", e)
    return True


def bind(store, st, task, ts=None, project=None):
    """Binds the session to the feature: writes the `bind` event to the session file (nothing is moved) and records the
    session in the feature index. Returns False when the session was already on that feature and folder."""
    if active_lanes(st):
        return False  # multi-system mode: each system already has its lane; the session does not switch feature
    ts = ts or now()
    if project and project != st.get("project"):
        paths = jarvis_paths.resolve(root=st.get("cwd") or ".", project=project, base=None if st.get("company") else store.base,
                                     group=st.get("group") or None, company=st.get("company") or None)
        st["project"], st["project_dir"] = paths.project, paths.project_dir
    if not st.get("project_dir") or bad_project_dir(st.get("project"), st.get("project_dir")):
        return False
    if not project and umbrella_project(st):
        return False  # parent folder with the repositories of the systems: the feature is bound when the system shows up
    task = jarvis_paths._sanitize(task)
    tk = f"{st['project']}/{task}"
    if st.get("task") == task and st.get("tk") == tk and os.path.normcase(st.get("tk_dir") or "") == os.path.normcase(st["project_dir"]):
        return False
    prev = ((st["tk"].split("/", 1)[0], st.get("tk_dir"), st.get("task"), st.get("ex"), st.get("n"))
            if st.get("tk") and st.get("tk_dir") and st.get("task") else None)
    ex, n = st.get("ex"), None
    if ex:  # number of this execution in the ID_Task (the same N as the _vN of the documents)
        try:
            n = jarvis_paths.execution_number(os.path.join(st["project_dir"], jarvis_paths.PLAN, task), ex, sid=st["sid"], ts=ts,
                                              floor=jarvis_paths.existing_max_version(st["project_dir"], task))
        except Exception as e:  # noqa: BLE001 - without a number, the flow goes on in the session × feature format
            store.log_error("bind:execucao", e)
    target = Target(store, st["project"], st["project_dir"], task, st["sid"], ex=ex if n else None, n=n)
    rec = {"t": "bind", "ts": ts, "sid": st["sid"], "task": task, "tk": tk, "project": st["project"],
           "project_dir": st["project_dir"], "company": st.get("company") or None, "tp": st.get("tp")}
    if ex and n:
        rec.update(ex=ex, n=n)
    recs = [rec]
    if prev and ex and prev[3] == ex and st.get("tk") != tk:  # same execution, another feature: RTK closes and reopens
        recs = [rtk_record(st, ts - 0.001, "fim", ex=ex, tk=st.get("tk")), rec]  # before the bind, which marks the switch
        st["rtk_root"] = st.get("cwd") or st.get("rtk_root")
        recs.append(rtk_record(st, ts, "inicio", ex=ex, tk=tk))
    with target.lock():
        append_jsonl(target.events, recs)
    index_add(store, st["project"], st["project_dir"], task, st["sid"], ts, st.get("company") or None,
              ex=ex if n else None, n=n)
    try:
        os.remove(store.pending_stats(st["sid"]))  # the provisional flow no longer exists
    except OSError:
        pass
    st["task"], st["tk"], st["tk_dir"], st["n"] = task, tk, st["project_dir"], n
    if prev:  # closes the previous flow now: `superseded_by`, end of time/tokens at the moment of the switch, aggregate of the previous feature
        try:
            consolidate(Target(store, prev[0], prev[1], prev[2], st["sid"], ex=prev[3], n=prev[4]), ts)
        except Exception as e:  # noqa: BLE001 - statistics never get in the way of the skill
            store.log_error("bind:fluxo-anterior", e)
    return True


def _rebind(store, st, ts=None):
    """Project or folder changed with a feature already bound: new `bind` for the same feature at the new destination."""
    return bind(store, st, st["task"], ts) if st.get("task") else False


# --------------------------------------------------------------------------- dashboard

def _port_open(port):
    import socket
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.3):
            return True
    except (OSError, ValueError, TypeError):
        return False


def dashboard_url(store):
    info = read_json(store.dashboard) or {}
    if info.get("port") and _port_open(info["port"]):
        return info.get("url") or f"http://127.0.0.1:{info['port']}/"
    return None


def dashboard_enabled():
    return os.environ.get("JARVIS_STATS_DASHBOARD", "1").strip().lower() not in ("0", "false", "no", "nao", "não")


DASHBOARD_FLAGS_NT = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP


def ensure_dashboard(store, wait=0.0):
    """Starts the dashboard (independent process, without a window) if it is not running. Returns the URL, if already known."""
    if not dashboard_enabled():
        return None
    url = dashboard_url(store)
    if url:
        return url
    starting = os.path.join(store.dir, "dashboard.starting")
    try:
        if os.path.exists(starting) and now() - os.path.getmtime(starting) < 10:
            return _wait_url(store, wait)
        os.makedirs(store.dir, exist_ok=True)
        with open(starting, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        return None
    import subprocess
    server = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats_dashboard.py")
    log = open(os.path.join(store.dir, "dashboard.log"), "a", encoding="utf-8")
    cmd = [sys.executable, server, "--base", store.base]
    kwargs = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "close_fds": True, "cwd": store.dir}
    if os.name == "nt":
        # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP: its own invisible console. Do not use DETACHED_PROCESS: without a
        # console, each console program the dashboard calls (`rtk gain`, `git`) opens a window that flashes.
        flags = DASHBOARD_FLAGS_NT
        try:
            subprocess.Popen(cmd, creationflags=flags | 0x01000000, **kwargs)  # + CREATE_BREAKAWAY_FROM_JOB
        except OSError:
            subprocess.Popen(cmd, creationflags=flags, **kwargs)
    else:
        subprocess.Popen(cmd, start_new_session=True, **kwargs)
    log.close()
    return _wait_url(store, wait)


def _wait_url(store, wait):
    deadline = now() + wait
    while True:
        url = dashboard_url(store)
        if url or now() >= deadline:
            return url
        time.sleep(0.1)


# --------------------------------------------------------------------------- hook

def stats_enabled():
    return os.environ.get("JARVIS_STATS", "1").strip().lower() not in ("0", "false", "no", "nao", "não")


IMPORTANT = {"gate", "commit", "sub_start", "sub_stop", "stop", "prompt", "skill", "session", "mark", "scope", "profile", "ask",
             "answer", "permission"}


# ---- OpenAI Codex: the same hook, called as `stats.py hook codex` by Codex's hooks.json (setups/install.py).
# What differs from Claude Code: the shell tool is always `Bash` and there is no PostToolUseFailure (the exit code comes
# in the response), no Skill tool (the skill is called as `$jarvis-dev` in the prompt), no AskUserQuestion, and the tokens
# come from the PostModelRequest hook (`usage` events) - the session file of Codex is not a stable format and is not read.
CODEX_SKILL_PROMPT_RE = re.compile(r"^\s*\$jarvis-(?:dev|docs)(?![\w-])")
CODEX_EXIT_RE = re.compile(r"(?:^|\n)\s*(?:exit code|exit_code|process exited with code)\s*[:=]?\s*(-?\d+)", re.I)
VALIDATOR_ERRORS_RE = re.compile(r"^validate_\w+: (\d+) error\(s\)", re.M)


def codex_response(resp):
    """`tool_response` of a Codex hook as a dict when it is JSON text; otherwise as it came."""
    if isinstance(resp, str) and resp.lstrip().startswith("{"):
        try:
            data = json.loads(resp)
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
    return resp


def codex_tool_ok(resp, output=""):
    """Did the shell command succeed? The exit code of the response; without one, the "exit code N" line of the output or
    the `validate_x: N error(s)` line the validators print; with none of them, True (as a command that ran)."""
    if isinstance(resp, dict):
        meta = resp.get("metadata") if isinstance(resp.get("metadata"), dict) else {}
        for holder in (resp, meta):
            for key in ("exit_code", "exitCode", "returncode"):
                value = holder.get(key)
                if isinstance(value, int) and not isinstance(value, bool):
                    return value == 0
        if isinstance(resp.get("success"), bool):
            return resp["success"]
    m = CODEX_EXIT_RE.search(output or "")
    if m:
        return int(m.group(1)) == 0
    errors = VALIDATOR_ERRORS_RE.findall(output or "")
    if errors:
        return all(int(n) == 0 for n in errors)
    return True


def codex_usage(token_usage):
    """{"in", "out", "cr"} from the `token_usage` of a PostModelRequest hook, or None. The cached input is part of the
    input there: `in` is the uncached share, `cr` the cached one (the same split the Claude transcript gives)."""
    if not isinstance(token_usage, dict):
        return None

    def first(*keys):
        for key in keys:
            value = token_usage.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return int(value)
        return 0
    details = token_usage.get("input_tokens_details") if isinstance(token_usage.get("input_tokens_details"), dict) else {}
    total_in = first("input_tokens", "input", "prompt_tokens")
    cached = first("cached_input_tokens", "cached_tokens", "cache_read_input_tokens") or int(details.get("cached_tokens") or 0)
    out = first("output_tokens", "output", "completion_tokens")
    cached = min(cached, total_in) if total_in else cached
    if not (total_in or out or cached):
        return None
    return {"in": max(0, total_in - cached), "out": out, "cr": cached}


# ---- Google Antigravity: `stats.py hook antigravity`, from the hooks.json that setups/install.py writes. The payload is
# camelCase (conversationId, toolCall, result, error) and is turned into the shape of the Claude Code hooks; the shell
# tool is `run_command`, there is no UserPromptSubmit (PreInvocation carries the user input), no Skill tool, no
# AskUserQuestion and no token count - the transcript of Antigravity is not a documented format and is not read.
ANTIGRAVITY_EVENTS = {"SessionStart": "SessionStart", "PreInvocation": "UserPromptSubmit", "PostToolUse": "PostToolUse",
                      "Stop": "Stop"}
ANTIGRAVITY_SHELL = ("run_command",)
ANTIGRAVITY_COMMAND_KEYS = ("CommandLine", "commandLine", "command", "cmd")


def antigravity_payload(payload):
    """The payload of an Antigravity hook in the shape handle_hook reads, or None for an event it does not record. The
    session is the root conversation; a subagent (its own conversation under that root) keeps it as agent_id."""
    if not isinstance(payload, dict):
        return None
    ev = ANTIGRAVITY_EVENTS.get(payload.get("hookEventName") or payload.get("hook_event_name") or "")
    conv = payload.get("conversationId") or payload.get("conversation_id")
    sid = payload.get("rootConversationId") or conv
    if not ev or not sid:
        return None
    paths = payload.get("workspacePaths") if isinstance(payload.get("workspacePaths"), list) else []
    out = {"hook_event_name": ev, "session_id": str(sid), "cwd": payload.get("cwd") or (paths[0] if paths else None),
           "transcript_path": payload.get("transcriptPath")}
    if conv and str(conv) != str(sid):
        out["agent_id"] = str(conv)
    if ev == "UserPromptSubmit":
        out["prompt"] = str(payload.get("lastUserInput") or "")
    elif ev == "PostToolUse":
        call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
        name = str(call.get("name") or "")
        out["tool_use_id"] = call.get("id")
        if name in ANTIGRAVITY_SHELL:
            command = next((str(args[k]) for k in ANTIGRAVITY_COMMAND_KEYS if args.get(k)), "")
            result = payload.get("result")
            resp = {"stdout": result if isinstance(result, str) else json.dumps(result, ensure_ascii=False) if result is not None else ""}
            if payload.get("error"):  # without an error the exit code of the output tells (codex_tool_ok)
                resp.update(success=False, stderr=str(payload["error"]))
            out.update(tool_name="Bash", tool_input={"command": command}, tool_response=resp)
        else:
            out.update(tool_name=name, tool_input=args, tool_response=payload.get("result"))
    return out


def handle_hook(payload, store, tool=None):
    if tool == "antigravity":
        payload = antigravity_payload(payload)
        if payload is None:
            return None
    ev = payload.get("hook_event_name")
    sid = payload.get("session_id")
    if not sid or not ev:
        return None
    ts = now()
    self_mode = tool == "self"  # a gate reporting its own run (gate_signal.py): no hook of the tool saw the command
    external = tool in ("codex", "antigravity", "self")  # no Claude transcript there: the exit code tells
    codex = tool == "codex"
    # Codex / Antigravity: their session file is not read as a transcript (`tp` stays empty); the path is kept only as information
    st, fresh = load_session(store, sid, payload.get("cwd"), None if external else payload.get("transcript_path"))
    if external and not self_mode and st.get("tool") != tool:
        st["tool"] = tool
        if payload.get("transcript_path"):
            st["rollout"] = payload.get("transcript_path")
    if tool == "antigravity" and ev == "UserPromptSubmit":
        # PreInvocation runs before every model call of a turn: only a new user input is a prompt
        if payload.get("agent_id") or payload["prompt"] == st.get("last_input"):
            save_session(store, st)
            return None
        st["last_input"] = payload["prompt"]

    if not st.get("project_dir"):
        save_session(store, st)
        return None
    records = []
    if fresh:
        records.append({"t": "session", "ts": ts, "sid": sid, "tp": st.get("tp"), "cwd": st.get("cwd")})

    tool = payload.get("tool_name")
    tin = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    if ev in ("PostToolUse", "PostToolUseFailure"):
        ok = ev == "PostToolUse"
        if external:  # no PostToolUseFailure there: the exit code tells
            payload = dict(payload, tool_response=codex_response(payload.get("tool_response")))
            ok = codex_tool_ok(payload["tool_response"], tool_output(payload["tool_response"]))
        cmd = str(tin.get("command") or "") if tool in SHELL_TOOLS else ""
        if tool == "AskUserQuestion":
            records.append({"t": "answer", "ts": ts, "sid": sid})  # the question was answered: the wait is over
        elif tool == "Skill" and SKILL_NAME_RE.search(str(tin.get("skill") or "")):
            open_execution(store, st, ts, "skill")  # each invocation of the skill is an execution
            records.append({"t": "skill", "ts": ts, "sid": sid, "skill": tin.get("skill")})
        elif cmd and not STATS_CMD_RE.search(cmd) and INTEREST_RE.search(cmd):
            lanes = active_lanes(st)
            lane = None
            if lanes:  # multi-system: the command tells the lane; the session neither realigns the project nor switches feature
                lane = lane_of_command(cmd, lanes.get("cwd") or st.get("cwd"), lanes["lanes"], store) or ""
            else:
                if apply_scope(store, st, cmd):
                    _rebind(store, st, ts)
                task = task_from_command(cmd)
                if task and task != st.get("task") and known_task(st, task, cmd):
                    append_jsonl(target_for(store, st).events, _stamp(st, records))  # what came before the bind stays with the previous feature
                    records = []
                    bind(store, st, task, ts, project=_opt(cmd, "--project"))
            found = classify(cmd)
            resp = payload.get("tool_response")
            output = tool_output(resp)
            bg = ok and background_id(resp, output)
            # language the user asked for the artifacts of this feature (--language; --idioma is the Portuguese alias)
            asked = _clean_opt(_opt(cmd, "--language") or _opt(cmd, "--idioma"))
            for i, g in enumerate(found):
                g.update(ts=ts, sid=sid, ok=ok if i == len(found) - 1 else True, tuid=payload.get("tool_use_id"))
                if asked:
                    g["language"] = asked
                if bg:  # went to the background: the result comes from the transcript, in the <task-notification>
                    g.update(ok=None, bg=True)
                if lanes:
                    g["lane"] = lane
                records.append(g)
            if not bg:
                apply_gate_verdicts(found, gate_verdicts(output))
                printed = COMMIT_LINE_RE.findall(output or "")
                for g, h in zip([g for g in found if g["t"] == "commit"], printed):
                    g["hash"] = h[:12]  # the short hash git printed: only the hash, never the subject
            if st.get("ex") and any(g.get("script") == "validate_resume" and g.get("ok") for g in found):
                if not lanes:
                    records.append(rtk_record(st, ts, "fim"))  # feature delivered: final RTK reading of this execution
                elif lane:  # multi-system: the Delivery of that system closes the RTK reading of its lane
                    ln = next(x for x in lanes["lanes"] if x["tk"] == lane)
                    records.append(dict(rtk_record(st, ts, "fim", rtk_snapshot(ln["root"]), tk=lane), lane=lane))
        if not any(r["t"] in ("gate", "commit", "skill", "answer") for r in records) and ts - st.get("last_tool", 0) >= TOOL_HEARTBEAT:
            records.append({"t": "tool", "ts": ts, "sid": sid, "name": tool, "ok": ok})
            st["last_tool"] = ts
    elif ev == "PreToolUse" and tool == "AskUserQuestion":
        # Pending skill question: wait for the user. Only the short labels (`header`) are recorded, never the text.
        qs = tin.get("questions") if isinstance(tin.get("questions"), list) else []
        headers = [str(q.get("header"))[:24] for q in qs if isinstance(q, dict) and q.get("header")][:4]
        records.append({"t": "ask", "ts": ts, "sid": sid, "n": len(qs) or 1, "headers": headers})
    elif ev == "PermissionRequest":
        records.append({"t": "permission", "ts": ts, "sid": sid, "name": tool})
    elif ev == "UserPromptSubmit":
        text = str(payload.get("prompt") or "")
        if SKILL_PROMPT_RE.match(text) or (codex and CODEX_SKILL_PROMPT_RE.match(text)):
            open_execution(store, st, ts, "prompt", prompt_text=str(payload.get("prompt")))  # /jarvis-dev again: new execution
        records.append({"t": "prompt", "ts": ts, "sid": sid})
    elif ev == "Stop":
        records.append({"t": "stop", "ts": ts, "sid": sid})
    elif ev in ("SubagentStart", "SubagentStop"):
        records.append({"t": "sub_start" if ev == "SubagentStart" else "sub_stop", "ts": ts, "sid": sid,
                        "aid": payload.get("agent_id"), "atype": payload.get("agent_type")})
    elif ev == "PostModelRequest" and codex:
        used = codex_usage(payload.get("token_usage"))
        if used:
            records.append(dict(used, t="usage", ts=ts, sid=sid, model=payload.get("model") or None,
                                aid=payload.get("agent_id") or None))

    if self_mode:
        for r in records:
            r["src"] = SELF_SRC
    target = target_for(store, st)
    with target.lock():
        append_jsonl(target.events, _stamp(st, records))
    important = any(r["t"] in IMPORTANT for r in records)
    if important or ts - st.get("last_consolidate", 0) >= CONSOLIDATE_EVERY:
        with target.lock():
            if active_lanes(st):  # multi-system: the lanes and, last, the orchestration (it reads the summary of each lane)
                touched = {r.get("lane") for r in records if r.get("lane")}
                every = any(r["t"] in ("stop", "sub_start", "sub_stop", "prompt") for r in records)
                for t in lane_targets(store, st):
                    if t.orch or every or t.tk in touched:
                        consolidate(t, ts)
            else:
                consolidate(target, ts)
        st["last_consolidate"] = ts

    if important:  # only stage events (gate, commit, subagent, stop, prompt, skill, session, mark, scope) start the dashboard
        ensure_dashboard(store, wait=0.0)  # the URL is shown by the skill (stats.py url), not by the hook
    save_session(store, st)


SELF_SRC = "self"  # `src` of an event a gate wrote about its own run (gate_signal.py), not a hook of the tool
SELF_OPTS = ("--root", "--project", "--base", "--group", "--company")


def from_hooks(e):
    """Did a hook of the tool write this event? (a gate reporting its own run is not a hook)"""
    return e.get("t") in HOOK_EVENT_TYPES and e.get("src") != SELF_SRC


def self_report(script, argv, code, store=None):
    """A gate script (or jarvis_paths.py) records its own run, for a session no hook of the tool is watching.

    It goes through the same path as the hook of a shell command (handle_hook): the command binds the feature, tells the
    lane in multi-system mode and becomes `gate` events - marked `src: self`. Only in a session with a run opened by
    `stats.py start` (the first action of every run): a gate run by hand, or by a test, records nothing. The session is the one of the tool or, with
    none, the manual session of the project (the one `stats.py start` opened), resolved with the --root/--company/--group/
    --project/--base of the gate itself. Called by gate_signal.report, which swallows any error.
    """
    import argparse
    import contextlib
    import io
    if script not in SKILL_SCRIPTS or not stats_enabled():
        return False
    args = argparse.Namespace(root=".", project=None, base=None, group=None, company=None)
    argv = [str(a) for a in argv]
    for i, a in enumerate(argv):
        for opt in SELF_OPTS:
            if a == opt and i + 1 < len(argv):
                setattr(args, opt[2:], argv[i + 1])
            elif a.startswith(opt + "="):
                setattr(args, opt[2:], a.split("=", 1)[1])
    store = store or Store.from_env(args.base)
    if store is None:
        return False
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        try:
            st = _current_session(store, args)  # warns on stderr and exits with 2 on a bad path: neither reaches the gate
        except SystemExit:
            return False
        if not st.get("project_dir") or not st.get("ex"):
            return False  # no run opened by `stats.py start` in this session: a gate run by hand (or by a test) records nothing
        if st.get("tp") or st.get("tool"):  # the hooks of the tool are registering this session: they record the command
            return False
        save_session(store, st)
        command = "python " + shlex.join([f"{script}.py"] + [a.replace("\\", "/") for a in argv])
        handle_hook({"hook_event_name": "PostToolUse", "session_id": st["sid"], "cwd": st.get("cwd"), "tool_name": "Bash",
                     "tool_input": {"command": command}, "tool_response": {"exit_code": int(code or 0)}}, store, tool="self")
    return True


def cmd_ask_link(_args=None):
    """SYNCHRONOUS hook (PreToolUse on AskUserQuestion): shows the user the dashboard link next to the question.

    Returns on stdout {"systemMessage": "📊 Dashboard: <url>"} - a message Claude Code displays to the user without
    changing the tool nor the permission flow (no decision field). It does not rewrite the question: changing the
    AskUserQuestion input requires the hook to answer in place of the user. Fast and silent: with no dashboard up, no
    session or any error, it prints nothing (the question goes on the same). Always exits with 0.
    """
    try:
        raw = read_stdin()  # UTF-8 whatever the console encoding (Windows: cp1252)
        payload = json.loads(raw) if raw.strip() else {}
        if not stats_enabled() or not dashboard_enabled():
            return 0
        store = Store.from_env()
        url = dashboard_url(store) if store else None
        if not url:
            return 0
        print(json.dumps({"systemMessage": f"📊 Dashboard: {dashboard_link(url, sid=payload.get('session_id'))}"}, ensure_ascii=False))
    except Exception:  # noqa: BLE001 - the hook never gets in the way of the question
        pass
    return 0


def cmd_hook(_args, tool=None):
    """`stats.py hook` (Claude Code, hooks of the SKILL.md), `stats.py hook codex` (Codex, hooks.json) or
    `stats.py hook antigravity` (Google Antigravity, hooks.json)."""
    store = None
    try:
        raw = read_stdin()  # UTF-8 whatever the console encoding (Windows: cp1252)
        payload = json.loads(raw) if raw.strip() else {}
        store = Store.from_env()
        if store is None or not stats_enabled():
            return 0
        handle_hook(payload, store, tool=tool or getattr(_args, "tool", None))
    except Exception as e:  # noqa: BLE001 - the hook never brings the session down
        if store:
            store.log_error("hook", e)
    return 0


# --------------------------------------------------------------------------- manual commands

def _root_given(store, args, sid):
    """Does the --root of the command tell the session which repository to use? Yes when it differs from the cwd of the
    process (as before) and ALSO when it equals the cwd but was passed explicitly and the session knows another
    repository: `cd <repo> && stats.py ... --root <repo>` in a session that started elsewhere (e.g. in the Jarvis
    repository) used to keep the old project and resolve the artifacts under it."""
    here = os.path.normcase(os.path.abspath("."))
    root = os.path.normcase(os.path.abspath(args.root or "."))
    if root != here:
        return True
    if str(args.root or ".").strip() in ("", ".", "./", ".\\") or not sid:
        return False
    saved_cwd = (read_json(store.session_state(sid)) or {}).get("cwd")
    return bool(saved_cwd) and os.path.normcase(os.path.abspath(saved_cwd)) != root


def _current_session(store, args):
    """Session of the tool (Claude Code: CLAUDE_CODE_SESSION_ID; Codex: the one its hooks registered -
    jarvis_paths.session_id) or, without it, one "manual" session per project.

    --company/--group/--project/--base, or a --root outside the cwd, realign the project and the artifacts folder
    of the session (the same resolution the validators use); without them what the session already knows holds. Did the
    folder change with a task bound? The binding is reopened at the new destination.
    """
    sid = jarvis_paths.session_id(args.root)
    if sid and active_lanes(read_json(store.session_state(sid)) or {}):
        # multi-system mode: the --root tells the lane of the command (see _manual_event); the session does not realign
        return load_session(store, sid)[0]
    company = (getattr(args, "company", None) or "").strip()
    group = (getattr(args, "group", None) or "").strip()
    root_given = _root_given(store, args, sid)
    if root_given and not valid_repo_root(os.path.abspath(args.root), store):
        print(f"stats: --root {args.root} ignored (it is not a git repository, or it is inside the artifacts/the skill)",
              file=sys.stderr)
        args.root = "."
        root_given = False
    explicit = bool(company or group or args.project or args.base or root_given)
    paths, keep = None, None
    if sid and explicit and not (root_given or args.project):
        # A session that already knows the project (from an earlier --root or from the cwd): --company/--group/--base alone do
        # not recompute it from the cwd. Without this, a session opened in a parent folder that is also a repository (e.g.
        # Acme/NN-388 inside the Acme git) would become the project "Acme" on every `jev_decide.py --company` and split the
        # feature into a false flow.
        saved = read_json(store.session_state(sid)) or {}
        if saved.get("project") and saved.get("project_dir"):
            keep = saved
            same = (company or saved.get("company") or "") == (saved.get("company") or "")
            if same and not group and not args.base:
                explicit = False
            else:
                try:
                    paths = jarvis_paths.resolve(root=saved.get("cwd") or ".", project=saved["project"], base=args.base or None,
                                                 group=group or saved.get("group") or None,
                                                 company=company or saved.get("company") or None)
                except jarvis_paths.PathError as e:
                    print(f"stats: {e}", file=sys.stderr)
                    raise SystemExit(2)
    if (not sid or explicit) and paths is None:
        paths = jarvis_paths.from_args(args, "stats")
        sid = sid or f"manual-{paths.project}"
    st, _ = load_session(store, sid, cwd=os.path.abspath(args.root))
    if paths or not st.get("project_dir"):
        paths = paths or jarvis_paths.from_args(args, "stats")
        changed = bool(st.get("project_dir")) and os.path.normcase(st["project_dir"]) != os.path.normcase(paths.project_dir)
        st["project"], st["project_dir"] = paths.project, paths.project_dir
        st["cwd"] = (keep.get("cwd") or st.get("cwd")) if keep else os.path.abspath(args.root)
        if company or group:
            st["company"], st["group"] = company or st.get("company"), group or st.get("group")
        if changed:
            _rebind(store, st)
    return st


def hook_health(store, st):
    """One-line warning when no hook of this skill has registered the Claude Code session (no transcript_path).

    It only makes sense with CLAUDE_CODE_SESSION_ID (in Copilot there are no hooks and the warning would be noise); the
    hooks are async, so it waits up to HOOK_WAIT_S for the record of the previous commands. None = all good.
    """
    if not os.environ.get("CLAUDE_CODE_SESSION_ID") or not stats_enabled() or st.get("tp"):
        return None
    deadline = time.time() + HOOK_WAIT_S
    while True:
        saved = read_json(store.session_state(st["sid"])) or {}
        if saved.get("tp"):
            st["tp"] = saved["tp"]
            return None
        if time.time() >= deadline:
            break
        time.sleep(0.2)
    return ("warning: no hook of this skill has registered this session so far - the dashboard will have no stages, gates, "
            "commits, subagents and tokens. Common cause: the hook command in the SKILL.md frontmatter did not find stats.py "
            "(the stderr stays in the async_hook_response records of the transcript). See references/statistics.md › Common problems.")


def _store_or_exit(args):
    store = Store.from_env(args.base)
    if store is None:
        print(f"stats: base directory of the artifacts not configured: {jarvis_paths.SETUP_HINT}", file=sys.stderr)
        raise SystemExit(2)
    return store


def _manual_event(args, record):
    store = _store_or_exit(args)
    st = _current_session(store, args)
    task = getattr(args, "task", None)
    lanes = active_lanes(st)
    if lanes:  # multi-system: the --root (or --project) of the command tells the lane; without it, it belongs to the orchestration
        root = os.path.abspath(_native_path(str(args.root or ".").replace("\\", "/")))
        given = os.path.normcase(root) != os.path.normcase(os.path.abspath("."))
        record["lane"] = ((_lane_match_dir(root, lanes["lanes"]) if given else None)
                          or _lane_by_name(getattr(args, "project", None), lanes["lanes"]) or "")
    elif task and task != st.get("task"):
        bind(store, st, task)
    target = target_for(store, st)
    record.update(ts=now(), sid=st["sid"])
    with target.lock():
        append_jsonl(target.events, _stamp(st, [record]))
        if lanes:
            for t in lane_targets(store, st):
                if t.orch or t.tk == record.get("lane"):
                    consolidate(t)
        else:
            consolidate(target)
    save_session(store, st)
    warn = hook_health(store, st)
    if warn:
        print(warn)
    return store, st, target


def cmd_bind(args):
    store = _store_or_exit(args)
    st = _current_session(store, args)
    if active_lanes(st):
        print("stats: multi-system mode active in this execution - each system already has its lane (stats.py lanes); "
              "bind does not apply. Pass --root <repository> to the scripts to tell the system.")
        return 0
    changed = bind(store, st, args.task)
    save_session(store, st)
    target = target_for(store, st)
    with target.lock():
        consolidate(target)
    print(f"stats: session {st['sid'][:8]} {'bound' if changed else 'already bound'} to {st['task']} ({target.dir})")
    warn = hook_health(store, st)
    if warn:
        print(warn)
    return 0


def cmd_mark(args):
    stage = "end" if args.stage.strip().lower() in MARK_END else normalize_stage(args.stage)
    if not stage:
        print(f"stats: unknown stage '{args.stage}'. Use: {', '.join(STAGE_KEYS)} or end.", file=sys.stderr)
        return 2
    rec = {"t": "mark", "stage": stage}
    _, st, _ = _manual_event(args, rec)
    if args.scope:
        return cmd_scope(args)
    print(f"stats: stage {stage} marked ({st.get('task') or 'session without ID_Task'})")
    return 0


def cmd_scope(args):
    scope = normalize_scope(args.scope)
    if not scope:
        print(f"stats: unknown scope '{args.scope}'. Use: {', '.join(SCOPES)} (or {', '.join(LEGACY_SCOPES)}).",
              file=sys.stderr)
        return 2
    _, st, _ = _manual_event(args, {"t": "scope", "scope": scope})
    print(f"stats: scope {scope} recorded ({st.get('task') or 'session without ID_Task'})")
    return 0


def cmd_profile(args):
    """`stats.py profile quick|full`: declares the profile of the run already open (same pattern as `scope`)."""
    profile = normalize_profile(args.profile)
    if not profile:
        print(f"stats: unknown profile '{args.profile}'. Use: {', '.join(PROFILES)} (or completo, compacto).", file=sys.stderr)
        return 2
    _, st, _ = _manual_event(args, {"t": "profile", "profile": profile})
    print(f"stats: profile {profile} recorded ({st.get('task') or 'session without ID_Task'})")
    return 0


def cmd_custom_agent(args):
    """`stats.py custom-agent`: start and end (with the result) of the company's custom agent of a stage.
    `stats.py guardrail`: the same for the guardrail check of a stage (any stage but the Verifier)."""
    guard = args.cmd == "guardrail"
    stage = guardrail_stage(args.stage) if guard else custom_stage(args.stage)
    if not stage and guard:
        print(f"stats: stage '{args.stage}' has no guardrail check. Use: constitution, specify, plan, tasks, execute, "
              "validation or delivery.", file=sys.stderr)
        return 2
    if not stage:
        print(f"stats: stage '{args.stage}' does not accept a custom agent. Use: execute, validation or delivery "
              "(aliases: implement, validacao, entrega, resume).", file=sys.stderr)
        return 2
    result = (args.result or "").strip().upper() or None
    if args.phase == "end" and result not in CUSTOM_RESULTS:
        print(f"stats: --result is required at the end: {' | '.join(CUSTOM_RESULTS)}.", file=sys.stderr)
        return 2
    path = os.path.abspath(os.path.expanduser(args.agent)) if args.agent else None
    name = (args.name or "").strip()
    if not name and path:
        try:
            import jarvis_company
            name = jarvis_company._agent_name(path)
        except Exception:  # noqa: BLE001 - the name of the file is enough
            name = os.path.splitext(os.path.basename(path))[0]
    rec = {"t": "guardrail" if guard else "custom_agent", "phase": args.phase, "stage": stage, "agent": name or None, "path": path}
    if result and args.phase == "end":
        rec["result"] = result
    if args.report:
        rec["report"] = os.path.abspath(os.path.expanduser(args.report))
    store, st, target = _manual_event(args, rec)
    print(f"stats: {'guardrail' if guard else 'custom agent'} {name or '-'} ({stage}) {args.phase}" + (f" {result}" if args.phase == "end" else "")
          + f" recorded ({st.get('task') or 'session without ID_Task'})")
    if args.phase == "start" and not args.report:
        if rec.get("lane"):  # multi-system: the report goes to the folder of the system of the --root
            target = next((t for t in lane_targets(store, st) if t.tk == rec["lane"]), target)
        report = custom_report_path(target, stage, name, folder="guardrails" if guard else "custom")
        if report:
            print(f"report: {report}")
    return 0


def custom_report_path(target, stage, name, folder="custom"):
    """Report of a custom agent in this run: <artefatos>/<Project>/Plan/<ID_Task>/custom/<stage>-<name>_vN.md (the
    folder is created; `guardrails/` for a guardrail check). `delivery` names the Entrega stage in the file. None
    without a feature or a run number."""
    if not (target and target.project_dir and target.task and target.n):
        return None
    slug = re.sub(r"[^a-z0-9]+", "-", str(name or "agent").lower()).strip("-") or "agent"
    label = "delivery" if stage == "resume" else stage
    folder = os.path.join(target.project_dir, "Plan", target.task, folder)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"{label}-{slug}_v{target.n}.md")


def cmd_prompt(args):
    """Final prompt: summary of the request written by the skill (never the literal prompt, code or secrets)."""
    text = (args.text or "").strip()
    if args.file:
        try:
            with open(args.file, encoding="utf-8") as f:
                text = f.read().strip()
        except OSError as e:
            print(f"stats: could not read {args.file}: {e}", file=sys.stderr)
            return 2
    if not text:
        print('stats: give the summary with --text "..." or --file <file>.', file=sys.stderr)
        return 2
    text = re.sub(r"\s+", " ", text)[:PROMPT_MAX]
    files = [p.strip() for p in (args.files or "").split(",") if p.strip()][:30]
    rec = {"t": "prompt_summary", "text": text, "files": files}
    company = (getattr(args, "company", None) or os.environ.get(jarvis_paths.ENV_COMPANY, "")).strip()
    if company:
        rec["company"] = company
    _, st, _ = _manual_event(args, rec)
    print(f"stats: prompt summary recorded ({st.get('task') or 'session without ID_Task'}, {len(text)} characters)")
    return 0


def cmd_render(args):
    """Prints statistics.md: of the feature (aggregate of all the sessions) when there is a task; of the provisional session without one."""
    store = _store_or_exit(args)
    st = _current_session(store, args)
    task = jarvis_paths._sanitize(args.task) if args.task else st.get("task")
    if task:
        project, project_dir = st["project"], st["project_dir"]
        targets = task_targets(store, project, project_dir, task)
        if not targets:
            print(f"stats: no session went through {project}/{task} (index in {store.tasks}; events in {store.sessions})", file=sys.stderr)
            return 1
        for t in targets:
            with t.lock():
                consolidate(t, aggregate=False)
        print(render_md(aggregate_task(store, project, project_dir, task), getattr(args, "language", None)))
        return 0
    target = target_for(store, st)
    if not os.path.exists(target.events):
        print(f"stats: no event in {target.events}", file=sys.stderr)
        return 1
    with target.lock():
        s = consolidate(target)
    print(render_md(s, getattr(args, "language", None)))
    return 0


_CENTRAL = {}


def central_flow_url():
    """Flow page of the central dashboard, or None when `dashboard.url` and its token are not configured (the default:
    everything stays on the local dashboard). Read once per process; never raises."""
    if "url" not in _CENTRAL:
        try:
            import dashboard_client
            conf = dashboard_client.load_settings()
            _CENTRAL["url"] = dashboard_client.flow_url(conf) if dashboard_client.enabled(conf) else None
        except Exception:  # noqa: BLE001
            _CENTRAL["url"] = None
    return _CENTRAL["url"]


def dashboard_link(url, sid=None, task_key=None):
    """Dashboard URL pointing at the flow of this session.

    The dashboard has no task selector: it shows only the flow in question. With `?sid=<session>` it follows the
    session (including when the ID_Task is born later); with `?task=<Project>/<ID_Task>` it pins a task.
    """
    from urllib.parse import quote
    url = central_flow_url() or url  # central dashboard configured (dashboard.url): the link the user gets is its
    sep = "&" if "?" in url else "?"
    if sid:
        return f"{url}{sep}sid={quote(str(sid), safe='')}"
    if task_key:
        return f"{url}{sep}task={quote(str(task_key), safe='')}"
    return url


def _session_for_cwd(store, root):
    """Without CLAUDE_CODE_SESSION_ID in the environment: the most recent hook session whose cwd is this repository."""
    import glob
    want = os.path.normcase(os.path.abspath(root or "."))
    best = None
    for sp in glob.glob(os.path.join(glob.escape(store.sessions), "*.json")):
        if sp.endswith(".statistics.json"):
            continue  # consolidations, not session states
        st = read_json(sp) or {}
        cwd = st.get("cwd")
        if not st.get("sid") or not cwd or os.path.normcase(os.path.abspath(cwd)) != want:
            continue
        try:
            mtime = os.path.getmtime(sp)
        except OSError:
            continue
        if best is None or mtime > best[0]:
            best = (mtime, st["sid"])
    return best[1] if best else None


CONTEXT_OFFER_TOKENS = 200_000   # from here on, the transition to Execute / Entrega offers a fresh context
CONTEXT_TAIL_BYTES = 4 * 1024 * 1024


def main_context(path):
    """Size of the main thread's context in its last response: the tokens the model read to answer it (input + cache
    read + cache write), which is what every following turn pays again. (tokens, model, ts) or None."""
    best = None
    for line in read_tail(path, CONTEXT_TAIL_BYTES).splitlines():
        if '"usage"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue  # the first line of the tail may be cut
        msg = d.get("message") if isinstance(d, dict) else None
        if not isinstance(msg, dict) or d.get("type") != "assistant" or d.get("isSidechain"):
            continue
        usage = msg.get("usage")
        if not isinstance(usage, dict):
            continue
        size = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        if size:
            best = (size, str(msg.get("model") or "") or None, parse_ts(d.get("timestamp")))
    return best


def cmd_context(args):
    """`stats.py context`: how large the conversation is now, and whether it is worth offering a fresh context before
    a stage that does not need the conversation (Execute, Entrega). Always exits with 0: it informs, it never blocks."""
    store = Store.from_env(getattr(args, "base", None))
    path = args.transcript
    if not path:
        sid = jarvis_paths.session_id(args.root) or (_session_for_cwd(store, args.root) if store else None)
        st = (read_json(store.session_state(sid)) or {}) if sid and store else {}
        path = st.get("tp") if st.get("tp") and os.path.exists(st["tp"]) else (find_transcript(sid) if sid else None)
    found = main_context(path) if path and os.path.exists(path) else None
    if not found:
        print("context: unavailable (no transcript of this session) · offer: no")
        return 0
    size, model, _ = found
    offer = size >= args.threshold
    print(f"context: {fmt_tok(size)} tokens in the main thread's last response"
          + (f" ({model})" if model else "") + f" · threshold {fmt_tok(args.threshold)} · offer: {'yes' if offer else 'no'}")
    if offer:
        print("  every turn from here on reads this again; the next stage works from the files - offer a fresh context "
              "(/compact, or a new session with `resume <ID_Task>`), after recording the Handoff")
    return 0


def cmd_models(args):
    """Spend per role x model of one company (`build_models_view`)."""
    import jarvis_company
    store = _store_or_exit(args)
    if not (args.company or "").strip():
        print("stats: models requires --company <id> (jarvis_company.py list)", file=sys.stderr)
        return 2
    try:
        view = build_models_view(store, args.company.strip(), days=args.days)
    except jarvis_company.ConfigError as e:
        print(f"stats: company '{args.company}': {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(view, ensure_ascii=False, indent=1))
        return 0
    print(f"{'role':<28} {'model':<28} {'features':<9} {'tokens':<9} {'US$':<9} share")
    for r in view["rows"]:
        cost = (r["cost"] or {}).get("total_usd")
        print(f"{r['owner'][:27]:<28} {r['model'][:27]:<28} {r['features']:<9} {fmt_tok(r['tokens']['total']):<9} "
              f"{'-' if cost is None else format(cost, '.2f'):<9} {'-' if r['share'] is None else format(r['share'], '.0%')}")
    window = f"last {view['days']} day(s)" if view["days"] else "all time"
    print(f"result=OK company={view['company']} features={view['features']} window=\"{window}\" cost_usd={view['cost_usd']}"
          + (f" without_detail={view['features_without_detail']} (recorded before 2.21: roles sharing a model are joined with +)"
             if view["features_without_detail"] else ""))
    return 0


def cmd_resumo(args):
    """General summary of a company (always one company): builds the summary of all its features and prints the dashboard link."""
    import jarvis_company
    store = _store_or_exit(args)
    company = (args.company or "").strip()
    if not company:
        print("stats: summary requires --company <id> (ask the user for the company: jarvis_company.py list)", file=sys.stderr)
        return 2
    try:
        company = jarvis_company.resolve(company)["id"]
    except jarvis_company.ConfigError as e:
        print(f"stats: company '{args.company}': {e}", file=sys.stderr)
        return 2
    snap = build_summary(store, company, recalc=args.recompute)
    url = ensure_dashboard(store, wait=4.0)
    if url:
        print(f"{url}{'&' if '?' in url else '?'}view=geral&empresa={company}")
    else:
        print(f"stats: the dashboard did not respond; see {os.path.join(store.dir, 'dashboard.log')}", file=sys.stderr)
    ts = snap["tasks"]
    done = sum(1 for t in ts if is_done(t["status"]))
    tok = sum(t["tokens"]["total"] for t in ts)
    act = sum(t["active_s"] for t in ts)
    orq = snap.get("orquestracoes") or []
    orq_tok = sum(o["tokens"]["total"] for o in orq)
    print(f"summary {snap['company']['name']}: {len(ts)} task(s) ({done} completed), {fmt_dur(act)} active, "
          f"{fmt_tok(tok)} tokens, US$ {sum(t['cost_usd'] for t in ts):.2f}"
          + (f" + multi-system orchestration ({len(orq)}): {fmt_tok(orq_tok)} tokens, US$ {sum(o['cost_usd'] for o in orq):.2f}"
             if orq else "")
          + (f" - {len(snap['errors'])} feature(s) with errors when recalculating" if snap["errors"] else ""))
    return 0 if url else 1


def cmd_inicio(args):
    """First action of every execution of the skill: opens the EXECUTION in this session and prints the dashboard URL.

    Each invocation of the skill is an execution, with its own statistics and its number N in the ID_Task (the _vN
    suffix of the documents, allocated at the first `bind`). If the hook of the invocation has just opened the execution
    (and it has no feature yet), it is reused. It depends neither on the company nor on the ID_Task.
    """
    store = _store_or_exit(args)
    sid = jarvis_paths.session_id(args.root)
    if sid:
        st, _ = load_session(store, sid, cwd=os.path.abspath(args.root))
    else:
        st = _current_session(store, args)
    profile = normalize_profile(args.profile) if getattr(args, "profile", None) else None
    if getattr(args, "profile", None) and not profile:
        print(f"stats: unknown profile '{args.profile}'. Use: {', '.join(PROFILES)} (or completo, compacto).", file=sys.stderr)
        return 2
    opened = open_execution(store, st, now(), "inicio", root=os.path.abspath(args.root), profile=profile)
    if profile and not opened:  # the hook of the invocation opened the execution first: the profile goes as its own event
        target = target_for(store, st)
        with target.lock():
            append_jsonl(target.events, _stamp(st, [{"t": "profile", "ts": now(), "sid": st["sid"], "profile": profile}]))
    save_session(store, st)
    url = ensure_dashboard(store, wait=4.0)
    if url:
        print(dashboard_link(url, sid=st["sid"]))
    else:
        print(f"stats: the dashboard did not respond; see {os.path.join(store.dir, 'dashboard.log')}", file=sys.stderr)
    print(f"execution {st['ex']} {'opened' if opened else 'already opened by this invocation'} - "
          "its number in the ID_Task (the _vN of the documents) is set when it is bound to the feature")
    print(f"Jarvis IA {jarvis_version() or 'unknown version'}")
    try:
        import rtk_bridge
        print(rtk_bridge.status()["label"])
    except Exception:  # noqa: BLE001 - statistics never get in the way of the skill
        print("RTK in an unknown state (rtk_bridge.py failed)")
    if not st.get("tp") and not st.get("tool") and not jarvis_paths.env_session_id():
        # No session of a tool with hooks (e.g. GitHub Copilot): the gates tell the dashboard their own run (gate_signal.py)
        print("no hooks in this session: the dashboard follows the stages by the gates you run (validate_*.py, check_commit.py, "
              "run_gate.py) - never skip one; tokens and subagents are not available; `stats.py mark <stage>` corrects a stage")
    return 0 if url else 1


def cmd_raias(args):
    """Multi-system mode: a request with several repositories executed in parallel (one subagent per system).

    Creates one lane per repository in this execution - each one a regular flow, with its N, its statistics_vN.md and
    its dashboard - and the orchestration flow, which is the general dashboard of the session (`?sid=`). Prints the general
    dashboard and the one of each system. Run it after `stats.py start` and before the first per-system subagent; without
    this command, the flow goes on as always (one system at a time).
    """
    store = _store_or_exit(args)
    sid = jarvis_paths.session_id(args.root)
    if sid:
        st, _ = load_session(store, sid, cwd=os.path.abspath(args.root))
    else:
        st = _current_session(store, args)
    company = (args.company or "").strip() or st.get("company") or None
    roots = [p.strip() for chunk in (args.roots or []) for p in re.split(r"[,;]", chunk) if p.strip()]
    lanes, errors = register_lanes(store, st, args.task, roots, company=company)
    for e in errors:
        print(f"stats: {e}", file=sys.stderr)
    if len(lanes) < 2:
        save_session(store, st)
        return 2
    save_session(store, st)
    with store.lock(f"sessao/{st['sid']}"):
        for t in lane_targets(store, st):
            try:
                consolidate(t)
            except Exception as e:  # noqa: BLE001 - statistics never get in the way of the skill
                store.log_error("raias:consolidar", e)
    url = ensure_dashboard(store, wait=4.0)
    from urllib.parse import quote
    print(f"multi-system mode: {len(lanes)} systems in execution {st['ex']} ({jarvis_paths._sanitize(args.task)})")
    if url:
        sep = "&" if "?" in url else "?"
        print(f"📊 General dashboard: {dashboard_link(url, sid=st['sid'])}")
        for lane in lanes:
            print(f"📊 {lane['project']} (v{lane['n']}): {url}{sep}flow={quote(lane['tk'] + '#v' + str(lane['n']), safe='')}")
    else:
        print(f"stats: the dashboard did not respond; see {os.path.join(store.dir, 'dashboard.log')}", file=sys.stderr)
        for lane in lanes:
            print(f"- {lane['project']} (v{lane['n']}): {lane['root']}")
    return 0 if url else 1


def cmd_url(args):
    """Dashboard URL for THIS execution of the flow.

    One dashboard instance per machine (port 8765 or the next free one) serves all the executions,
    including in parallel: each session gets its URL (?sid=<session>) and the page shows only its
    flow. The skill prints that URL to the user at the start of every execution.
    """
    store = _store_or_exit(args)
    url = ensure_dashboard(store, wait=4.0)
    if not url:
        print(f"stats: the dashboard did not respond; see {os.path.join(store.dir, 'dashboard.log')}", file=sys.stderr)
        return 1
    if getattr(args, "router", False):  # page of the /jarvis router (JEV decisions outside a feature)
        print(f"{url}{'&' if '?' in url else '?'}view=roteador")
        return 0
    sid = jarvis_paths.session_id(args.root) or _session_for_cwd(store, args.root)
    if not sid:  # harness without a session (manual marks): the "manual-<project>" session of stats.py mark
        try:
            sid = f"manual-{jarvis_paths.from_args(args, 'stats').project}"
        except SystemExit:
            sid = None
    print(dashboard_link(url, sid=sid))
    return 0


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog="stats.py", description="jarvis-dev execution statistics.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("hook", help="Called by the SKILL.md hooks, or by the hooks.json of Codex / Antigravity as `hook codex` / "
                        "`hook antigravity` (JSON payload on stdin)")
    sp.add_argument("tool", nargs="?", choices=["codex", "antigravity"], default=None, help="Harness that calls the hook, when it is not Claude Code")
    # name, Portuguese aliases (accepted, same behavior), help
    for name, aliases, helptext in (
            ("bind", [], "Binds the current session to an ID_Task"),
            ("mark", [], "Marks the start of a stage (or 'end'; alias 'fim')"),
            ("scope", ["escopo"], "Records the scope of the feature"),
            ("profile", ["perfil"], "Records the profile of the run (full = whole flow; quick = Specify → Tasks → Execute → Validation)"),
            ("prompt", [], "Records the Final prompt (skill summary: request, files and context) for the dashboard"),
            ("custom-agent", ["agente-personalizado"], "Records the start or the end (with the result) of the company's custom "
             "agent of a stage (execute, validation, delivery)"),
            ("guardrail", [], "Records the start or the end (with the result) of the guardrail check of a stage (the company's "
             "guardrails agent; every stage but the Verifier)"),
            ("render", [], "Consolidates now and shows statistics.md"),
            ("url", [], "Starts the dashboard if needed and shows the URL"),
            ("start", ["inicio"], "Opens a new execution of the skill in this session and shows the dashboard URL"),
            ("lanes", ["raias"], "Multi-system mode: one lane (flow and dashboard) per repository of this execution, in parallel"),
            ("summary", ["resumo"], "General summary of ONE company (all its features) and the dashboard link")):
        sp = sub.add_parser(name, aliases=aliases, help=helptext + (f" (alias: {', '.join(aliases)})" if aliases else ""))
        sp.set_defaults(cmd=name)
        jarvis_paths.add_arguments(sp)
        if name == "bind":
            sp.add_argument("task", help="ID_Task (Jira key or slug)")
        if name == "mark":
            sp.add_argument("stage", help=f"Stage: {', '.join(STAGE_KEYS)} or end (alias: fim)")
            sp.add_argument("--scope", "--escopo", dest="scope", default=None,
                            help=f"Scope of the feature ({', '.join(SCOPES)}; Portuguese values accepted)")
        if name == "scope":
            sp.add_argument("scope", help=f"{', '.join(SCOPES)} (Portuguese values accepted: {', '.join(LEGACY_SCOPES)})")
        if name == "profile":
            sp.add_argument("profile", help=f"{' | '.join(PROFILES)} (Portuguese values accepted: completo, compacto)")
        if name == "start":
            sp.add_argument("--profile", "--perfil", dest="profile", default=None,
                            help=f"Profile of the run: {' | '.join(PROFILES)} (default {DEFAULT_PROFILE}; quick = compact flow)")
        if name == "prompt":
            sp.add_argument("--text", default=None, help=f"Summary of the request (up to {PROMPT_MAX} characters; never the literal prompt)")
            sp.add_argument("--file", default=None, help="File with the summary (alternative to --text)")
            sp.add_argument("--files", default=None, help="Files/context considered, comma-separated")
        if name in ("custom-agent", "guardrail"):
            sp.add_argument("--stage", "--etapa", dest="stage", required=True,
                            help="execute | validation | delivery (aliases: implement, validacao, entrega, resume)"
                            if name == "custom-agent" else
                            "constitution | specify | plan | tasks | execute | validation | delivery")
            sp.add_argument("--agent", "--agente", dest="agent", required=True,
                            help="Path of the agent file (the one `jarvis_company.py custom-agent` / `guardrails` printed)")
            sp.add_argument("--name", default=None, help="Name of the agent (default: the `name:` of the file, else the file name)")
            sp.add_argument("--phase", "--fase", dest="phase", choices=["start", "end"], default="end",
                            help="start = dispatched; end = finished, with --result (default end)")
            sp.add_argument("--result", "--resultado", dest="result", default=None,
                            help=f"{' | '.join(CUSTOM_RESULTS)} (required with --phase end; MISSING = configured file not found)")
            sp.add_argument("--report", "--relatorio", dest="report", default=None, help="Report written by the agent (optional)")
        if name in ("mark", "scope", "profile", "prompt", "render", "custom-agent", "guardrail"):
            sp.add_argument("--task", default=None, help="ID_Task (default: the task already bound to the session)")
        if name == "render":
            sp.add_argument("--language", "--idioma", dest="language", default=None,
                            help="Language of the document shown (default: the one stored in the statistics)")
        if name == "url":
            sp.add_argument("--router", "--roteador", dest="router", action="store_true",
                            help="URL of the /jarvis router page (JEV decisions)")
        if name == "summary":
            sp.add_argument("--recompute", "--recalcular", dest="recompute", action="store_true",
                            help="Reconsolidates each feature first (slow: re-reads the transcripts)")
        if name == "lanes":
            sp.add_argument("--task", required=True, help="ID_Task shared by the systems (Jira key or slug)")
            sp.add_argument("--roots", action="append", required=True,
                            help="Repositories of the systems, comma-separated (or --roots repeated)")

    sp = sub.add_parser("models", aliases=["modelos"], help="Spend of one company per role (main thread or agent) x "
                                                            "model - where comparing models pays off first (alias: modelos)")
    sp.set_defaults(cmd="models")
    jarvis_paths.add_arguments(sp)
    sp.add_argument("--days", "--dias", dest="days", type=int, default=None, help="Only the features started in the last N days")
    sp.add_argument("--json", action="store_true")

    sp = sub.add_parser("context", help="Size of the main thread's context now and whether to offer a fresh context "
                                        "before the Execute or the Entrega (informative: always exits with 0)")
    jarvis_paths.add_arguments(sp)
    sp.add_argument("task", nargs="?", default=None, help="ID_Task (informative)")
    sp.add_argument("--transcript", default=None, help="Transcript file (default: the one of the current session)")
    sp.add_argument("--threshold", type=int, default=CONTEXT_OFFER_TOKENS,
                    help=f"Tokens from which the offer is made (default {CONTEXT_OFFER_TOKENS})")

    args = p.parse_args(argv)
    handlers = {"context": cmd_context, "hook": cmd_hook, "bind": cmd_bind, "mark": cmd_mark, "scope": cmd_scope, "profile": cmd_profile,
                "prompt": cmd_prompt, "render": cmd_render, "url": cmd_url, "start": cmd_inicio, "summary": cmd_resumo,
                "lanes": cmd_raias, "models": cmd_models, "custom-agent": cmd_custom_agent, "guardrail": cmd_custom_agent}
    return handlers[args.cmd](args)


if __name__ == "__main__":
    if sys.argv[1:] in (["hook"], ["hook", "codex"], ["hook", "antigravity"]):
        cmd_hook(None, tool=sys.argv[2] if len(sys.argv) > 2 else None)  # fast path: without argparse
        raise SystemExit(0)
    if sys.argv[1:] == ["ask-link"]:
        cmd_ask_link()  # synchronous AskUserQuestion hook: dashboard link next to the question
        raise SystemExit(0)
    raise SystemExit(main())
