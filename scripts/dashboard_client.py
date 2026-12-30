#!/usr/bin/env python3
"""
dashboard_client.py - sends what a run produced to the central dashboard, when one is configured.

The central dashboard is optional. It exists only when the configuration file has `dashboard.url` (or the
JARVIS_DASHBOARD_URL variable): without it every function here answers "not configured" and nothing leaves the machine.

  dashboard.url     address of the central dashboard (sdlc_dashboard.py), e.g. https://jarvis.example.com
  dashboard.public_url   address people open it at, when it is not the one the runs send to - a dashboard on this
                    machine (url = http://127.0.0.1:8770) published through a tunnel; null = the same as url. Only the
                    links of the messages use it (JARVIS_DASHBOARD_PUBLIC_URL)
  dashboard.token   token of the ingest route; prefer the JARVIS_DASHBOARD_TOKEN variable (a secret of the runner)

What is sent (POST <url>/api/ingest, `Authorization: Bearer <token>`):
  kind "sdlc"    the card's result.json and the tail of its events.jsonl      (sdlc_run.py, at each stage and stop)
  kind "stats"   the consolidated statistics of one flow, as the local page shows them   (stats_dashboard.py)

A dashboard that does not answer never holds a run: the timeout is short, every error is swallowed and the caller
only learns that the snapshot was not delivered. `Forwarder` sends from its own thread, keeping only the newest
snapshot of each flow.

Usage:
  python3 <jarvis-root>/scripts/dashboard_client.py check        # is it configured? does it answer?
"""

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ENV_URL = "JARVIS_DASHBOARD_URL"
ENV_TOKEN = "JARVIS_DASHBOARD_TOKEN"
ENV_PUBLIC_URL = "JARVIS_DASHBOARD_PUBLIC_URL"
TIMEOUT = 4
EVENTS_TAIL = 200
MIN_INTERVAL = 5.0   # per flow: a live flow is reconsolidated every few seconds, the central one does not need each


def settings(cfg=None, env=None):
    """{url, public_url, token} of the central dashboard; url is "" when it is not configured. The runs send to `url`;
    the links people get use `public_url`, which is `url` unless the dashboard is reached by another address."""
    env = os.environ if env is None else env
    block = (cfg or {}).get("dashboard") if isinstance(cfg, dict) else None
    block = block if isinstance(block, dict) else {}
    url = str(env.get(ENV_URL) or block.get("url") or "").strip().rstrip("/")
    if url and not url.lower().startswith(("http://", "https://")):
        url = ""
    public = str(env.get(ENV_PUBLIC_URL) or block.get("public_url") or "").strip().rstrip("/")
    if not public.lower().startswith(("http://", "https://")):
        public = ""
    return {"url": url, "public_url": public or url, "token": str(env.get(ENV_TOKEN) or block.get("token") or "").strip()}


def load_settings(config=None, env=None):
    """Settings read from the configuration file; never raises (no file, broken file -> only the environment)."""
    cfg = None
    try:
        import jarvis_company
        path = jarvis_company.find_config(config)
        cfg = jarvis_company.load_config(path) if path else None
    except Exception:  # noqa: BLE001 - the dashboard is never a reason to stop
        cfg = None
    return settings(cfg, env)


def enabled(conf):
    return bool(conf and conf.get("url") and conf.get("token"))


def link_base(conf):
    """Address the links of the messages start with: the public one, else the one the runs send to."""
    return ((conf or {}).get("public_url") or (conf or {}).get("url") or "") if (conf or {}).get("url") else ""


def card_url(conf, company, key):
    if not link_base(conf):
        return None
    return f"{link_base(conf)}/?company={urllib.parse.quote(str(company))}&card={urllib.parse.quote(str(key))}"


def flow_url(conf, sid=None, view=None):
    """Address of the flow page on the central dashboard (the same page the local dashboard serves)."""
    if not link_base(conf):
        return None
    query = [("view", view)] if view else []
    query += [("sid", sid)] if sid else []
    return f"{link_base(conf)}/flow" + ("?" + urllib.parse.urlencode(query) if query else "")


def post(conf, kind, payload, opener=None, timeout=TIMEOUT):
    """Sends one snapshot. True when the dashboard accepted it; never raises."""
    if not enabled(conf):
        return False
    try:
        body = json.dumps({"kind": kind, "sent": time.time(), **payload}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(conf["url"] + "/api/ingest", data=body, method="POST")
        req.add_header("Content-Type", "application/json; charset=utf-8")
        req.add_header("Authorization", "Bearer " + conf["token"])
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except Exception:  # noqa: BLE001 - network, TLS, refused token, bad payload: the run goes on
        return False


def sdlc_payload(company, key, result, events, project=None):
    return {"company": company, "key": key, "project": project, "result": result, "events": list(events or [])[-EVENTS_TAIL:]}


def stats_payload(snapshot):
    return {"company": snapshot.get("company") or "default", "key": snapshot.get("key"), "snapshot": snapshot}


class Forwarder:
    """Sends statistics snapshots from a thread of its own: the newest of each flow, at most one every few seconds."""

    def __init__(self, conf, send=post, interval=MIN_INTERVAL, clock=time.time):
        self.conf, self.send, self.interval, self.clock = conf, send, interval, clock
        self.pending, self.sent_at = {}, {}
        self.cond = threading.Condition()
        self.thread = None
        self.stopped = False

    def offer(self, snapshot):
        key = snapshot.get("key")
        if not key:
            return
        with self.cond:
            self.pending[key] = snapshot
            self.cond.notify()

    def start(self):
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        with self.cond:
            self.stopped = True
            self.cond.notify()

    def _due(self):
        now = self.clock()
        return [k for k in self.pending if now - self.sent_at.get(k, 0) >= self.interval]

    def flush(self, force=False):
        """Sends what is due (everything with `force`). Returns how many snapshots were delivered."""
        with self.cond:
            keys = list(self.pending) if force else self._due()
            batch = [(k, self.pending.pop(k)) for k in keys]
        delivered = 0
        for key, snapshot in batch:
            self.sent_at[key] = self.clock()
            if self.send(self.conf, "stats", stats_payload(snapshot)):
                delivered += 1
        return delivered

    def _loop(self):
        while True:
            with self.cond:
                if self.stopped:
                    return
                if not self._due():
                    self.cond.wait(timeout=1.0)
            self.flush()


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="dashboard_client.py", description="Central dashboard of Jarvis IA (client).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="says whether the central dashboard is configured and answers")
    c.add_argument("--config", default=None)
    args = ap.parse_args(argv)
    conf = load_settings(args.config)
    if not conf["url"]:
        print("result=NOT_CONFIGURED")
        return 0
    if not conf["token"]:
        print(f"result=NO_TOKEN url={conf['url']} (set {ENV_TOKEN} or dashboard.token)")
        return 1
    try:
        with urllib.request.urlopen(conf["url"] + "/healthz", timeout=TIMEOUT) as resp:
            ok = 200 <= resp.status < 300
    except (urllib.error.URLError, OSError, ValueError):
        ok = False
    print(f"result={'OK' if ok else 'UNREACHABLE'} url={conf['url']}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
