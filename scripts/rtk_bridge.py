#!/usr/bin/env python3
"""
rtk_bridge.py - bridge between Jarvis IA and RTK (Rust Token Killer, https://github.com/rtk-ai/rtk).

RTK is a command line proxy that filters and summarizes the output of commands (git, grep, find, tests, builds)
before it reaches the context of the LLM. Jarvis uses it only when the `rtk` block of the configuration file is
on AND the executable exists:

  "rtk": {
    "enabled": true,                     # turns the use of RTK by the jarvis and jarvis-dev skills on/off
    "exclude": ["git diff", "git show"], # commands that NEVER go through RTK (the reviewers read the whole diff)
    "skip_permission_modes": null        # session modes in which the hook does not rewrite; null = ["auto"]
  }

Without the block, RTK stays off. Turn on/off: `python setups/setup.py --enable rtk` / `--disable rtk`.
JARVIS_RTK=0 turns it off at once (overrides the file); JARVIS_RTK_BIN points to another executable.

Subcommands:
  status [--json]          state: active (version) | disabled in the configuration | not installed. Exits with 0 if active, 3 if not.
                           Active: the label also says how the SUBAGENTS get RTK - "agents: hook" (the installed agents carry
                           the hook in the frontmatter: nothing to add to the payload) or "agents: payload line" (plugin
                           installation, where Claude Code ignores hooks of agents: the RTK line of delegation.md goes into the payload).
  hook [codex]             PreToolUse (Bash/PowerShell) of the skills: passes the payload on to `rtk hook claude` (`hook codex`,
                           from Codex's hooks.json: to `rtk hook codex`, whose answer also carries the `allow` Codex
                           requires to accept a rewritten command), which returns
                           the rewritten command (updatedInput). Silent and with exit 0 in every case other than a rewrite:
                           RTK off or missing, command in the `exclude` list, command already with `rtk`, session in a
                           permission mode of `skip_permission_modes` (default: auto - Claude Code's auto mode refuses
                           to review a command changed by a hook, so every rewrite would be a blocked call), error, timeout.
  gain [--root <repo>]     `rtk gain -p -f json` run in the repository folder: totals of the project (JSON). Exits with 3 if
                           RTK is off or missing.
  quiet                    turns on `suppress_hook_warning` in RTK's own config.toml (backup first): without it, every
                           command through RTK prints "No hook installed - run rtk init -g" into the context, and Jarvis
                           deliberately does not use `rtk init -g` (global hook). Called by `setup.py --enable rtk`.

The savings per execution of jarvis-dev (dashboard, statistics.*) are the difference between two readings of `gain`:
one when the execution opens and another when it ends (stats.py).
"""

import json
import os
import re
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DEFAULT_EXCLUDE = ["git diff", "git show"]
DEFAULT_SKIP_MODES = ["auto"]
# oversized_excluded: outputs above the agent cap (~30k chars) that `rtk gain` leaves out of the totals (savings underestimated)
SUMMARY_KEYS = ("total_commands", "total_input", "total_output", "total_saved", "total_time_ms", "oversized_excluded")
# The installer (setups/install.py, AGENT_HOOKS) puts this hook in the frontmatter of the agents.
AGENT_HOOK_MARK = '/scripts/rtk_bridge.py"'  # <base>/scripts/rtk_bridge.py (also matches the pre-1.19 <base>/skills/<skill>/scripts/)
PROBE_AGENT = os.path.join("tools", "verifier.md")
HOOK_TIMEOUT_S = 3
CHAIN_RE = re.compile(r"&&|\|\||[;|&\n]")
_VERSION_RE = re.compile(r"(\d+\.\d+(?:\.\d+)?)")
# Windows: `rtk` is a console program; called from a process without a console (e.g. the dashboard), it would open a
# window that flashes. CREATE_NO_WINDOW makes it run without a window. On other systems, no extra argument.
NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}


def normalize_rtk(block):
    """`rtk` block of the root of the configuration file, normalized. No block = off."""
    b = block if isinstance(block, dict) else {}
    exclude = b.get("exclude")
    if not isinstance(exclude, list):
        exclude = list(DEFAULT_EXCLUDE)
    skip = b.get("skip_permission_modes")
    if not isinstance(skip, list):
        skip = list(DEFAULT_SKIP_MODES)
    return {"enabled": b.get("enabled") is True,
            "exclude": [str(x).strip() for x in exclude if str(x).strip()],
            "skip_permission_modes": [str(x).strip().lower() for x in skip if str(x).strip()],
            "configured": isinstance(block, dict)}


def load_rtk_config(config=None):
    """(path of the file or None, normalized `rtk` block). No file -> off."""
    try:
        import jarvis_company as jc
        path, cfg, _ = jc.load(config)
    except Exception:  # noqa: BLE001 - without configuration, RTK is simply not used
        return None, normalize_rtk(None)
    return path, normalize_rtk(cfg.get("rtk"))


def rtk_bin():
    """Path of the RTK executable or None."""
    env = os.environ.get("JARVIS_RTK_BIN", "").strip()
    if env:
        return env if os.path.isfile(env) else shutil.which(env)
    return shutil.which("rtk")


def rtk_version(binary):
    try:
        out = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=5,
                             encoding="utf-8", errors="replace", **NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = _VERSION_RE.search(out or "")
    return m.group(1) if m else None


def status(config=None, with_version=True):
    """State of RTK: {"state": "ativo"|"desabilitado"|"ausente", "enabled", "bin", "version", "exclude", "label"}.
    The `state` values are data (read by stats.py and the dashboard); `label` is the text for display."""
    _, cfg = load_rtk_config(config)
    binary = rtk_bin()
    info = {"enabled": cfg["enabled"], "exclude": cfg["exclude"], "bin": binary, "version": None}
    if os.environ.get("JARVIS_RTK", "").strip() == "0":
        info.update(state="desabilitado", label="RTK disabled (JARVIS_RTK=0)")
    elif not cfg["enabled"]:
        info.update(state="desabilitado", label="RTK disabled in the configuration (rtk.enabled)")
    elif not binary:
        info.update(state="ausente", label="RTK enabled, but not installed (rtk not in the PATH) - the commands run without it")
    else:
        info["version"] = rtk_version(binary) if with_version else None
        info["agents"] = "hook" if agents_hook() else "payload"
        agents = "agents: hook" if info["agents"] == "hook" else "agents: payload line"
        info.update(state="ativo", label=f"RTK active ({info['version'] or 'unknown version'}) - {agents}")
    return info


def agents_hook(cwd=None):
    """Do the subagents get RTK through the hook of their own frontmatter? True when the Jarvis agents are registered as
    standalone agents (<cwd>/.claude/agents or ~/.claude/agents, copies or junctions) and carry the hook. Plugin agents
    are not in those folders - and Claude Code ignores `hooks` in their frontmatter - so they get the payload line."""
    for base in (os.path.join(cwd or os.getcwd(), ".claude", "agents"), os.path.join(os.path.expanduser("~"), ".claude", "agents")):
        try:
            with open(os.path.join(base, PROBE_AGENT), encoding="utf-8") as f:
                head = f.read(8000)
        except OSError:
            continue
        front = head[3:].split("\n---", 1)[0] if head.startswith("---") else ""
        if AGENT_HOOK_MARK in front:
            return True
    return False


def rtk_config_path(binary):
    """Path of RTK's config.toml, from the `Config: <path>` line of `rtk config`; None if it cannot be read."""
    try:
        out = subprocess.run([binary, "config"], capture_output=True, text=True, timeout=10,
                             encoding="utf-8", errors="replace", **NO_WINDOW).stdout or ""
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"^Config:\s*(.+?)\s*$", out, re.M)
    return m.group(1) if m else None


def set_suppress_warning(path):
    """Writes `suppress_hook_warning = true` in the [hooks] section of the config.toml at `path` (creates the section if
    missing). Returns "unchanged" | "changed"; a changed existing file is backed up first (<path>.bak-<timestamp>)."""
    import time
    text = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
    lines = text.splitlines()
    section, hooks_at, done = None, None, False
    for i, ln in enumerate(lines):
        st = ln.strip()
        if st.startswith("[") and st.endswith("]"):
            section = st[1:-1].strip()
            if section == "hooks":
                hooks_at = i
            continue
        if section == "hooks" and re.match(r"^suppress_hook_warning\s*=", st):
            if re.match(r"^suppress_hook_warning\s*=\s*true\b", st):
                return "unchanged"
            lines[i] = "suppress_hook_warning = true"
            done = True
            break
    if not done:
        if hooks_at is None:
            lines += ([""] if lines and lines[-1].strip() else []) + ["[hooks]", "suppress_hook_warning = true"]
        else:
            lines.insert(hooks_at + 1, "suppress_hook_warning = true")
    if text:
        with open(f"{path}.bak-{time.strftime('%Y%m%d-%H%M%S')}", "w", encoding="utf-8", newline="") as f:
            f.write(text)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines) + "\n")
    return "changed"


def quiet():
    """Turns off RTK's "No hook installed - run rtk init -g" warning (see `quiet` in the docstring).
    Returns (ok, message). Without the file, `rtk config --create` writes the default one first."""
    binary = rtk_bin()
    if not binary:
        return False, "rtk not on the PATH"
    path = rtk_config_path(binary)
    if not path:
        return False, "could not find RTK's config.toml (`rtk config`)"
    if not os.path.isfile(path):
        try:
            subprocess.run([binary, "config", "--create"], capture_output=True, text=True, timeout=10,
                           encoding="utf-8", errors="replace", **NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        result = set_suppress_warning(path)
    except OSError as e:
        return False, f"could not write {path}: {e}"
    return True, f"RTK warning off (suppress_hook_warning = true) in {path}" + (" - it already was" if result == "unchanged" else "")


def excluded(command, exclude):
    """Does the command (or any part of it, in a chain) start with an item of `exclude`? Also: it already uses rtk."""
    for seg in CHAIN_RE.split(command or ""):
        words = seg.strip().split()
        while words and re.match(r"^[A-Za-z_]\w*=", words[0]):  # VAR=value cmd
            words = words[1:]
        if not words:
            continue
        head = " ".join(words).lower()
        prog = words[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
        if prog in ("rtk", "rtk.exe"):
            return True
        for item in exclude:
            it = item.lower()
            if head == it or head.startswith(it + " "):
                return True
    return False


def cmd_hook(tool="claude"):
    """PreToolUse: the payload goes to `rtk hook claude` (or `rtk hook codex`, called by Codex's hooks.json as
    `rtk_bridge.py hook codex`) only when RTK is active and the command is not excluded. `hook antigravity` does nothing:
    RTK has no Antigravity mode and an Antigravity hook cannot rewrite a command in the documented format."""
    if tool == "antigravity":
        return 0
    try:
        from stdin_text import read_stdin  # UTF-8 payload (Windows decodes a piped stdin as cp1252)
        raw = read_stdin()
        payload = json.loads(raw or "{}")
        if payload.get("tool_name") not in ("Bash", "PowerShell"):
            return 0
        command = (payload.get("tool_input") or {}).get("command") or ""
        if not command.strip() or os.environ.get("JARVIS_RTK", "").strip() == "0":
            return 0
        _, cfg = load_rtk_config()
        if not cfg["enabled"] or excluded(command, cfg["exclude"]):
            return 0
        mode = str(payload.get("permission_mode") or payload.get("permissionMode") or "").strip().lower()
        if mode and mode in cfg["skip_permission_modes"]:
            return 0  # e.g. auto mode: a rewritten input is not reviewed by the classifier and the call is blocked
        binary = rtk_bin()
        if not binary:
            return 0
        r = subprocess.run([binary, "hook", "codex" if tool == "codex" else "claude"], input=raw, capture_output=True, text=True,
                           timeout=HOOK_TIMEOUT_S, encoding="utf-8", errors="replace", **NO_WINDOW)
        out = (r.stdout or "").strip()
        if r.returncode == 0 and out.startswith("{"):
            json.loads(out)  # only passes valid JSON on
            sys.stdout.write(out)
    except Exception:  # noqa: BLE001 - the hook never gets in the way of the command: in doubt, it runs without RTK
        pass
    return 0


def gain(root=None, timeout=10):
    """RTK totals for the project in `root` (`rtk gain -p -f json`), or None (RTK inactive, error, invalid output)."""
    info = status(with_version=False)
    if info["state"] != "ativo":
        return None
    try:
        r = subprocess.run([info["bin"], "gain", "-p", "-f", "json"], capture_output=True, text=True, timeout=timeout,
                           cwd=os.path.abspath(root or "."), encoding="utf-8", errors="replace", **NO_WINDOW)
        data = json.loads(r.stdout or "")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    summary = data.get("summary") if isinstance(data, dict) else None
    if not isinstance(summary, dict):
        return None
    return {k: int(summary.get(k) or 0) for k in SUMMARY_KEYS}


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog="rtk_bridge.py", description="Bridge between Jarvis IA and RTK.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("status", help="state of RTK (active, disabled, not installed)")
    sp.add_argument("--json", action="store_true")
    sp = sub.add_parser("hook", help="PreToolUse of the skills, or of Codex's hooks.json as `hook codex` (payload on stdin); "
                        "`hook antigravity` does nothing")
    sp.add_argument("tool", nargs="?", choices=["codex", "antigravity"], default=None)
    sub.add_parser("quiet", help="turns off RTK's 'No hook installed' warning (suppress_hook_warning)")
    sp = sub.add_parser("gain", help="RTK totals in the project (JSON)")
    sp.add_argument("--root", default=".", help="repository folder (default: the current one)")
    args = p.parse_args(argv)
    if args.cmd == "hook":
        return cmd_hook(args.tool or "claude")
    if args.cmd == "quiet":
        ok, msg = quiet()
        print(msg, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 3
    if args.cmd == "status":
        info = status()
        print(json.dumps(info, ensure_ascii=False) if args.json else info["label"])
        return 0 if info["state"] == "ativo" else 3
    g = gain(args.root)
    if g is None:
        print(status(with_version=False)["label"], file=sys.stderr)
        return 3
    print(json.dumps(g, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if sys.argv[1:] in (["hook"], ["hook", "codex"], ["hook", "antigravity"]):  # fast path: no argparse
        raise SystemExit(cmd_hook(sys.argv[2] if len(sys.argv) > 2 else "claude"))
    raise SystemExit(main())
