#!/usr/bin/env python3
"""
sdlc_dashboard.py - central dashboard of Jarvis IA: one address for the cards of jarvis-sdlc and the flows of every run.

The local dashboard (stats_dashboard.py) reads the files of one machine and listens only on 127.0.0.1. This one is the
opposite: it reads nothing from the machines. The runs SEND their snapshots (dashboard_client.py) and it only stores
and shows them - so a runner that lives for ten minutes still leaves its card on the screen.

  POST /api/ingest          a snapshot (`Authorization: Bearer <token>`): kind "sdlc" (a card) or "stats" (a flow)
  GET  /                    the cards: status, stage, question waiting for an answer, approval, stages, last events
  GET  /flow                the flow page of the local dashboard (same screen), fed by the "stats" snapshots;
                            ?sid=, ?flow= and ?task= choose the flow, as in the local one
  GET  /api/cards, /api/card?company=&key=, /api/state, /events (SSE)
  GET  /healthz             no token: only says the server is up

Access. The token is mandatory: without JARVIS_DASHBOARD_TOKEN (or --token-file) the server does not start.
  - sending needs the token;
  - reading needs the token or, when set, the read token (JARVIS_DASHBOARD_READ_TOKEN / --read-token-file) - the one
    handed to people. The browser signs in once on the page and keeps a cookie that is a digest, not the token.
It speaks plain HTTP: outside one machine put it behind a reverse proxy with TLS (setups/dashboard/README.md).
Guessing. A wrong token costs time, and an address that presents MAX_FAILURES wrong tokens within LOCK_SECONDS is
refused (429) until that time passes, whatever it presents. The lock counts only an address that can be trusted to be
one visitor: the address of the connection when it is a public one, or, with --trust-proxy, the last one of
X-Forwarded-For, the one the proxy in front wrote (turn it on only behind a proxy). The machine itself and the
addresses of a private network are never locked without --trust-proxy: behind a proxy, a tunnel or the network of a
container every visitor arrives from one of them, and locking it would lock everybody.

Storage: JSON files under --data (<data>/<company>/sdlc/<KEY>.json, <data>/<company>/stats/<digest>.json). Flows
not updated for --keep-days are removed; cards are kept.

Usage:
  JARVIS_DASHBOARD_TOKEN=... python3 <jarvis-root>/scripts/sdlc_dashboard.py --data DIR [--host 127.0.0.1] [--port 8780] [--trust-proxy]

Exit codes: 0 stopped, 2 no token / invalid arguments, 1 could not bind.
"""

import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
CARDS_PAGE = os.path.join(HERE, "sdlc_dashboard.html")
FLOW_PAGE = os.path.join(HERE, "stats_dashboard.html")
LANG_META = '<meta name="jarvis-language" content="">'
ENV_TOKEN = "JARVIS_DASHBOARD_TOKEN"
ENV_READ_TOKEN = "JARVIS_DASHBOARD_READ_TOKEN"
MIN_TOKEN = 16
MAX_FAILURES = 10    # wrong tokens from one address ...
LOCK_SECONDS = 900   # ... within this time lock the address for as long
MAX_BODY = 8 * 1024 * 1024
MAX_TASKS = 30
COOKIE = "jarvis_dashboard"
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,31}-[0-9]{1,9}$")
JSON = "application/json; charset=utf-8"
LOGIN_PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Jarvis IA</title><style>body{font:16px system-ui,sans-serif;display:grid;place-items:center;min-height:90vh;margin:0;
background:#f6f7f9;color:#1c2330}form{background:#fff;padding:28px;border-radius:12px;box-shadow:0 2px 12px #0002;min-width:300px}
input{width:100%;box-sizing:border-box;padding:10px;margin:10px 0;border:1px solid #c5cbd6;border-radius:8px;font:inherit}
button{padding:10px 16px;border:0;border-radius:8px;background:#2f5fd0;color:#fff;font:inherit;cursor:pointer}
p{margin:0 0 6px;color:#566}@media(prefers-color-scheme:dark){body{background:#14171c;color:#e6e9ef}form{background:#1d2129}
input{background:#14171c;color:inherit;border-color:#3a4150}p{color:#9aa}}</style></head><body>
<form method="post" action="/login"><h2>Jarvis IA &middot; Dashboard</h2><p>__MESSAGE__</p>
<label for="t">Access token</label><input id="t" name="token" type="password" autocomplete="current-password" autofocus required>
<input type="hidden" name="next" value="__NEXT__"><button type="submit">Open</button></form></body></html>"""


def _digest(token):
    return hashlib.sha256(("jarvis-dashboard:" + token).encode("utf-8")).hexdigest()


def _same(a, b):
    return hmac.compare_digest(str(a).encode("utf-8"), str(b).encode("utf-8"))


class Throttle:
    """Counts the wrong tokens of each address. `locked(who)` is the time left, in seconds, for an address that reached
    the limit; who = None (an address that is never locked) always passes."""

    def __init__(self, limit=MAX_FAILURES, seconds=LOCK_SECONDS, clock=time.time):
        self.limit, self.seconds, self.clock = limit, seconds, clock
        self.failures, self.lock = {}, threading.Lock()

    def locked(self, who):
        if who is None:
            return 0
        with self.lock:
            count, last = self.failures.get(who, (0, 0))
            left = self.seconds - (self.clock() - last)
            if left <= 0:
                self.failures.pop(who, None)
                return 0
            return max(1, int(left)) if count >= self.limit else 0

    def failed(self, who):
        if who is None:
            return
        with self.lock:
            now = self.clock()
            if len(self.failures) > 10000:   # an address per entry: forget the ones whose time has passed
                self.failures = {k: v for k, v in self.failures.items() if now - v[1] < self.seconds}
            count, last = self.failures.get(who, (0, 0))
            self.failures[who] = (count + 1 if now - last < self.seconds else 1, now)

    def passed(self, who):
        """A right token: the wrong ones typed before it are forgotten."""
        if who is not None and who in self.failures:
            with self.lock:
                self.failures.pop(who, None)


def _ip(address):
    try:
        ip = ipaddress.ip_address(str(address or "").strip())
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def is_loopback(address):
    ip = _ip(address)
    return bool(ip and ip.is_loopback)


def is_shared(address):
    """True for an address that may stand for many visitors (the machine itself, a private network), or that cannot be
    read: it is never locked on its own."""
    ip = _ip(address)
    return ip is None or ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified


def safe_next(value):
    """Where to go after signing in: only a path of this server."""
    value = str(value or "/")
    return value if value.startswith("/") and not value.startswith("//") and "\\" not in value and "\n" not in value else "/"


class Store:
    """The snapshots: in memory for the pages, on disk so that a restart loses nothing."""

    def __init__(self, data_dir, keep_days=30, clock=time.time):
        self.dir, self.keep_days, self.clock = os.path.abspath(data_dir), keep_days, clock
        self.cards, self.flows = {}, {}     # (company, key) -> record
        self.version = 0
        self.cond = threading.Condition()
        self.lock = threading.Lock()
        self._load()

    # -- disk ---------------------------------------------------------------- #

    def _path(self, company, kind, name):
        return os.path.join(self.dir, company, kind, name + ".json")

    def _load(self):
        if not os.path.isdir(self.dir):
            return
        for company in sorted(os.listdir(self.dir)):
            if not ID_RE.match(company):
                continue
            for kind, target in (("sdlc", self.cards), ("stats", self.flows)):
                folder = os.path.join(self.dir, company, kind)
                if not os.path.isdir(folder):
                    continue
                for name in sorted(os.listdir(folder)):
                    if not name.endswith(".json"):
                        continue
                    try:
                        with open(os.path.join(folder, name), encoding="utf-8") as f:
                            record = json.load(f)
                        target[(company, str(record["key"]))] = record
                    except (OSError, ValueError, KeyError, TypeError):
                        continue  # a damaged file is one snapshot less, not a server that does not start

    def _write(self, path, record):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(record, f, ensure_ascii=False)
        os.replace(tmp, path)

    def _bump(self):
        with self.cond:
            self.version += 1
            self.cond.notify_all()

    # -- ingest -------------------------------------------------------------- #

    def ingest(self, body):
        """Stores one snapshot. Returns (http status, answer)."""
        if not isinstance(body, dict):
            return 400, {"error": "the body must be a JSON object"}
        kind, company = body.get("kind"), str(body.get("company") or "")
        if not ID_RE.match(company):
            return 400, {"error": "company is missing or is not a company id"}
        if kind == "sdlc":
            key, result = str(body.get("key") or "").upper(), body.get("result")
            if not KEY_RE.match(key) or not isinstance(result, dict):
                return 400, {"error": "an sdlc snapshot needs the card key and its result"}
            events = body.get("events") if isinstance(body.get("events"), list) else []
            record = {"key": key, "company": company, "project": body.get("project"), "result": result,
                      "events": events[-200:], "received": self.clock()}
            with self.lock:
                self.cards[(company, key)] = record
                self._write(self._path(company, "sdlc", key), record)
        elif kind == "stats":
            snapshot, key = body.get("snapshot"), str(body.get("key") or "")
            if not isinstance(snapshot, dict) or not key or len(key) > 300:
                return 400, {"error": "a stats snapshot needs the flow key and the snapshot"}
            snapshot = dict(snapshot, key=key, company=snapshot.get("company") or company)
            record = {"key": key, "company": company, "snapshot": snapshot, "received": self.clock()}
            with self.lock:
                self.flows[(company, key)] = record
                self._write(self._path(company, "stats", hashlib.sha1(key.encode("utf-8")).hexdigest()), record)
                self._prune()
        else:
            return 400, {"error": "kind must be sdlc or stats"}
        self._bump()
        return 200, {"ok": True}

    def _prune(self):
        cutoff = self.clock() - self.keep_days * 86400
        for ident in [i for i, r in self.flows.items() if r.get("received", 0) < cutoff]:
            self.flows.pop(ident, None)
            try:
                os.remove(self._path(ident[0], "stats", hashlib.sha1(ident[1].encode("utf-8")).hexdigest()))
            except OSError:
                pass

    # -- views --------------------------------------------------------------- #

    def card_list(self):
        out = []
        for record in self.cards.values():
            r = record["result"]
            question = r.get("question") if isinstance(r.get("question"), dict) else {}
            out.append({"company": record["company"], "key": record["key"], "project": record.get("project"),
                        "status": r.get("status"), "stage": r.get("stage"), "command": r.get("command"), "tool": r.get("tool"),
                        "stop": r.get("stop"), "question": question.get("text"), "started_at": r.get("started_at"),
                        "autonomous": len(r.get("autonomous_decisions") or []), "open_items": len(r.get("open_items") or []),
                        "updated_at": r.get("updated_at"), "received": record.get("received"),
                        "stages": [{"name": s.get("name"), "status": s.get("status")} for s in r.get("stages") or []
                                   if isinstance(s, dict)]})
        out.sort(key=lambda c: c.get("received") or 0, reverse=True)
        return {"version": self.version, "cards": out}

    def card(self, company, key):
        return self.cards.get((company, str(key).upper()))

    def state(self, sid=None, flow=None, task=None):
        """The /api/state of the flow page: the flows asked for (or the most recent ones)."""
        snaps = [r["snapshot"] for r in self.flows.values()]
        chosen = []
        if flow:
            chosen = [s for s in snaps if s.get("key") == flow]
        elif sid:
            chosen = [s for s in snaps if s.get("sid") == sid]
        elif task:
            chosen = [s for s in snaps if s.get("task_key") == task or str(s.get("key") or "").startswith(task + "#")
                      or f"{s.get('project')}/{s.get('task')}" == task]
        if not chosen:
            chosen = snaps
        chosen = sorted(chosen, key=lambda s: (s.get("live") or {}).get("since_ts") or s.get("generated_ts") or 0, reverse=True)
        sessions = {}
        for s in sorted(snaps, key=lambda s: s.get("generated_ts") or 0):
            if s.get("sid"):
                sessions[s["sid"]] = s.get("key")
        return {"version": self.version, "generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "base": "", "central": True,
                "sessions": sessions, "tasks": chosen[:MAX_TASKS], "router": None}


def make_handler(store, token, read_token=None, language="en", fail_delay=0.5, throttle=None, trust_proxy=False):
    read_digests = {_digest(t) for t in (token, read_token) if t}
    throttle = throttle or Throttle()

    class Handler(BaseHTTPRequestHandler):
        server_version = "jarvis-dashboard"

        def log_message(self, *_):
            pass

        def _send(self, code, body, ctype=JSON, headers=()):
            data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def _who(self):
            """The address the wrong tokens are counted for; None = never locked (not known to be one visitor)."""
            if trust_proxy:
                last = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
                if last:
                    return last[:64]
            address = self.client_address[0]
            return None if is_shared(address) else address

        def _presented(self):
            """True when the request brings something to be checked as a token (a guess, when it is wrong)."""
            return bool(self._bearer()) or self._cookie()

        def _locked(self):
            left = throttle.locked(self._who())
            if not left:
                return False
            self._send(429, {"error": "too many wrong tokens from this address: try again later"}, headers=[("Retry-After", str(left))])
            return True

        def _wrong(self):
            throttle.failed(self._who())
            time.sleep(fail_delay)  # a wrong token costs time: guessing is slow

        def _bearer(self):
            value = self.headers.get("Authorization") or ""
            return value[7:].strip() if value.lower().startswith("bearer ") else ""

        def _can_read(self):
            bearer = self._bearer()
            if bearer and any(_same(_digest(bearer), d) for d in read_digests):
                return True
            for part in (self.headers.get("Cookie") or "").split(";"):
                name, _, value = part.strip().partition("=")
                if name == COOKIE and any(_same(value, d) for d in read_digests):
                    return True
            return False

        def _cookie(self):
            return any(part.strip().startswith(COOKIE + "=") for part in (self.headers.get("Cookie") or "").split(";"))

        def _body(self):
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                return None
            if length <= 0 or length > MAX_BODY:
                return None
            return self.rfile.read(length)

        def _page(self, path):
            try:
                with open(path, encoding="utf-8") as f:
                    html = f.read()
            except OSError:
                return self._send(500, f"{os.path.basename(path)} not found", "text/plain; charset=utf-8")
            html = html.replace(LANG_META, LANG_META.replace('content=""', f'content="{language}"'), 1)
            return self._send(200, html, "text/html; charset=utf-8")

        def _login_page(self, target, message="Sign in with the access token of the dashboard.", code=200):
            html = LOGIN_PAGE.replace("__NEXT__", quote(safe_next(target), safe="/?=&%")).replace("__MESSAGE__", message)
            # a cookie that was not accepted (the token changed) is dropped, so that the page is not a wrong token again
            drop = [("Set-Cookie", f"{COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")] if self._cookie() else []
            return self._send(code, html, "text/html; charset=utf-8", headers=drop)

        def do_GET(self):  # noqa: N802
            url = urlparse(self.path)
            path, q = url.path, parse_qs(url.query)
            if path == "/healthz":
                return self._send(200, {"ok": True})
            if self._presented() and self._locked():
                return None
            if not self._can_read():
                if self._presented():
                    self._wrong()
                if path in ("/", "/flow", "/login"):
                    return self._login_page(self.path if path != "/login" else "/")
                return self._send(401, {"error": "token required"}, headers=[("WWW-Authenticate", "Bearer")])
            one = lambda name: (q.get(name) or [""])[0]  # noqa: E731
            if path in ("/", "/login"):
                return self._page(CARDS_PAGE)
            if path == "/flow":
                return self._page(FLOW_PAGE)
            if path == "/api/cards":
                return self._send(200, store.card_list())
            if path == "/api/card":
                record = store.card(one("company"), one("key"))
                return self._send(200, record) if record else self._send(404, {"error": "card not found"})
            if path == "/api/state":
                return self._send(200, store.state(one("sid"), one("flow"), one("task")))
            if path == "/events":
                return self._sse(one("sid"), one("flow"), one("task"))
            return self._send(404, {"error": "not found"})

        def do_POST(self):  # noqa: N802
            path = urlparse(self.path).path
            raw = self._body()
            if path in ("/login", "/api/ingest") and self._locked():
                return None
            if path == "/login":
                form = parse_qs((raw or b"").decode("utf-8", "replace"))
                given = (form.get("token") or [""])[0].strip()
                target = safe_next((form.get("next") or ["/"])[0])
                digest = _digest(given)
                if given and any(_same(digest, d) for d in read_digests):
                    throttle.passed(self._who())
                    secure = "; Secure" if (self.headers.get("X-Forwarded-Proto") or "").lower() == "https" else ""
                    cookie = f"{COOKIE}={digest}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000{secure}"
                    return self._send(303, "", "text/plain; charset=utf-8", headers=[("Location", target), ("Set-Cookie", cookie)])
                self._wrong()
                return self._login_page(target, "That token was not accepted.", 401)
            if path == "/api/ingest":
                if not (self._bearer() and _same(_digest(self._bearer()), _digest(token))):
                    self._wrong()
                    return self._send(401, {"error": "token required"}, headers=[("WWW-Authenticate", "Bearer")])
                throttle.passed(self._who())
                if raw is None:
                    return self._send(413, {"error": f"the body is empty or larger than {MAX_BODY} bytes"})
                try:
                    body = json.loads(raw.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    return self._send(400, {"error": "the body is not JSON"})
                code, answer = store.ingest(body)
                return self._send(code, answer)
            return self._send(404, {"error": "not found"})

        def _sse(self, sid, flow, task):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            seen = -1
            try:
                while True:
                    with store.cond:
                        if store.version == seen:
                            store.cond.wait(timeout=15)
                        version = store.version
                    if version != seen:
                        seen = version
                        payload = json.dumps(store.state(sid, flow, task), ensure_ascii=False)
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
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def read_token(env_name, file_path, env=None):
    env = os.environ if env is None else env
    if file_path:
        with open(file_path, encoding="utf-8-sig") as f:
            return f.read().strip()
    return str(env.get(env_name) or "").strip()


def exposure_warnings(host, trust_proxy, has_read_token):
    """What to say at the start of a dashboard that people outside the machine can reach."""
    exposed = trust_proxy or not is_loopback(host)
    out = []
    if exposed and not has_read_token:
        out.append(f"no read token ({ENV_READ_TOKEN}): people would sign in with the token that also sends - set a "
                   f"read token and give them that one")
    if not is_loopback(host) and not trust_proxy:
        out.append("listening outside the machine without --trust-proxy: the lock of wrong tokens is off for visitors "
                   "that arrive from a private network (a reverse proxy, a tunnel, the network of a container) - behind "
                   "a proxy, start with --trust-proxy")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sdlc_dashboard.py", description="Central dashboard of Jarvis IA.")
    ap.add_argument("--data", required=True, help="directory where the snapshots are kept")
    ap.add_argument("--host", default=os.environ.get("JARVIS_DASHBOARD_HOST", "127.0.0.1"),
                    help="address to listen on (default 127.0.0.1; 0.0.0.0 inside a container, behind a proxy with TLS)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("JARVIS_DASHBOARD_PORT", "8780")))
    ap.add_argument("--token-file", default=None, help=f"file with the token (default: ${ENV_TOKEN})")
    ap.add_argument("--read-token-file", default=None, help=f"file with the read-only token (default: ${ENV_READ_TOKEN}; optional)")
    ap.add_argument("--trust-proxy", action="store_true", default=os.environ.get("JARVIS_DASHBOARD_TRUST_PROXY", "").lower() in ("1", "true", "yes"),
                    help="behind a reverse proxy or a tunnel: wrong tokens are counted for the last address of X-Forwarded-For")
    ap.add_argument("--keep-days", type=float, default=30.0, help="flows not updated for N days are removed (default 30)")
    ap.add_argument("--language", default="en", choices=("en", "pt-BR"), help="default language of the pages")
    args = ap.parse_args(argv)
    try:
        token = read_token(ENV_TOKEN, args.token_file)
        reader = read_token(ENV_READ_TOKEN, args.read_token_file)
    except OSError as e:
        print(f"sdlc_dashboard: cannot read the token file: {e}", file=sys.stderr)
        return 2
    for name, value, needed in ((ENV_TOKEN, token, True), (ENV_READ_TOKEN, reader, False)):
        if (needed or value) and len(value) < MIN_TOKEN:
            print(f"sdlc_dashboard: {name} is missing or shorter than {MIN_TOKEN} characters: the central dashboard "
                  f"does not start without a token", file=sys.stderr)
            return 2
    for line in exposure_warnings(args.host, args.trust_proxy, bool(reader)):
        print(f"sdlc_dashboard: WARNING {line}", file=sys.stderr)
    store = Store(args.data, args.keep_days)
    try:
        httpd = QuietServer((args.host, args.port), make_handler(store, token, reader or None, args.language,
                                                                 trust_proxy=args.trust_proxy))
    except OSError as e:
        print(f"sdlc_dashboard: cannot listen on {args.host}:{args.port}: {e}", file=sys.stderr)
        return 1
    print(f"sdlc_dashboard: listening on http://{args.host}:{args.port}/ (data: {store.dir})", flush=True)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
