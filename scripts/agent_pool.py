#!/usr/bin/env python3
"""
agent_pool.py - pool of credentials of the LLM tools of jarvis-sdlc: one credential per run, switched when it is
busy or reached its limit.

Each tool has, in the configuration file, a list of subscription tokens and, optionally, an API key:

  agents.tools.<tool>.credentials   ["<token 1>", "<token 2>", ...]   used in this order
  agents.tools.<tool>.api_key       "<key>"                            LAST option
  agents.order                      ["claude", "codex"]                tools tried in order (null = only the default)
  agents.wait_s                     seconds to wait for a busy credential before giving up (null = 0)
  agents.cooldown_s                 seconds a credential stays aside after reaching its limit (null = 3600)

On a runner the secrets do not live in the file: JARVIS_AGENT_<TOOL>_CREDENTIALS (a JSON list, or one token per line
or separated by commas) and JARVIS_AGENT_<TOOL>_API_KEY. The file wins when both exist.

Rules:
  1. A token is used by ONE run at a time: taking it creates a lock; a locked token is skipped.
  2. A token that reached its limit is set aside for `cooldown_s` and the next one is tried.
  3. The API key is used only when EVERY token of the tool is at its limit (never because they are just busy), and
     only if one exists. It is not locked: several runs may share it.
  4. When a tool has nothing left, the next tool of `agents.order` is tried.
  5. A tool without any credential configured runs with whatever login the machine has ("ambient"), without a lock.

The lock must be seen by every runner. Two backends:
  DirLocks     files in a directory (runs on the same machine)
  GitRefLocks  refs in a git repository every runner pushes to (the artifacts repository): creating the ref is the
               atomic step, so two runners never take the same token

A credential is never printed nor written anywhere: it is named `<tool>-<n>` (and `<tool>-api`).

Usage:
  python3 <jarvis-root>/scripts/agent_pool.py status [--lock-dir DIR | --lock-repo DIR] [--json]
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import agent_driver  # noqa: E402

DEFAULT_COOLDOWN = 3600
DEFAULT_LOCK_TTL = 6 * 3600   # a lock older than this belongs to a run that died
POLL_SECONDS = 15
ENV_PREFIX = "JARVIS_AGENT_"


def _env_name(tool, suffix):
    return ENV_PREFIX + re.sub(r"[^A-Z0-9]", "_", tool.upper()) + "_" + suffix


def _split(raw):
    raw = str(raw or "").strip()
    if not raw:
        return []
    if raw.startswith("["):
        try:
            return [str(v).strip() for v in json.loads(raw) if str(v).strip()]
        except (json.JSONDecodeError, TypeError):
            pass
    return [v.strip() for v in re.split(r"[,\n]", raw) if v.strip()]


def tokens_of(cfg, tool, env=None):
    env = os.environ if env is None else env
    raw = agent_driver.tool_config(cfg, tool).get("credentials")
    if isinstance(raw, str):
        raw = _split(raw)
    tokens = [str(t).strip() for t in (raw or []) if str(t).strip()]
    return tokens or _split(env.get(_env_name(tool, "CREDENTIALS")))


def api_key_of(cfg, tool, env=None):
    env = os.environ if env is None else env
    return str(agent_driver.tool_config(cfg, tool).get("api_key") or "").strip() or str(env.get(_env_name(tool, "API_KEY")) or "").strip()


def tool_order(cfg, first=None):
    """Tools to try, in order: the one asked for (or the default) and then `agents.order`, without repeating."""
    order = agent_driver.agents_block(cfg).get("order")
    order = [str(t).strip().lower() for t in order] if isinstance(order, list) else []
    out = []
    for tool in [first or agent_driver.default_tool(cfg)] + order:
        if tool and tool not in out:
            out.append(tool)
    return out


# --------------------------------------------------------------------------- #
# Lock backends: acquire(name) -> bool · release(name) · age(name) -> seconds | None
# --------------------------------------------------------------------------- #

class MemoryLocks:
    """Locks of one process (no directory configured, and the tests)."""

    def __init__(self, clock=time.time):
        self.held, self.clock = {}, clock

    def acquire(self, name):
        if name in self.held:
            return False
        self.held[name] = self.clock()
        return True

    def release(self, name):
        self.held.pop(name, None)

    def age(self, name):
        return self.clock() - self.held[name] if name in self.held else None


class DirLocks:
    def __init__(self, directory):
        self.dir = directory

    def _path(self, name):
        return os.path.join(self.dir, name + ".lock")

    def acquire(self, name):
        os.makedirs(self.dir, exist_ok=True)
        try:
            fd = os.open(self._path(name), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w") as f:
            f.write(f"{os.getpid()} {int(time.time())}\n")
        return True

    def release(self, name):
        try:
            os.remove(self._path(name))
        except OSError:
            pass

    def age(self, name):
        try:
            return time.time() - os.path.getmtime(self._path(name))
        except OSError:
            return None


class GitRefLocks:
    """Locks as refs of a remote every runner reaches: `refs/jarvis-sdlc/<name>` pointing to a commit made for the lock.

    Pushing a new, unrelated commit to a ref that already exists is refused by git, so only one runner creates it."""

    PREFIX = "refs/jarvis-sdlc/"
    EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

    def __init__(self, repo, remote="origin"):
        self.repo, self.remote = repo, remote

    def _git(self, *argv, timeout=60):
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_AUTHOR_NAME="jarvis-sdlc", GIT_AUTHOR_EMAIL="jarvis-sdlc@localhost",
                   GIT_COMMITTER_NAME="jarvis-sdlc", GIT_COMMITTER_EMAIL="jarvis-sdlc@localhost")
        try:
            out = subprocess.run(["git", "-C", self.repo] + list(argv), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env)
        except (subprocess.TimeoutExpired, OSError) as e:
            return 124, "", str(e)
        return out.returncode, out.stdout.strip(), out.stderr.strip()

    def acquire(self, name):
        rc, tree, _ = self._git("hash-object", "-t", "tree", "-w", "--stdin")  # empty stdin = the empty tree
        tree = tree if rc == 0 and tree else self.EMPTY_TREE
        rc, commit, _ = self._git("commit-tree", tree, "-m", f"lock {name} {os.getpid()} {time.time()}")
        if rc != 0:
            return False
        rc, _, _ = self._git("push", self.remote, f"{commit}:{self.PREFIX}{name}")
        return rc == 0

    def release(self, name):
        self._git("push", self.remote, "--delete", self.PREFIX + name)

    def age(self, name):
        ref = self.PREFIX + name
        rc, _, _ = self._git("fetch", "--quiet", self.remote, f"+{ref}:{ref}")
        if rc != 0:
            self._git("update-ref", "-d", ref)  # gone on the remote: drop the local copy
            return None
        rc, stamp, _ = self._git("log", "-1", "--format=%ct", ref)
        return time.time() - int(stamp) if rc == 0 and stamp.isdigit() else None


# --------------------------------------------------------------------------- #
# The pool
# --------------------------------------------------------------------------- #

class Lease:
    def __init__(self, tool, ident, kind, env):
        self.tool, self.id, self.kind, self.env = tool, ident, kind, env  # kind: token | api_key | ambient

    def __repr__(self):  # never the secret
        return f"Lease({self.id}, {self.kind})"


class Pool:
    def __init__(self, cfg=None, locks=None, env=None, sleep=time.sleep, clock=time.time):
        self.cfg = cfg or {}
        self.locks = locks or MemoryLocks()
        self.env = os.environ if env is None else env
        self.sleep, self.clock = sleep, clock
        block = agent_driver.agents_block(self.cfg)
        self.wait_s = _number(block.get("wait_s"), 0)
        self.cooldown_s = _number(block.get("cooldown_s"), DEFAULT_COOLDOWN)

    # -- state of one credential ------------------------------------------- #

    def _limited(self, ident):
        age = self.locks.age("limit-" + ident)
        if age is None:
            return False
        if age >= self.cooldown_s:
            self.locks.release("limit-" + ident)
            return False
        return True

    def _take(self, ident):
        name = "lock-" + ident
        if self.locks.acquire(name):
            return True
        age = self.locks.age(name)
        if age is not None and age >= DEFAULT_LOCK_TTL:  # left by a run that died
            self.locks.release(name)
            return self.locks.acquire(name)
        return False

    def _env_for(self, tool, kind, secret):
        """Environment of the run: only the chosen credential, under the tool's own variable names."""
        env = dict(self.env)
        driver = agent_driver.DRIVERS.get(tool, {})
        tcfg = agent_driver.tool_config(self.cfg, tool)
        token_var = tcfg.get("credential_env") or driver.get("credential_env")
        key_var = tcfg.get("api_key_env") or driver.get("api_key_env")
        if kind == "ambient":
            return env
        for var in (token_var, key_var):  # a leftover of the other kind would take precedence over the chosen one
            if var:
                env.pop(var, None)
        var = token_var if kind == "token" else key_var
        if not var:
            raise agent_driver.DriverError(
                f"tool '{tool}' does not say in which variable its {'token' if kind == 'token' else 'API key'} goes: fill in "
                f"agents.tools.{tool}.{'credential_env' if kind == 'token' else 'api_key_env'}")
        env[var] = secret
        return env

    # -- public ------------------------------------------------------------- #

    def try_acquire(self, tool):
        """(lease, reason). lease None: reason is 'busy' (a token is only in use) or 'limit' (nothing left in the tool)."""
        tokens = tokens_of(self.cfg, tool, self.env)
        key = api_key_of(self.cfg, tool, self.env)
        if not tokens and not key:
            if self._limited(f"{tool}-ambient"):
                return None, "limit"
            return Lease(tool, f"{tool}-ambient", "ambient", self._env_for(tool, "ambient", None)), None
        busy = False
        for index, token in enumerate(tokens, 1):
            ident = f"{tool}-{index}"
            if self._limited(ident):
                continue
            if self._take(ident):
                return Lease(tool, ident, "token", self._env_for(tool, "token", token)), None
            busy = True
        if busy:
            return None, "busy"
        if key and not self._limited(f"{tool}-api"):
            return Lease(tool, f"{tool}-api", "api_key", self._env_for(tool, "api_key", key)), None
        return None, "limit"

    def acquire(self, first=None, exclude=()):
        """A lease of the first tool that has a credential; waits up to `wait_s` while tokens are only busy.

        exclude: tools never used for this run (the authors of the code, when the review must be independent).
        Returns (lease, reason): lease None with reason 'busy' or 'limit'."""
        deadline = self.clock() + self.wait_s
        while True:
            reasons = []
            for tool in tool_order(self.cfg, first):
                if tool not in agent_driver.DRIVERS or tool in (exclude or ()):
                    continue
                lease, reason = self.try_acquire(tool)
                if lease:
                    return lease, None
                reasons.append(reason)
            if "busy" not in reasons or self.clock() >= deadline:
                return None, "busy" if "busy" in reasons else "limit"
            self.sleep(min(POLL_SECONDS, max(1, deadline - self.clock())))

    def release(self, lease):
        if lease and lease.kind == "token":
            self.locks.release("lock-" + lease.id)

    def mark_limited(self, lease):
        """Sets the credential aside for the cooldown. The API key and the ambient login are also set aside: they are
        the end of the line for their tool."""
        if lease:
            self.locks.release("limit-" + lease.id)
            self.locks.acquire("limit-" + lease.id)

    def status(self):
        out = []
        for tool in tool_order(self.cfg):
            tokens = tokens_of(self.cfg, tool, self.env)
            for index in range(1, len(tokens) + 1):
                ident = f"{tool}-{index}"
                state = "limit" if self._limited(ident) else "busy" if self.locks.age("lock-" + ident) is not None else "free"
                out.append({"id": ident, "tool": tool, "kind": "token", "state": state})
            if api_key_of(self.cfg, tool, self.env):
                out.append({"id": f"{tool}-api", "tool": tool, "kind": "api_key", "state": "last option"})
            if not tokens and not api_key_of(self.cfg, tool, self.env):
                out.append({"id": f"{tool}-ambient", "tool": tool, "kind": "ambient", "state": "login of the machine"})
        return out


def _number(value, default):
    try:
        return max(0, float(value)) if value is not None else default
    except (TypeError, ValueError):
        return default


def run_with_pool(pool, prompt, first=None, runner=agent_driver.run, exclude=(), **kwargs):
    """Runs the prompt with a credential of the pool; on a reached limit, sets the credential aside and tries the next
    (never a tool of `exclude`).

    Returns the record of agent_driver.run plus `credential` (its name, never the secret). With nothing left:
    {"ok": False, "limit": True, "exhausted": "limit" | "busy"}."""
    tried = []
    while True:
        lease, reason = pool.acquire(first, exclude) if exclude else pool.acquire(first)
        if lease is None:
            return {"ok": False, "limit": True, "exhausted": reason, "tool": first, "credential": None, "tried": tried,
                    "exit": 1, "reduced": [], "usage": None}
        try:
            run = runner(lease.tool, prompt, env=lease.env, **kwargs)
        finally:
            pool.release(lease)
        run["credential"] = lease.id
        tried.append(lease.id)
        if not run.get("limit"):
            run["tried"] = tried
            return run
        pool.mark_limited(lease)


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent_pool.py", description="Credentials of the LLM tools of jarvis-sdlc.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="state of each credential (never the secret)")
    s.add_argument("--lock-dir", default=None)
    s.add_argument("--lock-repo", default=None)
    s.add_argument("--config", default=None)
    s.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    cfg = {}
    try:
        import jarvis_company
        _, cfg, _ = jarvis_company.load(args.config)
    except Exception:
        cfg = {}
    locks = GitRefLocks(args.lock_repo) if args.lock_repo else DirLocks(args.lock_dir) if args.lock_dir else MemoryLocks()
    rows = Pool(cfg, locks).status()
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(f"{row['id']}: {row['kind']} - {row['state']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
