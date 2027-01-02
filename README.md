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

**Version:** 2.22 · [CHANGELOG](CHANGELOG.md) · `/jarvis version` shows the installed version

</div>

**Contents**

<!-- toc -->

| Topic | Sections |
| --- | --- |
| **Get started** | [Prerequisites](#prerequisites) · [First use in 5 minutes](#first-use-in-5-minutes) |
| **The skills** | [jarvis - the router](#jarvis---the-router) · [jarvis-dev - spec-driven development](#jarvis-dev---spec-driven-development) · [jarvis-docs - documentation of a system](#jarvis-docs---documentation-of-a-system) · [jarvis-sdlc - a card without a person at the keyboard](#jarvis-sdlc---a-card-without-a-person-at-the-keyboard) |
| **The project** | [Documentation](#documentation) · [Installation](#installation) · [Agents](#agents) |
| **Development** | [Contributing](#contributing) · [Author](#author) |

<!-- /toc -->

Jarvis IA helps with software development: a flow that covers the work from the creation of the card, through specification and refinement, to the final delivery.

A team of 60 specialist agents and four skills, compatible with **Claude Code**, **GitHub Copilot** (VS Code, Copilot CLI), **OpenAI Codex** ([documents/codex.md](documents/codex.md)) and **Google Antigravity** ([documents/antigravity.md](documents/antigravity.md)), and with any harness that follows the Agent Skills standard. Skills and agents are written in English; everything Jarvis generates follows the language configured per company (English by default).

**What it does and why, in plain language:** the [Wiki](https://github.com/awilliamcs/JarvisAI/wiki) - the rules Jarvis enforces, its features, the stages and states of a card, and how the parts connect.

| Skill | What it does |
| ----- | ------------ |
| `jarvis` | Router: name the agent, or let Jarvis pick one or more of the specialists. A request that changes code is triaged into a direct answer, the compact flow (`/jarvis quick`) or the full `jarvis-dev` - [more](#jarvis---the-router) |
| `jarvis-dev` | Spec-driven development of a feature: Constitution → Specify → Plan → Tasks → Execute (test first) → Validation → acceptance tests → push → Delivery, each stage closed by a deterministic gate - [more](#jarvis-dev---spec-driven-development) |
| `jarvis-docs` | Documentation of a whole system: As-Is reverse-engineered from the code, To-Be for a migration, sync after a change, publication locally or on Confluence - [more](#jarvis-docs---documentation-of-a-system) |
| `jarvis-sdlc` | One card (Jira or GitHub issue) from planning to pull request without a person at the keyboard: people answer the planning and approve, a Python orchestrator runs the rest - [more](#jarvis-sdlc---a-card-without-a-person-at-the-keyboard) |
| `jarvis-test` | Coming soon |

<p align="center">
  <img src="documents/assets/overview.png" alt="Jarvis IA: the four skills and what they share" width="880">
  <br><sub><em>Jarvis IA: the four skills and what they share</em></sub>
</p>

> **Make it your company's.** Two optional properties per company adapt the flow without touching the skills: [custom agents](documents/jarvis-dev.md#custom-agents-per-company) run the company's own check at the end of a stage, and [guardrails](documents/jarvis-dev.md#guardrails-per-company) are the rules that hold in every stage of `jarvis-dev` and `jarvis-sdlc`. Ready-to-copy examples: [documents/examples/](documents/examples/).

## Prerequisites

| Tool | What for | Note |
| ---- | -------- | ---- |
| Python 3 | Setup, gates, statistics and dashboard | Standard library only, nothing to install. The skill hooks call `python3`: on Windows, check that `python3 --version` responds |
| Git | Per-task commits, feature diff, push | - |
| PowerShell 7 (`pwsh`) | Jira client (`setups/jira/jira.ps1`) and `setups/jarvis/set-artifacts-dir.ps1` | On Windows, the Windows PowerShell 5.1 that is already installed also works; on Linux and macOS, [install `pwsh`](https://learn.microsoft.com/powershell/scripting/install/installing-powershell). Without Jira, it is not needed |
| `gh` (GitHub CLI) | Pull Request review (`code-reviewer`, `github-pr`); reading GitHub issues when the tool has no GitHub MCP | Optional |
| What the company's projects need to start (e.g. Docker) | [Acceptance tests](documents/jarvis-dev.md#acceptance-tests-stage): the commands of the company's tests file start each project | Only for a company with a tests file |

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

The configuration lives in a **usage file**, outside the repository: `<install.project_dir>/jarvis.config.json` or, without `install.project_dir`, `~/.jarvis/config.json`. The setup creates it from [`setups/jarvis.config.example.json`](setups/jarvis.config.example.json) (the template, without credentials) and, on every later run, adds the new properties of the version without touching what you filled in. Editing a parameter takes effect right away. Each **company** has its own card source (Jira or [GitHub Issues](documents/github-issues.md)), artifacts directory, language and credentials; Jira and Confluence are reached through the [Atlassian MCP of your tool first, the REST API as the fallback](documents/atlassian-access.md). Every option, the individual scripts and the common problems: [documents/setup.md](documents/setup.md).

## jarvis - the router

Name the agent in the prompt ("use the postgres-dba") or let Jarvis pick one or more of the 60 specialists. A request that changes code goes through a triage: a **direct** answer by an agent when no code of the repository changes; the **compact flow** (`/jarvis quick`) for a small change of up to three files - inline spec, tasks, test-first execution with one commit per task, Validation and push, with a single question; or the full **`jarvis-dev`**.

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

Learn more: every agent in [documents/agents.md](documents/agents.md); the compact flow in [documents/jarvis-dev.md](documents/jarvis-dev.md#compact-flow); the router's rules in the [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide) of the Wiki.

## jarvis-dev - spec-driven development

Every session asks which company, then takes the feature through Constitution → Specify → Plan (optional) → Tasks → Execute → Validation → acceptance tests → push → Delivery. Each stage ends in a deterministic gate and one question; the tests of each task are seen failing before the code is written; an independent Verifier and a review of the whole feature (business and code, up to 5 rounds of automatic fixes) come before the push; the Delivery writes the pull request text. A local dashboard shows the run: stages, time, tokens and estimated cost.

```
/jarvis-dev develop card NN-1234                        # full feature from a Jira card
/jarvis-dev specify feature export orders as CSV        # without a card
/jarvis-dev automatic advance, develop card NN-1234     # without stopping at each stage
/jarvis-dev resume                                      # continue where it stopped
```

<p align="center">
  <img src="documents/assets/dev-flow.png" alt="jarvis-dev: the stages of a feature" width="880">
  <br><sub><em>jarvis-dev: the stages of a feature</em></sub>
</p>

Learn more: [documents/jarvis-dev.md](documents/jarvis-dev.md) - every prompt line, the artifacts directory, how the flow ensures quality, the Validation, acceptance tests and Entrega stages, custom agents and guardrails. The stages and their rules in plain language: [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states) and [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide) of the Wiki.

## jarvis-docs - documentation of a system

Documents a whole system, independent of how it is developed: **As-Is** (what exists, reverse-engineered from the code - the base before a migration, e.g. monolith → microservices), **To-Be** (target architecture, decisions, contracts, migration plan, one specification and one runbook per service), **sync** (only what a change affected) and **publish** (Local or Confluence, always asked). The documents stay outside the repository, versioned per run, in the company's language.

<p align="center">
  <img src="documents/assets/docs-flow.png" alt="jarvis-docs: modes and stages of a run" width="880">
  <br><sub><em>jarvis-docs: modes and stages of a run</em></sub>
</p>

Learn more: [documents/jarvis-docs.md](documents/jarvis-docs.md). A real example of what it produces: the [Wiki](https://github.com/awilliamcs/JarvisAI/wiki) of this repository is the As-Is documentation of Jarvis IA itself.

## jarvis-sdlc - a card without a person at the keyboard

Takes one card - a Jira card or a GitHub issue - from planning to pull request on a runner. People stay where they matter: they answer the questions of the planning - all of them before the development, in a Slack thread or in the comments of the card -, a named approver gives the OK, and a person reviews and merges the pull request. After the OK the development does not stop for a decision: it takes the recommended one and lists it in the pull request and on the card. A Python orchestrator, not the LLM, conducts the flow and runs the same gates of `jarvis-dev`; it works with Claude Code, Codex, Copilot CLI and Antigravity CLI. Cards can be picked from the company's Jira or GitHub Projects board. Everything is off until a company turns it on.

<p align="center">
  <img src="documents/assets/sdlc-card-flow.png" alt="jarvis-sdlc: a card from planning to pull request" width="760">
  <br><sub><em>jarvis-sdlc: a card from planning to pull request</em></sub>
</p>

Learn more: [documents/sdlc.md](documents/sdlc.md) (how it works, configuration, commands) and [documents/sdlc-setup.md](documents/sdlc-setup.md) (one company, step by step); the pieces: [GitHub Actions](setups/github/README.md), [Slack bridge](setups/slack/README.md) and [central dashboard](setups/dashboard/README.md). The life of a card and its stops: [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states) of the Wiki.

## Documentation

**Wiki** - what Jarvis IA does, the rules it enforces and why, written for product, QA, operations and engineering readers: [github.com/awilliamcs/JarvisAI/wiki](https://github.com/awilliamcs/JarvisAI/wiki)

| Page | Read it to |
| --- | --- |
| [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide) | understand every rule in plain language: what it decides, why, and what happens when it is not met |
| [Functional catalog](https://github.com/awilliamcs/JarvisAI/wiki/Functional-catalog) | see what Jarvis does: features and use cases |
| [Flows and states](https://github.com/awilliamcs/JarvisAI/wiki/Flows-and-states) | follow the journeys, the stages and the states of a card |
| [Architecture](https://github.com/awilliamcs/JarvisAI/wiki/Architecture) | get the big picture: the parts and how they connect |
| [Domain](https://github.com/awilliamcs/JarvisAI/wiki/Domain) | learn the concepts and the glossary |
| [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security) | know who can do what and where each credential goes |
| [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations) | see the connections with Jira, GitHub, Slack, the AI tools and the dashboards |
| [Home](https://github.com/awilliamcs/JarvisAI/wiki/Home) | all twelve pages |

The guides below exist in English and in Portuguese; the references that the agents and the skills read exist only in English.

**Guides**

| Document | What it covers | English | Português |
| --- | --- | --- | --- |
| jarvis-dev | The spec-driven flow in detail: prompt lines, the compact flow, the artifacts directory, how quality is ensured, the Validation, acceptance tests and Entrega stages, custom agents and guardrails | [jarvis-dev.md](documents/jarvis-dev.md) | [jarvis-dev.md](documents/pt-BR/jarvis-dev.md) |
| jarvis-docs | The documentation flow: prompt lines, the packages, the documentation directory and the publication | [jarvis-docs.md](documents/jarvis-docs.md) | [jarvis-docs.md](documents/pt-BR/jarvis-docs.md) |
| Setup | What to do once per machine, the setup scripts, the configuration file and the routines `jarvis-dev` runs on its own | [setup.md](documents/setup.md) | [setup.md](documents/pt-BR/setup.md) |
| jarvis-sdlc | How the unattended flow works: the tools, the configuration blocks, the commands, the card states and the limits | [sdlc.md](documents/sdlc.md) | [sdlc.md](documents/pt-BR/sdlc.md) |
| Evals | How the prompts of Jarvis itself are measured: the three kinds of case, when they run, the version gate, how a real failure becomes a case and how models are compared on the same cases | [evals.md](documents/evals.md) | [evals.md](documents/pt-BR/evals.md) |
| Review feedback | What people write in the review of the pull requests the flow opened becomes lessons, eval candidates and suggestions for the project memory's guidelines | [pr-feedback.md](documents/pr-feedback.md) | [pr-feedback.md](documents/pt-BR/pr-feedback.md) |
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
| [documents/agents.md](documents/agents.md) | Each of the 60 agents: what it does, when to use it, what it delivers and which agents it works with (generated) |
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

How to call the skills after installing:

| Tool | Call | Before the first use |
| --- | --- | --- |
| Claude Code | `/jarvis ...` (as a plugin, also `/jarvis:jarvis`) | Do not keep the plugin and a `--scope user` installation at the same time ([setup.md](documents/setup.md#2-install-skills-and-agents)) |
| GitHub Copilot | `/jarvis ...` in the VS Code chat or the Copilot CLI | - |
| OpenAI Codex | `$jarvis ...`, `$jarvis-dev ...` | Run `/hooks` once to trust the Jarvis hooks; allow the artifacts folder and the network ([codex.md](documents/codex.md)) |
| Google Antigravity | `/jarvis ...`, `/jarvis-dev ...` in a new conversation | Allow the artifacts folder, `python`/`git` and the network ([antigravity.md](documents/antigravity.md)) |

Where each tool receives the skills, the agents and the hooks: [documents/setup.md](documents/setup.md#2-install-skills-and-agents).

## Agents

Each of the 60 agents - what it does, when to use it, what it delivers and which agents it combines with: [documents/agents.md](documents/agents.md); one line per agent in [documents/agents-index.md](documents/agents-index.md).

## Contributing

How to propose a change, the checks before a pull request, the tests of Jarvis itself, the version and the repository structure: [CONTRIBUTING.md](CONTRIBUTING.md). A security flaw: [SECURITY.md](SECURITY.md).

## Author

Created and maintained by **Andrew Souza** ([LinkedIn](https://www.linkedin.com/in/andrewwcs)): Tech Lead and Senior Software Engineer with more than 15 years building SaaS and enterprise systems on .NET and C#, and a Master's degree in Artificial Intelligence. He builds AI agent workflows with LLMs and Claude Code for development teams, around spec-driven development.

And yes, the name is a tribute to J.A.R.V.I.S., Iron Man's AI assistant in the Marvel films. The project was born from a fan's wish to have a Jarvis of their own helping with everyday development work. It is a fan project: independent and not officially connected to Marvel in any way.

Every skill in Jarvis IA rests on four foundations: studies from a Master's degree in Artificial Intelligence, real use cases in development teams, the Spec-Driven Development (SDD) method of [specdriven.ai](https://specdriven.ai/), which shapes the `jarvis-dev` flow, and [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook).

Released under the [MIT License](LICENSE).
