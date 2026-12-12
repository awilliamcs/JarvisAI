#!/usr/bin/env python3
"""
jev.py - JEV (TypeSafe "System One") client for Jarvis IA. Standard library only.

The JEV is not an LLM: it receives a `state` (text or JSON) and typed questions and returns
structured answers with probabilities - Choice (one option among several), Score
(level on a described scale) and Noul (probability of "yes"). It never generates text.
jarvis-dev uses it for small classification decisions (scope, agent per task,
implicit dimensions, criteria lint...) and the /jarvis router to pick the agent.
The catalog of named decisions is in jev_decide.py; this module is only the client.

Configuration (file read by jarvis_company.py):
  companies[].jev   {enabled, api_key, store_key, model, shadow, base_url, timeout_s, thresholds}
                    -> key in api_key or in the variable TYPESAFE_API_KEY_<ID>
  jev (root)        the same block, SEPARATE from the companies, used by the `jarvis` skill (router),
                    which runs before there is a company -> key in api_key or TYPESAFE_API_KEY
  Precedence of the call: --company <id> uses the company's block; --global (or no company)
  uses the root block. Never the key of one company in the flow of another.

Inviolable rules:
  - It is never a gate: unavailable (disabled, no key, network, 401...) = JevUnavailable, and the
    caller proceeds as it does today. The CLI exits with 3 in that case.
  - Shadow mode (`shadow: true` in the block or JARVIS_JEV_SHADOW=1): the call happens and is
    recorded, but the action returned is always "shadow" (the skill decides as it does today). It is
    used to calibrate the thresholds with real data before letting the JEV act.
  - Only text from the artifacts and from the request goes into the `state`; never source code, secrets or tokens.
  - Each call becomes a `jev` event in the feature's statistics (tokens, versioned model,
    latency, decision, action) - best effort, it never brings the script down.

Environment variables: JARVIS_JEV=0 turns everything off; JARVIS_JEV_SHADOW=1 forces shadow mode;
JARVIS_JEV_CACHE=0 turns the cache off; TYPESAFE_BASE_URL replaces the URL when the block does not set
base_url (e.g. a LiteLLM proxy).

Usage:
  python3 <jarvis-root>/scripts/jev.py status [--company ID | --global] [--json]   # state (never the key)
  python3 <jarvis-root>/scripts/jev.py test   [--company ID | --global]            # one minimal question to the API
  python3 <jarvis-root>/scripts/jev.py ask    [--company ID | --global] --state-file F --questions-file Q [--no-cache]

Exit codes: 0 ok; 2 usage error; 3 JEV unavailable (disabled, no key, network, API error).
"""

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import jarvis_company as jc  # noqa: E402
import jarvis_paths as jp  # noqa: E402

API_PATH = "/v1/systemone"
ENV_DISABLE = "JARVIS_JEV"
ENV_SHADOW = "JARVIS_JEV_SHADOW"
ENV_CACHE = "JARVIS_JEV_CACHE"
ENV_BASE_URL = "TYPESAFE_BASE_URL"
USD_PER_MTOK = 0.042          # input price published by TypeSafe (output is free); only for the dashboard
RETRY_STATUS = (429, 529)
RETRY_DELAYS = (0.0, 0.6, 1.8)  # 3 attempts in total, only on 429/529
STATE_MAX_CHARS = 80_000      # ~20k tokens: slack below the 32k limit of the state
EXIT_UNAVAILABLE = 3
HTTP_HINTS = {
    401: "invalid or revoked key",
    403: "no permission",
    404: "endpoint not found (check base_url)",
    422: "invalid request (state or questions)",
    429: "rate limit",
    529: "service overloaded",
}


class JevUnavailable(Exception):
    """JEV disabled, without a key, without network or with an API error: the caller proceeds without it."""


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

def shadow_forced():
    return os.environ.get(ENV_SHADOW, "").strip() == "1"


def cache_enabled():
    return os.environ.get(ENV_CACHE, "").strip() != "0"


def resolve(company=None, global_scope=False, config=None):
    """Effective JEV configuration: the company's block (--company) or the root one (--global / no company).

    Returns the normalized block (with `_key`) plus `scope` (company|global) and `scope_label`.
    Raises JevUnavailable when turned off, disabled, without a key or with a company that does not exist.
    """
    if os.environ.get(ENV_DISABLE, "").strip() == "0":
        raise JevUnavailable("JEV turned off in this session (JARVIS_JEV=0)")
    if company and not global_scope:
        try:
            c = jc.resolve(company, config)
        except jc.ConfigError as e:
            raise JevUnavailable(f"company '{company}': {e}")
        j, scope, label = dict(c["jev"]), "company", f"company {c['id']}"
        j["company"] = c["id"]
    else:
        _, j = jc.load_global_jev(config)
        j, scope, label = dict(j), "global", "`jev` block at the root of the configuration (/jarvis router)"
        j["company"] = None
    if not j["enabled"]:
        raise JevUnavailable(f"JEV disabled ({label})")
    if not j["_key"]:
        raise JevUnavailable(f"JEV enabled without a key ({label}; expected in api_key or {j['key_env']}) - run `python setups/setup.py --enable jev`")
    if j["base_url"] == jc.JEV_DEFAULT_BASE_URL and os.environ.get(ENV_BASE_URL, "").strip():
        j["base_url"] = os.environ[ENV_BASE_URL].strip().rstrip("/")
    j["shadow"] = bool(j["shadow"] or shadow_forced())
    j["scope"], j["scope_label"] = scope, label
    return j


def status(company=None, global_scope=False, config=None):
    """Public state of the JEV (never the key): {available, reason, scope, model, shadow, key_source, ...}."""
    try:
        j = resolve(company, global_scope, config)
    except JevUnavailable as e:
        return {"available": False, "reason": str(e), "scope": "global" if (global_scope or not company) else "company"}
    return {"available": True, "reason": None, "scope": j["scope"], "company": j["company"], "model": j["model"],
            "base_url": j["base_url"], "shadow": j["shadow"], "key_source": j["key_source"], "timeout_s": j["timeout_s"]}


# --------------------------------------------------------------------------- #
# Call
# --------------------------------------------------------------------------- #

def _cache_dir():
    """<stats>/jev-cache: the single statistics directory (JARVIS_STATS_DIR, `stats.dir` or <artifacts>/.stats)."""
    d = jp.stats_dir()
    return os.path.join(d, "jev-cache") if d else None


def _truncate_state(state):
    """Limits the state to the budget (strings and values of dictionaries/lists, recursively)."""
    if isinstance(state, str):
        return state if len(state) <= STATE_MAX_CHARS else state[:STATE_MAX_CHARS] + "\n[... truncated by jarvis ...]"
    if isinstance(state, dict):
        return {k: _truncate_state(v) for k, v in state.items()}
    if isinstance(state, list):
        return [_truncate_state(v) for v in state]
    return state


def system_one(cfg, state, questions, cache=True, model=None):
    """POST /v1/systemone. Returns the API JSON plus `cached` and `latency_ms`. Raises JevUnavailable.

    `questions` is the map {id: {"type": "noul|choice|score", "instructions": ..., "criteria": ...}}.
    Questions on the same state run in parallel in the API: prefer one call with several questions.
    """
    if not isinstance(questions, dict) or not questions:
        raise JevUnavailable("no question for the JEV")
    payload = {"state": _truncate_state(state), "model": model or cfg["model"], "questions": questions}
    # Sent in insertion order (the order of the options and of the questions is significant); the cache
    # key uses the canonical form (sorted keys) so that the same request always hits the cache.
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    cache_path = None
    if cache and cache_enabled():
        cdir = _cache_dir()
        if cdir:
            cache_path = os.path.join(cdir, hashlib.sha256(canonical).hexdigest()[:32] + ".json")
            if os.path.isfile(cache_path):
                try:
                    with open(cache_path, encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, dict) and isinstance(data.get("answers"), dict):
                        data["cached"], data["latency_ms"] = True, 0
                        _note_call(cfg, data)
                        return data
                except (OSError, ValueError):
                    pass

    url = cfg["base_url"] + API_PATH
    headers = {"Authorization": f"Bearer {cfg['_key']}", "Content-Type": "application/json",
               "Accept": "application/json", "User-Agent": "jarvis-ia/jev.py"}
    t0 = time.monotonic()
    last_code = None
    data = None
    for i, delay in enumerate(RETRY_DELAYS):
        if delay:
            time.sleep(delay)
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=cfg["timeout_s"]) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            break
        except urllib.error.HTTPError as e:
            last_code = e.code
            if e.code in RETRY_STATUS and i < len(RETRY_DELAYS) - 1:
                continue
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace")[:200].replace("\n", " ")
            except Exception:  # noqa: BLE001
                pass
            raise JevUnavailable(f"HTTP {e.code} {HTTP_HINTS.get(e.code, '')}".strip() + (f": {detail}" if detail else ""))
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise JevUnavailable(f"connection to the JEV failed ({url}): {getattr(e, 'reason', e)}")
    if data is None:
        raise JevUnavailable(f"HTTP {last_code} after {len(RETRY_DELAYS)} attempts")
    if not isinstance(data, dict) or not isinstance(data.get("answers"), dict):
        raise JevUnavailable("unexpected answer from the JEV (no `answers`)")
    data["cached"], data["latency_ms"] = False, int((time.monotonic() - t0) * 1000)
    if cache_path:
        try:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except OSError:
            pass
    _note_call(cfg, data)
    return data


# Calls made in this process (to add up tokens and latency into a single statistics event).
_CALLS = []


def _note_call(cfg, data):
    inp, out = usage_of(data)
    _CALLS.append({"model": data.get("model") or cfg.get("model"), "input_tokens": inp, "output_tokens": out,
                   "latency_ms": int(data.get("latency_ms") or 0), "cached": bool(data.get("cached"))})


def take_calls():
    """Returns and clears the calls recorded in this process."""
    calls = list(_CALLS)
    _CALLS.clear()
    return calls


# --------------------------------------------------------------------------- #
# Common interpretation
# --------------------------------------------------------------------------- #

def confidence_of(answer):
    """Confidence 0..1 of an answer: Choice/Score use `confidence`; Noul uses the distance from 0.5."""
    if not isinstance(answer, dict):
        return 0.0
    if answer.get("type") == "noul":
        try:
            return min(1.0, abs(float(answer.get("noul", 0.5)) - 0.5) * 2)
        except (TypeError, ValueError):
            return 0.0
    try:
        return max(0.0, min(1.0, float(answer.get("confidence", 0.0))))
    except (TypeError, ValueError):
        return 0.0


def action_for(confidence, thresholds, shadow=False):
    """act (follow the answer) | hint (a hint; the LLM decides) | defer (decide as today) | shadow (record only)."""
    if shadow:
        return "shadow"
    if confidence >= float(thresholds.get("act", 1.01)):
        return "act"
    if confidence >= float(thresholds.get("hint", 1.01)):
        return "hint"
    return "defer"


def usage_of(data):
    u = data.get("usage") if isinstance(data, dict) else None
    u = u if isinstance(u, dict) else {}
    try:
        return int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0)
    except (TypeError, ValueError):
        return 0, 0


def cost_usd(input_tokens):
    return round(input_tokens / 1_000_000 * USD_PER_MTOK, 8)


# --------------------------------------------------------------------------- #
# Statistics (best effort)
# --------------------------------------------------------------------------- #

def record_usage(args, record):
    """Writes a `jev` event to the statistics of the session/feature. Never fails, never writes to stdout.

    Router decisions (/jarvis, root block) without an ID_Task go to the router's own log
    (<stats>/router/router.jsonl), which the dashboard shows under "Roteador LLM / JEV" - never to a feature flow.
    """
    try:
        import stats  # noqa: WPS433 - late import: only who records pays the cost
        if not stats.stats_enabled():
            return False
        if record.get("scope") == "global" and not getattr(args, "task", None):
            return stats.record_router(dict(record, t="jev"))
        ns = argparse.Namespace(
            root=getattr(args, "root", ".") or ".", project=getattr(args, "project", None),
            group=getattr(args, "group", None), company=getattr(args, "company", None),
            base=getattr(args, "base", None), task=getattr(args, "task", None),
        )
        rec = dict(record)
        rec["t"] = "jev"
        stats._manual_event(ns, rec)
        return True
    except (Exception, SystemExit):  # noqa: BLE001 - statistics never get in the way of the decision
        return False


def record_calls(args, cfg, decision, action, confidence=None, answer=None, agree=None, ok=True, extra=None):
    """Adds up the calls made since the last take_calls() into a single `jev` event and writes it (best effort).

    `extra`: more keys for the event (e.g. `items`, the per-task answers of `agent --tasks-file`, which the statistics
    reconcile with the approved tasks.md; `note`, the --why of an override)."""
    calls = take_calls()
    rec = {
        "decision": decision, "scope": cfg.get("scope"), "company": cfg.get("company"),
        "model": (calls[-1]["model"] if calls else cfg.get("model")), "calls": len(calls),
        "input_tokens": sum(c["input_tokens"] for c in calls), "output_tokens": sum(c["output_tokens"] for c in calls),
        "latency_ms": sum(c["latency_ms"] for c in calls), "cached": bool(calls) and all(c["cached"] for c in calls),
        "shadow": bool(cfg.get("shadow")), "action": action, "confidence": confidence,
        "answer": (str(answer)[:120] if answer is not None else None), "agree": agree, "ok": ok,
    }
    for k, v in (extra or {}).items():
        if v not in (None, "", {}, []):
            rec[k] = v
    return record_usage(args, rec)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _add_scope_args(sp):
    jp.add_arguments(sp)
    sp.add_argument("--global", dest="global_scope", action="store_true", help="uses the root `jev` block (/jarvis router) instead of the company's")
    sp.add_argument("--config", default=None, help="configuration file (default: the same as jarvis_company.py)")
    sp.add_argument("--task", default=None, help="ID_Task for the statistics (default: the task already associated with the session)")


def cmd_status(args):
    st = status(getattr(args, "company", None), args.global_scope, args.config)
    if args.json:
        print(json.dumps(st, ensure_ascii=False, indent=2))
    elif st["available"]:
        print(f"JEV available - scope {st['scope']}" + (f" (company {st['company']})" if st.get("company") else "")
              + f" · model {st['model']} · key: {st['key_source']} · {st['base_url']}"
              + (" · SHADOW MODE (it answers and records; the skill decides as it does today)" if st["shadow"] else ""))
    else:
        print(f"JEV unavailable: {st['reason']}")
    return 0 if st["available"] else EXIT_UNAVAILABLE


def cmd_test(args):
    try:
        cfg = resolve(getattr(args, "company", None), args.global_scope, args.config)
        data = system_one(cfg, "The export button crashes Safari. Works in Chrome.",
                          {"is_defect": {"type": "noul", "instructions": "Is this message reporting a software defect?"}},
                          cache=False)
    except JevUnavailable as e:
        print(f"jev: test failed - {e}", file=sys.stderr)
        return EXIT_UNAVAILABLE
    inp, _out = usage_of(data)
    noul = data["answers"].get("is_defect", {}).get("noul")
    print(f"jev: ok - model {data.get('model') or cfg['model']} · {data['latency_ms']} ms · {inp} input tokens "
          f"(~US$ {cost_usd(inp):.6f}) · is_defect = {noul}")
    record_calls(args, cfg, "test", "test", answer=noul)
    return 0


def _read_json_arg(path, label):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f"jev: could not read {label} ({path}): {e}", file=sys.stderr)
        raise SystemExit(2)


def cmd_ask(args):
    if not args.state_file and args.state is None:
        print("jev: pass --state-file <json|txt> or --state <text>", file=sys.stderr)
        return 2
    if args.state_file:
        try:
            with open(args.state_file, encoding="utf-8-sig") as f:
                raw = f.read()
        except OSError as e:
            print(f"jev: could not read --state-file: {e}", file=sys.stderr)
            return 2
        try:
            state = json.loads(raw)
        except ValueError:
            state = raw
    else:
        state = args.state
    questions = _read_json_arg(args.questions_file, "--questions-file")
    try:
        cfg = resolve(getattr(args, "company", None), args.global_scope, args.config)
        data = system_one(cfg, state, questions, cache=not args.no_cache)
    except JevUnavailable as e:
        print(json.dumps({"action": "unavailable", "reason": str(e)}, ensure_ascii=False))
        return EXIT_UNAVAILABLE
    record_calls(args, cfg, args.decision or "ask", "shadow" if cfg["shadow"] else "raw")
    data["shadow"] = cfg["shadow"]
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="jev.py", description="JEV (TypeSafe System One) client for Jarvis IA.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("status", help="Shows whether the JEV is available for the company (or for the router) - never the key")
    _add_scope_args(sp)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_status)

    sp = sub.add_parser("test", help="Asks one minimal question to the API to validate key and connection")
    _add_scope_args(sp)
    sp.set_defaults(fn=cmd_test)

    sp = sub.add_parser("ask", help="Generic call: state + questions in JSON (escape hatch for cases outside the catalog)")
    _add_scope_args(sp)
    sp.add_argument("--state-file", default=None, help="file with the state (JSON or text)")
    sp.add_argument("--state", default=None, help="state as text")
    sp.add_argument("--questions-file", required=True, help="JSON file with the map of questions")
    sp.add_argument("--decision", default=None, help="name of the decision for the statistics")
    sp.add_argument("--no-cache", action="store_true")
    sp.set_defaults(fn=cmd_ask)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
