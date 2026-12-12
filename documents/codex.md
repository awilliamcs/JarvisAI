# Jarvis IA in OpenAI Codex

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/codex.md">Português</a></p>

The four skills (`jarvis`, `jarvis-dev`, `jarvis-docs`, `jarvis-sdlc`) and the 57 agents run in OpenAI Codex (CLI, IDE
extension and desktop app) from the same source that serves Claude Code and GitHub Copilot. Claude Code remains the
reference harness: this page says what is installed for Codex, what works differently there and what has not been
checked against the real tool.

**Contents**

<!-- toc -->

- [Install](#install)
- [What is written where](#what-is-written-where)
- [What changes compared with Claude Code](#what-changes-compared-with-claude-code)
- [Sandbox](#sandbox)
- [Statistics and the session](#statistics-and-the-session)
- [As a Codex plugin](#as-a-codex-plugin)
- [What has not been verified](#what-has-not-been-verified)

<!-- /toc -->

## Install

```bash
python setups/setup.py --target codex --scope user          # recommended: asks the rest
python setups/install.py --target codex --scope user        # copy to ~/.agents and ~/.codex
python setups/install.py --target codex --scope project --project /path/to/project
```

With `install.project_dir` set in the configuration file, the setup builds the installation in
`<project_dir>/jarvis-codex` and links it from your home (`install.mode` = `links`, the default), exactly as it does for
Claude Code. `--target all` now also installs for Codex.

After installing:

1. Open Codex and run `/hooks`: Codex only runs a hook after you review and trust it. Repeat after a reinstall that
   changes the hooks (a new installation folder, a new version of the commands).
2. Allow the artifacts folder and the network in the sandbox ([Sandbox](#sandbox)).
3. Start a new session and call a skill: `$jarvis <request>`, `$jarvis-dev <card or feature>`, `$jarvis-docs as-is`.

## What is written where

| What | Where (user scope) | Notes |
| ---- | ------------------ | ----- |
| Skills | `~/.agents/skills/<skill>/` | Frontmatter with only `name` and `description`; a block of Codex equivalences right after the title. The source `SKILL.md` is never changed |
| Scripts, documents, agent files, runtime setups | `~/.agents/scripts`, `documents`, `agents/<category>/`, `setups/` | Next to the skills, so `<skill-dir>/../..` resolves as in the repository |
| Custom agents | `~/.codex/agents/<name>.toml` | `name`, `description` and `developer_instructions` (the body of the agent file) |
| Hooks | `~/.codex/hooks.json` | Merged with the hooks you already have; the previous file is kept as `hooks.json.bak-<timestamp>` |

Project scope uses `<project>/.agents` and `<project>/.codex` (Codex loads project hooks only in a trusted project).
`~/.codex` is `$CODEX_HOME` when that variable is set.

## What changes compared with Claude Code

| Subject | Claude Code | Codex |
| ------- | ----------- | ----- |
| Calling a skill | `/jarvis-dev NN-123` | `$jarvis-dev NN-123` (or `/skills`); the request is the message itself |
| Questions | `AskUserQuestion`, with the dashboard link shown by a hook | A numbered list in the chat; the skill writes the dashboard link itself |
| Hooks | In the frontmatter of the skill, active only while it is in use | In `hooks.json`, active in every Codex session of that scope |
| Subagents | Markdown agents with `model` and `tools` | TOML custom agents; no per-agent tool list or sandbox, and `model` is the one Codex is using (set `agents.default_subagent_model` in `config.toml` to change it) |
| Read-only agents | Enforced by the `tools` list | An instruction: agents without Edit/Write get a line telling them not to create or change files |
| Tokens and cost | Read from the session transcript | From the `PostModelRequest` hook; cost only for models with a price in `.stats/llm-prices.json` |
| RTK | `rtk hook claude` | `rtk hook codex`; a rewritten command comes back already allowed (RTK's own answer for Codex) |

The hooks are global: the statistics hook starts on every shell command, permission request, prompt, end of turn and
model request of every Codex session, and records nothing when no Jarvis run is open. The RTK hook runs before every
shell command and rewrites nothing unless `rtk.enabled` is `true`. To install fewer hooks:

```bash
python setups/install.py --target codex --scope user --codex-hooks stats   # statistics only, no RTK hook
python setups/install.py --target codex --scope user --codex-hooks none    # no hooks at all
```

(`install.codex_hooks` in the configuration file keeps the choice for the setup.) Without hooks the flow and its
gates work the same; the dashboard shows only what the skill records itself (`stats.py start`, `mark`, `bind`).

## Sandbox

The flow writes its artifacts outside the repository and talks to Jira, JEV, Confluence and the Git remote. The
default `workspace-write` sandbox of Codex blocks both. In `~/.codex/config.toml`:

```toml
sandbox_mode = "workspace-write"

[sandbox_workspace_write]
writable_roots = ["C:/path/to/artifacts"]   # artifacts.dir and each company's artifacts / docs.dir
network_access = true
```

A script stopped by the sandbox fails with a permission or network error, not with a gate verdict; the Codex notes in
each skill tell the model to report it instead of working around it.

For `jarvis-sdlc` on a runner, `scripts/agent_driver.py` passes the artifacts folders to `codex exec` as
`-c sandbox_workspace_write.writable_roots=[...]`. The network has to be allowed in `agents.tools.codex.args`:

```json
"args": ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true"]
```

## Statistics and the session

Inside Claude Code every command knows its session from `CLAUDE_CODE_SESSION_ID`. Codex documents no such variable,
so the scripts look, in this order, at `CLAUDE_CODE_SESSION_ID`, `JARVIS_SESSION_ID` (a neutral override),
`CODEX_THREAD_ID` (used when Codex exports it) and, last, at the most recent session the Codex hooks registered for the
current folder in the last 12 hours. Two Codex sessions open on the same repository at the same time can therefore be
confused; export `JARVIS_SESSION_ID` in one of them to keep them apart.

Costs: the built-in price table has only the Claude models. Add the models you use to
`<artifacts>/.stats/llm-prices.json`:

```json
{ "gpt-x": { "input": 1.25, "output": 10, "cache_read": 0.125 } }
```

(US$ per million tokens, from the provider's price page; the values above are placeholders.) Without a price the
dashboard shows the tokens and no cost.

## As a Codex plugin

`python setups/plugin_install.py --project-dir <dir> --target codex --mode plugin` builds
`<dir>/jarvis-codex` as a plugin (`plugin.json`, `.codex-plugin/plugin.json`, `hooks/hooks.json`, the skills) and a
local marketplace in `<dir>/.agents/plugins/marketplace.json`, then runs `codex plugin marketplace add <dir>`.
Codex plugins do not carry agents, so the TOML agents are written to `~/.codex/agents` the same way. This form was
written from the documentation and has not been run against Codex: prefer the default (`links`) until it has.

## What has not been verified

Everything here was written from the Codex documentation; Codex was not installed on the machine where it was
developed. The automated tests cover the generated files (valid TOML, the `hooks.json` merge, the hook commands) and
the scripts with Codex-shaped payloads. Still to be confirmed with the real tool:

- that a skill with a description of up to 1024 characters loads (the documentation states no limit; 1024 is the
  ceiling the installer applies);
- which shell runs a hook command on Windows (the commands were written to work in `sh`, `cmd` and PowerShell);
- the field names inside `token_usage` of `PostModelRequest` (the hook accepts the usual spellings) and the shape of
  `tool_response` (the exit code is read from the common places, with the validators' own output as the fallback);
- whether Codex exports a session variable to the commands it runs;
- the plugin form and the `codex exec` adapter of `jarvis-sdlc`;
- that an Atlassian MCP server added to Codex (`mcp_servers` in `config.toml`) is visible to the skills and to the custom agents: the check of [atlassian-access.md](atlassian-access.md) looks for the capability, not for a tool name, and falls back to the REST API when it finds none.

If something does not match, `--codex-hooks none` removes the only part that runs on its own; the skills and the
gates do not depend on it.
