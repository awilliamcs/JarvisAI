"""jarvis-sdlc sem Slack: com o Slack desligado ou sem configuração nenhuma mensagem é enviada, a execução não é
recusada e cada parada que precisa de uma pessoa vira um comentário no card, dizendo como retomar. Com o Slack
configurado nada muda. Jira e Slack são falsos."""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "setups"))

import card_notify  # noqa: E402
import config_template as ct  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
import slack_notify  # noqa: E402
from test_sdlc import FakeGates, FakeTool, config  # noqa: E402

QUESTION = {"text": "O limite vale por pedido ou por cliente?", "options": ["Pedido", "Cliente"], "stop": "clarify-question"}


class FakeCard:
    def __init__(self, fail=False):
        self.comments, self.fail = [], fail

    def add_comment(self, key, text):
        if self.fail:
            raise RuntimeError("Jira answered 403")
        self.comments.append((key, text))
        return str(900 + len(self.comments))


class SlackOptionalTest(unittest.TestCase):
    def test_desligado_ou_sem_configuracao_nao_e_usavel(self):
        env = {"JARVIS_SLACK_TOKEN_ACME": "xoxb-a"}
        on = {"slack": {"enabled": None, "channel": "C1"}}
        self.assertTrue(slack_notify.usable(on, "acme", env))
        self.assertTrue(slack_notify.usable({"slack": {"enabled": True, "channel": "C1"}}, "acme", env))
        self.assertFalse(slack_notify.usable({"slack": {"enabled": False, "channel": "C1"}}, "acme", env))  # desligado
        self.assertFalse(slack_notify.usable(on, "acme", {}))            # sem token
        self.assertFalse(slack_notify.usable({}, "acme", env))           # sem canal
        self.assertTrue(slack_notify.turned_off({"slack": {"enabled": False}}))
        self.assertFalse(slack_notify.turned_off({"slack": {"enabled": None}}))
        self.assertFalse(slack_notify.turned_off({}))

    def test_propriedade_nova_entra_nula(self):
        self.assertIn("enabled", ct.SDLC["slack"])
        self.assertIsNone(ct.SDLC["slack"]["enabled"])


class NoticeTextTest(unittest.TestCase):
    def result(self, **fields):
        return dict({"key": "NN-1", "status": sr.NEEDS_INPUT, "stage": "specify", "question": QUESTION, "stop": "clarify-question"}, **fields)

    def test_pergunta_com_e_sem_o_intake(self):
        text = card_notify.text(self.result(), "pt-BR", "acme")
        self.assertTrue(text.startswith(card_notify.MARKER))
        self.assertIn("O limite vale por pedido ou por cliente?", text)
        self.assertIn("Pedido · Cliente", text)
        self.assertIn("sdlc_run.py answer NN-1 --company acme", text)
        text = card_notify.text(self.result(), "pt-BR", "acme", replies={"prefix": "@jarvis", "approval": "comment"})
        self.assertIn("começando com `@jarvis`", text)
        self.assertNotIn("prosseguir", text)   # uma dúvida do planejamento não é uma parada com escolha

    def test_parada_com_escolha_explica_o_prosseguir(self):
        result = self.result(stop="ci-red", question={"text": "CI vermelho", "options": [], "stop": "ci-red"})
        self.assertIn("`@jarvis proceed`", card_notify.text(result, "en", "acme", replies={"prefix": "@jarvis"}))

    def test_aprovacao_por_comentario_ou_pela_coluna(self):
        result = {"key": "NN-1", "status": sr.AWAITING_APPROVAL, "stage": None}
        self.assertIn("`@jarvis ok`", card_notify.text(result, "pt", "acme", replies={"prefix": "@jarvis", "approval": "comment"}))
        text = card_notify.text(result, "pt", "acme", replies={"prefix": "@jarvis", "approval": "column", "approved_status": "Aprovado"})
        self.assertIn('move este card para "Aprovado"', text)
        self.assertIn("sdlc_run.py approve", card_notify.text(result, "en", "acme"))

    def test_falha_limite_e_o_que_nao_e_avisado(self):
        failed = {"key": "NN-1", "status": sr.FAILED, "stage": "execute", "error": "gate vermelho\nsegunda linha"}
        text = card_notify.text(failed, "pt", "acme", replies={"prefix": "@jarvis"})
        self.assertIn("gate vermelho", text)
        self.assertNotIn("segunda linha", text)
        self.assertIn("`@jarvis retomar`", text)
        limit = dict(failed, limit=True)
        self.assertEqual(card_notify.status_of(limit), "LIMIT")
        self.assertIn("retoma sozinho", card_notify.text(limit, "pt", "acme"))
        self.assertTrue(card_notify.told(failed))
        self.assertFalse(card_notify.told({"status": sr.DONE}))
        self.assertFalse(card_notify.told({"status": sr.RUNNING}))

    def test_link_do_painel(self):
        text = card_notify.text(self.result(), "en", "acme", dashboard_url="https://dash/?card=NN-1")
        self.assertTrue(text.endswith("Dashboard: https://dash/?card=NN-1"))


class OrchestratorNoticeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.jira, self.sent = [], []

    def make(self, card, tool=None, notices=True, cfg=None):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg or config(), tool="claude")
        ctx.card_notices = notices
        self.ctx = ctx
        return sdlc_run.Orchestrator(
            ctx, agent=tool or FakeTool(), gate=FakeGates(), acceptance=lambda c: False, out=lambda *_: None,
            jira=lambda c, status, comment=None: self.jira.append((status, comment)),
            notify=sdlc_run.make_notify(ctx), notice=sdlc_run.make_notice(ctx, client_factory=lambda company: card))

    def events(self):
        return [e["event"] for e in sr.read_jsonl(self.dir, sr.EVENTS_FILE)]

    def test_sem_slack_a_pergunta_vai_para_o_card_e_nada_e_enviado(self):
        card = FakeCard()
        tool = FakeTool({"specify": [{"status": "needs_input", "summary": "dúvida", "question": QUESTION}]})
        orch = self.make(card, tool)
        self.assertEqual(orch.plan(), 10)   # roda sem Slack, sem recusar
        self.assertEqual(len(card.comments), 1)
        key, text = card.comments[0]
        self.assertEqual(key, "NN-1")
        self.assertIn("O limite vale por pedido ou por cliente?", text)
        events = self.events()
        self.assertEqual(events.count("slack_off"), 1)   # dito uma vez por execução
        self.assertIn("card_notice", events)
        self.assertNotIn("slack", events)
        self.assertNotIn("slack_error", events)

    def test_sem_slack_o_fim_do_planejamento_pede_a_aprovacao_no_card(self):
        card = FakeCard()
        self.assertEqual(self.make(card).plan(), 11)
        self.assertEqual(len(card.comments), 1)
        self.assertIn("waiting for the OK of an approver", card.comments[0][1])

    def test_card_que_nao_esta_pronto_e_avisado_no_card(self):
        card = FakeCard()
        orch = self.make(card)
        self.assertEqual(orch.plan(), 11)
        card.comments.clear()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = orch.run({"key": "NN-1", "status": "Approved", "summary": "Limit",
                             "description": "Acceptance criteria\n- order above the limit waits"})
        self.assertEqual(code, 11)                              # sem aprovação: nada começa
        self.assertEqual(len(card.comments), 1)
        self.assertIn("The card is not ready for development", card.comments[0][1])
        self.assertIn("sdlc_run.py run NN-1", card.comments[0][1])

    def test_card_que_nao_esta_pronto_e_avisado_no_slack(self):
        card = FakeCard()
        orch = self.make(card, notices=False)
        orch.notify = self.sent.append
        self.assertEqual(orch.plan(), 11)
        self.sent.clear()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            orch.run({"key": "NN-1", "status": "Approved", "summary": "Limit",
                      "description": "Acceptance criteria\n- order above the limit waits"})
        self.assertEqual((len(self.sent), card.comments), (1, []))
        self.assertIn("approval", self.sent[0].lower())

    def test_desenvolvimento_concluido_nao_gera_aviso(self):
        card = FakeCard()
        orch = self.make(card)
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(orch.approve("Maria Souza", "https://x/p1"), 0)
        card.comments.clear()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = orch.run({"key": "NN-1", "status": "Approved", "summary": "Limit",
                             "description": "Acceptance criteria\n- order above the limit waits"})
        self.assertEqual(code, 0)
        self.assertEqual(card.comments, [])   # o fluxo já comenta o pull request no card

    def test_parada_no_desenvolvimento_nao_comenta_duas_vezes(self):
        card = FakeCard()
        tool = FakeTool({"execute": [{"status": "failed", "summary": "x", "error": "sem acesso ao banco"}]})
        orch = self.make(card, tool)
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(orch.approve("Maria Souza", "https://x/p1"), 0)
        card.comments.clear()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            orch.run({"key": "NN-1", "status": "Approved", "summary": "Limit",
                      "description": "Acceptance criteria\n- order above the limit waits"})
        self.assertEqual(len(card.comments), 1)   # o aviso, com como retomar
        self.assertIn("sem acesso ao banco", card.comments[0][1])
        self.assertIn(("blocked", None), self.jira)   # o card ainda vai para bloqueado, sem um segundo comentário

    def test_com_slack_o_card_nao_recebe_o_aviso_e_o_comentario_de_bloqueio_continua(self):
        card = FakeCard()
        tool = FakeTool({"execute": [{"status": "failed", "summary": "x", "error": "sem acesso ao banco"}]})
        orch = self.make(card, tool, notices=False)
        orch.notify = self.sent.append
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(orch.approve("Maria Souza", "https://x/p1"), 0)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            orch.run({"key": "NN-1", "status": "Approved", "summary": "Limit",
                      "description": "Acceptance criteria\n- order above the limit waits"})
        self.assertEqual(card.comments, [])
        self.assertTrue(self.sent)
        blocked = [c for s, c in self.jira if s == "blocked"]
        self.assertTrue(blocked and blocked[0] and "sem acesso ao banco" in blocked[0])

    def test_comentario_recusado_nao_para_o_card(self):
        card = FakeCard(fail=True)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(self.make(card).plan(), 11)
        self.assertIn("card_notice_error", self.events())

    def test_offline_nao_comenta(self):
        card = FakeCard()
        orch = self.make(card)
        self.ctx.offline = True
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(card.comments, [])



class DashboardLinkTest(unittest.TestCase):
    """O painel central pode ser enviado por um endereço (local) e aberto por outro (o público, de um túnel)."""

    def test_links_usam_o_endereco_publico_e_o_envio_o_local(self):
        import dashboard_client as dc
        conf = dc.settings({"dashboard": {"url": "http://127.0.0.1:8770/", "public_url": "https://jarvis.example.dev/", "token": "t"}}, env={})
        self.assertEqual((conf["url"], conf["public_url"]), ("http://127.0.0.1:8770", "https://jarvis.example.dev"))
        self.assertEqual(dc.card_url(conf, "acme", "NN-1"), "https://jarvis.example.dev/?company=acme&card=NN-1")
        self.assertEqual(dc.flow_url(conf, sid="abc"), "https://jarvis.example.dev/flow?sid=abc")
        sent = []

        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False
        self.assertTrue(dc.post(conf, "sdlc", {}, opener=lambda req, timeout=None: sent.append(req.full_url) or Response()))
        self.assertEqual(sent, ["http://127.0.0.1:8770/api/ingest"])

    def test_sem_endereco_publico_vale_o_do_envio_e_sem_painel_nao_ha_link(self):
        import dashboard_client as dc
        conf = dc.settings({"dashboard": {"url": "https://d.test", "token": "t"}}, env={})
        self.assertEqual(dc.card_url(conf, "acme", "NN-1"), "https://d.test/?company=acme&card=NN-1")
        self.assertEqual(dc.settings({"dashboard": {"url": "https://d.test", "public_url": "file:///x"}}, env={})["public_url"], "https://d.test")
        env = {"JARVIS_DASHBOARD_PUBLIC_URL": "https://t.example.dev"}
        self.assertEqual(dc.settings({"dashboard": {"url": "https://d.test"}}, env=env)["public_url"], "https://t.example.dev")
        alone = dc.settings({"dashboard": {"public_url": "https://t.example.dev"}}, env={})
        self.assertIsNone(dc.card_url(alone, "acme", "NN-1"))   # sem painel central não há o que abrir

    def test_mensagens_do_slack_e_aviso_no_card_levam_o_link(self):
        link = "https://jarvis.example.dev/?company=acme&card=NN-1"
        self.assertTrue(slack_notify.start_text("NN-1", "plan", "claude", "pt", None, link).endswith(f"Painel: {link}"))
        self.assertNotIn("Painel", slack_notify.start_text("NN-1", "plan", "claude", "pt"))
        result = {"key": "NN-1", "status": sr.NEEDS_INPUT, "stage": "specify", "question": QUESTION}
        self.assertTrue(slack_notify.end_text(result, "en", link).endswith(f"Dashboard: {link}"))
        self.assertTrue(card_notify.text(result, "pt", "acme", dashboard_url=link).endswith(f"Painel: {link}"))

    def test_orquestrador_passa_o_link_do_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = sdlc_run.Context("NN-1", "acme", tmp, os.path.join(tmp, "Plan", "NN-1", "sdlc"), cfg=config(), tool="claude")
            ctx.dashboard_url = "https://jarvis.example.dev/?company=acme&card=NN-1"
            sent = []
            orch = sdlc_run.Orchestrator(ctx, agent=FakeTool(), gate=FakeGates(), acceptance=lambda c: False,
                                         jira=lambda c, status, comment=None: None, out=lambda *_: None, notify=sent.append)
            self.assertEqual(orch.plan(), 11)
            self.assertEqual(len(sent), 2)
            self.assertTrue(all(text.endswith("Painel: " + ctx.dashboard_url) or text.endswith("Dashboard: " + ctx.dashboard_url) for text in sent))


if __name__ == "__main__":
    unittest.main()
