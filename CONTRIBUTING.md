# How to contribute

<p align="center"><a href="README.md">← README</a> · <b>English</b> · <a href="CONTRIBUTING.pt-BR.md">Português</a></p>

Thank you for your interest in Jarvis IA. This guide covers what you need to propose a change.

**Contents**

<!-- toc -->

- [Before you start](#before-you-start)
- [Environment](#environment)
- [Checks before the pull request](#checks-before-the-pull-request)
- [Tests of Jarvis itself](#tests-of-jarvis-itself)
- [Conventions](#conventions)
- [New or changed agent](#new-or-changed-agent)
- [New or changed skill](#new-or-changed-skill)
- [Version](#version)
- [Repository structure](#repository-structure)

<!-- /toc -->

## Before you start

- For a bug or an idea, open an issue describing the scenario, what you expected and what happened.
- For a large change (a new stage of the flow, a new agent, a change in an artifact format), agree on it in the issue before writing the code.
- A security flaw does not go in a public issue: see [SECURITY.md](SECURITY.md).

## Environment

- Python 3 (standard library only; no dependency to install).
- Git.
- PowerShell 7 (`pwsh`) for the Jira client (`setups/jira/jira.ps1`) and for `setups/jarvis/set-artifacts-dir.ps1`.

Never version the usage configuration file (`jarvis.config.json`): it holds tokens. The template, without credentials, is `setups/jarvis.config.example.json`.

## Checks before the pull request

```bash
python setups/bump_version.py --check        # same version in VERSION, plugin.json, SKILL.md, READMEs and CHANGELOGs
python setups/gen_agents_doc.py --check      # agent catalog up to date
python setups/gen_docs_toc.py --check        # indexes of the documentation up to date
python scripts/evals_run.py check            # eval cases well formed (calls no model)
cd scripts
python -m unittest discover -s tests -p "test_*.py"
```

The suite takes a few minutes. The CI runs the same four checks.

A change in a prompt - a `SKILL.md`, a reference of a stage, an agent - is not covered by the suite: the scripts are tested there, the prompts are measured by the [evals](documents/evals.md). After such a change, `python scripts/evals_run.py list` shows the cases it made `STALE`, and `python scripts/evals_run.py run --stale` runs them against the real tool (it costs what the tool costs; nothing of it runs in the CI).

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

## Conventions

- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- **Language:** skills and agents in English; everything generated (artifacts and Jira comments) in the language configured per company (`language`, English by default); README and docs in English, with a Portuguese version (pt-BR, with accents) in `*.pt-BR.md` at the root and in `documents/pt-BR/` - update both versions; scripts (messages, help, comments and docstrings) in English. A new artifact label comes with its Portuguese/English pair in `scripts/labels/` and in both templates (`*-template.md` and `*-template.pt-BR.md`).
- **Scripts:** Python standard library only. Every new gate comes with a test in `scripts/tests/`.
- **Comments:** they explain the why, not what the code does. No date, no name of a person, of a company or of a card.
- **Examples:** fictitious data (`NN-1234`, `my-service`, `you@company.com`). No real company name, personal path, token or internal hostname.

## New or changed agent

1. Create or edit `agents/<category>/<name>.md`, with the frontmatter in the order `name`, `description`, `model`, `color`, `tools`.
2. In the `description`, say what the agent does, when to use it and when not to use it.
3. Run `python setups/gen_agents_doc.py` to regenerate `documents/agents.md`, `documents/agents-index.md` and the router's catalog.

## New or changed skill

1. The skill lives in `skills/<name>/SKILL.md`, with `metadata.version` in the frontmatter and the `**Version:**` line in the body, equal to the `VERSION` file.
2. The installers find the folder on their own; add the skill to the table in the [README](README.md) (and in [README.pt-BR.md](README.pt-BR.md)).

## Version

The single source is the `VERSION` file. A new version is refused while a regression eval has no valid pass (`python scripts/evals_run.py gate`); `--skip-evals "<reason>"` writes it anyway, and the reason goes into the CHANGELOG. To bump it: `python setups/bump_version.py <new>`, and describe the change in the section opened in the [CHANGELOG](CHANGELOG.md) (the script opens it in [CHANGELOG.pt-BR.md](CHANGELOG.pt-BR.md) too).

The version lives in the [`VERSION`](VERSION) file (single source) and appears in the `metadata.version` of each SKILL.md, in `.claude-plugin/plugin.json` (in the `MAJOR.MINOR.PATCH` format), at the top of the dashboard and in the `statistics.md` of each run. `/jarvis version` (or `/jarvis-dev version`; alias `versao`; "which jarvis version") answers `Jarvis IA <version>`.

| Command | What it does |
| --- | --- |
| `python setups/bump_version.py` | Shows the version and checks that all the places match |
| `python setups/bump_version.py 1.6` | Writes 1.6 to VERSION, plugin.json, SKILL.md and the READMEs and opens the section in both CHANGELOGs |
| `python setups/bump_version.py --check` | CI: exit 1 if any place diverges |
| `python setups/bump_version.py 1.6 --skip-evals "<reason>"` | Writes the version even with a regression eval case without a valid pass (without the flag it refuses with exit 3; [documents/evals.md](documents/evals.md)) |
| `python setups/setup.py --non-interactive` | Reinstall after changing the version |

## Repository structure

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
| `documents/jarvis-dev.md` | jarvis-dev in detail: prompt lines, artifacts directory, quality, Validation, acceptance tests, Entrega, custom agents and guardrails (Portuguese: documents/pt-BR/jarvis-dev.md) |
| `documents/jarvis-docs.md` | jarvis-docs in detail: prompt lines, packages, documentation directory, publication (Portuguese: documents/pt-BR/jarvis-docs.md) |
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
