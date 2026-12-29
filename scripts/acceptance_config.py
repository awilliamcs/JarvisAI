#!/usr/bin/env python3
"""
acceptance_config.py - the tests file of a company: how its projects run and which data its acceptance tests use.

A company has many projects (microservices, fronts), so everything about its acceptance tests lives in ONE JSON file
of its own, in lists. The usage configuration file only points to it:

  "companies": [ { "id": "acme", "tests": { "enabled": true, "file": "tests/acme.tests.json" } } ]

The tests file (full example in setups/tests.example.json):

  {
    "version": 1,
    "defaults": { ... },            # any project property; a project overrides it field by field
    "environments": [ {...} ],      # where the tests run: id, target (local | environment), env_file, vars, protected
    "projects": [ {...} ],          # one entry per repository: id, repo, environment, up, down, ready, base_url,
                                    # api_url, env_file, auth, seed, depends_on, kinds, suite, mask_selectors
    "accounts": [ {...} ],          # access profiles per role: id, user_env, password_env (names of variables)
    "data": [ {...} ],              # stable records or lookups: id, projects, value | lookup
    "recipes": [ {...} ],           # how to create and clean test data: id, project, create, cleanup
    "rules": [ "..." ]              # rules of the company the executor follows when choosing the data
  }

Secrets never live in this file: it carries only the NAME of a variable (`user_env`, `password_env`, `key_env`), and
the real variable has the company's prefix - QA_PASSWORD of the company acme is JARVIS_TEST_ACME_QA_PASSWORD - so two
companies on the same machine never mix. A literal secret in the file fails the validation.

The env file of a project (`env_file`) is only a path handed to the project's own commands: it is never read here. A
dedicated file (.env.test) is expected; pointing to the default `.env` is a warning, because the scenarios write data
and the development file usually reaches shared services.

Used by `jarvis_company.py tests <id>` (which prints the resolved profile and checks the file) and by the acceptance
tests stage. Standard library only.
"""

import copy
import json
import os
import re

VERSION = 1
TARGETS = ("local", "environment")
SUITES = ("generated", "external", "in-repo")
KINDS = ("api", "ui")
AUTH_MODES = ("none", "credentials", "api_key", "storage_state", "manual")
# auth modes that need a person at the keyboard: they never run in the unattended flow
INTERACTIVE_AUTH = ("storage_state", "manual")
SECRET_PREFIX = "JARVIS_TEST"
LISTS = ("environments", "projects", "accounts", "data", "recipes")
DEFAULTS = {"suite": "generated", "kinds": ["api", "ui"], "timeout_s": 1200, "retention_days": 30,
            "publish": {"jira_comment": True, "attach": "html"},
            "personal_data": {"env_has_real": None, "tracker_allows": False},
            "depends_on": [], "mask_selectors": [], "auth": {"mode": "none"}}

ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SECRET_KEY_RE = re.compile(r"^(password|passwd|pwd|token|api_?key|secret|cookie|authorization)$", re.I)
SECRET_VAR_RE = re.compile(r"(PASSWORD|PASSWD|TOKEN|SECRET|API_?KEY|COOKIE)", re.I)


class TestsConfigError(Exception):
    pass


# --------------------------------------------------------------------------- #
# The `tests` property of a company (usage configuration file)
# --------------------------------------------------------------------------- #

def normalize_tests(raw, base_dir=None):
    """`tests` of a company: None | {enabled, path, exists}. Accepts the block {enabled, file} or only the path.

    A relative path is resolved against `base_dir` (the folder of the configuration file); `~` expands to the home
    folder. Without a path there is nothing to run: None. `enabled` null counts as on (only false turns it off)."""
    if isinstance(raw, str):
        raw = {"file": raw}
    if not isinstance(raw, dict):
        return None
    value = raw.get("file")
    value = value.strip().strip('"') if isinstance(value, str) else ""
    if not value:
        return None
    path = os.path.expanduser(value)
    if not os.path.isabs(path):
        path = os.path.join(base_dir or os.getcwd(), path)
    path = os.path.normpath(os.path.abspath(path))
    return {"enabled": raw.get("enabled", True) is not False, "path": path, "exists": os.path.isfile(path)}


def tests_label(t):
    """One line for `resolve`: `enabled (<path>)`, `disabled (<path>)` (+ missing file), or `-`."""
    if not t:
        return "-"
    return ("enabled" if t["enabled"] else "disabled") + f" ({t['path']})" + ("" if t["exists"] else " MISSING FILE")


def secret_env_name(company_id, name):
    """Real variable of a secret named in the tests file: JARVIS_TEST_<COMPANY>_<NAME>."""
    company = re.sub(r"[^A-Z0-9]", "_", str(company_id or "").strip().upper())
    return "_".join(p for p in (SECRET_PREFIX, company, str(name).strip().upper()) if p)


# --------------------------------------------------------------------------- #
# Reading and validation
# --------------------------------------------------------------------------- #

def load(path):
    """Content of the tests file. Missing, unreadable or not a JSON object -> TestsConfigError."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise TestsConfigError(f"could not read {path}: {e}")
    except json.JSONDecodeError as e:
        raise TestsConfigError(f"invalid JSON in {path}: {e}")
    if not isinstance(data, dict):
        raise TestsConfigError(f"unexpected content in {path}: a JSON object was expected")
    return data


def _entries(data, name):
    value = data.get(name)
    return [e for e in value if isinstance(e, dict)] if isinstance(value, list) else []


def _ident(entry):
    return str(entry.get("id") or "").strip()


def _same(a, b):
    return str(a or "").strip().lower() == str(b or "").strip().lower()


def _by_id(entries, ref):
    for e in entries:
        if _same(_ident(e), ref):
            return e
    return None


def _env_fields(block):
    """(key, value) of every `*_env` property of a block: the names of the variables that carry its secrets."""
    return [(k, v) for k, v in (block or {}).items() if str(k).endswith("_env") and v not in (None, "")]


def _literal_secrets(node, where, found):
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{where}.{key}" if where else str(key)
            if SECRET_KEY_RE.match(str(key)) and isinstance(value, str) and value.strip():
                found.append(here)
            else:
                _literal_secrets(value, here, found)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            label = _ident(value) if isinstance(value, dict) and _ident(value) else str(i)
            _literal_secrets(value, f"{where}[{label}]", found)


def _merge(base, over):
    """`base` completed and overridden by `over`: dictionaries are merged, everything else is replaced. null = absent."""
    out = copy.deepcopy(base)
    for key, value in (over or {}).items():
        if value is None:
            continue
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def project_settings(data, project):
    """A project with the inheritance applied: built-in defaults <- `defaults` of the file <- the project's entry."""
    defaults = data.get("defaults") if isinstance(data.get("defaults"), dict) else {}
    return _merge(_merge(DEFAULTS, defaults), project)


def dependency_order(data, ref):
    """Ids of the projects that must be up before `ref`, in start order (transitive, each one once).

    Raises TestsConfigError on an unknown project or on a cycle."""
    projects = _entries(data, "projects")
    order, state = [], {}

    def visit(pid, trail):
        p = _by_id(projects, pid)
        if not p:
            raise TestsConfigError(f"unknown project '{pid}'" + (f" (dependency of {trail[-1]})" if trail else ""))
        key = _ident(p).lower()
        if state.get(key) == "done":
            return
        if state.get(key) == "open":
            raise TestsConfigError("cycle in depends_on: " + " -> ".join(trail + [_ident(p)]))
        state[key] = "open"
        deps = project_settings(data, p).get("depends_on")
        for dep in deps if isinstance(deps, list) else []:
            visit(dep, trail + [_ident(p)])
        state[key] = "done"
        order.append(_ident(p))

    visit(ref, [])
    return order[:-1]


def validate(data):
    """(errors, warnings) of a tests file. Errors make the file unusable; warnings never block."""
    errors, warnings = [], []
    if data.get("version") != VERSION:
        errors.append(f"version: expected {VERSION}, found {data.get('version')!r}")
    if "defaults" in data and not isinstance(data["defaults"], (dict, type(None))):
        errors.append("defaults: an object was expected")
    for name in LISTS:
        value = data.get(name)
        if value is None:
            continue
        if not isinstance(value, list):
            errors.append(f"{name}: a list was expected")
            continue
        seen = set()
        for i, entry in enumerate(value):
            if not isinstance(entry, dict):
                errors.append(f"{name}[{i}]: an object was expected")
                continue
            ident = _ident(entry)
            if not ident:
                errors.append(f"{name}[{i}]: `id` is missing")
            elif ident.lower() in seen:
                errors.append(f"{name}[{ident}]: duplicated id")
            seen.add(ident.lower())
    rules = data.get("rules")
    if rules is not None and not (isinstance(rules, list) and all(isinstance(r, str) for r in rules)):
        errors.append("rules: a list of texts was expected")

    secrets = []
    _literal_secrets(data, "", secrets)
    for where in secrets:
        errors.append(f"{where}: a secret is written in the file - keep only the name of its variable (`..._env`)")

    environments, projects = _entries(data, "environments"), _entries(data, "projects")
    accounts = _entries(data, "accounts")
    for env in environments:
        label = f"environments[{_ident(env) or '?'}]"
        if env.get("target") not in TARGETS:
            errors.append(f"{label}.target: expected one of {', '.join(TARGETS)}")
        variables = env.get("vars")
        if variables is not None and not isinstance(variables, dict):
            errors.append(f"{label}.vars: an object was expected")
        for name in variables if isinstance(variables, dict) else {}:
            if SECRET_VAR_RE.search(str(name)):
                errors.append(f"{label}.vars.{name}: looks like a secret - a secret comes from the environment "
                              f"variable {SECRET_PREFIX}_<COMPANY>_{str(name).upper()}, never from this file")
        _check_env_file(env.get("env_file"), label, warnings)

    for account in accounts:
        label = f"accounts[{_ident(account) or '?'}]"
        if not _env_fields(account):
            errors.append(f"{label}: no variable named (`user_env`, `password_env`)")
        _check_env_names(account, label, errors)
        _check_refs(account.get("projects"), projects, f"{label}.projects", errors)

    if not projects:
        warnings.append("projects: no project configured - the acceptance tests stage is skipped in every repository")
    repos = {}
    for project in projects:
        ident = _ident(project) or "?"
        label = f"projects[{ident}]"
        p = project_settings(data, project)
        repo = str(p.get("repo") or ident).strip().lower()
        if repo in repos:
            errors.append(f"{label}.repo: the repository '{repo}' is already the one of projects[{repos[repo]}]")
        repos[repo] = ident
        env = _by_id(environments, p.get("environment")) if p.get("environment") else None
        if not p.get("environment"):
            errors.append(f"{label}.environment: is missing (the id of an entry of `environments`)")
        elif not env:
            errors.append(f"{label}.environment: unknown environment '{p.get('environment')}'")
        if p.get("suite") not in SUITES:
            errors.append(f"{label}.suite: expected one of {', '.join(SUITES)}")
        elif p["suite"] != "generated" and not p.get("command"):
            errors.append(f"{label}.command: is missing (the suite `{p['suite']}` runs through the project's own command)")
        kinds = p.get("kinds")
        if not isinstance(kinds, list) or not kinds or any(k not in KINDS for k in kinds):
            errors.append(f"{label}.kinds: expected a list with {' and / or '.join(KINDS)}")
        else:
            if "ui" in kinds and not p.get("base_url"):
                errors.append(f"{label}.base_url: is missing (the project accepts `ui` scenarios)")
            if "api" in kinds and not (p.get("api_url") or p.get("base_url")):
                errors.append(f"{label}.api_url: is missing (the project accepts `api` scenarios)")
        if env and env.get("target") == "local":
            for field in ("up", "down"):
                if not p.get(field):
                    errors.append(f"{label}.{field}: is missing (the target of the environment '{_ident(env)}' is local)")
            ready = p.get("ready")
            if not (isinstance(ready, dict) and ready.get("url")):
                errors.append(f"{label}.ready.url: is missing (how to know that the project is up)")
        auth = p.get("auth") if isinstance(p.get("auth"), dict) else {}
        mode = auth.get("mode")
        if mode not in AUTH_MODES:
            errors.append(f"{label}.auth.mode: expected one of {', '.join(AUTH_MODES)}")
        if auth.get("account") and not _by_id(accounts, auth["account"]):
            errors.append(f"{label}.auth.account: unknown account '{auth['account']}'")
        if mode == "credentials" and not (auth.get("account") or (auth.get("user_env") and auth.get("password_env"))):
            errors.append(f"{label}.auth: `credentials` needs an `account` or `user_env` and `password_env`")
        if mode == "api_key" and not auth.get("key_env"):
            errors.append(f"{label}.auth.key_env: is missing (name of the variable with the key)")
        _check_env_names(auth, f"{label}.auth", errors)
        deps = p.get("depends_on")
        if not isinstance(deps, list):
            errors.append(f"{label}.depends_on: a list of project ids was expected")
        else:
            if any(_same(d, ident) for d in deps):
                errors.append(f"{label}.depends_on: a project does not depend on itself")
            _check_refs(deps, projects, f"{label}.depends_on", errors, wildcard=False)
        _check_env_file(p.get("env_file"), label, warnings)

    if not any(e.startswith("projects[") and ".depends_on" in e for e in errors):
        cycles = set()
        for project in projects:
            try:
                dependency_order(data, _ident(project))
            except TestsConfigError as e:
                cycles.add(str(e))
        errors.extend(sorted(c for c in cycles if c.startswith("cycle")))

    for item in _entries(data, "data"):
        label = f"data[{_ident(item) or '?'}]"
        if ("value" in item) == ("lookup" in item):
            errors.append(f"{label}: expected exactly one of `value` (a stable record) and `lookup` (how to find one)")
        _check_refs(item.get("projects"), projects, f"{label}.projects", errors)
    for recipe in _entries(data, "recipes"):
        label = f"recipes[{_ident(recipe) or '?'}]"
        if not recipe.get("create"):
            errors.append(f"{label}.create: is missing (how the data is created)")
        if not recipe.get("project"):
            errors.append(f"{label}.project: is missing (the project that owns the data)")
        elif not _by_id(projects, recipe["project"]):
            errors.append(f"{label}.project: unknown project '{recipe['project']}'")
        if not recipe.get("cleanup"):
            warnings.append(f"{label}.cleanup: is missing - what the recipe creates stays in the environment")
    return errors, warnings


def _check_refs(refs, projects, label, errors, wildcard=True):
    if refs is None:
        return
    if not isinstance(refs, list):
        errors.append(f"{label}: a list of project ids was expected")
        return
    for ref in refs:
        if wildcard and ref == "*":
            continue
        if not _by_id(projects, ref):
            errors.append(f"{label}: unknown project '{ref}'")


def _check_env_names(block, label, errors):
    for key, value in _env_fields(block):
        if not (isinstance(value, str) and ENV_NAME_RE.match(value)):
            errors.append(f"{label}.{key}: expected the NAME of a variable (letters, digits and _), found {value!r}")


def _check_env_file(value, label, warnings):
    if isinstance(value, str) and os.path.basename(value.replace("\\", "/")).lower() == ".env":
        warnings.append(f"{label}.env_file: points to the default `.env` - the scenarios write data and that file "
                        "usually reaches shared services; use a dedicated file (.env.test)")


# --------------------------------------------------------------------------- #
# Resolution of one project
# --------------------------------------------------------------------------- #

def find_project(data, ref):
    """Entry of `projects` of a repository: by `repo` (name or path; the last folder counts) or by `id`. None if none."""
    name = os.path.basename(str(ref or "").replace("\\", "/").rstrip("/")) or str(ref or "")
    for p in _entries(data, "projects"):
        repo = os.path.basename(str(p.get("repo") or "").replace("\\", "/").rstrip("/"))
        if repo and _same(repo, name):
            return p
    return _by_id(_entries(data, "projects"), name)


def _environment(data, settings):
    """Entry of `environments` a project (with the inheritance applied) points to; {} when none."""
    ref = settings.get("environment")
    return (_by_id(_entries(data, "environments"), ref) if ref else None) or {}


def _vars(env):
    """`vars` of an environment (non-secret variables handed to the projects' commands); {} when none."""
    return dict(env.get("vars")) if isinstance(env.get("vars"), dict) else {}


def _applies(entry, project_id):
    refs = entry.get("projects")
    if not isinstance(refs, list) or not refs:
        return True
    return any(r == "*" or _same(r, project_id) for r in refs)


def project_dir(project, projects_root="", root="", base_dir=""):
    """Folder of a project's repository on this machine ('' when it cannot be told).

    `path` of the entry wins (absolute, or relative to the company's projects root, else to the folder of the tests
    file). Without it: <projects root>/<repo>, then a sibling of the current repository (`root`)."""
    repo = str(project.get("repo") or project.get("id") or "").strip()
    explicit = str(project.get("path") or "").strip().strip('"')
    if explicit:
        path = os.path.expanduser(explicit)
        if not os.path.isabs(path):
            path = os.path.join(projects_root or base_dir or os.getcwd(), path)
        return os.path.normpath(os.path.abspath(path))
    name = os.path.basename(repo.replace("\\", "/").rstrip("/"))
    if root and _same(os.path.basename(os.path.normpath(root)), name):
        return os.path.normpath(os.path.abspath(root))
    candidates = [os.path.join(projects_root, name)] if projects_root else []
    if root:
        candidates.append(os.path.join(os.path.dirname(os.path.normpath(os.path.abspath(root))), name))
    for cand in candidates:
        if os.path.isdir(cand):
            return os.path.normpath(os.path.abspath(cand))
    return os.path.normpath(os.path.abspath(candidates[0])) if candidates else ""


def resolve_project(data, ref, company_id="", environ=None, projects_root="", root="", base_dir=""):
    """Profile of one project, ready to run: inheritance applied, environment, dependencies in start order, the
    secrets it needs (name, real variable, whether it is set - never the value), accounts, data, recipes and rules.

    None when the repository has no entry. Raises TestsConfigError on a broken reference."""
    environ = os.environ if environ is None else environ
    entry = find_project(data, ref)
    if not entry:
        return None
    p = project_settings(data, entry)
    ident = _ident(entry)
    env = _environment(data, p)
    accounts = [a for a in _entries(data, "accounts") if _applies(a, ident)]
    auth = p.get("auth") if isinstance(p.get("auth"), dict) else {}
    account = _by_id(_entries(data, "accounts"), auth.get("account")) if auth.get("account") else None
    if account and not _by_id(accounts, _ident(account)):
        accounts.append(account)

    names = []
    for block in [auth] + accounts:
        for _key, value in _env_fields(block):
            if isinstance(value, str) and value not in names:
                names.append(value)
    secrets = [{"name": n, "env": secret_env_name(company_id, n), "set": bool(str(environ.get(secret_env_name(company_id, n), "")).strip())}
               for n in names]

    here = project_dir(entry, projects_root, root, base_dir)
    depends = []
    for dep in dependency_order(data, ident):
        d = _by_id(_entries(data, "projects"), dep)
        ds = project_settings(data, d)
        ddir = project_dir(d, projects_root, root, base_dir)
        depends.append({"id": _ident(d), "repo": str(ds.get("repo") or _ident(d)), "dir": ddir,
                        "up": ds.get("up"), "down": ds.get("down"), "ready": ds.get("ready"), "seed": ds.get("seed"),
                        "env_file": ds.get("env_file") or _environment(data, ds).get("env_file") or None,
                        "vars": _vars(_environment(data, ds))})

    out = {k: v for k, v in p.items() if k not in ("environment", "depends_on")}
    out.update({
        "id": ident,
        "repo": str(p.get("repo") or ident),
        "dir": here,
        "environment": {"id": _ident(env), "target": env.get("target"), "protected": env.get("protected") is True,
                        "vars": _vars(env)},
        "target": env.get("target"),
        "env_file": p.get("env_file") or env.get("env_file") or None,
        "depends_on": depends,
        "interactive_auth": auth.get("mode") in INTERACTIVE_AUTH,
        "secrets": secrets,
        "accounts": [{k: v for k, v in a.items() if k != "projects"} for a in accounts],
        "data": [{k: v for k, v in d.items() if k != "projects"} for d in _entries(data, "data") if _applies(d, ident)],
        "recipes": [r for r in _entries(data, "recipes") if _same(r.get("project"), ident)],
        "rules": [r for r in data.get("rules") or [] if isinstance(r, str)],
    })
    return out


def check_machine(profile):
    """(errors, warnings) of what a resolved profile needs on THIS machine: repositories, env files and secrets."""
    errors, warnings = [], []
    units = [(profile["id"], profile.get("dir"), profile.get("env_file"))]
    units += [(d["id"], d.get("dir"), d.get("env_file")) for d in profile.get("depends_on") or []]
    for ident, folder, env_file in units:
        if not folder or not os.path.isdir(folder):
            errors.append(f"projects[{ident}]: repository not found on this machine ({folder or 'no path could be told'}) - "
                          "clone it there or set `path` in its entry")
            continue
        if env_file:
            path = env_file if os.path.isabs(os.path.expanduser(env_file)) else os.path.join(folder, env_file)
            if not os.path.isfile(os.path.expanduser(path)):
                errors.append(f"projects[{ident}].env_file: file not found ({os.path.normpath(path)})")
    for secret in profile.get("secrets") or []:
        if not secret["set"]:
            errors.append(f"secret {secret['name']}: the variable {secret['env']} is not set")
    if (profile.get("personal_data") or {}).get("env_has_real") is None:
        warnings.append("personal_data.env_has_real: not answered - it counts as true (evidence with personal data "
                        "is not published)")
    return errors, warnings


# --------------------------------------------------------------------------- #
# Model file
# --------------------------------------------------------------------------- #

def template():
    """Content of a new tests file: valid, with one local environment and no project yet."""
    return {
        "version": VERSION,
        "defaults": {"suite": "generated", "kinds": ["api", "ui"], "timeout_s": 1200, "retention_days": 30,
                     "publish": {"jira_comment": True, "attach": "html"},
                     "personal_data": {"env_has_real": None, "tracker_allows": False}},
        "environments": [{"id": "local", "target": "local", "env_file": ".env.test", "vars": {}}],
        "projects": [],
        "accounts": [],
        "data": [],
        "recipes": [],
        "rules": [],
    }


def write_template(path):
    """Writes the model file. Never overwrites: an existing file is kept and False is returned."""
    if os.path.exists(path):
        return False
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(template(), f, ensure_ascii=False, indent=2)
        f.write("\n")
    return True
