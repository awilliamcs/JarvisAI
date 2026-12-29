#!/usr/bin/env python3
"""
memory_server.py - the ai-memory server of each company: one Docker container per company on this machine (local
mode), or a server the company runs elsewhere (remote mode, the usual case for jarvis-sdlc runners).

  up      local: creates (or starts) the company's container - pinned image, its own volume, a loopback port, a bearer
          token - and waits for /healthz. A token the file does not have is generated: with `store_token: true` it is
          written to the company's memory file, otherwise it is printed ONCE with the variable to keep it in
          (JARVIS_MEMORY_TOKEN_<COMPANY>). A port the file does not have is the first free one from 49380, written back
          to the file so the URL stays the same. Remote: nothing to start, it only checks the server.
  down    local: stops the container (the volume, with the memory, stays); --remove also removes the container.
  status  whether the company's server answers, and where; never prints the token.
  list    every company of the configuration file with a memory file: mode, url, state.
  backup  local: an online snapshot (`ai-memory backup --to`: the SQLite through its backup API plus the wiki) copied to
          <the company's artifacts root>/.memory-backup/, keeping the newest `backup.keep` (default 7). The folder is
          never published by artifacts_sync.py. A remote server is backed up by whoever runs it.

Usage:
  python3 <jarvis-root>/scripts/memory_server.py up|down|status|backup --company <id> [--remove] [--timeout S]
  python3 <jarvis-root>/scripts/memory_server.py list

Needs Docker (local mode) - Docker Desktop on Windows and macOS. Standard library only.
Exit codes: 0 ok · 1 the server is not up / an operation failed · 2 configuration · 3 memory off for the company.
"""

import argparse
import datetime
import glob
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import memory_config as mc  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

BINARY = "/usr/local/bin/ai-memory"      # inside the image (its entrypoint runs it)
BACKUP_DIR = ".memory-backup"
LABEL = "jarvis.memory.company"
HEALTH_TIMEOUT_S = 60


def docker(argv, env=None, timeout=300):
    """Runs `docker <argv>`; (exit, stdout, stderr). 127 when Docker is not installed."""
    try:
        out = subprocess.run(["docker"] + list(argv), capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=timeout, env=env)
    except FileNotFoundError:
        return 127, "", "docker not found - install Docker (Docker Desktop on Windows/macOS) or use a remote server"
    except subprocess.TimeoutExpired:
        return 124, "", f"docker {' '.join(argv[:2])}: timeout of {timeout}s"
    return out.returncode, out.stdout.strip(), out.stderr.strip()


def healthy(url, timeout=3.0):
    """True when <url>/healthz answers 200."""
    if not url:
        return False
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/healthz", timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, OSError, ValueError):
        return False


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) != 0


def pick_port(taken, probe=port_free):
    port = mc.BASE_PORT
    while port in taken or not probe(port):
        port += 1
        if port > mc.BASE_PORT + 500:
            raise RuntimeError("no free port found from 49380")
    return port


def _write_back(path, **fields):
    data = mc.load(path)
    for key, value in fields.items():
        if key == "port":
            data.setdefault("local", {})
            data["local"]["port"] = value
        else:
            data[key] = value
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def container_state(name):
    """'running' | 'exited' | ... | None when the container does not exist."""
    rc, out, _ = docker(["inspect", "-f", "{{.State.Status}}", name], timeout=30)
    return out.strip() if rc == 0 and out.strip() else None


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def up(cfg, others_ports=(), wait=HEALTH_TIMEOUT_S, out=print, sleep=time.sleep, probe=port_free):
    if cfg["mode"] == "remote":
        ok = healthy(cfg["url"])
        out(f"{cfg['company']}: remote server {cfg['url']} - {'up' if ok else 'NOT ANSWERING'}")
        return 0 if ok else 1
    local = cfg["local"]
    name = local["container"]
    state = container_state(name)
    if state == "running" and healthy(cfg["url"]):
        out(f"{cfg['company']}: already up at {cfg['url']} (container {name})")
        return 0
    if state is not None:
        rc, _, err = docker(["start", name], timeout=60)
        if rc != 0:
            out(f"{cfg['company']}: could not start the container {name}: {err}")
            return 1
    else:
        rc, _, err = docker(["version", "--format", "{{.Server.Version}}"], timeout=30)
        if rc != 0:
            out(f"{cfg['company']}: Docker is not available: {err}")
            return 1
        token, generated = cfg.get("token"), False
        if not token:
            token, generated = secrets.token_hex(32), True
        port = local.get("port")
        if not port:
            port = pick_port(set(others_ports), probe)
            _write_back(cfg["path"], port=port)
            cfg["url"] = f"http://127.0.0.1:{port}"
        env = dict(os.environ, AI_MEMORY_AUTH_TOKEN=token)  # passed by name: never on a command line
        argv = ["run", "-d", "--name", name, "--restart", "unless-stopped", "--label", f"{LABEL}={cfg['company']}",
                "-p", f"127.0.0.1:{port}:{mc.CONTAINER_PORT}", "-v", f"{local['volume']}:/data",
                "-e", "AI_MEMORY_AUTH_TOKEN", "-e", "AI_MEMORY_ALLOWED_HOSTS=localhost,127.0.0.1,::1",
                local["image"]]
        rc, _, err = docker(argv, env=env, timeout=600)
        if rc != 0:
            out(f"{cfg['company']}: could not create the container {name}: {err}")
            return 1
        if generated:
            if cfg.get("store_token"):
                _write_back(cfg["path"], token=token)
                out(f"{cfg['company']}: token generated and written to {cfg['path']} (store_token: true)")
            else:
                out(f"{cfg['company']}: token generated - keep it in the variable {cfg['token_env']} (it is not shown again):")
                out(f"  {cfg['token_env']}={token}")
    deadline = time.time() + wait
    while not healthy(cfg["url"]):
        if time.time() >= deadline:
            out(f"{cfg['company']}: the container {name} started but {cfg['url']}/healthz did not answer in {wait}s "
                f"(docker logs {name})")
            return 1
        sleep(1)
    out(f"{cfg['company']}: up at {cfg['url']} (container {name}, volume {local['volume']})")
    return 0


def down(cfg, remove=False, out=print):
    if cfg["mode"] == "remote":
        out(f"{cfg['company']}: remote server - nothing to stop here")
        return 0
    name = cfg["local"]["container"]
    if container_state(name) is None:
        out(f"{cfg['company']}: no container {name}")
        return 0
    rc, _, err = docker(["stop", name], timeout=120)
    if rc != 0:
        out(f"{cfg['company']}: could not stop {name}: {err}")
        return 1
    if remove:
        rc, _, err = docker(["rm", name], timeout=60)
        if rc != 0:
            out(f"{cfg['company']}: stopped, but could not remove {name}: {err}")
            return 1
    out(f"{cfg['company']}: {'removed' if remove else 'stopped'} {name} (the volume {cfg['local']['volume']} keeps the memory)")
    return 0


def status(cfg, out=print):
    ok = healthy(cfg["url"])
    where = cfg["url"] or "(no port yet - run up)"
    extra = ""
    if cfg["mode"] == "local":
        extra = f", container {cfg['local']['container']}: {container_state(cfg['local']['container']) or 'absent'}"
    token = "set" if cfg.get("token") else f"MISSING (file `token` or {cfg['token_env']})"
    out(f"{cfg['company']}: {cfg['mode']} {where} - {'up' if ok else 'down'}{extra}; workspace {cfg['workspace']}; token {token}")
    return 0 if ok else 1


def company_root(company_id):
    """<the company's artifacts root>: its own artifacts.dir, else the default base plus its group."""
    import jarvis_paths as jp
    comp = jp.company_info(company_id) or {}
    own = (comp.get("artifacts") or {}).get("dir")
    base = own or jp.default_base()
    if not base:
        raise RuntimeError("no artifacts directory configured for the company")
    group = comp.get("group") or ""
    return os.path.join(base, group) if group and not own else base


def backup(cfg, root, out=print, now=None):
    if cfg["mode"] == "remote":
        out(f"{cfg['company']}: remote server - backed up by whoever runs it (`ai-memory backup --to` on that host)")
        return 0
    name = cfg["local"]["container"]
    if container_state(name) != "running":
        out(f"{cfg['company']}: the container {name} is not running (run up first)")
        return 1
    stamp = (now or datetime.datetime.now()).strftime("%Y%m%d-%H%M%S")
    inside = f"/data/.jarvis-backup-{stamp}.tar.gz"
    rc, _, err = docker(["exec", name, BINARY, "backup", "--to", inside], timeout=1800)
    if rc != 0:
        out(f"{cfg['company']}: the backup failed inside the container: {err}")
        return 1
    folder = os.path.join(root, BACKUP_DIR)
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, f"{cfg['company']}-{stamp}.tar.gz")
    rc, _, err = docker(["cp", f"{name}:{inside}", target], timeout=1800)
    docker(["exec", name, "rm", "-f", inside], timeout=60)
    if rc != 0:
        out(f"{cfg['company']}: could not copy the backup out of the container: {err}")
        return 1
    kept = sorted(glob.glob(os.path.join(folder, f"{cfg['company']}-*.tar.gz")))
    keep = int((cfg.get("backup") or {}).get("keep") or 7)
    for old in kept[:-keep]:
        try:
            os.remove(old)
        except OSError:
            pass
    out(f"{cfg['company']}: backup written to {target} (keeping the newest {keep})")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _load_all(config_path=None):
    import jarvis_company
    _, cfg, _ = jarvis_company.load(config_path)
    return cfg


def _company_settings(company_id, config_path=None):
    """(settings, error message, exit code)."""
    import jarvis_company
    try:
        entry = jarvis_company.resolve(company_id, config_path)
    except jarvis_company.ConfigError as e:
        return None, str(e), 2
    try:
        settings, reason = mc.for_company(entry)
    except mc.MemoryConfigError as e:
        return None, str(e), 2
    if settings is None:
        return None, f"{company_id}: ai-memory is off ({reason})", 3
    return settings, None, 0


def _other_ports(company_id, config_path=None):
    import jarvis_company
    ports = set()
    try:
        cfg = _load_all(config_path)
    except Exception:  # noqa: BLE001
        return ports
    for comp in cfg.get("companies") or []:
        if str(comp.get("id") or "").lower() == str(company_id).lower():
            continue
        try:
            settings, _ = mc.for_company(jarvis_company.resolve(comp.get("id"), config_path))
        except Exception:  # noqa: BLE001
            continue
        if settings and settings["mode"] == "local" and settings["local"].get("port"):
            ports.add(settings["local"]["port"])
    return ports


def main(argv=None):
    p = argparse.ArgumentParser(prog="memory_server.py", description="The ai-memory server of each company.")
    p.add_argument("action", choices=("up", "down", "status", "list", "backup"))
    p.add_argument("--company", default=None)
    p.add_argument("--remove", action="store_true", help="down: also removes the container (the volume stays)")
    p.add_argument("--timeout", type=int, default=HEALTH_TIMEOUT_S, help="up: seconds to wait for /healthz")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.action == "list":
        import jarvis_company
        try:
            cfg = _load_all(args.config)
        except jarvis_company.ConfigError as e:
            print(f"memory_server: {e}", file=sys.stderr)
            return 2
        rows = 0
        for comp in cfg.get("companies") or []:
            entry = jarvis_company.resolve(comp.get("id"), args.config)
            if not entry.get("memory"):
                continue
            rows += 1
            try:
                settings, reason = mc.for_company(entry)
            except mc.MemoryConfigError as e:
                print(f"{entry['id']}: INVALID - {e}")
                continue
            if settings is None:
                print(f"{entry['id']}: off - {reason}")
            else:
                status(settings)
        if not rows:
            print("(no company with a memory file - `memory: {enabled, file}` in the company)")
        return 0
    if not args.company:
        print("memory_server: --company is required", file=sys.stderr)
        return 2
    settings, error, code = _company_settings(args.company, args.config)
    if settings is None:
        print(f"memory_server: {error}", file=sys.stderr)
        return code
    if args.action == "up":
        return up(settings, _other_ports(args.company, args.config), wait=args.timeout)
    if args.action == "down":
        return down(settings, remove=args.remove)
    if args.action == "status":
        return status(settings)
    try:
        root = company_root(args.company)
    except RuntimeError as e:
        print(f"memory_server: {e}", file=sys.stderr)
        return 2
    return backup(settings, root)


if __name__ == "__main__":
    sys.exit(main())
