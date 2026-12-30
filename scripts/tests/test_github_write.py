"""Criar e atualizar issue: o corpo enviado, a issue nova no quadro da empresa (e o erro do quadro sem desfazer a
issue), rótulos adicionados e removidos um a um (os de status ficam), estado, pull request recusado, outro repositório
só no mesmo GitHub, e a CLI. Nenhum teste usa a rede.

Run: python3 scripts/tests/test_github_write.py -v   (standard library only)
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
for _p in (SCRIPTS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import github_api  # noqa: E402
import github_issues_client as gic  # noqa: E402
from test_github_issues import TOKEN, Response, write_config  # noqa: E402
from test_github_projects import BOARD, COLUMNS, FakeBoard  # noqa: E402


class FakeWrite(FakeBoard):
    """FakeBoard que também cria issues (#41), aceita PATCH parcial e adiciona ao quadro."""

    def __init__(self, add_fails=False, **kw):
        super().__init__(**kw)
        self.add_fails, self.created, self.added, self.patches = add_fails, [], [], []

    def __call__(self, req, timeout=None):
        method, url = req.get_method(), req.full_url
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        if url.endswith("/graphql") and "addProjectV2ItemById" in body["query"]:
            self.calls.append(("POST", url, body, req.get_header("Authorization")))
            if self.add_fails:
                return Response({"errors": [{"type": "FORBIDDEN", "message": "Resource not accessible by integration"}]})
            self.added.append(body["variables"])
            return Response({"data": {"addProjectV2ItemById": {"item": {"id": "ITEM_41"}}}})
        if method == "POST" and url.endswith("/issues"):
            self.calls.append((method, url, body, req.get_header("Authorization")))
            self.created.append((url, body))
            repo = url.split("/repos/", 1)[1].rsplit("/issues", 1)[0]
            return Response({"number": 41, "node_id": "I_41", "html_url": f"https://github.com/{repo}/issues/41"})
        if method == "PATCH" and url.endswith("/issues/7"):
            self.calls.append((method, url, body, req.get_header("Authorization")))
            self.patches.append(body)
            self.state = body.get("state", self.state)
            return Response(self.issue())
        return super().__call__(req, timeout)


def client(fake, board=BOARD):
    return gic.Client("acme/orders", TOKEN, None, None, fake, None, board, COLUMNS)


class CreateTest(unittest.TestCase):
    def test_cria_e_adiciona_ao_quadro(self):
        fake = FakeWrite()
        made = client(fake).create_issue("Export orders", "## Acceptance criteria\n- [ ] csv", ["feature"], ["ana"])
        self.assertEqual(fake.created, [("https://api.github.com/repos/acme/orders/issues",
                                         {"title": "Export orders", "body": "## Acceptance criteria\n- [ ] csv",
                                          "labels": ["feature"], "assignees": ["ana"]})])
        self.assertEqual(fake.added, [{"project": "P_5", "content": "I_41"}])
        self.assertEqual((made["key"], made["reference"], made["board"], made["board_error"]),
                         ("GH-41", "acme/orders#41", "acme/projects/5", None))

    def test_sem_quadro_ou_no_board_nao_chama_graphql(self):
        for c, board in ((client(FakeWrite(), board=None), True), (client(FakeWrite()), False)):
            made = c.create_issue("T", board=board)
            self.assertIsNone(made["board"])
            self.assertEqual(c._open.graphql_urls, [])
            self.assertEqual(c._open.added, [])

    def test_falha_no_quadro_nao_desfaz_a_issue(self):
        fake = FakeWrite(add_fails=True)
        made = client(fake).create_issue("T")
        self.assertEqual(made["key"], "GH-41")
        self.assertIn("Projects permission", made["board_error"])
        self.assertEqual(len(fake.created), 1)

    def test_titulo_obrigatorio(self):
        fake = FakeWrite()
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            client(fake).create_issue("  ")
        self.assertEqual(ctx.exception.code, 2)
        self.assertEqual(fake.calls, [])


class UpdateTest(unittest.TestCase):
    def test_atualiza_so_o_que_foi_pedido(self):
        fake = FakeWrite(labels=("bug", "jarvis:in-progress"))
        changes = client(fake, board=None).update_issue("GH-7", title="New title", body="new body",
                                                        add_labels=["feature", "BUG"], remove_labels=["bug", "absent"])
        self.assertEqual(fake.patches, [{"title": "New title", "body": "new body"}])
        self.assertEqual(changes, ["body", "title", "labels+", "labels-"])
        self.assertEqual(sorted(fake.labels), ["feature", "jarvis:in-progress"])

    def test_estado_e_responsaveis(self):
        fake = FakeWrite()
        self.assertEqual(client(fake).update_issue("GH-7", state="closed", assignees=[]), ["assignees", "state"])
        self.assertEqual(fake.patches, [{"assignees": [], "state": "closed", "state_reason": "completed"}])
        self.assertEqual(client(fake).update_issue("GH-7", state="closed"), [])
        with self.assertRaises(gic.GitHubIssuesError):
            client(fake).update_issue("GH-7", state="merged")
        with self.assertRaises(gic.GitHubIssuesError):
            client(fake).update_issue("GH-7", title=" ")

    def test_pull_request_e_recusado(self):
        fake = FakeWrite()
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            client(fake).update_issue("#8", title="x")
        self.assertIn("pull request", str(ctx.exception))
        self.assertEqual(fake.patches, [])


class CompanyWriteTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="jarvis-ghwrite-")
        self.saved = os.environ.pop("JARVIS_GITHUB_TOKEN_ACME", None)
        self.path = write_config(self.d, [{"id": "acme", "tracker": "github",
                                           "github": {"repo": "acme/orders", "token": TOKEN, "project": {"number": 5}}}])
        self.opener = github_api._OPENER

    def tearDown(self):
        github_api._OPENER = self.opener
        if self.saved is not None:
            os.environ["JARVIS_GITHUB_TOKEN_ACME"] = self.saved
        shutil.rmtree(self.d, ignore_errors=True)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gic.main(["--company", "acme", "--config", self.path, *argv])
        return code, out.getvalue(), err.getvalue()

    def test_outro_repositorio_so_no_mesmo_github(self):
        self.assertEqual(gic.from_company("acme", self.path, repo="acme/infra").repo, "acme/infra")
        self.assertEqual(gic.from_company("acme", self.path, repo="https://github.com/acme/web.git").repo, "acme/web")
        for bad in ("https://ghe.outra.com/outra/app", "not a repo"):
            with self.assertRaises(gic.GitHubIssuesError) as ctx:
                gic.from_company("acme", self.path, repo=bad)
            self.assertEqual(ctx.exception.code, 2)

    def test_cli_create_e_update(self):
        fake = FakeWrite()
        github_api._OPENER = SimpleNamespace(open=fake)
        body = os.path.join(self.d, "body.md")
        with open(body, "w", encoding="utf-8") as f:
            f.write("## Acceptance criteria\n- [ ] ok")
        code, out, _ = self.run_cli("create", "--title", "Export", "--body-file", body, "--labels", "a, b", "--repo", "acme/infra")
        self.assertEqual(code, 0)
        self.assertIn("result=CREATED key=GH-41 reference=acme/infra#41", out)
        self.assertIn("board=acme/projects/5", out)
        self.assertEqual(fake.created[0][1]["labels"], ["a", "b"])
        code, out, _ = self.run_cli("update", "GH-7", "--state", "closed")
        self.assertEqual((code, out.strip()), (0, "result=UPDATED changed=state"))

    def test_cli_create_avisa_quando_o_quadro_falha(self):
        github_api._OPENER = SimpleNamespace(open=FakeWrite(add_fails=True))
        code, out, err = self.run_cli("create", "--title", "Export")
        self.assertEqual(code, 3)
        self.assertIn("result=CREATED key=GH-41", out)
        self.assertIn("was created, but not added to the board", err)


if __name__ == "__main__":
    unittest.main()
