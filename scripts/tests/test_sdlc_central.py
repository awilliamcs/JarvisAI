"""jarvis-sdlc, painel central e ponte do Slack: cliente que envia os retratos (dashboard_client.py), servidor central
(sdlc_dashboard.py) com token obrigatório, envio pelo orquestrador e pelo painel local, e a ponte que transforma a
thread do Slack em pedidos para o workflow (setups/slack/bridge.py). Slack e GitHub são falsos; o servidor central é
real, numa porta livre de 127.0.0.1."""

import hashlib
import hmac
import importlib.util
import inspect
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import dashboard_client as dc  # noqa: E402
import sdlc_dashboard as sd  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
import slack_notify  # noqa: E402
import stats  # noqa: E402
import stats_dashboard  # noqa: E402
from test_sdlc import config  # noqa: E402


def load_bridge():
    spec = importlib.util.spec_from_file_location("jarvis_slack_bridge", os.path.join(ROOT, "setups", "slack", "bridge.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bridge = load_bridge()
TOKEN = "t" * 24
READER = "r" * 24
CONF = {"url": "http://dash.test", "token": TOKEN}


class Resp:
    def __init__(self, body=b"{}", status=200):
        self.body, self.status = body, status

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


# --------------------------------------------------------------------------- cliente

class ClientTest(unittest.TestCase):
    def test_sem_configuracao_nada_sai_da_maquina(self):
        conf = dc.settings({"dashboard": {"url": None, "token": None}}, env={})
        self.assertEqual(conf, {"url": "", "public_url": "", "token": ""})
        self.assertFalse(dc.enabled(conf))
        calls = []
        self.assertFalse(dc.post(conf, "sdlc", {}, opener=lambda *a, **k: calls.append(a)))
        self.assertEqual(calls, [])
        self.assertIsNone(dc.card_url(conf, "acme", "NN-1"))
        self.assertIsNone(dc.flow_url(conf, sid="s"))

    def test_url_sem_token_nao_envia(self):
        self.assertFalse(dc.enabled(dc.settings({"dashboard": {"url": "https://d.test/"}}, env={})))

    def test_ambiente_vale_mais_e_url_invalida_e_descartada(self):
        conf = dc.settings({"dashboard": {"url": "https://file.test/", "token": "a"}},
                           env={dc.ENV_URL: "https://env.test/", dc.ENV_TOKEN: "b"})
        self.assertEqual(conf, {"url": "https://env.test", "public_url": "https://env.test", "token": "b"})
        self.assertEqual(dc.settings({"dashboard": {"url": "file:///etc/passwd", "token": "x"}}, env={})["url"], "")
        self.assertEqual(dc.settings(None, env={})["url"], "")

    def test_envio_leva_token_e_tipo(self):
        seen = {}

        def opener(req, timeout):
            seen.update(url=req.full_url, auth=req.get_header("Authorization"), body=json.loads(req.data), timeout=timeout)
            return Resp()
        self.assertTrue(dc.post(CONF, "sdlc", dc.sdlc_payload("acme", "NN-1", {"status": "DONE"}, [{"event": "x"}] * 300, "Shop"), opener=opener))
        self.assertEqual(seen["url"], "http://dash.test/api/ingest")
        self.assertEqual(seen["auth"], "Bearer " + TOKEN)
        self.assertEqual(seen["body"]["kind"], "sdlc")
        self.assertEqual(len(seen["body"]["events"]), dc.EVENTS_TAIL)
        self.assertLessEqual(seen["timeout"], 5)

    def test_erro_de_rede_nunca_levanta(self):
        def broken(req, timeout):
            raise urllib.error.URLError("down")
        self.assertFalse(dc.post(CONF, "sdlc", {"company": "acme"}, opener=broken))
        self.assertFalse(dc.post(CONF, "sdlc", {"x": object()}, opener=lambda *a, **k: Resp()))  # não serializável

    def test_links(self):
        self.assertEqual(dc.card_url(CONF, "acme", "NN-1"), "http://dash.test/?company=acme&card=NN-1")
        self.assertEqual(dc.flow_url(CONF, sid="a b"), "http://dash.test/flow?sid=a+b")
        self.assertEqual(dc.flow_url(CONF), "http://dash.test/flow")

    def test_forwarder_guarda_so_o_mais_novo_e_respeita_o_intervalo(self):
        sent, clock = [], [1000.0]

        def send(conf, kind, payload):
            sent.append((kind, payload["key"], payload["snapshot"]["n"]))
            return True
        fw = dc.Forwarder(CONF, send=send, interval=5, clock=lambda: clock[0])
        fw.offer({"key": "P/NN-1#v1", "n": 1})
        fw.offer({"key": "P/NN-1#v1", "n": 2})
        fw.offer({"n": 9})  # sem chave: ignorado
        self.assertEqual(fw.flush(), 1)
        self.assertEqual(sent, [("stats", "P/NN-1#v1", 2)])
        fw.offer({"key": "P/NN-1#v1", "n": 3})
        self.assertEqual(fw.flush(), 0)          # dentro do intervalo
        clock[0] += 6
        self.assertEqual(fw.flush(), 1)
        fw.offer({"key": "P/NN-1#v1", "n": 4})
        self.assertEqual(fw.flush(force=True), 1)
        self.assertEqual(sent[-1][2], 4)

    def test_stats_payload_sem_empresa(self):
        self.assertEqual(dc.stats_payload({"key": "k"})["company"], "default")


# --------------------------------------------------------------------------- servidor central

class ServerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = sd.Store(self.tmp.name)
        self.httpd = sd.QuietServer(("127.0.0.1", 0), sd.make_handler(self.store, TOKEN, READER, "pt-BR", fail_delay=0))
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def call(self, path, data=None, token=None, headers=None, raw=False):
        req = urllib.request.Request(self.base + path, data=data if raw or data is None else json.dumps(data).encode("utf-8"),
                                     method="POST" if data is not None else "GET")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        opener = urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(req, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode("utf-8"), dict(e.headers)

    def card(self, key="NN-1", status="RUNNING", company="acme"):
        result = sr.new(key, company, "claude")
        result.update(status=status, stage="specify")
        sr.stage_entry(result, "constitution")["status"] = "done"
        return {"kind": "sdlc", "company": company, "key": key, "project": "Shop", "result": result,
                "events": [{"event": "stage_end", "stage": "constitution"}]}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ServerTest(ServerCase):
    def test_healthz_sem_token(self):
        self.assertEqual(self.call("/healthz")[0], 200)

    def test_envio_exige_o_token_de_envio(self):
        self.assertEqual(self.call("/api/ingest", self.card())[0], 401)
        self.assertEqual(self.call("/api/ingest", self.card(), token="x" * 24)[0], 401)
        self.assertEqual(self.call("/api/ingest", self.card(), token=READER)[0], 401)   # o de leitura não envia
        self.assertEqual(self.call("/api/ingest", self.card(), token=TOKEN)[0], 200)
        self.assertEqual(self.store.cards[("acme", "NN-1")]["result"]["stage"], "specify")

    def test_leitura_exige_token(self):
        self.call("/api/ingest", self.card(), token=TOKEN)
        code, _, headers = self.call("/api/cards")
        self.assertEqual(code, 401)
        self.assertIn("Bearer", headers.get("WWW-Authenticate", ""))
        for token in (TOKEN, READER):
            code, body, _ = self.call("/api/cards", token=token)
            self.assertEqual(code, 200)
            self.assertEqual([c["key"] for c in json.loads(body)["cards"]], ["NN-1"])
        self.assertEqual(self.call("/api/state")[0], 401)
        self.assertEqual(self.call("/events")[0], 401)

    def test_pagina_sem_sessao_mostra_o_login_e_nenhum_dado(self):
        self.call("/api/ingest", self.card(), token=TOKEN)
        code, body, _ = self.call("/?company=acme&card=NN-1")
        self.assertEqual(code, 200)
        self.assertIn('action="/login"', body)
        self.assertNotIn("NN-1&quot;", body)
        self.assertNotIn("api/cards", body)

    def test_login_cria_cookie_que_nao_e_o_token(self):
        code, _, headers = self.call("/login", b"token=" + READER.encode() + b"&next=%2Fflow%3Fsid%3Dabc", raw=True)
        self.assertEqual(code, 303)
        self.assertEqual(headers["Location"], "/flow?sid=abc")
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertNotIn(READER, cookie)
        pair = cookie.split(";")[0]
        code, body, _ = self.call("/", headers={"Cookie": pair})
        self.assertEqual(code, 200)
        self.assertIn('content="pt-BR"', body)
        self.assertIn("api/cards", body)
        self.assertEqual(self.call("/api/cards", headers={"Cookie": pair})[0], 200)
        self.assertEqual(self.call("/api/cards", headers={"Cookie": sd.COOKIE + "=" + "0" * 64})[0], 401)

    def test_login_errado_e_recusado_e_cookie_seguro_atras_de_https(self):
        code, body, headers = self.call("/login", b"token=errado&next=/", raw=True)
        self.assertEqual(code, 401)
        self.assertNotIn("Set-Cookie", headers)
        _, _, headers = self.call("/login", b"token=" + TOKEN.encode(), raw=True, headers={"X-Forwarded-Proto": "https"})
        self.assertIn("Secure", headers["Set-Cookie"])

    def test_destino_do_login_so_dentro_do_servidor(self):
        self.assertEqual(sd.safe_next("/flow?sid=1"), "/flow?sid=1")
        for bad in ("//evil.test", "https://evil.test", "/\\evil.test", "", None, "flow"):
            self.assertEqual(sd.safe_next(bad), "/")

    def test_retrato_invalido_e_recusado(self):
        for body in ({"kind": "sdlc", "company": "../x", "key": "NN-1", "result": {}},
                     {"kind": "sdlc", "company": "acme", "key": "../../etc", "result": {}},
                     {"kind": "sdlc", "company": "acme", "key": "NN-1", "result": "x"},
                     {"kind": "stats", "company": "acme", "key": "", "snapshot": {}},
                     {"kind": "outro", "company": "acme"}, [1, 2]):
            self.assertEqual(self.call("/api/ingest", body, token=TOKEN)[0], 400, body)
        self.assertEqual(self.call("/api/ingest", b"{nao json", token=TOKEN, raw=True)[0], 400)
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_detalhe_do_card(self):
        self.call("/api/ingest", self.card(status="NEEDS_INPUT"), token=TOKEN)
        code, body, _ = self.call("/api/card?company=acme&key=nn-1", token=READER)
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(data["result"]["status"], "NEEDS_INPUT")
        self.assertEqual(data["events"][0]["event"], "stage_end")
        self.assertEqual(self.call("/api/card?company=outra&key=NN-1", token=READER)[0], 404)

    def test_fluxo_escolhido_pela_consulta(self):
        for key, sid, ts in (("Shop/NN-1#v1", "s1", 10), ("Shop/NN-2#v1", "s2", 20), ("Shop/NN-1#v2", "s3", 30)):
            body = {"kind": "stats", "company": "acme", "key": key, "snapshot": {"key": key, "sid": sid, "generated_ts": ts, "project": "Shop",
                                                                                "task": key.split("/")[1].split("#")[0]}}
            self.assertEqual(self.call("/api/ingest", body, token=TOKEN)[0], 200)
        state = json.loads(self.call("/api/state", token=READER)[1])
        self.assertEqual([t["key"] for t in state["tasks"]], ["Shop/NN-1#v2", "Shop/NN-2#v1", "Shop/NN-1#v1"])
        self.assertEqual(state["sessions"]["s2"], "Shop/NN-2#v1")
        self.assertTrue(state["central"])
        one = lambda q: [t["key"] for t in json.loads(self.call("/api/state?" + q, token=READER)[1])["tasks"]]  # noqa: E731
        self.assertEqual(one("sid=s2"), ["Shop/NN-2#v1"])
        self.assertEqual(one("flow=Shop%2FNN-1%23v1"), ["Shop/NN-1#v1"])
        self.assertEqual(one("task=Shop%2FNN-1"), ["Shop/NN-1#v2", "Shop/NN-1#v1"])
        self.assertEqual(len(one("sid=desconhecida")), 3)   # sem correspondência: os mais recentes

    def test_pagina_do_fluxo_e_a_do_painel_local(self):
        cookie = self.call("/login", b"token=" + READER.encode(), raw=True)[2]["Set-Cookie"].split(";")[0]
        code, body, _ = self.call("/flow?sid=s1", headers={"Cookie": cookie})
        self.assertEqual(code, 200)
        self.assertIn('"/events" + location.search', body)
        self.assertIn('"/api/state" + location.search', body)

    def test_reinicio_nao_perde_nada_e_fluxo_antigo_e_removido(self):
        self.call("/api/ingest", self.card(), token=TOKEN)
        self.call("/api/ingest", {"kind": "stats", "company": "acme", "key": "Shop/NN-1#v1", "snapshot": {"sid": "s"}}, token=TOKEN)
        again = sd.Store(self.tmp.name)
        self.assertIn(("acme", "NN-1"), again.cards)
        self.assertIn(("acme", "Shop/NN-1#v1"), again.flows)
        later = sd.Store(self.tmp.name, keep_days=1, clock=lambda: time.time() + 3 * 86400)
        later.ingest({"kind": "stats", "company": "acme", "key": "Shop/NN-9#v1", "snapshot": {}})
        self.assertEqual(list(later.flows), [("acme", "Shop/NN-9#v1")])
        self.assertIn(("acme", "NN-1"), later.cards)       # cards ficam
        self.assertEqual(len(os.listdir(os.path.join(self.tmp.name, "acme", "stats"))), 1)

    def test_cliente_real_contra_o_servidor(self):
        conf = {"url": self.base, "token": TOKEN}
        result = dict(sr.new("NN-7", "acme", "claude"), status="AWAITING_APPROVAL")
        self.assertTrue(dc.post(conf, "sdlc", dc.sdlc_payload("acme", "NN-7", result, [], "Shop")))
        self.assertFalse(dc.post({"url": self.base, "token": "x" * 24}, "sdlc", dc.sdlc_payload("acme", "NN-8", result, [])))
        self.assertEqual(list(self.store.cards), [("acme", "NN-7")])


class LockTest(ServerCase):
    """Atrás de um proxy (--trust-proxy): o endereço é o último do X-Forwarded-For."""

    def setUp(self):
        super().setUp()
        self.now = [1000.0]
        self.throttle = sd.Throttle(limit=3, seconds=60, clock=lambda: self.now[0])
        self.httpd.RequestHandlerClass = sd.make_handler(self.store, TOKEN, READER, "pt-BR", fail_delay=0,
                                                         throttle=self.throttle, trust_proxy=True)

    def guess(self, address="203.0.113.9", token="x" * 24):
        return self.call("/api/cards", token=token, headers={"X-Forwarded-For": "10.9.9.9, " + address})

    def test_endereco_e_bloqueado_depois_do_limite_e_liberado_com_o_tempo(self):
        for _ in range(3):
            self.assertEqual(self.guess()[0], 401)
        code, _, headers = self.guess(token=READER)              # nem o token certo é conferido durante o bloqueio
        self.assertEqual(code, 429)
        self.assertGreater(int(headers["Retry-After"]), 0)
        self.assertEqual(self.call("/login", b"token=" + READER.encode(), raw=True, headers={"X-Forwarded-For": "203.0.113.9"})[0], 429)
        self.assertEqual(self.call("/api/ingest", self.card(), token=TOKEN, headers={"X-Forwarded-For": "203.0.113.9"})[0], 429)
        self.assertEqual(self.guess("198.51.100.7", READER)[0], 200)    # outro endereço não é afetado
        self.assertEqual(self.call("/healthz", headers={"X-Forwarded-For": "203.0.113.9"})[0], 200)
        self.now[0] += 61
        self.assertEqual(self.guess(token=READER)[0], 200)

    def test_token_certo_esquece_os_erros_e_cookie_errado_tambem_conta(self):
        self.guess(), self.guess()
        self.assertEqual(self.call("/login", b"token=" + READER.encode(), raw=True, headers={"X-Forwarded-For": "203.0.113.9"})[0], 303)
        self.guess(), self.guess()
        self.assertEqual(self.guess(token=READER)[0], 200)       # dois erros depois do acerto: abaixo do limite
        stale = {"Cookie": sd.COOKIE + "=" + "0" * 64, "X-Forwarded-For": "203.0.113.9"}
        code, _, headers = self.call("/", headers=stale)
        self.assertEqual(code, 200)                              # a página de login, e o cookie recusado é descartado
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertEqual(self.call("/", headers=stale)[0], 429)

    def test_sem_credencial_nada_conta_e_a_propria_maquina_nunca_e_bloqueada(self):
        for _ in range(5):
            self.assertEqual(self.call("/api/cards", headers={"X-Forwarded-For": "203.0.113.9"})[0], 401)
        self.assertEqual(self.guess(token=READER)[0], 200)
        self.httpd.RequestHandlerClass = sd.make_handler(self.store, TOKEN, READER, "pt-BR", fail_delay=0, throttle=self.throttle)
        for _ in range(5):                                       # sem --trust-proxy o cabeçalho não vale: é a máquina
            self.assertEqual(self.guess()[0], 401)
        self.assertEqual(self.guess(token=READER)[0], 200)

    def test_avisos_de_exposicao(self):
        self.assertEqual(sd.exposure_warnings("127.0.0.1", False, False), [])
        self.assertEqual(len(sd.exposure_warnings("127.0.0.1", True, False)), 1)     # atrás de um túnel, sem token de leitura
        self.assertEqual(sd.exposure_warnings("127.0.0.1", True, True), [])
        self.assertEqual(len(sd.exposure_warnings("0.0.0.0", False, False)), 2)
        self.assertIn("--trust-proxy", sd.exposure_warnings("0.0.0.0", False, True)[0])

    def test_sem_proxy_confiado_so_endereco_publico_e_bloqueado(self):
        for shared in ("127.0.0.1", "::1", "::ffff:127.0.0.1", "10.0.0.5", "172.17.0.1", "192.168.1.20", "169.254.3.3",
                       "fe80::1", "fd00::2", "", "nao-e-ip"):
            self.assertTrue(sd.is_shared(shared), shared)            # proxy, túnel, rede do contêiner: nunca bloqueado
        for public in ("8.8.8.8", "2001:4860:4860::8888"):
            self.assertFalse(sd.is_shared(public), public)


class ServerStartTest(unittest.TestCase):
    def run_main(self, env, *argv):
        old = {k: os.environ.pop(k, None) for k in (sd.ENV_TOKEN, sd.ENV_READ_TOKEN)}
        os.environ.update(env)
        err = io.StringIO()
        try:
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                return sd.main(list(argv)), err.getvalue()
        finally:
            for k in (sd.ENV_TOKEN, sd.ENV_READ_TOKEN):
                os.environ.pop(k, None)
                if old[k] is not None:
                    os.environ[k] = old[k]

    def test_nao_sobe_sem_token_ou_com_token_curto(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, err = self.run_main({}, "--data", tmp)
            self.assertEqual(code, 2)
            self.assertIn("does not start without a token", err)
            self.assertEqual(self.run_main({sd.ENV_TOKEN: "curto"}, "--data", tmp)[0], 2)
            self.assertEqual(self.run_main({sd.ENV_TOKEN: TOKEN, sd.ENV_READ_TOKEN: "abc"}, "--data", tmp)[0], 2)

    def test_padrao_escuta_so_na_maquina(self):
        self.assertIn('"127.0.0.1"', inspect.getsource(sd.main))


# --------------------------------------------------------------------------- orquestrador e painel local

class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Shop", "Plan", "NN-1", "sdlc")
        self.ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=config(), tool="claude",
                                    artifacts_dir=os.path.join(self.tmp.name, "Shop"))
        self.sent = []

    def send(self, ok=True):
        def fn(conf, kind, payload):
            self.sent.append((kind, payload))
            return ok
        return fn

    def test_sem_painel_central_nao_envia(self):
        report = sdlc_run.make_report(self.ctx, send=self.send(), conf={"url": "", "token": ""})
        sr.save(self.dir, sr.new("NN-1", "acme", "claude"))
        self.assertFalse(report())
        self.assertEqual(self.sent, [])

    def test_envia_resultado_eventos_projeto_e_aprovacao(self):
        report = sdlc_run.make_report(self.ctx, send=self.send(), conf=CONF)
        self.assertFalse(report())  # o card ainda não rodou
        sr.save(self.dir, sr.new("NN-1", "acme", "claude"))
        sr.append_jsonl(self.dir, sr.EVENTS_FILE, {"event": "stage_start", "stage": "constitution"})
        sr._write_json(os.path.join(self.dir, sr.APPROVAL_FILE), {"key": "NN-1", "approver": "Maria", "reference": "https://s/1", "at": "2026-12-11"})
        self.assertTrue(report())
        kind, payload = self.sent[0]
        self.assertEqual((kind, payload["company"], payload["key"], payload["project"]), ("sdlc", "acme", "NN-1", "Shop"))
        self.assertEqual(payload["result"]["approval"]["approver"], "Maria")
        self.assertEqual(payload["events"][0]["stage"], "constitution")
        self.assertNotIn("approval", sr.load(self.dir))   # o arquivo do card não muda

    def test_para_de_tentar_depois_de_duas_recusas(self):
        report = sdlc_run.make_report(self.ctx, send=self.send(ok=False), conf=CONF)
        sr.save(self.dir, sr.new("NN-1", "acme", "claude"))
        for _ in range(5):
            self.assertFalse(report())
        self.assertEqual(len(self.sent), 2)

    def test_offline_e_erro_do_envio_nao_levantam(self):
        sr.save(self.dir, sr.new("NN-1", "acme", "claude"))

        def boom(conf, kind, payload):
            raise RuntimeError("x")
        self.assertFalse(sdlc_run.make_report(self.ctx, send=boom, conf=CONF)())
        self.ctx.offline = True
        self.assertFalse(sdlc_run.make_report(self.ctx, send=self.send(), conf=CONF)())
        self.assertEqual(self.sent, [])

    def test_orquestrador_informa_a_cada_etapa_e_no_fim(self):
        calls = []
        orch = sdlc_run.Orchestrator(self.ctx, report=lambda: calls.append(1))
        orch._event(event="gate", stage="specify")
        self.assertEqual(calls, [])
        orch._event(event="stage_start", stage="specify")
        orch._event(event="stage_end", stage="specify", status="done")
        orch._finish(sr.new("NN-1", "acme", "claude"), sr.DONE)
        self.assertEqual(len(calls), 3)
        orch.out = lambda line: None
        orch._session("plan", lambda: 0)
        self.assertEqual(len(calls), 4)

    def test_estatisticas_do_fim_so_com_painel_central(self):
        runs = []
        self.assertFalse(sdlc_run.push_stats(self.ctx, runner=lambda *a, **k: runs.append(a)))
        self.ctx.cfg = dict(self.ctx.cfg, dashboard={"url": "https://d.test", "token": TOKEN})
        self.assertTrue(sdlc_run.push_stats(self.ctx, runner=lambda *a, **k: runs.append(a)))
        self.assertEqual(runs[0][0][-3:], ["--push-once", "--task", "NN-1"])

        def boom(*a, **k):
            raise OSError("x")
        self.assertFalse(sdlc_run.push_stats(self.ctx, runner=boom))

    def test_thread_do_planejamento_vem_do_pedido(self):
        self.assertFalse(sdlc_run.record_thread(self.ctx, env={}))
        self.assertFalse(sdlc_run.record_thread(self.ctx, env={"SDLC_THREAD_CHANNEL": "C1; rm -rf", "SDLC_THREAD_TS": "1.2"}))
        self.assertFalse(sdlc_run.record_thread(self.ctx, env={"SDLC_THREAD_CHANNEL": "C0123", "SDLC_THREAD_TS": "abc"}))
        self.assertTrue(sdlc_run.record_thread(self.ctx, env={"SDLC_THREAD_CHANNEL": "C0123", "SDLC_THREAD_TS": "1765400000.000100"}))
        self.assertEqual(slack_notify.read_thread(self.dir), {"channel": "C0123", "ts": "1765400000.000100"})
        self.assertFalse(sdlc_run.record_thread(self.ctx, env={"SDLC_THREAD_CHANNEL": "C0999", "SDLC_THREAD_TS": "1765400009.000100"}))
        self.assertEqual(slack_notify.read_thread(self.dir)["channel"], "C0123")   # a thread já gravada fica


class LocalDashboardTest(unittest.TestCase):
    def setUp(self):
        self.saved = dict(stats._CENTRAL)
        self.addCleanup(lambda: (stats._CENTRAL.clear(), stats._CENTRAL.update(self.saved)))

    def test_sem_painel_central_o_link_e_o_local(self):
        stats._CENTRAL.clear()
        stats._CENTRAL["url"] = None
        self.assertEqual(stats.dashboard_link("http://127.0.0.1:8765/", sid="abc"), "http://127.0.0.1:8765/?sid=abc")

    def test_com_painel_central_o_link_e_o_dele(self):
        stats._CENTRAL.clear()
        stats._CENTRAL["url"] = "https://d.test/flow"
        self.assertEqual(stats.dashboard_link("http://127.0.0.1:8765/", sid="abc"), "https://d.test/flow?sid=abc")
        self.assertEqual(stats.dashboard_link("http://127.0.0.1:8765/", task_key="Shop/NN-1"), "https://d.test/flow?task=Shop%2FNN-1")

    def test_leitura_da_configuracao_nunca_levanta(self):
        stats._CENTRAL.clear()
        old = {k: os.environ.pop(k, None) for k in (dc.ENV_URL, dc.ENV_TOKEN)}
        try:
            os.environ[dc.ENV_URL], os.environ[dc.ENV_TOKEN] = "https://env.test", TOKEN
            self.assertEqual(stats.central_flow_url(), "https://env.test/flow")
            stats._CENTRAL.clear()
            os.environ.pop(dc.ENV_TOKEN)
            os.environ[dc.ENV_URL] = "https://env.test"
            if not dc.load_settings()["token"]:
                self.assertIsNone(stats.central_flow_url())   # url sem token: segue local
        finally:
            for k, v in old.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v

    def test_monitor_repassa_cada_retrato_e_sem_destino_nada_muda(self):
        self.assertIsNone(inspect.signature(stats_dashboard.Monitor.__init__).parameters["forward"].default)
        source = inspect.getsource(stats_dashboard.Monitor.scan)
        self.assertIn("if self.forward:", source)

    def test_envio_unico_sem_configuracao(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(stats_dashboard.push_once(None, {"url": "", "token": ""}), 0)
        self.assertIn("NOT_CONFIGURED", out.getvalue())

    def test_envio_unico_filtra_pelo_card(self):
        sent = []

        class FakeMonitor:
            def __init__(self, store, forward=None):
                self.forward = forward

            def scan(self):
                for key in ("Shop/NN-1#v1", "Shop/NN-2#v1", "Shop/nn-1#v2"):
                    self.forward({"key": key, "company": "acme"})
        real = stats_dashboard.Monitor
        stats_dashboard.Monitor = FakeMonitor
        try:
            with redirect_stdout(io.StringIO()) as out:
                stats_dashboard.push_once(None, CONF, "NN-1", send=lambda conf, kind, p: sent.append(p["key"]) or True)
        finally:
            stats_dashboard.Monitor = real
        self.assertEqual(sorted(sent), ["Shop/NN-1#v1", "Shop/nn-1#v2"])
        self.assertIn("sent=2 of=2", out.getvalue())


# --------------------------------------------------------------------------- ponte do Slack

BRIDGE_CFG = {"company": "acme", "repository": "acme-org/shop", "channel": "C0123456", "language": "pt-BR",
              "approvers": {"U0MARIA": "Maria Silva"}}
BRIDGE_ENV = {"SLACK_SIGNING_SECRET": "segredo", "SLACK_BOT_TOKEN": "xoxb-teste", "GITHUB_DISPATCH_TOKEN": "ghp_teste"}


class Outside:
    """Slack e GitHub falsos: guarda o que a ponte pediu."""

    def __init__(self, github_error=None):
        self.said, self.dispatched, self.github_error = [], [], github_error

    def __call__(self, req, timeout=None):
        url = req.full_url
        if "chat.postMessage" in url:
            self.said.append(json.loads(req.data))
            return Resp(b'{"ok": true}')
        if "chat.getPermalink" in url:
            return Resp(json.dumps({"ok": True, "permalink": "https://acme.slack.com/archives/C0123456/p1"}).encode())
        if "/dispatches" in url:
            if self.github_error:
                raise urllib.error.HTTPError(url, self.github_error, "no", {}, io.BytesIO(b""))
            self.dispatched.append({"url": url, "auth": req.get_header("Authorization"), **json.loads(req.data)})
            return Resp(b"", 204)
        raise AssertionError(url)


def mention(text, user="U0JOAO", ts="1765400000.000100", thread_ts=None, channel="C0123456", **extra):
    event = {"type": "app_mention", "user": user, "text": f"<@U0BOT> {text}", "ts": ts, "channel": channel, **extra}
    if thread_ts:
        event["thread_ts"] = thread_ts
    return event


class BridgeTest(unittest.TestCase):
    def make(self, **kwargs):
        self.outside = Outside(**kwargs)
        return bridge.Bridge(bridge.check_config(BRIDGE_CFG), env=BRIDGE_ENV, opener=self.outside, clock=lambda: 1000)

    def test_configuracao(self):
        cfg = bridge.check_config(BRIDGE_CFG)
        self.assertEqual((cfg["language"], cfg["event_type"], cfg["api_url"]), ("pt", "jarvis-sdlc", "https://api.github.com"))
        for bad in ({**BRIDGE_CFG, "repository": "so-nome"}, {**BRIDGE_CFG, "channel": "#geral"}, {**BRIDGE_CFG, "approvers": {}},
                    {**BRIDGE_CFG, "approvers": {"maria": "Maria"}}, {**BRIDGE_CFG, "company": ""},
                    {**BRIDGE_CFG, "slack_bot_token": "xoxb-1"}, []):
            with self.assertRaises(bridge.BridgeError):
                bridge.check_config(bad)

    def test_segredos_obrigatorios(self):
        b = bridge.Bridge(bridge.check_config(BRIDGE_CFG), env={"SLACK_BOT_TOKEN": "x"})
        self.assertEqual(b.missing(), ["SLACK_SIGNING_SECRET", "GITHUB_DISPATCH_TOKEN"])

    def test_leitura_da_mensagem(self):
        self.assertEqual(bridge.parse("<@U0BOT> plan nn-12"), ("plan", "NN-12", ""))
        self.assertEqual(bridge.parse("<@U0BOT> planejar NN-12."), ("plan", "NN-12", ""))
        self.assertEqual(bridge.parse("<@U0BOT> ok"), ("approve", None, ""))
        self.assertEqual(bridge.parse("<@U0BOT> Aprovado!"), ("approve", None, ""))
        self.assertEqual(bridge.parse("<@U0BOT> ok NN-12"), ("approve", "NN-12", ""))
        self.assertEqual(bridge.parse("<@U0BOT> ok mas troque o nome do campo"), ("answer", None, "ok mas troque o nome do campo"))
        self.assertEqual(bridge.parse("<@U0BOT> use &lt;b&gt; &amp; pronto"), ("answer", None, "use <b> & pronto"))
        self.assertEqual(bridge.parse("<@U0BOT>")[0], "help")
        self.assertEqual(bridge.parse("<@U0BOT> ajuda")[0], "help")

    def test_planejamento_abre_a_thread_do_card(self):
        b = self.make()
        self.assertEqual(b.process(mention("plan NN-12")), "planned")
        sent = self.outside.dispatched[0]
        self.assertEqual(sent["url"], "https://api.github.com/repos/acme-org/shop/dispatches")
        self.assertEqual(sent["auth"], "Bearer ghp_teste")
        self.assertEqual(sent["event_type"], "jarvis-sdlc")
        self.assertEqual(sent["client_payload"], {"command": "plan", "key": "NN-12", "thread_channel": "C0123456", "thread_ts": "1765400000.000100"})
        self.assertEqual(b.threads.get("C0123456", "1765400000.000100"), "NN-12")
        self.assertIn("NN-12", self.outside.said[0]["text"])
        self.assertEqual(self.outside.said[0]["thread_ts"], "1765400000.000100")

    def test_resposta_na_thread_do_card(self):
        b = self.make()
        b.process(mention("plan NN-12"))
        self.assertEqual(b.process(mention("o limite é 500 por pedido", ts="1765400050.000200", thread_ts="1765400000.000100")), "answered")
        payload = self.outside.dispatched[1]["client_payload"]
        self.assertEqual((payload["command"], payload["key"], payload["text"], payload["by"]),
                         ("answer", "NN-12", "o limite é 500 por pedido", "slack:U0JOAO"))

    def test_ok_so_de_aprovador(self):
        b = self.make()
        b.process(mention("plan NN-12"))
        self.assertEqual(b.process(mention("ok", ts="1765400060.000300", thread_ts="1765400000.000100")), "not_approver")
        self.assertEqual(len(self.outside.dispatched), 1)
        self.assertIn("Maria Silva", self.outside.said[-1]["text"])
        self.assertEqual(b.process(mention("ok", user="U0MARIA", ts="1765400070.000400", thread_ts="1765400000.000100")), "approved")
        payload = self.outside.dispatched[1]["client_payload"]
        self.assertEqual((payload["command"], payload["approver"], payload["reference"]),
                         ("approve", "Maria Silva", "https://acme.slack.com/archives/C0123456/p1"))

    def test_referencia_sem_permalink(self):
        b = self.make()

        def no_link(req, timeout=None):
            raise urllib.error.URLError("x")
        b.opener = no_link
        self.assertEqual(b.permalink("C0123456", "1.2"), "slack:C0123456/1.2")

    def test_thread_sem_card_e_chave_invalida(self):
        b = self.make()
        self.assertEqual(b.process(mention("o limite é 500", thread_ts="1765400000.000100")), "no_card")
        self.assertEqual(b.process(mention("plan qualquer-coisa")), "bad_key")
        self.assertEqual(b.process(mention("plan")), "bad_key")
        self.assertEqual(self.outside.dispatched, [])

    def test_ignora_outro_canal_robos_e_outros_eventos(self):
        b = self.make()
        self.assertEqual(b.process(mention("plan NN-12", channel="C0OUTRO")), "ignored")
        self.assertEqual(b.process(mention("plan NN-12", bot_id="B1")), "ignored")
        self.assertEqual(b.process({"type": "message", "text": "plan NN-12", "channel": "C0123456", "user": "U0JOAO", "ts": "1.2"}), "ignored")
        self.assertEqual(b.process(None), "ignored")
        self.assertEqual(self.outside.dispatched, [])
        self.assertEqual(self.outside.said, [])

    def test_recusa_do_github_avisa_e_nao_grava_a_thread(self):
        b = self.make(github_error=403)
        self.assertEqual(b.process(mention("plan NN-12")), "failed")
        self.assertIsNone(b.threads.get("C0123456", "1765400000.000100"))
        self.assertIn("403", self.outside.said[-1]["text"])

    def test_threads_sobrevivem_ao_reinicio(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            bridge.Threads(path).put("C1", "1.2", "NN-1")
            self.assertEqual(bridge.Threads(path).get("C1", "1.2"), "NN-1")

    def signed(self, body, secret="segredo", ts="1000"):
        sig = "v0=" + hmac.new(secret.encode(), b"v0:" + ts.encode() + b":" + body, hashlib.sha256).hexdigest()
        return {"X-Slack-Request-Timestamp": ts, "X-Slack-Signature": sig}

    def test_assinatura(self):
        b = self.make()
        body = json.dumps({"type": "url_verification", "challenge": "abc"}).encode()
        self.assertEqual(b.handle(self.signed(body), body)[:2], (200, '{"challenge": "abc"}'))
        self.assertEqual(b.handle(self.signed(body, secret="outro"), body)[0], 401)
        self.assertEqual(b.handle(self.signed(body, ts="100"), body)[0], 401)          # antiga
        self.assertEqual(b.handle({}, body)[0], 401)
        self.assertEqual(b.handle(self.signed(body), body + b" ")[0], 401)             # corpo alterado
        self.assertEqual(b.handle(self.signed(b"{x"), b"{x")[0], 400)

    def test_evento_repetido_e_tratado_uma_vez(self):
        b = self.make()
        body = json.dumps({"type": "event_callback", "event_id": "Ev1", "event": mention("plan NN-12")}).encode()
        for _ in range(3):
            self.assertEqual(b.handle(self.signed(body), body)[0], 200)
        self.assertEqual(len(self.outside.dispatched), 1)

    def test_main_valida_sem_enviar(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bridge.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(BRIDGE_CFG, f)
            old = {k: os.environ.pop(k, None) for k in BRIDGE_ENV}
            try:
                with redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(bridge.main(["--config", path, "--check"]), 2)
                self.assertIn("SLACK_SIGNING_SECRET", err.getvalue())
                os.environ.update(BRIDGE_ENV)
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(bridge.main(["--config", path, "--check"]), 0)
                self.assertIn("result=OK company=acme", out.getvalue())
            finally:
                for k, v in old.items():
                    os.environ.pop(k, None)
                    if v is not None:
                        os.environ[k] = v

    def test_exemplo_de_configuracao_e_valido(self):
        self.assertEqual(bridge.load_config(os.path.join(ROOT, "setups", "slack", "config.example.json"))["company"], "acme")


class WorkflowTest(unittest.TestCase):
    def test_workflow_recebe_a_thread_e_o_token_do_painel_pelo_ambiente(self):
        with open(os.path.join(ROOT, "setups", "github", "workflows", "jarvis-sdlc.yml"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("SDLC_THREAD_CHANNEL: ${{ github.event.client_payload.thread_channel }}", text)
        self.assertIn("SDLC_THREAD_TS: ${{ github.event.client_payload.thread_ts }}", text)
        self.assertIn("JARVIS_DASHBOARD_TOKEN: ${{ secrets.JARVIS_DASHBOARD_TOKEN }}", text)
        for line in text.splitlines():
            if line.strip().startswith(("run:", "python ", "git ")):
                self.assertNotIn("client_payload", line)


if __name__ == "__main__":
    unittest.main()
