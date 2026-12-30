# Jarvis IA in Google Antigravity

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/antigravity.md">Português</a></p>

The four skills (`jarvis`, `jarvis-dev`, `jarvis-docs`, `jarvis-sdlc`) and the 60 agents run in Google Antigravity (the
app, the IDE and the CLI `agy`) from the same source that serves Claude Code, GitHub Copilot and OpenAI Codex. Claude Code
remains the reference harness. This page covers:

- what is installed for Antigravity;
- what works differently there;
- what has not been checked against the real tool.

**Contents**

<!-- toc -->

- [Install](#install)
- [What is written where](#what-is-written-where)
- [What changes compared with Claude Code](#what-changes-compared-with-claude-code)
- [Permissions](#permissions)
- [Statistics and the session](#statistics-and-the-session)
- [jarvis-sdlc with Antigravity](#jarvis-sdlc-with-antigravity)
- [As an Antigravity plugin](#as-an-antigravity-plugin)
- [What has not been verified](#what-has-not-been-verified)

<!-- /toc -->

## Install

```bash
python setups/setup.py --target antigravity --scope user          # recommended: asks the rest
python setups/install.py --target antigravity --scope user        # copy to ~/.gemini/config
python setups/install.py --target antigravity --scope project --project /path/to/project
```

Set `install.project_dir` in the configuration file and the setup works as it does for the other tools. It builds the
installation in `<project_dir>/jarvis-antigravity` and links it from `~/.gemini/config` (junctions). `--target all` also
installs for Antigravity.

After installing:

1. Start a new conversation. Antigravity reads the skills and the subagents when a conversation starts.
2. In the app, trust the workspace when you installed in project scope. The hooks of a workspace run only in a trusted
   folder.
3. Allow what the flow needs ([Permissions](#permissions)).
4. Call a skill: `/jarvis <request>`, `/jarvis-dev <card or feature>`, `/jarvis-docs as-is`.

If an agent of the source uses a tool with no Antigravity equivalent, the installation fails and names the agent and the
tool. An unknown tool name in an Antigravity subagent can make it stop responding. The mapping lives in
`ANTIGRAVITY_TOOLS` in `setups/install.py`.

## What is written where

| What | Where (user scope) | Notes |
| ---- | ------------------ | ----- |
| Skills | `~/.gemini/config/skills/<skill>/` | Frontmatter with only `name` and `description` (no `hooks:`); a block of Antigravity equivalences right after the title. The source `SKILL.md` is never changed |
| Subagents | `~/.gemini/config/agents/<name>.md` | One flat file per agent: `name`, `description`, `tools` (mapped), `model` (`inherit` / `flash` / `pro`), `subagent: true`, `mainAgent: false` |
| Agent files per category | `~/.gemini/config/agents/<category>/<name>.md` | The paths the skills cite. Antigravity reads `agents/` one level deep and finds no `agent.md` there, so these folders are not subagents |
| Scripts, documents, runtime setups | `~/.gemini/config/scripts`, `documents`, `setups/` | Next to the skills, so `<skill-dir>/../..` resolves as in the repository |
| Hooks | `~/.gemini/config/hooks.json` | One named entry, `jarvis-ia`, merged with the hooks you already have. The previous file is kept as `hooks.json.bak-<timestamp>`; a file that is not valid JSON is left alone and the entry goes to `hooks.jarvis.json` |

Project scope uses `<project>/.agents`: `skills/`, `agents/`, `hooks.json` and the Jarvis root.

**Together with Codex.** In project scope Codex also reads `<project>/.agents/skills`. Installing both targets in the
same project gives each `SKILL.md` the notes of both tools, each block saying which tool it is for. The targets of the
folder are recorded in `<project>/.agents/.jarvis-targets.json`, so reinstalling one tool keeps the notes of the other.
In user scope there is no overlap: Codex uses `~/.agents`, Antigravity `~/.gemini/config`.

## What changes compared with Claude Code

| Subject | Claude Code | Antigravity |
| ------- | ----------- | ----------- |
| Calling a skill | `/jarvis-dev NN-123` | `/jarvis-dev NN-123`; `$ARGUMENTS` is not substituted, the request is the message itself |
| Questions | `AskUserQuestion`, with the dashboard link shown by a hook | A numbered list in the chat; the skill writes the dashboard link itself |
| Hooks | In the frontmatter of the skill, active only while it is in use | In `hooks.json`, active in every conversation of that scope |
| Subagents | Markdown agents with `model` and `tools` | Antigravity subagents, called with `invoke_subagent`. `opus` → `pro`, `haiku` → `flash`, the rest `inherit` |
| Tool names | Read, Glob, Grep, Edit, Write, Bash, WebSearch | `read_file`, `edit_file`, `write_file`, `run_command` (+ `manage_task`), `search_web` |
| Read-only agents | Enforced by the `tools` list | The tool list has no `edit_file` / `write_file`, plus a line telling the agent not to change files through commands either |
| Commands of an agent | The permission mode of the session | Agents that run the Jarvis scripts get `commandExecutionPolicy: auto`, because the default `sandbox` would stop the writes to the artifacts folder. The others keep the default |
| Instruction files | `CLAUDE.md` | `AGENTS.md` and `GEMINI.md` |
| Tokens and cost | Read from the session transcript | Not available interactively; `jarvis-sdlc` reads the tokens from the `agy` envelope (no cost) |
| RTK | `rtk hook claude` | Not installed: RTK has no Antigravity mode (`rtk_bridge.py hook antigravity` does nothing) |

The statistics hook starts on every conversation start, model call, shell command (`run_command`) and end of turn of
every Antigravity conversation of that scope. It records nothing when no Jarvis run is open. To leave it out:

```bash
python setups/install.py --target antigravity --scope user --antigravity-hooks none
```

`install.antigravity_hooks` in the configuration file keeps the choice for the setup. Without the hook, the flow and its
gates work the same; the dashboard shows only what the skill records itself (`stats.py start`, `mark`, `bind`).
Antigravity ignores a hook that fails, so a broken hook never stops a tool call.

## Permissions

The flow writes its artifacts outside the repository and talks to Jira, JEV, Confluence and the Git remote. In
Antigravity's permission rules (`~/.gemini/antigravity-cli/settings.json` for the CLI, the settings of the app for the
app), allow:

- writing to the artifacts folder (`artifacts.dir`, each company's artifacts and `docs.dir`);
- the commands the flow runs: `python3` / `python` and `git`;
- the network of the Atlassian site, of JEV and of the Git remote.

The rules use the form `action(target)`, for example `command(git)` or `write_file(C:/path/to/artifacts/**)`. Check the
exact syntax in the Antigravity documentation for your version. A command that was denied fails with a permission
error, not with a gate verdict. The Antigravity notes in each skill tell the model to report it instead of working around
it.

## Statistics and the session

Antigravity exports no session variable to the commands it runs. The scripts look, in this order, at:

1. `CLAUDE_CODE_SESSION_ID`;
2. `JARVIS_SESSION_ID`, a neutral override;
3. `CODEX_THREAD_ID`;
4. the most recent session the Codex or Antigravity hooks registered for the current folder in the last 12 hours.

The hook names the session after the root conversation (`rootConversationId`, or `conversationId`). A subagent's
conversation is kept as its `agent_id`. Two Antigravity conversations open on the same repository at the same time can be
confused: export `JARVIS_SESSION_ID` in one of them to keep them apart.

**Instruction files in the digest.** Rules that come from `AGENTS.md` and `GEMINI.md` are already in the context of an
Antigravity session. `validate_constitution.py --digest` leaves them out only when the session is known to be
Antigravity, through the variable `JARVIS_TOOL=antigravity`. `jarvis-sdlc` sets it. Interactively, set it yourself if you
want the shorter digest; without it, the digest prints every rule.

## jarvis-sdlc with Antigravity

`agents.default` = `antigravity` (or `--tool antigravity`) runs each stage with the Antigravity CLI:

```text
agy --output-format json --mode accept-edits [--model <m>] [--add-dir <artifacts>] -p "<read the prompt file>"
```

- **The prompt goes in a file.** Plain text on stdin is not documented for `agy`. The prompt is written to a temporary
  folder (added with `--add-dir`) and `-p` carries one short line asking the tool to read it. A long prompt never
  touches the limit of a command line. The folder is removed after the run.
- **The answer** is read from the JSON envelope: `status` (only `SUCCESS` is a success), `response`, `error`,
  `num_turns` and `usage` (input, output, thinking and cache tokens). The envelope has no cost.
- **Denied actions.** In a headless run, an action the rules would ask about is denied and the run goes on, with exit 0
  and a notice on stderr. The driver counts those notices: a run with one is not a success, even with exit 0.
- **Permissions.** The driver never adds `--dangerously-skip-permissions`. Allow what the stages need in the
  `permissions` of the settings file, or replace the arguments in `agents.tools.antigravity.args`. Skip the permission
  checks only inside a disposable container.
- **Login.** On a runner, the API key of the `gemini` provider (driver `antigravity`): `{"gemini": {"api_key": "..."}}`
  in `JARVIS_AGENT_KEYS` becomes `GEMINI_API_KEY`, which `agy` reads only with `"modelProvider": "gemini"` in its
  `settings.json`. The workflow writes that file when the runner has none. The subscription login lives in the system
  keyring, so it counts only as the machine's own login; on a runner Gemini enters the second round of
  [the order of use](sdlc.md#llm-tools-and-providers), with the API keys.
- **Capabilities.** Only `usage` is native. Structured output, subagents, resume and skills run through the neutral path
  until the driver is validated against the real tool (`validated: false`).

Workflow setup: [setups/github/README.md](../setups/github/README.md#with-antigravity).

## As an Antigravity plugin

Antigravity has plugins (`plugin.json`, skills named `<plugin>:<skill>`), and `agy plugin import` converts the user-scope
Claude Code plugins. Neither is generated or used here, for three reasons:

- the namespaced names would differ from `/jarvis-dev`;
- the converted agents would keep the Claude Code tool names;
- the import has not been exercised.

The links installation above is the supported form.

## What has not been verified

Everything here was written from the Antigravity documentation; Antigravity was not installed on the machine where it
was developed. The automated tests cover:

- the generated files (frontmatter, the tool mapping, `hooks.json` and its merge);
- the hook commands;
- the scripts, with Antigravity-shaped payloads;
- the `agy` driver, against a simulated envelope.

Still to be confirmed with the real tool:

- the argument name of the shell command in `toolCall.args` of `run_command` (the hook accepts `CommandLine`,
  `commandLine`, `command` and `cmd`);
- whether `result` / `error` of `PostToolUse` carry the exit code (without an `error`, the exit code is read from the
  output, as for Codex);
- how often `PreInvocation` runs in a turn (the hook opens an execution only for a new user input);
- the exact wording of the stderr notice of a denied action (the driver matches `denied`, `not permitted`,
  `not allowed`, `blocked by policy` / `permissions` / `sandbox` and `requires approval` / `permission`);
- that a `tools` list with `run_command` and `manage_task` is accepted as written, and that `commandExecutionPolicy:
  auto` lets the Jarvis scripts write to the artifacts folder;
- the `agy` adapter of `jarvis-sdlc` as a whole.

If something does not match, `--antigravity-hooks none` removes the only part that runs on its own. The skills and the
gates do not depend on it.
