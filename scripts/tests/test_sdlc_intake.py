"""Intake do jarvis-sdlc: um card só é pego quando está no quadro, com o responsável e na coluna da regra da empresa;
os cards que pararam são retomados pelos comentários que começam com o prefixo (resposta, OK de um aprovador, nova
tentativa) ou pelo movimento do card para a coluna de aprovado. O Jira e o orquestrador são falsos."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "setups"))

import card_notify  # noqa: E402
import config_template as ct  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import jira_client  # noqa: E402
import sdlc_ci  # noqa: E402
import sdlc_intake  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
from test_sdlc import FakeGates, FakeResponse, FakeTool, config  # noqa: E402

BOARD = "https://acme.atlassian.net/jira/software/projects/NN/boards/7"
MARIA, JOAO, BOT = "acc-maria", "acc-joao", "acc-bot"
STOP = "2026-12-29T12:00:00Z"
AFTER = "2026-12-29T09:30:00.000-0300"    # 12:30 UTC
BEFORE = "2026-12-29T08:30:00.000-0300"   # 11:30 UTC


def comment(cid, text, author_id=JOAO, author="João Lima", created=AFTER, mention=""):
    return {"id": str(cid), "text": text, "author_id": author_id, "author": author, "created": created, "lead_mention": mention}


class FakeBoard:
    """O Jira de uma empresa: as colunas do quadro, os cards, os comentários e o histórico."""

    def __init__(self, issues=None, comments=None, history=None, status="In Progress"):
        self.issues = issues if issues is not None else []
        self.card_comments = comments or {}
        self.history = history or {}
        self.status = status
        self.jql, self.added = [], []

    def board_columns(self, board):
        return [{"name": "Backlog", "statuses": ["10"]}, {"name": "Aprovado", "statuses": ["20"]}]

    def resolve_user(self, value):
        return BOT

    def board_issues(self, board, jql=None, limit=200):
        self.jql.append((board, jql))
        return list(self.issues)

    def comments(self, key):
        return list(self.card_comments.get(key, []))

    def changelog(self, key):
        return list(self.history.get(key, []))

    def get_issue(self, key):
        return {"key": key, "status": self.status}

    def add_comment(self, key, text):
        self.added.append((key, text))
        return "999"


def issue(key, assignee=BOT, status="10"):
    return {"key": key, "summary": "x", "status": "Backlog", "status_id": status, "assignee": "Bot", "assignee_id": assignee}


class IntakeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "loja")
        self.artifacts = os.path.join(self.tmp.name, "artefatos")
        os.makedirs(self.repo)
        self.cfg_path = os.path.join(self.tmp.name, "jarvis.config.json")
        patcher = mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg_path})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("JARVIS_PROJECT", "JARVIS_GROUP", "JARVIS_COMPANY", "JARVIS_ARTIFACTS_DIR"):
            os.environ.pop(name, None)
        self.calls, self.lines, self.codes = [], [], {}
        self.write()

    def write(self, intake=None, companies=None, **sdlc):
        block = {"enabled": True, "approvers": ["Maria Souza"],
                 "jira_status": {"approved": "Aprovado", "picked": "Em andamento"},
                 "intake": dict({"enabled": True, "approvers": {MARIA: "Maria Souza"},
                                 "rules": [{"board": BOARD, "assignee": "me", "column": "Backlog", "root": self.repo}]},
                                **(intake or {}))}
        block.update(sdlc)
        cfg = {"companies": [{"id": "acme", "name": "Acme", "language": "pt-BR", "artifacts": {"dir": self.artifacts},
                              "sdlc": block}] + (companies or [])}
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def sdlc_dir(self, key):
        return os.path.join(jp.resolve(self.repo, company="acme").task(key), "sdlc")

    def card(self, key, status, notice=None, **fields):
        """Um card que já rodou e parou em `status`, com o aviso da parada no comentário `notice`."""
        folder = self.sdlc_dir(key)
        result = dict(sr.new(key, "acme", "claude"), status=status, **fields)
        sr.save(folder, result)
        result["updated_at"] = STOP
        sr._write_json(os.path.join(folder, sr.RESULT_FILE), result)
        if notice:
            sr.append_jsonl(folder, sr.EVENTS_FILE, {"event": "card_notice", "comment": str(notice)})
        return folder

    def fake_run(self, argv):
        self.calls.append(argv)
        return self.codes.get(argv[0], 0)

    def intake(self, board, *argv):
        err = io.StringIO()
        with redirect_stderr(err):
            code = sdlc_intake.main(list(argv) or ["--company", "acme"], run=self.fake_run,
                                    client_for=lambda company: board, out=self.lines.append)
        self.err = err.getvalue()
        return code

    def commands(self):
        return [(c[0], c[1]) for c in self.calls]


class PickTest(IntakeCase):
    def test_pega_o_card_que_atende_os_tres_criterios(self):
        board = FakeBoard([issue("NN-1")])
        self.assertEqual(self.intake(board), 0)
        self.assertEqual(self.commands(), [("plan", "NN-1")])
        self.assertEqual(self.calls[0][2:6], ["--company", "acme", "--root", os.path.abspath(self.repo)])
        number, jql = board.jql[0]
        self.assertEqual(number, 7)
        self.assertEqual(jql, f'status in (10) AND assignee = "{BOT}"')
        self.assertIn("picked=1", self.lines[-1])

    def test_card_de_outro_responsavel_ou_de_outra_coluna_nao_e_pego(self):
        # a busca é conferida de novo no que voltou: um filtro que o Jira ignorasse não alarga a coleta
        board = FakeBoard([issue("NN-1", assignee="acc-outro"), issue("NN-2", status="20")])
        self.assertEqual(self.intake(board), 0)
        self.assertEqual(self.calls, [])

    def test_card_que_ja_rodou_nao_e_pego_de_novo(self):
        self.card("NN-1", sr.DONE)
        self.assertEqual(self.intake(FakeBoard([issue("NN-1")])), 0)
        self.assertEqual(self.calls, [])

    def test_limite_de_cards_por_execucao(self):
        board = FakeBoard([issue("NN-1"), issue("NN-2"), issue("NN-3")])
        self.intake(board)
        self.assertEqual(self.commands(), [("plan", "NN-1")])           # padrão: 1
        self.calls.clear()
        self.write(intake={"max_per_run": 2})
        self.intake(board)
        self.assertEqual(self.commands(), [("plan", "NN-1"), ("plan", "NN-2")])

    def test_filtro_da_empresa_e_card_unico_entram_na_busca(self):
        self.write(intake={"rules": [{"board": BOARD, "assignee": "me", "column": "Backlog", "root": self.repo,
                                      "jql": "labels = jarvis"}]})
        board = FakeBoard([])
        self.intake(board, "--company", "acme", "--key", "NN-9")
        self.assertEqual(board.jql[0][1], f'status in (10) AND assignee = "{BOT}" AND key = "NN-9" AND (labels = jarvis)')

    def test_dry_run_nao_roda_nada(self):
        self.assertEqual(self.intake(FakeBoard([issue("NN-1")]), "--company", "acme", "--dry-run"), 0)
        self.assertEqual(self.calls, [])
        self.assertTrue(any("action=plan" in line and "dry run" in line for line in self.lines))

    def test_limite_de_uso_interrompe_a_execucao(self):
        self.write(intake={"max_per_run": 5})
        self.codes["plan"] = 12
        self.assertEqual(self.intake(FakeBoard([issue("NN-1"), issue("NN-2")])), 12)
        self.assertEqual(self.commands(), [("plan", "NN-1")])
        self.assertTrue(self.lines[-1].startswith("result=LIMIT"))


class ConfigTest(IntakeCase):
    def test_regra_incompleta_e_erro_nunca_busca_mais_larga(self):
        for rule in ({"board": BOARD, "assignee": "me"}, {"board": BOARD, "column": "Backlog"},
                     {"assignee": "me", "column": "Backlog"}, {"board": "quadro", "assignee": "me", "column": "Backlog"}):
            self.write(intake={"rules": [dict(rule, root=self.repo)]})
            board = FakeBoard([issue("NN-1")])
            self.assertEqual(self.intake(board), 2, rule)
            self.assertEqual((self.calls, board.jql), ([], []))
        self.assertIn("sdlc.intake.rules[1]", self.err)

    def test_sem_regra_sem_pasta_ou_coluna_de_aprovacao_sem_status(self):
        conf = sdlc_intake.settings({"intake": {"enabled": True, "approval": "column", "rules": [
            {"board": BOARD, "assignee": "me", "column": "Backlog"}]}})
        found = " | ".join(sdlc_intake.problems(conf))
        self.assertIn("jira_status.approved", found)
        self.assertIn("has no root", found)
        self.assertEqual(sdlc_intake.problems(dict(conf, approval="comment"), root=self.repo), [])
        self.assertIn("rules is empty", " ".join(sdlc_intake.problems(sdlc_intake.settings({"intake": {"enabled": True}}))))
        self.assertIn("GitHub", " ".join(sdlc_intake.problems(conf, tracker="github", root=self.repo)))

    def test_coluna_que_o_quadro_nao_tem_e_erro_de_configuracao(self):
        self.write(intake={"rules": [{"board": BOARD, "assignee": "me", "column": "Pronto", "root": self.repo}]})
        self.assertEqual(self.intake(FakeBoard([issue("NN-1")])), 2)
        self.assertIn("no column 'Pronto'", self.err)
        self.assertEqual(self.calls, [])

    def test_intake_desligado_nao_faz_nada(self):
        self.write(intake={"enabled": None})
        self.assertEqual(self.intake(FakeBoard([issue("NN-1")])), 0)
        self.assertEqual(self.calls, [])
        self.assertIn("result=DISABLED", self.lines[0])

    def test_todas_as_empresas_ligadas_cada_uma_com_o_seu_jira(self):
        other = os.path.join(self.tmp.name, "portal")
        os.makedirs(other)
        rule = {"board": "https://beta.atlassian.net/boards/3", "assignee": "me", "column": "Backlog", "root": other}
        self.write(companies=[
            {"id": "beta", "name": "Beta", "artifacts": {"dir": os.path.join(self.tmp.name, "beta")},
             "sdlc": {"enabled": True, "intake": {"enabled": True, "rules": [rule]}}},
            {"id": "gama", "name": "Gama", "sdlc": {"enabled": True, "intake": {"enabled": None, "rules": [rule]}}},
            {"id": "delta", "name": "Delta", "sdlc": {"enabled": None, "intake": {"enabled": True, "rules": [rule]}}}])
        boards = {"acme": FakeBoard([issue("NN-1")]), "beta": FakeBoard([issue("BB-1")])}
        asked = []

        def client_for(company):
            asked.append(company)
            return boards[company]
        with redirect_stderr(io.StringIO()):
            code = sdlc_intake.main(["--all"], run=self.fake_run, client_for=client_for, out=self.lines.append)
        self.assertEqual(code, 0)
        self.assertEqual(asked, ["acme", "beta"])   # só as empresas com o fluxo e o intake ligados
        self.assertEqual([(c[0], c[1], c[3]) for c in self.calls], [("plan", "NN-1", "acme"), ("plan", "BB-1", "beta")])
        self.assertEqual(self.calls[1][5], os.path.abspath(other))
        self.assertIn("companies=2", self.lines[-1])

    def test_all_e_company_sao_excludentes(self):
        self.assertEqual(self.intake(FakeBoard(), "--all", "--company", "acme"), 2)
        self.assertEqual(self.intake(FakeBoard(), "--key", "NN-1"), 2)

    def test_modelo_da_configuracao_tem_o_intake_e_o_status_picked(self):
        self.assertEqual(set(ct.SDLC["intake"]), {"enabled", "max_per_run", "prefix", "approval", "responders", "approvers", "feedback",
                                                     "rules"})
        self.assertIsNone(ct.SDLC["intake"]["enabled"])
        self.assertIn("picked", ct.SDLC["jira_status"])


class FeedbackTest(IntakeCase):
    """A varredura dos comentários de revisão das pull requests do fluxo, ao fim de cada execução do intake."""

    def sweep_mock(self, result=None, error=None):
        calls = []

        def fake(paths, company, block, root, runner, out, dry_run=False, **kw):
            calls.append((paths.plan, company, root, runner, dry_run))
            if error:
                raise error
            return dict({"collected": 1, "distilled": 1, "failed": 0, "off": False, "limit": False}, **(result or {}))
        return calls, mock.patch("pr_feedback.sweep", side_effect=fake)

    def test_uma_varredura_por_projeto_com_o_analista_dado(self):
        self.write(intake={"rules": [{"board": BOARD, "assignee": "me", "column": "Backlog", "root": self.repo},
                                     {"board": BOARD, "assignee": "maria@acme.com", "column": "Backlog", "root": self.repo}]})
        calls, patcher = self.sweep_mock()
        analyst = object()
        with patcher:
            err = io.StringIO()
            with redirect_stderr(err):
                code = sdlc_intake.main(["--company", "acme"], run=self.fake_run, client_for=lambda c: FakeBoard(),
                                        out=self.lines.append, analyst=analyst)
        self.assertEqual(code, 0)
        self.assertEqual([(company, root, runner) for _, company, root, runner, _ in calls], [("acme", self.repo, analyst)])
        self.assertIn("feedback=1", self.lines[-1])

    def test_desligada_pela_configuracao(self):
        self.write(intake={"feedback": False})
        calls, patcher = self.sweep_mock()
        with patcher:
            self.intake(FakeBoard())
        self.assertEqual(calls, [])
        self.assertIn("feedback=0", self.lines[-1])

    def test_falha_da_varredura_nao_para_os_cards(self):
        calls, patcher = self.sweep_mock(error=RuntimeError("forge down"))
        with patcher:
            self.assertEqual(self.intake(FakeBoard([issue("NN-1")])), 0)
        self.assertEqual(self.commands(), [("plan", "NN-1")])
        self.assertTrue(any("feedback: company=acme result=ERROR forge down" in line for line in self.lines))

    def test_limite_de_uso_na_varredura_vira_limit(self):
        _, patcher = self.sweep_mock(result={"limit": True, "distilled": 0})
        with patcher:
            self.assertEqual(self.intake(FakeBoard()), sdlc_intake.EXIT_LIMIT)

    def test_dry_run_passa_adiante(self):
        calls, patcher = self.sweep_mock()
        with patcher:
            self.intake(FakeBoard(), "--company", "acme", "--dry-run")
        self.assertTrue(calls[0][4])


class RepliesTest(IntakeCase):
    def test_resposta_por_comentario_retoma_o_card(self):
        self.card("NN-1", sr.NEEDS_INPUT, notice=50, stage="specify", question={"text": "Por pedido ou cliente?"})
        board = FakeBoard(comments={"NN-1": [
            comment(40, "@jarvis resposta antiga"),                       # antes do aviso da parada
            comment(50, f"{card_notify.MARKER} NN-1 parou em specify", author_id=BOT),
            comment(51, "Acho que é por cliente"),                        # conversa entre pessoas: sem o prefixo
            comment(52, "@jarvis por cliente"),
            comment(53, "@Jarvis: e vale só para pedidos novos")]})
        self.assertEqual(self.intake(board), 0)
        self.assertEqual(self.commands(), [("answer", "NN-1")])
        self.assertIn("--text=por cliente\ne vale só para pedidos novos", self.calls[0])
        self.assertIn("--by=João Lima", self.calls[0])
        self.assertEqual(sdlc_intake.load_state(self.sdlc_dir("NN-1"))["consumed"], ["52", "53"])
        self.calls.clear()
        self.intake(board)                                                # o mesmo comentário não é lido duas vezes
        self.assertEqual(self.calls, [])

    def test_sem_aviso_no_card_vale_o_horario_da_parada(self):
        self.card("NN-1", sr.NEEDS_INPUT, stage="specify")
        board = FakeBoard(comments={"NN-1": [comment(1, "@jarvis antes", created=BEFORE), comment(2, "@jarvis depois")]})
        self.intake(board)
        self.assertIn("--text=depois", self.calls[0])

    def test_o_aviso_do_proprio_fluxo_nunca_e_resposta(self):
        self.write(intake={"prefix": "[jarvis-sdlc]"})
        self.assertEqual(self.intake(FakeBoard()), 2)                     # prefixo igual ao marcador é recusado
        self.assertIsNone(sdlc_intake.command_text(comment(1, f"{card_notify.MARKER} NN-1 parou"), "@jarvis"))

    def test_prefixo_como_palavra_ou_como_mencao(self):
        self.assertEqual(sdlc_intake.command_text(comment(1, "@jarvis ok"), "@jarvis"), "ok")
        self.assertEqual(sdlc_intake.command_text(comment(1, "  @JARVIS, ok"), "@jarvis"), "ok")
        self.assertIsNone(sdlc_intake.command_text(comment(1, "@jarvisbot ok"), "@jarvis"))
        self.assertIsNone(sdlc_intake.command_text(comment(1, "fala com o @jarvis"), "@jarvis"))
        self.assertEqual(sdlc_intake.command_text(comment(1, "@Jarvis Bot ok", mention="@Jarvis Bot"), "@jarvis"), "ok")

    def test_quem_responde_pode_ser_limitado(self):
        self.write(intake={"responders": [MARIA]})
        self.card("NN-1", sr.NEEDS_INPUT, notice=50, stage="specify")
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis por pedido"),
                                             comment(52, "@jarvis por cliente", author_id=MARIA, author="Maria Souza")]})
        self.intake(board)
        self.assertIn("--text=por cliente", self.calls[0])
        self.assertIn("--by=Maria Souza", self.calls[0])

    def test_retomar_um_card_que_falhou(self):
        self.card("NN-1", sr.FAILED, notice=50, stage="execute", error="gate vermelho")
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis o que houve?"),
                                             comment(52, "@jarvis retomar")]})
        self.assertEqual(self.intake(board), 0)
        self.assertEqual(self.commands(), [("resume", "NN-1")])
        self.assertIn("resumed=1 ignored=1", self.lines[-1])

    def test_limite_de_uso_retoma_sem_comentario(self):
        self.card("NN-1", sr.FAILED, stage="execute", limit=True)
        self.assertEqual(self.intake(FakeBoard()), 0)
        self.assertEqual(self.commands(), [("resume", "NN-1")])

    def test_card_em_execucao_ou_terminado_fica_como_esta(self):
        folder = self.card("NN-1", sr.NEEDS_INPUT, notice=50)
        with open(os.path.join(folder, "run.lock"), "w") as f:
            f.write("1")
        self.card("NN-2", sr.DONE)
        self.card("NN-3", sr.RUNNING)
        board = FakeBoard(comments={k: [comment(50, "aviso"), comment(51, "@jarvis x")] for k in ("NN-1", "NN-2", "NN-3")})
        self.intake(board)
        self.assertEqual(self.calls, [])

    def test_desenvolvimento_terminado_segue_para_a_revisao(self):
        folder = self.card("NN-1", sr.NEEDS_INPUT, notice=50, stage="ci", command="run")

        def run(argv):
            self.calls.append(argv)
            if argv[0] == "answer":
                sr.save(folder, dict(sr.load(folder), status=sr.DONE, command="run"))
            return 0
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis prosseguir")]})
        with redirect_stderr(io.StringIO()):
            sdlc_intake.main(["--company", "acme"], run=run, client_for=lambda c: board, out=self.lines.append)
        self.assertEqual(self.commands(), [("answer", "NN-1"), ("review", "NN-1")])


class ApprovalTest(IntakeCase):
    def awaiting(self, **fields):
        return self.card("NN-1", sr.AWAITING_APPROVAL, notice=50, **fields)

    def test_ok_de_um_aprovador_aprova_e_desenvolve(self):
        self.awaiting()
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis ok", MARIA, "Maria Souza")]})
        self.assertEqual(self.intake(board), 0)
        self.assertEqual(self.commands(), [("approve", "NN-1"), ("run", "NN-1")])
        self.assertIn("--approver=Maria Souza", self.calls[0])
        self.assertIn("--reference=jira-comment:51", self.calls[0])
        self.assertIn("approved=1", self.lines[-1])

    def test_ok_de_quem_nao_e_aprovador_nao_conta_e_e_avisado_uma_vez(self):
        self.awaiting()
        # o nome de exibição igual ao de um aprovador não basta: vale a conta
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis ok", JOAO, "Maria Souza")]})
        self.assertEqual(self.intake(board), 0)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(board.added), 1)
        self.assertTrue(board.added[0][1].startswith(card_notify.MARKER))
        self.assertIn("não é aprovador", board.added[0][1])
        self.intake(board)
        self.assertEqual(len(board.added), 1)

    def test_conta_mapeada_para_um_nome_que_nao_e_aprovador_nao_aprova(self):
        self.write(intake={"approvers": {JOAO: "João Lima"}})   # sdlc.approvers só tem a Maria
        self.awaiting()
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis ok")]})
        self.intake(board)
        self.assertEqual(self.calls, [])

    def test_aprovacao_recusada_nao_inicia_o_desenvolvimento(self):
        self.awaiting()
        self.codes["approve"] = 1
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis ok", MARIA, "Maria Souza")]})
        self.intake(board)
        self.assertEqual(self.commands(), [("approve", "NN-1")])

    def test_aprovacao_pela_coluna_confere_quem_moveu_o_card(self):
        self.write(intake={"approval": "column"})
        self.awaiting()
        move = {"id": "900", "author": "Maria Souza", "author_id": MARIA, "created": AFTER,
                "items": [{"field": "status", "from": "Em andamento", "to": "Aprovado"}]}
        board = FakeBoard(history={"NN-1": [move]}, status="Aprovado",
                          comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis ok", MARIA, "Maria Souza")]})
        self.assertEqual(self.intake(board), 0)
        self.assertEqual(self.commands(), [("approve", "NN-1"), ("run", "NN-1")])
        self.assertIn("--reference=jira-changelog:900", self.calls[0])    # o comentário não aprova no modo coluna
        self.assertEqual(sdlc_intake.load_state(self.sdlc_dir("NN-1"))["moves"], ["900"])

    def test_coluna_movida_por_outra_pessoa_ou_antes_do_planejamento_nao_aprova(self):
        self.write(intake={"approval": "column"})
        self.awaiting()
        item = [{"field": "status", "from": "Backlog", "to": "Aprovado"}]
        other = {"id": "900", "author": "João Lima", "author_id": JOAO, "created": AFTER, "items": item}
        board = FakeBoard(history={"NN-1": [other]}, status="Aprovado")
        self.intake(board)
        self.assertEqual((self.calls, len(board.added)), ([], 1))
        self.intake(board)
        self.assertEqual(len(board.added), 1)                              # avisado uma vez só
        early = {"id": "901", "author": "Maria Souza", "author_id": MARIA, "created": BEFORE, "items": item}
        self.intake(FakeBoard(history={"NN-1": [early]}, status="Aprovado"))
        self.assertEqual(self.calls, [])
        self.intake(FakeBoard(history={"NN-1": [dict(early, created=AFTER)]}, status="Backlog"))   # saiu da coluna
        self.assertEqual(self.calls, [])

    def test_replanejar_descarta_a_aprovacao_e_planeja_de_novo(self):
        folder = self.awaiting()
        sr._write_json(os.path.join(folder, sr.APPROVAL_FILE), {"approver": "Maria Souza"})
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis replanejar")]})
        self.intake(board)
        self.assertEqual(self.calls[0][:2] + self.calls[0][-2:], ["plan", "NN-1", "--from", "constitution"])
        self.assertFalse(os.path.exists(os.path.join(folder, sr.APPROVAL_FILE)))

    def test_replanejar_nao_ocupa_a_vaga_de_um_card_novo(self):
        self.awaiting()
        board = FakeBoard([issue("NN-2")], comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis replanejar")]})
        self.assertEqual(self.intake(board), 0)                           # max_per_run = 1
        self.assertEqual(self.commands(), [("plan", "NN-1"), ("plan", "NN-2")])
        self.assertIn("picked=1 replanned=1", self.lines[-1])

    def test_card_aprovado_que_nao_estava_pronto_roda_de_novo_sem_nova_aprovacao(self):
        folder = self.awaiting(stop="card-not-ready")
        sr._write_json(os.path.join(folder, sr.APPROVAL_FILE), {"approver": "Maria Souza"})
        board = FakeBoard(comments={"NN-1": [comment(50, "aviso"), comment(51, "@jarvis retomar")]})
        self.intake(board)
        self.assertEqual(self.commands(), [("run", "NN-1")])


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.jira = []

    def make(self, cfg):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg, tool="claude")
        return ctx, sdlc_run.Orchestrator(ctx, agent=FakeTool(), gate=FakeGates(), acceptance=lambda c: False,
                                          jira=lambda c, status, comment=None: self.jira.append(status), out=lambda *_: None)

    def test_card_sai_da_coluna_de_coleta_so_na_primeira_vez(self):
        _, orch = self.make(config())
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(self.jira, ["picked"])
        orch.plan("constitution")
        self.assertEqual(self.jira, ["picked"])

    def test_aviso_no_card_ensina_a_responder_pelo_comentario(self):
        class Card:
            texts = []

            def add_comment(self, key, text):
                self.texts.append(text)
                return "77"
        cfg = config(intake={"enabled": True, "prefix": "@bot", "approval": "column"})
        ctx, _ = self.make(cfg)
        ctx.card_notices = True
        notice = sdlc_run.make_notice(ctx, client_factory=lambda company: Card())
        self.assertEqual(notice({"key": "NN-1", "status": sr.AWAITING_APPROVAL, "stage": None}), "77")
        self.assertIn('"Approved"', Card.texts[-1])
        self.assertEqual(notice({"key": "NN-1", "status": sr.NEEDS_INPUT, "stage": "specify", "question": {"text": "?"}}), "77")
        self.assertIn("`@bot`", Card.texts[-1])
        self.assertEqual(sdlc_intake.last_notice(self.dir), "77")

    def test_intake_e_um_comando_do_orquestrador(self):
        with mock.patch.object(sdlc_intake, "main", return_value=0) as main:
            self.assertEqual(sdlc_run.main(["intake", "--all", "--dry-run"]), 0)
        main.assert_called_once_with(["--all", "--dry-run"])


class CiTest(unittest.TestCase):
    def test_intake_no_runner_usa_o_repositorio_do_job(self):
        env = {"SDLC_COMMAND": "intake", "SDLC_COMPANY": "acme", "SDLC_ROOT": "/w/code"}
        request = sdlc_ci.read_request(env)
        self.assertEqual(request["key"], "")
        calls = []
        code, steps = sdlc_ci.execute(request, lambda argv: calls.append(argv) or 0)
        self.assertEqual(calls, [["intake", "--company", "acme", "--root", os.path.abspath("/w/code")]])
        self.assertEqual((code, steps), (0, [("intake", "-", 0)]))
        request = sdlc_ci.read_request(dict(env, SDLC_KEY="nn-7", SDLC_TOOL="codex"))
        sdlc_ci.execute(request, lambda argv: calls.append(argv) or 0)
        self.assertEqual(calls[-1][-4:], ["--key", "NN-7", "--tool", "codex"])

    def test_chave_invalida_continua_recusada(self):
        with self.assertRaises(sdlc_ci.CiError):
            sdlc_ci.read_request({"SDLC_COMMAND": "intake", "SDLC_COMPANY": "acme", "SDLC_KEY": "NN-1; rm -rf /"})
        with self.assertRaises(sdlc_ci.CiError):
            sdlc_ci.read_request({"SDLC_COMMAND": "plan", "SDLC_COMPANY": "acme"})


class JiraBoardTest(unittest.TestCase):
    """As operações novas do cliente do Jira, contra respostas da API em memória."""

    def client(self, routes):
        self.urls = []

        def opener(req, timeout=None):
            self.urls.append(req.full_url)
            for fragment, payload in routes:
                if fragment in req.full_url:
                    return FakeResponse(payload(req.full_url) if callable(payload) else payload)
            raise AssertionError(req.full_url)
        return jira_client.Client("https://acme.atlassian.net", "bot@acme.com", "t", opener)

    def test_quadro_pela_url_ou_pelo_numero(self):
        self.assertEqual(jira_client.board_id(BOARD), 7)
        self.assertEqual(jira_client.board_id("https://x/secure/RapidBoard.jspa?rapidView=12&view=detail"), 12)
        self.assertEqual(jira_client.board_id(" 33 "), 33)
        self.assertIsNone(jira_client.board_id("https://x/browse/NN-1"))

    def test_colunas_e_cards_do_quadro(self):
        def page(url):
            start = int(url.split("startAt=")[1].split("&")[0])
            total = 60
            return {"issues": [{"key": f"NN-{i}", "fields": {"summary": "s", "status": {"id": 10, "name": "Backlog"},
                                                             "assignee": {"accountId": BOT, "displayName": "Bot"}}}
                               for i in range(start, min(start + 50, total))]}
        client = self.client([("/configuration", {"columnConfig": {"columns": [
            {"name": "Backlog", "statuses": [{"id": "10"}, {"id": "11"}]}, {"name": "Feito", "statuses": []}]}}),
            ("/board/7/issue", page)])
        columns = client.board_columns(7)
        self.assertEqual(jira_client.column_statuses(columns, "backlog"), ["10", "11"])
        with self.assertRaises(jira_client.JiraError) as ctx:
            jira_client.column_statuses(columns, "Pronto")
        self.assertEqual(ctx.exception.code, 2)
        with self.assertRaises(jira_client.JiraError):
            jira_client.column_jql([], BOT)                 # coluna sem status mapeado: nenhum card pode estar nela
        issues = client.board_issues(7, jira_client.column_jql(["10", "11"], BOT))
        self.assertEqual(len(issues), 60)
        self.assertEqual(issues[0], {"key": "NN-0", "summary": "s", "status": "Backlog", "status_id": "10",
                                     "assignee": "Bot", "assignee_id": BOT})
        self.assertIn("jql=status%20in%20%2810%2C%2011%29%20AND%20assignee%20%3D%20%22acc-bot%22", self.urls[-1])

    def test_conta_de_uma_pessoa(self):
        client = self.client([("/myself", {"accountId": BOT, "displayName": "Bot"}),
                              ("query=maria", [{"accountId": MARIA, "accountType": "atlassian", "emailAddress": "maria@acme.com"}]),
                              ("query=ana", [{"accountId": "a1", "accountType": "atlassian"}, {"accountId": "a2", "accountType": "atlassian"}])])
        self.assertEqual(client.resolve_user("me"), BOT)
        self.assertEqual(client.resolve_user("maria@acme.com"), MARIA)
        self.assertEqual(client.resolve_user("712020:abc"), "712020:abc")
        with self.assertRaises(jira_client.JiraError):
            client.resolve_user("ana@acme.com")             # duas contas: nunca escolhe uma

    def test_historico_e_mencao_no_comentario(self):
        client = self.client([("/changelog", {"isLast": True, "values": [
            {"id": "900", "created": AFTER, "author": {"accountId": MARIA, "displayName": "Maria"},
             "items": [{"field": "status", "fromString": "Backlog", "toString": "Aprovado"}]}]}),
            ("/comment", {"total": 1, "comments": [{"id": "5", "created": AFTER, "author": {"accountId": JOAO, "displayName": "João"},
                                                    "body": {"type": "doc", "content": [{"type": "paragraph", "content": [
                                                        {"type": "mention", "attrs": {"id": BOT, "text": "@Jarvis Bot"}},
                                                        {"type": "text", "text": " ok"}]}]}}]})])
        history = client.changelog("NN-1")
        self.assertEqual(history[0]["items"], [{"field": "status", "from": "Backlog", "to": "Aprovado"}])
        self.assertEqual(sdlc_intake.approving_move(history, "aprovado", jira_client.parse_time(STOP))["id"], "900")
        found = client.comments("NN-1")[0]
        self.assertEqual((found["author_id"], found["text"], found["lead_mention"]), (JOAO, "@Jarvis Bot ok", "@Jarvis Bot"))
        self.assertEqual(sdlc_intake.command_text(found, "@jarvis"), "ok")


if __name__ == "__main__":
    unittest.main()
