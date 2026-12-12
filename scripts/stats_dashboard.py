#!/usr/bin/env python3
"""
stats_dashboard.py - local dashboard of the jarvis-dev statistics (http://127.0.0.1:8765).

It starts by itself: the first hook of the skill (`stats.py hook`) launches this server as a detached
process and the URL shows up in the chat. A single instance per machine (lock in
<JARVIS_ARTIFACTS_DIR>/.stats/dashboard.json); if one is already responding, this one exits with 0.

What it does:
  - every ~1.5 s it reads the session files of the SINGLE statistics directory (<stats>/sessions/<sid>.events.jsonl,
    recent ones) and, when the events or the transcripts change, consolidates again with stats.consolidate(). This way
    the tokens and the activity of the subagents show up even when no hook of the main agent fires
    (a long worker, for example). A flow = session × feature: several sessions on the same ID_Task show up
    apart, and a session that went through two features has two flows (the feature's statistics.md aggregates);
  - the page shows ONLY the flow in question (no selector): it opens with ?sid=<session> (URL of `stats.py url`) and
    follows that session (its current feature), with ?flow=<Project>/<ID_Task>#<session> (one exact flow), or with
    ?task=<Project>/<ID_Task> (the most recent session of that feature, with the others listed); without a parameter,
    the most recent flow;
  - it serves the page (stats_dashboard.html, with the default language of the configuration file in
    <meta name="jarvis-language">: `language` starting with "en" opens in English), the state at /api/state,
    the updates at /events (SSE) and the feature artifacts at /artifact?key=<task>&file=<relative path> (only .md/.json/.jsonl/.txt inside
    <artifacts>/<Project> of the task - it is the link of the "Artifacts" list of the dashboard; with &root=docs, a jarvis-docs
    run: .md/.json/.txt/.yaml/.yml/.png inside the documentation directory of its mode);
  - it does not scan the artifacts tree: all it needs is in the statistics directory (JARVIS_STATS_DIR,
    `stats.dir` of the configuration file or <JARVIS_ARTIFACTS_DIR>/.stats);
  - it listens only on 127.0.0.1 and refuses a Host other than 127.0.0.1/localhost (protection against DNS rebinding);
  - with a central dashboard configured (`dashboard.url` and its token) it also SENDS each snapshot that changed to it
    (dashboard_client.Forwarder: own thread, short timeout, errors ignored); `--push-once [--task ID]` sends the
    current ones and exits. Without that configuration nothing leaves the machine;
  - it shuts down by itself after --idle-minutes without any change (default 30) and removes the lock.

Usage:
  python3 <jarvis-root>/scripts/stats_dashboard.py [--base DIR] [--port 8765] [--idle-minutes 30]

Exit codes: 0 ok (also when another instance is already running), 2 base not configured.
"""

import argparse
import glob
import hashlib
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dashboard_client  # noqa: E402
import jarvis_paths  # noqa: E402
import stats  # noqa: E402

HTML_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats_dashboard.html")
SCAN_EVERY = 1.5
LIVE_REFRESH = 10.0            # live task: reconsolidates at least every 10 s (clock, forecast)
RECENT_DAYS = 7
MAX_TASKS = 30
ARTIFACT_EXT = (".md", ".json", ".jsonl", ".txt")
# jarvis-docs run (`docs` profile): the documents and their attachments, served from the documentation directory of the
# run's mode (`docs_dir` of its statistics) - diagrams as images, OpenAPI/AsyncAPI as text.
DOCS_ARTIFACT_EXT = (".md", ".json", ".txt", ".yaml", ".yml", ".png")
ARTIFACT_TYPES = {".json": "application/json; charset=utf-8", ".png": "image/png"}
LANG_META = '<meta name="jarvis-language" content="">'  # the page reads the default language from here (English if empty)


def page_language(config=None):
    """Default language of the page: root `language` of the configuration file starting with "pt" -> "pt-BR"; the rest
    (another language, missing field, missing or unreadable file) -> "en". The choice made on the page takes precedence."""
    try:
        import jarvis_company
        path = jarvis_company.find_config(config)
        lang = jarvis_company.default_language_of(jarvis_company.load_config(path)) if path else ""
    except Exception:  # noqa: BLE001 - a broken configuration does not bring the dashboard down
        lang = ""
    return "pt-BR" if str(lang).strip().lower().startswith("pt") else "en"


def resolve_artifact(project_dir, rel, exts=ARTIFACT_EXT):
    """Absolute path of an artifact of the task, or None: only files with the allowed extensions (text, by default)
    INSIDE the given root (<artifacts>/<Project>, or the documentation directory of a jarvis-docs run)."""
    if not project_dir or not rel or not str(rel).lower().endswith(exts):
        return None
    parts = str(rel).replace("\\", "/").strip("/").split("/")
    if any(p in ("", ".", "..") for p in parts):
        return None
    base = os.path.realpath(project_dir)
    full = os.path.realpath(os.path.join(base, *parts))
    try:
        inside = os.path.commonpath([base, full]) == base
    except ValueError:  # Windows: different drives
        inside = False
    return full if inside and os.path.isfile(full) else None


class Monitor:
    """Discovers the tasks, reconsolidates what changed and keeps the last state of each one."""

    def __init__(self, store, forward=None):
        self.store = store
        self.forward = forward     # central dashboard configured: receives each snapshot that changed
        self.snap = {}             # key -> stats
        self.sigs = {}             # key -> signature of the source files
        self.tps = {}              # key -> (signature of the events, transcripts)
        self.version = 0
        self.last_change = time.time()
        self.cond = threading.Condition()

    def targets(self):
        """One flow per session × feature, read from the session files of the single statistics directory.

        The `bind` events of the file tell which features the session went through (and where the artifacts of each one
        are); a session without a `bind` is the provisional flow (no ID_Task yet), with the project of the session state.
        """
        out = {}
        cutoff = time.time() - RECENT_DAYS * 86400
        for ev in sorted(glob.glob(os.path.join(glob.escape(self.store.sessions), "*.events.jsonl"))):
            try:
                if os.path.getmtime(ev) < cutoff:
                    continue
            except OSError:
                continue
            sid = os.path.basename(ev)[:-len(".events.jsonl")]
            flows = {}  # one flow per execution × feature (legacy: session × feature)
            lanes_by_ex = {}  # multi-system mode: execution -> last `raias` event
            events = stats.read_jsonl(ev)
            for e in events:
                if e.get("t") == "raias" and e.get("ex") and e.get("lanes"):
                    lanes_by_ex[e["ex"]] = e
            for e in events:
                if e.get("t") == "bind" and e.get("tk") and e.get("project_dir") and e.get("task"):
                    ex = e.get("ex") if e.get("n") else None
                    if ex in lanes_by_ex and e["tk"] in stats.lane_keys(lanes_by_ex[ex]):
                        continue  # the lane of that system replaces the flow of the bind (same key)
                    flows.setdefault((e["tk"], os.path.normcase(os.path.abspath(e["project_dir"])), ex), e)
            for ex, rec in lanes_by_ex.items():
                for lane in rec["lanes"]:
                    flows.setdefault((lane["tk"], os.path.normcase(os.path.abspath(lane["project_dir"])), ex),
                                     {"project": lane["project"], "project_dir": lane["project_dir"], "task": rec.get("task"),
                                      "n": lane.get("n")})
            st = stats.read_json(self.store.session_state(sid)) or {}
            for ex in lanes_by_ex:  # the orchestration of each multi-system execution: the general dashboard of the session
                t = stats.Target(self.store, st.get("project"), st.get("project_dir"), None, sid, ex=ex, orch=True)
                out[t.key] = t
            # execution open and without a feature yet (e.g. Constitution before the ID_Task): provisional flow of the session
            pending = st.get("project_dir") and not st.get("task") and st.get("ex") not in lanes_by_ex and (not flows or (
                st.get("ex") and not any(k[2] == st["ex"] for k in flows)))
            if pending:
                t = stats.Target(self.store, st.get("project"), st["project_dir"], None, sid, ex=st.get("ex"))
                out[t.key] = t
            for (tk, ident, ex), e in flows.items():
                t = stats.Target(self.store, e.get("project") or tk.split("/")[0], e["project_dir"], e["task"], sid,
                                 ex=ex, n=e.get("n") if ex else None)
                if t.key in out:  # same feature in another artifacts directory (another company): distinct key
                    t.key = f"{t.key}@{hashlib.sha1(ident.encode('utf-8')).hexdigest()[:6]}"
                out[t.key] = t
        return out

    @staticmethod
    def _fsig(path):
        try:
            s = os.stat(path)
            return (s.st_mtime_ns, s.st_size)
        except OSError:
            return None

    def signature(self, key, target):
        esig = self._fsig(target.events)
        cached = self.tps.get(key)
        if not cached or cached[0] != esig:
            tps = {e["tp"] for e in stats.read_jsonl(target.events) if e.get("tp")}
            state_tp = (stats.read_json(self.store.session_state(target.sid)) or {}).get("tp")
            if state_tp:
                tps.add(state_tp)
            self.tps[key] = cached = (esig, sorted(tps))
        parts = [esig]
        for tp in cached[1]:
            parts.append(self._fsig(tp))
            parts.extend(self._fsig(f) for f in stats.subagent_files(tp))
        return tuple(parts)

    def scan(self):
        changed = False
        found = self.targets()
        for key in list(self.snap):
            if key not in found:
                self.snap.pop(key, None)
                self.sigs.pop(key, None)
                changed = True
        t_now = time.time()
        # the orchestration (multi-system mode) last: it reads the freshly consolidated summary of each lane
        for key, target in sorted(found.items(), key=lambda kv: bool(getattr(kv[1], "orch", False))):
            sig = self.signature(key, target)
            prev = self.snap.get(key)
            live = prev and not stats.is_done(prev.get("status")) and prev.get("live", {}).get("state") in ("active", "waiting", "between")
            stale_clock = live and t_now - prev.get("generated_ts", 0) >= LIVE_REFRESH
            if sig == self.sigs.get(key) and prev and not stale_clock:
                continue
            try:
                with target.lock():
                    self.snap[key] = stats.consolidate(target, t_now)
                if self.forward:
                    self.forward(self.snap[key])
                if sig != self.sigs.get(key):
                    self.last_change = t_now
                self.sigs[key] = sig
                changed = True
            except Exception as e:  # noqa: BLE001 - one broken task does not bring the dashboard down
                self.store.log_error(f"dashboard:{key}", e)
        # LLM router / JEV: JEV decisions outside any feature (its own record, stats.record_router).
        rsig = self._fsig(stats.router_path(self.store))
        if rsig != getattr(self, "router_sig", None):
            try:
                self.router = stats.router_snapshot(self.store, t_now)
            except Exception as e:  # noqa: BLE001
                self.store.log_error("dashboard:roteador", e)
                self.router = None
            self.router_sig = rsig
            changed = True
        if changed:
            with self.cond:
                self.version += 1
                self.cond.notify_all()

    def sessions(self):
        """session -> key of its flow (the page opens with ?sid=<session> and shows only that flow).

        A session that switched ID_Task has one flow per task: the current task recorded in
        .stats/sessions/<sid>.json wins; without that record, its flow with the most recent activity.
        """
        out, by_sid = {}, {}
        for key, s in self.snap.items():
            if s.get("sid"):
                by_sid.setdefault(s["sid"], []).append(((s.get("live") or {}).get("since_ts") or 0, s.get("generated_ts") or 0, key))
        for sid, cands in by_sid.items():
            out[sid] = max(cands)[2]
        for sp in glob.glob(os.path.join(glob.escape(self.store.sessions), "*.json")):
            if sp.endswith(".statistics.json"):
                continue  # consolidations, not session states
            st = stats.read_json(sp) or {}
            sid = st.get("sid")
            if not sid or not st.get("project_dir"):
                continue
            if stats.active_lanes(st):
                want = f"orquestracao/{st['ex']}"  # multi-system: ?sid= opens the general dashboard, with one card per system
            elif st.get("tk") and st.get("n"):
                want = f"{st['tk']}#v{st['n']}"  # the execution in force in this session
            else:
                want = f"{st['tk']}#{sid}" if st.get("tk") else f"sessao/{sid}"
            if want in self.snap:
                out[sid] = want
        return out

    def state(self):
        tasks = sorted(self.snap.values(), key=lambda s: s.get("live", {}).get("since_ts") or s.get("generated_ts") or 0, reverse=True)
        return {"version": self.version, "generated": stats.iso(time.time()), "base": self.store.base,
                "sessions": self.sessions(), "tasks": tasks[:MAX_TASKS], "router": getattr(self, "router", None)}


def make_handler(monitor, port):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "jarvis-stats"

        def log_message(self, *_):
            pass

        def _send(self, code, body, ctype):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802 - name required by BaseHTTPRequestHandler
            if self.headers.get("Host") not in allowed_hosts:
                return self._send(403, "host not allowed", "text/plain; charset=utf-8")
            path = self.path.split("?", 1)[0]
            if path == "/":
                try:
                    with open(HTML_FILE, encoding="utf-8") as f:
                        html = f.read()
                except OSError:
                    html = "<p>stats_dashboard.html not found.</p>"
                html = html.replace(LANG_META, LANG_META.replace('content=""', f'content="{page_language()}"'), 1)
                return self._send(200, html, "text/html; charset=utf-8")
            if path == "/api/state":
                return self._send(200, json.dumps(monitor.state(), ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/events":
                return self._sse()
            if path == "/api/geral":  # general summary of ONE company (generated by `stats.py summary`; "Filter" rebuilds it)
                q = parse_qs(urlparse(self.path).query)
                company = (q.get("empresa") or [""])[0]
                if not stats.COMPANY_ID_RE.match(company):
                    return self._send(400, json.dumps({"erro": "provide ?empresa=<id>"}), "application/json; charset=utf-8")
                try:
                    snap = None if (q.get("atualizar") or [""])[0] == "1" else stats.read_stats(stats.summary_path(monitor.store, company))
                    snap = snap or stats.build_summary(monitor.store, company)
                except Exception as e:  # noqa: BLE001 - unknown company or invalid configuration
                    return self._send(404, json.dumps({"erro": f"company '{company}': {e}"}, ensure_ascii=False), "application/json; charset=utf-8")
                return self._send(200, json.dumps(snap, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/geral-arquivo":  # statistics.md / statistics_vN.md of a feature of the general summary
                q = parse_qs(urlparse(self.path).query)
                company, key, name = ((q.get(k) or [""])[0] for k in ("empresa", "task", "nome"))
                snap = stats.read_json(stats.summary_path(monitor.store, company)) if stats.COMPANY_ID_RE.match(company) else None
                task = next((t for t in (snap or {}).get("tasks") or [] if t.get("key") == key), None)
                if not task or not re.match(r"^statistics(_v\d+)?\.(md|json)$", name or ""):
                    return self._send(404, "file not found", "text/plain; charset=utf-8")
                full = os.path.join(os.path.dirname(task["file"]), name)
                try:
                    with open(full, "rb") as f:
                        data = f.read()
                except OSError:
                    return self._send(404, "file not found", "text/plain; charset=utf-8")
                ctype = "application/json; charset=utf-8" if name.endswith(".json") else "text/plain; charset=utf-8"
                return self._send(200, data, ctype)
            if path == "/artifact":
                q = parse_qs(urlparse(self.path).query)
                key, rel = (q.get("key") or [""])[0], (q.get("file") or [""])[0]
                snap = monitor.snap.get(key) or {}
                if (q.get("root") or [""])[0] == "docs":  # jarvis-docs: only the documentation directory of the run
                    full = resolve_artifact(snap.get("docs_dir"), rel, DOCS_ARTIFACT_EXT)
                else:
                    full = resolve_artifact(snap.get("project_dir"), rel)
                if not full:
                    return self._send(404, "artifact not found", "text/plain; charset=utf-8")
                try:
                    with open(full, "rb") as f:
                        data = f.read()
                except OSError:
                    return self._send(404, "artifact not found", "text/plain; charset=utf-8")
                ctype = ARTIFACT_TYPES.get(os.path.splitext(full)[1].lower(), "text/plain; charset=utf-8")
                return self._send(200, data, ctype)
            return self._send(404, "not found", "text/plain; charset=utf-8")

        def _sse(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            seen = -1
            try:
                while True:
                    with monitor.cond:
                        if monitor.version == seen:
                            monitor.cond.wait(timeout=15)
                        version = monitor.version
                    if version != seen:
                        seen = version
                        payload = json.dumps(monitor.state(), ensure_ascii=False)
                        self.wfile.write(f"event: state\ndata: {payload}\n\n".encode("utf-8"))
                    else:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return

    return Handler


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # a browser that closes the tab in the middle of a response is not a dashboard error
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def bind_server(handler_factory, port, tries=20):
    for p in range(port, port + tries):
        try:
            return QuietServer(("127.0.0.1", p), handler_factory(p)), p
        except OSError:
            continue
    return None, None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="stats_dashboard.py", description="Local dashboard of the jarvis-dev statistics.")
    ap.add_argument("--base", default=None, help=f"Base directory of the artifacts (default: ${jarvis_paths.ENV_BASE})")
    ap.add_argument("--port", type=int, default=int(os.environ.get("JARVIS_STATS_PORT", "8765")), help="First port (default: 8765; tries the next 19)")
    ap.add_argument("--idle-minutes", type=float, default=30.0, help="Shuts down after N minutes without change (default: 30)")
    ap.add_argument("--push-once", action="store_true", help="Sends the current snapshots to the central dashboard (dashboard.url) and exits")
    ap.add_argument("--task", default=None, help="With --push-once: only the flows of this ID_Task")
    args = ap.parse_args(argv)

    store = stats.Store.from_env(args.base)
    if store is None:
        print(f"stats_dashboard: {jarvis_paths.SETUP_HINT}", file=sys.stderr)
        return 2
    central = dashboard_client.load_settings()
    if args.push_once:
        return push_once(store, central, args.task)
    starting = os.path.join(store.dir, "dashboard.starting")
    if stats.dashboard_url(store):
        _remove(starting)
        return 0

    # Central dashboard configured: this process keeps consolidating and also sends each change there (own thread,
    # short timeout, errors ignored). Without the configuration nothing is created and nothing leaves the machine.
    forwarder = dashboard_client.Forwarder(central).start() if dashboard_client.enabled(central) else None
    monitor = Monitor(store, forward=forwarder.offer if forwarder else None)
    httpd, port = bind_server(lambda p: make_handler(monitor, p), args.port)
    if not httpd:
        print(f"stats_dashboard: no free port between {args.port} and {args.port + 19}", file=sys.stderr)
        _remove(starting)
        return 1
    url = f"http://127.0.0.1:{port}/"
    stats.write_json(store.dashboard, {"pid": os.getpid(), "port": port, "url": url, "started": stats.iso(time.time())})
    _remove(starting)
    print(f"{stats.iso(time.time())} dashboard at {url}", flush=True)

    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                monitor.scan()
            except Exception as e:  # noqa: BLE001
                store.log_error("dashboard:scan", e)
            if time.time() - monitor.last_change > args.idle_minutes * 60:
                print(f"{stats.iso(time.time())} idle for {args.idle_minutes:g} min - shutting down", flush=True)
                stop.set()
                httpd.shutdown()
                return
            stop.wait(SCAN_EVERY)

    threading.Thread(target=loop, daemon=True).start()
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        info = stats.read_json(store.dashboard) or {}
        if info.get("pid") == os.getpid():
            _remove(store.dashboard)
    return 0


def push_once(store, central, task=None, send=dashboard_client.post):
    """Consolidates once and sends the flows (of one ID_Task, with `task`) to the central dashboard. For a runner that
    ends before the periodic sending has a chance. Returns 0 always: the dashboard is never a reason to fail."""
    if not dashboard_client.enabled(central):
        print("result=NOT_CONFIGURED")
        return 0
    forwarder = dashboard_client.Forwarder(central, send=send)
    wanted = str(task or "").upper()

    def offer(snapshot):
        if not wanted or wanted in str(snapshot.get("key") or "").upper():
            forwarder.offer(snapshot)
    Monitor(store, forward=offer).scan()
    total = len(forwarder.pending)
    print(f"result=PUSHED sent={forwarder.flush(force=True)} of={total}")
    return 0


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


if __name__ == "__main__":
    raise SystemExit(main())
