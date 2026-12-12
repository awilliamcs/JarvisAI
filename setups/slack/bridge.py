#!/usr/bin/env python3
"""
bridge.py - Slack bridge of jarvis-sdlc: the planning of a card is conducted in a Slack thread, by people.

It is a small web service (Python standard library only) that receives the Slack Events API and turns what people
write TO THE BOT in a thread into requests for the jarvis-sdlc workflow (a `repository_dispatch` on GitHub). It runs
no LLM, reads no code and holds no Jira credential: it only authenticates who spoke and forwards.

    @jarvis plan ABC-123          opens the planning of the card; the thread of that message becomes the card's thread
    @jarvis <text>                (in the card's thread) the answer to the question the planning asked
    @jarvis ok                    (in the card's thread) the approval - only from a person listed in `approvers`
    @jarvis help

Only messages that mention the bot count; people can talk among themselves in the thread without starting anything.
The answer of the flow (questions, "waiting for approval", start and end of each execution) is posted in the same
thread by the workflow itself (slack_notify.py), not by this service.

Who may do what:
  - every request must carry Slack's signature (X-Slack-Signature, signing secret) and be recent (5 minutes);
  - only the configured channel is heard;
  - an approval is accepted only from a Slack user id listed in `approvers`; the name sent to the flow is the one
    written there, and it must also be in `sdlc.approvers` of the Jarvis configuration (the flow checks it again);
  - the OK is forwarded with the permalink of its message: that is the reference written in the checkpoints.

One bridge serves ONE company (its channel, its repository, its tokens). Another company = another process with its
own configuration and secrets - credentials are never shared.

Configuration file (no secret in it; see config.example.json):
  company, repository ("owner/name" where the workflow is installed), channel (id), approvers {"<slack user id>": "<name>"},
  event_type (default "jarvis-sdlc"), language ("en" | "pt-BR"), api_url (GitHub Enterprise: https://host/api/v3)

Secrets, from the environment:
  SLACK_SIGNING_SECRET     verifies that a request came from Slack
  SLACK_BOT_TOKEN          xoxb-... to answer in the thread and to get the permalink of the OK (chat:write)
  GITHUB_DISPATCH_TOKEN    token allowed to create a repository_dispatch on the repository

Usage:
  python3 bridge.py --config bridge.json [--host 127.0.0.1] [--port 8790] [--state bridge-state.json]
  python3 bridge.py --config bridge.json --check          # validates configuration and secrets, sends nothing

Exit codes: 0 stopped / check ok, 2 invalid configuration, 1 could not bind.
"""

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,31}-[0-9]{1,9}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_.-]{1,100}$")
USER_RE = re.compile(r"^[UW][A-Z0-9]{2,20}$")
MENTION_RE = re.compile(r"<@[UW][A-Z0-9]+(?:\|[^>]*)?>")
PLAN_WORDS = ("plan", "planejar", "planeje", "planning")
OK_WORDS = ("ok", "approve", "approved", "aprovo", "aprovado", "aprovar", "aprovada")
HELP_WORDS = ("help", "ajuda", "?")
MAX_AGE = 300
MAX_TEXT = 4000
MAX_BODY = 1024 * 1024
TIMEOUT = 10
SECRETS = ("SLACK_SIGNING_SECRET", "SLACK_BOT_TOKEN", "GITHUB_DISPATCH_TOKEN")

TEXTS = {
    "en": {
        "help": "Mention me with: `plan <CARD-KEY>` to open the planning of a card; in the card's thread, write the answer "
                "to a question, or `ok` to approve (approvers only).",
        "planned": "Planning of *{key}* requested. I will post the questions and the result in this thread.",
        "answered": "Answer sent to the planning of *{key}*.",
        "approved": "Approval of *{key}* by {name} recorded. Development requested.",
        "not_approver": "Only an approver can give the OK for *{key}*: {names}.",
        "no_card": "This thread has no card yet. Start with `plan <CARD-KEY>`.",
        "bad_key": "`{key}` is not a card key (expected something like ABC-123).",
        "failed": "I could not forward the request for *{key}* ({error}). Nothing was started.",
    },
    "pt": {
        "help": "Me mencione com: `plan <CHAVE-DO-CARD>` para abrir o planejamento de um card; na thread do card, escreva a "
                "resposta de uma pergunta, ou `ok` para aprovar (somente aprovadores).",
        "planned": "Planejamento do *{key}* solicitado. As perguntas e o resultado serão publicados nesta thread.",
        "answered": "Resposta enviada ao planejamento do *{key}*.",
        "approved": "Aprovação do *{key}* por {name} registrada. Desenvolvimento solicitado.",
        "not_approver": "Somente um aprovador pode dar o OK do *{key}*: {names}.",
        "no_card": "Esta thread ainda não tem card. Comece com `plan <CHAVE-DO-CARD>`.",
        "bad_key": "`{key}` não é uma chave de card (esperado algo como ABC-123).",
        "failed": "Não consegui encaminhar o pedido do *{key}* ({error}). Nada foi iniciado.",
    },
}


class BridgeError(Exception):
    pass


def load_config(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise BridgeError(f"cannot read {path}: {e}")
    return check_config(cfg)


def check_config(cfg):
    if not isinstance(cfg, dict):
        raise BridgeError("the configuration must be a JSON object")
    problems = []
    if not ID_RE.match(str(cfg.get("company") or "")):
        problems.append("company: the id of the company in the Jarvis configuration")
    if not REPO_RE.match(str(cfg.get("repository") or "")):
        problems.append('repository: "owner/name" of the repository where the workflow is installed')
    if not re.match(r"^[CG][A-Z0-9]{2,20}$", str(cfg.get("channel") or "")):
        problems.append("channel: the id of the Slack channel (starts with C or G)")
    approvers = cfg.get("approvers")
    if not isinstance(approvers, dict) or not approvers or not all(
            USER_RE.match(str(k)) and str(v or "").strip() for k, v in approvers.items()):
        problems.append('approvers: {"<slack user id>": "<name as in sdlc.approvers>"}, at least one')
    if any(k.upper().endswith(("TOKEN", "SECRET")) and cfg.get(k) for k in cfg):
        problems.append("secrets do not go in this file: use the environment variables")
    if problems:
        raise BridgeError("invalid configuration - " + "; ".join(problems))
    return {"company": cfg["company"], "repository": cfg["repository"], "channel": cfg["channel"],
            "approvers": {str(k): str(v).strip() for k, v in approvers.items()},
            "event_type": str(cfg.get("event_type") or "jarvis-sdlc"),
            "language": "pt" if str(cfg.get("language") or "en").lower().startswith("pt") else "en",
            "api_url": str(cfg.get("api_url") or "https://api.github.com").rstrip("/")}


def verify_signature(secret, timestamp, body, signature, now=None):
    """Slack's request signing: v0=HMAC-SHA256(secret, "v0:<timestamp>:<body>"), not older than five minutes."""
    try:
        age = abs((time.time() if now is None else now) - int(timestamp))
    except (TypeError, ValueError):
        return False
    if not secret or age > MAX_AGE or not signature:
        return False
    expected = "v0=" + hmac.new(secret.encode("utf-8"), b"v0:" + str(timestamp).encode("ascii") + b":" + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, str(signature))


def clean_text(text):
    """What the person wrote to the bot: without the mention, with Slack's escapes undone."""
    text = MENTION_RE.sub(" ", str(text or ""))
    text = text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return " ".join(text.split())[:MAX_TEXT] if "\n" not in text else "\n".join(
        " ".join(line.split()) for line in text.strip().splitlines())[:MAX_TEXT]


def parse(text):
    """(action, key, text): action is plan | approve | answer | help. key is None when the message does not name one."""
    text = clean_text(text)
    words = text.split()
    if not words or words[0].lower() in HELP_WORDS:
        return "help", None, ""
    first = words[0].lower().rstrip(":,.!")
    if first in PLAN_WORDS:
        return "plan", (words[1].upper().rstrip(".,") if len(words) > 1 else ""), ""
    if first in OK_WORDS and len(words) <= 2:
        key = words[1].upper().rstrip(".,") if len(words) == 2 else None
        if key is None or KEY_RE.match(key):
            return "approve", key, ""
    return "answer", None, text


class Threads:
    """thread -> card, kept in a small file so that a restart does not forget the open plannings."""

    def __init__(self, path=None, limit=2000):
        self.path, self.limit, self.lock = path, limit, threading.Lock()
        self.data = {}
        if path and os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                self.data = data if isinstance(data, dict) else {}
            except (OSError, json.JSONDecodeError):
                self.data = {}

    def get(self, channel, ts):
        return self.data.get(f"{channel}/{ts}")

    def put(self, channel, ts, key):
        with self.lock:
            self.data[f"{channel}/{ts}"] = key
            while len(self.data) > self.limit:
                self.data.pop(next(iter(self.data)))
            if self.path:
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                    json.dump(self.data, f)
                os.replace(tmp, self.path)


class Bridge:
    def __init__(self, cfg, env=None, opener=None, clock=time.time, threads=None):
        env = os.environ if env is None else env
        self.cfg, self.opener, self.clock = cfg, opener or urllib.request.urlopen, clock
        self.secret = str(env.get("SLACK_SIGNING_SECRET") or "").strip()
        self.slack_token = str(env.get("SLACK_BOT_TOKEN") or "").strip()
        self.github_token = str(env.get("GITHUB_DISPATCH_TOKEN") or "").strip()
        self.threads = threads or Threads()
        self.seen, self.seen_lock = [], threading.Lock()

    def missing(self):
        return [n for n, v in zip(SECRETS, (self.secret, self.slack_token, self.github_token)) if not v]

    def text(self, message, **values):
        return TEXTS[self.cfg["language"]][message].format(**values)

    # -- outside ------------------------------------------------------------- #

    def _request(self, url, payload, token, scheme="Bearer"):
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST")
        req.add_header("Content-Type", "application/json; charset=utf-8")
        req.add_header("Authorization", f"{scheme} {token}")
        req.add_header("User-Agent", "jarvis-sdlc-bridge")
        with self.opener(req, timeout=TIMEOUT) as resp:
            return resp.read().decode("utf-8", "replace")

    def say(self, channel, thread_ts, text):
        """Answers in the thread; a refused message never breaks the handling of the event."""
        try:
            self._request("https://slack.com/api/chat.postMessage",
                          {"channel": channel, "thread_ts": thread_ts, "text": text, "unfurl_links": False}, self.slack_token)
            return True
        except Exception:  # noqa: BLE001
            return False

    def permalink(self, channel, ts):
        """Address of the OK message; without it, a stable reference with channel and timestamp."""
        fallback = f"slack:{channel}/{ts}"
        try:
            req = urllib.request.Request(f"https://slack.com/api/chat.getPermalink?channel={channel}&message_ts={ts}")
            req.add_header("Authorization", f"Bearer {self.slack_token}")
            with self.opener(req, timeout=TIMEOUT) as resp:
                answer = json.loads(resp.read().decode("utf-8", "replace"))
            link = str(answer.get("permalink") or "") if answer.get("ok") else ""
            return link if link.startswith("https://") else fallback
        except Exception:  # noqa: BLE001
            return fallback

    def dispatch(self, payload):
        """Asks the workflow to run. Raises BridgeError when GitHub refuses."""
        url = f"{self.cfg['api_url']}/repos/{self.cfg['repository']}/dispatches"
        body = {"event_type": self.cfg["event_type"], "client_payload": {k: v for k, v in payload.items() if v}}
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST")
            req.add_header("Accept", "application/vnd.github+json")
            req.add_header("Authorization", f"Bearer {self.github_token}")
            req.add_header("X-GitHub-Api-Version", "2022-11-28")
            req.add_header("User-Agent", "jarvis-sdlc-bridge")
            with self.opener(req, timeout=TIMEOUT):
                return True
        except urllib.error.HTTPError as e:
            raise BridgeError(f"GitHub answered {e.code}")
        except (urllib.error.URLError, OSError) as e:
            raise BridgeError(f"GitHub unreachable: {type(e).__name__}")

    # -- one event ----------------------------------------------------------- #

    def process(self, event):
        """Handles one `app_mention`. Returns what it did (for the log and the tests)."""
        if not isinstance(event, dict) or event.get("type") != "app_mention" or event.get("bot_id") or event.get("subtype"):
            return "ignored"
        channel, user, ts = str(event.get("channel") or ""), str(event.get("user") or ""), str(event.get("ts") or "")
        if channel != self.cfg["channel"] or not USER_RE.match(user) or not re.match(r"^[0-9]+\.[0-9]+$", ts):
            return "ignored"
        thread_ts = str(event.get("thread_ts") or ts)
        action, key, text = parse(event.get("text"))
        if action == "help":
            self.say(channel, thread_ts, self.text("help"))
            return "help"
        if action == "plan":
            if not KEY_RE.match(key or ""):
                self.say(channel, thread_ts, self.text("bad_key", key=(key or "?")[:40]))
                return "bad_key"
        else:
            key = key or self.threads.get(channel, thread_ts)
            if not key:
                self.say(channel, thread_ts, self.text("no_card"))
                return "no_card"
        name = self.cfg["approvers"].get(user)
        payload = {"key": key, "thread_channel": channel, "thread_ts": thread_ts}
        if action == "plan":
            payload.update(command="plan")
            done = "planned"
        elif action == "approve":
            if not name:
                self.say(channel, thread_ts, self.text("not_approver", key=key, names=", ".join(sorted(set(self.cfg["approvers"].values())))))
                return "not_approver"
            payload.update(command="approve", approver=name, reference=self.permalink(channel, ts))
            done = "approved"
        else:
            payload.update(command="answer", text=text, by=name or f"slack:{user}")
            done = "answered"
        try:
            self.dispatch(payload)
        except BridgeError as e:
            self.say(channel, thread_ts, self.text("failed", key=key, error=str(e)))
            return "failed"
        self.threads.put(channel, thread_ts, key)
        self.say(channel, thread_ts, self.text(done, key=key, name=name or ""))
        return done

    # -- one HTTP request ---------------------------------------------------- #

    def _first_time(self, event_id):
        """Slack delivers again when the answer is slow: each event is handled once."""
        with self.seen_lock:
            if event_id in self.seen:
                return False
            self.seen.append(event_id)
            del self.seen[:-500]
            return True

    def handle(self, headers, body, background=None):
        """(status, answer body, content type) of one POST to /slack/events. The event itself is handled by
        `background(fn)` (a thread in the server), after the answer: Slack waits only three seconds."""
        if not verify_signature(self.secret, headers.get("X-Slack-Request-Timestamp"), body, headers.get("X-Slack-Signature"), self.clock()):
            return 401, "invalid signature", "text/plain; charset=utf-8"
        try:
            data = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return 400, "not json", "text/plain; charset=utf-8"
        if not isinstance(data, dict):
            return 400, "not an object", "text/plain; charset=utf-8"
        if data.get("type") == "url_verification":
            return 200, json.dumps({"challenge": str(data.get("challenge") or "")}), "application/json"
        if data.get("type") == "event_callback" and self._first_time(str(data.get("event_id") or "")):
            event = data.get("event")
            (background or (lambda fn: fn()))(lambda: self.process(event))
        return 200, "", "text/plain; charset=utf-8"


def make_handler(bridge):
    class Handler(BaseHTTPRequestHandler):
        server_version = "jarvis-sdlc-bridge"

        def log_message(self, *_):
            pass

        def _send(self, code, body, ctype="text/plain; charset=utf-8"):
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            return self._send(200, "ok") if self.path == "/healthz" else self._send(404, "not found")

        def do_POST(self):  # noqa: N802
            if self.path.split("?", 1)[0] != "/slack/events":
                return self._send(404, "not found")
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY:
                return self._send(413, "body too large or empty")
            body = self.rfile.read(length)

            def background(fn):
                def safe():
                    try:
                        print(f"bridge: {fn()}", flush=True)
                    except Exception as e:  # noqa: BLE001 - one bad event does not bring the bridge down
                        print(f"bridge: error {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                threading.Thread(target=safe, daemon=True).start()
            return self._send(*bridge.handle(self.headers, body, background))

    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bridge.py", description="Slack bridge of jarvis-sdlc.")
    ap.add_argument("--config", required=True)
    ap.add_argument("--host", default=os.environ.get("BRIDGE_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("BRIDGE_PORT", "8790")))
    ap.add_argument("--state", default=None, help="file that keeps thread -> card (default: next to the configuration)")
    ap.add_argument("--check", action="store_true", help="validates configuration and secrets and exits")
    args = ap.parse_args(argv)
    try:
        cfg = load_config(args.config)
    except BridgeError as e:
        print(f"bridge: {e}", file=sys.stderr)
        return 2
    state = args.state or os.path.join(os.path.dirname(os.path.abspath(args.config)), "bridge-state.json")
    bridge = Bridge(cfg, threads=Threads(state))
    if bridge.missing():
        print(f"bridge: missing in the environment: {', '.join(bridge.missing())}", file=sys.stderr)
        return 2
    if args.check:
        print(f"result=OK company={cfg['company']} repository={cfg['repository']} channel={cfg['channel']} approvers={len(cfg['approvers'])}")
        return 0
    try:
        httpd = ThreadingHTTPServer((args.host, args.port), make_handler(bridge))
    except OSError as e:
        print(f"bridge: cannot listen on {args.host}:{args.port}: {e}", file=sys.stderr)
        return 1
    httpd.daemon_threads = True
    print(f"bridge: listening on http://{args.host}:{args.port}/slack/events (company {cfg['company']})", flush=True)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
