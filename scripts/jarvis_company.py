#!/usr/bin/env python3
"""
jarvis_company.py - companies configured in Jarvis IA (first step of jarvis-dev).

The jarvis-dev skill is used in projects of different companies, each one with its own
Jira and its own artifacts directory. The configuration file describes these
companies in the "companies" block:

  "companies": [
    {
      "id": "acme",                        # short identifier: --company acme / JARVIS_COMPANY=acme
      "name": "Grupo Acme",                # name shown in the options
      "artifacts": {
        "dir": "C:/dev/jarvis-artifacts/Acme",      # artifacts of this company: <dir>/<Project>
        "projects_root": "C:/dev/Projetos/Acme"     # optional: root of the company's repositories (automatic
      },                                              # suggestion of the company and subgroup by the repository position)
      "group": "",                        # optional: subfolder inside dir (for those who share one dir between companies)
      "language": "pt-BR",                # language of this company's artifacts (short code: pt-BR, en, es);
                                          # without it, the "language" of the root of the file; with none, en (English)
      "tracker": "jira",                  # where the cards come from: "jira" (default) or "github" (GitHub Issues)
      "github": {                         # only with tracker = "github": the repository of the issues
        "repo": "acme/orders",            # owner/name; empty = the origin remote of the project's repository
        "api_url": null,                  # GitHub Enterprise Server: https://<host>/api/v3 (null = from the host of repo)
        "project": {                      # optional: the GitHub Projects board of the cards (null = statuses as labels)
          "owner": "acme",                # organization or user that owns the board (empty = owner of repo)
          "number": 5,                    # https://github.com/orgs/acme/projects/5
          "status_field": "Status"        # single-select field of the columns (default Status)
        },
        "token": "",                      # filled in when store_token = true (permission: Issues of the repository)
        "store_token": true               # false: the token stays only in the variable JARVIS_GITHUB_TOKEN_ACME
      },
      "jira": {
        "base_url": "https://acme.atlassian.net",
        "email": "voce@acme.com",
        "token": "",                      # filled in when store_token = true
        "store_token": true,              # false: the token stays only in the environment variable JIRA_API_TOKEN_ACME
        "deployment": null,               # optional, the same site for Jira and Confluence: null/"auto" (detected) |
                                          # "cloud" | "server" (Server / Data Center)
        "jira_api": null,                 # null/"auto" | "3" (Cloud, ADF) | "2" (Data Center, wiki markup)
        "confluence_api": null,           # null/"auto" | "v2" (Cloud) | "v1" (Data Center, or a Cloud site without v2)
        "confluence_base_url": null,      # Confluence on another host or context path (https://wiki.acme.com/confluence)
        "auth": null                      # null/"auto" | "basic" (e-mail or user + token/password) | "bearer" (personal
      },                                  # access token of Data Center; the email may stay empty)
      "jev": {                            # JEV (TypeSafe "System One"): assisted decisions in jarvis-dev
        "enabled": false,                 # flag per company; starts off
        "api_key": "",                    # filled in when store_key = true
        "store_key": true,                # false: the key stays only in the variable TYPESAFE_API_KEY_ACME
        "model": "jev-latest",            # optional; pin "jev-1.13.0" to freeze the version
        "shadow": false                   # optional: true = shadow mode (answers, records, but the skill does not act)
      },
      "custom_agents": {                  # optional: the company's extra agent at the end of a jarvis-dev stage
        "execute": "agents/acme-standards.md",   # path of an agent file (.md): absolute, relative to the folder
        "validation": null,                       # of this file or starting with ~; null = no agent in the stage
        "delivery": null,                         # (only these three stages; full and compact flows)
        "pull_request": "agents/acme-pr.md"       # the company's pull request rules (branch, targets, labels, drafts,
      },                                          # text): they win over `pr` / `sdlc.pr` (pr_agent.py)
      "guardrails": "agents/acme-guardrails.md"   # optional: the company's guardrails agent (same path rules; null = none).
                                                  # Its rules apply to EVERY stage of jarvis-dev (full and compact) and of
                                                  # jarvis-sdlc, and a read-only check runs after each stage's exit gate
      "tests": {                          # optional: acceptance tests of the company (run after the Validation)
        "enabled": true,                  # false turns the stage off without losing the path
        "file": "tests/acme.tests.json"   # the company's tests file (same path rules): environments, projects,
      }                                   # accounts, data and recipes, in lists (scripts/acceptance_config.py)
    }
  ],
  "jev": { "enabled": false, "api_key": "", "store_key": true, "model": "jev-latest" }
          # ROOT block, separate from the companies: used only by the `jarvis` skill (router), which runs
          # before a company exists. Key in the variable TYPESAFE_API_KEY when store_key = false.

Configuration file, resolved in this order (the first that exists):
  1. --config <path>
  2. environment variable JARVIS_CONFIG (written by setups/setup.py: the usage file, in the default
     installation <install.project_dir>/jarvis.config.json - editing a parameter in it applies on the next run)
  3. ~/.jarvis/config.json

A company without "artifacts.dir" uses the default directory: the "artifacts.dir" of the root of the file
(the variable JARVIS_ARTIFACTS_DIR, when set, comes first).
A company without "language" uses the "language" of the root of the file; with none, en (English). It is the
language in which the skill writes the artifacts and that the language validators use by default
(--language only when the user asked for another one in the prompt).

Usage (the skill runs `list` before anything else and asks the user):
  python3 <jarvis-root>/scripts/jarvis_company.py list [--root DIR] [--json]        # options + suggestion
  python3 <jarvis-root>/scripts/jarvis_company.py resolve <id|name|number> [--json]  # confirms the choice
  python3 <jarvis-root>/scripts/jarvis_company.py site <id>                          # host of the company's Atlassian site (MCP check)
  python3 <jarvis-root>/scripts/jarvis_company.py env <id> [--shell sh|ps]           # exports JIRA_*, JARVIS_LANGUAGE and TYPESAFE_API_KEY (curl)
  python3 <jarvis-root>/scripts/jarvis_company.py custom-agent <id> --stage <stage>  # the company's custom agent of the stage
  python3 <jarvis-root>/scripts/jarvis_company.py pr-agent <id> [--json]             # the company's pull request agent
  python3 <jarvis-root>/scripts/jarvis_company.py tests <id> [--project <repo>] [--check]  # acceptance tests: projects / one profile

The Jira token and the JEV key are never printed by `list` nor by `resolve`
(only the origin: file, environment variable or missing). `env` prints both -
use it only with `eval "$(...)"` / `Invoke-Expression`, never show the output.

Exit codes: 0 ok; 2 no company configured, company not found,
invalid file or invalid argument. `pr-agent`: 1 = none, 3 = file missing, 4 = invalid frontmatter.
`custom-agent`: 1 = no agent configured for the stage,
3 = the configured file does not exist (the path is still printed, for the statistics).
`tests`: 1 = nothing to run (no tests file, turned off, or the repository has no entry in `projects`), 3 = the
configured file does not exist, 4 = the file is invalid or, with --check, something it needs is missing on this machine.
"""

import argparse
import json
import os
import re
import sys
import urllib.parse

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import acceptance_config as ac  # noqa: E402
import jarvis_paths as jp  # noqa: E402

ENV_CONFIG = "JARVIS_CONFIG"
ENV_COMPANY = "JARVIS_COMPANY"
ENV_LANGUAGE = "JARVIS_LANGUAGE"
DEFAULT_LANGUAGE = "en"
LANGUAGE_LABELS = {"pt": "Portuguese", "en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian"}
JIRA_TOKEN_ENV = "JIRA_API_TOKEN"
GITHUB_TOKEN_ENV = "JARVIS_GITHUB_TOKEN"   # per company: JARVIS_GITHUB_TOKEN_<ID> (the same of the pull requests)
TRACKERS = ("jira", "github")

# JEV (TypeSafe "System One"): key per company in TYPESAFE_API_KEY_<ID>; the root block
# (/jarvis router) uses the SDK's default variable, TYPESAFE_API_KEY.
JEV_KEY_ENV = "TYPESAFE_API_KEY"
JEV_DEFAULT_MODEL = "jev-latest"
JEV_DEFAULT_BASE_URL = "https://api.typesafe.ai"
JEV_DEFAULT_TIMEOUT = 10.0

# Custom agents per company (`custom_agents`): the stages of jarvis-dev that accept one, in the order of the flow, and the
# aliases accepted on the command line (the configuration file uses only the three keys).
CUSTOM_AGENT_STAGES = ("execute", "validation", "delivery")
# The pull request agent (`custom_agents.pull_request`) is not an extra check of a stage: its rules (branch, targets, labels,
# reviewers, drafts, text) win over the configuration of the pull request (pr_settings.py, pr_agent.py).
PR_AGENT_KEY = "pull_request"
CUSTOM_AGENT_ALIASES = {"execute": "execute", "implement": "execute",
                        "validation": "validation", "validacao": "validation", "validação": "validation",
                        "delivery": "delivery", "entrega": "delivery", "resume": "delivery"}

# <jarvis-root>/scripts -> root of Jarvis IA (the folder with skills/, agents/, documents/, setups/ and scripts/)
JARVIS_ROOT = os.path.dirname(SCRIPT_DIR)
HOME_CONFIG = os.path.join(os.path.expanduser("~"), ".jarvis", "config.json")

SETUP_HINT = (
    "fill in the `companies` block in the usage configuration file (the one of the JARVIS_CONFIG variable; in the "
    "default installation, <install.project_dir>/jarvis.config.json) - the skills read it on every run - or run "
    "`python setups/setup.py --company <id> --jira-base-url <url> --jira-email <e-mail>` in the Jarvis repository."
)


class ConfigError(Exception):
    pass


class CompanyNotFound(ConfigError):
    pass


# --------------------------------------------------------------------------- #
# Configuration file
# --------------------------------------------------------------------------- #

def env_config():
    """Path of the usage file in the JARVIS_CONFIG variable (\'\' when not set)."""
    return os.environ.get(ENV_CONFIG, "").strip()


def config_candidates(explicit=None):
    """Possible paths of the configuration file, in order of precedence."""
    cands = []
    if explicit:
        cands.append(explicit)
    env = env_config()
    if env:
        cands.append(env)
    cands.append(HOME_CONFIG)
    return [os.path.abspath(os.path.expanduser(c)) for c in cands]


def find_config(explicit=None):
    """First existing file. A missing --config is an error; the others fall through to the next one."""
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if not os.path.isfile(path):
            raise ConfigError(f"configuration file not found: {path}")
        return path
    for cand in config_candidates():
        if os.path.isfile(cand):
            return cand
    return None


def load_config(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except OSError as e:
        raise ConfigError(f"could not read {path}: {e}")
    except json.JSONDecodeError as e:
        raise ConfigError(f"invalid JSON in {path}: {e}")
    if not isinstance(cfg, dict):
        raise ConfigError(f"unexpected content in {path}: a JSON object was expected")
    return cfg


# --------------------------------------------------------------------------- #
# Companies
# --------------------------------------------------------------------------- #

def token_env_name(company_id):
    """Environment variable of the company's token: JIRA_API_TOKEN_<ID> (e.g. acme -> JIRA_API_TOKEN_ACME)."""
    return JIRA_TOKEN_ENV + "_" + re.sub(r"[^A-Z0-9]", "_", str(company_id).strip().upper())


def github_token_env_name(company_id):
    """Variable of the company's GitHub token: JARVIS_GITHUB_TOKEN_<ID> (also the token of its pull requests)."""
    return GITHUB_TOKEN_ENV + "_" + re.sub(r"[^A-Z0-9]", "_", str(company_id).strip().upper())


def normalize_tracker(value):
    """Tracker of the cards: "github" or "jira" (anything else, empty included, is Jira - the default)."""
    s = str(value or "").strip().lower()
    return s if s in TRACKERS else "jira"


def normalize_github(raw, company_id):
    """(block, token) of the GitHub of a company. The token: the file's, else JARVIS_GITHUB_TOKEN_<ID>; never a
    generic variable (GITHUB_TOKEN / GH_TOKEN) nor another company's."""
    gh = raw if isinstance(raw, dict) else {}
    env_name = github_token_env_name(company_id)
    file_token = str(gh.get("token") or "").strip()
    env_token = os.environ.get(env_name, "").strip()
    if file_token:
        token, source = file_token, "file"
    elif env_token:
        token, source = env_token, f"variable {env_name}"
    else:
        token, source = "", None
    import github_issues_client as gic
    block = {
        "repo": str(gh.get("repo") or "").strip(),
        "api_url": str(gh.get("api_url") or "").strip().rstrip("/"),
        "project": gic.parse_board(gh.get("project")),
        "store_token": gh.get("store_token", True) is not False,
        "token_env": env_name,
        "token_source": source,
        "complete": bool(token),
    }
    return block, token


def _abs(path):
    path = str(path or "").strip().strip('"')
    return os.path.abspath(os.path.expanduser(path)) if path else ""


def _language(value, default=None):
    """Normalized language code (pt-BR, en, es). Empty -> default -> en."""
    value = str(value or "").strip()
    return value or str(default or "").strip() or DEFAULT_LANGUAGE


def language_label(code):
    """Name of the language for display: pt-BR -> 'Portuguese (pt-BR)'."""
    code = _language(code)
    name = LANGUAGE_LABELS.get(code.lower().split("-")[0])
    return f"{name} ({code})" if name else code


def default_language_of(cfg):
    """`language` of the root of the configuration file (default for companies without a language of their own)."""
    return _language(cfg.get("language") if isinstance(cfg, dict) else None)


def _artifacts(entry):
    """The company's OWN artifacts directory and projects root ('' = uses the global default)."""
    art = entry.get("artifacts") if isinstance(entry.get("artifacts"), dict) else {}
    return {"dir": _abs(art.get("dir")), "projects_root": _abs(art.get("projects_root"))}


def custom_agent_stage(name):
    """Stage key of `custom_agents` (execute, validation, delivery) from a name or alias; None when not accepted."""
    return CUSTOM_AGENT_ALIASES.get(str(name or "").strip().lower())


def _agent_name(path):
    """Name of the agent: the `name:` of the file's frontmatter, else the file name without .md/.agent.md."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            head = f.read(4096)
    except OSError:
        head = ""
    m = re.match(r"\s*---\s*\n(.*?)\n---", head, re.S)
    if m:
        n = re.search(r"^name:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", m.group(1), re.M)
        if n:
            return n.group(1).strip()
    base = os.path.basename(path)
    for ext in (".agent.md", ".md"):
        if base.lower().endswith(ext):
            return base[: -len(ext)]
    return base


def normalize_custom_agents(block, base_dir=None):
    """`custom_agents` block of a company: {stages: {stage: None | {path, name, exists}}, ignored: [keys]}.

    A relative path is resolved against `base_dir` (the folder of the configuration file); `~` expands to the home folder.
    Keys other than execute/validation/delivery are not used - they are listed in `ignored`."""
    block = block if isinstance(block, dict) else {}
    stages = {}
    for stage in CUSTOM_AGENT_STAGES:
        raw = str(block.get(stage) or "").strip().strip('"')
        if not raw:
            stages[stage] = None
            continue
        path = os.path.expanduser(raw)
        if not os.path.isabs(path):
            path = os.path.join(base_dir or os.getcwd(), path)
        path = os.path.normpath(os.path.abspath(path))
        exists = os.path.isfile(path)
        stages[stage] = {"path": path, "name": _agent_name(path) if exists else _agent_name(raw), "exists": exists}
    ignored = sorted(k for k in block if k not in CUSTOM_AGENT_STAGES and k != PR_AGENT_KEY)
    return {"stages": stages, "ignored": ignored,
            "pull_request": normalize_guardrails(block.get(PR_AGENT_KEY), base_dir)}


def normalize_guardrails(raw, base_dir=None):
    """`guardrails` of a company: None | {path, name, exists}. One agent file whose rules apply to every stage of
    jarvis-dev and jarvis-sdlc. Same path rules of `custom_agents`; anything that is not a text path counts as none."""
    raw = raw.strip().strip('"') if isinstance(raw, str) else ""
    if not raw:
        return None
    path = os.path.expanduser(raw)
    if not os.path.isabs(path):
        path = os.path.join(base_dir or os.getcwd(), path)
    path = os.path.normpath(os.path.abspath(path))
    exists = os.path.isfile(path)
    return {"path": path, "name": _agent_name(path) if exists else _agent_name(raw), "exists": exists}


def guardrails_label(g):
    """One line for `resolve`: `<name> (<path>)` (+ missing file), or `-`."""
    if not g:
        return "-"
    return f"{g['name']} ({g['path']})" + ("" if g["exists"] else " MISSING FILE")


def guardrails_rules(g, limit=60000):
    """Text of the rules of a guardrails agent: the body of the file, without the frontmatter. '' when unreadable."""
    if not g or not g.get("exists"):
        return ""
    try:
        with open(g["path"], encoding="utf-8-sig") as f:
            text = f.read(limit)
    except OSError:
        return ""
    return re.sub(r"\A\s*---\s*\n.*?\n---\s*\n?", "", text, count=1, flags=re.S).strip()


def custom_agents_label(ca):
    """One line for `resolve`: `execute=<name> (<path>), validation=-, delivery=-` (+ missing file / ignored keys)."""
    parts = []
    for stage in CUSTOM_AGENT_STAGES:
        a = ca["stages"].get(stage)
        if not a:
            parts.append(f"{stage}=-")
        else:
            parts.append(f"{stage}={a['name']} ({a['path']})" + ("" if a["exists"] else " MISSING FILE"))
    pr = ca.get("pull_request")
    parts.append("pull_request=" + (f"{pr['name']} ({pr['path']})" + ("" if pr["exists"] else " MISSING FILE") if pr else "-"))
    label = ", ".join(parts)
    if ca.get("ignored"):
        label += " - ignored keys (only execute, validation, delivery, pull_request): " + ", ".join(ca["ignored"])
    return label


def jev_key_env_name(company_id):
    """Environment variable of the company's JEV key: TYPESAFE_API_KEY_<ID> (e.g. acme -> TYPESAFE_API_KEY_ACME)."""
    return JEV_KEY_ENV + "_" + re.sub(r"[^A-Z0-9]", "_", str(company_id).strip().upper())


def normalize_jev(block, env_name):
    """Normalized `jev` block (of a company or of the root). The key stays in `_key` and is never printed.

    enabled starts False: only who turns it on explicitly sends artifact text to the external API.
    complete = enabled AND with a key (file or environment variable).
    """
    block = block if isinstance(block, dict) else {}
    enabled = block.get("enabled", False) is True
    file_key = str(block.get("api_key") or "").strip()
    env_key = os.environ.get(env_name, "").strip()
    if file_key:
        key, source = file_key, "file"
    elif env_key:
        key, source = env_key, f"variable {env_name}"
    else:
        key, source = "", None
    try:
        timeout = float(block.get("timeout_s") or JEV_DEFAULT_TIMEOUT)
    except (TypeError, ValueError):
        timeout = JEV_DEFAULT_TIMEOUT
    thresholds = block.get("thresholds") if isinstance(block.get("thresholds"), dict) else {}
    return {
        "enabled": enabled,
        "model": str(block.get("model") or JEV_DEFAULT_MODEL).strip() or JEV_DEFAULT_MODEL,
        "base_url": str(block.get("base_url") or JEV_DEFAULT_BASE_URL).strip().rstrip("/"),
        "timeout_s": timeout if timeout > 0 else JEV_DEFAULT_TIMEOUT,
        "shadow": block.get("shadow", False) is True,
        "store_key": block.get("store_key", True) is not False,
        "key_env": env_name,
        "key_source": source,
        "complete": bool(enabled and key),
        "thresholds": thresholds,
        "_key": key,
    }


def jev_label(j):
    """State of JEV for display (never the key): disabled | enabled (model, key: origin)."""
    if not j.get("enabled"):
        return "disabled"
    if not j.get("key_source"):
        return f"enabled, no key ({j['key_env']})"
    return f"enabled ({j['model']}, key: {j['key_source']}" + (", shadow mode" if j.get("shadow") else "") + ")"


def global_jev(cfg):
    """`jev` block of the ROOT of the file: the one of the `jarvis` skill (router), which runs before a company exists."""
    return normalize_jev(cfg.get("jev") if isinstance(cfg, dict) else None, JEV_KEY_ENV)


def load_global_jev(config=None):
    """(path of the file or None, normalized `jev` block of the root). No file -> disabled."""
    try:
        path, cfg, _ = load(config)
    except ConfigError:
        return None, normalize_jev(None, JEV_KEY_ENV)
    return path, global_jev(cfg)


def _normalize(entry, default_language=DEFAULT_LANGUAGE, base_dir=None):
    jira = entry.get("jira") if isinstance(entry.get("jira"), dict) else {}
    cid = str(entry.get("id") or "").strip()
    name = str(entry.get("name") or cid).strip()
    group = str(entry.get("group") or "").strip()
    base_url = str(jira.get("base_url") or "").strip().rstrip("/")
    email = str(jira.get("email") or "").strip()
    enabled = jira.get("enabled", True) is not False
    file_token = str(jira.get("token") or "").strip()
    env_name = token_env_name(cid)
    env_token = os.environ.get(env_name, "").strip()
    github, github_token = normalize_github(entry.get("github"), cid)
    if file_token:
        token, source = file_token, "file"
    elif env_token:
        token, source = env_token, f"variable {env_name}"
    else:
        token, source = "", None
    return {
        "id": cid,
        "name": name,
        "group": group,
        "artifacts": _artifacts(entry),
        "language": _language(entry.get("language"), default_language),
        "tracker": normalize_tracker(entry.get("tracker")),
        "github": github,
        "jira": {
            "base_url": base_url,
            "email": email,
            "enabled": enabled,
            "store_token": jira.get("store_token", True) is not False,
            "token_env": env_name,
            "token_source": source,
            # Data Center with a personal access token (Bearer) needs no e-mail; Cloud (Basic) does
            "complete": bool(base_url and token and enabled and (email or not _atlassian().needs_email(base_url, jira))),
            # compatibility overrides (atlassian_compat.py); null / "auto" = detected
            **{k: jira.get(k) for k in _atlassian().SETTING_KEYS},
        },
        "jev": normalize_jev(entry.get("jev"), jev_key_env_name(cid)),
        "custom_agents": normalize_custom_agents(entry.get("custom_agents"), base_dir),
        "guardrails": normalize_guardrails(entry.get("guardrails"), base_dir),
        "tests": ac.normalize_tests(entry.get("tests"), base_dir),
        "memory": _memory().normalize_memory(entry.get("memory"), base_dir),
        "_token": token,
        "_github_token": github_token,
    }


def _atlassian():
    import atlassian_compat
    return atlassian_compat


def _memory():
    import memory_config
    return memory_config


def companies(cfg, base_dir=None):
    """Normalized companies of the `companies` block (`base_dir`: folder of the file, base of relative paths)."""
    raw = cfg.get("companies")
    if isinstance(raw, dict):  # tolerates the map format {id: {...}}
        raw = [dict(v, id=v.get("id") or k) for k, v in raw.items() if isinstance(v, dict)]
    result = []
    default_language = default_language_of(cfg)
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, dict):
                c = _normalize(entry, default_language=default_language, base_dir=base_dir)
                if c["id"]:
                    result.append(c)
    return result


def _eq(a, b):
    return bool(a) and bool(b) and str(a).strip().lower() == str(b).strip().lower()


def find(comps, ref):
    """Company by id, name or number (1-based) - case-insensitive. None when not found."""
    ref = str(ref or "").strip()
    if not ref:
        return None
    for c in comps:
        if _eq(c["id"], ref):
            return c
    for c in comps:
        if _eq(c["name"], ref):
            return c
    if ref.isdigit() and 1 <= int(ref) <= len(comps):
        return comps[int(ref) - 1]
    return None


def _inside(path, root):
    try:
        rel = os.path.relpath(os.path.normpath(path), os.path.normpath(root))
    except ValueError:  # Windows: different drives
        return False
    return not rel.startswith("..")


def suggest(comps, root="."):
    """(suggested company, reason) or (None, '')."""
    env = os.environ.get(ENV_COMPANY, "").strip()
    if env:
        c = find(comps, env)
        if c:
            return c, f"variable {ENV_COMPANY}"
    if len(comps) == 1:
        return comps[0], "the only company configured"
    root_abs = os.path.abspath(root)
    top = jp.repo_root(root_abs) or root_abs  # the main checkout, also from a linked worktree
    for c in comps:
        pr = c["artifacts"]["projects_root"]
        if pr and _inside(top, pr):
            return c, f"repository inside the company's artifacts.projects_root ({pr})"
    group, _ = jp.detect_group(root)
    if group:
        first = group.replace("\\", "/").split("/")[0]
        for cand in (group, first):
            for c in comps:
                if _eq(c["group"], cand) or _eq(c["id"], cand) or _eq(c["name"], cand):
                    return c, f"position of the repository in the projects root ({group})"
    return None, ""


def public(c):
    """Copy without secrets (what may be printed or written): removes every `_*` key, also in nested blocks."""
    out = {}
    for k, v in c.items():
        if str(k).startswith("_"):
            continue
        out[k] = {kk: vv for kk, vv in v.items() if not str(kk).startswith("_")} if isinstance(v, dict) else v
    return out


def load(config=None):
    """(path of the file, whole configuration, companies). No file -> ConfigError."""
    path = find_config(config)
    if not path:
        raise ConfigError("no configuration file found (" + ", ".join(config_candidates()) + "): " + SETUP_HINT)
    cfg = load_config(path)
    return path, cfg, companies(cfg, os.path.dirname(path))


def load_companies(config=None):
    """(path of the file, companies). No file or no companies -> ConfigError."""
    path, _, comps = load(config)
    if not comps:
        raise ConfigError(f"no company configured in {path}: " + SETUP_HINT)
    return path, comps


def default_artifacts_dir(config=None):
    """`artifacts.dir` of the root of the configuration file (default for companies without a dir of their own); '' if none."""
    try:
        _, cfg, _ = load(config)
    except ConfigError:
        return ""
    art = cfg.get("artifacts") if isinstance(cfg.get("artifacts"), dict) else {}
    return _abs(art.get("dir"))


def default_projects_root(config=None):
    """`artifacts.projects_root` of the root of the configuration file (global projects root); '' if none."""
    try:
        _, cfg, _ = load(config)
    except ConfigError:
        return ""
    art = cfg.get("artifacts") if isinstance(cfg.get("artifacts"), dict) else {}
    return _abs(art.get("projects_root"))


def default_stats_dir(config=None):
    """`stats.dir` of the root of the configuration file: the SINGLE directory of the statistics and of the dashboard
    (indexed by Claude Code session); '' if none (<JARVIS_ARTIFACTS_DIR>/.stats applies)."""
    try:
        _, cfg, _ = load(config)
    except ConfigError:
        return ""
    st = cfg.get("stats") if isinstance(cfg.get("stats"), dict) else {}
    return _abs(st.get("dir"))


def resolve(ref, config=None):
    """Company by id/name/number. Raises CompanyNotFound with the options."""
    _, comps = load_companies(config)
    c = find(comps, ref)
    if not c:
        raise CompanyNotFound(f"company '{ref}' not found. Options: " + ", ".join(x["id"] for x in comps))
    return c


def company_group(ref, config=None):
    """Group (subfolder of the artifacts) of the company."""
    return resolve(ref, config)["group"]


def company_language(ref, config=None):
    """Language of the company's artifacts (its own, the one of the root of the file or en)."""
    return resolve(ref, config)["language"]


def default_language(config=None):
    """`language` of the root of the configuration file; en without a file or without the field."""
    try:
        _, cfg, _ = load(config)
    except ConfigError:
        return DEFAULT_LANGUAGE
    return default_language_of(cfg)


def artifacts_label(c, config=None):
    """Artifacts directory the company uses, for display: its own or the global default."""
    own = c["artifacts"]["dir"]
    if own:
        return own
    default = os.environ.get(jp.ENV_BASE, "").strip() or default_artifacts_dir(config)
    return f"(default: {default})" if default else "(default: not configured)"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def github_label(c):
    """The company's GitHub Issues, in one line: repository and where the token comes from."""
    gh = c["github"]
    repo = gh["repo"] or "origin of the project"
    token = gh["token_source"] or f"token missing ({gh['token_env']})"
    board = gh.get("project")
    board_text = (f" · board {board['owner'] or '(owner of repo)'}/projects/{board['number']}" if board else "")
    return f"{repo} · {token}" + (f" · {gh['api_url']}" if gh["api_url"] else "") + board_text


def _token_label(c):
    j = c["jira"]
    if not j["enabled"]:
        return "disabled"
    return j["token_source"] or f"missing ({j['token_env']})"


def cmd_list(args):
    path, comps = load_companies(args.config)
    sug, reason = suggest(comps, args.root)
    if args.json:
        print(json.dumps({"config": path, "companies": [public(c) for c in comps],
                          "suggested": sug["id"] if sug else None, "reason": reason}, ensure_ascii=False, indent=2))
        return 0
    print(f"Configuration: {path}")
    rows = [("#", "id", "name", "artifacts", "group", "language", "cards", "jira", "email", "token", "jev")]
    for i, c in enumerate(comps, 1):
        github = c["tracker"] == "github"
        rows.append((str(i), c["id"], c["name"], artifacts_label(c, args.config), c["group"] or "-", c["language"],
                     ("github: " + (c["github"]["repo"] or "origin")) if github else "jira",
                     c["jira"]["base_url"] or "-", c["jira"]["email"] or "-",
                     (c["github"]["token_source"] or f"missing ({c['github']['token_env']})") if github else _token_label(c),
                     jev_label(c["jev"])))
    widths = [max(len(r[k]) for r in rows) for k in range(len(rows[0]))]
    for r in rows:
        print("  ".join(v.ljust(widths[k]) for k, v in enumerate(r)).rstrip())
    if sug:
        print(f"Suggested: {sug['id']} ({reason})")
    else:
        print("Suggested: none - ask the user which company")
    return 0


def cmd_resolve(args):
    c = resolve(args.ref, args.config)
    if args.json:
        print(json.dumps(public(c), ensure_ascii=False, indent=2))
        return 0
    lines = [("id", c["id"]), ("name", c["name"]), ("artifacts", artifacts_label(c, args.config)),
             ("projects", c["artifacts"]["projects_root"] or "(no root of its own)"), ("group", c["group"] or "(none)"),
             ("language", language_label(c["language"]) + " - language of the artifacts; --language only if the user asks for another"),
             ("cards", ("GitHub Issues - " + github_label(c) + " (github_issues_client.py --company " + c["id"] + ")")
              if c["tracker"] == "github" else "Jira"),
             ("jira", c["jira"]["base_url"] or "(not configured)"),
             ("site", (site_host(c["jira"]["base_url"]) or "(not configured)") + " - an Atlassian MCP is used only when it reaches this site"),
             ("email", c["jira"]["email"] or "(not configured)"),
             ("token", _token_label(c)), ("jev", jev_label(c["jev"]) + " - assisted decisions (jev_decide.py); never a gate"),
             ("custom agents", custom_agents_label(c["custom_agents"])),
             ("guardrails", guardrails_label(c["guardrails"]) + " - rules of every stage; read-only check after each exit gate"),
             ("tests", ac.tests_label(c["tests"]) + " - acceptance tests after the Validation (`tests <id>` lists the projects)"),
             ("memory", _memory().memory_label(c.get("memory")) + " - ai-memory server of the company (memory_server.py status)"),
             ("scripts", f"--company {c['id']}"),
             ("jira.ps1", f"-Company {c['id']}")]
    width = max(len(k) for k, _ in lines)
    for k, v in lines:
        print(f"{k:<{width}}  {v}")
    if c["tracker"] == "github":
        if not c["github"]["complete"]:
            print(f"WARNING: no GitHub token for '{c['id']}' ({c['github']['token_env']}) - run `python setups/setup.py "
                  f"--company {c['id']}` (reading the issues through the API will be unavailable; the GitHub MCP or the "
                  "gh CLI of the tool, when they reach the company's repository, or the pasted content still apply).", file=sys.stderr)
    elif not c["jira"]["complete"]:
        print(f"WARNING: Jira incomplete for '{c['id']}' - run `python setups/setup.py --company {c['id']}` "
              "(access through the API will be unavailable; the Atlassian MCP of the tool, when it reaches this company's site, "
              "or the pasted content still apply).", file=sys.stderr)
    return 0


def cmd_language(args):
    """Only the language code: the company's (when given), else the one of the root of the file, else the default."""
    if args.ref:
        print(resolve(args.ref, args.config)["language"])
    else:
        print(default_language(args.config))
    return 0


def site_host(base_url):
    """Host of an Atlassian site URL, lower case: what is compared with the sites the tool's MCP reaches."""
    u = (base_url or "").strip()
    if not u:
        return ""
    return (urllib.parse.urlsplit(u if "//" in u else "//" + u).hostname or "").lower()


def cmd_site(args):
    """Only the host of the company's Atlassian site (documents/atlassian-access.md, step 3 of the check)."""
    c = resolve(args.ref, args.config)
    host = site_host(c["jira"]["base_url"])
    if not host:
        print(f"jarvis_company: no Atlassian site for '{c['id']}' (`jira.base_url` empty): there is nothing to compare "
              "the MCP with - ask which site, or configure it in the usage file.", file=sys.stderr)
        return 2
    print(host)
    return 0


def cmd_env(args):
    c = resolve(args.ref, args.config)
    j = c["jira"]
    if c["tracker"] == "github" and not j["complete"]:
        values = {ENV_COMPANY: c["id"], ENV_LANGUAGE: c["language"]}  # the issues: github_issues_client.py --company <id>
    elif not j["complete"]:
        print(f"jarvis_company: Jira incomplete for '{c['id']}' ({_token_label(c)}): run `python setups/setup.py --company {c['id']}`.", file=sys.stderr)
        return 2
    else:
        values = {"JIRA_BASE_URL": j["base_url"], "JIRA_EMAIL": j["email"], "JIRA_API_TOKEN": c["_token"], ENV_COMPANY: c["id"],
                  ENV_LANGUAGE: c["language"]}
    if c["jev"]["complete"]:
        values[JEV_KEY_ENV] = c["jev"]["_key"]  # the company's key, under the SDK's default name (curl / TypeSafe SDK)
        values["JARVIS_JEV_MODEL"] = c["jev"]["model"]
    for name, value in values.items():
        if args.shell == "ps":
            print("$env:%s = '%s'" % (name, value.replace("'", "''")))
        else:
            print("export %s='%s'" % (name, value.replace("'", "'\\''")))
    return 0


def cmd_custom_agent(args):
    """The company's custom agent of a stage. 0 = configured and the file exists; 1 = none; 3 = file missing."""
    stage = custom_agent_stage(args.stage)
    if not stage:
        print(f"jarvis_company: stage '{args.stage}' does not accept a custom agent (only: "
              + ", ".join(CUSTOM_AGENT_STAGES) + ")", file=sys.stderr)
        return 2
    c = resolve(args.ref, args.config)
    a = c["custom_agents"]["stages"].get(stage)
    if args.json:
        print(json.dumps({"company": c["id"], "stage": stage, "agent": a}, ensure_ascii=False, indent=2))
    elif a:
        for k, v in (("stage", stage), ("agent", a["name"]), ("path", a["path"]), ("file", "ok" if a["exists"] else "MISSING")):
            print(f"{k:<6}  {v}")
    else:
        print(f"no custom agent for the stage {stage} of the company {c['id']}")
    if not a:
        return 1
    if not a["exists"]:
        print(f"jarvis_company: custom agent of {stage} not found: {a['path']} - warn in the stage summary, record "
              "`stats.py custom-agent ... --result MISSING` and proceed.", file=sys.stderr)
        return 3
    return 0


def cmd_pr_agent(args):
    """The company's pull request agent, as the scripts read it. 0 = valid; 1 = none; 3 = file missing; 4 = invalid."""
    import pr_settings
    c = resolve(args.ref, args.config)
    path, cfg, _ = load(args.config)
    found = pr_settings.agent(cfg, c["id"], os.path.dirname(path))
    if args.json:
        print(json.dumps({"company": c["id"], "agent": {k: v for k, v in (found or {}).items() if k != "rules"} or None},
                         ensure_ascii=False, indent=2))
    elif not found:
        print(f"no pull request agent for the company {c['id']}: the configuration (pr) decides")
    else:
        print(f"agent   {found['name']}  ({found['path']})")
        print(f"branch  {found['branch'] or '- (the configuration)'}")
        for t in found["targets"]:
            print(f"target  {t['base']}  labels={','.join(t['labels']) or '-'}  draft="
                  f"{'-' if t['draft'] is None else str(t['draft']).lower()}")
        for e in found["errors"]:
            print(f"ERROR   {e}")
    if not found:
        return 1
    if not os.path.isfile(found["path"]):
        return 3
    return 4 if found["errors"] else 0


def cmd_guardrails(args):
    """The company's guardrails agent. 0 = configured and the file exists; 1 = none; 3 = file missing."""
    c = resolve(args.ref, args.config)
    g = c["guardrails"]
    same = [s for s in CUSTOM_AGENT_STAGES if g and (c["custom_agents"]["stages"].get(s) or {}).get("path") == g["path"]]
    if args.json:
        print(json.dumps({"company": c["id"], "guardrails": g, "same_as_custom_agent": same}, ensure_ascii=False, indent=2))
    elif g:
        for k, v in (("agent", g["name"]), ("path", g["path"]), ("file", "ok" if g["exists"] else "MISSING")):
            print(f"{k:<6}  {v}")
        if same:
            print(f"same    custom agent of {', '.join(same)}: in that stage it runs once, as the guardrail")
    else:
        print(f"no guardrails agent for the company {c['id']}")
    if not g:
        return 1
    if not g["exists"]:
        print(f"jarvis_company: guardrails agent not found: {g['path']} - warn in the stage summary, record "
              "`stats.py guardrail ... --result MISSING` and proceed.", file=sys.stderr)
        return 3
    return 0


def _projects_root(c, config=None):
    """Root of the company's repositories: its own, else the global one of the file ('' if none)."""
    return c["artifacts"]["projects_root"] or os.environ.get(jp.ENV_PROJECTS_ROOT, "").strip() or default_projects_root(config)


def cmd_tests(args):
    """Acceptance tests of the company. Without --project: the projects of the tests file. With it: the profile of one
    repository, resolved. 0 = ok; 1 = nothing to run; 3 = the file is missing; 4 = invalid (or --check found a gap)."""
    c = resolve(args.ref, args.config)
    t = c["tests"]
    if not t or not t["enabled"]:
        reason = "no tests file configured (`tests.file`)" if not t else "turned off (`tests.enabled: false`)"
        if args.json:
            print(json.dumps({"company": c["id"], "tests": t, "skip": reason}, ensure_ascii=False, indent=2))
        else:
            print(f"no acceptance tests for the company {c['id']}: {reason}")
        return 1
    if not t["exists"]:
        print(f"jarvis_company: tests file not found: {t['path']} - warn in the stage summary and proceed without the "
              f"acceptance tests (create it with `python setups/setup.py --enable tests --company {c['id']}`).", file=sys.stderr)
        return 3
    try:
        data = ac.load(t["path"])
    except ac.TestsConfigError as e:
        print(f"jarvis_company: {e}", file=sys.stderr)
        return 4
    errors, warnings = ac.validate(data)
    profile, skip = None, ""
    root = os.path.abspath(args.root)
    top = jp._git_toplevel(root) or root
    if not errors and (args.project or args.check):
        ref = args.project or jp.detect_project(root)  # the repository's name, also from a linked worktree
        try:
            profile = ac.resolve_project(data, ref, company_id=c["id"], projects_root=_projects_root(c, args.config), root=top,
                                         base_dir=os.path.dirname(t["path"]))
        except ac.TestsConfigError as e:
            errors.append(str(e))
        if not errors and profile is None:
            skip = f"the repository '{ref}' has no entry in `projects`"
        if profile and args.check:
            more_errors, more_warnings = ac.check_machine(profile)
            errors += more_errors
            warnings += more_warnings
    if args.json:
        print(json.dumps({"company": c["id"], "file": t["path"], "errors": errors, "warnings": warnings, "skip": skip or None,
                          "projects": [ac._ident(p) for p in ac._entries(data, "projects")], "profile": profile},
                         ensure_ascii=False, indent=2))
    else:
        print(f"file      {t['path']}")
        if profile:
            _print_profile(profile)
        elif not errors:
            _print_projects(data)
        for w in warnings:
            print(f"WARNING   {w}")
        for e in errors:
            print(f"ERROR     {e}")
        if skip:
            print(f"skip      {skip}: the acceptance tests stage does not run here (warn in the stage summary)")
        print("result=" + ("INVALID" if errors else "SKIP" if skip else "OK"))
    return 4 if errors else 1 if skip else 0


def _print_projects(data):
    rows = [("project", "repo", "environment", "target", "kinds", "suite", "depends on")]
    for p in ac._entries(data, "projects"):
        s = ac.project_settings(data, p)
        env = ac._environment(data, s)
        rows.append((ac._ident(p), str(s.get("repo") or ac._ident(p)), str(s.get("environment") or "-"), str(env.get("target") or "-"),
                     ",".join(s.get("kinds") or []) or "-", str(s.get("suite") or "-"), ", ".join(s.get("depends_on") or []) or "-"))
    widths = [max(len(r[k]) for r in rows) for k in range(len(rows[0]))]
    for r in rows:
        print("  ".join(v.ljust(widths[k]) for k, v in enumerate(r)).rstrip())
    for name in ("environments", "accounts", "data", "recipes"):
        ids = [ac._ident(e) for e in ac._entries(data, name)]
        print(f"{name:<12}  {', '.join(ids) or '-'}")


def _print_profile(p):
    ready = p.get("ready") if isinstance(p.get("ready"), dict) else {}
    auth = p.get("auth") if isinstance(p.get("auth"), dict) else {}
    lines = [("project", f"{p['id']} (repo {p['repo']})"), ("dir", p.get("dir") or "(not found)"),
             ("environment", f"{p['environment']['id']} - target {p['target']}" + (" (protected)" if p["environment"]["protected"] else "")),
             ("suite", f"{p.get('suite')} - kinds {', '.join(p.get('kinds') or [])}"),
             ("env file", p.get("env_file") or "(none: the project's own commands load what they load)"),
             ("up", p.get("up") or "-"), ("ready", ready.get("url") or "-"), ("seed", p.get("seed") or "-"), ("down", p.get("down") or "-"),
             ("base url", p.get("base_url") or "-"), ("api url", p.get("api_url") or "-"),
             ("auth", str(auth.get("mode")) + (f" (account {auth['account']})" if auth.get("account") else "")
              + (" - needs a person: never in the unattended flow" if p.get("interactive_auth") else "")),
             ("starts first", " -> ".join(d["id"] for d in p["depends_on"]) or "-"),
             ("accounts", ", ".join(a.get("id", "?") for a in p["accounts"]) or "-"),
             ("data", ", ".join(d.get("id", "?") for d in p["data"]) or "-"),
             ("recipes", ", ".join(r.get("id", "?") for r in p["recipes"]) or "-")]
    width = max(len(k) for k, _ in lines)
    for k, v in lines:
        print(f"{k:<{width}}  {v}")
    for s in p["secrets"]:  # never the value: only where it comes from and whether it is there
        print(f"{'secret':<{width}}  {s['name']} <- {s['env']} ({'set' if s['set'] else 'MISSING'})")


def main(argv=None):
    p = argparse.ArgumentParser(prog="jarvis_company.py", description="Companies configured in Jarvis IA (Jira per company).")
    p.add_argument("--config", default=None, help=f"configuration file (default: ${ENV_CONFIG}, setups/jarvis.config.json, ~/.jarvis/config.json)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("list", help="Lists the companies and the suggestion for the current repository")
    sp.add_argument("--root", default=".", help="Repository directory (to suggest the company by the position in JARVIS_PROJECTS_ROOT)")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_list)

    sp = sub.add_parser("resolve", help="Confirms a company by id, name or number")
    sp.add_argument("ref")
    sp.add_argument("--root", default=".", help="Repository directory (accepted for symmetry with `list`; the resolution does not depend on it)")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_resolve)

    sp = sub.add_parser("language", help="Prints only the language code of what is generated: the company's, else the root's, else en")
    sp.add_argument("ref", nargs="?", default=None, help="id, name or number of the company (omitted: the language of the root of the file)")
    sp.set_defaults(fn=cmd_language)

    sp = sub.add_parser("site", help="Prints only the host of the company's Atlassian site (to compare with the site of the tool's MCP)")
    sp.add_argument("ref")
    sp.set_defaults(fn=cmd_site)

    sp = sub.add_parser("env", help="Prints the company's JIRA_BASE_URL/JIRA_EMAIL/JIRA_API_TOKEN (use only with eval; contains the token)")
    sp.add_argument("ref")
    sp.add_argument("--shell", choices=["sh", "ps"], default="sh")
    sp.set_defaults(fn=cmd_env)

    sp = sub.add_parser("custom-agent", help="Prints the company's custom agent of a stage (execute, validation, delivery)")
    sp.add_argument("ref")
    sp.add_argument("--stage", required=True, help="execute | validation | delivery (aliases: implement, validacao, entrega, resume)")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_custom_agent)

    sp = sub.add_parser("pr-agent", help="Prints the company's pull request agent (branch, targets) as the scripts read it")
    sp.add_argument("ref")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_pr_agent)

    sp = sub.add_parser("guardrails", help="Prints the company's guardrails agent (rules of every stage of jarvis-dev and jarvis-sdlc)")
    sp.add_argument("ref")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_guardrails)

    sp = sub.add_parser("tests", help="Acceptance tests of the company: the projects of its tests file, or the profile of one repository")
    sp.add_argument("ref")
    sp.add_argument("--project", default=None, help="repository (name or id of the entry of `projects`); with --check and without it, the one of --root")
    sp.add_argument("--root", default=".", help="Repository directory (the project of the card and the base to find its neighbours)")
    sp.add_argument("--check", action="store_true", help="also checks what the profile needs on this machine: repositories, env files and secrets")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_tests)

    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except ConfigError as e:
        print(f"jarvis_company: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
