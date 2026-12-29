#!/usr/bin/env python3
"""
agent_pool.py - credentials of the LLM providers of jarvis-sdlc: the subscriptions first, by priority, and the API keys
only when no subscription is left.

A provider is one entry of `agents.tools` in the configuration file. It has at most ONE subscription and ONE API key:
accounts of the same provider are never switched, only providers are.

  agents.order                        ["claude", "codex", "gemini", "deepseek"]   priority of the providers
                                      (null = only the default provider)
  agents.cooldown_s                   seconds a credential that reached its limit stays aside (null = 3600)
  agents.tools.<id>.driver            tool that runs the provider (null = the id itself): "gemini" runs through
                                      "antigravity", "deepseek" through "claude"
  agents.tools.<id>.subscription      token of the provider's subscription, in the tool's own token variable
  agents.tools.<id>.api_key           API key of the provider
  agents.tools.<id>.env               variables that are not secrets, e.g. {"ANTHROPIC_BASE_URL": "..."}

On a runner the secrets do not live in the file: JARVIS_AGENT_<ID>_SUBSCRIPTION and JARVIS_AGENT_<ID>_API_KEY (sdlc_ci.py
builds them from the JSON secret JARVIS_AGENT_KEYS). The file wins when both exist.

Order of use:
  1. The subscriptions, in the order of the providers. A provider with nothing configured runs with the login the
     machine already has ("ambient") as its subscription - unless it sends its tool to another API (an `env` with a
     *_BASE_URL), which only works with its own API key.
  2. When every subscription reached its limit, the API keys, in the same order.
  3. Nothing left: the stage stops with limit=true (exit 12) and the retry workflow resumes the card later.

A credential that reached its limit is remembered only inside this run, for `cooldown_s`; after it, the subscription is
tried again before any API key. A new run (another card, another job) tries it once more: a run that is already over
its limit fails at the first request.

The environment of a stage carries only the chosen credential, under the tool's own variable: every JARVIS_AGENT_*
variable, the job's AGENT_KEYS and the credential variables of every tool are removed - the stage runs the code of the
repository (tests, build) and that code must not read the keys. A credential is never printed nor written anywhere:
it is named `<provider>-subscription`, `<provider>-api_key` or `<provider>-ambient`.

Usage:
  python3 <jarvis-root>/scripts/agent_pool.py status [--config FILE] [--json]
  python3 <jarvis-root>/scripts/agent_pool.py drivers [--first PROVIDER] [--config FILE]   # tools to install on a runner
      (reads JARVIS_CONFIG_JSON when it is set, as the CI job does before the configuration is written to a file)
"""

import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import agent_driver  # noqa: E402

DEFAULT_COOLDOWN = 3600
ENV_PREFIX = "JARVIS_AGENT_"
JOB_SECRET = "AGENT_KEYS"     # the raw JSON secret of the CI job (sdlc_ci.py)
KINDS = ("subscription", "api_key")


def env_name(provider, kind):
    """JARVIS_AGENT_<ID>_SUBSCRIPTION / JARVIS_AGENT_<ID>_API_KEY."""
    return ENV_PREFIX + re.sub(r"[^A-Z0-9]", "_", provider.upper()) + "_" + kind.upper()


def secret_of(cfg, provider, kind, env=None):
    """The subscription token or the API key of a provider: the file first, then its variable. "" = none."""
    env = os.environ if env is None else env
    value = agent_driver.tool_config(cfg, provider).get(kind)
    return str(value or "").strip() or str(env.get(env_name(provider, kind)) or "").strip()


def provider_order(cfg, first=None):
    """Providers to try, in order: the one asked for (or the default) and then `agents.order`, without repeating."""
    order = agent_driver.agents_block(cfg).get("order")
    order = [str(t).strip().lower() for t in order] if isinstance(order, list) else []
    out = []
    for provider in [first or agent_driver.default_tool(cfg)] + order:
        if provider and provider not in out:
            out.append(provider)
    return out


def credential_vars(cfg):
    """Every variable through which a tool reads a credential: the drivers' own and the ones a provider names."""
    names = set()
    for driver in agent_driver.DRIVERS.values():
        names.update(v for v in (driver.get("credential_env"), driver.get("api_key_env")) if v)
    block = agent_driver.agents_block(cfg).get("tools")
    for entry in (block.values() if isinstance(block, dict) else []):
        if isinstance(entry, dict):
            names.update(str(v) for v in (entry.get("credential_env"), entry.get("api_key_env")) if v)
    return names


class Lease:
    def __init__(self, provider, driver, kind, env):
        self.provider, self.driver, self.kind, self.env = provider, driver, kind, env  # kind: subscription | api_key | ambient
        self.id = f"{provider}-{kind}"

    def __repr__(self):  # never the secret
        return f"Lease({self.id})"


class Pool:
    def __init__(self, cfg=None, env=None, clock=time.time):
        self.cfg = cfg or {}
        self.env = os.environ if env is None else env
        self.clock = clock
        self.cooldown_s = _number(agent_driver.agents_block(self.cfg).get("cooldown_s"), DEFAULT_COOLDOWN)
        self.limited = {}  # credential id -> moment it reached its limit (this run only)

    # -- state of one credential ------------------------------------------- #

    def _is_limited(self, ident):
        since = self.limited.get(ident)
        if since is None:
            return False
        if self.clock() - since >= self.cooldown_s:
            del self.limited[ident]
            return False
        return True

    def _env_for(self, provider, driver, kind, secret):
        """Environment of the run: the provider's `env`, and only the chosen credential under the tool's own variable."""
        env = {k: v for k, v in self.env.items() if not k.startswith(ENV_PREFIX) and k != JOB_SECRET}
        tcfg = agent_driver.tool_config(self.cfg, provider)
        spec = agent_driver.DRIVERS.get(driver, {})
        token_var = tcfg.get("credential_env") or spec.get("credential_env")
        key_var = tcfg.get("api_key_env") or spec.get("api_key_env")
        own = {v for v in (token_var, key_var) if v}
        # Ambient keeps what the machine gives its own tool; any other kind keeps only the chosen credential.
        for name in credential_vars(self.cfg) - (own if kind == "ambient" else set()):
            env.pop(name, None)
        extra = tcfg.get("env") if isinstance(tcfg.get("env"), dict) else {}
        env.update({str(k): str(v) for k, v in extra.items() if v is not None})
        if kind == "ambient":
            return env
        var = token_var if kind == "subscription" else key_var
        if not var:
            field = "credential_env" if kind == "subscription" else "api_key_env"
            raise agent_driver.DriverError(
                f"provider '{provider}' has a {kind.replace('_', ' ')} but its tool '{driver}' reads none from a "
                f"variable: fill in agents.tools.{provider}.{field}, or remove the {kind.replace('_', ' ')}")
        env[var] = secret
        return env

    # -- public ------------------------------------------------------------- #

    def candidates(self, first=None):
        """(provider, driver, kind, secret) in the order of use: every subscription, then every API key."""
        providers = []
        for provider in provider_order(self.cfg, first):
            if agent_driver.tool_config(self.cfg, provider).get("credentials") not in (None, "", []):
                raise agent_driver.DriverError(
                    f"agents.tools.{provider}.credentials (a list of tokens) is no longer read: one provider has one "
                    f"subscription - move the token to agents.tools.{provider}.subscription and remove `credentials`")
            driver = agent_driver.driver_of(self.cfg, provider)
            if driver in agent_driver.DRIVERS:
                providers.append((provider, driver))
        out = []
        for provider, driver in providers:
            token = secret_of(self.cfg, provider, "subscription", self.env)
            if token:
                out.append((provider, driver, "subscription", token))
            elif not secret_of(self.cfg, provider, "api_key", self.env) and \
                    not agent_driver.redirects(agent_driver.tool_config(self.cfg, provider)):
                out.append((provider, driver, "ambient", None))
        for provider, driver in providers:
            key = secret_of(self.cfg, provider, "api_key", self.env)
            if key:
                out.append((provider, driver, "api_key", key))
        return out

    def acquire(self, first=None, exclude=()):
        """The first credential, in the order of use, that did not reach its limit; None = nothing left.

        exclude: providers never used for this run (the authors of the code, when the review must be independent)."""
        for provider, driver, kind, secret in self.candidates(first):
            if provider in (exclude or ()):
                continue
            if not self._is_limited(f"{provider}-{kind}"):
                return Lease(provider, driver, kind, self._env_for(provider, driver, kind, secret))
        return None

    def mark_limited(self, lease):
        if lease:
            self.limited[lease.id] = self.clock()

    def status(self):
        rows = []
        for provider, driver, kind, _ in self.candidates():
            ident = f"{provider}-{kind}"
            rows.append({"id": ident, "provider": provider, "tool": driver, "kind": kind,
                         "state": "limit" if self._is_limited(ident) else "ready"})
        return rows


def _number(value, default):
    try:
        return max(0, float(value)) if value is not None else default
    except (TypeError, ValueError):
        return default


def run_with_pool(pool, prompt, first=None, runner=agent_driver.run, exclude=(), **kwargs):
    """Runs the prompt with the first credential available; on a reached limit, sets it aside and tries the next
    (never a provider of `exclude`).

    Returns the record of agent_driver.run plus `provider`, `credential` (its name, never the secret) and
    `credential_kind`. With nothing left: {"ok": False, "limit": True, "credential": None, "tried": [...]}."""
    tried = []
    while True:
        lease = pool.acquire(first, exclude) if exclude else pool.acquire(first)
        if lease is None:
            return {"ok": False, "limit": True, "tool": None, "provider": None, "credential": None,
                    "credential_kind": None, "tried": tried, "exit": 1, "reduced": [], "usage": None}
        run = runner(lease.provider, prompt, env=lease.env, **kwargs)
        run.update(provider=lease.provider, credential=lease.id, credential_kind=lease.kind)
        tried.append(lease.id)
        if not run.get("limit"):
            run["tried"] = tried
            return run
        pool.mark_limited(lease)


def drivers(cfg, first=None):
    """Tools the providers of the order run on, without repeating: what a runner has to install."""
    out = []
    for provider in provider_order(cfg, first):
        driver = agent_driver.driver_of(cfg, provider)
        if driver in agent_driver.DRIVERS and driver not in out:
            out.append(driver)
    return out


def _load_config(path):
    raw = str(os.environ.get("JARVIS_CONFIG_JSON") or "").strip()
    if raw and not path:
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}
    try:
        import jarvis_company
        _, cfg, _ = jarvis_company.load(path)
        return cfg
    except Exception:
        return {}


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent_pool.py", description="Credentials of the LLM providers of jarvis-sdlc.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="the credentials in their order of use (never the secret)")
    s.add_argument("--config", default=None)
    s.add_argument("--json", action="store_true")
    d = sub.add_parser("drivers", help="tools of the providers of the order, one per line (to install on a runner)")
    d.add_argument("--first", default=None)
    d.add_argument("--config", default=None)
    args = p.parse_args(argv)
    cfg = _load_config(args.config)
    if args.cmd == "drivers":
        print("\n".join(drivers(cfg, (args.first or "").strip().lower() or None)))
        return 0
    rows = Pool(cfg).status()
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for n, row in enumerate(rows, 1):
            print(f"{n}. {row['id']} ({row['tool']}) - {row['state']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
