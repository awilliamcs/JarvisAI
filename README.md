<div align="center">

# Jarvis IA

<p><b>Specialist agents and four skills that take a change from the card (Jira or GitHub issue) to the delivery.</b></p>

<p>
  <img src="https://img.shields.io/badge/license-MIT-2563eb" alt="MIT license">
  <img src="https://img.shields.io/badge/Claude%20Code-compatible-7c3aed" alt="Claude Code compatible">
  <img src="https://img.shields.io/badge/GitHub%20Copilot-compatible-16a34a" alt="GitHub Copilot compatible">
  <img src="https://img.shields.io/badge/OpenAI%20Codex-compatible-0ea5e9" alt="OpenAI Codex compatible">
  <img src="https://img.shields.io/badge/Google%20Antigravity-compatible-ea4335" alt="Google Antigravity compatible">
  <img src="https://img.shields.io/badge/Agent%20Skills-standard-475569" alt="Agent Skills standard">
</p>

<p><b>English</b> · <a href="README.pt-BR.md">Português</a></p>

**Version:** 2.16.1 · [CHANGELOG](CHANGELOG.md) · `/jarvis version` shows the installed version

</div>

**Contents**

<!-- toc -->

| Topic | Sections |
| --- | --- |
| **Get started** | [Prerequisites](#prerequisites) · [First use in 5 minutes](#first-use-in-5-minutes) · [Prompt examples](#prompt-examples) |
| **The project** | [Agents](#agents) · [Documentation](#documentation) · [Structure](#structure) · [Installation](#installation) |
| **jarvis-dev** | [Artifacts directory](#artifacts-directory) · [How the flow ensures quality](#how-the-flow-ensures-quality) · [Validation stage](#validation-stage) · [Acceptance tests stage](#acceptance-tests-stage) · [Entrega stage (Resume)](#entrega-stage-resume) · [Custom agents per company](#custom-agents-per-company) · [Guardrails per company](#guardrails-per-company) |
| **jarvis-docs and jarvis-sdlc** | [Documentation directory](#documentation-directory) · [jarvis-sdlc (unattended flow)](#jarvis-sdlc-unattended-flow) |
| **Configuration and integrations** | [Jira](#jira) · [Version](#version) · [Optional integrations](#optional-integrations) |
| **Development** | [Tests of Jarvis itself](#tests-of-jarvis-itself) · [Author](#author) |

<!-- /toc -->

Jarvis IA exists to help with software development: a flow that covers the work from the creation of the card, through specification and refinement, to the final delivery.

A team of 59 specialist agents + four skills, compatible with **Claude Code**, **GitHub Copilot** (VS Code, Copilot CLI), **OpenAI Codex** ([documents/codex.md](documents/codex.md)) and **Google Antigravity** ([documents/antigravity.md](documents/antigravity.md)) and with any harness that follows the Agent Skills standard.

Skills and agents are written in English. Everything the Jarvis generates (artifacts, including headings and labels, and Jira comments) follows the language configured per company (`language`; English by default). The README and the docs exist in Portuguese and in English.

| Skill | What it does |
| ----- | ------------ |
| `jarvis` | Router: you name the agent in the prompt ("use the postgres-dba") or Jarvis picks one or more agents for the request. A request that changes code is triaged into three lanes: direct (an agent, when no code of the repository changes), **compact flow** (`/jarvis quick` - a small change of up to three files: inline spec → `tasks.md` → Execute with gate and one commit per task → Validation with business validation and code review → push, with a single question and the run on the dashboard) or the full `jarvis-dev` |
| `jarvis-dev` | First step of every session: shows the link to the statistics dashboard and asks which company (options read from the configuration file - each with its own Jira and its own artifacts directory). Then the SDD flow: Constitution → Specify → Plan (optional) → Tasks (always generates `tasks.md`) → Execute (test first: red → green → refactor per task) → Validation → acceptance tests (for a company with a tests file: the project runs, the scenarios of the feature are executed and the evidence goes to the card) → Delivery (`Entrega`) (push of the commits after the Validation and the acceptance tests; in the Entrega stage the user selects the documents), with **chained** deterministic validators (each gate calls the previous one), a single confirmation question per stage (or automatic advance, if requested in the prompt), a scripted test gate (`run_gate.py`, with test counting), an independent Verifier, a final validation (business + code review of the whole feature, the only code review in the flow, with automatic fixes for up to 5 rounds) and, at the end, the PR text. While it runs, a local dashboard (`http://127.0.0.1:8765`) shows start and end, input and output tokens with a cost estimate in US$ (from Anthropic's published price table), the LLM model, the agents used, the flow per stage (name and status; click for details), the summary of the initial prompt, the generated artifacts with links and the forecast of the remaining time - all recorded in `Resume/<ID_Task>/statistics.json` (the dashboard's source) and `statistics.md`. With **JEV** (TypeSafe "System One", a decision model, not an LLM) enabled for the company, the small decisions of the flow - scope, agent per task, implicit dimensions, semantic lint of the criteria, task granularity, lesson dedup, relevance of the Constitution rules - come with calibrated confidence in ~100 ms, and the skill only follows the answer when the confidence is above the threshold |
| `jarvis-docs` | Documentation of a whole system, independent of how it is developed: **As-Is** (what exists, reverse-engineered from the code with `path:line` evidence - the context base before a migration, e.g. monolith → microservices), **To-Be** (target architecture, domain, decisions, contracts, migration plan, one specification and one runbook per service, traceability As-Is → To-Be), **sync** (updates only what the changed code affects, after `jarvis-dev` or any development) and **publish**. Company → Scope → Tasks (one task per document, followed on the dashboard) → Generation (specialist agents per package, PNG diagrams) → Verification (gate + independent verifier) → Approval → Publication, where it **always asks**: Local (the documentation directory of the configuration file) or Confluence (then the base path of the topic and its subpages). Documents outside the repository, versioned per run, in the configured language (English by default); the publication is only a repository for them |
| `jarvis-sdlc` | Unattended flow of one card (Jira or GitHub issue): planning with people in the loop - in a Slack thread or in the comments of the card - (every doubt becomes a question), development only after the OK of a named approver, then Tasks → Execute → Validation → acceptance tests → push → Delivery → pull request and rounds of agent review, on a runner (GitHub Actions). Driven by a Python orchestrator, with the same gates of `jarvis-dev`, tool-neutral (Claude Code, Codex, Copilot CLI, Antigravity CLI). The cards can be picked from the Jira board by an intake (board, assignee and column per company); Slack and the central dashboard are optional. See [documents/sdlc.md](documents/sdlc.md) |
| `jarvis-test` | Coming soon |

<p align="center">
  <img src="documents/assets/overview.png" alt="Jarvis IA: the four skills and what they share" width="880">
  <br><sub><em>Jarvis IA: the four skills and what they share</em></sub>
</p>

> **Make it your company's.** Two optional properties per company adapt the flow without touching the skills: [custom agents](#custom-agents-per-company) run the company's own check at the end of a stage (security review, coding standards, delivery checklist), and [guardrails](#guardrails-per-company) are the rules that hold in every stage of `jarvis-dev` and `jarvis-sdlc` (privacy, multi-tenant, architecture, what never to do). Both are plain Markdown files kept outside this repository; ready-to-copy examples are in [documents/examples/](documents/examples/).

## Prerequisites

| Tool | What for | Note |
| ---- | -------- | ---- |
| Python 3 | Setup, gates, statistics and dashboard | Standard library only, nothing to install. The skill hooks call `python3`: on Windows, check that `python3 --version` responds |
| Git | Per-task commits, feature diff, push | - |
| PowerShell 7 (`pwsh`) | Jira client (`setups/jira/jira.ps1`) and `setups/jarvis/set-artifacts-dir.ps1` | On Windows, the Windows PowerShell 5.1 that is already installed also works; on Linux and macOS, [install `pwsh`](https://learn.microsoft.com/powershell/scripting/install/installing-powershell). Without Jira, it is not needed |
| `gh` (GitHub CLI) | Pull Request review (`code-reviewer`, `github-pr`); reading GitHub issues when the tool has no GitHub MCP | Optional |
| What the company's projects need to start (e.g. Docker) | [Acceptance tests](#acceptance-tests-stage): the commands of the company's tests file start each project | Only for a company with a tests file |

Development and testing are done on Windows; the path examples use `C:\`. On Linux and macOS, use paths from your system (`~/jarvis-artifacts`).

## First use in 5 minutes

```bash
# 1. Clone and run the unified setup (it only asks for what is missing; empty Enter = do not use that tool)
python setups/setup.py

# 2. Restart the terminal and the editor (new environment variables)

# 3. Check
python setups/setup.py --show
python scripts/jarvis_paths.py

# 4. Use
#   /jarvis agents                           → lists the agents
#   /jarvis-dev develop card NN-1234        → full SDD flow starting from Jira
```

The configuration lives in a **usage file**, outside the repository: `<install.project_dir>/jarvis.config.json` (e.g. `C:\Users\you\source\IA\jarvis.config.json`) or, without `install.project_dir`, `~/.jarvis/config.json`. On the first run the setup creates it from [`setups/jarvis.config.example.json`](setups/jarvis.config.example.json) (the template, without credentials) and, on every following run, adds the new properties of the version with the value `null`, without touching what you filled in (backup first). The skills read the file on every run: **editing a parameter in it takes effect right away**, without running the setup. Fill in `artifacts.dir` (default) and, in `companies`, one entry per **company** (`id`, `name`, `language` - the language of the artifacts, e.g. `pt-BR` -, the `artifacts` block with its `dir` and the `jira` block with `base_url`, `email` and `token`; optionally the `jev` block with the TypeSafe key) and the setup uses everything without asking; whatever is missing is asked; with no answer, the tool is disabled (re-enable it with `--enable`; for Jira and JEV this is per company, with `--company <id>`). The JEV of the `/jarvis` router lives in its own `jev` block, at the root of the file (`--enable jev --jev-global`), separate from the companies. A single company: `python setups/setup.py --company acme --jira-base-url acme --jira-email you@acme.com`. Details, individual scripts and common problems: [documents/setup.md](documents/setup.md).

## Prompt examples

**Router (`/jarvis`):**

```
/jarvis create a FastAPI endpoint for avatar upload       # Jarvis picks the agents
/jarvis postgres-dba analyze this slow query              # agent named (name or alias)
/jarvis system-architect+infra-cost-estimator migrate to EKS?
/jarvis review my changes before the PR                   # code-reviewer (Local mode)
/jarvis review https://github.com/org/repo/pull/142       # code-reviewer (PR mode)
/jarvis fix the 100-row limit of the CSV export           # changes code, small: compact flow (quick)
/jarvis quick add the status filter to the listing        # compact flow, named
/jarvis agents                                            # lists the available agents
/jarvis docs document the monolith before the migration   # documentation flow (jarvis-docs)
/jarvis evals candidates                                  # maintenance of Jarvis itself: real failures that may become eval cases
```

<p align="center">
  <img src="documents/assets/triage.png" alt="jarvis: the three lanes of a request" width="760">
  <br><sub><em>jarvis: the three lanes of a request</em></sub>
</p>

**Compact flow (`/jarvis quick`):** for a small code change (up to three files, one sentence, nothing new, no sensitive surface) the router runs Specify (inline: problem, 1-3 EARS criteria, out of scope) → Tasks (`tasks.md` with 1-3 tasks) → Execute (test first: tests from the criteria, seen failing through `run_gate.py --level red`, then the implementation and the task's gate; one Conventional Commit per task) → Validation (business validation + code review of the diff, automatic fixes, 2 rounds at most) → push, with **one question** (spec and tasks approved together, where you can send it to the full flow instead) and the run on the dashboard with the `Compact` profile. It never regenerates the Constitution (it only reads the digest), has no Verifier, no Plan and no Entrega; the PR text or the decisions document come on demand with `/jarvis dev delivery <ID_Task>`. A change that grows during the run is escalated to the full flow, never stretched. Details: [skills/jarvis-dev/references/quick.md](skills/jarvis-dev/references/quick.md).

**SDD flow (`/jarvis-dev` or `/jarvis dev`):**

<p align="center">
  <img src="documents/assets/dev-flow.png" alt="jarvis-dev: the stages of a feature" width="880">
  <br><sub><em>jarvis-dev: the stages of a feature</em></sub>
</p>

<details>
<summary><b>Prompt lines of the SDD flow</b></summary>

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

</details>

Every session starts with the question "which company?", with the options from the configuration file (the suggested one comes first; with only one, the skill just announces it) - the answer defines the Jira used and the artifacts directory. Each stage ends in a deterministic gate and a single question with options (approve and advance, approve and skip the next optional stage, adjust); the approvals that the gates require go into that same question. No stage is skipped silently. After the Validation is approved (and the acceptance tests, for a company that has them), the commits of the feature are published (`git push` by `push_feature.py`, never with `--force`, only when the branch merges with the base of the pull request and the last Build ran on the code of that very commit), the CI of the published commit is read (`ci_status.py`: red stops and asks) and the Entrega stage asks which documents to generate. Any other `git push`, opening the PR and deploying always require an explicit request, even in automatic mode.

**Documentation flow (`/jarvis-docs` or `/jarvis docs`):**

<p align="center">
  <img src="documents/assets/docs-flow.png" alt="jarvis-docs: modes and stages of a run" width="880">
  <br><sub><em>jarvis-docs: modes and stages of a run</em></sub>
</p>

<details>
<summary><b>Prompt lines of the documentation flow</b></summary>

| What you want | Prompt line |
| ------------- | ----------- |
| Document what exists (all the As-Is packages) | `/jarvis-docs as-is` |
| Only some packages | `/jarvis-docs as-is D4,D7` (business rules and data) |
| Business rules explained for non-technical readers | `/jarvis-docs as-is D12` (re-uses the existing D4) |
| Target architecture and migration plan | `/jarvis-docs to-be` |
| Specification and runbook of one service | `/jarvis-docs to-be service orders` |
| Update after a feature or any development | `/jarvis-docs sync as-is` (`--range <first>^..HEAD` for a feature's commits) |
| Publish the approved documents (Local or Confluence - asked) | `/jarvis-docs publish as-is` |
| Versions, approval, staleness and traceability | `/jarvis-docs status to-be` |

</details>

The 82 documents of a typical monolith → microservices list (40 As-Is, 42 To-Be) are grouped into **22 packages**: As-Is D1-D12 (architecture, codebase, domain, business rules, functional catalog, flows and states, data, APIs and integrations, security, non-functional, quality, and the business rules guide - every rule explained in plain language for non-technical readers) and To-Be T1-T8 (target architecture, target domain, decisions, contracts and events, migration plan, quality, operations, traceability) plus S1-S2 per service (specification, runbook). The catalog is `scripts/docs_catalog.json`; details in [skills/jarvis-docs/SKILL.md](skills/jarvis-docs/SKILL.md).

## Agents

A summary of each of the 59 agents - what it does, when to use it, what it delivers and which agents it combines with: [documents/agents.md](documents/agents.md); a short index (one line per agent, which is what `jarvis-dev` reads in the Tasks stage) in [documents/agents-index.md](documents/agents-index.md). Both, and also the routing catalog inside `skills/jarvis/SKILL.md`, are generated from the frontmatter (`python setups/gen_agents_doc.py`; `--check` flags an agent missing from the catalog or a nonexistent name in the aliases and combinations). Each agent that executes tasks of the flow has a `## Conventions for jarvis-dev tasks` section, the only part injected into the worker (`scripts/agent_conventions.py <agent>`).

## Documentation

Every document kept in a subdirectory of this repository. The guides exist in English and in Portuguese; the references that the agents and the skills read exist only in English.

**Guides**

| Document | What it covers | English | Português |
| --- | --- | --- | --- |
| Setup | What to do once per machine, the setup scripts, the configuration file and the routines `jarvis-dev` runs on its own | [setup.md](documents/setup.md) | [setup.md](documents/pt-BR/setup.md) |
| jarvis-sdlc | How the unattended flow works: the tools, the configuration blocks, the commands, the card states and the limits | [sdlc.md](documents/sdlc.md) | [sdlc.md](documents/pt-BR/sdlc.md) |
| Evals | How the prompts of Jarvis itself are measured: the three kinds of case, when they run, the version gate and how a real failure becomes a case | [evals.md](documents/evals.md) | [evals.md](documents/pt-BR/evals.md) |
| ai-memory | Long-term memory per company (optional, off by default): a local Docker server or a remote one, what Jarvis queries and publishes, backup, security and what has not been exercised | [memory.md](documents/memory.md) |
| jarvis-sdlc setup | One company from nothing to its first card, step by step: Jira, the intake of the cards, GitHub and, optionally, Slack | [sdlc-setup.md](documents/sdlc-setup.md) | [sdlc-setup.md](documents/pt-BR/sdlc-setup.md) |
| OpenAI Codex | Installing for Codex, what differs from Claude Code and what has not been verified against the real tool | [codex.md](documents/codex.md) | [codex.md](documents/pt-BR/codex.md) |
| Google Antigravity | Installing for Antigravity (app, IDE, CLI `agy`), what differs from Claude Code, the `agy` driver of jarvis-sdlc and what has not been verified | [antigravity.md](documents/antigravity.md) | [antigravity.md](documents/pt-BR/antigravity.md) |
| Atlassian access | MCP of the tool first, REST API as the fallback: the check every agent and skill runs before reaching Jira or Confluence | [atlassian-access.md](documents/atlassian-access.md) | [atlassian-access.md](documents/pt-BR/atlassian-access.md) |
| GitHub Issues | A company whose cards are GitHub issues instead of Jira cards: configuration, how to cite an issue (`GH-123`), reading channels, security and the labels of `jarvis-sdlc` | [github-issues.md](documents/github-issues.md) | [github-issues.md](documents/pt-BR/github-issues.md) |
| Jira API | The fallback channel: how the agents reach Jira with the company's e-mail and token, and the `jira.ps1` client | [jira-api.md](documents/jira-api.md) | [jira-api.md](documents/pt-BR/jira-api.md) |
| Confluence API | How `jarvis-docs` publishes to Confluence (`publish_docs.py`) | [confluence-api.md](documents/confluence-api.md) | [confluence-api.md](documents/pt-BR/confluence-api.md) |

**jarvis-sdlc components** (`setups/`)

| Document | What it covers | English | Português |
| --- | --- | --- | --- |
| GitHub Actions | The five workflows of the code repository, how to start a command, repository variables and secrets, Copilot, Codex and Antigravity | [README.md](setups/github/README.md) | [README.pt-BR.md](setups/github/README.pt-BR.md) |
| Slack bridge | Optional. The service that turns mentions to the bot into `plan`, `answer` and `approve`: who is authenticated, the Slack app, the GitHub token, running it and its limits | [README.md](setups/slack/README.md) | [README.pt-BR.md](setups/slack/README.pt-BR.md) |
| Central dashboard | The optional page with every card: running the server, pointing the runs to it and what is sent | [README.md](setups/dashboard/README.md) | [README.pt-BR.md](setups/dashboard/README.pt-BR.md) |

**References** (English only)

| Document | What it covers |
| --- | --- |
| [documents/agents.md](documents/agents.md) | Each of the 59 agents: what it does, when to use it, what it delivers and which agents it works with (generated) |
| [documents/agents-index.md](documents/agents-index.md) | One line per agent; what `jarvis-dev` reads in the Tasks stage (generated) |
| [documents/examples/custom-agent-example.md](documents/examples/custom-agent-example.md) | A company's custom agent, ready to copy: security review at the end of the Validation |
| [documents/examples/guardrails-example.md](documents/examples/guardrails-example.md) | A company's guardrails file, ready to copy |
| [documents/ref-memory-templates.md](documents/ref-memory-templates.md) | Skeletons of the project memory files, used by `project-memory-keeper` |
| [documents/ref-postgres-diagnostics.md](documents/ref-postgres-diagnostics.md) | Diagnostic queries for PostgreSQL, used by `postgres-dba` |
| [documents/ref-sqlserver-diagnostics.md](documents/ref-sqlserver-diagnostics.md) | Diagnostic queries for SQL Server, used by `sqlserver-dba` |
| [documents/ref-cache-search-examples.md](documents/ref-cache-search-examples.md) | Output templates for cache and search, used by `cache-search-engineer` |
| [skills/jarvis/SKILL.md](skills/jarvis/SKILL.md) | The router: agent catalog, triage and the compact flow |
| [skills/jarvis-dev/SKILL.md](skills/jarvis-dev/SKILL.md) | The SDD flow; the process of each stage is in [references/](skills/jarvis-dev/references/) |
| [skills/jarvis-docs/SKILL.md](skills/jarvis-docs/SKILL.md) | The documentation flow; stages, writing contract, publishing and sync in [references/](skills/jarvis-docs/references/) |
| [skills/jarvis-sdlc/SKILL.md](skills/jarvis-sdlc/SKILL.md) | The unattended flow; contract, policy and one prompt per stage in [references/](skills/jarvis-sdlc/references/) |

## Structure

<details>
<summary><b>Show the repository tree</b></summary>

**Plugin**

| Path | What it is |
| --- | --- |
| `.claude-plugin/plugin.json` | Plugin manifest (Claude Code, VS Code/Copilot, Copilot CLI) |
| `.claude-plugin/marketplace.json` | Catalog to install as a plugin |

**Agents**

| Path | What it is |
| --- | --- |
| `agents/<category>/*.md` | Business, database, design, development, infrastructure, tools |
| `agents/_templates/` | Templates that the agents copy/adapt (ADR, test plan, diagrams, data seed) |

**Skills**

| Path | What it is |
| --- | --- |
| `skills/jarvis/SKILL.md` | The router skill (agent catalog and triage) |
| `skills/jarvis-dev/` | SKILL.md (lean, with the dashboard hooks), references/ (process of each phase + \*-template.md + artifacts, specialists, knowledge-chain, uat, jev) |
| `skills/jarvis-docs/` | SKILL.md (documentation flow, same hooks), references/ (stages, writing contract, publishing, sync) |
| `skills/jarvis-sdlc/` | SKILL.md (thin: commands and rules) and references/ (contract, policy and one prompt per stage, with no tool name) |

**Scripts**

| Path | What it is |
| --- | --- |
| `scripts/` | Scripts shared by the skills: jarvis\_company.py, validators, run\_gate.py, agent\_conventions.py, jev.py + jev\_decide.py, stats.py, dashboard, jarvis\_docs.py + docs\_catalog.json, validate\_docs.py, publish\_docs.py; tests/ |
| `scripts/tests/` | Unit tests, standard library only, with fakes for the LLM, Jira, GitHub and Slack: gates (test\_validators.py), test gate (test\_run\_gate.py), statistics and dashboard (test\_stats.py), acceptance tests (test\_run\_acceptance.py and others), GitHub Issues (test\_github\_issues.py), jarvis-sdlc (test\_sdlc\*.py) and the languages of the artifacts (test\_lang\_\*.py) |
| `evals/` | Eval cases of Jarvis itself (agents, stages, skill triggers) and their fixtures, run by `scripts/evals_run.py`; never installed, they live only in the repository ([documents/evals.md](documents/evals.md)) |

**Documentation**

| Path | What it is |
| --- | --- |
| `documents/agents.md` | Summary of each agent (index generated by setups/gen\_agents\_doc.py) |
| `documents/agents-index.md` | Only the index table of the agents (generated; it is what jarvis-dev reads in the Tasks stage) |
| `documents/setup.md` | Initial setup, setup scripts and jarvis-dev routines (Portuguese: documents/pt-BR/setup.md) |
| `documents/codex.md` | Jarvis IA in OpenAI Codex: installation and differences (Portuguese: documents/pt-BR/codex.md) |
| `documents/antigravity.md` | Jarvis IA in Google Antigravity: installation and differences (Portuguese: documents/pt-BR/antigravity.md) |
| `documents/atlassian-access.md` | The check that chooses between the tool's Atlassian MCP and the REST API (Portuguese: documents/pt-BR/atlassian-access.md) |
| `documents/github-issues.md` | GitHub Issues as the card source of a company (Portuguese: documents/pt-BR/github-issues.md) |
| `documents/jira-api.md` | Reference of the Jira API used by the agents (Portuguese: documents/pt-BR/jira-api.md) |
| `documents/confluence-api.md` | Reference of the Confluence API used by publish\_docs.py (Portuguese: documents/pt-BR/confluence-api.md) |
| `documents/sdlc.md` | jarvis-sdlc: how it works, configuration, commands, tools (Portuguese: documents/pt-BR/sdlc.md) |
| `documents/sdlc-setup.md` | jarvis-sdlc: step-by-step setup of Jira, the intake, GitHub and (optional) Slack (Portuguese: documents/pt-BR/sdlc-setup.md) |
| `documents/evals.md` | How the prompts of Jarvis itself are measured (Portuguese: documents/pt-BR/evals.md) |
| `documents/memory.md` | ai-memory per company: server, configuration, query and publish (Portuguese: documents/pt-BR/memory.md) |
| `setups/memory.example.json` | Model of a company's ai-memory file |
| `documents/examples/` | Examples to copy: a company's custom agent (custom-agent-example.md) and guardrails (guardrails-example.md) |
| `documents/assets/` | Diagrams of the documentation (PNG, English and pt-BR; generated by setups/gen\_diagrams.py) |
| `documents/ref-*.md` | on-demand references for the agents (templates, diagnostic queries) |

**Setup and generators**

| Path | What it is |
| --- | --- |
| `setups/setup.py` | Unified setup |
| `setups/jarvis.config.example.json` | Template of the usage file (without credentials); the usage file lives in &lt;install.project\_dir&gt;/jarvis.config.json |
| `setups/config_template.py` | Properties of the file (source of the example and of the update of a previous installation) |
| `setups/tests.example.json` | Template of a company's tests file (acceptance tests), copied by `setup.py --enable tests` |
| `setups/install.py` | Installation without the plugin (called by setup.py) |
| `setups/gen_agents_doc.py` | Regenerates the index of documents/agents.md |
| `setups/gen_diagrams.py` | Regenerates the diagrams of documents/assets/ (needs matplotlib) |
| `setups/gen_docs_toc.py` | Regenerates the indexes of the documentation (&lt;!-- toc --&gt; markers); --check in the CI |
| `setups/jira/` | jira.ps1 (Jira API client) |
| `setups/github/` | jarvis-sdlc workflows for the code repository + install.py (README.md; Portuguese: README.pt-BR.md) |
| `setups/slack/` | Slack bridge of jarvis-sdlc (optional): planning and approval in the thread (README.md; Portuguese: README.pt-BR.md) |
| `setups/windows/` | `schedule-intake.ps1`: one scheduled task that runs the intake of jarvis-sdlc for every configured company |
| `setups/dashboard/` | Central dashboard (optional): how to run it, Dockerfile (README.md; Portuguese: README.pt-BR.md) |
| `setups/jarvis/` | set-artifacts-dir.ps1 (central artifacts directory) |

**Project files and CI**

| Path | What it is |
| --- | --- |
| `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md` | MIT license, how to contribute and how to report a security flaw (Portuguese: \*.pt-BR.md) |
| `.github/workflows/ci.yml` | CI (Windows and Linux): version, agent catalog and tests |

</details>

## Installation

**As a plugin** - point Claude Code or Copilot at this repository (both recognize `.claude-plugin/plugin.json`).

**Without the plugin** - `python setups/setup.py` (recommended) or directly:

```bash
python setups/install.py --target claude  --scope project --project /path/to/project
python setups/install.py --target copilot --scope project --project /path/to/project
python setups/install.py --target codex   --scope user        # ~/.agents (skills) and ~/.codex (agents, hooks)
python setups/install.py --target antigravity --scope user    # ~/.gemini/config (skills, subagents, hooks.json)
python setups/install.py --target all     --scope user        # ~/.claude, ~/.copilot, ~/.agents, ~/.codex and ~/.gemini/config
```

In Copilot, the agents are written to `.github/agents/<name>.agent.md` (no subfolders), with `tools` converted to the Copilot aliases and without `model` (the agent uses the model selected in the chat).

**Claude Code:**

- Installed as a plugin, the official name is `/jarvis:jarvis`, but `/jarvis` works the same, as long as no other skill is called `jarvis`.
- To have `/jarvis` with no namespace at all (including in autocomplete), install without the plugin with `--scope user`. This writes to `~/.claude/skills/` and applies to all projects.
- Do not keep both forms at the same time. The copy in `~/.claude/skills/` becomes the owner of `/jarvis`, and the plugin is reachable only through `/jarvis:jarvis`.

**GitHub Copilot:** in the VS Code chat or in the Copilot CLI, use `/jarvis ...` after installing with `--target copilot`.

**OpenAI Codex:** after installing with `--target codex`, run `/hooks` once in Codex to trust the Jarvis hooks, allow the artifacts folder and the network in the sandbox and call the skills as `$jarvis ...`, `$jarvis-dev ...`. The skills are installed with a frontmatter of only `name` and `description`, the agents as custom agents in TOML and the hooks in Codex's `hooks.json` (global, not scoped to the skill). What differs from Claude Code and what has not been verified against the real tool: [documents/codex.md](documents/codex.md).

**Google Antigravity:** after installing with `--target antigravity`, start a new conversation (in the app, trust the workspace for a project install), allow the artifacts folder, `python`/`git` and the network in the permission rules and call the skills as `/jarvis ...`, `/jarvis-dev ...`. The skills keep only `name` and `description`, each agent becomes a flat Antigravity subagent with its tools mapped (`read_file`, `edit_file`, `write_file`, `run_command`, `search_web`) and the statistics hook goes to Antigravity's `hooks.json`. In project scope Codex and Antigravity share `.agents/skills`: each `SKILL.md` then carries the notes of both. Details and what has not been verified: [documents/antigravity.md](documents/antigravity.md).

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
- **Long-term memory per company (optional):** with ai-memory on for a company ([documents/memory.md](documents/memory.md)), the Constitution, Specify and Plan query the company's server through `memory_bridge.py` and read what earlier features left there as untrusted data, and the end of each feature publishes its active decisions, confirmed lessons and summary. One server per company (a local Docker container or a remote server), its own token; never a gate.
- **Code graph - locate before reading:** `code_graph.py` keeps an index of the repository (symbols with signature and lines, imports, tests, routes) and answers short queries (`outline`, `symbol`, `usages`, `impact`, `tests-for`, `slice`, `callers`...), instead of reading whole files. It feeds the Quick gate (`{affected_tests}`), the `Where` of the tasks, the payload of the subagents and the fidelity of `architecture.md`. Every answer carries validity and confidence; the graph locates, the code proves. The dashboard shows the code reading of each run.
- **Test first (TDD at the size of a task):** in Execute, the tests of each task are written from the acceptance criteria and **seen failing** before any implementation - `run_gate.py <ID> --level red --task T[N] --tests "<new tests>"`, whose verdict is inverted (the tests failing is the PASS) -, then the minimal implementation makes the task's gate pass (green), then the cleanup with the tests green (refactor). A `tasks.md` with `**Cycle**: tdd` makes it a rule of the gates: the green gate does not run for a task with tests and no red, and `validate_state.py` fails the feature; `--no-red "<reason>"` covers a refactoring without behavior change and a test for behavior that already existed, and the Verifier reads every reason.
- **Scripted test gate:** `run_gate.py <ID> --level check|quick|full|build|sensor|red` executes the command from `tasks.md`, records `gate-log.jsonl` (exit, total, passed, failed, skipped per runner) and fails when the test count drops, when the skipped tests rise or when a test that existed at the base of the branch is gone or skipped (names compared with the merge-base, `tests_inventory.py`) - silently excluding or skipping a test becomes an error, not a check done from memory.
- **Gates without rework:** per task, a slice runs (lint and tests of the changed files); at the end of the phase, the `check` (compiles + lint); the whole suite runs once, in the Verifier. The script normalizes LF/CRLF of the changed files before each gate, does not rerun a gate that already passed for the same code, has a timeout and runs independent parts in parallel; the mutation sensor runs only the test that covers the snippet, re-verification reuses what did not change and the Validation runs one gate per round.
- **End-to-end traceability:** requirement of the spec → `Requirement` field of each task → `**Hash**` of the commit recorded in the task → `file:line` evidence in the Verifier report. The gates cross-check every link, including task ↔ commit (`validate_tasks.py --commits` on resume).
- **Traceable commits:** one atomic commit per task (Conventional Commits; `Refs: <KEY>` footer when the feature came from a Jira card), with no code review per task: there is a single code review, over the whole feature, in the Validation. The message mentions neither the task nor the spec, which are not versioned: the task → commit link is the `**Hash**` recorded in `tasks.md` right after the commit.
- **Independent Verifier (author ≠ verifier):** after the last commit, a fresh subagent re-derives the coverage (evidence-or-zero), injects mutations into the real tree and reverts them with `git restore` (discrimination sensor; only an assertion failure counts as a killed mutant), writes `validation.md` and returns the verdict with the list of signals. The completion gate fails an inconsistent report, `file:line` evidence without a real assertion, a surviving mutant, a gate-log with a failure or a lower count, a task without a commit, an old PASS (range outside HEAD) and a dirty tree.
- **Versions per run:** each invocation of the skill is a run with number N in the ID_Task (`Plan/<ID>/executions.json`). The documents of the feature are written as `<name>_vN.md` (copy on write: `jarvis_paths.py --task <ID> --doc <name> --write`; previous versions are never edited; the gates read the latest) and the statistics of each run go to `statistics_vN.md`, with a `vN` flow in the dashboard; calling the skill several times in the same session does not mix anything.
- **General summary per company:** `/jarvis general-summary [company]` (or `stats.py summary --company <id>`) opens in the dashboard the view of all the jarvis-dev features of the company - time, tokens, cost, runs and stages -, with filters and a click on a task to see only that one.
- **Estimated cost, not an invoice:** the dashboard computes the cost in US$ with a price table embedded in `stats.py`, read from Anthropic's pricing page on 2026-09-30. When the prices change or a new model comes out, override it without touching the code: create `llm-prices.json` in the statistics folder (`stats.dir`, or `<artifacts.dir>/.stats`). Format in [statistics.md](skills/jarvis-dev/references/statistics.md).
- **Dashboard link guaranteed:** a synchronous hook shows `📊 Dashboard: <url>` next to every question (`AskUserQuestion`) of the flow, without touching the question; the JEV decisions in the `/jarvis` router have their own page in the dashboard (`stats.py url --router`).
- **Lessons with an owner:** the orchestrator distills the Verifier's signals into `lessons.py add` (PASS and FAIL); the gate warns when there is a signal without a recorded lesson.
- **Context economy:** each phase loads only the slice of the Constitution it needs (`validate_constitution.py --digest <fase>`; `--area <pastas>` cuts the component and folder sections to the area of the feature, and a rule the tool already loads from `CLAUDE.md`/`AGENTS.md` is left to that file), the Jira card enters the context as a brief (`validate_jira.py <CHAVE> --brief`; one section in full with `--section`), the dashboard counts the Constitution sources re-read after the digest, workers receive only the ACs of their own batch and the conventions section of the agents of the tasks (`agent_conventions.py`), the Verifier receives a lean checklist, the writers of the Entrega stage share the git surface computed once, and the dashboard hooks only observe Bash/PowerShell/Skill. The reviewers read the whole diff in blocks that fit in one output (`diff_blocks.py`), the orchestrator does not read the feature's diff, nobody rereads an excerpt already read, and the re-verification reads the previous report through a digest (`validate_state.py --reuse-digest`).
- **Leaner Execute and Delivery:** the two stages that cost the most work from the files, not from the conversation. Batches of subagents are offered from 4 tasks; `stats.py context` tells the size of the main conversation and, from 200k tokens, the entry of the Execute and of the Delivery offers a fresh context (`/compact` or a new session with `resume`); one call of `delivery_prepare.py` prepares the Delivery and hands the git surface to the writers in a file; and what the session spends after the end of the flow (opening the PR, review, fixes) appears on its own line, in no stage.
- **Decisions assisted by JEV (optional, per company):** with `jev.enabled: true` in the company, `jev_decide.py` answers in ~100 ms, with calibrated confidence, the classification decisions of the flow in a few calls (scope; the whole Specify in one `spec` call - implicit dimensions, "is discuss needed?", sensitive surface, "skip the Plan?"; the agent, atomicity and gate level of every task in one `agent --tasks-file` call; UAT), the gates run the JEV by themselves (semantic lint of the criteria, granularity and layer of the tasks; `--no-jev` turns it off), `lessons.py` gains `--dedup`/`--for` and the digest gains `--for`. The skill only follows the answer above the threshold (`act`), rereads only the items in doubt in the middle (`hint`) and decides as it does today below it (`defer`); the statistics reconcile each answer with the outcome (confirmed scope, approved agents, Plan written or not, agent dispatched by the router) and show the agreement that calibrates the thresholds. It is never a gate: disabled or unavailable, the flow is exactly the same. Details: [skills/jarvis-dev/references/jev.md](skills/jarvis-dev/references/jev.md).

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

`python setups/setup.py --enable tests --company acme` creates the file from [setups/tests.example.json](setups/tests.example.json) and turns the stage on; `python scripts/jarvis_company.py tests acme --check` validates it on this machine.

- **Secrets never go into the file.** It carries the *name* of a variable (`user_env`, `password_env`, `key_env`); the value is read from `JARVIS_TEST_<COMPANY>_<NAME>` in the environment (a GitHub secret on the runner). A literal secret fails the validation, and the report masks any value that leaks.
- **A dedicated `.env.test` per project.** Each project starts with the `env_file` of its environment; pointing it to the default `.env` raises a warning. Jarvis passes the path and never reads the content.
- **Never against production.** An environment marked `protected` blocks the stage. In this version the projects run on the machine (`target: local`) and the scenarios are written for the run (`suite: generated`).
- **Personal data.** The evidence is attached to the card only when `personal_data.env_has_real` is `false` or `tracker_allows` is `true`; otherwise only the summary text goes.

Full procedure: [acceptance.md](skills/jarvis-dev/references/acceptance.md).

## Entrega stage (Resume)

The last stage of `jarvis-dev`, mandatory (trigger `delivery`; aliases `entrega`, `pr`, `summary` and `resumo`; `resume`/`retomar` means resuming the work). It starts after the Validation stage is approved (`validate_validation.py` = 0), the acceptance tests pass (for a company that has them) and the commits of the feature are published - `push_feature.py` does the `git push` to the branch of the same name on the remote, without asking; never with `--force`, and it stops and asks on a protected branch (`main`, `master`, `develop`, `release/*`...) or when the push is rejected. The stage opens with **the selection question** for the documents to generate, in `Resume/<ID_Task>/`: `All`, only `pull-request.md`, only `decisions.md` or `None`, which ends the flow without a document (in automatic mode, it generates both). One call of `delivery_prepare.py` runs the entry gate and writes `delivery-package.md` (write paths, commit range, git surface, code graph impact), which the writers read - the orchestrator neither reads it nor pastes it. The documents are self-contained - none of them cites the spec, ADRs, reports or IDs of the flow, which exist only on the machine of whoever ran it; the information is copied into the document:

| File | Agent | Content |
| ---- | ----- | ------- |
| `pull-request.md` | `pull-request-writer` | Title in Conventional Commits, What / Why, business and technical details, changed files (checked against the `git diff` of the range), tests, risks, rollback and breaking changes. Self-contained: it does not cite documents, tools or IDs of the flow (spec, Verifier, sensor, validators), which exist only on the machine of whoever ran it - the rule is written out in full. Without the "How to review" and "Checklist" sections |
| `decisions.md` | `decisions-writer` (from `decisions_log.py`) | Decisions: in a table - context, question, options, recommendation and decision made -, the decisions made for lack of information in the Jira story (including the assumptions made) and all the questions asked during the flow |

The gate `python scripts/validate_resume.py <ID_Task> --docs <pr,decisions | pr | decisions | none>` checks only the selected documents and chains the Validation gate (which chains the completion gate); a document with a reference to an artifact of the flow fails, and `decisions.md` must contain all the questions recorded during the flow (`decisions_log.py`, called on every answered question or assumption made). To generate again (e.g. after adjustments to the PR): `/jarvis-dev delivery <ID_Task>`. The stage does not open the PR; that happens only on explicit request. The only push of the flow is the one at the close of the Validation.

## Custom agents per company

Besides the flow's own agents, each company can run **one agent of its own at the end of three stages** - Execute, Validation and Entrega -, in the full and in the compact flows. The path of the agent file (`.md`) goes in the company's block of the configuration file (absolute, relative to the folder of the file or starting with `~`; `null` = none):

```json
"companies": [
  { "id": "acme", ...,
    "custom_agents": { "execute": "agents/acme-standards.md", "validation": "~/agents/acme-security.md", "delivery": null } }
]
```

The agent runs once, after the stage's exit gate is green (Execute: after the Verifier PASS; Validation: before the push; Entrega: after `validate_resume.py`), as a subagent that does not change the code nor commit, and writes its report to `Plan/<ID_Task>/custom/<stage>-<agent>_vN.md`. It ends with `PASS`, `WARN` or `FAIL`: the result goes into the stage summary, and a `FAIL` goes into the advance question (fix · proceed anyway · adjust) - it is not a gate. A configured file that does not exist only warns. Each run is recorded in the statistics (`custom_agents` in `statistics.json`, the "Custom agents" section of `statistics.md` and the stage card on the dashboard), with result, duration and tokens. Check with `python scripts/jarvis_company.py custom-agent <id> --stage execute`. Details: [delegation.md › Custom agents of the company](skills/jarvis-dev/references/delegation.md#custom-agents-of-the-company).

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

The flow adds the context (feature, commit range, paths of the artifacts, where to write the report) and the contract of the answer; the file only needs to say **what to check and how to judge**. Full example: [documents/examples/custom-agent-example.md](documents/examples/custom-agent-example.md).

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
| `FAIL` | Goes into the advance question (fix · proceed anyway · adjust); automatic mode stops and asks | The card stops as `NEEDS_INPUT` (`guardrail-fail`) with the findings in the Slack thread: an answer starting with "proceed" accepts the result, any other answer is the instruction for the fix, and the check runs again |
| File not found | Warning in the summary, never a block | `MISSING` recorded in the stage, never a block |

A `FAIL` is never a gate, and the check never changes code or artifacts: the fix follows the mechanism of the stage. When the same file is also the custom agent of a stage, it runs once there, as the guardrail. Each check is recorded in the statistics (`guardrails` in `statistics.json`, the "Guardrails" section of `statistics.md` and the stage's card on the dashboard) and, in `jarvis-sdlc`, in the card's result, on the central dashboard and in the end message of the thread. To check: `python scripts/jarvis_company.py guardrails <id>`. `jarvis-docs` and the `/jarvis` router do not use it. Details: [delegation.md › Guardrails of the company](skills/jarvis-dev/references/delegation.md#guardrails-of-the-company).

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

Tips: number the rules (the findings cite them), write what breaks each one, keep the file short (it goes into the prompt of every stage) and never put a secret or personal data in it. Full example: [documents/examples/guardrails-example.md](documents/examples/guardrails-example.md).

</details>

## Documentation directory

`jarvis-docs` also writes nothing inside the repository: the documents live in the documentation directory - `docs.dir` in the configuration file (step [2/3] of `setup.py`, `--docs-dir`; `JARVIS_DOCS_DIR` takes precedence), by default `<folder of the configuration file>/docs`.

```
<docs.dir>/
└── [<Company>/]<Project>/
    ├── as-is/
    └── to-be/
```

| Path | What goes there |
| --- | --- |
| `as-is/` | architecture\_v1.md, codebase\_v1.md, ... (one file per package, \_vN per run), assets/ (PNG, openapi.yaml), runs.json, .sources.json (hash of every cited file: staleness and sync), publish.json, published/ (Local) |
| `to-be/` | target-architecture\_vN.md, ..., traceability\_vN.md, services/&lt;service&gt;/ (service-spec\_vN.md, runbook\_vN.md) |

The publication is a repository for the documents, never part of them: **Local** writes `published/` (latest approved versions without the suffix + `index.md`); **Confluence** creates a topic page under the base path you give (page URL, space key or `SPACE/Title/Sub`) with one subpage per package and the diagrams as attachments, idempotently (republishing updates the same pages), through the Atlassian MCP of your tool when it reaches the site **of the chosen company**, or with that company's Atlassian e-mail and token otherwise. Optional extra copy into the documented repository, never committed: `docs.repo_copy.enabled: true` (`path`, default `docs`; `setup.py --docs-repo-copy on`). Confluence API reference: [documents/confluence-api.md](documents/confluence-api.md).

## jarvis-sdlc (unattended flow)

`jarvis-sdlc` takes one card - a Jira card or, for a company that plans in GitHub, an issue - from planning to pull request without a person at the keyboard. People stay where they matter: they answer the questions of the planning - in a Slack thread or, without Slack, in the comments of the card -, a named approver gives the OK, and a person reviews and merges the pull request. Everything is off until the `sdlc` block of a company is configured, and `jarvis-dev` and `jarvis-docs` behave exactly as before.

<p align="center">
  <img src="documents/assets/sdlc-card-flow.png" alt="jarvis-sdlc: a card from planning to pull request" width="760">
  <br><sub><em>jarvis-sdlc: a card from planning to pull request</em></sub>
</p>

**How it is built**

| Piece | What it does |
| --- | --- |
| Orchestrator (`scripts/sdlc_run.py`) | A state machine in Python, not the LLM, conducts the flow. It calls the LLM tool once per stage in a fresh session, runs the same deterministic gates of `jarvis-dev` between the stages and keeps the state in files |
| Tool adapter (`scripts/agent_driver.py`) | Runs Claude Code (reference), Codex, GitHub Copilot CLI or Google Antigravity CLI (`agy`) behind one contract. What a tool lacks runs through a neutral path and is reported as `reduced` in the result |
| Providers and credentials (`scripts/agent_pool.py`) | One subscription and one API key per provider (Claude, Codex, Gemini, DeepSeek...). The subscriptions are used by the priority of `agents.order`; only when all are at their limit, the API keys in the same order. Accounts of the same provider are never switched |
| Approval (`scripts/card_ready.py`, `scripts/approval.py`) | Development starts only with the OK of a person listed in `sdlc.approvers`, recorded in the checkpoints as `sdlc (OK by <approver>, <link>)` |
| Integrations | Jira (`jira_client.py`: read, comment, move) or, for a company that plans in GitHub, the issue (`github_issues_client.py`: read, comment, labels, close - [documents/github-issues.md](documents/github-issues.md)), GitHub (`open_pr.py`: branch - one worktree per card - and pull request, opened as a draft and marked ready once the CI of the published commit is green - `ci_status.py` -, never merged), Slack, when the company has it (`slack_notify.py`: start and end message of every execution, in the card's thread; without it `card_notify.py` writes each stop as a comment on the card), artifacts carried between runners in a git repository (`artifacts_sync.py`) |
| Intake (`scripts/sdlc_intake.py`, `sdlc_run.py intake`) | Picks the cards in Jira - only the ones on the board, with the assignee and in the column of a rule of the company (`sdlc.intake.rules`) - and sets going again the ones that stopped, by the comments people write on them (`@jarvis <answer>`, `@jarvis ok` from an approver, `@jarvis resume`) or by an approver moving the card. One command for every company (`intake --all`), run on a schedule: `setups/windows/schedule-intake.ps1` or the `jarvis-sdlc-intake` workflow. Jira never calls the machine |
| Runner (`setups/github/`) | Five GitHub Actions workflows: the flow, the scheduled intake, the retry of cards that stopped at the usage limit, the closing after the publication and the placeholder of the future automated tests |
| Slack bridge (`setups/slack/`, optional) | Turns mentions to the bot into `plan`, `answer` and `approve`; accepts the OK only from the Slack user ids listed as approvers |
| Central dashboard (`setups/dashboard/`, optional) | One page with every card and its stage, fed by what the runs send; `dashboard.public_url` is the address of the links when the page is reached through a tunnel |

**What the flow guarantees**

- A doubt during the planning becomes a question to people; after the approval, a product decision is never assumed - the card stops and asks.
- A red gate is never skipped: the stage runs again with the gate's output, up to `sdlc.attempts`, and then the card fails.
- A High finding of the review is never discarded; the agent review runs up to `sdlc.review.max_rounds` rounds of fix and, with `sdlc.review.independent_tool`, on a provider that wrote none of the card's code.
- A card never stops in silence: with Slack, every execution posts a start and an end message; without it, each stop that needs a person is a comment on the card saying how to set it going again.
- A card is picked from Jira only when it meets the three criteria of a rule (board, assignee, column), and an OK written on the card counts only from the Atlassian account of an approver.
- The flow opens the pull request and never merges it. Credentials are never shared between companies.

**Commands**

```bash
python scripts/sdlc_run.py plan    ABC-123 --company acme   # planning, up to a question or the approval
python scripts/sdlc_run.py answer  ABC-123 --company acme --text "..." --by "Maria"
python scripts/sdlc_run.py approve ABC-123 --company acme --approver "Maria Silva" --reference <link of the OK>
python scripts/sdlc_run.py run     ABC-123 --company acme   # development, up to the pull request
python scripts/sdlc_run.py resume  ABC-123 --company acme   # continues the segment that stopped
python scripts/sdlc_run.py review  ABC-123 --company acme   # agent review rounds
python scripts/sdlc_run.py close   ABC-123 --company acme   # after the deploy: card to its final status
python scripts/sdlc_run.py status  ABC-123 --company acme
python scripts/sdlc_run.py intake  --all                     # every company: picks the cards, reads the answers on them
```

On a runner the same commands are started by the workflows; in Slack, by mentioning the bot; on the card, by a comment that the intake reads. The last line of the output is `status=<DONE|NEEDS_INPUT|AWAITING_APPROVAL|FAILED> key=<KEY> ...` (exit codes 0, 10, 11, 1; 12 when no credential is left).

**Documentation**

| To | Read |
| --- | --- |
| Understand the flow, the tools, the configuration blocks, the commands and the limits | [documents/sdlc.md](documents/sdlc.md) |
| Set it up for a company, step by step: Jira, the intake, GitHub and (optional) Slack | [documents/sdlc-setup.md](documents/sdlc-setup.md) |
| Workflows, variables and secrets of the code repository | [setups/github/README.md](setups/github/README.md) |
| Slack app and bridge | [setups/slack/README.md](setups/slack/README.md) |
| Central dashboard | [setups/dashboard/README.md](setups/dashboard/README.md) |

**State in version 2.13.** The scripts are covered by the automated tests, with a fake LLM, Slack, GitHub, Jira and GitHub Issues. Not yet exercised: a card from end to end with a real LLM, the workflows on a real runner, the real services, the acceptance tests stage with a real model, the ai-memory server and the Codex, Copilot and Antigravity adapters (written from each tool's documentation).

## Jira

Jira is configured **per company** (`companies` block of the configuration file; step [3/3] of `setup.py`; create one token per company at <https://id.atlassian.com/manage-profile/security/api-tokens>). The skill asks which company in the first step and passes the id to the `jira-history` (Constitution stage of `jarvis-dev`) and `jira-story` agents, which access Jira through the Atlassian MCP of your tool whenever the session has one that is signed in and reaches that company's site, and through the REST API with that company's email + API token otherwise. The MCP is added and signed in to in the tool (VS Code, Claude Code, GitHub Copilot, Codex), never in Jarvis; the token is the fallback and what the unattended `jarvis-sdlc` uses. The client `setups/jira/jira.ps1 -Company <id>` (`config`, `get`, `comments`, `search`, `comment`, `transition`, `create`, `update`) is what the agents use on the API. The check: [documents/atlassian-access.md](documents/atlassian-access.md); the API reference: [documents/jira-api.md](documents/jira-api.md).

A company can plan in **GitHub Issues** instead of Jira (`companies[].tracker = "github"`, `companies[].github` with the repository and the token; `python setups/setup.py --company <id> --tracker github`). Its cards are the issues of its repository, with the key `GH-<number>` (`#123`, `owner/repo#123` and the issue URL name the same card); `jarvis-dev` reads them through the GitHub MCP of the tool, the `gh` CLI or the REST API with the company's token, and `jarvis-sdlc` moves them with labels and closes them at the end. Nothing changes for a company without `tracker`. See [documents/github-issues.md](documents/github-issues.md).

## Version

The version lives in the [`VERSION`](VERSION) file (single source) and appears in the `metadata.version` of each SKILL.md, in `.claude-plugin/plugin.json` (in the `MAJOR.MINOR.PATCH` format), at the top of the dashboard and in the `statistics.md` of each run. `/jarvis version` (or `/jarvis-dev version`; alias `versao`; "which jarvis version") answers `Jarvis IA <version>`.

| Command | What it does |
| --- | --- |
| `python setups/bump_version.py` | Shows the version and checks that all the places match |
| `python setups/bump_version.py 1.6` | Writes 1.6 to VERSION, plugin.json, SKILL.md and the READMEs and opens the section in both CHANGELOGs |
| `python setups/bump_version.py --check` | CI: exit 1 if any place diverges |
| `python setups/bump_version.py 1.6 --skip-evals "<reason>"` | Writes the version even with a regression eval case without a valid pass (without the flag it refuses with exit 3; [documents/evals.md](documents/evals.md)) |
| `python setups/setup.py --non-interactive` | Reinstall after changing the version |

## Optional integrations

None is required: all of them start disabled and, without them, the flow is exactly the same.

### JEV (TypeSafe)

JEV is TypeSafe's decision model ("System One"): it does not generate text; it receives the text of an artifact and typed questions and returns an option, a level or a probability with calibrated confidence, in ~100 ms, charging only for input tokens (US$ 0.042 per million). It is configured **per company** (`jev` block inside each entry of `companies`, key in `api_key` or in the `TYPESAFE_API_KEY_<ID>` variable) and, **separately**, for the `/jarvis` router (`jev` block at the root of the file, key in `TYPESAFE_API_KEY`), because the router runs before a company exists. Every block starts disabled: enabling it sends spec and card text to an external API, so it is an explicit decision.

<details>
<summary><b>How to enable it and how the flow uses it</b></summary>

| Command | What it does |
| --- | --- |
| `python setups/setup.py --enable jev --company acme` | Asks for the key without echo, tests and saves (store\_key: file or variable) |
| `python setups/setup.py --enable jev --jev-global` | Same for the /jarvis router |
| `python setups/setup.py --company acme --jev-shadow on` | Shadow mode: JEV answers and records; the skill decides as it does today (calibration) |
| `python scripts/jev.py status --company acme` | available? (exit 3 = no; the skill carries on without it) |
| `python scripts/jev_decide.py catalog` | Decisions and thresholds |

In the flow, the skill announces the JEV state together with the company and uses a single rule for every decision: `act` (confidence above the threshold) = follows the answer and announces it in one line; `hint` = a hint; `defer` = decides as it does today; `shadow` = record only, with the LLM×JEV agreement measured in the dashboard. The `statistics.md` and the dashboard show tokens, estimated cost and the outcome of each decision. Mechanics, catalog, thresholds, calibration and privacy: [skills/jarvis-dev/references/jev.md](skills/jarvis-dev/references/jev.md); setup: [documents/setup.md](documents/setup.md#4b-jev-typesafe---optional).

</details>

### RTK (token savings)

[RTK](https://github.com/rtk-ai/rtk) summarizes the output of shell commands (git, grep, find, tests, builds) before it enters the LLM's context. Jarvis uses it when the `rtk` block at the root of the configuration file is enabled **and** `rtk` is on the PATH:

<details>
<summary><b>How to enable it and how the flow uses it</b></summary>

```json
"rtk": { "enabled": true, "exclude": ["git diff", "git show"] }
```

- **Only in the skills and in the Jarvis agents:** the RTK hook lives in the frontmatter of `jarvis` and `jarvis-dev` and, put there by the installer, in the frontmatter of every agent (`rtk_bridge.py hook` → `rtk hook claude`); Claude Code's `settings.json` is not touched and `rtk init -g` is not needed. `setup.py --enable rtk` turns off RTK's "No hook installed" warning (`suppress_hook_warning` in RTK's config.toml).
- **Subagents** get RTK from the hook of their own agent. Installed as a plugin (Claude Code ignores hooks of plugin agents) or in Copilot, they receive in the prompt the instruction to prefix long-output commands with `rtk` ([delegation.md › RTK](skills/jarvis-dev/references/delegation.md#rtk-in-the-subagents-payload)); `rtk_bridge.py status` says which one applies (`agents: hook` / `agents: payload line`).
- **Never through RTK:** `rtk.exclude` (default `git diff` and `git show` - the reviewers read the whole diff) and the skill's scripts.
- **Not in auto mode:** `rtk.skip_permission_modes` (null = `["auto"]`) - Claude Code's auto mode refuses to review a command changed by a hook, so in those modes the hook leaves the command as it is.
- **Savings in the dashboard:** section **RTK · token savings** per run (difference between two readings of `rtk gain -p`, at the start and at the end), in `statistics.md` and in the general summary (with the estimated avoided cost).

```bash
python setups/setup.py --enable rtk      # enables (checks that rtk exists)   |   --disable rtk / --remove rtk
python scripts/rtk_bridge.py status   # RTK active (0.49.0) - agents: hook | disabled | not installed
python scripts/rtk_bridge.py gain     # totals of the current project (JSON)
```

`JARVIS_RTK=0` turns it off immediately, without touching the file.

</details>

## Tests of Jarvis itself

| Command | What it does |
| --- | --- |
| `python scripts/tests/test_validators.py` | Deterministic gates + companies |
| `python scripts/tests/test_run_gate.py` | Test gate (run\_gate.py) |
| `python scripts/tests/test_tests_inventory.py` | Test names against the base of the branch (tests\_inventory.py) |
| `python scripts/tests/test_stats.py` | Statistics and dashboard |
| `python scripts/tests/test_lean_delivery.py` | Delivery in one call, decisions writer, consumption after the flow, context size |
| `python scripts/tests/test_jev.py` | JEV: client, catalog and integrations (local fake API, no network) |
| `python -m unittest discover -s scripts/tests -p "test_*acceptance*.py"` | Acceptance tests: tests file, scenarios, run, publication and the stage in jarvis-sdlc |
| `python scripts/tests/test_github_issues.py` | GitHub Issues as the card source (fake API, no network) |
| `python scripts/tests/test_rtk.py` | RTK (bridge, hook, savings per run) and version |
| `python -m unittest discover -s scripts/tests -p "test_sdlc*.py"` | jarvis-sdlc (fake LLM, Slack, GitHub and Jira) |
| `python -m unittest discover -s scripts/tests -p "test_*memory*.py"` | Parallel features of one project (locks, merge drivers, worktrees), the card's diary and the ai-memory server (fake Docker and server) |
| `python setups/bump_version.py --check` | Same version in VERSION, plugin.json, SKILL.md, READMEs and CHANGELOGs |
| `python setups/gen_agents_doc.py --check` | agents.md index up to date |
| `python setups/gen_docs_toc.py --check` | Indexes of the documentation up to date |
| `python scripts/tests/test_evals.py` | Evals runner (fake LLM): cases, graders, ledger, version gate, candidates |
| `python scripts/evals_run.py check` | Eval cases well formed (calls no model) |
| `python -m unittest discover -s scripts/tests -p "test_*.py"` | Every test, as the CI runs them |
| `python scripts/evals_run.py run --stale` | Runs, against the real tool, the eval cases a prompt change reached ([documents/evals.md](documents/evals.md)) |

## Author

Created and maintained by **Andrew Souza** ([LinkedIn](https://www.linkedin.com/in/andrewwcs)): Tech Lead and Senior Software Engineer with more than 15 years building SaaS and enterprise systems on .NET and C#, and a Master's degree in Artificial Intelligence. He builds AI agent workflows with LLMs and Claude Code for development teams, around spec-driven development.

And yes, the name is a tribute to J.A.R.V.I.S., Iron Man's AI assistant in the Marvel films. The project was born from a fan's wish to have a Jarvis of their own helping with everyday development work. It is a fan project: independent and not officially connected to Marvel in any way.

Every skill in Jarvis IA rests on four foundations: studies from a Master's degree in Artificial Intelligence, real use cases in development teams, the Spec-Driven Development (SDD) method of [specdriven.ai](https://specdriven.ai/), which shapes the `jarvis-dev` flow, and [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook).

Released under the [MIT License](LICENSE).
