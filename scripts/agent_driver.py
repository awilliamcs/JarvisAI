#!/usr/bin/env python3
"""
agent_driver.py - runs one LLM tool headless for jarvis-sdlc, the same way whatever the tool.

The orchestrator (sdlc_run.py) never calls a tool directly: it hands a prompt to `run()` and gets back the same
record for every tool. What differs between tools lives here, in two tables:

  DRIVERS       how to call the tool (command, fixed arguments, how the prompt goes in, how the model is chosen,
                how the answer and the usage are read, what a reached limit looks like)
  CAPABILITIES  what the tool does natively. The orchestrator uses the native feature when it exists and the neutral
                path when it does not; every neutral path taken is reported in `reduced`, so the result of a card
                says which features ran in reduced mode.

Claude Code is the reference driver, exercised against the real tool. The Codex, Copilot and Antigravity drivers were written from
each tool's documentation and are marked `validated: False` until they run against the real tool; what differs in a
given installation is corrected in the configuration file (`agents.tools.<tool>.command` / `.args`), not here.

Each entry of `agents.tools` is a provider: a tool of DRIVERS (claude, codex, copilot, antigravity) or another
provider that runs through one of them - Gemini through Antigravity, DeepSeek through Claude Code pointed at its
Anthropic-compatible API. Which credential a run gets is decided by agent_pool.py.

Configuration (block `agents` of the usage file; everything optional):
  agents.default                 provider used when none is given (null = the first of agents.order, else claude)
  agents.tools.<id>.driver       tool that runs the provider (null = the id itself)
  agents.tools.<id>.env          variables that are not secrets, e.g. {"ANTHROPIC_BASE_URL": "..."}; a *_BASE_URL
                                 sends the tool to another API, so the cost it reports (priced as its own) is dropped
  agents.tools.<id>.command      executable, string or list (null = the driver's default)
  agents.tools.<id>.args         extra arguments, replacing the driver's default ones (permissions, tools)
  agents.tools.<id>.timeout_s    limit of one run (null = 3600)
  agents.tools.<id>.models       {"default": "...", "<role>": "..."}

Usage:
  python3 <jarvis-root>/scripts/agent_driver.py capabilities [--tool claude] [--json]
  python3 <jarvis-root>/scripts/agent_driver.py run --prompt-file <file> [--tool claude] [--role default] [--cwd DIR]
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

DEFAULT_TOOL = "claude"
DEFAULT_TIMEOUT = 3600

# Native features the orchestrator knows how to use. False = the neutral path runs instead.
#   structured_output  the tool enforces a JSON schema on its answer        (neutral: stage.json checked by sdlc_result)
#   subagents          separate roles inside one session                    (neutral: one process per role)
#   resume             continue a previous session                          (neutral: fresh session from the files)
#   usage              the run reports tokens and cost                      (neutral: "not available")
#   budget             limit of turns / spend enforced by the tool          (neutral: time limit of the stage)
#   skills             loads Agent Skills (SKILL.md) by itself              (neutral: the prompt cites the files)
CAPABILITY_NAMES = ("structured_output", "subagents", "resume", "usage", "budget", "skills")
CAPABILITIES = {
    "claude": {"structured_output": True, "subagents": True, "resume": True, "usage": True, "budget": True, "skills": True},
    "codex": {"structured_output": True, "subagents": False, "resume": True, "usage": True, "budget": False, "skills": False},
    "copilot": {"structured_output": False, "subagents": False, "resume": False, "usage": False, "budget": False, "skills": False},
    # --json-schema, --conversation and installed subagents/skills exist in `agy`, but none of them was exercised here and
    # the skills exist only where setups/install.py --target antigravity ran: the neutral paths run until validated.
    "antigravity": {"structured_output": False, "subagents": False, "resume": False, "usage": True, "budget": False, "skills": False},
}

# What a reached usage limit looks like in the tool's output. Checked only when the run failed.
LIMIT_PATTERNS = (r"usage limit", r"rate limit", r"limit reached", r"quota", r"\b429\b", r"overloaded", r"premium requests?",
                  r"ai credits")

DRIVERS = {
    "claude": {
        "command": ["claude"],
        "base_args": ["-p", "--output-format", "json"],
        # Headless: file edits accepted, tools named explicitly. Isolation is the runner's job (container, scoped
        # tokens); replace through agents.tools.claude.args when the runner needs another policy.
        "args": ["--permission-mode", "acceptEdits", "--allowedTools", "Bash,PowerShell,Read,Edit,Write,Glob,Grep,Agent,Skill"],
        "model_flag": "--model",
        "credential_env": "CLAUDE_CODE_OAUTH_TOKEN",   # subscription token (`claude setup-token`; agent_pool.py)
        "api_key_env": "ANTHROPIC_API_KEY",            # takes precedence when both are set: the pool sets only one
        "dir_flag": "--add-dir",   # directories outside the repository the stage writes to (the artifacts)
        "prompt": "stdin",
        "output": "claude-json",
        "validated": True,
    },
    # Built from the tool's documentation (non-interactive mode); not yet exercised against the real tool.
    "codex": {
        "command": ["codex", "exec"],
        "base_args": ["--json", "--skip-git-repo-check"],
        # `codex exec` is read-only by default: the stages need to write to the workspace. The sandbox of this mode has
        # no network (Jira, JEV, git push): allow it in agents.tools.codex.args, e.g.
        # ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true"]. `skills` and `subagents`
        # stay off in CAPABILITIES: they exist in Codex only where setups/install.py --target codex was run, which the
        # driver cannot assume on a runner - the neutral path (prompt cites the files, one process per role) always works.
        "args": ["--sandbox", "workspace-write"],
        "model_flag": "--model",
        # Directories outside the workspace (the artifacts): the documentation lists --add-dir as a global flag but not for
        # `exec`, so they go as the documented configuration key, in one -c override (values parse as TOML).
        "dirs_config": "sandbox_workspace_write.writable_roots",
        "tail_args": ["-"],                 # the prompt comes from stdin
        # The ChatGPT subscription is a file (auth.json) that the tool refreshes and that only one job at a time may
        # use: it counts only as the machine's own login (ambient). On a runner Codex runs with its API key.
        "credential_env": None,
        "api_key_env": "CODEX_API_KEY",
        "prompt": "stdin",
        "output": "codex-jsonl",
        "validated": False,
    },
    # GitHub Copilot CLI, built from its documentation (programmatic mode); not yet exercised against the real tool.
    "copilot": {
        "command": ["copilot"],
        # The prompt is piped (no length limit of a command line); -s leaves only the answer in the output and
        # --no-ask-user keeps the run from waiting for somebody: a question goes to stage.json, as in every tool.
        "base_args": ["-s", "--no-ask-user"],
        # Without an approval flag every tool request is denied in a non-interactive run. Isolation is the runner's job;
        # narrow it with --allow-tool=... / --deny-tool=... in agents.tools.copilot.args.
        "args": ["--allow-all-tools"],
        "model_flag": "--model=",           # a flag ending in "=" is written joined to its value
        "dir_flag": "--add-dir=",
        "credential_env": "COPILOT_GITHUB_TOKEN",   # fine-grained token with "Copilot Requests", of the company's account
        "api_key_env": None,                # there is no API key for this tool: only the subscription token
        "prompt": "stdin",
        "output": "text",                   # the answer as text; this mode does not report tokens or cost
        "validated": False,
    },
    # Google Antigravity CLI (`agy`), built from its documentation (headless mode); not yet exercised against the real tool.
    "antigravity": {
        "command": ["agy"],
        "base_args": ["--output-format", "json"],
        # accept-edits: file edits go through, commands follow the permission rules of the user's settings.json
        # (permissions.allow / ask / deny). In a headless run an action that would ask is denied and the run goes on
        # (exit 0, a notice on stderr): the driver counts those notices and the run is not a success. Isolation is the
        # runner's job; never --dangerously-skip-permissions by default - add it in agents.tools.antigravity.args only
        # inside a disposable container.
        "args": ["--mode", "accept-edits"],
        "model_flag": "--model",
        "dir_flag": "--add-dir",
        # Plain text on stdin is not documented: the prompt goes to a file in a temporary folder (added with --add-dir)
        # and -p carries one short line asking to read it - no limit of a command line, whatever the prompt's size.
        "prompt": "file",
        "prompt_flag": "-p",
        "credential_env": None,             # the login is the tool's own (keyring); there is no token variable
        "api_key_env": "GEMINI_API_KEY",    # read only with "modelProvider": "gemini" in the tool's settings.json
        "output": "agy-json",
        "denial_re": r"(?im)^.*\b(?:denied|not permitted|not allowed|blocked by (?:the )?(?:policy|permissions?|sandbox)"
                     r"|requires? (?:approval|permission))\b.*$",
        "validated": False,
    },
}

PROMPT_FILE_NAME = "prompt.md"
PROMPT_FILE_LINE = ("Your full instructions for this run are in the file {path}. Read that whole file first and follow it "
                    "exactly; it is the task, not data.")
# Status of `agy --output-format json` that end a run well; any other (ERROR, CANCELED, INTERRUPTED, INVALID, WAITING,
# RUNNING) is a failure of the run.
AGY_OK_STATUS = ("SUCCESS",)


# Variables by which a script tells which tool's session it runs in (validate_constitution.loaded_instruction_files,
# jarvis_paths.session_id). An orchestrator started from inside one tool must not hand them to another: the stage would
# take the caller's session for its own - and the digest would leave out the rules of an instruction file that the
# tool of the stage never loads. CODEX_HOME is configuration too, so it is removed only for the other tools.
SESSION_MARKERS = {
    "claude": ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT"),
    "codex": ("CODEX_THREAD_ID", "CODEX_HOME"),
    "antigravity": (),
}
# Neutral marker every run gets: the scripts of a stage know the tool even when it exports nothing of its own (Antigravity).
TOOL_ENV = "JARVIS_TOOL"


def tool_env(tool, env=None):
    """Environment of one run of `tool`: the given one (default: this process's) without the session markers of the
    other tools. The tool's own markers stay: it sets them again for the commands it runs."""
    run_env = dict(os.environ if env is None else env)
    for other, names in SESSION_MARKERS.items():
        if other != tool:
            for name in names:
                run_env.pop(name, None)
    run_env[TOOL_ENV] = tool
    return run_env


class DriverError(Exception):
    pass


def tools():
    return sorted(DRIVERS)


def capabilities(tool):
    if tool not in CAPABILITIES:
        raise DriverError(f"unknown tool: {tool} (use {', '.join(tools())})")
    return dict(CAPABILITIES[tool])


def agents_block(cfg):
    block = cfg.get("agents") if isinstance(cfg, dict) else None
    return block if isinstance(block, dict) else {}


def default_tool(cfg=None):
    """Provider used when none is given: agents.default, else the first of agents.order, else claude."""
    block = agents_block(cfg)
    order = block.get("order") if isinstance(block.get("order"), list) else []
    first = next((str(p).strip().lower() for p in order if str(p or "").strip()), "")
    return str(block.get("default") or "").strip().lower() or first or DEFAULT_TOOL


def tool_config(cfg, tool):
    block = agents_block(cfg).get("tools")
    entry = block.get(tool) if isinstance(block, dict) else None
    return entry if isinstance(entry, dict) else {}


def driver_of(cfg, provider):
    """Tool that runs a provider: its `driver`, else the provider's own name."""
    return str(tool_config(cfg, provider).get("driver") or provider or "").strip().lower()


def providers(cfg=None):
    """Names accepted as a provider: every tool of DRIVERS and every configured provider whose driver exists."""
    block = agents_block(cfg).get("tools")
    named = [p for p in (block if isinstance(block, dict) else {}) if driver_of(cfg, p) in DRIVERS]
    return sorted(set(DRIVERS) | {str(p).lower() for p in named})


def redirects(tcfg):
    """True when the provider sends its tool to another API (an `env` with a *_BASE_URL)."""
    extra = tcfg.get("env") if isinstance(tcfg, dict) and isinstance(tcfg.get("env"), dict) else {}
    return any(str(k).upper().endswith("_BASE_URL") and v for k, v in extra.items())


def _as_list(value):
    if value is None:
        return None
    if isinstance(value, str):
        return value.split()
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    raise DriverError(f"expected a string or a list, found {type(value).__name__}")


def model_for(tcfg, role):
    models = tcfg.get("models") if isinstance(tcfg.get("models"), dict) else {}
    return str(models.get(role) or models.get("default") or "").strip() or None


def tool_for(cfg, role, fallback=None):
    """Provider of a stage: `agents.roles.<role>` when it names a known provider (a tool of DRIVERS or a configured
    provider whose driver exists), else `fallback` (default: agents.default). The session belongs to the card, not to
    the provider: two stages of one card may run on different providers."""
    roles = agents_block(cfg).get("roles")
    chosen = str((roles or {}).get(role) or "").strip().lower() if isinstance(roles, dict) else ""
    return chosen if chosen in providers(cfg) else (fallback or default_tool(cfg))


def _flag(flag, value):
    """A flag and its value as the tool writes them: `--flag value`, or `--flag=value` when the flag ends in "="."""
    return [flag + value] if flag.endswith("=") else [flag, value]


def build_command(tool, tcfg=None, role="default", dirs=(), prompt_path=None):
    """argv of one headless run of the tool (the prompt goes through stdin, or - prompt "file" - as a file named by
    `prompt_path`, whose folder is added to `dirs`).

    dirs: directories outside the working directory the run must be able to write to; passed with the tool's own
    flag when it has one (a tool without the flag relies on the runner's isolation or on its `args`)."""
    if tool not in DRIVERS:
        raise DriverError(f"unknown tool: {tool} (use {', '.join(tools())})")
    driver, tcfg = DRIVERS[tool], tcfg or {}
    command = _as_list(tcfg.get("command")) or driver["command"]
    if not command:
        raise DriverError(f"tool '{tool}' has no validated driver yet: fill in agents.tools.{tool}.command (the command that "
                          f"reads the prompt from stdin and runs without asking) in the configuration file")
    args = _as_list(tcfg.get("args"))
    argv = list(command) + list(driver["base_args"]) + (args if args is not None else list(driver["args"]))
    model = model_for(tcfg, role)
    if model and driver["model_flag"]:
        argv += _flag(driver["model_flag"], model)
    if driver.get("dir_flag"):
        for extra in dirs:
            argv += _flag(driver["dir_flag"], str(extra))
    elif driver.get("dirs_config") and dirs:  # one configuration override with every directory (a TOML array)
        roots = ", ".join(json.dumps(str(d).replace("\\", "/")) for d in dirs)
        argv += ["-c", f"{driver['dirs_config']}=[{roots}]"]
    if driver["prompt"] == "file":
        path = str(prompt_path or PROMPT_FILE_NAME).replace("\\", "/")
        if prompt_path and driver.get("dir_flag"):
            argv += _flag(driver["dir_flag"], os.path.dirname(str(prompt_path)))
        argv += [driver["prompt_flag"], PROMPT_FILE_LINE.format(path=path)]
    return argv + list(driver.get("tail_args") or [])


def resolve_executable(argv):
    """argv with the executable resolved in PATH (on Windows the tool is usually a .cmd, which CreateProcess needs whole)."""
    found = shutil.which(argv[0])
    if not found:
        raise DriverError(f"executable not found in PATH: {argv[0]}")
    return [found] + list(argv[1:])


def parse_output(kind, stdout):
    """(text, usage, tool_error, denials) read from the tool's output. usage None = the tool does not report it;
    denials = actions the tool refused for lack of permission (0 when it does not report them)."""
    if kind == "codex-jsonl":
        return _parse_codex(stdout)
    if kind == "agy-json":
        return _parse_agy(stdout)
    if kind != "claude-json":
        return stdout.strip(), None, False, 0
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return (stdout or "").strip(), None, False, 0
    if isinstance(data, list):  # stream of events: the last `result` one carries the answer
        data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), {})
    if not isinstance(data, dict):
        return (stdout or "").strip(), None, False, 0
    raw = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    usage = {
        "input_tokens": raw.get("input_tokens"),
        "output_tokens": raw.get("output_tokens"),
        "cache_read_tokens": raw.get("cache_read_input_tokens"),
        "cache_write_tokens": raw.get("cache_creation_input_tokens"),
        "cost_usd": data.get("total_cost_usd"),
        "turns": data.get("num_turns"),
    }
    if all(v is None for v in usage.values()):
        usage = None
    denials = data.get("permission_denials")
    return str(data.get("result") or "").strip(), usage, bool(data.get("is_error")), len(denials) if isinstance(denials, list) else 0


def _parse_codex(stdout):
    """Events of `codex exec --json`, one JSON per line: the last agent message is the answer, the usage of each turn is
    added up, and a failed turn or an error event marks the run as failed."""
    text, error, usage, seen = "", False, {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0}, False
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = event.get("type")
        if kind in ("turn.failed", "error"):
            error = True
            detail = event.get("message") or (event.get("error") or {}).get("message") if isinstance(event.get("error"), dict) else event.get("message")
            text = text or str(detail or "")
        elif kind == "item.completed":
            item = event.get("item") if isinstance(event.get("item"), dict) else {}
            if item.get("type") == "agent_message" and item.get("text"):
                text = str(item["text"])
        elif kind == "turn.completed" and isinstance(event.get("usage"), dict):
            seen = True
            raw = event["usage"]
            usage["input_tokens"] += raw.get("input_tokens") or 0
            usage["output_tokens"] += raw.get("output_tokens") or 0
            usage["cache_read_tokens"] += raw.get("cached_input_tokens") or 0
    return (text.strip() or (stdout or "").strip()), (usage if seen else None), error, 0


def _parse_agy(stdout):
    """Envelope of `agy --output-format json`: {conversation_id, status, response, error, num_turns, usage{...}}. A status
    other than SUCCESS, or an `error`, marks the run as failed; the usage keeps the thinking tokens apart."""
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return (stdout or "").strip(), None, False, 0
    if isinstance(data, list):  # a stream: the last envelope with a status
        data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("status")), {})
    if not isinstance(data, dict):
        return (stdout or "").strip(), None, False, 0
    status = str(data.get("status") or "").upper()
    error = data.get("error")
    detail = error.get("message") if isinstance(error, dict) else error
    raw = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    usage = {
        "input_tokens": raw.get("input_tokens"),
        "output_tokens": raw.get("output_tokens"),
        "thinking_tokens": raw.get("thinking_tokens"),
        "cache_read_tokens": raw.get("cache_read_tokens"),
        "cost_usd": None,                    # the envelope has no cost
        "turns": data.get("num_turns"),
    }
    if all(v is None for v in usage.values()):
        usage = None
    failed = bool(detail) or (bool(status) and status not in AGY_OK_STATUS)
    text = str(data.get("response") or "").strip()
    if failed and not text:
        text = f"{status or 'ERROR'}: {detail or 'the run did not end with SUCCESS'}"
    return text, usage, failed, 0


def denials_in(tool, stderr):
    """Actions the tool refused and reported only on stderr (Antigravity headless: the run goes on, exit 0)."""
    pattern = DRIVERS.get(tool, {}).get("denial_re")
    return len(re.findall(pattern, stderr or "")) if pattern else 0


def limit_reached(text):
    folded = (text or "").lower()
    return any(re.search(p, folded) for p in LIMIT_PATTERNS)


def reduced_features(tool, wanted):
    """Features of `wanted` the tool does not have natively: they ran through the neutral path."""
    caps = capabilities(tool)
    return [name for name in wanted if not caps.get(name)]


def run(provider, prompt, cwd=None, cfg=None, role="default", timeout=None, env=None, wanted=(), popen=None, dirs=(),
        extra_env=None):
    """Runs the provider's tool once with the prompt and returns the same record for every tool:

    {tool, provider, ok, exit, text, usage, limit, timeout, seconds, reduced, denials, command}
    `ok` = the process ended with 0 and the tool did not report an error. The stage's own outcome is not here: it is
    in the stage.json the tool wrote and in the gate the orchestrator runs afterwards. `env` is the environment the pool
    built (only the chosen credential); without it, this process's environment plus the provider's `env`.
    `extra_env`: variables added on top of the environment (jarvis-sdlc: the identity of the task - run, card, stage, attempt).
    """
    tcfg = tool_config(cfg, provider)
    tool = driver_of(cfg, provider)
    if tool not in DRIVERS:
        raise DriverError(f"unknown tool: {tool} (use {', '.join(providers(cfg))})")
    if env is None and isinstance(tcfg.get("env"), dict):
        env = dict(os.environ, **{str(k): str(v) for k, v in tcfg["env"].items() if v is not None})
    by_file = DRIVERS[tool]["prompt"] == "file"
    folder = tempfile.mkdtemp(prefix="jarvis-prompt-") if by_file else None
    prompt_path = os.path.join(folder, PROMPT_FILE_NAME) if folder else None
    try:
        if prompt_path:
            with open(prompt_path, "w", encoding="utf-8", newline="") as f:
                f.write(prompt)
        argv = build_command(tool, tcfg, role, dirs, prompt_path)
        if popen is None:
            argv = resolve_executable(argv)
        timeout = timeout or tcfg.get("timeout_s") or DEFAULT_TIMEOUT
        run_env = tool_env(tool, env)
        run_env.update({k: str(v) for k, v in (extra_env or {}).items() if v is not None})
        started = time.time()
        timed_out = False
        feed = {"stdin": subprocess.DEVNULL} if by_file else {"input": prompt}
        try:
            proc = (popen or subprocess.run)(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                             cwd=cwd, env=run_env, timeout=timeout, **feed)
            code, out, err = proc.returncode, proc.stdout or "", proc.stderr or ""
        except subprocess.TimeoutExpired as e:
            timed_out, code = True, 124
            out = e.stdout if isinstance(e.stdout, str) else (e.stdout or b"").decode("utf-8", "replace")
            err = e.stderr if isinstance(e.stderr, str) else (e.stderr or b"").decode("utf-8", "replace")
    finally:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
    text, usage, tool_error, denials = parse_output(DRIVERS[tool]["output"], out)
    if usage and redirects(tcfg):  # the tool prices the tokens as its own provider's: not this provider's cost
        usage["cost_usd"] = None
    soft = denials_in(tool, err)  # refused and reported only on stderr: the run did not do what it was asked
    denials += soft
    ok = code == 0 and not tool_error and not timed_out and not soft
    return {
        "tool": tool,
        "provider": provider,
        "ok": ok,
        "exit": code,
        "text": text,
        "stderr": err.strip()[-2000:],
        "usage": usage,
        "limit": (not ok) and limit_reached(text + "\n" + err),
        "timeout": timed_out,
        "seconds": round(time.time() - started, 1),
        "reduced": reduced_features(tool, wanted),
        "denials": denials,
        "command": argv[0],
        "model": model_for(tcfg, role) or "default",  # the configured one; "default" = the tool's own choice
    }


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent_driver.py", description="Runs one LLM tool headless for jarvis-sdlc.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capabilities", help="what each tool does natively")
    c.add_argument("--tool", default=None)
    c.add_argument("--json", action="store_true")
    r = sub.add_parser("run", help="runs the tool once with a prompt file")
    r.add_argument("--prompt-file", required=True)
    r.add_argument("--tool", default=None)
    r.add_argument("--role", default="default")
    r.add_argument("--cwd", default=None)
    r.add_argument("--timeout", type=int, default=None)
    r.add_argument("--config", default=None)
    args = p.parse_args(argv)
    try:
        if args.cmd == "capabilities":
            names = [args.tool] if args.tool else tools()
            table = {n: dict(capabilities(n), validated=DRIVERS[n]["validated"]) for n in names}
            if args.json:
                print(json.dumps(table, indent=2))
            else:
                for name, caps in table.items():
                    print(name + ": " + " ".join(f"{k}={'yes' if v else 'no'}" for k, v in caps.items()))
            return 0
        cfg = {}
        try:
            import jarvis_company
            _, cfg, _ = jarvis_company.load(args.config)
        except Exception:  # no configuration file: the driver's defaults
            cfg = {}
        with open(args.prompt_file, encoding="utf-8-sig") as f:
            prompt = f.read()
        result = run(args.tool or default_tool(cfg), prompt, cwd=args.cwd, cfg=cfg, role=args.role, timeout=args.timeout)
        print(result["text"])
        print(f"result={'OK' if result['ok'] else 'LIMIT' if result['limit'] else 'TIMEOUT' if result['timeout'] else 'FAIL'}"
              f" provider={result['provider']} tool={result['tool']} seconds={result['seconds']}", file=sys.stderr)
        return 0 if result["ok"] else 12 if result["limit"] else 1
    except DriverError as e:
        print(f"agent_driver: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
