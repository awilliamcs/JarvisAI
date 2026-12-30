"""O jarvis-dev abre o pull request no fim da Entrega: `open_pr.py check` diz se o PR vale para a feature (pr.enabled,
remote do GitHub, agente de PR válido); com ele ligado, pull-request.md é obrigatório na Entrega; os PRs abertos vão
para Plan/<ID_Task>/pull-requests.json, que o painel lê."""

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import delivery_prepare  # noqa: E402
import open_pr  # noqa: E402
import stats  # noqa: E402
import validate_resume  # noqa: E402
from test_sdlc_pipeline import git, write  # noqa: E402


class Repo:
    """Repositório numa branch de feature, com o remote apontando para `url`."""

    def __init__(self, base, url="https://github.com/acme/loja.git"):
        self.path = os.path.join(base, "loja")
        os.makedirs(self.path)
        git(self.path, "init", "--quiet", "--initial-branch=main")
        git(self.path, "config", "user.email", "t@t")
        git(self.path, "config", "user.name", "t")
        write(os.path.join(self.path, "a.txt"), "1\n")
        git(self.path, "add", "-A")
        git(self.path, "commit", "--quiet", "-m", "chore: start")
        git(self.path, "checkout", "--quiet", "-b", "feature/NN-1")
        if url:
            git(self.path, "remote", "add", "origin", url)


class WantedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_github_liga(self):
        self.assertEqual(open_pr.wanted(Repo(self.tmp.name).path, {"pr": {}}), (True, ""))

    def test_pr_desligado_na_empresa(self):
        on, reason = open_pr.wanted(Repo(self.tmp.name).path, {"pr": {"enabled": False}})
        self.assertFalse(on)
        self.assertIn("pr.enabled", reason)

    def test_outra_forja_fica_de_fora(self):
        on, reason = open_pr.wanted(Repo(self.tmp.name, "https://gitlab.com/acme/loja.git").path, {"pr": {}})
        self.assertFalse(on)
        self.assertIn("not supported", reason)

    def test_sem_remote(self):
        on, reason = open_pr.wanted(Repo(self.tmp.name, None).path, {"pr": {}})
        self.assertFalse(on)
        self.assertIn("no remote", reason)

    def test_agente_quebrado_nunca_desliga_o_pr_em_silencio(self):
        block = {"pr": {"agent": {"name": "pr", "path": "x.md", "errors": ["targets[0]: base is required"]}}}
        with self.assertRaises(open_pr.PrError) as ctx:
            open_pr.wanted(Repo(self.tmp.name).path, block)
        self.assertEqual(ctx.exception.result, "AGENT_INVALID")


class CheckCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Repo(self.tmp.name).path
        write(os.path.join(self.tmp.name, "pr.md"), "---\ntargets:\n  - base: qa\n  - base: hml\n---\nregras\n")
        self.cfg = os.path.join(self.tmp.name, "jarvis.config.json")

    def run_check(self, company):
        write(self.cfg, json.dumps({"companies": [dict({"id": "acme", "name": "Acme"}, **company)]}))
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg}), redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = open_pr.main(["check", "NN-1", "--company", "acme", "--root", self.repo, "--base", self.tmp.name])
        return code, out.getvalue()

    def test_ligado_com_os_destinos_do_agente(self):
        code, out = self.run_check({"custom_agents": {"pull_request": "pr.md"}})
        self.assertEqual(code, 0, out)
        self.assertIn("result=ON bases=qa,hml agent=", out)

    def test_desligado_diz_o_motivo(self):
        code, out = self.run_check({"pr": {"enabled": False}})
        self.assertEqual(code, 0, out)
        self.assertIn("result=OFF reason=pr.enabled = false", out)

    def test_agente_que_nao_existe_para(self):
        code, out = self.run_check({"custom_agents": {"pull_request": "nao-existe.md"}})
        self.assertEqual(code, 3, out)
        self.assertIn("result=AGENT_INVALID", out)


class RecordTest(unittest.TestCase):
    def test_os_links_vao_para_o_painel(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = os.path.join(tmp, "Plan", "NN-1")
            found = [{"base": "qa", "url": "https://github.com/acme/loja/pull/11", "number": 11, "draft": True,
                      "always_draft": False, "result": "OPENED", "warnings": [], "head_sha": "abc"},
                     {"base": "main", "url": "https://github.com/acme/loja/pull/12", "number": 12, "draft": True,
                      "always_draft": True, "result": "OPENED", "warnings": []}]
            open_pr.write_prs(plan, "NN-1", found)
            rows = open_pr.read_prs(plan)
            self.assertEqual([r["number"] for r in rows], [11, 12])
            self.assertNotIn("head_sha", rows[0])
            self.assertEqual(stats.pull_requests_of(tmp, "NN-1"), rows)
            self.assertEqual(stats.pull_requests_of(tmp, "NN-2"), [])

    def test_a_revisao_das_pessoas_vai_junto(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = os.path.join(tmp, "Plan", "NN-1")
            url = "https://github.com/acme/loja/pull/11"
            open_pr.write_prs(plan, "NN-1", [{"base": "main", "url": url, "number": 11, "result": "OPENED"}])
            with open(os.path.join(plan, "pr-feedback.json"), "w", encoding="utf-8") as f:
                json.dump({"pull_requests": [{"url": url, "state": "merged", "rework_commits": 2, "comments": [
                    {"id": "inline-1", "status": "distilled", "category": "defect"},
                    {"id": "general-2", "status": "distilled", "category": "praise"},
                    {"id": "review-3", "status": "new"}]}]}, f)
            self.assertEqual(stats.pull_requests_of(tmp, "NN-1")[0]["review"],
                             {"state": "merged", "comments": 3, "learned": 1, "rework_commits": 2})


class MandatoryTextTest(unittest.TestCase):
    """Com o PR ligado, a seleção da Entrega só decide sobre decisions.md."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Repo(self.tmp.name).path
        self.cfg = os.path.join(self.tmp.name, "jarvis.config.json")
        write(self.cfg, json.dumps({"companies": [{"id": "acme", "name": "Acme"}]}))
        self.env = mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg})
        self.env.start()
        self.addCleanup(self.env.stop)

    def args(self, **kw):
        return argparse.Namespace(**dict({"company": "acme", "root": self.repo, "config": None}, **kw))

    def test_motivo_quando_ligado(self):
        self.assertIn("opens the pull request", validate_resume.pr_mandatory(self.args()))

    def test_sem_empresa_nada_muda(self):
        self.assertIsNone(validate_resume.pr_mandatory(self.args(company=None)))

    def test_desligado_na_empresa(self):
        write(self.cfg, json.dumps({"companies": [{"id": "acme", "name": "Acme", "pr": {"enabled": False}}]}))
        self.assertIsNone(validate_resume.pr_mandatory(self.args()))

    def test_gate_recusa_selecao_sem_pr(self):
        resume = os.path.join(self.tmp.name, "art", "loja", "Resume", "NN-1")
        os.makedirs(resume)
        os.makedirs(os.path.join(self.tmp.name, "art", "loja", "Plan", "NN-1"))
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = validate_resume.main([resume, "--docs", "decisions", "--no-chain", "--company", "acme", "--root", self.repo])
        self.assertEqual(code, 1)
        self.assertIn("pull-request.md: mandatory", out.getvalue())

    def test_preparo_recusa_selecao_sem_pr(self):
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = delivery_prepare.main(["NN-1", "--docs", "decisions", "--company", "acme", "--root", self.repo,
                                          "--base", os.path.join(self.tmp.name, "art")])
        self.assertEqual(code, 2)
        self.assertIn("pull-request.md is mandatory", err.getvalue())


if __name__ == "__main__":
    unittest.main()
