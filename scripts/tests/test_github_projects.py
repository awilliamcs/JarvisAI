"""GitHub Projects como quadro do card: a configuração do quadro (objeto ou URL), o status lido da coluna, a mudança de
coluna pelo GraphQL, a issue fora do quadro (erro, nunca adicionada sozinha), coluna inexistente, permissão faltando,
GitHub Enterprise, o portão de aprovação pela coluna, o card_source e o setup. Nenhum teste usa a rede.

Run: python3 scripts/tests/test_github_projects.py -v   (standard library only)
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
for _p in (SCRIPTS, os.path.join(ROOT, "setups"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import card_ready  # noqa: E402
import card_source  # noqa: E402
import github_api  # noqa: E402
import github_issues_client as gic  # noqa: E402
import jarvis_company  # noqa: E402
from test_github_issues import TOKEN, FakeGitHubIssues, Response, write_config  # noqa: E402

BOARD = {"owner": "acme", "number": 5}
COLUMNS = {"picked": "Planning", "approved": "Ready", "in_progress": "In Progress", "in_review": "In Review", "done": "Done"}
OPTIONS = ["Todo", "Planning", "Ready", "In Progress", "In Review", "Done"]


class FakeBoard(FakeGitHubIssues):
    """A issue #7 de acme/orders e o quadro acme/projects/5; responde REST (pela classe mãe) e GraphQL."""

    def __init__(self, column="Ready", on_board=True, scopes_error=False, field="Status", **kw):
        super().__init__(**kw)
        self.column, self.on_board, self.scopes_error, self.field = column, on_board, scopes_error, field
        self.moves, self.graphql_urls = [], []

    def __call__(self, req, timeout=None):
        if not req.full_url.endswith("/graphql"):
            return super().__call__(req, timeout)
        body = json.loads(req.data.decode("utf-8"))
        query, var = body["query"], body["variables"]
        self.graphql_urls.append(req.full_url)
        self.calls.append(("POST", req.full_url, body, req.get_header("Authorization")))
        if self.scopes_error:
            return Response({"errors": [{"type": "INSUFFICIENT_SCOPES", "message": "Your token has not been granted "
                                         "the required scopes to execute this query."}]})
        if "projectItems" in query:
            nodes = [{"id": "ITEM_OTHER", "isArchived": False, "project": {"id": "P_OTHER", "number": 5,
                                                                            "owner": {"login": "outra"}},
                      "fieldValueByName": {"name": "Done"}}]
            if self.on_board:
                nodes.append({"id": "ITEM_7", "isArchived": False, "project": {"id": "P_5", "number": 5, "owner": {"login": "Acme"}},
                              "fieldValueByName": {"name": self.column} if self.column else None})
            return Response({"data": {"repository": {"issue": {"id": "I_7", "projectItems": {"nodes": nodes}}}}})
        if "repositoryOwner" in query:
            found = var["owner"].lower() == "acme" and var["number"] == 5
            return Response({"data": {"repositoryOwner": {"projectV2": {"id": "P_5", "title": "Roadmap", "closed": False}
                                                          if found else None}}})
        if "ProjectV2SingleSelectField" in query and "mutation" not in query:
            field = {"id": "F_STATUS", "name": "Status", "options": [{"id": f"O_{i}", "name": n} for i, n in enumerate(OPTIONS)]}
            return Response({"data": {"node": {"field": field if var["field"] == self.field else None}}})
        if "updateProjectV2ItemFieldValue" in query:
            self.moves.append(var)
            self.column = OPTIONS[int(var["option"].split("_")[1])]
            return Response({"data": {"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": var["item"]}}}})
        raise AssertionError(f"unexpected GraphQL query: {query[:80]}")


def client(fake, board=BOARD, statuses=COLUMNS, base=None):
    return gic.Client("acme/orders", TOKEN, base, None, fake, None, board, statuses)


class BoardConfigTest(unittest.TestCase):
    def test_quadro_por_objeto_ou_url(self):
        cases = {
            "https://github.com/orgs/acme/projects/5": {"owner": "acme", "number": 5, "status_field": "Status"},
            "https://ghe.acme.com/users/ana/projects/12/views/3?layout=board": {"owner": "ana", "number": 12, "status_field": "Status"},
            json.dumps(None): None,
        }
        for raw, expected in cases.items():
            self.assertEqual(gic.parse_board(raw), expected, raw)
        self.assertEqual(gic.parse_board({"number": "7", "status_field": "Fase"}), {"owner": "", "number": 7, "status_field": "Fase"})
        for empty in (None, {}, {"number": None}, {"number": ""}, {"number": 0}, {"number": "x"}, "not a board"):
            self.assertIsNone(gic.parse_board(empty), empty)

    def test_colunas_do_sdlc(self):
        block = {"github_status": {"approved": " Ready ", "done": "", "blocked": None, "in_review": False}}
        self.assertEqual(gic.board_statuses(block), {"approved": "Ready"})
        self.assertEqual(gic.board_statuses(None), {})

    def test_dono_padrao_e_o_dono_do_repositorio(self):
        self.assertEqual(client(FakeBoard(), board={"number": 5}).board["owner"], "acme")
        self.assertIsNone(client(FakeBoard(), board=None).board)


class BoardReadTest(unittest.TestCase):
    def test_status_e_a_coluna_do_quadro(self):
        fake = FakeBoard(column="In Review", labels=("jarvis:approved",))
        issue = client(fake).get_issue("GH-7")
        self.assertEqual(issue["status"], "In Review")
        self.assertEqual(issue["board"], {"project": "acme/projects/5", "on_board": True, "status": "In Review"})
        self.assertEqual(fake.graphql_urls, ["https://api.github.com/graphql"])

    def test_issue_fora_do_quadro(self):
        issue = client(FakeBoard(on_board=False)).get_issue("#7")
        self.assertEqual(issue["board"]["on_board"], False)
        self.assertEqual(issue["status"], "open")

    def test_sem_quadro_nao_chama_graphql(self):
        fake = FakeBoard()
        client(fake, board=None).get_issue("GH-7")
        self.assertEqual(fake.graphql_urls, [])

    def test_github_enterprise_usa_o_graphql_do_proprio_host(self):
        fake = FakeBoard()
        fake_rest = fake.__call__

        def opener(req, timeout=None):
            req.full_url = req.full_url.replace("https://ghe.acme.com/api/v3", "https://api.github.com") \
                if "/api/v3/" in req.full_url else req.full_url
            return fake_rest(req, timeout)
        client(opener, base="https://ghe.acme.com/api/v3").get_issue("GH-7")
        self.assertEqual(fake.graphql_urls, ["https://ghe.acme.com/api/graphql"])
        self.assertEqual(github_api.graphql_url_for("https://api.github.com"), "https://api.github.com/graphql")

    def test_sem_permissao_de_projects_a_issue_ainda_e_lida(self):
        issue = client(FakeBoard(scopes_error=True, labels=("jarvis:approved",))).get_issue("GH-7")
        self.assertEqual((issue["summary"], issue["status"]), ("Export orders", "jarvis:approved"))
        self.assertIn("Projects permission", issue["board"]["error"])
        self.assertNotIn(TOKEN, issue["board"]["error"])
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            client(FakeBoard(scopes_error=True)).set_status("GH-7", "in_progress")
        self.assertIn("Projects permission", str(ctx.exception))

    def test_descreve_o_quadro(self):
        info = client(FakeBoard()).describe_board()
        self.assertEqual((info["title"], info["field"], info["options"]), ("Roadmap", "Status", OPTIONS))
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            client(FakeBoard(), board={"owner": "acme", "number": 9}).describe_board()
        self.assertEqual(ctx.exception.code, 2)


class BoardMoveTest(unittest.TestCase):
    def test_move_a_coluna_pelo_graphql(self):
        fake = FakeBoard(column="Ready", labels=("bug",))
        self.assertEqual(client(fake).set_status("GH-7", "in_progress"), "moved")
        self.assertEqual(fake.moves, [{"project": "P_5", "item": "ITEM_7", "field": "F_STATUS", "option": "O_3"}])
        self.assertFalse([c for c in fake.calls if "/labels" in c[1]], "with a board the labels are not touched")

    def test_ja_na_coluna_nao_move(self):
        fake = FakeBoard(column="ready")
        self.assertEqual(client(fake).set_status("GH-7", "approved"), "already")
        self.assertEqual(fake.moves, [])

    def test_done_move_e_fecha(self):
        fake = FakeBoard(column="In Review")
        self.assertEqual(client(fake).set_status("GH-7", "done"), "moved")
        self.assertEqual(fake.moves[0]["option"], "O_5")
        self.assertIn(("PATCH", "https://api.github.com/repos/acme/orders/issues/7"), [(c[0], c[1]) for c in fake.calls])

    def test_issue_fora_do_quadro_e_erro_e_nunca_e_adicionada(self):
        fake = FakeBoard(on_board=False)
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            client(fake).set_status("GH-7", "in_progress")
        self.assertEqual(ctx.exception.code, 4)
        self.assertIn("never adds an existing issue", str(ctx.exception))
        self.assertEqual(fake.moves, [])
        self.assertFalse([c for c in fake.calls if "addProjectV2ItemById" in json.dumps(c[2] or {})])

    def test_coluna_inexistente_lista_as_do_quadro(self):
        fake = FakeBoard(column="Todo")
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            client(fake, statuses={"approved": "Aprovado"}).set_status("GH-7", "approved")
        self.assertEqual(ctx.exception.code, 4)
        self.assertIn("In Progress", str(ctx.exception))
        self.assertIn("github_status.approved", str(ctx.exception))

    def test_campo_de_status_inexistente(self):
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            client(FakeBoard(column="Todo", field="Fase")).set_status("GH-7", "approved")
        self.assertEqual(ctx.exception.code, 2)

    def test_status_sem_coluna(self):
        fake = FakeBoard()
        c = client(fake, statuses={"approved": "Ready"})
        self.assertFalse(c.handles("blocked"))
        self.assertTrue(c.handles("done"))
        self.assertTrue(c.handles("approved"))
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            c.set_status("GH-7", "blocked")
        self.assertEqual(ctx.exception.code, 4)
        self.assertEqual(fake.moves, [])

    def test_card_source_so_move_o_que_tem_coluna(self):
        fake = FakeBoard(column="Ready")
        block = {"github_status": {"in_progress": "In Progress"}, "github_labels": {"blocked": False, "in_review": False,
                                                                                    "approved": False, "in_progress": False}}
        c = client(fake, statuses=gic.board_statuses(block))
        self.assertIsNone(card_source.move("github", c, "GH-7", block, "blocked"))
        self.assertEqual(card_source.target_of("github", block, "in_progress"), "in_progress")
        self.assertEqual(card_source.move("github", c, "GH-7", block, "in_progress"), "moved")
        self.assertEqual(len(fake.moves), 1)


class BoardApprovalTest(unittest.TestCase):
    BLOCK = {"enabled": True, "approvers": ["Maria Souza"], "github_status": {"approved": "Ready"},
             "github_labels": {"approved": "jarvis:approved"}}

    def issue(self, column="Ready", on_board=True, labels=()):
        return client(FakeBoard(column=column, on_board=on_board, labels=labels)).get_issue("GH-7")

    def test_coluna_aprovada(self):
        self.assertEqual(card_ready.check_card(self.BLOCK, self.issue()), [])

    def test_outra_coluna_ou_fora_do_quadro(self):
        problems = card_ready.check_card(self.BLOCK, self.issue(column="Todo"))
        self.assertTrue(any("'Todo'" in p and "github_status.approved" in p for p in problems), problems)
        problems = card_ready.check_card(self.BLOCK, self.issue(on_board=False))
        self.assertTrue(any("not on the board" in p for p in problems), problems)

    def test_quadro_ilegivel_nao_deixa_pronto(self):
        issue = client(FakeBoard(scopes_error=True, labels=("jarvis:approved",))).get_issue("GH-7")
        problems = card_ready.check_card(self.BLOCK, issue)
        self.assertTrue(any("could not be read" in p for p in problems), problems)

    def test_com_quadro_o_rotulo_nao_conta(self):
        problems = card_ready.check_card(self.BLOCK, self.issue(column="Todo", labels=("jarvis:approved",)))
        self.assertTrue(problems)

    def test_coluna_nunca_aprova_sozinha(self):
        problems = card_ready.check(self.BLOCK, None, self.issue())
        self.assertTrue(any("approval" in p for p in problems), problems)


class BoardCompanyTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="jarvis-ghproj-")
        self.saved = {k: os.environ.pop(k, None) for k in ("JARVIS_GITHUB_TOKEN_ACME", "GITHUB_TOKEN", "GH_TOKEN")}

    def tearDown(self):
        for k, v in self.saved.items():
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(self.d, ignore_errors=True)

    def config(self, project):
        return write_config(self.d, [{"id": "acme", "tracker": "github",
                                      "github": {"repo": "acme/orders", "token": TOKEN, "project": project},
                                      "sdlc": {"github_status": {"approved": "Ready", "in_progress": "In Progress"}}}])

    def test_quadro_da_empresa_pela_url(self):
        path = self.config("https://github.com/orgs/acme/projects/5")
        comp = jarvis_company.resolve("acme", path)
        self.assertEqual(comp["github"]["project"], {"owner": "acme", "number": 5, "status_field": "Status"})
        self.assertIn("board acme/projects/5", jarvis_company.github_label(comp))
        c = gic.from_company("acme", path, statuses={"approved": "Ready"}, opener=FakeBoard())
        self.assertEqual((c.board_label(), c.statuses), ("acme/projects/5", {"approved": "Ready"}))

    def test_card_source_passa_as_colunas(self):
        path = self.config({"number": 5})
        block = card_ready.sdlc_block(jarvis_company.load(path)[1], "acme")
        _, c = card_source.client_for("acme", path, block=block)
        self.assertEqual((c.board["owner"], c.statuses["in_progress"]), ("acme", "In Progress"))

    def test_cli_board(self):
        path = self.config({"number": 5})
        saved = github_api._OPENER
        github_api._OPENER = SimpleNamespace(open=FakeBoard())
        try:
            out = io.StringIO()
            with redirect_stdout(out):
                code = gic.main(["--company", "acme", "--config", path, "board"])
        finally:
            github_api._OPENER = saved
        self.assertEqual(code, 0)
        self.assertIn("board=acme/projects/5 title=Roadmap field=Status", out.getvalue())


class SetupBoardTest(unittest.TestCase):
    def setUp(self):
        import setup
        self.setup = setup
        self.saved = github_api.graphql

    def tearDown(self):
        github_api.graphql = self.saved

    def test_teste_do_quadro(self):
        fake = FakeBoard()
        github_api.graphql = lambda host, token, query, variables=None, opener=None, timeout=30, url=None: \
            self.saved(host, token, query, variables, fake, timeout, url)
        ok, msg = self.setup.test_github_board("https://api.github.com", TOKEN, {"owner": "acme", "number": 5, "status_field": "Status"})
        self.assertTrue(ok, msg)
        self.assertIn("In Progress", msg)
        ok, msg = self.setup.test_github_board("https://api.github.com", TOKEN, {"owner": "acme", "number": 5, "status_field": "Fase"})
        self.assertFalse(ok)
        fake.scopes_error = True
        ok, msg = self.setup.test_github_board("https://api.github.com", TOKEN, {"owner": "acme", "number": 5, "status_field": "Status"})
        self.assertFalse(ok)
        self.assertIn("Projects permission", msg)

    def test_quadro_invalido_e_recusado(self):
        company = {"id": "acme", "tracker": "github", "github": {}}
        args = SimpleNamespace(github_repo="acme/orders", github_api_url=None, github_token=TOKEN, github_project="acme/5",
                               non_interactive=True, skip_test=True)
        self.assertFalse(self.setup.configure_github(company, args, True))

    def test_quadro_valido_e_gravado(self):
        company = {"id": "acme", "tracker": "github", "github": {"store_token": True}}
        args = SimpleNamespace(github_repo="acme/orders", github_api_url=None, github_token=TOKEN,
                               github_project="https://github.com/orgs/acme/projects/5", non_interactive=True, skip_test=True)
        saved = self.setup.persist_env
        self.setup.persist_env = lambda *a, **k: None
        try:
            self.assertTrue(self.setup.configure_github(company, args, True))
        finally:
            self.setup.persist_env = saved
        self.assertEqual(company["github"]["project"], {"owner": "acme", "number": 5, "status_field": None})


if __name__ == "__main__":
    unittest.main()
