#!/usr/bin/env python3
"""
sdlc_ci.py - entry point of jarvis-sdlc inside a CI job (GitHub Actions or any other runner).

The workflow only checks out the code, installs the LLM tool and calls this script. Everything it needs comes from
the environment, so that no value from outside (a card key, an answer typed in a thread) is ever pasted into a shell
command:

  SDLC_COMMAND     plan | answer | approve | run | resume | review | close | retry | intake
  SDLC_KEY         key of the Jira card (not used by `retry`; optional for `intake`: only that card)
  SDLC_COMPANY     id of the company in the configuration
  SDLC_ROOT        the checked-out code repository (default: current directory)
  SDLC_TOOL        LLM tool (default: the configuration's)
  SDLC_TEXT, SDLC_BY               the answer and who gave it        (answer)
  SDLC_APPROVER, SDLC_REFERENCE    who approved and the OK message   (approve)
  SDLC_THREAD_CHANNEL, SDLC_THREAD_TS   Slack thread where the planning started (sent by the bridge); the card's
                   messages go into it. Read by sdlc_run.py itself
  SDLC_CHAIN       "false" = runs only the command asked for. By default an approval goes on to the development and
                   a finished development goes on to the agent review

  JARVIS_CONFIG_JSON    the configuration file as text (a repository variable; keep the secrets out of it)
  SDLC_ARTIFACTS_BASE   directory of the runner for the artifacts; replaces every `artifacts.dir` of the file

Secrets arrive under fixed names (one repository builds for one company, so its secrets are that company's) and are
handed to the scripts under the company's own names:

  JIRA_TOKEN            -> JIRA_API_TOKEN_<ID>
  SLACK_TOKEN           -> JARVIS_SLACK_TOKEN_<ID>         SLACK_WEBHOOK -> JARVIS_SLACK_WEBHOOK_<ID>
  PR_TOKEN              -> JARVIS_GITHUB_TOKEN_<ID>
  AGENT_KEYS            -> JARVIS_AGENT_<PROVIDER>_SUBSCRIPTION / JARVIS_AGENT_<PROVIDER>_API_KEY: a JSON object
                        {"<provider>": {"subscription": "...", "api_key": "..."}} - at most one of each per provider
                        (agent_pool.py: the subscriptions by priority first, then the API keys)
  MEMORY_TOKEN          -> JARVIS_MEMORY_TOKEN_<ID>   token of the company's ai-memory server (remote mode)
  JARVIS_DASHBOARD_TOKEN  token of the central dashboard, when `dashboard.url` is configured (used as it is)
  TEST_SECRETS          -> JARVIS_TEST_<ID>_<NAME>, one variable per entry: a JSON object {"<NAME>": "<value>"} with the
                        secrets the company's tests file names (`user_env`, `password_env`, `key_env`) - acceptance tests

A relative `tests.file` of a company is looked up, on the runner, inside that company's artifacts directory: the tests
file travels in the artifacts repository, next to the specs. The same holds for a relative `memory.file`.

Outcome for the job: the stops that are part of the flow (a question, waiting for approval, no subscription nor API key
left) end
the job green - they are states of the card, not failures of the pipeline. Only FAILED and a configuration error
end it red. The status goes to $GITHUB_OUTPUT (`status`, `exit`) and to the job summary.

Usage:
  python3 <jarvis-root>/scripts/sdlc_ci.py          # everything from the environment
"""

import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

COMMANDS = ("plan", "answer", "approve", "run", "resume", "review", "close", "retry", "intake")
NO_KEY = ("retry",)       # commands that take no card
ANY_KEY = ("intake",)     # commands where the card is optional
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,31}-[0-9]{1,9}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
GREEN = (0, 10, 11, 12)   # DONE, NEEDS_INPUT, AWAITING_APPROVAL, LIMIT
STATUS = {0: "DONE", 10: "NEEDS_INPUT", 11: "AWAITING_APPROVAL", 12: "LIMIT", 1: "FAILED", 2: "CONFIG"}
SECRETS = (("JIRA_TOKEN", "JIRA_API_TOKEN_{id}"), ("SLACK_TOKEN", "JARVIS_SLACK_TOKEN_{id}"),
           ("SLACK_WEBHOOK", "JARVIS_SLACK_WEBHOOK_{id}"), ("PR_TOKEN", "JARVIS_GITHUB_TOKEN_{id}"),
           ("MEMORY_TOKEN", "JARVIS_MEMORY_TOKEN_{id}"))
PROVIDER_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
AGENT_KINDS = ("subscription", "api_key")


class CiError(Exception):
    pass


def _upper(value):
    return re.sub(r"[^A-Z0-9]", "_", str(value).upper())


def read_request(env):
    """The request of the job, validated: {command, key, company, root, tool, text, by, approver, reference, chain}."""
    command = str(env.get("SDLC_COMMAND") or "").strip().lower()
    if command not in COMMANDS:
        raise CiError(f"SDLC_COMMAND must be one of {', '.join(COMMANDS)} (found: {command or 'empty'})")
    company = str(env.get("SDLC_COMPANY") or "").strip()
    if not ID_RE.match(company):
        raise CiError("SDLC_COMPANY is missing or is not a company id")
    key = str(env.get("SDLC_KEY") or "").strip().upper()
    if command not in NO_KEY and not (command in ANY_KEY and not key) and not KEY_RE.match(key):
        raise CiError(f"SDLC_KEY is not a card key - Jira, or GH-<number> for a GitHub issue (found: {key[:40] or 'empty'})")
    tool = str(env.get("SDLC_TOOL") or "").strip().lower()
    if tool and not ID_RE.match(tool):
        raise CiError("SDLC_TOOL is not a tool name")
    request = {"command": command, "key": key, "company": company, "tool": tool,
               "root": os.path.abspath(str(env.get("SDLC_ROOT") or ".")),
               "text": str(env.get("SDLC_TEXT") or "").strip(), "by": str(env.get("SDLC_BY") or "").strip(),
               "approver": str(env.get("SDLC_APPROVER") or "").strip(), "reference": str(env.get("SDLC_REFERENCE") or "").strip(),
               "chain": str(env.get("SDLC_CHAIN") or "").strip().lower() not in ("false", "0", "no")}
    if command == "answer" and not request["text"]:
        raise CiError("SDLC_TEXT is empty: an answer needs its text")
    if command == "approve" and not (request["approver"] and request["reference"]):
        raise CiError("SDLC_APPROVER and SDLC_REFERENCE are required: an approval says who approved and where the OK is")
    return request


def map_secrets(env, company, tool):
    """Copies the job's fixed secret names to the company's own variable names (in `env`, in place)."""
    for source, target in SECRETS:
        value = str(env.get(source) or "").strip()
        name = target.format(id=_upper(company), tool=_upper(tool or "claude"))
        if value and not env.get(name):
            env[name] = value
    map_agent_keys(env)
    return env


def map_agent_keys(env):
    """AGENT_KEYS (a JSON object provider -> {subscription, api_key}) becomes JARVIS_AGENT_<PROVIDER>_SUBSCRIPTION and
    JARVIS_AGENT_<PROVIDER>_API_KEY, in `env`. Returns the names set - never a value. Not valid JSON -> CiError."""
    raw = str(env.get("AGENT_KEYS") or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise CiError("AGENT_KEYS is not valid JSON (expected {\"<provider>\": {\"subscription\": \"...\", \"api_key\": \"...\"}})")
    if not isinstance(data, dict):
        raise CiError("AGENT_KEYS must be a JSON object {\"<provider>\": {\"subscription\": \"...\", \"api_key\": \"...\"}}")
    import agent_pool
    names = []
    for provider, entry in data.items():
        provider = str(provider).strip().lower()
        if not PROVIDER_RE.match(provider) or not isinstance(entry, dict) or set(entry) - set(AGENT_KINDS):
            raise CiError("AGENT_KEYS: each provider (claude, codex, gemini...) takes only \"subscription\" and \"api_key\", "
                          "one of each - accounts of the same provider are not switched")
        for kind in AGENT_KINDS:
            value = entry.get(kind)
            if value is None or value == "":
                continue
            if not isinstance(value, str):
                raise CiError(f"AGENT_KEYS: {provider}.{kind} must be one text value, not a list")
            target = agent_pool.env_name(provider, kind)
            if not env.get(target):
                env[target] = value.strip()
            names.append(target)
    return names


def map_test_secrets(env, company):
    """TEST_SECRETS (a JSON object name -> value) becomes one JARVIS_TEST_<ID>_<NAME> variable per entry, in `env`.
    Returns the names of the variables set - never a value. Not valid JSON, or not an object -> CiError."""
    raw = str(env.get("TEST_SECRETS") or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise CiError("TEST_SECRETS is not valid JSON (expected an object {\"<NAME>\": \"<value>\"})")
    if not isinstance(data, dict):
        raise CiError("TEST_SECRETS must be a JSON object {\"<NAME>\": \"<value>\"}")
    import acceptance_config
    names = []
    for name, value in data.items():
        if not acceptance_config.ENV_NAME_RE.match(str(name)) or not isinstance(value, str) or not value:
            raise CiError("TEST_SECRETS: every entry is the NAME of a variable (letters, digits and _) with a text value")
        target = acceptance_config.secret_env_name(company, name)
        if not env.get(target):
            env[target] = value
        names.append(target)
    return names


def write_config(env, directory):
    """Writes the configuration of the job to a file outside the repository and points JARVIS_CONFIG to it.

    Without JARVIS_CONFIG_JSON the runner's own JARVIS_CONFIG is used as it is. Returns the path (or None)."""
    raw = str(env.get("JARVIS_CONFIG_JSON") or "").strip()
    if not raw:
        return None
    try:
        cfg = json.loads(raw)
    except json.JSONDecodeError as e:
        raise CiError(f"JARVIS_CONFIG_JSON is not valid JSON: {e}")
    if not isinstance(cfg, dict):
        raise CiError("JARVIS_CONFIG_JSON must be a JSON object")
    base = str(env.get("SDLC_ARTIFACTS_BASE") or "").strip()
    if base:
        cfg.setdefault("artifacts", {})
        if isinstance(cfg["artifacts"], dict):
            cfg["artifacts"]["dir"] = os.path.join(base, "default")
        for company in cfg.get("companies") or []:
            if isinstance(company, dict) and company.get("id"):
                company.setdefault("artifacts", {})
                if isinstance(company["artifacts"], dict):
                    company["artifacts"]["dir"] = os.path.join(base, str(company["id"]))
                    company["artifacts"]["projects_root"] = None
                tests = company.get("tests")
                tests = {"file": tests} if isinstance(tests, str) else tests
                if isinstance(tests, dict) and isinstance(tests.get("file"), str) and tests["file"].strip() \
                        and not os.path.isabs(os.path.expanduser(tests["file"].strip())):
                    company["tests"] = dict(tests, file=os.path.join(base, str(company["id"]), tests["file"].strip()))
                memory = company.get("memory")
                memory = {"file": memory} if isinstance(memory, str) else memory
                if isinstance(memory, dict) and isinstance(memory.get("file"), str) and memory["file"].strip() \
                        and not os.path.isabs(os.path.expanduser(memory["file"].strip())):
                    company["memory"] = dict(memory, file=os.path.join(base, str(company["id"]), memory["file"].strip()))
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "jarvis.config.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    env["JARVIS_CONFIG"] = path
    return path


def argv_for(request, command=None, key=None):
    command, key = command or request["command"], key or request["key"]
    argv = [command, key, "--company", request["company"], "--root", request["root"]]
    if request["tool"]:
        argv += ["--tool", request["tool"]]
    if command == "answer":
        argv += ["--text", request["text"]] + (["--by", request["by"]] if request["by"] else [])
    if command == "approve":
        argv += ["--approver", request["approver"], "--reference", request["reference"]]
    return argv


def plan_of(request):
    """The commands of the job, in order: each one runs only when the previous ended with 0."""
    command = request["command"]
    if not request["chain"]:
        return [command]
    return {"approve": ["approve", "run", "review"], "run": ["run", "review"]}.get(command, [command])


def execute(request, run):
    """Runs the job. `run(argv) -> exit code` is sdlc_run.main. Returns (exit code, [(command, key, code), ...])."""
    steps = []
    if request["command"] == "intake":
        # the cards of the company's board and the answers written on them (sdlc_intake.py, through sdlc_run.main)
        argv = ["intake", "--company", request["company"], "--root", request["root"]]
        argv += (["--key", request["key"]] if request["key"] else []) + (["--tool", request["tool"]] if request["tool"] else [])
        code = run(argv)
        steps.append(("intake", request["key"] or "-", code))
        return code, steps
    if request["command"] == "retry":
        import sdlc_run
        import jarvis_paths as jp
        plan_dir = jp.resolve(request["root"], company=request["company"]).plan
        worst = 0
        for key in sdlc_run.pending_limit(plan_dir):
            code = run(argv_for(request, "resume", key))
            steps.append(("resume", key, code))
            if code == 12:  # still at the usage limit: the next cards would stop the same way
                break
            worst = worst if code in GREEN else code
        return worst, steps
    code = 0
    for command in plan_of(request):
        code = run(argv_for(request, command))
        steps.append((command, request["key"], code))
        if code != 0:
            break
    return code, steps


def report(env, code, steps):
    status = STATUS.get(code, "FAILED")
    out = env.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"status={status}\nexit={code}\n")
    summary = env.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### jarvis-sdlc\n\n| Command | Card | Result |\n| --- | --- | --- |\n")
            for command, key, step_code in steps:
                f.write(f"| {command} | {key} | {STATUS.get(step_code, 'FAILED')} |\n")
    print(f"sdlc_ci: status={status} exit={code}")
    return 0 if code in GREEN else 1


def main(env=None, run=None):
    env = os.environ if env is None else env
    try:
        request = read_request(env)
        map_secrets(env, request["company"], request["tool"])
        map_test_secrets(env, request["company"])
        write_config(env, env.get("RUNNER_TEMP") or tempfile.gettempdir())
    except CiError as e:
        print(f"sdlc_ci: {e}", file=sys.stderr)
        return report(env, 2, [])
    if run is None:
        import sdlc_run
        run = sdlc_run.main
    code, steps = execute(request, run)
    return report(env, code, steps)


if __name__ == "__main__":
    sys.exit(main())
