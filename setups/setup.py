#!/usr/bin/env python3
"""
setup.py - unified Jarvis IA setup, driven by a configuration file.

Installs the skills and the agents, sets the artifacts directory and configures Jira, JEV and
RTK in a single cross-platform command (stdlib only).

USAGE configuration file: a single one, outside the repository, read by the skills on every run - editing
a parameter in it takes effect right away, without running the setup again:
  - user scope with install.project_dir: <install.project_dir>/jarvis.config.json (e.g. C:\\Users\\voce\\source\\IA\\
    jarvis.config.json), next to the plugin folder - the plugin folder is moved to .backup on every installation,
    the file is not;
  - without install.project_dir: ~/.jarvis/config.json;
  - --config <caminho> wins in any case.
The JARVIS_CONFIG variable points to it. On the first run it is created from a seed, the first one
that exists: JARVIS_CONFIG (previous installation), ~/.jarvis/config.json or setups/jarvis.config.example.json
(the template, without credentials).

Previous installation: the setup completes the usage file with the new properties of the template (setups/
config_template.py), at any level and in each company, with the value null ("not filled in"); it never changes an
existing value, keeps properties it does not know (and lists them) and makes a backup (<arquivo>.bak-<data>) first.

Behaviour (per tool: installation, artifacts directory, Jira):
  1. If the data exists (and is not empty) in the configuration file, it is used.
  2. If it does not exist (or is null), the setup asks the user (the Jira token is typed without echo).
  3. If the user does not answer (empty Enter), that tool is marked as
     disabled in the file and will NOT be used - the setup does not ask again in the
     next runs (re-enable it with --enable <ferramenta> or by editing the file).

Per company: the jarvis-dev skill is used in projects of different companies, so
Jira AND the artifacts directory are configured per company, in the "companies" block of the
file (id, name, the artifacts block with dir and projects_root, the jira block with base_url,
email, token and store_token, and the optional group). There is no global "jira" block: turning
Jira on and off is per company (jira.enabled inside each one; --enable/--disable/
--remove jira act on all the companies or only on the one of --company). Step [2/3] asks for the
artifacts directory of each company (Enter = uses the global default of the same step) and step [3/3]
completes and tests the Jira of each one (empty Enter disables the Jira of that company).
The skill asks which company in the first step of the flow (scripts/
jarvis_company.py list).

JEV (TypeSafe "System One", a decision model - not an LLM): step [4/5] configures the API
key per company ("jev" block inside each one: enabled, api_key, store_key, model, shadow)
and, SEPARATELY, the "jev" block at the root of the file, used only by the `jarvis` skill (router),
which runs before a company exists. Every block starts with enabled = false (the text of the spec and of the
card goes to an external API; turning it on is an explicit decision): `--enable jev [--company <id> |
--jev-global]` turns it on and asks for the key; `--disable jev` turns it off without deleting; `--remove jev`
deletes keys. Key in the file (store_key = true) or in the TYPESAFE_API_KEY_<ID> variable (company)
/ TYPESAFE_API_KEY (root). The skill records the JEV state when it announces the company.

RTK (Rust Token Killer, a proxy that summarizes the output of the commands before it reaches the LLM): step [5/5] only
checks the "rtk" block at the root of the file (enabled, exclude) and whether the `rtk` executable is on the PATH - it does
not install anything nor touch the Claude Code settings.json (the RTK hook lives in the frontmatter of the skills and of
the installed agents and only applies to them). Enabled with `rtk` present, it turns on `suppress_hook_warning` in RTK's
own config.toml (backup first; `rtk_bridge.py quiet`). Without the block, it starts off; `--enable rtk` / `--disable rtk`
/ `--remove rtk`.

What it writes:
  - the usage file (with "store_token": true in the company, its token also stays in the
    file, in plain text)
  - User environment variables             JARVIS_CONFIG (path of the usage file, for the
                                           scripts at run time) and, per company with
                                           store_token = false, JIRA_API_TOKEN_<ID> (e.g.
                                           JIRA_API_TOKEN_ACME) - Windows: HKCU\\Environment;
                                           Linux/macOS: marked blocks in ~/.profile and in the
                                           PowerShell profile (compatible with the .ps1 scripts)
  - Skills/agents/documents                through install.py (same destinations)

Usage:
  python setups/setup.py                                   # interactive: uses the file and asks for what is missing
  python setups/setup.py --show                            # shows the configuration (token masked)
  python setups/setup.py --artifacts-dir D:\\jarvis --target claude --scope user
  python setups/setup.py --company acme --jira-base-url acme --jira-email eu@acme.com   # one company (created if it does not exist); token asked without echo
  python setups/setup.py --company acme --company-name "Grupo Acme"                     # name shown in the options
  python setups/setup.py --company acme --company-artifacts-dir D:\\acme\\artefatos --company-projects-root C:\\Projetos\\Acme
  python setups/setup.py --company acme --company-language en                          # language of the company's artifacts (default: root language, otherwise en)
  python setups/setup.py --language pt-BR                                              # default language for companies without a language of their own
  python setups/setup.py --disable jira [--company acme]    # disables the Jira of all the companies (or of one)
  python setups/setup.py --enable jira [--company acme]     # re-enables and asks again (all, or one)
  python setups/setup.py --remove jira [--company acme]     # deletes tokens + Jira credentials (all, or one)
  python setups/setup.py --disable artifacts               # disables a global tool (install | artifacts)
  python setups/setup.py --enable jev --company acme        # turns on the company's JEV and asks for the key (without echo); tests the API
  python setups/setup.py --enable jev --jev-global         # turns on the JEV of the /jarvis router (root block)
  python setups/setup.py --company acme --jev-api-key ... --jev-model jev-1.13.0 --jev-shadow on   # through flags
  python setups/setup.py --disable jev [--company acme | --jev-global]   # turns it off without deleting the key
  python setups/setup.py --remove jev [--company acme | --jev-global]    # deletes keys and the block
  python setups/setup.py --enable rtk                      # turns on RTK in the skills (needs `rtk` on the PATH)
  python setups/setup.py --disable rtk                     # turns off RTK without deleting the block
  python setups/setup.py --non-interactive                 # never asks: uses file/flags; what is missing stays disabled in this run

Exit codes: 0 ok, 1 failure (e.g. Jira test failed), 2 usage error.
"""

import argparse
import datetime
import getpass
import json
import os
import re
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))  # scripts shared by the skills

import jarvis_company as jc  # noqa: E402  (companies: the same reading the skill uses at run time)
import atlassian_compat as atl  # noqa: E402  (deployment and API version of the Atlassian sites)
import config_template  # noqa: E402  (template of the file's properties)
import acceptance_config as ac  # noqa: E402  (tests file of a company)

CONFIG_FILENAME = "jarvis.config.json"
EXAMPLE_CONFIG = config_template.EXAMPLE_PATH
HOME_CONFIG = os.path.join(os.path.expanduser("~"), ".jarvis", "config.json")
CONFIG_PATH = HOME_CONFIG  # usage file, resolved in main() (resolve_config)
_UNKNOWN_LOGGED = False
IS_WINDOWS = os.name == "nt"

MARKERS = {
    "artifacts": ("# >>> jarvis-artifacts >>>", "# <<< jarvis-artifacts <<<"),
    "jira": ("# >>> jarvis-jira >>>", "# <<< jarvis-jira <<<"),
    "jev": ("# >>> jarvis-jev >>>", "# <<< jarvis-jev <<<"),
    "config": ("# >>> jarvis-config >>>", "# <<< jarvis-config <<<"),
}
SH_QUOTE = "'" + chr(92) + "''"  # closes the quote, escapes one quote and reopens: the '\'' of sh
_VAR_LINE_RE = re.compile(r"^\s*(?:export\s+|\$env:)([A-Za-z_][A-Za-z0-9_]*)\s*=")

TOOLS = ("install", "artifacts", "jira", "jev", "rtk", "tests")
DEFAULT_LANGUAGE = "en"
JEV_KEYS_URL = "https://console.typesafe.ai/keys"
LANGUAGE_RE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")  # pt-BR, en, es, en-US
YES_PREFIXES = ("y", "s")  # "y" (yes); "s" (sim) is still accepted


def step(msg):
    print(f"  [{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------- #
# Usage configuration file (<install.project_dir>/jarvis.config.json or ~/.jarvis/config.json)
# --------------------------------------------------------------------------- #

def _read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def live_config_path(cfg, args):
    """Where the usage file lives: in the installation folder (user scope with install.project_dir), outside the plugin
    folder, which each installation moves to .backup and builds again; otherwise in ~/.jarvis/config.json."""
    inst = cfg.get("install") if isinstance(cfg.get("install"), dict) else {}
    scope = args.scope or inst.get("scope") or "user"
    project_dir = args.project_dir or inst.get("project_dir") or ""
    if scope == "user" and project_dir:
        return os.path.join(os.path.abspath(os.path.expanduser(str(project_dir).strip().strip('"'))), CONFIG_FILENAME)
    return HOME_CONFIG


def resolve_config(args):
    """(usage file, seed). Seed != None: the usage file does not exist yet and is created from it.

    --config wins. Without it, the seed is the first that exists among JARVIS_CONFIG (previous installation) and
    ~/.jarvis/config.json; with none, jarvis.config.example.json. The usage file comes from the `install` block of the seed (live_config_path).
    """
    if args.config:
        path = os.path.abspath(os.path.expanduser(args.config))
        return path, (None if os.path.isfile(path) else (EXAMPLE_CONFIG if os.path.isfile(EXAMPLE_CONFIG) else None))
    env = jc.env_config()
    cands = ([os.path.abspath(os.path.expanduser(env))] if env else []) + [HOME_CONFIG]
    seeds = [c for c in cands if os.path.isfile(c)]
    seed = seeds[0] if seeds else (EXAMPLE_CONFIG if os.path.isfile(EXAMPLE_CONFIG) else None)
    live = live_config_path(_read_json(seed) if seed else {}, args)
    if os.path.isfile(live):
        return live, None
    return live, seed


def load_config():
    if not os.path.isfile(CONFIG_PATH):
        return {}
    try:
        with open(CONFIG_PATH, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"setup: warning - could not read {CONFIG_PATH} ({e}); going on without it.", file=sys.stderr)
        return {}


def backup_config(reason):
    """Copy of the usage file before its structure changes: <arquivo>.bak-YYYYMMDD-HHMMSS."""
    if not os.path.isfile(CONFIG_PATH):
        return None
    dest = f"{CONFIG_PATH}.bak-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    shutil.copy2(CONFIG_PATH, dest)
    step(f"Configuration: backup in {dest} ({reason})")
    return dest


def save_config(cfg):
    """Writes the usage file already completed with the template properties that are missing (config_template.upgrade)."""
    global _UNKNOWN_LOGGED
    added, unknown = config_template.upgrade(cfg)
    if added:
        step(f"Configuration: {len(added)} new property(ies) added without a value (null): " + ", ".join(added))
    if unknown and not _UNKNOWN_LOGGED:
        step("Configuration: unknown property(ies), kept in the file: " + ", ".join(unknown))
        _UNKNOWN_LOGGED = True
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")


def mask(value):
    if not value:
        return "(empty)"
    if len(value) <= 8:
        return "********"
    return value[:4] + "..." + value[-4:] + f" ({len(value)} characters)"


# --------------------------------------------------------------------------- #
# Persistent environment variables (same destination as the .ps1 scripts)
# --------------------------------------------------------------------------- #

def _broadcast_env_change():
    """Windows: tells the system that HKCU\\Environment changed (new processes see it)."""
    try:
        import ctypes
        HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x1A, 0x0002
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment", SMTO_ABORTIFHUNG, 5000, None)
    except Exception:
        pass  # best effort


def _win_set_user_env(name, value):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
        if value is None:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def _unix_profile_paths():
    home = os.path.expanduser("~")
    pwsh_profile = os.path.join(home, ".config", "powershell", "profile.ps1")
    return [(os.path.join(home, ".profile"), "sh"), (pwsh_profile, "ps")]


def _unix_set_block(path, marker, updates):
    """Merges `updates` ({NAME: ready line | None}) into the marked block, preserving the other variables.

    The Jira block keeps one token per company (JIRA_API_TOKEN_<ID>); writing one company
    must not delete the others.
    """
    start, end = marker
    content = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            content = f.read()
    m = re.search(re.escape(start) + r"\r?\n([\s\S]*?)" + re.escape(end), content)
    existing = m.group(1).splitlines() if m else []
    keep = []
    for ln in existing:
        vm = _VAR_LINE_RE.match(ln)
        if not ln.strip() or (vm and vm.group(1) in updates):
            continue
        keep.append(ln)
    keep += [line for line in updates.values() if line is not None]
    pattern = re.escape(start) + r"[\s\S]*?" + re.escape(end) + r"\r?\n?"
    content = re.sub(pattern, "", content)
    if keep:
        if content and not content.endswith("\n"):
            content += "\n"
        content += start + "\n" + "\n".join(keep) + "\n" + end + "\n"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def persist_env(tool, values):
    """Writes (or removes, with the value None) user environment variables.

    tool: 'artifacts', 'jira' or 'config' (defines the marked block on Unix).
    values: {NAME: value|None}
    """
    for name, value in values.items():
        if value is not None:
            os.environ[name] = value
        else:
            os.environ.pop(name, None)
    if IS_WINDOWS:
        for name, value in values.items():
            _win_set_user_env(name, value)
        _broadcast_env_change()
        return
    for path, kind in _unix_profile_paths():
        updates = {}
        for n, v in values.items():
            if v is None:
                updates[n] = None
            elif kind == "sh":
                updates[n] = "export %s='%s'" % (n, v.replace("'", SH_QUOTE))
            else:
                updates[n] = "$env:%s = '%s'" % (n, v.replace("'", "''"))
        _unix_set_block(path, MARKERS[tool], updates)


# --------------------------------------------------------------------------- #
# Questions
# --------------------------------------------------------------------------- #

def ask(prompt, default=None, secret=False, non_interactive=False):
    """Asks the user. Returns None when not answered (tool disabled)."""
    if non_interactive:
        return default
    suffix = f" [{default}]" if default else " (empty Enter = do not use)"
    try:
        answer = (getpass.getpass if secret else input)(f"{prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    return answer or default


# --------------------------------------------------------------------------- #
# Jira
# --------------------------------------------------------------------------- #

def normalize_base_url(value):
    """scheme + host of a Cloud site; a self-hosted Jira keeps its context path (https://jira.acme.com/jira)."""
    return atl.normalize_base_url(value)


def test_jira(base_url, email, token, settings=None):
    """Tests the credentials on the API the site has: detects the deployment and version (a *.atlassian.net site is
    Cloud without a network call; any other host is asked through serverInfo) and reads `myself` with the detected
    version and authentication. Returns (ok, message)."""
    import jira_client
    try:
        client = jira_client.Client(base_url, email, token, settings=settings)
        caps = atl.jira_caps(base_url, settings, email, token, refresh=not atl.is_cloud_host(base_url))
        client._caps = caps
        name = client.myself().get("name") or "?"
    except jira_client.JiraError as e:
        status = getattr(e, "status", None)
        hint = {401: "invalid/revoked email, user or token", 403: "no permission", 404: "wrong URL"}.get(status, "")
        return False, (f"HTTP {status} {hint}".strip() if status else str(e))
    except atl.AtlassianError as e:
        return False, str(e)
    kind = "Jira Cloud" if caps["deployment"] == "cloud" else "Jira Server / Data Center"
    version = ".".join(str(v) for v in caps["version"])
    return True, f"connected as {name} ({kind}{' ' + version if version else ''}, REST v{caps['api']}, {caps['auth']} auth)"


COMPANY_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,39}$")


def company_targets(cfg, args, create=False):
    """Target companies of an operation: only the one of --company (created if create=True) or all the listed ones."""
    if args.company:
        if create:
            return [ensure_company(cfg, args)]
        c = find_company(cfg.get("companies") or [], args.company)
        if not c:
            print(f"setup: company '{args.company}' not found. Options: "
                  + (", ".join(x.get("id", "?") for x in cfg.get("companies") or [] if isinstance(x, dict)) or "none"), file=sys.stderr)
            return None
        return [c]
    return [c for c in cfg.get("companies") or [] if isinstance(c, dict) and c.get("id")]


def find_company(companies, ref):
    ref = (ref or "").strip().lower()
    for c in companies:
        if isinstance(c, dict) and (str(c.get("id", "")).strip().lower() == ref or str(c.get("name", "")).strip().lower() == ref):
            return c
    return None


def new_company(cid, name=None, group=None):
    return {"id": cid, "name": name or cid, "group": group or "", "jira": {}}


def ask_new_company(args):
    """Asks for the id, name and group of a new company. None when the user does not answer."""
    cid = ask("Company id (short, in lowercase, e.g. acme)", non_interactive=args.non_interactive)
    if not cid:
        return None
    cid = cid.strip().lower()
    if not COMPANY_ID_RE.match(cid):
        print(f"setup: invalid company id: {cid} (lowercase letters, digits, dot, hyphen or underscore)", file=sys.stderr)
        return None
    name = ask("Company name (shown in the options)", default=cid.upper(), non_interactive=args.non_interactive) or cid
    return new_company(cid, name)


def ensure_company(cfg, args):
    """Company of --company: created if it does not exist (with --company-name/--company-group). None without --company."""
    if not args.company:
        return None
    companies = cfg.setdefault("companies", [])
    cid = args.company.strip().lower()
    c = find_company(companies, cid)
    if not c:
        c = new_company(cid, args.company_name, args.company_group)
        companies.append(c)
        step(f"Company '{cid}' added.")
    if args.company_name:
        c["name"] = args.company_name
    if args.company_group is not None:
        c["group"] = args.company_group
    if args.company_language:
        c["language"] = args.company_language.strip()
    return c


def configure_company_artifacts(company, cfg, args, targeted):
    """Artifacts directory (and repositories root) OF THE COMPANY ITSELF. Enter = uses the global default."""
    label = company.get("name") or company["id"]
    own = company.get("artifacts") if isinstance(company.get("artifacts"), dict) else None
    default_dir = (cfg.get("artifacts") or {}).get("dir") or os.environ.get("JARVIS_ARTIFACTS_DIR") or ""
    path = (args.company_artifacts_dir if targeted else None) or (own or {}).get("dir") or ""
    if not path and (own or {}).get("dir") is None:  # null/absent = not answered yet; "" = uses the default
        path = ask(f"[{label}] Artifacts directory of this company (Enter = default" + (f": {default_dir}" if default_dir else "") + ")",
                   non_interactive=args.non_interactive) or ""
    projects_root = (args.company_projects_root if targeted else None) or (own or {}).get("projects_root") or ""
    if not projects_root and (own or {}).get("projects_root") is None:
        projects_root = ask(f"[{label}] Repositories root of this company (e.g. C:\\dev\\Projetos\\Acme; Enter = none)",
                            non_interactive=args.non_interactive) or ""
    art = {"dir": "", "projects_root": ""}
    if path:
        path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
        if os.path.exists(path) and not os.path.isdir(path):
            print(f"setup: the path exists and is not a directory: {path}", file=sys.stderr)
            return False
        os.makedirs(path, exist_ok=True)
        art["dir"] = path
    if projects_root:
        art["projects_root"] = os.path.abspath(os.path.expanduser(projects_root.strip().strip('"')))
    company["artifacts"] = art
    where = art["dir"] or ("default" + (f" ({default_dir})" if default_dir else " (root artifacts.dir)"))
    step(f"[{label}] artifacts: {where}" + (f"; repositories root: {art['projects_root']}" if art["projects_root"] else ""))
    return True


def configure_company_language(company, cfg, args, targeted):
    """Language of the company's artifacts (short code: pt-BR, en, es). Enter = the global default (root language) or en."""
    label = company.get("name") or company["id"]
    default = company.get("language") or cfg.get("language") or DEFAULT_LANGUAGE
    if targeted and args.company_language:
        lang = args.company_language
    else:
        lang = ask(f"[{label}] Language of the artifacts (code, e.g. pt-BR, en, es)", default=default, non_interactive=args.non_interactive) or default
    lang = str(lang).strip()
    if not LANGUAGE_RE.match(lang):
        print(f"setup: invalid language for {label}: {lang} (use a code such as pt-BR, en or es)", file=sys.stderr)
        return False
    company["language"] = lang
    step(f"[{label}] Language of the artifacts: {lang}")
    return True


def test_github(api_url, repo, token):
    """Reads the repository of the issues (or the account, without a repository). Returns (ok, message)."""
    import github_api
    try:
        if repo:
            data = github_api.request(api_url, token, "GET", f"/repos/{repo}", timeout=20) or {}
            if data.get("has_issues") is False:
                return False, f"the issues of {repo} are turned off"
            return True, f"repository {data.get('full_name') or repo} reached"
        data = github_api.request(api_url, token, "GET", "/user", timeout=20) or {}
        return True, f"connected as {data.get('login', '?')} (repository: the origin of each project)"
    except github_api.GitHubApiError as e:
        hint = {401: "invalid/revoked token", 403: "no permission (Issues of the repository)", 404: "repository not found or not visible to the token"}.get(e.status, "")
        return False, f"HTTP {e.status} {hint}".strip() if e.status else str(e)


def test_github_board(api_url, token, board):
    """Reads the board and its status field. Returns (ok, message): the columns found, or why it failed."""
    import github_api
    import github_issues_client as gic
    url = github_api.graphql_url_for(api_url)
    name = f"{board['owner']}/projects/{board['number']}"
    try:
        data = github_api.graphql(None, token, gic.GQL_PROJECT, {"owner": board["owner"], "number": board["number"]},
                                  timeout=20, url=url)
        project = ((data.get("repositoryOwner") or {}).get("projectV2")) or {}
        if not project.get("id"):
            return False, f"board {name} not found, or the token cannot see it (Projects permission of its owner)"
        data = github_api.graphql(None, token, gic.GQL_FIELD, {"project": project["id"], "field": board["status_field"]},
                                  timeout=20, url=url)
        field = ((data.get("node") or {}).get("field")) or {}
        if not isinstance(field.get("options"), list):
            return False, f"the board {name} has no single-select field '{board['status_field']}'"
        columns = ", ".join(str(o.get("name")) for o in field["options"])
        return True, f"board '{project.get('title')}' reached; columns of {field.get('name')}: {columns}"
    except github_api.GitHubApiError as e:
        if "INSUFFICIENT_SCOPES" in (e.detail or "") or "not accessible" in str(e).lower():
            return False, f"the token has no Projects permission on {name} (read; write to move the status)"
        return False, str(e)


def configure_github(company, args, targeted):
    """GitHub Issues of ONE company (tracker = github): repository and token. False only when the connection test fails."""
    import github_issues_client as gic
    cid = company["id"]
    label = company.get("name") or cid
    gh = company.get("github") if isinstance(company.get("github"), dict) else {}
    company["github"] = gh
    env_token = jc.github_token_env_name(cid)
    repo = (args.github_repo if targeted else None) or gh.get("repo") or ""
    api_url = (args.github_api_url if targeted else None) or gh.get("api_url") or ""
    token = (args.github_token if targeted else None) or gh.get("token") or os.environ.get(env_token) or ""
    project = getattr(args, "github_project", None) if targeted else None
    current = gh.get("project") if isinstance(gh.get("project"), dict) else {}
    if project is None and current.get("number") is None and not args.non_interactive:
        project = ask(f"[{label}] GitHub Projects board of the cards (https://github.com/orgs/<owner>/projects/<n>; "
                      "Enter = none, the statuses are labels)", default="") or ""
    if project is not None:
        board = gic.parse_board(project) if str(project).strip().lower() not in ("", "none", "-") else None
        if str(project).strip().lower() not in ("", "none", "-") and not board:
            print(f"setup: invalid board for {label}: {project} (use the URL https://github.com/orgs/<owner>/projects/<n>)",
                  file=sys.stderr)
            return False
        current = dict(board, status_field=current.get("status_field") or None) if board else {"owner": "", "number": "", "status_field": None}
        gh["project"] = current
    if not repo and gh.get("repo") is None:
        repo = ask(f"[{label}] Repository of the issues (owner/name; Enter = the origin remote of each project)",
                   non_interactive=args.non_interactive) or ""
    parsed = gic.parse_repo(repo) if repo else None
    if repo and not parsed:
        print(f"setup: invalid repository for {label}: {repo} (use owner/name)", file=sys.stderr)
        return False
    if parsed and parsed[0] and parsed[0] != "github.com" and not api_url:
        api_url = f"https://{parsed[0]}/api/v3"
    if api_url and not str(api_url).strip().lower().startswith("https://"):
        print(f"setup: invalid GitHub API address for {label}: {api_url} (it must be https://; the token would travel in "
              "clear text)", file=sys.stderr)
        return False
    repo = parsed[1] if parsed else ""
    if not token:
        step("Create a fine-grained token with the permission Issues (read and write) of the repository; the same token "
             "opens the pull requests of jarvis-sdlc (Contents and Pull requests)")
        token = ask(f"[{label}] GitHub token (not shown while typing)", secret=True, non_interactive=args.non_interactive) or ""
    gh.update({"repo": repo or "", "api_url": api_url or None})
    board = gic.parse_board(gh.get("project"))
    if board and not board["owner"]:
        if not repo:
            print(f"setup: the board of {label} needs its owner (github.project.owner) when the repository comes from "
                  "the origin of each project", file=sys.stderr)
            return False
        board["owner"] = repo.split("/")[0]
    if not token:
        step(f"[{label}] no GitHub token - reading the issues through the API is unavailable (the GitHub MCP or the gh CLI "
             f"of the tool, or the pasted content, still apply). Later: python setups/setup.py --company {cid} --tracker github")
        return True
    if args.skip_test:
        ok, msg = True, "test skipped (--skip-test)"
    else:
        step(f"[{label}] Testing GitHub" + (f" ({repo})" if repo else "") + " ...")
        ok, msg = test_github(api_url.rstrip("/") if api_url else "https://api.github.com", repo, token)
    if not ok:
        print(f"setup: the GitHub test of {label} failed ({msg}). Nothing was written for this company; fix it and run again (or use --skip-test).", file=sys.stderr)
        return False
    step(f"[{label}] GitHub: {msg}")
    if board and not args.skip_test:
        ok, msg = test_github_board(api_url.rstrip("/") if api_url else "https://api.github.com", token, board)
        if not ok:
            print(f"setup: the board test of {label} failed ({msg}). Nothing was written for this company; fix it and "
                  "run again (or use --skip-test).", file=sys.stderr)
            return False
        step(f"[{label}] GitHub Projects: {msg} - map the statuses of the flow in sdlc.github_status")
    store = gh.get("store_token")
    if store is None and not args.non_interactive:
        answer = ask(f"[{label}] Also keep the token in the configuration file? (it stays in plain text) y/N", default="n")
        store = str(answer).lower().startswith(YES_PREFIXES)
    gh["store_token"] = bool(store)
    if store:
        gh["token"] = token
        persist_env("jira", {env_token: None})
        step(f"[{label}] GitHub token written to the configuration file ({mask(token)})")
    else:
        gh["token"] = None
        persist_env("jira", {env_token: token})
        step(f"[{label}] GitHub token written to the environment variable {env_token} ({mask(token)})")
    return True


def configure_tracker(company, args, targeted):
    """Where the cards of the company come from. Asked only of a company with neither a tracker nor a Jira yet."""
    label = company.get("name") or company["id"]
    tracker = (getattr(args, "tracker", None) if targeted else None) or company.get("tracker")
    j = company.get("jira") if isinstance(company.get("jira"), dict) else {}
    if not tracker and not j.get("base_url") and j.get("enabled") is not False and not args.non_interactive:
        answer = ask(f"[{label}] Where are the cards of this company? jira | github (GitHub Issues)", default="jira")
        tracker = "github" if str(answer or "").strip().lower().startswith("g") else "jira"
    if tracker:
        company["tracker"] = jc.normalize_tracker(tracker)
        step(f"[{label}] cards: {'GitHub Issues' if company['tracker'] == 'github' else 'Jira'}")
    return company.get("tracker") or "jira"


def configure_company(company, args, targeted):
    """Completes and tests the card source of ONE company: its Jira or, with tracker = github, its GitHub Issues.
    False only when the email is invalid or the connection test fails."""
    if configure_tracker(company, args, targeted) == "github":
        return configure_github(company, args, targeted)
    cid = company["id"]
    label = company.get("name") or cid
    j = company.setdefault("jira", {})
    if j.get("enabled") is False and args.enable != "jira":
        step(f"[{label}] Jira disabled for this company (re-enable with --enable jira --company {cid}).")
        return True
    env_token = jc.token_env_name(cid)
    base_url = (args.jira_base_url if targeted else None) or j.get("base_url") or ""
    email = (args.jira_email if targeted else None) or j.get("email") or ""
    token = (args.jira_token if targeted else None) or j.get("token") or os.environ.get(env_token) or ""

    if not base_url:
        base_url = ask(f"[{label}] Jira URL (e.g. empresa, https://empresa.atlassian.net or https://jira.empresa.com/jira)",
                       non_interactive=args.non_interactive) or ""
    # Cloud (Basic) needs the e-mail; Server / Data Center takes a personal access token (Bearer) and no e-mail
    email_needed = bool(base_url) and atl.needs_email(normalize_base_url(base_url), j)
    if base_url and not email and email_needed:
        email = ask(f"[{label}] Email of the Atlassian account", non_interactive=args.non_interactive) or ""
    if base_url and (email or not email_needed) and not token:
        if email_needed:
            step("Create the token at https://id.atlassian.com/manage-profile/security/api-tokens")
            token = ask(f"[{label}] API token (not shown while typing)", secret=True, non_interactive=args.non_interactive) or ""
        else:
            step("Jira Server / Data Center: create a personal access token in your profile (Profile > Personal Access Tokens)")
            token = ask(f"[{label}] Personal access token (not shown while typing)", secret=True, non_interactive=args.non_interactive) or ""

    if not (base_url and (email or not email_needed) and token):
        j["enabled"] = False
        step(f"[{label}] no answer - Jira marked as NOT used for this company (jira-history/jira-story will ask for the content of the card).")
        step(f"      To enable it later: python setups/setup.py --enable jira --company {cid}")
        return True

    base_url = normalize_base_url(base_url)
    if email_needed and atl.is_cloud_host(base_url) and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        print(f"setup: invalid email for {label}: {email}", file=sys.stderr)
        return False

    if args.skip_test:
        ok, msg = True, "test skipped (--skip-test)"
    else:
        step(f"[{label}] Testing {base_url} with {email} ...")
        ok, msg = test_jira(base_url, email, token, j)
    if not ok:
        print(f"setup: the Jira test of {label} failed ({msg}). Nothing was written for this company; fix it and run again (or use --skip-test).", file=sys.stderr)
        return False
    step(f"[{label}] Jira: {msg}")

    j.update({"enabled": True, "base_url": base_url, "email": email})
    store = j.get("store_token")
    if store is None and not args.non_interactive:
        answer = ask(f"[{label}] Also keep the token in the configuration file? (it stays in plain text) y/N", default="n")
        store = str(answer).lower().startswith(YES_PREFIXES)
    j["store_token"] = bool(store)
    if store:
        j["token"] = token
        persist_env("jira", {env_token: None})
        step(f"[{label}] token written to the configuration file ({mask(token)})")
    else:
        j["token"] = None  # the token stays only in the variable (null instead of removing: the property follows the template)
        persist_env("jira", {env_token: token})
        step(f"[{label}] token written to the environment variable {env_token} ({mask(token)})")
    return True


def setup_jira(cfg, args):
    """Jira per company: there is no global `jira` block - each company has its own (with its own `enabled`)."""
    companies = cfg.setdefault("companies", [])

    if args.company:
        targets = [ensure_company(cfg, args)]
    else:
        targets = [c for c in companies if isinstance(c, dict) and c.get("id")]
        if not targets:
            c = ask_new_company(args)
            if c:
                companies.append(c)
                configure_company_artifacts(c, cfg, args, targeted=False)
                configure_company_language(c, cfg, args, targeted=False)
                targets = [c]

    if not targets:
        step("Jira: no company registered - no access to Jira through the API (the jira-history/jira-story agents will ask for the content of the card).")
        step("      To register one later: python setups/setup.py  (or --company <id> --jira-base-url <url> --jira-email <e-mail>)")
        return True

    ok = True
    for c in targets:
        ok = configure_company(c, args, targeted=bool(args.company)) and ok
    while not args.company and not args.non_interactive:
        answer = ask("Register another company? y/N", default="n")
        if not str(answer).lower().startswith(YES_PREFIXES):
            break
        c = ask_new_company(args)
        if not c:
            break
        if find_company(companies, c["id"]):
            step(f"Company '{c['id']}' already exists - use --company {c['id']} to change it.")
            continue
        companies.append(c)
        ok = configure_company_artifacts(c, cfg, args, targeted=False) and ok
        ok = configure_company_language(c, cfg, args, targeted=False) and ok
        ok = configure_company(c, args, targeted=False) and ok

    active = [c["id"] for c in companies
              if isinstance(c, dict) and c.get("id") and isinstance(c.get("jira"), dict)
              and c["jira"].get("enabled") is not False and c["jira"].get("base_url")]
    step("Jira: companies with access configured: " + (", ".join(active) if active else "none"))
    step("      The jarvis-dev skill asks which company in the first step of the flow (jarvis_company.py list).")
    return ok


# --------------------------------------------------------------------------- #
# JEV (TypeSafe) - per company and, separately, the root block (/jarvis router)
# --------------------------------------------------------------------------- #

def test_jev(key, model, base_url=None):
    """One minimal question to the API (negligible cost). Returns (ok, message)."""
    import jev as jv
    cfg = {"_key": key, "model": model or jc.JEV_DEFAULT_MODEL, "timeout_s": 15.0,
           "base_url": (base_url or os.environ.get(jv.ENV_BASE_URL) or jc.JEV_DEFAULT_BASE_URL).rstrip("/")}
    try:
        data = jv.system_one(cfg, "The export button crashes Safari. Works in Chrome.",
                             {"is_defect": {"type": "noul", "instructions": "Is this message reporting a software defect?"}},
                             cache=False)
    except jv.JevUnavailable as e:
        return False, str(e)
    return True, f"connected (model {data.get('model') or cfg['model']}, {data.get('latency_ms', 0)} ms)"


def jev_targets(cfg, args, create=False):
    """[(owner block, label, key variable)] target of a JEV operation.

    --company <id> -> only the company; --jev-global -> only the root block (router); without both -> all
    the companies and the root block. None when the company does not exist.
    """
    targets = []
    if args.company:
        if create:
            companies = [ensure_company(cfg, args)]
        else:
            c = find_company(cfg.get("companies") or [], args.company)
            if not c:
                print(f"setup: company '{args.company}' not found. Options: "
                      + (", ".join(x.get("id", "?") for x in cfg.get("companies") or [] if isinstance(x, dict)) or "none"), file=sys.stderr)
                return None
            companies = [c]
    elif args.jev_global:
        companies = []
    else:
        companies = [c for c in cfg.get("companies") or [] if isinstance(c, dict) and c.get("id")]
    for c in companies:
        targets.append((c, f"{c.get('name') or c['id']}", jc.jev_key_env_name(c["id"])))
    if args.jev_global or not args.company:
        targets.append((cfg, "/jarvis router (root jev block)", jc.JEV_KEY_ENV))
    return targets


def configure_jev(owner, label, env_name, args, targeted):
    """Completes and tests the JEV of ONE block (company or root). Empty Enter disables the block.

    Every block starts disabled: it is only configured with --enable jev (or already enabled in the file).
    False only when the connection test fails.
    """
    j = owner.setdefault("jev", {})
    if targeted and args.jev_model:
        j["model"] = args.jev_model.strip()
    if targeted and args.jev_shadow:
        j["shadow"] = args.jev_shadow == "on"
    if j.get("enabled") is not True and args.enable != "jev":
        hint = "--jev-global" if owner is not None and "companies" in owner else f"--company {owner.get('id', '<id>')}"
        step(f"[{label}] JEV disabled (enable with --enable jev {hint}).")
        return True
    key = (args.jev_api_key if targeted else None) or j.get("api_key") or os.environ.get(env_name) or ""
    if not key:
        step(f"Create the key at {JEV_KEYS_URL}")
        key = ask(f"[{label}] JEV/TypeSafe API key (not shown while typing)", secret=True, non_interactive=args.non_interactive) or ""
    if not key:
        j["enabled"] = False
        step(f"[{label}] no answer - JEV marked as NOT used (the skill decides as it does today, without JEV).")
        return True

    model = (j.get("model") or jc.JEV_DEFAULT_MODEL).strip()
    if args.skip_test:
        ok, msg = True, "test skipped (--skip-test)"
    else:
        step(f"[{label}] Testing JEV ({model}) ...")
        ok, msg = test_jev(key, model, j.get("base_url"))
    if not ok:
        print(f"setup: the JEV test of {label} failed ({msg}). Nothing was written for this block; fix it and run again (or use --skip-test).", file=sys.stderr)
        return False
    step(f"[{label}] JEV: {msg}")

    j.update({"enabled": True, "model": model})
    if j.get("shadow") is None:
        j["shadow"] = False
    store = j.get("store_key")
    if store is None and not args.non_interactive:
        answer = ask(f"[{label}] Also keep the key in the configuration file? (it stays in plain text) y/N", default="n")
        store = str(answer).lower().startswith(YES_PREFIXES)
    j["store_key"] = bool(store)
    if store:
        j["api_key"] = key
        persist_env("jev", {env_name: None})
        step(f"[{label}] JEV key written to the configuration file ({mask(key)})")
    else:
        j["api_key"] = None  # the key stays only in the variable (null instead of removing: the property follows the template)
        persist_env("jev", {env_name: key})
        step(f"[{label}] JEV key written to the environment variable {env_name} ({mask(key)})")
    if j.get("shadow"):
        step(f"[{label}] shadow mode on: JEV answers and records, but the skill decides as it does today (calibration).")
    return True


def setup_jev(cfg, args):
    """JEV per company + root block (router). Optional; nothing here is a gate of the flow."""
    targets = jev_targets(cfg, args, create=bool(args.company))
    if targets is None:
        return False
    ok = True
    for owner, label, env_name in targets:
        ok = configure_jev(owner, label, env_name, args, targeted=bool(args.company or args.jev_global)) and ok
    active = [c["id"] for c in cfg.get("companies") or []
              if isinstance(c, dict) and c.get("id") and isinstance(c.get("jev"), dict) and c["jev"].get("enabled") is True]
    root_on = isinstance(cfg.get("jev"), dict) and cfg["jev"].get("enabled") is True
    step("JEV: companies with JEV enabled: " + (", ".join(active) if active else "none")
         + f"; /jarvis router: {'enabled' if root_on else 'disabled'}")
    step("     Check: python scripts/jev.py status --company <id>  |  jev.py status --global")
    return ok


# --------------------------------------------------------------------------- #
# Artifacts directory
# --------------------------------------------------------------------------- #

def setup_rtk(cfg, args):
    """Root `rtk` block: turns the use of RTK by the skills on/off. Does not install RTK; only checks whether it exists."""
    import rtk_bridge
    block = cfg.get("rtk") if isinstance(cfg.get("rtk"), dict) else None
    if block is None or block.get("enabled") is None:  # no block or enabled null = not answered yet
        enable = args.enable == "rtk"
        if not enable and not args.non_interactive and rtk_bridge.rtk_bin():
            answer = ask("RTK found on the PATH. Use RTK in the Jarvis skills? [Y/n]", default="y") or "y"
            enable = answer.strip().lower().startswith(YES_PREFIXES)
        block = block if block is not None else {}
        block["enabled"] = enable
        cfg["rtk"] = block
    if not isinstance(block.get("exclude"), list):
        block["exclude"] = list(rtk_bridge.DEFAULT_EXCLUDE)
    if not block.get("enabled"):
        step("RTK disabled (enable with --enable rtk).")
        return True
    binary = rtk_bridge.rtk_bin()
    if not binary:
        step("RTK enabled, but the `rtk` executable is not on the PATH: the skills go on without it until you install it "
             "(https://github.com/rtk-ai/rtk).")
        return True
    step(f"RTK enabled ({rtk_bridge.rtk_version(binary) or 'unknown version'} at {binary}); "
         f"outside RTK: {', '.join(block['exclude']) or '(nothing)'}")
    # Jarvis does not use `rtk init -g`: without this, every command through RTK prints "No hook installed - run rtk init -g"
    # into the context of the agent (tokens wasted and a suggestion against the design). Only RTK's own config.toml changes.
    ok, msg = rtk_bridge.quiet()
    step(msg if ok else f"RTK warning not turned off ({msg}); the commands work the same")
    step("subagents: " + ("RTK hook in the frontmatter of the installed agents" if rtk_bridge.agents_hook()
                          else "agents without the RTK hook here (plugin installation or not installed yet) - the skills "
                               "put the RTK line in the payload"))
    return True


def setup_artifacts(cfg, args):
    art = cfg.setdefault("artifacts", {})
    if art.get("enabled") is False and not args.enable == "artifacts":
        step("Artifacts: disabled in the file (jarvis-dev will not work without artifacts.dir).")
        return True

    path = args.artifacts_dir or art.get("dir") or os.environ.get("JARVIS_ARTIFACTS_DIR") or ""
    if not path:
        default = os.path.join(os.path.expanduser("~"), "jarvis-artifacts")
        path = ask("Base directory of the jarvis-dev artifacts", default=default, non_interactive=args.non_interactive) or ""
    if not path:
        art["enabled"] = False
        step("Artifacts: no answer - marked as NOT used (the jarvis-dev skill will be unavailable until it is configured).")
        return True

    path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
    if os.path.exists(path) and not os.path.isdir(path):
        print(f"setup: the path exists and is not a directory: {path}", file=sys.stderr)
        return False
    os.makedirs(path, exist_ok=True)

    # Projects root (optional): groups the artifacts by company/client. With
    # JARVIS_PROJECTS_ROOT = C:\dev\Projetos, a repository in <root>\Acme\pedidos
    # writes to <artefatos>\Acme\pedidos - the subdirectory between the root and the repository
    # becomes the group, without asking anything per feature.
    saved_root = art.get("projects_root")
    projects_root = args.projects_root or (saved_root if saved_root is not None else os.environ.get("JARVIS_PROJECTS_ROOT")) or ""
    if not projects_root and saved_root is None:  # null/absent = not answered yet; "" = no grouping
        projects_root = ask(
            "Root of your projects, to group artifacts by company (e.g. C:\\dev\\Projetos; Enter = no grouping)",
            non_interactive=args.non_interactive,
        ) or ""
    if projects_root:
        projects_root = os.path.abspath(os.path.expanduser(projects_root.strip().strip('"')))
        art["projects_root"] = projects_root
        step(f"Artifacts: grouping by company active (artifacts.projects_root = {projects_root})")
    else:
        art["projects_root"] = ""
        step("Artifacts: no grouping by company (flat structure <artefatos>/<Projeto>).")

    # The paths stay in the usage file, which the scripts read on every run: editing the file takes effect right away.
    art.update({"enabled": True, "dir": path})
    step(f"Artifacts: artifacts.dir = {path} (default)")

    # SINGLE directory of the statistics and the dashboard, indexed by Claude Code session: `stats.dir` in the file
    # (JARVIS_STATS_DIR in the environment takes precedence). Enter = <artefatos>\.stats.
    stats_cfg = cfg.setdefault("stats", {})
    sdir = args.stats_dir or stats_cfg.get("dir") or os.environ.get("JARVIS_STATS_DIR") or ""
    if not sdir and stats_cfg.get("dir") is None:
        sdir = ask("Single directory of the statistics and the dashboard (per session; Enter = <artefatos>\\.stats)",
                   non_interactive=args.non_interactive) or ""
    if sdir:
        sdir = os.path.abspath(os.path.expanduser(sdir.strip().strip('"')))
        if os.path.exists(sdir) and not os.path.isdir(sdir):
            print(f"setup: the statistics path exists and is not a directory: {sdir}", file=sys.stderr)
            return False
        os.makedirs(sdir, exist_ok=True)
        stats_cfg["dir"] = sdir
        step(f"Statistics: single directory = {sdir} (stats.dir)")
    else:
        stats_cfg["dir"] = ""
        step(f"Statistics: single directory = {os.path.join(path, '.stats')} (default)")

    # Directory of the jarvis-docs documentation (`docs.dir`; JARVIS_DOCS_DIR takes precedence). Enter = the default,
    # <folder of the usage file>\docs - kept as "" so moving the file moves the default together.
    docs_cfg = cfg.setdefault("docs", {})
    ddir = args.docs_dir or docs_cfg.get("dir") or ""
    if not ddir and docs_cfg.get("dir") is None:
        ddir = ask("Directory of the system documentation of jarvis-docs (Enter = <folder of the config file>\\docs)",
                   non_interactive=args.non_interactive) or ""
    if ddir:
        ddir = os.path.abspath(os.path.expanduser(ddir.strip().strip('"')))
        if os.path.exists(ddir) and not os.path.isdir(ddir):
            print(f"setup: the documentation path exists and is not a directory: {ddir}", file=sys.stderr)
            return False
        docs_cfg["dir"] = ddir
        step(f"Documentation: docs.dir = {ddir}")
    else:
        docs_cfg["dir"] = ""
        step(f"Documentation: docs.dir = {os.path.join(os.path.dirname(CONFIG_PATH), 'docs')} (default)")
    rc = docs_cfg.get("repo_copy") if isinstance(docs_cfg.get("repo_copy"), dict) else {}
    docs_cfg["repo_copy"] = rc
    if args.docs_repo_copy is not None:
        rc["enabled"] = args.docs_repo_copy == "on"
    elif rc.get("enabled") is None:
        ans = ask("Also copy the published documentation into the documented repository (docs/<mode>/, never committed)? [y/N]",
                  default="n", non_interactive=args.non_interactive) or "n"
        rc["enabled"] = str(ans).strip().lower() in ("y", "yes", "s", "sim")
    if args.docs_repo_path:
        rc["path"] = args.docs_repo_path.strip().strip("/\\")
    elif rc.get("path") is None:
        rc["path"] = "docs"
    step(f"Documentation: repository copy {'on -> <repo>/' + rc['path'] + '/<mode>/' if rc['enabled'] else 'off'} (docs.repo_copy)")

    # Default language of the artifacts (applies to companies without a `language` of their own).
    lang = args.language or cfg.get("language") or DEFAULT_LANGUAGE
    if not args.language:
        lang = ask("Default language of the artifacts (code, e.g. pt-BR, en, es; applies to companies without a language of their own)",
                   default=lang, non_interactive=args.non_interactive) or lang
    lang = str(lang).strip()
    if not LANGUAGE_RE.match(lang):
        print(f"setup: invalid language: {lang} (use a code such as pt-BR, en or es)", file=sys.stderr)
        return False
    cfg["language"] = lang
    step(f"Artifacts: default language = {lang}")

    # Directory of its own per company (Enter = uses the default above). The skill writes the artifacts
    # of the company chosen in the first step to <artifacts.dir of the company>/<Projeto>.
    if args.company:
        targets = [ensure_company(cfg, args)]
    else:
        targets = [c for c in cfg.get("companies") or [] if isinstance(c, dict) and c.get("id")]
    ok = True
    for c in targets:
        ok = configure_company_artifacts(c, cfg, args, targeted=bool(args.company)) and ok
        ok = configure_company_language(c, cfg, args, targeted=bool(args.company)) and ok
    return ok


# --------------------------------------------------------------------------- #
# Installation (skills + agents)
# --------------------------------------------------------------------------- #

def setup_install(cfg, args):
    inst = cfg.setdefault("install", {})
    if inst.get("enabled") is False and not args.enable == "install":
        step("Installation: disabled in the file (use as a plugin).")
        return True

    target = args.target or inst.get("target") or ""
    scope = args.scope or inst.get("scope") or ""
    if not target:
        target = ask("Install skills/agents for which tool? claude | copilot | codex | antigravity | all | Enter = skip (use as a plugin)",
                     non_interactive=args.non_interactive) or ""
    if not target:
        inst["enabled"] = False
        step("Installation: skipped - use the repository as a plugin (.claude-plugin/plugin.json).")
        return True
    if target not in ("claude", "copilot", "codex", "antigravity", "all"):
        print(f"setup: invalid target: {target} (claude | copilot | codex | antigravity | all)", file=sys.stderr)
        return False
    if not scope:
        scope = ask("Installation scope: user (applies to all the projects) | project", default="user",
                    non_interactive=args.non_interactive) or "user"
    if scope not in ("user", "project"):
        print(f"setup: invalid scope: {scope} (user | project)", file=sys.stderr)
        return False
    project_dir = args.project_dir or inst.get("project_dir") or ""
    # User scope with install.project_dir: Jarvis is copied to that directory and registered from there
    # (Claude Code: plugin of a local marketplace; Copilot: junctions). Without project_dir, a copy in ~/.claude / ~/.copilot.
    if scope == "user" and project_dir:
        import plugin_install
        step(f"Installation: source {os.path.dirname(os.path.dirname(os.path.abspath(__file__)))} -> install.project_dir {os.path.abspath(project_dir)} (target {target})")
        targets = ["claude", "copilot", "codex", "antigravity"] if target == "all" else [target]
        rc = plugin_install.run(project_dir, targets, scope="user", mode=inst.get("mode") or "links",
                                codex_hooks=inst.get("codex_hooks") or "all",
                                antigravity_hooks=inst.get("antigravity_hooks") or "stats")
        if rc != 0:
            return False
        inst.update({"enabled": True, "target": target, "scope": scope, "project_dir": os.path.abspath(project_dir)})
        return True
    project_dir = project_dir or "."
    if scope == "project" and (not args.project_dir and not inst.get("project_dir")) and not args.non_interactive:
        project_dir = ask("Root of the destination project", default=os.getcwd()) or os.getcwd()

    step(f"Installation by copy: target {target}, scope {scope}" + (f", project {os.path.abspath(project_dir)}" if scope == "project" else ""))
    import install as installer
    argv = ["--target", target, "--scope", scope, "--codex-hooks", inst.get("codex_hooks") or "all",
            "--antigravity-hooks", inst.get("antigravity_hooks") or "stats"]
    if scope == "project":
        argv += ["--project", project_dir]
    rc = installer.main(argv)
    if rc != 0:
        return False
    inst.update({"enabled": True, "target": target, "scope": scope})
    if scope == "project":
        inst["project_dir"] = os.path.abspath(project_dir)
    return True


# --------------------------------------------------------------------------- #
# show / remove / enable-disable
# --------------------------------------------------------------------------- #

def tests_targets(cfg, args):
    """Target companies of a `tests` operation: it is always per company, so --company is required."""
    if not args.company:
        print("setup: `tests` is per company - pass --company <id>.", file=sys.stderr)
        return None
    return company_targets(cfg, args)


def setup_tests(cfg, args):
    """--enable tests --company <id>: creates the company's tests file from the model (never over an existing one) and
    points the company to it. The path comes from --tests-file, else from the one already in the file, else
    <folder of the usage file>/tests/<id>.tests.json."""
    targets = tests_targets(cfg, args)
    if not targets:
        return False
    company = targets[0]
    block = company.get("tests") if isinstance(company.get("tests"), dict) else {}
    if isinstance(company.get("tests"), str):
        block = {"file": company["tests"]}
    base = os.path.dirname(CONFIG_PATH)
    value = args.tests_file or block.get("file") or os.path.join("tests", f"{company['id']}.tests.json")
    current = ac.normalize_tests({"file": value}, base)
    if ac.write_template(current["path"]):
        step(f"Tests: file created from the model at {current['path']} (full example: setups/tests.example.json)")
    else:
        step(f"Tests: file kept as it is at {current['path']}")
    block["enabled"], block["file"] = True, value
    company["tests"] = block
    try:
        errors, warnings = ac.validate(ac.load(current["path"]))
    except ac.TestsConfigError as e:
        errors, warnings = [str(e)], []
    for w in warnings:
        step(f"Tests: warning - {w}")
    for e in errors:
        step(f"Tests: ERROR - {e}")
    step(f"Tests: enabled for '{company['id']}'. Fill in `projects` in the file and check it with "
         f"`python scripts/jarvis_company.py tests {company['id']} --check --root <repository>`.")
    return not errors


def show(cfg):
    print(f"File: {CONFIG_PATH}" + ("" if os.path.isfile(CONFIG_PATH) else " (does not exist yet)"))
    inst = cfg.get("install") or {}
    art = cfg.get("artifacts") or {}

    def val(block, key, empty="-"):
        v = block.get(key)
        return "(not configured)" if v is None else (v if v != "" else empty)

    print(f"  install   enabled={val(inst, 'enabled')} target={val(inst, 'target')} scope={val(inst, 'scope')} "
          f"project_dir={val(inst, 'project_dir')}")
    print(f"  artifacts enabled={val(art, 'enabled')} dir={art.get('dir') or os.environ.get('JARVIS_ARTIFACTS_DIR') or '-'} "
          f"projects_root={val(art, 'projects_root', '(no grouping)')} "
          f"language={cfg.get('language') or DEFAULT_LANGUAGE + ' (default)'}")
    overrides = [n for n in ("JARVIS_ARTIFACTS_DIR", "JARVIS_PROJECTS_ROOT", "JARVIS_STATS_DIR") if os.environ.get(n, "").strip()]
    if overrides:
        print(f"  WARN      environment variable(s) {', '.join(overrides)} set: they take precedence over the file "
              "(remove them for the file to apply)")
    sdir = (cfg.get("stats") or {}).get("dir") or os.environ.get("JARVIS_STATS_DIR") or ""
    print(f"  stats     dir={sdir or os.path.join(art.get('dir') or '<artefatos>', '.stats') + ' (default)'}  (single, per session)")
    docs = cfg.get("docs") if isinstance(cfg.get("docs"), dict) else {}
    drc = docs.get("repo_copy") if isinstance(docs.get("repo_copy"), dict) else {}
    print(f"  docs      dir={docs.get('dir') or os.path.join(os.path.dirname(CONFIG_PATH), 'docs') + ' (default)'} "
          f"repo_copy={'on -> <repo>/' + (drc.get('path') or 'docs') if drc.get('enabled') is True else 'off'}  (jarvis-docs)")
    comps = jc.companies(cfg, os.path.dirname(CONFIG_PATH))
    print(f"  jira      per company: {len(comps)} company(ies)"
          f"{'' if comps else ' (none: fill in `companies` in the file or run --company <id> --jira-base-url ... --jira-email ...)'}")
    for c in comps:
        j = c["jira"]
        source = j["token_source"] or f"missing: {j['token_env']}"
        print(f"    - {c['id']:<12} name={c['name']} artifacts={jc.artifacts_label(c, CONFIG_PATH)} "
              f"projects_root={c['artifacts']['projects_root'] or '-'} group={c['group'] or '-'} language={c['language']} base_url={j['base_url'] or '-'} "
              f"email={j['email'] or '-'} token={mask(c['_token'])} ({source}){'' if j['enabled'] else ' [disabled]'}")
        if c["tracker"] == "github":
            gh = c["github"]
            print(f"      {'':<12} cards=GitHub Issues repo={gh['repo'] or '(origin of the project)'} "
                  f"token={mask(c['_github_token'])} ({gh['token_source'] or 'missing: ' + gh['token_env']})"
                  + (f" api={gh['api_url']}" if gh['api_url'] else "")
                  + (f" board={gh['project']['owner'] or '(owner of repo)'}/projects/{gh['project']['number']}"
                     f" field={gh['project']['status_field']}" if gh.get('project') else ""))
    gj = jc.global_jev(cfg)
    print(f"  jev       /jarvis router (root block): {jc.jev_label(gj)} key={mask(gj['_key'])}")
    for c in comps:
        print(f"    - {c['id']:<12} {jc.jev_label(c['jev'])} key={mask(c['jev']['_key'])}")
    print("  agents    custom agents per company (custom_agents: execute, validation, delivery, pull_request - edit the file)")
    for c in comps:
        print(f"    - {c['id']:<12} {jc.custom_agents_label(c['custom_agents'])}")
    print("  guardrails agent of the company's rules, every stage of jarvis-dev and jarvis-sdlc (guardrails - edit the file)")
    for c in comps:
        print(f"    - {c['id']:<12} {jc.guardrails_label(c['guardrails'])}")
    print("  pr        pull request per company: account guardrails (pr.account, pr.owners) - edit the file")
    import pr_settings
    for c in comps:
        prb = pr_settings.merged_pr(cfg, c["id"])
        print(f"    - {c['id']:<12} enabled={prb.get('enabled') is not False} account={prb.get('account') or '(not set: the token must push to the repository)'} "
              f"owners={','.join(prb.get('owners') or []) or '(not checked)'} token={'file' if prb.get('token') else 'JARVIS_GITHUB_TOKEN_' + c['id'].upper()}")
    print("  tests     acceptance tests per company (tests.file - the company's tests file; --enable tests --company <id>)")
    for c in comps:
        print(f"    - {c['id']:<12} {ac.tests_label(c['tests'])}")
    rb = cfg.get("rtk") if isinstance(cfg.get("rtk"), dict) else {}
    print(f"  rtk       enabled={'(not configured: off)' if rb.get('enabled') is None else rb['enabled']} "
          f"exclude={rb.get('exclude') or []} "
          f"skip_permission_modes={rb.get('skip_permission_modes') or '(default: auto)'}")
    print(f"  config    JARVIS_CONFIG={os.environ.get(jc.ENV_CONFIG, '-')}  (at run time the scripts read: "
          f"{jc.find_config() or 'no file found'})")
    return 0


def remove(cfg, tool, args):
    if tool == "jira":
        targets = company_targets(cfg, args)
        if targets is None:
            return 2
        values = {}
        for c in targets:
            values[jc.token_env_name(c["id"])] = None
            c.pop("jira", None)
        persist_env("jira", values)
        step("Jira: tokens and credentials removed from: " + (", ".join(c["id"] for c in targets) or "no company")
             + " (the companies stay listed, without Jira).")
    elif tool == "jev":
        targets = jev_targets(cfg, args)
        if targets is None:
            return 2
        values = {}
        for owner, _label, env_name in targets:
            values[env_name] = None
            owner.pop("jev", None)
        persist_env("jev", values)
        step("JEV: keys and blocks removed from: " + ", ".join(label for _o, label, _e in targets))
    elif tool == "tests":
        targets = tests_targets(cfg, args)
        if targets is None:
            return 2
        for c in targets:
            c.pop("tests", None)
        step("Tests: block removed from: " + (", ".join(c["id"] for c in targets) or "no company")
             + " (the tests file itself was not deleted).")
    elif tool == "rtk":
        cfg.pop("rtk", None)
        step("RTK: block removed from the configuration (the RTK installed on the machine was not touched).")
    elif tool == "artifacts":
        persist_env("artifacts", {"JARVIS_ARTIFACTS_DIR": None, "JARVIS_PROJECTS_ROOT": None})
        cfg["artifacts"] = {"enabled": False}
        step("Artifacts: variables removed (the files already written were not deleted).")
    elif tool == "install":
        cfg["install"] = {"enabled": False}
        step("Installation: disabled (files already installed were not deleted).")
    save_config(cfg)
    step("Restart the terminal and the editor for the change to take effect.")
    return 0


# --------------------------------------------------------------------------- #

def main(argv=None):
    p = argparse.ArgumentParser(prog="setup.py", description="Unified Jarvis IA setup (installation + artifacts directory + Jira per company), driven by the usage file <install.project_dir>/jarvis.config.json (or ~/.jarvis/config.json).")
    p.add_argument("--config", default=None, help="path of the configuration file (default: <install.project_dir>/jarvis.config.json, otherwise ~/.jarvis/config.json)")
    p.add_argument("--show", action="store_true", help="shows the current configuration (token masked)")
    p.add_argument("--remove", choices=list(TOOLS), help="removes the tool's variables and disables it")
    p.add_argument("--disable", choices=list(TOOLS), help="disables the tool without deleting variables")
    p.add_argument("--enable", choices=list(TOOLS), help="re-enables a disabled tool (asks again)")
    p.add_argument("--non-interactive", action="store_true", help="never asks; uses file/flags and disables what is missing")
    p.add_argument("--skip-test", action="store_true", help="does not test the Jira connection before writing")
    # installation
    p.add_argument("--target", choices=["claude", "copilot", "codex", "antigravity", "all"], default=None)
    p.add_argument("--scope", choices=["user", "project"], default=None)
    p.add_argument("--project-dir", default=None, help="project root (with --scope project)")
    # artifacts
    p.add_argument("--artifacts-dir", default=None)
    p.add_argument("--stats-dir", default=None, help="SINGLE directory of the statistics and the dashboard (indexed by session); default <artefatos>\\.stats")
    p.add_argument("--docs-dir", default=None, help="directory of the jarvis-docs documentation; default <folder of the config file>\\docs")
    p.add_argument("--docs-repo-copy", choices=["on", "off"], default=None, help="also copy the published documentation into the documented repository")
    p.add_argument("--docs-repo-path", default=None, help="folder of the repository copy, relative to the repository root (default docs)")
    p.add_argument("--projects-root", default=None, help="root of your projects; groups the artifacts by company (subdirectory between the root and the repository)")
    p.add_argument("--language", default=None, help="default language of the artifacts (code, e.g. pt-BR, en, es) for companies without a language of their own")
    # jira (per company)
    p.add_argument("--company", default=None, help="id of the target company of --jira-*/--company-* (created if it does not exist); without it, step [3/3] completes all the companies of the file")
    p.add_argument("--company-name", default=None, help="company name shown in the options (with --company)")
    p.add_argument("--company-artifacts-dir", default=None, help="artifacts directory of the company itself (with --company); without it, the company uses the default of --artifacts-dir")
    p.add_argument("--company-projects-root", default=None, help="root of the company's repositories (with --company): suggests the company and groups by the position of the repository")
    p.add_argument("--company-group", default=None, help="subfolder of the artifacts inside the company's dir, e.g. Acme (with --company; optional)")
    p.add_argument("--company-language", default=None, help="language of the artifacts of the company of --company (code, e.g. pt-BR, en, es)")
    p.add_argument("--jira-base-url", default=None, help="Jira URL of the company of --company")
    p.add_argument("--jira-email", default=None, help="email of the Atlassian account in the company of --company")
    p.add_argument("--jira-token", default=None, help="prefer to omit it and type it at the secure prompt")
    # card source (per company): Jira (default) or GitHub Issues
    p.add_argument("--tracker", choices=["jira", "github"], default=None, help="where the cards of the company of --company come from (default jira)")
    p.add_argument("--github-repo", default=None, help="repository of the issues of the company of --company (owner/name; empty = the origin of each project)")
    p.add_argument("--github-api-url", default=None, help="REST API of a GitHub Enterprise Server (https://<host>/api/v3)")
    p.add_argument("--github-token", default=None, help="prefer to omit it and type it at the secure prompt")
    p.add_argument("--github-project", default=None, help="GitHub Projects board of the cards of --company "
                                                            "(https://github.com/orgs/<owner>/projects/<n>; none = labels)")
    # jev (per company; the root block, of the router, with --jev-global)
    p.add_argument("--jev-global", action="store_true", help="target of the JEV operations = the root `jev` block (/jarvis router), not a company")
    p.add_argument("--jev-api-key", default=None, help="TypeSafe API key (prefer to omit it and type it at the secure prompt)")
    p.add_argument("--jev-model", default=None, help="JEV model (default jev-latest; e.g. jev-1.13.0 to pin the version)")
    p.add_argument("--jev-shadow", choices=["on", "off"], default=None, help="shadow mode: JEV answers and records, but the skill decides as it does today")
    # acceptance tests (per company)
    p.add_argument("--tests-file", default=None, help="path of the tests file of the company of --company (with --enable tests); default tests/<id>.tests.json next to the usage file")
    args = p.parse_args(argv)
    if (args.tests_file or "tests" in (args.enable, args.disable, args.remove)) and not args.company:
        p.error("the acceptance tests are per company: --enable/--disable/--remove tests and --tests-file require --company <id>")
    if args.tests_file and args.enable != "tests":
        p.error("--tests-file goes with --enable tests")
    if (args.jira_base_url or args.jira_email or args.jira_token or args.company_name or args.company_group is not None
            or args.company_artifacts_dir or args.company_projects_root or args.tracker or args.github_repo
            or args.github_api_url or args.github_token or args.github_project) and not args.company:
        p.error("--jira-*/--github-*/--tracker/--company-* require --company <id>")
    if (args.jev_api_key or args.jev_model or args.jev_shadow) and not (args.company or args.jev_global):
        p.error("--jev-* require --company <id> (the company's JEV) or --jev-global (the JEV of the /jarvis router)")
    if args.jev_global and args.company:
        p.error("--jev-global and --company are alternatives")

    global CONFIG_PATH
    CONFIG_PATH, seed = resolve_config(args)
    if seed and args.show:
        CONFIG_PATH = seed  # --show creates nothing: it shows the seed
    elif seed:
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        shutil.copy2(seed, CONFIG_PATH)
        step(f"Configuration: usage file created at {CONFIG_PATH} from {seed}")
    else:
        step(f"Configuration: previous installation found - usage file {CONFIG_PATH}")

    cfg = load_config()
    if not args.show and os.path.isfile(CONFIG_PATH):
        pending, _ = config_template.upgrade(json.loads(json.dumps(cfg)))
        if pending:  # previous installation with properties to add: keeps the file as it was
            backup_config(f"{len(pending)} new property(ies) to add")
    if not isinstance(cfg.get("companies", []), list):
        print(f"setup: `companies` must be a list in {CONFIG_PATH}.", file=sys.stderr)
        return 2
    if args.company and not find_company(cfg.get("companies") or [], args.company) and not COMPANY_ID_RE.match(args.company.strip().lower()):
        p.error(f"invalid company id: {args.company} (lowercase letters, digits, dot, hyphen or underscore)")

    if args.show:
        return show(cfg)
    if args.remove:
        return remove(cfg, args.remove, args)
    if args.disable:
        if args.disable == "jira":
            targets = company_targets(cfg, args)
            if targets is None:
                return 2
            for c in targets:
                c.setdefault("jira", {})["enabled"] = False
            cfg.pop("jira", None)
            save_config(cfg)
            step("Jira disabled for: " + (", ".join(c["id"] for c in targets) or "no company")
                 + " (re-enable with --enable jira" + (f" --company {args.company}" if args.company else "") + ").")
            return 0
        if args.disable == "jev":
            targets = jev_targets(cfg, args)
            if targets is None:
                return 2
            for owner, _label, _env in targets:
                owner.setdefault("jev", {})["enabled"] = False
            save_config(cfg)
            step("JEV disabled for: " + ", ".join(label for _o, label, _e in targets)
                 + " (the key was kept; re-enable with --enable jev" + (f" --company {args.company}" if args.company else (" --jev-global" if args.jev_global else "")) + ").")
            return 0
        if args.disable == "tests":
            targets = tests_targets(cfg, args)
            if targets is None:
                return 2
            for c in targets:
                block = c.get("tests")
                c["tests"] = dict(block if isinstance(block, dict) else {"file": block if isinstance(block, str) else None}, enabled=False)
            save_config(cfg)
            step("Tests disabled for: " + ", ".join(c["id"] for c in targets)
                 + f" (the path was kept; re-enable with --enable tests --company {args.company}).")
            return 0
        cfg.setdefault(args.disable, {})["enabled"] = False
        save_config(cfg)
        step(f"{args.disable}: disabled.")
        return 0
    if args.enable == "tests":
        # tests-only operation: does not go through installation, artifacts, Jira, JEV and RTK again
        if tests_targets(cfg, args) is None:
            return 2
        ok = setup_tests(cfg, args)
        save_config(cfg)
        step(f"Configuration saved to {CONFIG_PATH}")
        return 0 if ok else 1
    if args.enable and args.enable not in ("jira", "jev"):
        cfg.setdefault(args.enable, {})["enabled"] = True

    print("Jarvis IA - unified setup")
    print(f"(configuration: {CONFIG_PATH})")

    ok = True
    only_jev = args.enable == "jev" or args.jev_global or bool(args.jev_api_key or args.jev_model or args.jev_shadow)
    if only_jev:
        # JEV-only operation (--enable jev / --jev-*): does not go through installation, artifacts and Jira again.
        print("\n[4/5] JEV - TypeSafe (optional; assisted decisions in jarvis-dev and in the /jarvis router)")
        ok = setup_jev(cfg, args) and ok
        save_config(cfg)
        persist_env("config", {jc.ENV_CONFIG: CONFIG_PATH})
        print()
        step(f"Configuration saved to {CONFIG_PATH}")
        step("Restart the terminal and the editor if the key was written to an environment variable.")
        return 0 if ok else 1
    print("\n[1/5] Installation of skills and agents")
    ok = setup_install(cfg, args) and ok
    print("\n[2/5] Artifacts directory (jarvis-dev)")
    ok = setup_artifacts(cfg, args) and ok
    print("\n[3/5] Jira credentials (optional)")
    ok = setup_jira(cfg, args) and ok
    print("\n[4/5] JEV - TypeSafe (optional; assisted decisions in jarvis-dev and in the /jarvis router)")
    ok = setup_jev(cfg, args) and ok
    print("\n[5/5] RTK - token savings on the output of the commands (optional)")
    ok = setup_rtk(cfg, args) and ok

    save_config(cfg)
    # The run-time scripts (jarvis_company.py, jira.ps1) read this same file through the variable.
    persist_env("config", {jc.ENV_CONFIG: CONFIG_PATH})
    print()
    step(f"Configuration saved to {CONFIG_PATH} ({jc.ENV_CONFIG} points to it)")
    step("To adjust a parameter later, edit that file: the skills read it on every run.")
    step("Restart the terminal and the editor (VS Code / Claude Code) for the variables to take effect.")
    step("Check: python setups/setup.py --show  |  python scripts/jarvis_company.py list  |  python scripts/jarvis_paths.py")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
