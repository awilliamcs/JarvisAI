#!/usr/bin/env python3
"""
plugin_install.py - installs Jarvis IA in a directory of its own (install.project_dir) and registers it in Claude Code
(as a plugin of a local marketplace), in GitHub Copilot, in OpenAI Codex and/or in Google Antigravity.

Layout generated in <project_dir>:

  <project_dir>/
  ├── .claude-plugin/marketplace.json   # local marketplace "jarvis-local" with the plugin ./jarvis
  ├── jarvis/                           # the plugin: skills/, agents/, documents/, scripts/, setups/{jira,jarvis}, .claude-plugin/plugin.json
  ├── jarvis-copilot/                   # (copilot target) skills without hooks and agents in the .agent.md format
  ├── jarvis-codex/                     # (codex target) skills for Codex, agents, scripts + plugin.json and hooks/hooks.json
  ├── .agents/plugins/marketplace.json  # (codex target) local Codex marketplace with the plugin ./jarvis-codex
  ├── jarvis-antigravity/               # (antigravity target) skills for Antigravity, agents per category, scripts, documents
  ├── install.log                       # log of each run (the same lines shown in the terminal)
  └── .backup/                          # previous installations and legacy copies from ~/.claude, moved (never deleted)

Registration:
  claude  : claude plugin marketplace add <project_dir>  +  claude plugin install jarvis@jarvis-local --scope user
            (reinstalls when it already exists). The old install.py copies in ~/.claude (skills/jarvis*, agents/<categoria>,
            documents/, setups/{jira,jarvis}) are moved to <project_dir>/.backup/ - otherwise the skills would show up twice.
  copilot : junctions ~/.copilot/skills/<skill> -> <project_dir>/jarvis-copilot/skills/<skill> and the agents copied to
            ~/.copilot/agents/ (Copilot only reads files at the root of that folder).
  codex   : links (default) - junctions ~/.agents/skills/<skill>, ~/.agents/{scripts,documents,agents} and
            ~/.agents/setups/{jira,jarvis} -> <project_dir>/jarvis-codex, the custom agents (TOML) in ~/.codex/agents and
            the hooks merged into ~/.codex/hooks.json (~/.codex = $CODEX_HOME when set). plugin - no junction and no
            hooks.json: `codex plugin marketplace add <project_dir>` (the plugin carries skills and hooks; Codex plugins
            do not carry agents, so the TOML agents are written the same). The plugin form was written from the Codex
            documentation and has not been exercised against the tool. See documents/codex.md.
  antigravity: junctions ~/.gemini/config/skills/<skill>, ~/.gemini/config/{scripts,documents},
            ~/.gemini/config/setups/{jira,jarvis} and ~/.gemini/config/agents/<categoria> -> <project_dir>/jarvis-antigravity,
            one subagent file per agent copied to ~/.gemini/config/agents/<name>.md (Antigravity reads that folder one level
            deep) and the statistics hook merged into ~/.gemini/config/hooks.json. Always links: a native Antigravity plugin
            is not generated (see documents/antigravity.md).

Usage:
  python setups/plugin_install.py --project-dir C:\\Users\\voce\\source\\IA --target claude [--dry-run]

Uses only the standard library (plus the `claude` CLI on the PATH to register).
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import install as legacy  # noqa: E402 - reuses the conversions (Copilot frontmatter, hooks, placeholder)

ROOT = legacy.ROOT
PLUGIN_NAME = "jarvis"
MARKETPLACE_NAME = "jarvis-local"
COPILOT_DIRNAME = "jarvis-copilot"
CODEX_DIRNAME = "jarvis-codex"
CODEX_MARKETPLACE = os.path.join(".agents", "plugins", "marketplace.json")
ANTIGRAVITY_DIRNAME = "jarvis-antigravity"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "tests")
SCRIPTS_IGNORE = shutil.ignore_patterns(*legacy.SCRIPTS_IGNORE)


def _is_jarvis_scripts(path):
    """A copy of the Jarvis scripts folder (install.py copy mode) - not a folder of the user's that happens to be called scripts."""
    return all(os.path.isfile(os.path.join(path, n)) for n in ("stats.py", "jarvis_company.py", "run_gate.py"))


class Log:
    """Each step with the time, in the terminal and in <project_dir>/install.log."""

    def __init__(self, path=None):
        self.path = path
        self.n = 0

    def __call__(self, msg, level="INFO"):
        line = f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {level:<5} {msg}"
        print(line, flush=True)
        if self.path:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except OSError:
                pass

    def step(self, title):
        self.n += 1
        self(f"── step {self.n}: {title}")


def _count_files(path):
    return sum(len(files) for _, _, files in os.walk(path))


def _backup_dir(project_dir):
    d = os.path.join(project_dir, ".backup", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    return d


def _move(src, dst, log, dry_run):
    log(f"move {src} -> {dst}")
    if dry_run:
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(src, dst)


def _run(cmd, log, dry_run, check=True):
    log("run: " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    if dry_run:
        return 0, ""
    exe = shutil.which(cmd[0])
    if not exe:
        log(f"command not found on the PATH: {cmd[0]}", "ERROR")
        return 127, ""
    r = subprocess.run([exe] + cmd[1:], capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout + r.stderr).strip()
    for ln in out.splitlines():
        log(f"   {ln}")
    if r.returncode != 0:
        log(f"exited with {r.returncode}", "ERROR" if check else "WARN")
    return r.returncode, out


# --------------------------------------------------------------------------- building the plugin

def build_plugin(project_dir, log, dry_run, backup):
    root = os.path.join(project_dir, PLUGIN_NAME)
    log.step(f"build the plugin in {root}")
    if os.path.isdir(root):
        _move(root, os.path.join(backup, PLUGIN_NAME), log, dry_run)

    for skill in sorted(os.listdir(legacy.SKILLS_DIR)):
        src = os.path.join(legacy.SKILLS_DIR, skill)
        if not os.path.isfile(os.path.join(src, "SKILL.md")):
            continue
        dest = os.path.join(root, "skills", skill)
        log(f"skill {skill}: copy {src} -> {dest} (without tests/ and __pycache__)")
        if not dry_run:
            shutil.copytree(src, dest, ignore=IGNORE)
            skill_md = os.path.join(dest, "SKILL.md")
            with open(skill_md, encoding="utf-8") as f:
                text = f.read()
            n = text.count(legacy.BASE_PLACEHOLDER)
            with open(skill_md, "w", encoding="utf-8", newline="") as f:
                f.write(text.replace(legacy.BASE_PLACEHOLDER, root.replace("\\", "/")))
            log(f"skill {skill}: {_count_files(dest)} files; SKILL.md with {n} hook path(s) pointing to {root}")

    per_cat = {}
    for category, fname, path in legacy.iter_agents():
        dest = os.path.join(root, "agents", category, fname)
        per_cat[category] = per_cat.get(category, 0) + 1
        if not dry_run:
            # with the RTK hook in the frontmatter (install.AGENT_HOOKS): it applies in links mode, where the agents are
            # registered in ~/.claude/agents; as a plugin, Claude Code ignores it and the skills use the payload line
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(path, encoding="utf-8") as f:
                text = legacy.agent_md_for("claude", f.read(), root)
            with open(dest, "w", encoding="utf-8", newline="") as f:
                f.write(text)
    for category, n in sorted(per_cat.items()):
        log(f"agents/{category}: {n} file(s)")
    log(f"agents: RTK hook (rtk_bridge.py) in the frontmatter of each one, pointing to {root}")
    log(f"agents: {sum(per_cat.values())} in total -> {os.path.join(root, 'agents')}")

    templates = os.path.join(legacy.AGENTS_DIR, legacy.TEMPLATES_DIRNAME)
    if os.path.isdir(templates):
        log(f"agent templates -> {os.path.join(root, 'agents', legacy.TEMPLATES_DIRNAME)}")
        if not dry_run:
            shutil.copytree(templates, os.path.join(root, "agents", legacy.TEMPLATES_DIRNAME), ignore=IGNORE)
    if os.path.isdir(legacy.DOCUMENTS_DIR):
        log(f"documents -> {os.path.join(root, 'documents')}")
        if not dry_run:
            shutil.copytree(legacy.DOCUMENTS_DIR, os.path.join(root, "documents"), ignore=IGNORE)
    if os.path.isdir(legacy.SCRIPTS_DIR):
        log(f"scripts shared by the skills (without tests/) -> {os.path.join(root, 'scripts')}")
        if not dry_run:
            shutil.copytree(legacy.SCRIPTS_DIR, os.path.join(root, "scripts"), ignore=SCRIPTS_IGNORE)
    for name in legacy.ROOT_FILES:  # VERSION (read by jarvis_version.py at <base>/VERSION) and CHANGELOG.md
        src = os.path.join(ROOT, name)
        if os.path.isfile(src):
            log(f"{name} -> {os.path.join(root, name)}")
            if not dry_run:
                shutil.copy2(src, os.path.join(root, name))
    for name in legacy.RUNTIME_SETUPS:
        src = os.path.join(ROOT, "setups", name)
        if os.path.isdir(src):
            log(f"setups/{name} (used by the agents at run time) -> {os.path.join(root, 'setups', name)}")
            if not dry_run:
                shutil.copytree(src, os.path.join(root, "setups", name), ignore=IGNORE)

    with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    # Claude Code only discovers agents at the root of the plugin's agents/; ours live in agents/<categoria>/ (the paths
    # cited by the skills depend on that), so the manifest lists each file.
    manifest["agents"] = [f"./agents/{c}/{f}" for c, f, _ in legacy.iter_agents()]
    log(f"manifest: {len(manifest['agents'])} agents declared in `agents` (subfolders per category)")
    log(f"plugin manifest: {manifest['name']} {manifest.get('version', '')} -> {os.path.join(root, '.claude-plugin', 'plugin.json')}")
    if not dry_run:
        os.makedirs(os.path.join(root, ".claude-plugin"), exist_ok=True)
        with open(os.path.join(root, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
            f.write("\n")

    market = {
        "name": MARKETPLACE_NAME,
        "owner": {"name": manifest.get("author", {}).get("name", "Jarvis IA")},
        "description": "Local Jarvis IA marketplace, generated by the setup from the source code (setups/plugin_install.py).",
        "plugins": [{"name": manifest["name"], "source": f"./{PLUGIN_NAME}", "description": manifest.get("description", ""),
                     "version": manifest.get("version", "1.0.0")}],
    }
    mpath = os.path.join(project_dir, ".claude-plugin", "marketplace.json")
    log(f"local marketplace '{MARKETPLACE_NAME}' -> {mpath}")
    if not dry_run:
        os.makedirs(os.path.dirname(mpath), exist_ok=True)
        with open(mpath, "w", encoding="utf-8") as f:
            json.dump(market, f, ensure_ascii=False, indent=2)
            f.write("\n")
        log(f"plugin built: {_count_files(root)} files in {root}")
    return root, manifest


# --------------------------------------------------------------------------- Claude Code

def _is_link(p):
    """Junction (Windows) or symbolic link: it points to the installation; removing it deletes nothing at the target."""
    return os.path.islink(p) or bool(getattr(os.path, "isjunction", lambda _p: False)(p))


def _unlink(p, log, dry_run):
    log(f"remove the previous junction {p} (only the link; the files stay in the installation directory)")
    if not dry_run:
        if os.path.islink(p):
            os.unlink(p)
        else:
            os.rmdir(p)


def move_legacy_claude(log, dry_run, backup):
    """The install.py copies in ~/.claude (only the names that come from this repository) go to the backup; junctions of a
    previous installation are only removed (recreated right after)."""
    log.step("remove the previous installation in ~/.claude (copies go to the backup; junctions are recreated)")
    home = os.path.join(os.path.expanduser("~"), ".claude")
    dest = os.path.join(backup, "legacy-claude")
    found = 0
    links = [os.path.join(home, "skills", sk) for sk in os.listdir(legacy.SKILLS_DIR)]
    links += [os.path.join(home, "agents", c) for c in {c for c, _, _ in legacy.iter_agents()} | {legacy.TEMPLATES_DIRNAME}]
    links += [os.path.join(home, "documents"), os.path.join(home, "scripts")] + [os.path.join(home, "setups", n) for n in legacy.RUNTIME_SETUPS]
    for lp in sorted(links):
        if _is_link(lp):
            _unlink(lp, log, dry_run)
    # Junctions of skills this repository no longer has (renamed or removed) are dangling once build_plugin moved the
    # previous installation to the backup: they go too (nothing exists at the target any more).
    sk_home = os.path.join(home, "skills")
    for sk in (sorted(os.listdir(sk_home)) if os.path.isdir(sk_home) else []):
        lp = os.path.join(sk_home, sk)
        if _is_link(lp) and not os.path.isdir(lp):
            log(f"skill {sk}: junction of a skill this version no longer has (dangling) - removed")
            _unlink(lp, log, dry_run)
    for skill in sorted(os.listdir(legacy.SKILLS_DIR)):
        p = os.path.join(home, "skills", skill)
        if os.path.isdir(p) and not _is_link(p):
            _move(p, os.path.join(dest, "skills", skill), log, dry_run)
            found += 1
    cats = {c for c, _, _ in legacy.iter_agents()} | {legacy.TEMPLATES_DIRNAME}
    repo_agents = {(c, f) for c, f, _ in legacy.iter_agents()}
    for cat in sorted(cats):
        cdir = os.path.join(home, "agents", cat)
        if not os.path.isdir(cdir) or _is_link(cdir):
            continue
        if cat == legacy.TEMPLATES_DIRNAME:
            _move(cdir, os.path.join(dest, "agents", cat), log, dry_run)
            found += 1
            continue
        for fname in sorted(os.listdir(cdir)):
            if (cat, fname) in repo_agents:
                _move(os.path.join(cdir, fname), os.path.join(dest, "agents", cat, fname), log, dry_run)
                found += 1
            else:
                log(f"kept (not a Jarvis file): {os.path.join(cdir, fname)}", "WARN")
        if not dry_run and os.path.isdir(cdir) and not os.listdir(cdir):
            os.rmdir(cdir)
            log(f"empty folder removed: {cdir}")
    if os.path.isdir(legacy.DOCUMENTS_DIR):
        for fname in sorted(os.listdir(legacy.DOCUMENTS_DIR)):
            p = os.path.join(home, "documents", fname)
            if os.path.isfile(p) and not _is_link(os.path.join(home, "documents")):
                _move(p, os.path.join(dest, "documents", fname), log, dry_run)
                found += 1
    for name in legacy.RUNTIME_SETUPS:
        p = os.path.join(home, "setups", name)
        if os.path.isdir(p) and not _is_link(p):
            _move(p, os.path.join(dest, "setups", name), log, dry_run)
            found += 1
    p = os.path.join(home, "scripts")
    if os.path.isdir(p) and not _is_link(p) and _is_jarvis_scripts(p):
        _move(p, os.path.join(dest, "scripts"), log, dry_run)
        found += 1
    for d in (os.path.join(home, "documents"), os.path.join(home, "setups")):
        if not dry_run and os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
            log(f"empty folder removed: {d}")
    log(f"{found} item(s) of the previous installation moved to {dest}" if found else "no previous copy in ~/.claude")


def unregister_plugin(log, dry_run):
    """Links mode: the jarvis@jarvis-local plugin is removed (otherwise skills and agents would show up twice, with and without `jarvis:`)."""
    log.step("remove the registration as a plugin (the plugin prefixes the names with `jarvis:`)")
    ref = f"{PLUGIN_NAME}@{MARKETPLACE_NAME}"
    _, out = _run(["claude", "plugin", "list"], log, dry_run, check=False)
    if ref in out:
        _run(["claude", "plugin", "uninstall", ref], log, dry_run, check=False)
    else:
        log(f"{ref} is not installed")
    _, out = _run(["claude", "plugin", "marketplace", "list"], log, dry_run, check=False)
    if MARKETPLACE_NAME in out:
        _run(["claude", "plugin", "marketplace", "remove", MARKETPLACE_NAME], log, dry_run, check=False)


def register_links(project_dir, log, dry_run):
    """Junctions in ~/.claude pointing to <project_dir>/jarvis: skills with the plain name (/jarvis, /jarvis-dev, /jarvis-docs), agents
    per category, documents/, scripts/ and setups/{jira,jarvis} (the relative paths of the skills resolve the same way as in the repository)."""
    log.step("register in Claude Code through junctions in ~/.claude (names without a prefix: /jarvis, /jarvis-dev, /jarvis-docs)")
    root = os.path.join(project_dir, PLUGIN_NAME)
    home = os.path.join(os.path.expanduser("~"), ".claude")
    skills = sorted(sk for sk in os.listdir(legacy.SKILLS_DIR) if os.path.isfile(os.path.join(legacy.SKILLS_DIR, sk, "SKILL.md")))
    pairs = [(os.path.join(home, "skills", sk), os.path.join(root, "skills", sk)) for sk in skills]
    pairs += [(os.path.join(home, "agents", c), os.path.join(root, "agents", c))
              for c in sorted({c for c, _, _ in legacy.iter_agents()} | {legacy.TEMPLATES_DIRNAME})]
    pairs += [(os.path.join(home, "setups", n), os.path.join(root, "setups", n)) for n in legacy.RUNTIME_SETUPS]
    docs = os.path.join(home, "documents")
    if os.path.isdir(docs) and not _is_link(docs) and os.listdir(docs):
        log(f"{docs} already exists with other files: the Jarvis documents were not linked", "WARN")
    else:
        if os.path.isdir(docs) and not _is_link(docs) and not dry_run:
            os.rmdir(docs)
        pairs.append((docs, os.path.join(root, "documents")))
    ok = True
    scripts = os.path.join(home, "scripts")
    if os.path.isdir(scripts) and not _is_link(scripts) and os.listdir(scripts):
        # the skills' hooks still find the scripts through __JARVIS_BASE__, but the commands of the skills
        # (<skill-dir>/../../scripts) would not: say so instead of mixing files into a folder of the user's
        log(f"{scripts} already exists with other files: the Jarvis scripts were not linked - move that folder and run the setup again", "ERROR")
        ok = False
    else:
        if os.path.isdir(scripts) and not _is_link(scripts) and not dry_run:
            os.rmdir(scripts)
        pairs.append((scripts, os.path.join(root, "scripts")))
    for link, target in pairs:
        if os.path.lexists(link):
            if _is_link(link):
                _unlink(link, log, dry_run)
            else:
                log(f"already exists and is not a junction, kept: {link}", "ERROR")
                ok = False
                continue
        if not dry_run:
            os.makedirs(os.path.dirname(link), exist_ok=True)
        ok = _junction(link, target, log, dry_run) and ok
    log(f"Claude Code: {len(pairs)} junctions to {root} (takes effect in new sessions)" if ok else "Claude Code: failed to create junctions",
        "INFO" if ok else "ERROR")
    return ok


def register_claude(project_dir, scope, log, dry_run):
    log.step("register in Claude Code (local marketplace + plugin)")
    _run(["claude", "plugin", "validate", project_dir], log, dry_run, check=False)
    rc, out = _run(["claude", "plugin", "marketplace", "list"], log, dry_run, check=False)
    if MARKETPLACE_NAME in out:
        rc, _ = _run(["claude", "plugin", "marketplace", "update", MARKETPLACE_NAME], log, dry_run)
    else:
        rc, _ = _run(["claude", "plugin", "marketplace", "add", project_dir], log, dry_run)
    if rc != 0:
        return False
    ref = f"{PLUGIN_NAME}@{MARKETPLACE_NAME}"
    _, out = _run(["claude", "plugin", "list"], log, dry_run, check=False)
    if ref in out:
        log(f"{ref} already installed: reinstalling to pick up the new version")
        _run(["claude", "plugin", "uninstall", ref], log, dry_run, check=False)
    rc, _ = _run(["claude", "plugin", "install", ref, "--scope", scope], log, dry_run)
    if rc != 0:
        return False
    _run(["claude", "plugin", "details", ref], log, dry_run, check=False)
    log(f"Claude Code: {ref} registered from {project_dir} (takes effect in new sessions)")
    return True


# --------------------------------------------------------------------------- Copilot

def _junction(link, target, log, dry_run):
    log(f"junction {link} -> {target}")
    if dry_run:
        return True
    if os.name == "nt":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, text=True)
        if r.returncode != 0:
            log((r.stdout + r.stderr).strip(), "ERROR")
            return False
        return True
    os.symlink(target, link, target_is_directory=True)
    return True


def install_copilot(project_dir, log, dry_run, backup):
    log.step("build and register in GitHub Copilot")
    croot = os.path.join(project_dir, COPILOT_DIRNAME)
    if os.path.isdir(croot):
        _move(croot, os.path.join(backup, COPILOT_DIRNAME), log, dry_run)
    home = os.path.join(os.path.expanduser("~"), ".copilot")
    ok = True
    for skill in sorted(os.listdir(legacy.SKILLS_DIR)):
        src = os.path.join(legacy.SKILLS_DIR, skill)
        if not os.path.isfile(os.path.join(src, "SKILL.md")):
            continue
        dest = os.path.join(croot, "skills", skill)
        log(f"skill {skill} (without the hooks: block, which Copilot does not run) -> {dest}")
        if not dry_run:
            shutil.copytree(src, dest, ignore=IGNORE)
            skill_md = os.path.join(dest, "SKILL.md")
            with open(skill_md, encoding="utf-8") as f:
                text = f.read()
            with open(skill_md, "w", encoding="utf-8", newline="") as f:
                f.write(legacy.to_copilot_skill(text, skill))
        link = os.path.join(home, "skills", skill)
        if os.path.lexists(link):
            _move(link, os.path.join(backup, "legacy-copilot", "skills", skill), log, dry_run)
        if not dry_run:
            os.makedirs(os.path.dirname(link), exist_ok=True)
        ok = _junction(link, dest, log, dry_run) and ok
    n = 0
    for category, fname, path in legacy.iter_agents():
        with open(path, encoding="utf-8") as f:
            text = legacy.agent_md_for("copilot", f.read(), croot)
        dest = os.path.join(home, "agents", fname[:-3] + ".agent.md")
        if not dry_run:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        n += 1
    log(f"{n} agents converted to .agent.md -> {os.path.join(home, 'agents')}")
    # the skills cite <skill-dir>/../../agents/<categoria>/<agente>.md: the same tree next to them
    log(f"agents per category (paths cited by the skills) -> {os.path.join(croot, 'agents')}")
    if not dry_run:
        shutil.copytree(legacy.AGENTS_DIR, os.path.join(croot, "agents"), ignore=IGNORE)
    if os.path.isdir(legacy.SCRIPTS_DIR):
        log(f"scripts shared by the skills -> {os.path.join(croot, 'scripts')}")
        if not dry_run:
            shutil.copytree(legacy.SCRIPTS_DIR, os.path.join(croot, "scripts"), ignore=SCRIPTS_IGNORE)
    for sub, src in (("documents", legacy.DOCUMENTS_DIR),) + tuple(("setups/" + s, os.path.join(ROOT, "setups", s)) for s in legacy.RUNTIME_SETUPS):
        if os.path.isdir(src):
            log(f"{sub} -> {os.path.join(croot, sub)}")
            if not dry_run:
                shutil.copytree(src, os.path.join(croot, *sub.split("/")), ignore=IGNORE)
    log("Copilot: skills linked by junction to the installation directory; agents in ~/.copilot/agents" if ok else "Copilot: failed to create junctions", "INFO" if ok else "ERROR")
    return ok


# --------------------------------------------------------------------------- Codex

def codex_plugin_hooks():
    """hooks/hooks.json of the Codex plugin: the same hooks of install.codex_hooks, with the scripts at ${PLUGIN_ROOT}."""
    def handler(script, **extra):
        return dict({"type": "command", "command": f'python3 "${{PLUGIN_ROOT}}/scripts/{script}" hook codex',
                     "commandWindows": f'python "${{PLUGIN_ROOT}}/scripts/{script}" hook codex'}, **extra)
    hooks = {"PreToolUse": [{"matcher": "Bash", "hooks": [handler("rtk_bridge.py", timeout=5), handler("git_guard.py", timeout=10)]}]}
    for event in legacy.CODEX_STATS_EVENTS:
        group = {"hooks": [handler("stats.py", timeout=30, **{"async": True})]}
        hooks[event] = [dict({"matcher": "Bash"}, **group)] if event == "PostToolUse" else [group]
    return {"hooks": hooks}


def build_codex(project_dir, log, dry_run, backup):
    """<project_dir>/jarvis-codex: skills converted for Codex, agents (Markdown per category), scripts, documents,
    setups and the plugin files (plugin.json, .codex-plugin/plugin.json, hooks/hooks.json) + the local marketplace."""
    croot = os.path.join(project_dir, CODEX_DIRNAME)
    log.step(f"build the Codex installation in {croot}")
    if os.path.isdir(croot):
        _move(croot, os.path.join(backup, CODEX_DIRNAME), log, dry_run)
    for skill in sorted(os.listdir(legacy.SKILLS_DIR)):
        src = os.path.join(legacy.SKILLS_DIR, skill)
        if not os.path.isfile(os.path.join(src, "SKILL.md")):
            continue
        dest = os.path.join(croot, "skills", skill)
        log(f"skill {skill} (frontmatter of name + description, Codex notes after the title) -> {dest}")
        if not dry_run:
            shutil.copytree(src, dest, ignore=IGNORE)
            skill_md = os.path.join(dest, "SKILL.md")
            with open(skill_md, encoding="utf-8") as f:
                text = f.read()
            with open(skill_md, "w", encoding="utf-8", newline="") as f:
                f.write(legacy.to_codex_skill(text, skill))
    n = 0
    for category, fname, path in legacy.iter_agents():
        n += 1
        if not dry_run:
            dest = os.path.join(croot, "agents", category, fname)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(path, encoding="utf-8") as f:
                text = legacy.strip_hooks(f.read())
            with open(dest, "w", encoding="utf-8", newline="") as f:
                f.write(text)
    log(f"agents: {n} Markdown files per category (the paths the skills cite) -> {os.path.join(croot, 'agents')}")
    templates = os.path.join(legacy.AGENTS_DIR, legacy.TEMPLATES_DIRNAME)
    if os.path.isdir(templates) and not dry_run:
        shutil.copytree(templates, os.path.join(croot, "agents", legacy.TEMPLATES_DIRNAME), ignore=IGNORE)
    if os.path.isdir(legacy.SCRIPTS_DIR):
        log(f"scripts shared by the skills -> {os.path.join(croot, 'scripts')}")
        if not dry_run:
            shutil.copytree(legacy.SCRIPTS_DIR, os.path.join(croot, "scripts"), ignore=SCRIPTS_IGNORE)
    for sub, src in (("documents", legacy.DOCUMENTS_DIR),) + tuple(("setups/" + s, os.path.join(ROOT, "setups", s)) for s in legacy.RUNTIME_SETUPS):
        if os.path.isdir(src):
            log(f"{sub} -> {os.path.join(croot, sub)}")
            if not dry_run:
                shutil.copytree(src, os.path.join(croot, *sub.split("/")), ignore=IGNORE)
    for name in legacy.ROOT_FILES:
        src = os.path.join(ROOT, name)
        if os.path.isfile(src) and not dry_run:
            shutil.copy2(src, os.path.join(croot, name))

    with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
        base = json.load(f)
    manifest = {"$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"}
    manifest.update({k: base[k] for k in ("name", "version", "description", "author", "license", "keywords") if k in base})
    manifest["extensions"] = {"com.openai": {"hooks": "./hooks/hooks.json",
                                              "interface": {"displayName": "Jarvis IA", "shortDescription": base.get("description", "")[:120]}}}
    compat = dict({k: v for k, v in manifest.items() if k not in ("$schema", "extensions")}, skills="./skills/", hooks="./hooks/hooks.json")
    market = {"name": MARKETPLACE_NAME, "interface": {"displayName": "Jarvis IA (local)"},
              "plugins": [{"name": manifest["name"], "source": {"source": "local", "path": f"./{CODEX_DIRNAME}"},
                           "policy": {"installation": "AVAILABLE"}, "category": "Developer Tools"}]}
    files = ((os.path.join(croot, "plugin.json"), manifest), (os.path.join(croot, ".codex-plugin", "plugin.json"), compat),
             (os.path.join(croot, "hooks", "hooks.json"), codex_plugin_hooks()), (os.path.join(project_dir, CODEX_MARKETPLACE), market))
    for path, data in files:
        log(f"Codex plugin file -> {path}")
        if not dry_run:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.write("\n")
    return croot


def write_codex_agents(log, dry_run):
    """The custom agents (TOML) in <codex home>/agents: one file per agent, overwritten; other files stay."""
    dest_dir = os.path.join(legacy.codex_home(), "agents")
    n = 0
    for _category, fname, path in legacy.iter_agents():
        with open(path, encoding="utf-8") as f:
            name, toml = legacy.to_codex_agent(f.read(), fname[:-3])
        n += 1
        if not dry_run:
            os.makedirs(dest_dir, exist_ok=True)
            with open(os.path.join(dest_dir, name + ".toml"), "w", encoding="utf-8", newline="") as f:
                f.write(toml)
    log(f"{n} Codex custom agents (TOML: name, description, developer_instructions) -> {dest_dir}")


def register_codex_links(croot, log, dry_run):
    """Junctions in ~/.agents pointing to <project_dir>/jarvis-codex: the skills and, next to them, scripts/, documents/,
    agents/ and setups/{jira,jarvis} (the skills resolve <skill-dir>/../.. through the junction, to ~/.agents)."""
    home = os.path.join(os.path.expanduser("~"), ".agents")
    skills = sorted(sk for sk in os.listdir(legacy.SKILLS_DIR) if os.path.isfile(os.path.join(legacy.SKILLS_DIR, sk, "SKILL.md")))
    pairs = [(os.path.join(home, "skills", sk), os.path.join(croot, "skills", sk)) for sk in skills]
    pairs += [(os.path.join(home, name), os.path.join(croot, name)) for name in ("scripts", "documents", "agents")]
    pairs += [(os.path.join(home, "setups", n), os.path.join(croot, "setups", n)) for n in legacy.RUNTIME_SETUPS]
    return register_junctions(pairs, log, dry_run)


def register_junctions(pairs, log, dry_run):
    """Junction link -> target for each pair; a previous junction is replaced, an empty folder removed, anything else kept
    (ERROR: the user moves it and runs the setup again)."""
    ok = True
    for link, target in ((os.path.normpath(a), os.path.normpath(b)) for a, b in pairs):  # mklink takes "/" as an option
        if os.path.lexists(link):
            if _is_link(link):
                _unlink(link, log, dry_run)
            elif os.path.isdir(link) and not os.listdir(link):
                if not dry_run:
                    os.rmdir(link)
            else:
                log(f"already exists and is not a junction, kept: {link} - move it and run the setup again", "ERROR")
                ok = False
                continue
        if not dry_run:
            os.makedirs(os.path.dirname(link), exist_ok=True)
        ok = _junction(link, target, log, dry_run) and ok
    return ok


def install_codex(project_dir, log, dry_run, backup, mode="links", hooks_mode="all"):
    croot = build_codex(project_dir, log, dry_run, backup)
    log.step(f"register in OpenAI Codex ({mode})")
    write_codex_agents(log, dry_run)
    if mode == "plugin":
        log("plugin mode: written from the Codex documentation, not exercised against the tool", "WARN")
        if shutil.which("codex"):
            rc, _ = _run(["codex", "plugin", "marketplace", "add", project_dir], log, dry_run, check=False)
            log(f"then, in Codex: /plugins -> install {PLUGIN_NAME} from {MARKETPLACE_NAME}, and /hooks to trust its hooks")
            return rc == 0
        log(f"codex is not on the PATH: run `codex plugin marketplace add {project_dir}` yourself, then /plugins and /hooks in Codex", "WARN")
        return True
    ok = register_codex_links(croot, log, dry_run)
    if hooks_mode == "none":
        log("hooks: none written (codex hooks = none) - no statistics from hooks, no RTK")
    else:
        path = os.path.join(legacy.codex_home(), "hooks.json")
        if dry_run:
            log(f"hooks ({hooks_mode}) -> {path}")
        else:
            log(f"hooks ({hooks_mode}) -> {legacy.install_codex_hooks(path, croot, hooks_mode, dry_run)} (merged; the previous file is backed up)")
        log("Codex runs a hook only after you trust it: open Codex and run /hooks (again after a reinstall that changes them)")
    log("Codex: skills in ~/.agents/skills ($jarvis, $jarvis-dev, $jarvis-docs, $jarvis-sdlc); takes effect in new sessions" if ok
        else "Codex: failed to create junctions", "INFO" if ok else "ERROR")
    return ok


# --------------------------------------------------------------------------- Google Antigravity

def build_antigravity(project_dir, log, dry_run, backup):
    """<project_dir>/jarvis-antigravity: skills converted for Antigravity, agents (Markdown per category, the paths the
    skills cite), templates, scripts, documents, setups and the root files."""
    croot = os.path.join(project_dir, ANTIGRAVITY_DIRNAME)
    log.step(f"build the Antigravity installation in {croot}")
    if os.path.isdir(croot):
        _move(croot, os.path.join(backup, ANTIGRAVITY_DIRNAME), log, dry_run)
    for skill in sorted(os.listdir(legacy.SKILLS_DIR)):
        src = os.path.join(legacy.SKILLS_DIR, skill)
        if not os.path.isfile(os.path.join(src, "SKILL.md")):
            continue
        dest = os.path.join(croot, "skills", skill)
        log(f"skill {skill} (frontmatter of name + description, Antigravity notes after the title) -> {dest}")
        if not dry_run:
            shutil.copytree(src, dest, ignore=IGNORE)
            skill_md = os.path.join(dest, "SKILL.md")
            with open(skill_md, encoding="utf-8") as f:
                text = f.read()
            with open(skill_md, "w", encoding="utf-8", newline="") as f:
                f.write(legacy.to_agents_skill(text, skill, ["antigravity"]))
    n = 0
    for category, fname, path in legacy.iter_agents():
        n += 1
        if not dry_run:
            dest = os.path.join(croot, "agents", category, fname)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(path, encoding="utf-8") as f:
                text = legacy.strip_hooks(f.read())
            with open(dest, "w", encoding="utf-8", newline="") as f:
                f.write(text)
    log(f"agents: {n} Markdown files per category (the paths the skills cite) -> {os.path.join(croot, 'agents')}")
    templates = os.path.join(legacy.AGENTS_DIR, legacy.TEMPLATES_DIRNAME)
    if os.path.isdir(templates) and not dry_run:
        shutil.copytree(templates, os.path.join(croot, "agents", legacy.TEMPLATES_DIRNAME), ignore=IGNORE)
    if os.path.isdir(legacy.SCRIPTS_DIR):
        log(f"scripts shared by the skills -> {os.path.join(croot, 'scripts')}")
        if not dry_run:
            shutil.copytree(legacy.SCRIPTS_DIR, os.path.join(croot, "scripts"), ignore=SCRIPTS_IGNORE)
    for sub, src in (("documents", legacy.DOCUMENTS_DIR),) + tuple(("setups/" + s, os.path.join(ROOT, "setups", s)) for s in legacy.RUNTIME_SETUPS):
        if os.path.isdir(src):
            log(f"{sub} -> {os.path.join(croot, sub)}")
            if not dry_run:
                shutil.copytree(src, os.path.join(croot, *sub.split("/")), ignore=IGNORE)
    for name in legacy.ROOT_FILES:
        src = os.path.join(ROOT, name)
        if os.path.isfile(src) and not dry_run:
            shutil.copy2(src, os.path.join(croot, name))
    return croot


def install_antigravity(project_dir, log, dry_run, backup, hooks_mode="stats"):
    problems = legacy.check_antigravity_agents()
    if problems:
        log("Antigravity: " + "; ".join(problems) + " - map the tool in ANTIGRAVITY_TOOLS (setups/install.py)", "ERROR")
        return False
    croot = build_antigravity(project_dir, log, dry_run, backup)
    home = legacy.antigravity_base("user", None)
    log.step(f"register in Google Antigravity ({home})")
    skills = sorted(sk for sk in os.listdir(legacy.SKILLS_DIR) if os.path.isfile(os.path.join(legacy.SKILLS_DIR, sk, "SKILL.md")))
    categories = sorted({c for c, _f, _p in legacy.iter_agents()} | ({legacy.TEMPLATES_DIRNAME} if os.path.isdir(
        os.path.join(legacy.AGENTS_DIR, legacy.TEMPLATES_DIRNAME)) else set()))
    pairs = [(os.path.join(home, "skills", sk), os.path.join(croot, "skills", sk)) for sk in skills]
    pairs += [(os.path.join(home, name), os.path.join(croot, name)) for name in ("scripts", "documents")]
    pairs += [(os.path.join(home, "setups", n), os.path.join(croot, "setups", n)) for n in legacy.RUNTIME_SETUPS]
    pairs += [(os.path.join(home, "agents", c), os.path.join(croot, "agents", c)) for c in categories]
    ok = register_junctions(pairs, log, dry_run)
    n = 0
    for _category, fname, path in legacy.iter_agents():
        with open(path, encoding="utf-8") as f:
            name, md = legacy.to_antigravity_agent(f.read(), fname[:-3])
        n += 1
        if not dry_run:
            dest = os.path.join(home, "agents", name + ".md")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8", newline="") as f:
                f.write(md)
    log(f"{n} Antigravity subagents -> {os.path.join(home, 'agents')}/<name>.md")
    for name in legacy.ROOT_FILES:
        src = os.path.join(croot, name)
        if not dry_run and os.path.isfile(src):
            shutil.copy2(src, os.path.join(home, name))
    if hooks_mode == "none":
        log("hooks: none written (antigravity hooks = none) - no statistics from hooks")
    else:
        path = os.path.join(home, "hooks.json")
        written = path if dry_run else legacy.install_antigravity_hooks(path, home, hooks_mode, dry_run)
        log(f"hooks ({hooks_mode}) -> {written} (merged; the previous file is backed up)")
    log("Antigravity: skills in ~/.gemini/config/skills (/jarvis, /jarvis-dev, /jarvis-docs, /jarvis-sdlc); takes effect in new "
        "conversations" if ok else "Antigravity: failed to create junctions", "INFO" if ok else "ERROR")
    return ok


# --------------------------------------------------------------------------- entry point

def run(project_dir, targets, scope="user", dry_run=False, mode="links", codex_hooks="all", antigravity_hooks="stats"):
    project_dir = os.path.abspath(os.path.expanduser(project_dir))
    if os.path.normcase(project_dir) == os.path.normcase(ROOT):
        print("ERROR: install.project_dir points to the Jarvis source code; use another directory.", file=sys.stderr)
        return 2
    log = Log(None if dry_run else os.path.join(project_dir, "install.log"))
    if not dry_run:
        os.makedirs(project_dir, exist_ok=True)
    backup = _backup_dir(project_dir)
    log(f"=== Jarvis IA installation {'(dry run) ' if dry_run else ''}- source {ROOT} -> destination {project_dir}; target(s): {', '.join(targets)}; scope {scope}; registration {mode}")
    log(f"backup of this run (if there is anything to move): {backup}")
    ok = True
    if "claude" in targets:
        build_plugin(project_dir, log, dry_run, backup)
        move_legacy_claude(log, dry_run, backup)
        if mode == "plugin":
            ok = register_claude(project_dir, scope, log, dry_run) and ok
        else:
            unregister_plugin(log, dry_run)
            ok = register_links(project_dir, log, dry_run) and ok
    if "copilot" in targets:
        ok = install_copilot(project_dir, log, dry_run, backup) and ok
    if "codex" in targets:
        ok = install_codex(project_dir, log, dry_run, backup, mode, codex_hooks) and ok
    if "antigravity" in targets:
        ok = install_antigravity(project_dir, log, dry_run, backup, antigravity_hooks) and ok
    log("=== done" if ok else "=== done with errors (see the ERROR lines above)", "INFO" if ok else "ERROR")
    return 0 if ok else 1


def main(argv=None):
    p = argparse.ArgumentParser(description="Installs Jarvis IA in install.project_dir and registers it in Claude Code / Copilot / Codex / Antigravity.")
    p.add_argument("--project-dir", required=True, help="installation directory (install.project_dir)")
    p.add_argument("--target", choices=list(legacy.TARGETS) + ["all"], required=True)
    p.add_argument("--codex-hooks", choices=["all", "stats", "none"], default="all",
                   help="Codex, links mode: hooks written to hooks.json - all (statistics + RTK), stats or none")
    p.add_argument("--antigravity-hooks", choices=["stats", "none"], default="stats",
                   help="Antigravity: hook written to ~/.gemini/config/hooks.json - stats (statistics) or none")
    p.add_argument("--scope", choices=["user", "project", "local"], default="user", help="scope of `claude plugin install`")
    p.add_argument("--mode", choices=["links", "plugin"], default="links",
                   help="links (default): junctions in ~/.claude, names /jarvis, /jarvis-dev and /jarvis-docs; plugin: local marketplace, names /jarvis:jarvis")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    return run(a.project_dir, list(legacy.TARGETS) if a.target == "all" else [a.target], a.scope, a.dry_run, a.mode,
               a.codex_hooks, a.antigravity_hooks)


if __name__ == "__main__":
    sys.exit(main())
