# How to contribute

<p align="center"><a href="README.md">← README</a> · <b>English</b> · <a href="CONTRIBUTING.pt-BR.md">Português</a></p>

Thank you for your interest in Jarvis IA. This guide covers what you need to propose a change.

**Contents**

<!-- toc -->

- [Before you start](#before-you-start)
- [Environment](#environment)
- [Checks before the pull request](#checks-before-the-pull-request)
- [Conventions](#conventions)
- [New or changed agent](#new-or-changed-agent)
- [New or changed skill](#new-or-changed-skill)
- [Version](#version)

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
cd scripts
python -m unittest discover -s tests -p "test_*.py"
```

The suite takes a few minutes. The CI runs the same three checks.

## Conventions

- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- **Language:** skills and agents in English; everything generated (artifacts and Jira comments) in the language configured per company (`language`, English by default); README and docs in English, with a Portuguese version (pt-BR, with accents) in `*.pt-BR.md` at the root and in `documents/pt-BR/` - update both versions; scripts (messages, help, comments and docstrings) in English. A new artifact label comes with its Portuguese/English pair in `scripts/labels/` and in both templates (`*-template.md` and `*-template.pt-BR.md`).
- **Scripts:** Python standard library only. Every new gate comes with a test in `scripts/tests/`.
- **Comments:** they explain the why, not what the code does. No date, no name of a person, of a company or of a card.
- **Examples:** fictitious data (`NN-1234`, `meu-servico`, `voce@empresa.com`). No real company name, personal path, token or internal hostname.

## New or changed agent

1. Create or edit `agents/<categoria>/<nome>.md`, with the frontmatter in the order `name`, `description`, `model`, `color`, `tools`.
2. In the `description`, say what the agent does, when to use it and when not to use it.
3. Run `python setups/gen_agents_doc.py` to regenerate `documents/agents.md`, `documents/agents-index.md` and the router's catalog.

## New or changed skill

1. The skill lives in `skills/<nome>/SKILL.md`, with `metadata.version` in the frontmatter and the `**Version:**` line in the body, equal to the `VERSION` file.
2. The installers find the folder on their own; add the skill to the table in the [README](README.md) (and in [README.pt-BR.md](README.pt-BR.md)).

## Version

The single source is the `VERSION` file. To bump it: `python setups/bump_version.py <new>`, and describe the change in the section opened in the [CHANGELOG](CHANGELOG.md) (the script opens it in [CHANGELOG.pt-BR.md](CHANGELOG.pt-BR.md) too).
