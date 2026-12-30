"""pr_feedback.py: comentários de pessoas nas pull requests do fluxo -> lições, candidatos de eval e sugestões para o
guidelines.md da memória do projeto. GitHub falso: nenhum teste sai da máquina."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import open_pr  # noqa: E402
import pr_feedback as pf  # noqa: E402

PR_URL = "https://github.com/acme/shop/pull/7"


class Answer:
    def __init__(self, data):
        self.raw = json.dumps(data).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.raw


class FakeGitHub:
    """Answers GET /repos/acme/shop/<path> from a dict; records the paths asked for."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, req, timeout=None):
        url = urllib.parse.urlparse(req.full_url)
        path = url.path.replace("/repos/acme/shop", "", 1)
        page = int(dict(urllib.parse.parse_qsl(url.query)).get("page", "1"))
        self.calls.append((req.get_method(), path, page, req.get_header("Authorization")))
        data = self.routes.get(path, [])
        if isinstance(data, list):
            data = data[(page - 1) * pf.PAGE: page * pf.PAGE]
        return Answer(data)


def routes(merged=True, inline=None, reviews=None, general=None, commits=None):
    human = {"login": "ana", "type": "User"}
    return {
        "/pulls/7": {"number": 7, "state": "closed" if merged else "open", "created_at": "2026-01-02T10:00:00Z",
                     "merged_at": "2026-01-03T10:00:00Z" if merged else None, "closed_at": "2026-01-03T10:00:00Z" if merged else None},
        "/pulls/7/comments": inline if inline is not None else [
            {"id": 11, "user": human, "body": "This swallows the error: the caller never knows the export failed.",
             "path": "orders/export.py", "line": 42, "html_url": PR_URL + "#discussion_r11", "created_at": "2026-01-02T11:00:00Z",
             "author_association": "MEMBER"},
            {"id": 12, "user": {"login": "lint-bot[bot]", "type": "Bot"}, "body": "style", "path": "a.py", "line": 1},
            {"id": 13, "user": human, "body": "Use the token sk_live_51HxAbcdefghijkl to try it", "path": "orders/export.py",
             "line": 50, "html_url": PR_URL + "#discussion_r13", "created_at": "2026-01-02T12:00:00Z"}],
        "/pulls/7/reviews": reviews if reviews is not None else [
            {"id": 21, "user": human, "state": "CHANGES_REQUESTED", "body": "We always name the logger after the module.",
             "html_url": PR_URL + "#pullrequestreview-21", "submitted_at": "2026-01-02T11:30:00Z"},
            {"id": 22, "user": human, "state": "APPROVED", "body": ""}],
        "/issues/7/comments": general if general is not None else [
            {"id": 31, "user": human, "body": open_pr.COMMENT_MARKER + "\n### Agent review - round 1\nNo findings."},
            {"id": 32, "user": human, "body": "### Agent review - round 2\n\nNo findings."},
            {"id": 33, "user": human, "body": "Nice work!", "html_url": PR_URL + "#issuecomment-33", "created_at": "2026-01-03T09:00:00Z"}],
        "/pulls/7/commits": commits if commits is not None else [
            {"commit": {"committer": {"date": "2026-01-02T09:00:00Z"}}},
            {"commit": {"committer": {"date": "2026-01-02T13:00:00Z"}}}],
    }


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-prfb-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.project = os.path.join(self.tmp, "artifacts", "shop")
        self.plan = os.path.join(self.project, "Plan", "NN-1")
        open_pr.write_prs(self.plan, "NN-1", [{"base": "main", "url": PR_URL, "number": 7, "draft": False, "result": "OPENED"}])
        self.block = {"pr": {"token": "ghp_company"}}

    def collect(self, fake, block=None, env=None):
        return pf.collect(self.plan, "NN-1", block or self.block, "acme", opener=fake, env=env or {})


class CollectTest(Base):
    def test_so_comentarios_de_pessoas_sem_autor_e_com_segredo_mascarado(self):
        fake = FakeGitHub(routes())
        result, data = self.collect(fake)
        self.assertEqual(result, "COLLECTED")
        pr = data["pull_requests"][0]
        ids = [c["id"] for c in pr["comments"]]
        self.assertEqual(ids, ["inline-11", "review-21", "inline-13", "general-33"])  # bots, Jarvis and the empty review out
        self.assertEqual((pr["state"], pr["final"], pr["rework_commits"]), ("merged", True, 1))
        first = pr["comments"][0]
        self.assertEqual((first["path"], first["line"], first["status"]), ("orders/export.py", 42, "new"))
        self.assertNotIn("ana", json.dumps(data))
        self.assertNotIn("sk_live_51HxAbcdefghijkl", json.dumps(data))
        self.assertTrue(all(auth == "Bearer ghp_company" for _, _, _, auth in fake.calls))
        self.assertTrue(os.path.isfile(os.path.join(self.plan, pf.FEEDBACK_FILE)))

    def test_paginacao(self):
        many = [{"id": i, "user": {"login": "ana", "type": "User"}, "body": f"comment {i}", "html_url": f"u{i}",
                 "created_at": "2026-01-02T11:00:00Z"} for i in range(150)]
        _, data = self.collect(FakeGitHub(routes(general=many)))
        self.assertEqual(sum(1 for c in data["pull_requests"][0]["comments"] if c["kind"] == "general"), 150)

    def test_sem_token_da_empresa_nao_usa_outro(self):
        result, data = self.collect(FakeGitHub(routes()), block={"pr": {}}, env={"GITHUB_TOKEN": "ghp_other"})
        self.assertEqual((result, data), ("OFF", None))

    def test_repositorio_de_outra_empresa_e_recusado(self):
        with self.assertRaises(open_pr.PrError):
            self.collect(FakeGitHub(routes()), block={"pr": {"token": "ghp_company", "owners": ["other-org"]}})

    def test_feature_sem_pull_request(self):
        os.remove(os.path.join(self.plan, open_pr.PRS_FILE))
        self.assertEqual(self.collect(FakeGitHub(routes())), ("NONE", None))

    def test_nova_coleta_mantem_o_que_ja_foi_destilado(self):
        self.collect(FakeGitHub(routes(merged=False)))
        pf.record(self.project, self.plan, "NN-1", [{"id": "general-33", "category": "praise"}])
        _, data = self.collect(FakeGitHub(routes()))
        by = {c["id"]: c for c in pf.all_comments(data)}
        self.assertEqual((by["general-33"]["status"], by["general-33"]["category"]), ("distilled", "praise"))
        self.assertEqual(by["inline-11"]["status"], "new")


class PendingTest(Base):
    def test_pendente_de_coleta_e_de_destilacao_so_com_arquivos_locais(self):
        plan_root = os.path.join(self.project, "Plan")
        self.assertEqual(pf.pending(plan_root), {"collect": ["NN-1"], "distill": []})
        self.collect(FakeGitHub(routes(merged=False)))
        self.assertEqual(pf.pending(plan_root), {"collect": ["NN-1"], "distill": [("NN-1", 4)]})
        self.collect(FakeGitHub(routes()))
        pf.record(self.project, self.plan, "NN-1", [{"id": i, "category": "nit"} for i in ("inline-11", "review-21", "inline-13", "general-33")])
        self.assertEqual(pf.pending(plan_root), {"collect": [], "distill": []})


class RecordTest(Base):
    def setUp(self):
        super().setUp()
        self.collect(FakeGitHub(routes()))

    def test_defeito_e_convencao_viram_licao_sugestao_e_candidato(self):
        counts = pf.record(self.project, self.plan, "NN-1", [
            {"id": "inline-11", "category": "defect", "lesson": "An export never swallows an error: it raises or returns it to the caller"},
            {"id": "review-21", "category": "convention", "lesson": "The logger of a module is named after the module",
             "guideline": "Name every logger after its module (`logging.getLogger(__name__)`)."},
            {"id": "inline-13", "category": "question"},
            {"id": "general-33", "category": "praise"}])
        self.assertEqual((counts["lessons"], counts["suggestions"], counts["marked"], counts["failed"]), (2, 1, 4, []))
        with open(os.path.join(self.project, "lessons.json"), encoding="utf-8") as f:
            lessons = json.load(f)["lessons"]
        self.assertEqual([(lesson["signal"], lesson["features"], lesson["evidence"]) for lesson in lessons][0],
                         ("human_review", ["NN-1"], [PR_URL + "#discussion_r11"]))
        suggestions = pf.read_suggestions(self.project)
        self.assertEqual([(s["id"], s["status"], s["feature"]) for s in suggestions], [("G-001", "pending", "NN-1")])
        self.assertEqual(counts["candidates"], 2)
        import evals_run
        self.assertEqual({c["signal"] for c in evals_run.read_candidates(self.project)}, {"human_review"})
        self.assertEqual(pf.pending(os.path.join(self.project, "Plan"))["distill"], [])

    def test_analise_invalida_nao_grava_nada(self):
        for items, problem in (([{"id": "x-1", "category": "nit"}], "is not a collected comment"),
                               ([{"id": "inline-11", "category": "bug"}], "category"),
                               ([{"id": "inline-11", "category": "defect", "lesson": "fix"}], "needs the lesson")):
            with self.assertRaises(pf.FeedbackError) as ctx:
                pf.record(self.project, self.plan, "NN-1", items)
            self.assertIn(problem, str(ctx.exception))
        self.assertFalse(os.path.exists(os.path.join(self.project, "lessons.json")))

    def test_cli_sugestoes(self):
        pf.record(self.project, self.plan, "NN-1", [{"id": "review-21", "category": "convention",
                                                     "lesson": "The logger of a module is named after the module",
                                                     "guideline": "Name every logger after its module."}])
        base = ["--base", os.path.dirname(self.project), "--project", "shop"]
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.assertEqual(pf.main(["suggestion", "G-001", "--status", "applied"] + base), 0)
            self.assertEqual(pf.main(["suggestions", "--json"] + base), 0)
        self.assertIn("result=OK G-001=applied", out.getvalue())
        self.assertEqual(pf.read_suggestions(self.project)[0]["status"], "applied")


class SweepTest(Base):
    """A varredura agendada do jarvis-sdlc: coleta, destila com o modelo mais barato e deixa a sugestão pendente."""

    def setUp(self):
        super().setUp()
        import jarvis_paths as jp
        self.paths = jp.Paths(os.path.join(self.tmp, "artifacts"), "shop")
        self.prompts, self.lines = [], []

    def analyst(self, items):
        """Um analista falso que grava a análise, como o agente faz, e devolve o registro do agent_driver."""
        def runner(prompt, cwd, dirs):
            self.prompts.append((prompt, cwd, dirs))
            pf.record(self.project, self.plan, "NN-1", items)
            return {"ok": True, "limit": False, "model": "haiku"}
        return runner

    def test_coleta_destila_e_deixa_a_sugestao_pendente(self):
        items = [{"id": "inline-11", "category": "defect", "lesson": "An export never swallows an error: it raises it"},
                 {"id": "review-21", "category": "convention", "lesson": "The logger of a module is named after the module",
                  "guideline": "Name every logger after its module."},
                 {"id": "inline-13", "category": "question"}, {"id": "general-33", "category": "praise"}]
        counts = pf.sweep(self.paths, "acme", self.block, "/repo/shop", self.analyst(items), self.lines.append,
                          opener=FakeGitHub(routes()), env={})
        self.assertEqual((counts["collected"], counts["distilled"], counts["failed"]), (1, 1, 0))
        prompt, cwd, dirs = self.prompts[0]
        self.assertIn("# PR feedback analyst", prompt)
        self.assertNotIn("model: haiku", prompt)   # the frontmatter stays out
        self.assertIn("ID_Task: NN-1", prompt)
        self.assertEqual((cwd, dirs), ("/repo/shop", [self.project]))
        self.assertEqual(pf.read_suggestions(self.project)[0]["status"], "pending")
        # merged and distilled: the next execution has nothing to do and calls nobody
        counts = pf.sweep(self.paths, "acme", self.block, "/repo/shop", self.analyst([]), self.lines.append,
                          opener=FakeGitHub(routes()), env={})
        self.assertEqual((counts["collected"], counts["distilled"], len(self.prompts)), (0, 0, 1))

    def test_analista_que_nao_registrou_fica_incompleto(self):
        counts = pf.sweep(self.paths, "acme", self.block, "/repo", lambda p, c, d: {"ok": True}, self.lines.append,
                          opener=FakeGitHub(routes()), env={})
        self.assertEqual((counts["distilled"], counts["failed"]), (0, 1))
        self.assertIn("distill=INCOMPLETE", self.lines[-1])

    def test_sem_token_e_dry_run_nao_chamam_o_modelo(self):
        counts = pf.sweep(self.paths, "acme", {"pr": {}}, "/repo", self.analyst([]), self.lines.append,
                          opener=FakeGitHub(routes()), env={"GITHUB_TOKEN": "ghp_other"})
        self.assertTrue(counts["off"])
        fake = FakeGitHub(routes())
        pf.sweep(self.paths, "acme", self.block, "/repo", self.analyst([]), self.lines.append, dry_run=True, opener=fake, env={})
        self.assertEqual((self.prompts, fake.calls), ([], []))

    def test_limite_de_uso_para_a_varredura(self):
        counts = pf.sweep(self.paths, "acme", self.block, "/repo", lambda p, c, d: {"ok": False, "limit": True},
                          self.lines.append, opener=FakeGitHub(routes()), env={})
        self.assertTrue(counts["limit"])

    def test_modelo_mais_barato_salvo_o_configurado(self):
        import agent_driver
        cfg = {"agents": {"tools": {"claude": {"models": {"default": "opus"}},
                                    "codex": {"models": {"default": "gpt-5"}}}}}
        run = pf.analyst_cfg(cfg)
        self.assertEqual(agent_driver.model_for(agent_driver.tool_config(run, "claude"), pf.ANALYST_ROLE), "haiku")
        self.assertEqual(agent_driver.model_for(agent_driver.tool_config(run, "codex"), pf.ANALYST_ROLE), "gpt-5")
        self.assertEqual(cfg["agents"]["tools"]["claude"]["models"], {"default": "opus"})   # the person's config is kept
        cfg["agents"]["tools"]["claude"]["models"]["pr-feedback"] = "sonnet"
        run = pf.analyst_cfg(cfg)
        self.assertEqual(agent_driver.model_for(agent_driver.tool_config(run, "claude"), pf.ANALYST_ROLE), "sonnet")
        self.assertEqual(agent_driver.model_for(agent_driver.tool_config(pf.analyst_cfg({}), "claude"), pf.ANALYST_ROLE), "haiku")


if __name__ == "__main__":
    unittest.main()
