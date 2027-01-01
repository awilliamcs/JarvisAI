# Initial setup and routines of Jarvis IA

<p align="center"><a href="../README.md">← README</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <b>English</b> · <a href="pt-BR/setup.md">Português</a></p>

**In the Wiki.** What each setting of the configuration file means and who uses it: [Data](https://github.com/awilliamcs/JarvisAI/wiki/Data); how the parts installed here fit together: [Architecture](https://github.com/awilliamcs/JarvisAI/wiki/Architecture).

A guide to what needs to be done, once per machine, to use the `jarvis` and `jarvis-dev` skills, and a reference for the setup scripts and for the routines that the skill runs on its own.

**Contents**

<!-- toc -->

- [Unified setup (recommended)](#unified-setup-recommended)
- [Summary of the steps (what the unified setup covers)](#summary-of-the-steps-what-the-unified-setup-covers)
- [1. Prerequisites](#1-prerequisites)
- [2. Install skills and agents](#2-install-skills-and-agents)
- [3. Artifacts directory](#3-artifacts-directory)
- [4. Companies and Jira credentials - optional](#4-companies-and-jira-credentials---optional)
- [4b. JEV (TypeSafe) - optional](#4b-jev-typesafe---optional)
- [4c. RTK - optional](#4c-rtk---optional)
- [4d. Custom agents per company - optional](#4d-custom-agents-per-company---optional)
- [4e. Guardrails per company - optional](#4e-guardrails-per-company---optional)
- [4f. Acceptance tests per company - optional](#4f-acceptance-tests-per-company---optional)
- [4g. Worktrees and CI before the pull request - optional](#4g-worktrees-and-ci-before-the-pull-request---optional)
- [4h. Pull request per company - optional](#4h-pull-request-per-company---optional)
- [5. Restart terminal and editor](#5-restart-terminal-and-editor)
- [6. Check the setup](#6-check-the-setup)
- [7. Commit hook (optional)](#7-commit-hook-optional)
- [Automatic routines of `jarvis-dev`](#automatic-routines-of-jarvis-dev)
- [Common problems](#common-problems)

<!-- /toc -->

## Unified setup (recommended)

A single command takes care of everything - installation, artifacts directory and Jira - driven by a configuration file:

```bash
python setups/setup.py
```

**Usage file.** There is a single configuration file, outside the repository, and that is where you adjust the parameters: the skills read it on every run, so **editing a value takes effect right away**, without running the setup or restarting the editor.

- Where it lives: `<install.project_dir>/jarvis.config.json` (e.g. `C:\Users\you\source\IA\jarvis.config.json`), next to the plugin folder, which each installation moves to `.backup` and builds again (the file is not touched); without `install.project_dir`, `~/.jarvis/config.json`; `--config <path>` wins in any case. The `JARVIS_CONFIG` variable points to it.
- First run: the setup creates the file from the first seed that exists - `JARVIS_CONFIG` (previous installation), `~/.jarvis/config.json` or the template [`setups/jarvis.config.example.json`](../setups/jarvis.config.example.json) (without credentials).
- Previous installation: the setup adds the properties that the new version brought (template in `setups/config_template.py`), at any level and in each company, with the value `null`; it **never changes an existing value**, keeps the properties it does not know (and lists them in the log) and first writes a backup `<file>.bak-YYYYMMDD-HHMMSS`.
- `null` = not filled in: the code uses its default and the setup asks, as if the property did not exist. `""` = filled in as empty (e.g. `projects_root: ""` = no grouping).
- In the repository, `setups/jarvis.config.json` is in `.gitignore`: only the example is versioned.

These still require the setup: the `install` block (target, scope, `project_dir`), a company with `store_token: false` (the token goes to an environment variable) and the Jira/JEV connection test (a manual edit is not tested). Changing `stats.dir` requires restarting the open dashboard.

How it decides, for each tool (installation, artifacts, Jira):

1. **Does it exist (filled in) in the configuration file?** It uses it, without asking.
2. **Does it not exist, or is it empty (`""`)?** It asks (the Jira token is typed without echo).
3. **Did you not answer (empty Enter)?** The tool is marked as **disabled** in the file and will not be used - the setup does not ask again. Re-enable it with `python setups/setup.py --enable <install|artifacts|jira>`. For Jira this applies **per company** (`jira.enabled` inside each one; there is no global `jira` block): `--enable jira --company <id>` re-enables one, `--enable jira` re-enables all of them.

**Companies (Jira and artifacts per company).** The `jarvis-dev` skill is used in projects of different companies, each with its own Jira, its own artifacts directory and its own artifact language. The `companies` block of the file lists those companies: step [2/3] asks for the artifacts directory of each one (Enter = uses the default `artifacts.dir`) and step [3/3] completes and tests the Jira of each one (empty Enter disables the Jira of that company only; `--enable jira --company <id>` re-enables it). In the first step of every session the skill shows those companies as options and asks which one to use - the chosen id defines the Jira credentials and the artifacts directory.

```json
"artifacts": { "dir": "C:/dev/jarvis-artifacts", "projects_root": "C:/dev/Projects" },
"language": "pt-BR",
"companies": [
  { "id": "acme",    "name": "Acme",    "language": "pt-BR",
    "artifacts": { "dir": "C:/dev/jarvis-artifacts/Acme",    "projects_root": "C:/dev/Projects/Acme" },
    "jira": { "base_url": "https://acme.atlassian.net",    "email": "your.email@acme.com",    "token": "", "store_token": true } },
  { "id": "globex", "name": "Globex", "language": "pt-BR",
    "artifacts": { "dir": "C:/dev/jarvis-artifacts/Globex", "projects_root": "C:/dev/Projects/Globex" },
    "jira": { "base_url": "https://globex.atlassian.net", "email": "your.email@globex.com", "token": "", "store_token": true } }
]
```

- The company's `artifacts.dir`: where its artifacts live (`<dir>/<Project>`). Empty or absent → uses the `artifacts.dir` of the root.
- The company's `artifacts.projects_root` (optional): the root of its repositories. A repository inside it makes the skill **suggest** that company automatically, and subfolders between the root and the repository become a subgroup of the artifacts.
- `group` (optional): a fixed subfolder inside the `dir`, for those who prefer to share a single directory among companies.
- `language` (optional): the language of the company's artifacts, as a short code (`pt-BR`, `en`, `es`). Absent → the `language` at the root of the file; with neither → `en` (English). It is the language in which the skill writes all the artifacts, including headings, labels and statuses (Portuguese when the code starts with `pt`; English otherwise), and the Jira comments (unless the prompt asks for another language) and the one that `validate_constitution.py` and `validate_jira.py` assume when they do not receive `--language`. `setup.py` asks for the language per company and for the global default (`--company-language`, `--language`); `jarvis_company.py list`/`resolve` show the value in effect.

Useful commands:

| Command | What it does |
| --- | --- |
| `python setups/setup.py --show` | Shows the configuration (tokens masked) |
| `python setups/setup.py --enable jira [--company <id>]` | re-enables the Jira of all the companies (or of one) and asks again |
| `python setups/setup.py --disable jira [--company <id>]` | Disables Jira without deleting tokens |
| `python setups/setup.py --remove jira [--company <id>]` | Deletes Jira tokens and credentials |
| `python setups/setup.py --artifacts-dir D:\jarvis-artifacts --target claude --scope user` | Everything through flags |
| `python setups/setup.py --company acme --jira-base-url acme --jira-email you@acme.com` | One company (created if it does not exist); token asked without echo |
| `python setups/setup.py --company acme --company-name "Grupo Acme"` | Name shown in the options |
| `python setups/setup.py --company acme --company-artifacts-dir D:\acme\artifacts --company-projects-root C:\Projects\Acme` | The company's artifacts |
| `python setups/setup.py --company acme --company-language en` | Language of the company's artifacts (default: language of the root, otherwise en) |
| `python setups/setup.py --company acme --tracker github --github-repo acme-org/shop` | The company's cards are GitHub issues instead of Jira cards; token asked without echo ([github-issues.md](github-issues.md)) |
| `python setups/setup.py --enable jev --company acme` | Enables the company's JEV (TypeSafe) and asks for the key (without echo); tests the API |
| `python setups/setup.py --enable jev --jev-global` | Enables the JEV of the /jarvis router (`jev` block of the root, separate from the companies) |
| `python setups/setup.py --company acme --jev-model jev-1.13.0 --jev-shadow on` | Pins the version and enables shadow mode (calibration) |
| `python setups/setup.py --disable jev [--company acme \| --jev-global]` | Disables without deleting the key |
| `python setups/setup.py --remove jev [--company acme \| --jev-global]` | Deletes keys and blocks |
| `python setups/setup.py --enable rtk` | Enables RTK in the skills (`rtk` block of the root; checks that `rtk` is on the PATH) |
| `python setups/setup.py --disable rtk` | Disables RTK without deleting the block |
| `python setups/setup.py --non-interactive` | CI/scripts: never asks |

- Each company's token stays in the file when its `store_token` is `true` (with `null`, the setup asks). With `false`, it goes only to the user environment variable `JIRA_API_TOKEN_<ID>` (e.g. `JIRA_API_TOKEN_ACME`). **Warning:** the token is stored in plain text - which is why the usage file lives outside the repository.
- The setup writes `JARVIS_CONFIG` and the per-company tokens with `store_token: false`. The paths come from the usage file; the `JARVIS_ARTIFACTS_DIR` and `JARVIS_PROJECTS_ROOT` variables, when set, take precedence over the file, as an explicit override (`setup.py --show` warns when they are set).
- **After the setup, restart the terminal and the editor** (VS Code / Claude Code): environment variables only apply to processes opened afterwards.

Two steps also have a script of their own: [`setups/install.py`](#2-install-skills-and-agents) and [`setups/jarvis/set-artifacts-dir.ps1`](#3-artifacts-directory).

<p align="right"><a href="#top">↑ top</a></p>

## Summary of the steps (what the unified setup covers)

| # | Step | Required? | Tool |
| - | ---- | --------- | ---- |
| 1 | Prerequisites | Yes | Python 3 (stdlib), PowerShell 5.1/7+ (only for the Jira client), git |
| 2 | Install skills and agents | Yes (or use it as a plugin) | `setup.py` → `install.py` |
| 3 | Artifacts directory (default + one per company) | Yes, for `jarvis-dev` | `setup.py` → `artifacts.dir` + `companies[].artifacts.dir` |
| 4 | Companies and Jira credentials | No (only with a Jira card or a Confluence publication, and without an Atlassian MCP on the company's site in the tool) | `setup.py` → `companies[]` + `JIRA_API_TOKEN_<ID>` |
| 4b | JEV (TypeSafe), per company and for the router | No (assisted decisions; never a gate) | `setup.py --enable jev ...` → `companies[].jev` + `jev` of the root + `TYPESAFE_API_KEY[_<ID>]` |
| 4c | RTK (token savings on command output) | No (never a gate) | `setup.py --enable rtk` → `rtk` block of the root; `rtk` installed separately |
| 4d | Custom agents per company (end of Execute, Validation and Entrega) | No (never a gate) | edit `companies[].custom_agents` in the usage file |
| 4e | Guardrails per company (rules of every stage of `jarvis-dev` and `jarvis-sdlc`) | No (never a gate) | edit `companies[].guardrails` in the usage file |
| 4f | Acceptance tests per company (the project runs and the scenarios of the feature are executed before the push) | No (without it the stage does not exist) | `setup.py --enable tests --company <id>` → `companies[].tests` + the tests file + `JARVIS_TEST_<ID>_<NAME>` |
| 4g | Worktrees and CI before the pull request (one worktree per feature; the CI of the published commit) | No (both on by default) | edit `companies[].worktree` and `companies[].ci` in the usage file |
| 4h | Pull request per company (account, owners, target branches, the company's pull request agent) | No (on by default on GitHub) | edit `companies[].pr` and `companies[].custom_agents.pull_request` in the usage file |
| 5 | Restart terminal and editor | Yes, after 3 and 4 | - |
| 6 | Check the setup | Recommended | `setup.py --show` + `jarvis_paths.py` |
| 7 | `commit-msg` hook | No | [Commit hook](#7-commit-hook-optional) |

The `jarvis` skill (router) only needs step 2. `jarvis-dev` needs steps 2, 3 and 5; step 4 comes in when the feature comes from a Jira card.

<p align="right"><a href="#top">↑ top</a></p>

## 1. Prerequisites

| Tool | What for | Note |
| ---- | -------- | ---- |
| Python 3 | `setup.py`, `install.py` and the `jarvis-dev` validators | Standard library only; there is no `pip install`. The skill calls `python3` - on Windows, check that `python3 --version` responds (and does not open the Microsoft Store). |
| PowerShell 5.1 or 7+ | `jira.ps1` (Jira API client) and the alternative `.ps1` scripts | The examples use `pwsh` (7+). On Windows PowerShell 5.1, replace it with `powershell -ExecutionPolicy Bypass -File ...`. |
| git | Detecting the project name, completion/Resume gates and the `git diff` | Without git, the project name comes from the current folder (or from `JARVIS_PROJECT`). |
| Claude Code or GitHub Copilot | Running the skills | VS Code, Copilot CLI or any harness following the Agent Skills standard. |

<p align="right"><a href="#top">↑ top</a></p>

## 2. Install skills and agents

### Recommended - installation directory (`install.project_dir`)

With `install.scope = "user"` and `install.project_dir` filled in in the configuration file, step [1/4] of `setup.py` (or `python setups/plugin_install.py --project-dir <dir> --target claude|copilot|all`) separates the source code from the installation:

1. it copies skills, agents, documents and `setups/{jira,jarvis}` to `<project_dir>\jarvis` (the plugin) and generates the local marketplace `<project_dir>\.claude-plugin\marketplace.json` (`jarvis-local`);
2. it moves the old copies made by `install.py` in `~/.claude` (only the names of this repository) to `<project_dir>\.backup\<data>\legacy-claude` - nothing is deleted;
3. Claude Code (`install.mode`): **`links` (default)** creates junctions in `~/.claude` - `skills/jarvis`, `skills/jarvis-dev`, `agents/<category>`, `documents` and `setups/{jira,jarvis}` - pointing to `<project_dir>\jarvis`, with the plain names `/jarvis` and `/jarvis-dev` (and removes the `jarvis@jarvis-local` plugin, if it exists); **`plugin`** registers the local marketplace and installs `jarvis@jarvis-local` (the names become `/jarvis:jarvis`, `/jarvis:jarvis-dev`, because Claude Code always prefixes plugin skills).
4. Copilot: `<project_dir>\jarvis-copilot` (skills without the `hooks:` block), junctions `~/.copilot/skills/<skill>` pointing there and `.agent.md` agents in `~/.copilot/agents`.

Each step is printed to the terminal with the time and goes to `<project_dir>\install.log`. After changing the source code, run `setup.py` again and open a new session. `claude plugin details` shows `Agents (0)` for agents in subfolders, but they do load - check with `/agents` in a new session.

### Option A - as a plugin

Point Claude Code or Copilot at this repository. Both recognize `.claude-plugin/plugin.json`. In Claude Code, the official name becomes `/jarvis:jarvis`; `/jarvis` works as long as no other skill has that name. (In `setup.py`, answer with an empty Enter to the installation question to record that you use the plugin.)

### Option B - without the plugin (`setups/install.py`, or step [1/3] of `setup.py`)

It copies skills, agents, documents and the runtime scripts into the format of each tool.

```bash
python setups/install.py --target claude  --scope project --project /path/to/project
python setups/install.py --target copilot --scope project --project /path/to/project
python setups/install.py --target all     --scope user                 # ~/.claude and ~/.copilot
python setups/install.py --target all     --scope user --dry-run       # only shows what would be written
```

| Parameter | Values | Default |
| --------- | ------ | ------- |
| `--target` | `claude`, `copilot`, `codex`, `antigravity`, `all` | required |
| `--scope` | `project`, `user` | `project` |
| `--project` | root of the destination project (with `--scope project`) | current directory |
| `--dry-run` | lists the files without writing | - |

Destinations:

| Destination | Skills | Agents |
| ----------- | ------ | ------ |
| claude / project | `<project>/.claude/skills/<skill>/` | `<project>/.claude/agents/<category>/<agent>.md` |
| claude / user | `~/.claude/skills/<skill>/` | `~/.claude/agents/<category>/<agent>.md` |
| copilot / project | `<project>/.github/skills/<skill>/` | `<project>/.github/agents/<agent>.agent.md` |
| copilot / user | `~/.copilot/skills/<skill>/` | `~/.copilot/agents/<agent>.agent.md` |
| antigravity / project | `<project>/.agents/skills/<skill>/` | `<project>/.agents/agents/<agent>.md` (+ `<category>/` copies) |
| antigravity / user | `~/.gemini/config/skills/<skill>/` | `~/.gemini/config/agents/<agent>.md` (+ `<category>/` copies) |

In all the destinations, `documents/*.md` goes to `<base>/documents/` (the Portuguese translations in `documents/pt-BR/` are not installed by `install.py`; the plugin copies the whole folder) and `setups/jira/` and `setups/jarvis/` go to `<base>/setups/`, next to `skills/` and `agents/`; the agent templates (`agents/_templates/`) go to `<base>/agents/_templates/`. This way the relative paths that the skills and the agents use resolve the same as in the repository.

What the script does and does not do:

- In Copilot, the agents have no subfolders, use the `.agent.md` extension, have `tools` converted to the Copilot aliases (`execute`, `read`, `search`, `edit`, `web`, `agent`) and have no `model` and `color`. Without `model`, the agent uses the model selected in the chat.
- The internal agents of `jarvis-dev` (`phase-batch-worker`, `verifier`, `pull-request-writer`, `decisions-writer`) receive `user-invocable: false` in Copilot: they remain dispatchable as subagents, but leave the menu.
- In Antigravity, each agent becomes a flat subagent with its tools mapped to the Antigravity names and `model` as `inherit`, `flash` or `pro`; an agent with a tool that has no equivalent fails the installation. The statistics hook is merged into `hooks.json` (`--antigravity-hooks stats|none`). Details: [antigravity.md](antigravity.md).
- It overwrites only the Jarvis IA files; it never deletes other files. Run it again to update.
- It refuses `--scope project` pointing at the Jarvis repository itself (exits with code 2).

**Do not keep the plugin and a Claude Code `--scope user` installation at the same time.** The copy in `~/.claude/skills/` becomes the owner of `/jarvis`, and the plugin is reachable only through `/jarvis:jarvis`.

<p align="right"><a href="#top">↑ top</a></p>

## 3. Artifacts directory

`jarvis-dev` writes nothing inside the repository. All the artifacts, of all the projects and microservices of a company, live in the artifacts directory **of that company** (`companies[].artifacts.dir`, chosen in the first step of the flow). The directory of the `JARVIS_ARTIFACTS_DIR` environment variable is the **default**: it applies to companies without a directory of their own, to use without a company and to the state of the statistics (`.stats/`). With no directory resolved, the skill stops and asks for this setup.

In the unified setup it is step [2/3] (it asks for the default and, then, for the directory of each company; Enter = default). Individually, only the default:

```powershell
pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1                     # asks (default: ~/jarvis-artifacts)
pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Path D:\jarvis-artifacts
pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Show               # shows the current value
pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Remove             # deletes the variable (does not delete files)
```

- It creates the directory if it does not exist. It fails (code 2) if the path exists and is not a directory.
- Windows: user environment variable (`HKCU\Environment`). Linux/macOS: `# >>> jarvis-artifacts >>>` block in `~/.profile` and in the PowerShell profile.
- In a monorepo, or to force the project name, also set `JARVIS_PROJECT`. By default the name is the root folder of the git repository.

**Separation per company:** the company chosen in the first step of the flow defines the base directory through its `artifacts.dir` (`--company acme` → `C:\dev\jarvis-artifacts\Acme\<Project>`). With `artifacts.projects_root` in the company (e.g. `C:\dev\Projects\Acme`), a repository inside it makes the skill suggest the company, and subfolders between the root and the repository become a subgroup (`...\Acme\squad\orders` → `<company's dir>\squad\orders`). A company without a directory of its own uses the default and the global root `artifacts.projects_root` (`JARVIS_PROJECTS_ROOT`): the subdirectory between the root and the repository becomes the group, as before (`C:\dev\Projects\Acme\orders` → `<default>\Acme\orders`) and also serves as the suggestion of the company. `--group`/`JARVIS_GROUP` force a subfolder manually; `--base` forces the directory. With none of that, the structure is flat.

Structure generated by the skill:

```
<company's artifacts.dir>/
└── [<Company>/]<Project>/
    ├── state.md, lessons.md, lessons.json
    ├── Constitution/
    ├── Plan/<ID_Task>/
    └── Resume/<ID_Task>/

<stats>/
```

| Path | What goes there |
| --- | --- |
| `<company's artifacts.dir>/` | Or JARVIS\_ARTIFACTS\_DIR (default) for a company without a dir of its own |
| `Constitution/` | guidelines.md, business.md, architecture.md, jira/&lt;key&gt;.md |
| `Plan/<ID_Task>/` | spec.md, clarify.md, context.md, plan.md, tasks.md, validation.md |
| `Resume/<ID_Task>/` | pull-request.md, decisions.md, statistics.\*, `acceptance_vN/` (acceptance tests: plan, results, report, evidence) |
| `<stats>/` | The SINGLE directory of the statistics and of the dashboard, per session (JARVIS\_STATS\_DIR, `stats.dir` of the file or &lt;JARVIS\_ARTIFACTS\_DIR&gt;/.stats) |

<p align="right"><a href="#top">↑ top</a></p>

## 4. Companies and Jira credentials - optional

Jira and Confluence are reached through two channels, in this order ([atlassian-access.md](atlassian-access.md)):

1. **The Atlassian MCP of your tool** (VS Code, Claude Code, GitHub Copilot, Codex), whenever the session has one, it is signed in and it reaches the site of the company chosen in the first step. It is the default. You add the server and sign in **in the tool**: Jarvis does not install or configure it, nothing about it goes into `jarvis.config.json`, and this setup never asks for it.
2. **The REST API with the email + API token of the company**, configured in this step. It is the fallback (no MCP in the session, not signed in, or signed in to another site) and the only channel of the unattended flow (`jarvis-sdlc`), whose scripts cannot call the MCP of a tool.

If neither works, the agents ask (through the orchestrator) that you paste the content of the card, and the Confluence publication offers Local. A company with a token and an MCP is the most robust setup: the MCP is used, and the API covers what it cannot do.

In the unified setup it is step [3/3]: for each company in `companies`, it completes what is missing (URL, email, token typed without echo), detects the deployment (Jira Cloud, or Server / Data Center through `serverInfo`), tests `myself` on the detected API version and saves. On Server / Data Center the token is a personal access token and the email may stay empty; the URL keeps its context path (`https://jira.acme.com/jira`) - see [jira-api.md](jira-api.md#cloud-and-data-center). For a single company:

| Command | What it does |
| --- | --- |
| `python setups/setup.py --company acme --jira-base-url acme --jira-email you@acme.com` | Creates the company if it does not exist |
| `python setups/setup.py --company acme --company-name "Grupo Acme" --company-group Acme` | Name and subdirectory of the artifacts |
| `python setups/setup.py --show` | Companies and source of each token |

1. Create a personal token at <https://id.atlassian.com/manage-profile/security/api-tokens> (one per company, with that company's account).
2. Run the setup. The URL accepts `company`, `company.atlassian.net` or a URL pasted from the browser; everything becomes `https://company.atlassian.net`.
3. The setup tests the credentials before saving. If the test fails, nothing is saved for that company (`--skip-test` skips the test).
4. It saves the URL and the email in the file and the token in the file (`store_token: true`) or in the `JIRA_API_TOKEN_<ID>` variable (`store_token: false`; `# >>> jarvis-jira >>>` block on Linux/macOS).

Security: the token is stored in plain text (in the file or in your user's environment variable). Prefer typing it at the prompt (without `--jira-token`) so that it is not left in the shell history, and revoke it if it leaks.

The client `setups/jira/jira.ps1` (`config`, `myself`, `get`, `comments`, `search`, `comment`, `transitions`, `transition`, `create`, `update`, always with `-Company <id>`) is what the agents use. Output always in JSON; exit codes 0 ok, 1 API error, 2 usage error, company not provided or incomplete configuration. Full reference: [jira-api.md](jira-api.md).

**Cards in GitHub Issues instead of Jira.** A company whose cards are GitHub issues has `"tracker": "github"` and a `github` block instead of the Jira credentials:

```json
{ "id": "acme", "tracker": "github",
  "github": { "repo": "acme-org/shop", "api_url": null, "token": null, "store_token": false } }
```

`tracker` is `jira` by default (`null` is Jira), so nothing changes for the existing companies. `github.repo` is `owner/name` (`null` = the `origin` of each project), `github.api_url` only for GitHub Enterprise Server (`https://<host>/api/v3`). The token is a fine-grained token with **Issues** read/write on the repository (plus **Contents** and **Pull requests** for the pull requests of `jarvis-sdlc`), kept in the file (`store_token: true`) or in `JARVIS_GITHUB_TOKEN_<ID>`; `GITHUB_TOKEN` / `GH_TOKEN` are never read. The flags are `--tracker github`, `--github-repo`, `--github-api-url` and `--github-token` (prefer the secure prompt), always with `--company <id>`; the setup tests the token before saving, and the interactive setup asks `jira | github` for a new company with no Jira yet. Everything else - how to cite an issue, the reading channels, the labels of `jarvis-sdlc`: [github-issues.md](github-issues.md).

<p align="right"><a href="#top">↑ top</a></p>

## 4b. JEV (TypeSafe) - optional

JEV is TypeSafe's decision model ("System One"): it receives text and typed questions and returns an option, a level or a probability with calibrated confidence, in ~100 ms, charging only for input tokens (US$ 0.042 per million). **It is not an LLM** and writes nothing. In Jarvis it assists small decisions: scope of the feature, agent per task, implicit dimensions, semantic lint of the criteria, task granularity, lesson deduplication, relevance of Constitution rules and, in the `/jarvis` router, the choice of the agent. Everything is documented in [jev.md](../skills/jarvis-dev/references/jev.md).

Two blocks, **separate**, in the configuration file:

```json
"jev": { "enabled": false, "api_key": "", "store_key": true, "model": "jev-latest" },
"companies": [
  { "id": "acme", ...,
    "jev": { "enabled": false, "api_key": "", "store_key": true, "model": "jev-latest", "shadow": false } }
]
```

- `companies[].jev`: used by `jarvis-dev` after the company is chosen (`--company <id>`); key in `api_key` or in the `TYPESAFE_API_KEY_<ID>` variable (`store_key: false`).
- `jev` of the root: used only by the `jarvis` skill (router), which runs before a company exists; key in `api_key` or in the default variable `TYPESAFE_API_KEY`. The key of one company is never used in the flow of another.
- Every block starts with `enabled: false`: the text of the spec, of the card and of the tasks goes to an external API, so enabling it is an explicit decision. `shadow: true` is shadow mode - JEV answers and everything is recorded, but the skill decides as it does today (use it in the first features to calibrate). `model` accepts a pinned version (`jev-1.13.0`).

| Command | What it does |
| --- | --- |
| `python setups/setup.py --enable jev --company acme` | Asks for the key without echo, tests with a minimal question and saves |
| `python setups/setup.py --enable jev --jev-global` | Same for the /jarvis router |
| `python setups/setup.py --show` | State per company and of the root (key masked) |
| `python scripts/jev.py status --company acme` | available? model, source of the key, shadow (exit 3 = no) |
| `python scripts/jev.py test --company acme` | One minimal real call |
| `python scripts/jev_decide.py catalog` | Decisions and thresholds |

1. Create the key at <https://console.typesafe.ai/keys> (one per company that will use it, plus one for the router, if you want).
2. Run `--enable jev` for the target (`--company <id>` or `--jev-global`). The setup tests the key before saving (`--skip-test` skips it).
3. Key in the file (`store_key: true`, plain text) or in the user environment variable (`store_key: false`; `# >>> jarvis-jev >>>` block on Linux/macOS). Restart the editor if it went to a variable.

In the flow, the skill announces the JEV state together with the company and uses a single rule for every decision: `act` (confidence above the threshold) = follows the answer and announces it in one line; `hint` = a hint; `defer` = decides as it does today; `shadow` = record only, with the LLM×JEV agreement measured in the dashboard. The `statistics.md` and the dashboard show tokens, estimated cost and the outcome of each decision. Mechanics, catalog, thresholds, calibration and privacy: [jev.md](../skills/jarvis-dev/references/jev.md).

Session variables: `JARVIS_JEV=0` turns everything off; `JARVIS_JEV_SHADOW=1` forces shadow mode; `JARVIS_JEV_CACHE=0` turns off the answer cache (`<JARVIS_ARTIFACTS_DIR>/.stats/jev-cache/`); `TYPESAFE_BASE_URL` changes the URL when the block does not define `base_url` (e.g. a LiteLLM proxy).

Security and privacy: the key is stored in plain text, like the Jira token; `list`, `resolve`, `--show` and the statistics only show the source. Only text from artifacts and from the request goes to JEV - never source code, diffs or secrets. The dashboard and the feature's `statistics.md` show tokens, estimated cost and what the skill did with each decision.

<p align="right"><a href="#top">↑ top</a></p>

## 4c. RTK - optional

[RTK](https://github.com/rtk-ai/rtk) is a command-line proxy that summarizes the output of git, grep, find, tests and builds before it reaches the LLM. Jarvis **does not install** RTK: install it separately (the `rtk` executable must be on the PATH) and enable its use through the configuration file:

```json
"rtk": {
  "enabled": true,                     // turns on/off the use by the jarvis and jarvis-dev skills (without the block: off)
  "exclude": ["git diff", "git show"], // never go through RTK (the reviewers read the whole diff)
  "skip_permission_modes": null        // session modes where the hook does not rewrite; null = ["auto"] (auto mode refuses a rewritten command)
}
```

- Step [5/5] of `setup.py` only checks the block and whether `rtk` exists. Without the block, it asks whether you want to use RTK (only when it finds it on the PATH); with `--non-interactive`, the block starts disabled.
- The RTK hook lives in the frontmatter of the skills and, put there by the installer, of every Jarvis agent (installed as a plugin, Claude Code ignores hooks of agents and the skills put the RTK instruction in the subagents' prompt); it only applies to them: **do not run `rtk init -g`** for Jarvis (it turns RTK on in all Claude Code sessions, including outside Jarvis, and ignores `rtk.enabled`).
- Enabled, the setup turns off RTK's "No hook installed - run rtk init -g" warning (`suppress_hook_warning = true` in RTK's own config.toml, with a backup; `rtk_bridge.py quiet` does the same).
- `JARVIS_RTK=0` turns it off immediately; `JARVIS_RTK_BIN` points to another executable.
- To check: `python scripts/rtk_bridge.py status`; `python scripts/rtk_bridge.py gain` gives the totals of the current project (JSON). The savings appear in the dashboard, per run (the difference between two readings of `rtk gain -p`, at the start and at the end), and in the general summary, with the estimated avoided cost.

<p align="right"><a href="#top">↑ top</a></p>

## 4d. Custom agents per company - optional

Each company may point to one agent of its own for the end of **Execute**, **Validation** and **Entrega** (full and compact flows) - no other stage accepts one. The `pull_request` key is another kind of agent, the rules of the company's pull requests ([4h](#4h-pull-request-per-company---optional)). Edit the company's block in the usage file (it applies on the next run; the setup does not ask):

```json
"companies": [
  { "id": "acme", ...,
    "custom_agents": { "execute": "agents/acme-standards.md", "validation": null, "delivery": null } }
]
```

- The value is the path of an agent file (`.md`, with or without frontmatter): absolute, relative to the folder of the configuration file or starting with `~`. `null` = no agent in the stage. Other keys inside the block are ignored (`resolve` lists them).
- The agent runs after the stage's exit gate, does not change the code nor commit, and its run (result, duration, tokens, report) goes to the statistics. A missing file is a warning, never a block.

```bash
python scripts/jarvis_company.py resolve acme                          # line "custom agents"
python scripts/jarvis_company.py custom-agent acme --stage execute     # 0 = ok · 1 = none · 3 = file missing
python setups/setup.py --show                                          # "agents" block, per company
```

**What to put in it:** a security review at the Validation, the company's coding standards at the Execute, the delivery checklist at the Entrega. Ideas per stage are in the [README](jarvis-dev.md#custom-agents-per-company), and a file ready to copy in [examples/custom-agent-example.md](examples/custom-agent-example.md). Keep the company's file outside this repository.

Full procedure: [delegation.md › Custom agents of the company](../skills/jarvis-dev/references/delegation.md#custom-agents-of-the-company).

<p align="right"><a href="#top">↑ top</a></p>

## 4e. Guardrails per company - optional

Each company may point to **one guardrails agent**: a file with the rules that hold in every stage of `jarvis-dev` (full and compact flows) and of `jarvis-sdlc`. Edit the company's block in the usage file (it applies on the next run; the setup does not ask):

```json
"companies": [
  { "id": "acme", ...,
    "guardrails": "agents/acme-guardrails.md" }
]
```

- The value is the path of an agent file (`.md`, with or without frontmatter): absolute, relative to the folder of the configuration file or starting with `~`. `null` = no guardrails. The body of the file is the rules, in plain text.
- The rules are followed in every stage, and a read-only check runs after each stage's gate (`PASS` / `WARN` / `FAIL`). `FAIL` is a question to a person, never a gate. A missing file is a warning, never a block.

| Command | What it does |
| --- | --- |
| `python scripts/jarvis_company.py resolve acme` | Line "guardrails" |
| `python scripts/jarvis_company.py guardrails acme` | 0 = ok · 1 = none · 3 = file missing |
| `python setups/setup.py --show` | "guardrails" block, per company |

**What to put in it:** short, numbered rules that must always hold, each one saying what breaks it - "no personal data in logs", "every query filters by tenant", "no new dependency without a recorded decision", "migrations keep the previous version working". Themes and examples are in the [README](jarvis-dev.md#guardrails-per-company), and a file ready to copy in [examples/guardrails-example.md](examples/guardrails-example.md). The file goes into the prompt of every stage: keep it short and never put a secret in it.

Full procedure: [delegation.md › Guardrails of the company](../skills/jarvis-dev/references/delegation.md#guardrails-of-the-company).

<p align="right"><a href="#top">↑ top</a></p>

## 4f. Acceptance tests per company - optional

Each company may have **one tests file**: with it, `jarvis-dev` and `jarvis-sdlc` gain the acceptance tests stage between the Validation and the push (the project runs, the scenarios of the feature are executed, the evidence goes to the Jira card). Without it, the flow is the same as before.

```
python setups/setup.py --enable tests --company acme          # creates tests/acme.tests.json from the example and turns it on
python setups/setup.py --enable tests --company acme --tests-file D:/qa/acme.tests.json
python setups/setup.py --disable tests --company acme         # keeps the path, turns the stage off
python setups/setup.py --remove tests --company acme          # clears the property (the file itself stays)
```

```json
"companies": [
  { "id": "acme", ...,
    "tests": { "enabled": true, "file": "tests/acme.tests.json" } }
]
```

- `file`: absolute, relative to the folder of the configuration file or starting with `~`. The file is JSON with lists - `environments`, `projects`, `accounts`, `data`, `recipes`, `rules` - and `defaults`; the example with every field is [setups/tests.example.json](../setups/tests.example.json).
- **Projects.** One entry per repository: `up` / `down` (how it starts and stops), `ready` (the URL that says it is up), `base_url` / `api_url`, `kinds` (`api`, `ui`), `auth`, `seed` and `depends_on` - the other projects that start with it. The stage applies to a repository that has an entry.
- **These commands run as you.** `up`, `down` and `seed` are shell commands, run with the environment of the process (on the runner of `jarvis-sdlc`, the secrets of the job included). Whoever can change the tests file chooses what runs: keep it where only the people who may do that can write, and review a change to it as you review code. The same holds for `worktree.setup` of the configuration file.
- **Environments.** `target: local` runs on the machine; `env_file` is the env file each project starts with - use a dedicated `.env.test` (the default `.env` raises a warning; Jarvis never reads the content). `protected: true` blocks the stage on that environment.
- **Secrets.** The file carries only the name of a variable (`user_env`, `password_env`, `key_env`). The value comes from the environment, with the company's prefix: `QA_PASSWORD` in the file of `acme` is read from `JARVIS_TEST_ACME_QA_PASSWORD`. A literal secret in the file fails the validation. On the runner of `jarvis-sdlc` they come from the `JARVIS_TEST_SECRETS` secret ([sdlc-setup.md](sdlc-setup.md)).
- **Personal data.** `personal_data.env_has_real: false` (or `tracker_allows: true`) lets the evidence be attached to the card; otherwise only the summary text is published.

| Command | What it does |
| --- | --- |
| `python scripts/jarvis_company.py resolve acme` | Line "tests" |
| `python scripts/jarvis_company.py tests acme` | Validates the file: 0 = ok · 1 = none or turned off · 3 = file missing · 4 = invalid |
| `python scripts/jarvis_company.py tests acme --project <repo> --check` | The project's entry and what is missing on this machine (repositories of `depends_on`, env files, variables of the secrets) |

Full procedure: [acceptance.md](../skills/jarvis-dev/references/acceptance.md).

<p align="right"><a href="#top">↑ top</a></p>

## 4g. Worktrees and CI before the pull request - optional

Both are on by default; these blocks of the company only adjust them (they apply on the next run; the setup does not ask):

```json
"companies": [
  { "id": "acme", ...,
    "worktree": { "enabled": null, "dir": null, "branch": null, "copy": [".env.local"], "setup": "npm ci" },
    "ci": { "enabled": null, "timeout_s": null, "required": null, "ignore": ["codecov/*"], "merged_build": null } }
]
```

- **One worktree per feature.** At the start of the Execute, `worktree.py ensure <ID>` puts the feature's branch in a folder of its own outside the repository (`<repository>-worktrees/<ID>` by default), and every command of the feature runs there: several sessions and features run at the same time without sharing a tree. A new worktree has only what git carries: `copy` lists the files it also needs (env files of local development, copied from the main checkout, never overwriting) and `setup` the command that installs its dependencies (a text, or one per repository: `{"loja": "npm ci", "*": "uv sync"}`; a setup that fails is a warning). `enabled: false` = the feature runs in the repository itself. Either way each working folder has a lock: the gates, the commit check and the push refuse to work for another feature in a folder whose lock is held. `worktree.py list` shows the worktrees and who holds each; `worktree.py prune --dry-run` lists the ones that are done.
- **CI of the published commit.** After the push, `ci_status.py wait <ID>` reads the checks and commit statuses of the commit that was published (GitHub; the token is only the company's - [4h](#4h-pull-request-per-company---optional) -, never the GitHub CLI's login). Red stops and asks; no CI for the commit (a workflow that only runs on pull requests) is said in the summary. `required: true` makes a commit with no CI stop `jarvis-sdlc`; `ignore` leaves checks out by name; `merged_build: true` runs the Build also on the merge with the base before the push, as the pull request's CI would.
- **Pre-PR Coverage.** Every `tasks.md` maps each CI step of a pull request (Lint, Typecheck, Build, Tests) to the part of its Build command that runs it, so the Build that passes locally is the one the CI runs ([tasks.md](../skills/jarvis-dev/references/tasks.md#pre-pr-coverage)).

| Command | What it does |
| --- | --- |
| `python scripts/worktree.py status --root <folder>` | Who holds the lock of a folder |
| `python scripts/worktree.py list --root <repository>` | The worktrees of the repository: branch, lock, uncommitted changes, whether the branch is in the base |
| `python scripts/ci_status.py status <ID> --company acme --root <repository>` | The CI of the published commit, read once |

## 4h. Pull request per company - optional

At the end of the Entrega (and of the compact flow) the flow opens the feature's pull request on GitHub; it never merges it. The company's `pr` block adjusts it, and its pull request agent, when there is one, wins over the block (it applies on the next run; the setup does not ask):

```json
"companies": [
  { "id": "acme", ...,
    "pr": { "enabled": null, "base": null, "draft": null, "account": "acme-bot", "owners": ["acme"], "token": null },
    "custom_agents": { "pull_request": "agents/acme-pull-request.md" } }
]
```

- `enabled: false` turns the pull request off (the push and the documents stay); `null` = on. `base` = the target branch (null = the remote's default branch); `draft: true` = always a draft, never marked ready.
- **The account.** `token` (or the company's `github.token`, or the variable `JARVIS_GITHUB_TOKEN_<ID>`) is the only token used; `GITHUB_TOKEN`/`GH_TOKEN` only on a CI runner, never the GitHub CLI's login. `owners` lists the owners the remote may belong to, and `account` the login the token must be: a remote or a token of another account stops the push and the pull request with `WRONG_ACCOUNT`. Without `account`, the token must be able to push to the repository. The push signs in with the company's token on an HTTPS remote (never with git's stored credentials), and on an SSH remote the key must belong to `account`; with `account` set and no token on HTTPS, the push stops.
- **The pull request agent** (`custom_agents.pull_request`): the frontmatter gives `branch` and `targets` (one pull request per target branch, with `labels`, `reviewers`, `draft` and `title`), and the body the rules of the text. A model ready to copy: [setups/pull-request-agent.example.md](../setups/pull-request-agent.example.md). A missing or invalid file stops the flow, never a silent fallback.
- **Above everything:** no merge, approval or auto-merge, and no commit, merge or push into `main`/`master`, whatever an agent or the configuration says. The skills carry a hook (`git_guard.py hook`) that denies those commands.

```bash
python scripts/jarvis_company.py pr-agent acme                         # 0 = ok · 1 = none · 3 = file missing · 4 = invalid
python scripts/pr_agent.py show agents/acme-pull-request.md            # the branch, the targets and the rules, as read
python scripts/open_pr.py check <ID> --company acme --root <repository> # ON / OFF and why
python setups/setup.py --show                                          # "pr" line, per company
```

<p align="right"><a href="#top">↑ top</a></p>

## 5. Restart terminal and editor

Environment variables only apply to processes opened **after** the setup. Close and reopen the terminal, VS Code and Claude Code after steps 3 and 4.

<p align="right"><a href="#top">↑ top</a></p>

## 6. Check the setup

| Command | What it does |
| --- | --- |
| `python setups/setup.py --show` | Configuration, companies and variables |
| `python scripts/jarvis_company.py list` | Companies (options of the first step) and suggestion |
| `python scripts/jarvis_paths.py --company acme` | The company's directory, project and resolved folders |
| `python scripts/jarvis_paths.py --company acme --task NN-1234` | Includes Plan/NN-1234 and Resume/NN-1234 |
| `pwsh -NoProfile -File setups/jira/jira.ps1 config -Company acme` | Credentials that the client would use (token masked) |
| `pwsh -NoProfile -File setups/jira/jira.ps1 myself -Company acme` | Tests the connection: returns your user |
| `pwsh -NoProfile -File setups/jira/jira.ps1 get NN-1234 -Company acme` | Reads a card |

Run `jarvis_paths.py` with the terminal inside the project's repository (that is where the `<Project>` name comes from) or pass `--root <repository>`. Installed without the plugin, the scripts live in `<base>/scripts/` and `<base>/setups/`.

Finally, test the skill: `/jarvis agents` lists the agents; `/jarvis dev specify feature <name>` starts the SDD flow.

<p align="right"><a href="#top">↑ top</a></p>

## 7. Commit hook (optional)

`check_commit.py` validates Conventional Commits (messages generated by git - merge, revert, fixup - pass straight through in hook mode). The skill already runs it on every commit; as a git hook, it applies to any commit, made by a person or an agent. At the root of the project's repository:

```bash
# Linux/macOS
ln -sf <jarvis-root>/scripts/check_commit.py .git/hooks/commit-msg && chmod +x .git/hooks/commit-msg

# Windows (Git Bash): a wrapper instead of a symlink
printf '#!/bin/sh\npython "%s" "$1"\n' "<jarvis-root>/scripts/check_commit.py" > .git/hooks/commit-msg
```

`<skill-dir>` is the directory that contains the `SKILL.md` of `jarvis-dev`. Skip this if the project already manages hooks (e.g. pre-commit).

<p align="right"><a href="#top">↑ top</a></p>

## Automatic routines of `jarvis-dev`

After the setup, you do not run these scripts by hand: the skill calls them as gates between the stages. All of them live in `scripts/`, use only the standard library, operate only on the markdown artifacts and accept `--root`, `--project` and `--base` (the latter replaces `JARVIS_ARTIFACTS_DIR`).

| When | Script | What it guarantees |
| ---- | ------ | ------------------ |
| First step of the session | `jarvis_company.py list` / `resolve <id>` | Lists the companies of the configuration file (options of the question) and confirms the chosen one. Exits with 2 with no company configured or a nonexistent id. The id goes in `--company` for all the scripts below. |
| Before writing any artifact | `jarvis_paths.py --company ID [--task ID] [--mkdir]` | Resolves and creates the folders in the company's `artifacts.dir` (or in the default). Exits with 2 with no directory resolved or with a nonexistent company. |
| Start of the Constitution | `validate_constitution.py --plan [--jira KEY] [--min-age 4]` | Decides GENERATE, UPDATE (the sources of that document - files and the structure of the code, through the graph - changed since the recorded `sources_hash` and it is more than 4 days old, or more than 45 days old) or KEEP for each document; on UPDATE, it lists the files that changed and the sections to review. It migrates the hash from the old format on its own when the sources did not change. |
| On finishing each Constitution document | `validate_constitution.py --stamp <doc>.md` | Writes `updated_at` = today and the document's `sources_hash` in the frontmatter, and the hash of each source file in `Constitution/.sources.json` (old Constitutions without `sources_hash` need one `--stamp` once). |
| Start of each phase | `validate_constitution.py --digest <fase>` | Prints only the sections of the Constitution that the phase uses (context economy); `tests` is the one for the acceptance tests. |
| After `jira-history` | `validate_jira.py <KEY>` | Structure of `Constitution/jira/<key>.md` (lowercase name). |
| Before the Specify | `validate_constitution.py [--jira KEY]` | Constitution gate: headers, dates and mandatory sections. When resuming a feature in progress, `--resuming` freezes the Constitution (outdated becomes a warning). |
| End of the Specify | `validate_spec.py <feature> [--checkpoint]` | ACs in EARS, `clarify.md` with no open items, checkpoint `Aprovado`; with `--checkpoint`, open questions fail. |
| End of the Plan | `validate_plan.py <feature> --checkpoint` | Complete blueprint, every requirement with a destination, architectural review approved. |
| Before approving the tasks | `validate_tasks.py <feature>` | At least one task, granularity, dependencies only backwards, `Tests` + `Gate` + `Requirement` in every task, Matrix and Gate Commands with no placeholder, spec → tasks traceability. |
| Before the Execute | `validate_tasks.py <feature> --checkpoint` | `tasks.md` approved by the user **and the previous gates chained** (spec and, if the Plan ran, plan). |
| On every task with tests, before implementing (red) | `run_gate.py <feature> --level red --task T[N] --tests "<new tests>"` | Runs only the tests the task has just written (the Sensor row of the Gate Check Commands; a Red row wins) with the verdict inverted: the tests failing is `result=PASS`. Recorded in the gate-log as `level: red`. With `**Cycle**: tdd` in the header of `tasks.md`, the task's gate does not run without it; `--no-red "<reason>"` on the gate covers a refactoring without behavior change and a test for behavior that already existed |
| On every task (gate) | `run_gate.py <feature> --level check\|quick\|full\|build\|sensor\|red [--task T[N]] [--stage <stage>]` | Executes the command from the Gate Check Commands of `tasks.md`, records `Plan/<ID>/gate-log.jsonl` (exit, total, passed, failed, skipped, stage, HEAD, tree) and fails a lower test count, more skipped tests and a test that existed at the base of the branch and is gone or skipped - names compared with the merge-base, `--base-ref <ref>` for another base (`--allow-decrease "<reason>"` when the change is intentional). Before running, it normalizes the line endings (LF/CRLF) of the changed files (`--no-eol` turns it off); it does not repeat a gate that already passed for the same tree (`--no-cache` forces it); it kills the command at the timeout of the level (`--timeout <s>` or `JARVIS_GATE_TIMEOUT`; defaults: check/quick/sensor 15 min, full 30 min, build 45 min). `{changed...}` in the command = changed files; ` +++ ` = parts in parallel. |
| Test names, by hand | `tests_inventory.py [--root <repo>] [--base-ref <ref>] [--json]` | Tests of the changed test files that existed at the base of the branch and are gone or gained a skip marker (Python, TS/JS, Go, C#/Java/Kotlin). `run_gate.py` already calls it at the quick, full and build levels; by hand it only inspects |
| Line endings, by hand | `check_eol.py [--staged] [--fix] [--root <repo>]` | LF/CRLF of the changed files (or of the stage). `run_gate.py` and `check_commit.py` already call it; run it only when the commit reports `line ending`. |
| Task with `Agent` | `agent_conventions.py <agent>` | Prints only the agent's `## Conventions for jarvis-dev tasks` section, for the worker's payload. |
| Verifier and Validation | `diff_blocks.py <intervalo> [--show N]` | Splits the feature's diff into blocks of whole files below ~24k characters, so that the reviewers read the whole diff without an output that is saved to a file and reread in pieces. |
| Re-verification | `validate_state.py --reuse-digest <validation.md anterior>` | Prints only what the incremental re-verification reuses from the previous report (header, criteria, sensor, edge cases, gate, fix plans). |
| On every commit | `check_commit.py --message "<msg>" --task T[N] [--jira <KEY>]` | Conventional Commits 1.0.0; fails a reference to the task, to the spec or to artifacts; with `--jira`, requires the `Refs: <KEY>` footer. `--task` only informs the dashboard. |
| End of the Execute | `validate_state.py <feature> --root <repo>` | The Verifier's `validation.md` is consistent: `**Verdict**: PASS`, zero ❌/GAP, sensor with ≥1 killed mutation and 0 survivors, gate with no failures, real `file:line` evidence, diff range in HEAD, tasks.md 100% completed.; `file:line` evidence with a real assertion, last gate-log green and with no drop in the count, `**Hash**` of each task in a commit of the range, clean tree (`--allow-dirty` downgrades it to a warning); with `**Cycle**: tdd`, every task with tests has its red run (or a `--no-red` reason) in the gate-log; warns about a signal without a lesson. |
| Distillation / Specify / Plan / Tasks | `lessons.py add\|list\|status\|prune` | Lessons layer (`lessons.json` is the canonical state; do not edit it by hand). With JEV: `add --dedup` merges equivalent lessons; `list --for "<summary>"` keeps only the relevant ones. |
| First step (company announcement) | `jev.py status --company ID` | Says whether the decisions assisted by JEV apply in the session (exit 3 = no; the skill carries on as it does today). |
| Constitution, Specify, Tasks, Execute | `jev_decide.py scope\|dimensions\|sensitive\|skip-plan\|agent\|uat --company ID ...` | Classification decisions by JEV with `action` act/hint/defer/shadow; never a gate ([jev.md](../skills/jarvis-dev/references/jev.md)). |
| Specify and Tasks gates | `validate_spec.py ... --jev`, `validate_tasks.py ... --jev` | Semantic lint of the criteria and granularity/layer of the tasks as warnings (`--strict-jev` = errors; shadow = INFO). |
| Constitution digest | `validate_constitution.py --digest specify\|resume --for "<summary>"` | Omits BR rules and glossary terms irrelevant to the feature (lists what was left out). |
| Resume | `validate_tasks.py <feature> --commits` | Task ↔ commit table through the task's `**Hash**`, plus unrecorded commits with the probable task (through the `Where`); exits 1 when there is a divergence to reconcile. |
| After the Validation is approved | `push_feature.py <feature>` | Publishes the commits of the feature (`git push` to the branch of the same name, without `--force`); chains `validate_validation` and `validate_acceptance` (the acceptance scenarios passed on HEAD, or the stage does not apply); stops on a protected branch (exit 3) or a rejected push (exit 4). |
| Every answered question | `decisions_log.py add <feature> --stage ... --kind gap\|flow ...` | Records context, question, options, recommendation and decision in `Plan/<ID_Task>/questions.jsonl`; `list --md` prints the tables of `decisions.md`. |
| Pause, resume (optional in jarvis-dev; written by jarvis-sdlc) | `task_memory.py note\|show\|brief <feature>` | Diary of the feature in `Plan/<ID_Task>/diary.jsonl`: one line per stage attempt with tool, model, outcome and summary. |
| Constitution, Specify, Plan; end of the feature (only with the company's ai-memory on) | `memory_bridge.py query <feature> --stage <stage> --for "<summary>"`, `memory_bridge.py publish <feature>`; `memory_server.py up\|down\|status\|list\|backup` | Long-term memory of the company ([memory.md](memory.md)): the query writes `Plan/<ID_Task>/memory/<stage>.md` (retrieved, untrusted); the publish sends the active decisions, the confirmed lessons and the feature's summary. Never a gate. |
| Plan (project-level decision), pause, resume | `state_memory.py decision add\|list`, `handoff path\|show\|list <feature>` | Decisions of the project in `state.md` (the next AD-NNN under a lock; `--supersedes` marks the old one) and the pause snapshot of each feature in `Plan/<ID_Task>/handoff.md` (`show` falls back to the former `## Handoff` of `state.md`). |
| End of the Entrega (Resume) | `validate_resume.py <feature> --docs <pr,decisions\|pr\|decisions\|none>` | Chains `validate_validation` and validates only the selected documents, all of them without a reference to artifacts of the flow: `pull-request.md` (commit range mandatory, files matching the `git diff`) and `decisions.md` (the two tables, with all the recorded questions). |

Common exit codes: 0 approved, 1 violation (or API error in `jira.ps1`), 2 usage or configuration error.

### Statistics and dashboard (automatic in Claude Code)

While `jarvis-dev` is in use, hooks declared in the frontmatter of `SKILL.md` call `stats.py hook` in the background and record the events per session in `<stats>/sessions/<sid>.events.jsonl` (single directory: `stats.dir` in the configuration file, `JARVIS_STATS_DIR` or `<JARVIS_ARTIFACTS_DIR>/.stats`; several sessions can work at the same time on the same ID_Task) and, in `<artifacts>/Resume/<ID_Task>/`, the `statistics.json` (the dashboard's source: start and end, input and output tokens, LLM model, agents, stages with status and tokens, summary of the initial prompt recorded by the skill, artifacts with links, gates and forecast), the `statistics.md` (the same information for reading) and the `events.jsonl`. A local dashboard (`stats_dashboard.py`) starts on its own at `http://127.0.0.1:8765` and the skill shows the URL in the chat. It is not a gate: if something fails, the flow carries on the same.

It needs no setup beyond step 3. With JEV enabled (step 4b), the dashboard and `statistics.md` gain the **JEV (TypeSafe)** block: assisted decisions, tokens, estimated cost, actions (followed, hints, deferred, shadow) and LLM×JEV agreement in shadow mode. The hook command looks for `scripts/stats.py` (shared by the skills, at the root of Jarvis) in `${CLAUDE_SKILL_DIR}/../..`, `${CLAUDE_PLUGIN_ROOT}` (as a plugin, the root of the plugin), `${CLAUDE_PLUGIN_ROOT}/../..` (in a standalone installation Claude Code points this variable to the skill's own directory) and, finally, in the installation base that `install.py` writes into the command (run `install.py` again after changing the installation folder). The `jarvis-docs` skill has the same hooks (`docs` profile on the dashboard). If no hook arrives, `stats.py prompt` warns and the dashboard shows "no hooks in this session". In Copilot the hooks are removed from the frontmatter and the stages are marked with `stats.py mark` (without tokens).

| Variable | Effect |
| -------- | ------ |
| `JARVIS_STATS=0` | Turns off the collection |
| `JARVIS_STATS_DIR` (or `stats.dir` in the configuration file) | Single directory of the statistics and of the dashboard, indexed by Claude Code session; default `<JARVIS_ARTIFACTS_DIR>\.stats`. `python setups/setup.py --stats-dir <dir>` writes it to the file |
| `JARVIS_DOCS_DIR` (or `docs.dir` in the configuration file) | Documentation directory of `jarvis-docs` (As-Is / To-Be documents, outside the repository); default `<folder of the configuration file>\docs`. `python setups/setup.py --docs-dir <dir>` writes it to the file; `--docs-repo-copy on` (+ `--docs-repo-path <dir>`, default `docs`) also copies the published documents into the documented repository (`docs.repo_copy`, never committed) |
| `JARVIS_STATS_DASHBOARD=0` | Turns off only the dashboard |
| `JARVIS_STATS_PORT` | Initial port of the dashboard (default 8765; tries the next 19) |

Details, forecast formula and commands: [skills/jarvis-dev/references/statistics.md](../skills/jarvis-dev/references/statistics.md).

<p align="right"><a href="#top">↑ top</a></p>

## Common problems

| Symptom | Probable cause | Solution |
| ------- | -------------- | -------- |
| "base directory of the artifacts not configured" | Company without `artifacts.dir` and no `artifacts.dir` at the root of the usage file | Fill in `artifacts.dir` in the usage file (takes effect right away) or run `python setups/setup.py` (or `--company <id> --company-artifacts-dir <dir>`). |
| Artifacts went to the default directory instead of the company's | Script run without `--company` (or company without `artifacts.dir`) | Pass `--company <id>` to all the scripts; check with `jarvis_company.py resolve <id>` and `jarvis_paths.py --company <id>`. |
| "no company configured" (jarvis_company.py / jira.ps1) | Empty `companies` block or file not found (`JARVIS_CONFIG` absent because the editor was opened before the setup) | Fill in `companies` in the usage file (`python setups/setup.py --show` shows where it is) or run `python setups/setup.py --company <id>`; if `JARVIS_CONFIG` does not exist yet in the editor, restart it once. |
| "several companies configured ... pass -Company" | An agent called `jira.ps1` without the company | The skill chooses the company in the first step and passes the id along; run it again providing it (or set `JARVIS_COMPANY`). |
| "company 'x' with incomplete Jira" / missing token | Step 4 not done for that company or editor opened before it | `python setups/setup.py --company x` and restart the editor. |
| HTTP 401 from Jira | Invalid/revoked email or token | Generate another token and run the setup again. |
| HTTP 404 from Jira | Nonexistent card or no read permission | Check the key and the access to the project in Jira. |
| `.ps1` script blocked | ExecutionPolicy of Windows PowerShell 5.1 | `powershell -ExecutionPolicy Bypass -File <script>` or use `pwsh`. |
| `python3` not found on Windows | Only `python` exists / Store alias | Install Python from python.org or turn off the alias in "App execution aliases". |
| Artifacts in the wrong project | Terminal outside the repository, or monorepo | Pass `--root` / `--project` or set `JARVIS_PROJECT`. |
| `/jarvis` opens the old version | Plugin and copy in `~/.claude/skills/` at the same time | Keep only one form of installation. |
| A tool stopped being offered in the setup | It became `enabled: false` in the configuration file (empty Enter in a previous run) | `python setups/setup.py --enable <ferramenta>`; for Jira, per company: `--enable jira --company <id>`. |
| Dashboard does not open / `statistics.md` does not appear | `JARVIS_ARTIFACTS_DIR` outside Claude Code's environment, port in use or error swallowed by the hook | `python3 scripts/stats.py url` and look at `$JARVIS_ARTIFACTS_DIR/.stats/errors.log` and `dashboard.log`. |
| "JEV disabled" / "JEV enabled, no key" in the company announcement | The company's `jev` block with `enabled: false`, or key absent from the file and from the `TYPESAFE_API_KEY_<ID>` variable | `python setups/setup.py --enable jev --company <id>` and restart the editor if the key went to a variable. The flow works the same without JEV. |
| `jev_decide.py route` exits with 3 in the router, even with the company enabled | The router uses the `jev` block of the **root**, separate from the companies | `python setups/setup.py --enable jev --jev-global`. |
| HTTP 401 from JEV | Invalid or revoked key | Generate another one at <https://console.typesafe.ai/keys> and run `--enable jev` again. |
| Repeated HTTP 429 / 529 from JEV | Rate limit or overloaded service (TypeSafe's limits are dynamic) | The client already tries 3 times; the skill carries on without JEV. Try again later. |
| JEV answers, but the skill "does nothing" with the answer | Block in shadow mode (`shadow: true` or `JARVIS_JEV_SHADOW=1`) | This is expected during calibration; `--jev-shadow off` when the agreement in the dashboard is good. |
