#!/usr/bin/env python3
"""
install.py - installs the Jarvis IA skills and agents in Claude Code, GitHub Copilot and/or OpenAI Codex.

Usage:
  python setups/install.py --target claude  --scope project [--project <dir>]
  python setups/install.py --target copilot --scope user
  python setups/install.py --target codex   --scope user [--codex-hooks all|stats|none]
  python setups/install.py --target all     --scope project --dry-run

Destinations:
  claude  / project : <projeto>/.claude/skills/<skill>/   and <projeto>/.claude/agents/<categoria>/<agente>.md
  claude  / user    : ~/.claude/skills/<skill>/            and ~/.claude/agents/<categoria>/<agente>.md
  copilot / project : <projeto>/.github/skills/<skill>/   and <projeto>/.github/agents/<agente>.agent.md
  copilot / user    : ~/.copilot/skills/<skill>/           and ~/.copilot/agents/<agente>.agent.md
  codex   / project : <projeto>/.agents/skills/<skill>/   and <projeto>/.codex/agents/<agente>.toml + <projeto>/.codex/hooks.json
  codex   / user    : ~/.agents/skills/<skill>/            and ~/.codex/agents/<agente>.toml + ~/.codex/hooks.json
                      (~/.codex = $CODEX_HOME when it is set)

In every destination, documents/*.md goes to <base>/documents/, setups/jira/ and setups/jarvis/ go to <base>/setups/ and
the scripts shared by the skills (scripts/, without tests/) go to <base>/scripts/ (next to skills/ and agents/: the skills
run them as <jarvis-root>/scripts/<name>.py, with <jarvis-root> = <skill-dir>/../..). The templates the agents copy/adapt at run time (agents/_templates/)
go to <base>/agents/_templates/ in both targets; agents/_templates/ is not an agent category.

jarvis-dev hooks (statistics dashboard): SKILL.md declares hooks whose command looks for
scripts/stats.py under ${CLAUDE_SKILL_DIR}/../.., ${CLAUDE_PLUGIN_ROOT}, ${CLAUDE_PLUGIN_ROOT}/../.. and, last, under
__JARVIS_BASE__ - the installer replaces __JARVIS_BASE__ with the destination <base>
(e.g. <projeto>/.claude or ~/.claude). In a standalone installation Claude Code points CLAUDE_PLUGIN_ROOT to the
directory of the skill itself; as a plugin, to the plugin root - that is why the command tests the candidates
instead of concatenating. In Copilot, which does not run these hooks, the `hooks:` block is removed from the frontmatter.

RTK hook of the agents: the skills' hooks do not reach the commands of the subagents, so, in Claude Code, the installer
adds to the frontmatter of EVERY agent the PreToolUse hook of rtk_bridge.py (AGENT_HOOKS, the same command of the
skills). It is injected here, not written in the 50+ files of agents/: one source. rtk_bridge.py only rewrites with
`rtk.enabled: true` and outside `rtk.exclude`. Claude Code ignores `hooks` in the frontmatter of PLUGIN agents: there,
the skills fall back to the RTK line of the payload (rtk_bridge.py status says which one applies). Copilot: no hook.

In Copilot the agents are written without subfolders (Copilot only discovers the root of .github/agents/),
with the .agent.md extension and a converted frontmatter: `tools` is mapped to the Copilot aliases and
`model`/`color`/`tier`/`team` are removed (Copilot requires qualified model names, e.g.
"Claude Sonnet 4.5 (copilot)"; without `model`, the agent uses the model selected in the chat).

Codex (see documents/codex.md): the skills go to .agents/skills with a frontmatter of only `name` and `description`
(Codex has no hooks in the frontmatter of a skill; a description longer than CODEX_DESCRIPTION_MAX is replaced by the
short one of CODEX_DESCRIPTIONS) and with a block of equivalences right after the title (CODEX_NOTES: invocation,
questions, subagents, hooks, sandbox) - the source SKILL.md is never changed. The agents are written twice: as Markdown,
per category, in <base>/agents (the paths the skills cite) and as Codex custom agents (TOML: name, description,
developer_instructions) in <codex>/agents; `model`, `color` and `tools` do not exist there - an agent without Edit/Write
gets a read-only line in its instructions. The hooks (statistics and RTK, the same scripts, called as `hook codex`) go
to <codex>/hooks.json, merged with the hooks the file already has (backup first); they are global to Codex, not scoped
to the skill, and only run after the user trusts them (`/hooks`). --codex-hooks stats leaves the RTK hook out;
none writes no hook.

As a plugin (without this script): Claude Code and VS Code/Copilot CLI recognize .claude-plugin/plugin.json.

Uses only the standard library. Overwrites only Jarvis IA files; never deletes other files.
"""

import argparse
import json
import os
import shutil
import sys
import time

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS_DIR = os.path.join(ROOT, "skills")
AGENTS_DIR = os.path.join(ROOT, "agents")
DOCUMENTS_DIR = os.path.join(ROOT, "documents")
# Support tools the agents use at run time (e.g. the Jira client).
RUNTIME_SETUPS = ["jira", "jarvis"]
ROOT_FILES = ["VERSION", "CHANGELOG.md"]
SCRIPTS_DIR = os.path.join(ROOT, "scripts")  # scripts shared by the skills -> <base>/scripts (tests/ stays in the repository)
SCRIPTS_IGNORE = ("__pycache__", "*.pyc", "tests")  # at the installation root: <base>/VERSION is the run-time version
# Subfolder of agents/ with the templates the agents read/copy (adr-template.md, er_template.py...).
# It is not an agent category: it is copied whole to <base>/agents/_templates/.
TEMPLATES_DIRNAME = "_templates"

# Claude Code tools -> GitHub Copilot tool aliases.
COPILOT_TOOL_ALIASES = {
    "bash": "execute",
    "read": "read",
    "grep": "search",
    "glob": "search",
    "edit": "edit",
    "write": "edit",
    "notebookedit": "edit",
    "webfetch": "web",
    "websearch": "web",
    "task": "agent",
    "agent": "agent",
}
COPILOT_DROP_KEYS = {"model", "color", "tier", "team"}
INTERNAL_AGENTS = {"phase-batch-worker", "verifier", "pull-request-writer", "decisions-writer", "manual-test-writer", "docs-verifier",
                   "acceptance-tester"}
BASE_PLACEHOLDER = "__JARVIS_BASE__"


def split_frontmatter(text):
    """Returns (frontmatter lines, body). No frontmatter -> ([], text)."""
    if not text.startswith("---\n"):
        return [], text
    end = text.find("\n---\n", 4)
    if end == -1:
        return [], text
    return text[4:end].split("\n"), text[end + 5:]


def to_copilot_agent(text):
    """Converts the frontmatter of an agent from the Claude Code format to the GitHub Copilot one."""
    lines, body = split_frontmatter(text)
    out = []
    for ln in lines:
        key, _, value = ln.partition(":")
        key = key.strip()
        if key in COPILOT_DROP_KEYS:
            continue
        if key == "tools":
            aliases = []
            for tool in value.split(","):
                alias = COPILOT_TOOL_ALIASES.get(tool.strip().lower())
                if alias and alias not in aliases:
                    aliases.append(alias)
            if aliases:
                out.append("tools: [" + ", ".join(f"'{a}'" for a in aliases) + "]")
            continue
        out.append(ln)
        # Internal agents of jarvis-dev / jarvis-docs: dispatchable as a sub-agent, but out of the user's menu.
        if key == "name" and value.strip() in INTERNAL_AGENTS:
            out.append("user-invocable: false")
    return "---\n" + "\n".join(out) + "\n---\n" + body


def strip_hooks(text):
    """Removes the `hooks:` block from the frontmatter of a SKILL.md (Copilot does not run these hooks)."""
    lines, body = split_frontmatter(text)
    if not lines:
        return text
    out, skipping = [], False
    for ln in lines:
        if ln.startswith("#"):
            continue  # the frontmatter comments describe the hooks
        if ln.startswith("hooks:"):
            skipping = True
            continue
        if skipping and (ln.startswith(" ") or not ln.strip()):
            continue
        skipping = False
        out.append(ln)
    return "---\n" + "\n".join(out) + "\n---\n" + body


def skill_md_for(target, text, base, skill=None):
    if target == "claude":
        return text.replace(BASE_PLACEHOLDER, base.replace("\\", "/"))
    if target == "codex":
        return to_codex_skill(text, skill)
    return strip_hooks(text)


# PreToolUse hook that every agent receives in Claude Code (see the module docstring): rtk_bridge.py at the absolute
# path of the installation. Neither ${CLAUDE_SKILL_DIR} (an agent is not a skill) nor ${CLAUDE_PLUGIN_ROOT}: in the
# hook of an agent outside a plugin, Claude Code refuses to run a command that references it ("Hook command references
# ${CLAUDE_PLUGIN_ROOT} but the hook is not associated with a plugin") - and plugin agents ignore hooks anyway.
AGENT_HOOK_MARK = "/scripts/rtk_bridge.py\""
AGENT_HOOKS = [
    "hooks:",
    "  PreToolUse:",
    "    - matcher: \"Bash|PowerShell\"",
    "      hooks:",
    "        - type: command",
    "          command: 'f=\"" + BASE_PLACEHOLDER + "/scripts/rtk_bridge.py\"; "
    "if [ -f \"$f\" ]; then python3 \"$f\" hook; fi; true'",
    "          timeout: 5",
]


def with_agent_hooks(text, base):
    """Frontmatter of the agent + the RTK hook (AGENT_HOOKS), with __JARVIS_BASE__ = <base>. An agent that already
    declares `hooks:` or has no frontmatter is returned as it is."""
    lines, body = split_frontmatter(text)
    if not lines or any(ln.startswith("hooks:") for ln in lines):
        return text
    hooks = [ln.replace(BASE_PLACEHOLDER, base.replace("\\", "/")) for ln in AGENT_HOOKS]
    return "---\n" + "\n".join(lines + hooks) + "\n---\n" + body


def agent_md_for(target, text, base):
    """Agent file for the target: Claude Code -> with the RTK hook; Copilot -> converted frontmatter, without hooks."""
    if target == "claude":
        return with_agent_hooks(text, base)
    return to_copilot_agent(strip_hooks(text))


# --------------------------------------------------------------------------- OpenAI Codex

# Codex reads `name` and `description` from the frontmatter of a skill. Its documentation states no limit for the
# description; 1024 characters is the conservative ceiling used here (a skill that fails to load is worse than a shorter
# description). The source description that fits goes as it is; the longer ones use the text below.
CODEX_DESCRIPTION_MAX = 1024
CODEX_DESCRIPTIONS = {
    "jarvis-dev": (
        "Jarvis IA SDD flow for one feature. Asks for the company, requires the Constitution (guidelines, business, "
        "architecture + optional Jira card) and runs Specify → Plan (optional) → Tasks → Execute → Validation (business "
        "validation + code review of the whole feature, automatic fixes in up to 5 rounds) → push → Entrega (Delivery: "
        "pull-request.md, decisions.md), with chained Python gates, one confirmation per stage, one "
        "Conventional Commit per task and an independent Verifier. Artifacts outside the repository. Use to plan, "
        "implement or validate a feature against the spec. Triggers - \"constitution\", Jira card key/URL, \"specify\", "
        "\"plan\", \"tasks\", \"implement\", \"validate\", \"validation\", \"validação final\", \"feature code review\", "
        "\"delivery\", \"entrega\", \"PR text\", \"texto da PR\", \"decisions\", \"resume work\". "
        "Do not use for one-off architecture analysis."),
    "jarvis-docs": (
        "Jarvis IA documentation flow - documents a whole system. Modes - `as-is` (what exists today, reverse-engineered "
        "from the code with `path:line` evidence, the base before a migration), `to-be` (the target design: architecture, "
        "domain, decisions, contracts, migration plan, one specification and one runbook per service), `sync` (updates only "
        "the packages the code changed) and `publish` (Local or Confluence - always asked). Asks for the company and runs "
        "Scope → Tasks → Generation → Verification → Approval → Publication, one confirmation per stage. Triggers - "
        "\"document the system\", \"documentação do sistema\", \"as-is\", \"to-be\", \"documenta o monolito\", \"migration "
        "documentation\", \"engenharia reversa\", \"update the documentation\", \"atualiza a documentação\", \"publica no "
        "Confluence\", \"jarvis-docs\". Do not use for one feature (use jarvis-dev), end-user guides (technical-writer) or "
        "the project memory (project-memory-keeper)."),
}

# Equivalences a Codex session needs to follow a text written with Claude Code as the reference harness. Inserted right
# after the title of the installed SKILL.md (never in the source).
CODEX_NOTES = """
> **Running in OpenAI Codex.** This copy was installed for Codex. Read this skill and its references with these equivalences:
>
> - **Invocation.** `/{skill} <args>` in the text is `${skill} <args>` here (the same for the other Jarvis skills). `$ARGUMENTS` is not substituted: the request is the user message that triggered the skill. "Activate skill X by name" = follow `<skill-dir>/../X/SKILL.md`.
> - **Questions.** Where the text says `AskUserQuestion` or "one question with options", ask in the chat: one message, the options as a short numbered list with the recommended one first, then stop until the user answers. No hook shows the dashboard link next to a question here: write the `📊 Dashboard: <url>` line yourself in every advance message (the "harness without the hook" case of the text).
> - **Subagents.** The Jarvis agents are registered as Codex custom agents under their plain `name` (no prefix). "Dispatch agent X" = spawn the custom agent `X` with the payload the text describes; "in parallel" = spawn them together and wait for all of them. Without subagents, take the "no subagents" path of the text: take on the role from `<jarvis-root>/agents/<category>/<name>.md`, one at a time. `model` and per-agent tool lists do not exist here: an agent the text calls read-only must not create or edit files.
> - **Hooks and statistics.** The hooks are in Codex's `hooks.json`, not in this file, and run only after the user trusts them (`/hooks`). Without them the flow and its gates work the same; the dashboard shows only what `stats.py start` / `mark` / `bind` record. What the text says about `CLAUDE_PLUGIN_ROOT`, hooks in the frontmatter and the Claude Code transcript does not apply.
> - **Sandbox.** The artifacts live outside the repository, and Jira, JEV, Confluence and `git push` need the network. A script that fails with a permission or network error was stopped by the sandbox, not by a gate: say so and ask the user to allow it (writable root or network access; `<jarvis-root>/documents/codex.md`) - never work around it.
> - **Python.** Where the text says `python3` and it is not on the PATH (Windows), use `python`.
"""


def frontmatter_value(lines, key):
    """Value of a one-line `key: value` of the frontmatter (quotes removed), or None."""
    for ln in lines:
        k, sep, value = ln.partition(":")
        if sep and k.strip() == key and not ln.startswith((" ", "#")):
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1].replace('\\"', '"') if value[0] == '"' else value[1:-1]
            return value
    return None


def codex_description(skill, description):
    """Description of the skill for Codex: the source one when it fits CODEX_DESCRIPTION_MAX, else the short one of
    CODEX_DESCRIPTIONS, else the source cut at the last sentence that fits."""
    description = " ".join((description or "").split())
    if len(description) <= CODEX_DESCRIPTION_MAX:
        return description
    short = CODEX_DESCRIPTIONS.get(skill)
    if short and len(short) <= CODEX_DESCRIPTION_MAX:
        return short
    cut = description[:CODEX_DESCRIPTION_MAX]
    end = cut.rfind(". ")
    return cut[:end + 1] if end > 200 else cut.rstrip()


def to_codex_skill(text, skill=None):
    """SKILL.md for Codex: frontmatter with only `name` and `description`, and CODEX_NOTES right after the title."""
    lines, body = split_frontmatter(text)
    if not lines:
        return text
    name = frontmatter_value(lines, "name") or skill or ""
    description = codex_description(name, frontmatter_value(lines, "description"))
    notes = CODEX_NOTES.replace("{skill}", name)
    head, sep, rest = body.partition("\n# ")
    if sep:  # after the first title line
        title, nl, tail = rest.partition("\n")
        body = head + sep + title + nl + notes + tail
    else:
        body = notes + body
    return "---\nname: " + name + "\ndescription: " + json.dumps(description, ensure_ascii=False) + "\n---\n" + body


CODEX_EDIT_TOOLS = {"edit", "write", "notebookedit"}
CODEX_READ_ONLY = ("This role was designed without file-editing tools (its tools were: {tools}). Do not create, change or "
                   "delete files with apply_patch or with the shell; use the shell only to read, search and run what these "
                   "instructions describe.\n\n")


def toml_string(value):
    """TOML multi-line basic string with `value` (backslashes, quotes that would close it and control characters escaped)."""
    out = []
    for ch in value.replace("\r\n", "\n").replace("\r", "\n"):
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch in "\n\t":
            out.append(ch)
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append("\\u%04X" % ord(ch))
        else:
            out.append(ch)
    return '"""\n' + "".join(out) + '"""'


def to_codex_agent(text, fallback_name=""):
    """(name, TOML of the Codex custom agent) from an agent in the Claude Code format: `name` and `description` are
    kept, the body becomes `developer_instructions`; `model`, `color`, `tier`, `team` and `tools` have no equivalent.
    An agent whose `tools` has neither Edit nor Write gets the read-only line (CODEX_READ_ONLY) first."""
    lines, body = split_frontmatter(strip_hooks(text))
    name = frontmatter_value(lines, "name") or fallback_name
    description = " ".join((frontmatter_value(lines, "description") or name).split())
    tools = frontmatter_value(lines, "tools")
    instructions = body.lstrip("\n")
    if tools and not ({t.strip().lower() for t in tools.split(",")} & CODEX_EDIT_TOOLS):
        instructions = CODEX_READ_ONLY.format(tools=tools) + instructions
    toml = ("# Generated by Jarvis IA (setups/install.py) from agents/**/" + name + ".md - do not edit: reinstall instead.\n"
            "name = " + json.dumps(name, ensure_ascii=False) + "\n"
            "description = " + json.dumps(description, ensure_ascii=False) + "\n"
            "developer_instructions = " + toml_string(instructions) + "\n")
    return name, toml


def codex_home():
    """Codex's own directory: $CODEX_HOME or ~/.codex."""
    return os.environ.get("CODEX_HOME", "").strip() or os.path.join(os.path.expanduser("~"), ".codex")


def codex_dir(scope, project):
    """Where the custom agents and hooks.json of Codex go: <projeto>/.codex or the user's Codex directory."""
    return os.path.join(project, ".codex") if scope == "project" else codex_home()


# Every Jarvis hook of hooks.json carries this text in its command: it is how a reinstall finds and replaces them.
CODEX_HOOK_MARK = "jarvis-codex-hook"
CODEX_STATS_EVENTS = ("PostToolUse", "PermissionRequest", "SubagentStart", "SubagentStop", "UserPromptSubmit", "Stop",
                      "PostModelRequest")


def codex_hook_command(python, base, script):
    """Command of a hook: runs <base>/scripts/<script> as `hook codex` when the file exists and always exits with 0 when
    it does not (an exit code 2 would block the tool call). One form for sh, cmd and PowerShell: only double quotes
    outside and single quotes inside."""
    path = os.path.join(base, "scripts", script).replace("\\", "/")
    code = ("import os,sys,runpy;m='" + CODEX_HOOK_MARK + "';p=r'" + path + "';sys.argv=[p,'hook','codex'];"
            "os.path.isfile(p) and runpy.run_path(p,run_name='__main__')")
    return python + ' -c "' + code + '"'


def codex_hooks(base, mode="all"):
    """The `hooks` object of Codex's hooks.json for an installation in `base`. mode: all | stats (no RTK hook) | none."""
    def handler(script, **extra):
        return dict({"type": "command", "command": codex_hook_command("python3", base, script),
                     "commandWindows": codex_hook_command("python", base, script)}, **extra)
    hooks = {}
    if mode == "none":
        return hooks
    if mode == "all":
        hooks["PreToolUse"] = [{"matcher": "Bash", "hooks": [handler("rtk_bridge.py", timeout=5)]}]
    for event in CODEX_STATS_EVENTS:
        group = {"hooks": [handler("stats.py", timeout=30, **{"async": True})]}
        if event == "PostToolUse":
            group = dict({"matcher": "Bash"}, **group)
        hooks[event] = [group]
    return hooks


def merge_codex_hooks(existing, ours):
    """hooks.json content = what the file already had, without the Jarvis hooks of a previous installation, plus `ours`."""
    data = dict(existing) if isinstance(existing, dict) else {}
    current = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}
    merged = {}
    for event, groups in current.items():
        kept = []
        for group in groups if isinstance(groups, list) else []:
            if not isinstance(group, dict):
                kept.append(group)
                continue
            handlers = [h for h in group.get("hooks") or []
                        if not (isinstance(h, dict) and CODEX_HOOK_MARK in str(h.get("command") or ""))]
            if handlers:
                kept.append(dict(group, hooks=handlers))
        if kept:
            merged[event] = kept
    for event, groups in ours.items():
        merged[event] = merged.get(event, []) + groups
    data["hooks"] = merged
    return data


def install_codex_hooks(path, base, mode, dry_run):
    """Writes the Jarvis hooks to Codex's hooks.json at `path` (merged; the previous file is backed up). A file that is
    not valid JSON is left alone: the hooks go to hooks.jarvis.json next to it, for the user to merge. Returns the path written."""
    existing = None
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except (OSError, ValueError):
            alt = os.path.join(os.path.dirname(path), "hooks.jarvis.json")
            print(f"WARN: {path} is not valid JSON and was left as it is; the Jarvis hooks went to {alt} - merge them by hand.")
            write_file(alt, json.dumps({"hooks": codex_hooks(base, mode)}, ensure_ascii=False, indent=2) + "\n", dry_run)
            return alt
    data = merge_codex_hooks(existing, codex_hooks(base, mode))
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if existing is not None and not dry_run:
        with open(path, "r", encoding="utf-8") as f:
            before = f.read()
        if before == content:
            return path
        shutil.copy2(path, f"{path}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
    write_file(path, content, dry_run)
    return path


def iter_agents():
    """Yields (category, file_name, path) for each agent in agents/<categoria>/ (except agents/_templates/)."""
    for category in sorted(os.listdir(AGENTS_DIR)):
        cat_dir = os.path.join(AGENTS_DIR, category)
        if not os.path.isdir(cat_dir) or category == TEMPLATES_DIRNAME:
            continue
        for fname in sorted(os.listdir(cat_dir)):
            if fname.endswith(".md"):
                yield category, fname, os.path.join(cat_dir, fname)


def destinations(target, scope, project):
    home = os.path.expanduser("~")
    if target == "claude":
        base = os.path.join(project, ".claude") if scope == "project" else os.path.join(home, ".claude")
    elif target == "codex":  # the Agent Skills directory Codex scans; its agents and hooks go to codex_dir()
        base = os.path.join(project, ".agents") if scope == "project" else os.path.join(home, ".agents")
    else:
        base = os.path.join(project, ".github") if scope == "project" else os.path.join(home, ".copilot")
    return os.path.join(base, "skills"), os.path.join(base, "agents"), os.path.join(base, "documents"), os.path.join(base, "setups")


def scripts_dest(target, scope, project):
    """<base>/scripts: the scripts shared by the skills, next to skills/ (the skills call <skill-dir>/../../scripts)."""
    return os.path.join(os.path.dirname(destinations(target, scope, project)[0]), "scripts")


def write_file(path, content, dry_run):
    if dry_run:
        print(f"  [dry-run] {path}")
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(content)


def install(target, scope, project, dry_run, codex_hooks_mode="all"):
    skills_dest, agents_dest, docs_dest, setups_dest = destinations(target, scope, project)
    print(f"== {target} ({scope})")

    for skill in sorted(os.listdir(SKILLS_DIR)):
        src = os.path.join(SKILLS_DIR, skill)
        if not os.path.isfile(os.path.join(src, "SKILL.md")):
            continue
        dest = os.path.join(skills_dest, skill)
        print(f"skill {skill} -> {dest}")
        if not dry_run:
            # tests/ (the suite of the validators/statistics) stays in the repository; the installed copy does not need it.
            shutil.copytree(src, dest, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests"))
            legacy_scripts = os.path.join(dest, "scripts")  # pre-1.19 copy: the scripts now live in <base>/scripts
            if os.path.isdir(legacy_scripts) and os.path.isfile(os.path.join(legacy_scripts, "stats.py")):
                shutil.rmtree(legacy_scripts)
                print(f"  old copy of the scripts removed: {legacy_scripts}")
            skill_md = os.path.join(dest, "SKILL.md")
            with open(skill_md, "r", encoding="utf-8") as f:
                text = f.read()
            write_file(skill_md, skill_md_for(target, text, os.path.dirname(skills_dest), skill), dry_run)

    count = 0
    for category, fname, path in iter_agents():
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        if target == "codex":
            # Markdown per category next to the skills (the paths they cite) + the Codex custom agent (TOML)
            write_file(os.path.join(agents_dest, category, fname), strip_hooks(text), dry_run)
            name, toml = to_codex_agent(text, fname[:-3])
            write_file(os.path.join(codex_dir(scope, project), "agents", name + ".toml"), toml, dry_run)
            count += 1
            continue
        if target == "claude":
            dest = os.path.join(agents_dest, category, fname)
        else:
            dest = os.path.join(agents_dest, fname[:-3] + ".agent.md")
        write_file(dest, agent_md_for(target, text, os.path.dirname(skills_dest)), dry_run)
        count += 1
    print(f"{count} agents -> {agents_dest}")
    if target == "codex":
        cdir = codex_dir(scope, project)
        print(f"{count} Codex custom agents (TOML) -> {os.path.join(cdir, 'agents')}")
        if codex_hooks_mode == "none":
            print("hooks: none written (--codex-hooks none) - no statistics from hooks, no RTK")
        else:
            written = install_codex_hooks(os.path.join(cdir, "hooks.json"), os.path.dirname(skills_dest), codex_hooks_mode, dry_run)
            print(f"hooks ({codex_hooks_mode}) -> {written}")
            print("  Codex runs a hook only after you trust it: open Codex and run /hooks (again after every reinstall that changes them).")

    # Templates the agents read/copy at run time (e.g. adr-template.md, er_template.py),
    # so that <jarvis-root>/agents/_templates/ resolves the same way as in the repository.
    templates_src = os.path.join(AGENTS_DIR, TEMPLATES_DIRNAME)
    if os.path.isdir(templates_src):
        templates_dest = os.path.join(agents_dest, TEMPLATES_DIRNAME)
        print(f"templates -> {templates_dest}")
        if not dry_run:
            shutil.copytree(templates_src, templates_dest, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    # Support documents (e.g. agents.md), at the same level as skills/ and agents/, so that
    # <skill-dir>/../../documents/ resolves the same way as in the repository. Only the top-level files: the
    # Portuguese translations in documents/pt-BR/ are for readers of the repository and are not cited at run time.
    if os.path.isdir(DOCUMENTS_DIR):
        for fname in sorted(os.listdir(DOCUMENTS_DIR)):
            if fname.endswith(".md"):
                with open(os.path.join(DOCUMENTS_DIR, fname), "r", encoding="utf-8") as f:
                    write_file(os.path.join(docs_dest, fname), f.read(), dry_run)
        print(f"documents -> {docs_dest}")

    # VERSION and CHANGELOG.md at the installation root (<base>), next to skills/ and agents/: jarvis_version.py reads <base>/VERSION.
    for fname in ROOT_FILES:
        src = os.path.join(ROOT, fname)
        if os.path.isfile(src):
            with open(src, "r", encoding="utf-8") as f:
                write_file(os.path.join(os.path.dirname(skills_dest), fname), f.read(), dry_run)
            print(f"{fname} -> {os.path.join(os.path.dirname(skills_dest), fname)}")

    # Scripts shared by the skills (validators, statistics, gates...): <base>/scripts.
    if os.path.isdir(SCRIPTS_DIR):
        dest = scripts_dest(target, scope, project)
        print(f"scripts -> {dest}")
        if not dry_run:
            shutil.copytree(SCRIPTS_DIR, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*SCRIPTS_IGNORE))

    # Scripts the agents run (e.g. setups/jira/jira.ps1), so that
    # <jarvis-root>/setups/ resolves the same way as in the repository.
    for name in RUNTIME_SETUPS:
        src = os.path.join(ROOT, "setups", name)
        if not os.path.isdir(src):
            continue
        dest = os.path.join(setups_dest, name)
        print(f"setup {name} -> {dest}")
        if not dry_run:
            shutil.copytree(src, dest, dirs_exist_ok=True)


def main(argv=None):
    p = argparse.ArgumentParser(description="Installs the Jarvis IA skills and agents in Claude Code, GitHub Copilot and/or OpenAI Codex.")
    p.add_argument("--target", choices=["claude", "copilot", "codex", "all"], required=True, help="Destination tool")
    p.add_argument("--codex-hooks", choices=["all", "stats", "none"], default="all",
                   help="Codex only: hooks written to hooks.json - all (statistics + RTK, default), stats (no RTK) or none")
    p.add_argument("--scope", choices=["project", "user"], default="project", help="Install in the project or in the user's directory (default: project)")
    p.add_argument("--project", default=".", help="Root of the destination project when --scope project (default: current directory)")
    p.add_argument("--dry-run", action="store_true", help="Shows what would be written, without writing")
    args = p.parse_args(argv)

    project = os.path.abspath(args.project)
    if args.scope == "project" and os.path.abspath(project) == ROOT:
        print("ERROR: --project points to the Jarvis IA repository itself; give the destination project.", file=sys.stderr)
        return 2
    targets = ["claude", "copilot", "codex"] if args.target == "all" else [args.target]
    for t in targets:
        install(t, args.scope, project, args.dry_run, args.codex_hooks)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
