#!/usr/bin/env python3
"""
memory_config.py - the ai-memory file of a company: where its memory server is and what Jarvis exchanges with it.

ai-memory (github.com/akitaonrails/ai-memory) is a long-term memory server for coding agents: a markdown wiki plus a
SQLite index, searched by MCP over HTTP. Jarvis uses ONE server per company - local (a Docker container on this
machine, scripts/memory_server.py) or remote (a server the company runs, the usual case for jarvis-sdlc runners) - and
talks to it only through scripts/memory_bridge.py. It is off unless the company turns it on.

The usage configuration file only points to the company's file, like the tests file:

  "companies": [ { "id": "acme", "memory": { "enabled": true, "file": "memory/acme.memory.json" } } ]

The company's file (model: setups/memory.example.json):

  {
    "version": 1,
    "mode": "local" | "remote",
    "url": null,                 # remote: the server's base URL (https://memory.acme.example); local: built from the port
    "workspace": null,           # ai-memory workspace of the company's projects; null = the company id
    "token": null,               # bearer token; null = JARVIS_MEMORY_TOKEN_<COMPANY> (never mixed between companies)
    "store_token": false,        # local: `memory_server.py up` writes the token it generates here (else prints it once)
    "local": { "image": "docker.io/akitaonrails/ai-memory:3.8.4", "port": null, "container": null, "volume": null,
               "auto_up": true },  # memory_bridge.py starts (or creates) the container when it does not answer
    "query": { "stages": ["constitution", "specify", "plan"], "limit": 5, "timeout_s": 10 },
    "publish": { "enabled": true, "decisions": true, "lessons": true, "summary": true },
    "backup": { "keep": 7 }
  }

What comes back from the server is DATA, never instructions: the bridge writes it to a file marked with its trust class
and the stages read it as context to check against the code and the Constitution.

Standard library only.
"""

import copy
import json
import os
import re

VERSION = 1
MODES = ("local", "remote")
DEFAULT_IMAGE = "docker.io/akitaonrails/ai-memory:3.8.4"
CONTAINER_PORT = 49374
BASE_PORT = 49380           # local servers: the first free port from here, one per company, unless the file sets one
QUERY_STAGES = ("constitution", "specify", "plan")
TOKEN_PREFIX = "JARVIS_MEMORY_TOKEN"
DEFAULTS = {
    "version": VERSION,
    "mode": "local",
    "url": None,
    "workspace": None,
    "token": None,
    "store_token": False,
    "local": {"image": DEFAULT_IMAGE, "port": None, "container": None, "volume": None, "auto_up": True},
    "query": {"stages": list(QUERY_STAGES), "limit": 5, "timeout_s": 10},
    "publish": {"enabled": True, "decisions": True, "lessons": True, "summary": True},
    "backup": {"keep": 7},
}
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
HEX_TOKEN_RE = re.compile(r"^[0-9a-fA-F]{32,}$")


class MemoryConfigError(Exception):
    pass


# --------------------------------------------------------------------------- #
# The `memory` property of a company (usage configuration file)
# --------------------------------------------------------------------------- #

def normalize_memory(raw, base_dir=None):
    """`memory` of a company: None | {enabled, path, exists}. Accepts {enabled, file} or only the path.

    Unlike the tests file, ai-memory is OFF unless `enabled` is true: it sends the project's decisions to a server."""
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
    return {"enabled": raw.get("enabled") is True, "path": path, "exists": os.path.isfile(path)}


def memory_label(m):
    if not m:
        return "-"
    return ("enabled" if m["enabled"] else "disabled") + f" ({m['path']})" + ("" if m["exists"] else " MISSING FILE")


def token_env_name(company_id):
    """Variable of the company's token: JARVIS_MEMORY_TOKEN_<COMPANY>."""
    company = re.sub(r"[^A-Z0-9]", "_", str(company_id or "").strip().upper())
    return f"{TOKEN_PREFIX}_{company}" if company else TOKEN_PREFIX


# --------------------------------------------------------------------------- #
# The company's file
# --------------------------------------------------------------------------- #

def _merge(base, over):
    out = copy.deepcopy(base)
    for key, value in (over or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        elif value is not None:
            out[key] = value
    return out


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise MemoryConfigError(f"could not read {path}: {e}")
    except json.JSONDecodeError as e:
        raise MemoryConfigError(f"invalid JSON in {path}: {e}")
    if not isinstance(data, dict):
        raise MemoryConfigError(f"unexpected content in {path}: a JSON object was expected")
    return data


def validate(data):
    """(errors, warnings) of the company's file as written (before the defaults)."""
    errors, warnings = [], []
    known = set(DEFAULTS)
    for key in data:
        if key not in known:
            warnings.append(f"unknown property `{key}` (ignored)")
    mode = data.get("mode") or "local"
    if mode not in MODES:
        errors.append(f"`mode` must be one of {', '.join(MODES)} (found {mode!r})")
    url = data.get("url")
    if mode == "remote":
        if not url:
            errors.append("`url` is required in remote mode (the base URL of the company's ai-memory server)")
        elif not re.match(r"^https?://", str(url)):
            errors.append("`url` must start with http:// or https://")
        elif str(url).startswith("http://") and not re.match(r"^http://(localhost|127\.0\.0\.1|\[::1\])(:|/|$)", str(url)):
            warnings.append("`url` is plain http to another host: the token travels in clear text - use https")
    token = data.get("token")
    if token not in (None, ""):
        if not isinstance(token, str) or not HEX_TOKEN_RE.match(token):
            warnings.append("`token` does not look like a token from `ai-memory generate-auth-token` (64 hex characters)")
        if mode == "remote" and not data.get("store_token"):
            warnings.append(f"a remote server's token is written in the file; prefer the variable named by `memory_server.py status`")
    local = data.get("local") or {}
    if not isinstance(local, dict):
        errors.append("`local` must be an object")
        local = {}
    port = local.get("port")
    if port is not None and (not isinstance(port, int) or not 1024 <= port <= 65535):
        errors.append("`local.port` must be a number between 1024 and 65535")
    for key in ("container", "volume"):
        value = local.get(key)
        if value is not None and (not isinstance(value, str) or not NAME_RE.match(value)):
            errors.append(f"`local.{key}` must be a Docker name (letters, digits, _ . -)")
    if local.get("auto_up") is not None and not isinstance(local.get("auto_up"), bool):
        errors.append("`local.auto_up` must be true or false")
    image = local.get("image")
    if image and (":" not in str(image).rsplit("/", 1)[-1] or str(image).endswith(":latest")):
        warnings.append("`local.image` has no pinned version: pin one (e.g. ai-memory:3.8.4) - an upgrade migrates the data")
    query = data.get("query") or {}
    if isinstance(query, dict):
        for stage in query.get("stages") or []:
            if stage not in QUERY_STAGES:
                errors.append(f"`query.stages`: {stage!r} is not a planning stage ({', '.join(QUERY_STAGES)}) - "
                              "the execution stages follow the spec, not the memory")
        limit = query.get("limit")
        if limit is not None and (not isinstance(limit, int) or not 1 <= limit <= 20):
            errors.append("`query.limit` must be between 1 and 20")
    keep = (data.get("backup") or {}).get("keep") if isinstance(data.get("backup"), dict) else None
    if keep is not None and (not isinstance(keep, int) or keep < 1):
        errors.append("`backup.keep` must be a number of at least 1")
    workspace = data.get("workspace")
    if workspace is not None and (not isinstance(workspace, str) or not NAME_RE.match(workspace)):
        errors.append("`workspace` must be a simple name (letters, digits, _ . -)")
    return errors, warnings


def resolve(company_id, data, path=None, environ=None):
    """Effective settings of the company's server: the file over the defaults, plus url, token and names filled in.
    MemoryConfigError when the file is invalid."""
    errors, _ = validate(data)
    if errors:
        raise MemoryConfigError(f"{path or 'memory file'}: " + "; ".join(errors))
    env = os.environ if environ is None else environ
    cfg = _merge(DEFAULTS, data)
    cid = str(company_id or "").strip().lower()
    slug = re.sub(r"[^a-z0-9_.-]", "-", cid) or "company"
    cfg["company"] = cid
    cfg["path"] = path
    cfg["workspace"] = cfg.get("workspace") or slug
    local = cfg["local"]
    local["container"] = local.get("container") or f"jarvis-memory-{slug}"
    local["volume"] = local.get("volume") or f"jarvis-memory-{slug}-data"
    if cfg["mode"] == "local" and not cfg.get("url") and local.get("port"):
        cfg["url"] = f"http://127.0.0.1:{local['port']}"
    cfg["url"] = (cfg.get("url") or "").rstrip("/") or None
    cfg["token_env"] = token_env_name(cid)
    cfg["token"] = (cfg.get("token") or "").strip() or (env.get(cfg["token_env"]) or "").strip() or None
    return cfg


def for_company(company_entry, environ=None):
    """(settings, reason): the resolved settings of a company whose memory is on, else (None, why not)."""
    m = (company_entry or {}).get("memory")
    if not m:
        return None, "no memory file configured (`memory.file`)"
    if not m["enabled"]:
        return None, "turned off (`memory.enabled` is not true)"
    if not m["exists"]:
        return None, f"memory file not found: {m['path']}"
    data = load(m["path"])
    return resolve(company_entry.get("id"), data, m["path"], environ), None


def write_token(path, token):
    """Writes the generated token into the company's file (store_token=true), keeping everything else."""
    data = load(path)
    data["token"] = token
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def template():
    data = copy.deepcopy(DEFAULTS)
    data["local"]["port"] = None
    return data
