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


if __name__ == "__main__":
    unittest.main()
