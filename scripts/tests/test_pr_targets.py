"""Vários destinos de pull request (targets do agente de PR da empresa): um PR por branch de destino, com labels,
reviewers, rascunho e título de cada um; conflito conferido com cada base antes do push; o "ready" do CI respeita os
destinos que ficam sempre em rascunho."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import ci_status  # noqa: E402
import open_pr  # noqa: E402
import push_feature  # noqa: E402
from test_sdlc_pipeline import FakeResponse, git, write  # noqa: E402

TARGETS = [
    {"base": "qa", "labels": ["qa"], "reviewers": [], "team_reviewers": [], "draft": None, "title": None},
    {"base": "hml", "labels": ["hml"], "reviewers": ["ana"], "team_reviewers": ["hml-team"], "draft": False, "title": None},
    {"base": "main", "labels": [], "reviewers": [], "team_reviewers": [], "draft": True, "title": "[PRD] {title} ({key})"},
]


class Forge:
    """Forja falsa: cria um PR por POST /pulls (números 10, 11...), aceita labels; reviewers recusados quando pedido."""

    def __init__(self, refuse_reviewers=False):
        self.calls, self.refuse, self.next = [], refuse_reviewers, 10

    def __call__(self, req, timeout=None):
        url, method = req.full_url, req.get_method()
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        if url.endswith("/user"):
            return FakeResponse({"login": "acme-bot"})
        if url.endswith("/repos/acme/loja"):
            return FakeResponse({"permissions": {"push": True}})
        self.calls.append((method, url, body))
        if method == "GET":
            return FakeResponse([])
        if url.endswith("/requested_reviewers") and self.refuse:
            raise urllib.error.HTTPError(url, 422, "Review cannot be requested from pull request author", {},
                                         io.BytesIO(b'{"message": "Review cannot be requested from pull request author"}'))
        if url.endswith("/pulls"):
            self.next += 1
            return FakeResponse({"number": self.next, "html_url": f"https://github.com/acme/loja/pull/{self.next}",
                                 "draft": body["draft"], "head": {"sha": "abc"}, "node_id": f"N{self.next}"})
        return FakeResponse({})


class OpenAllTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        remote = os.path.join(self.tmp.name, "loja.git")
        subprocess.run(["git", "init", "--bare", "--quiet", "--initial-branch=main", remote], check=True)
        self.repo = os.path.join(self.tmp.name, "loja")
        subprocess.run(["git", "clone", "--quiet", remote, self.repo], check=True, capture_output=True)
        git(self.repo, "config", "user.email", "t@t")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "checkout", "--quiet", "-B", "main")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "chore: start")
        git(self.repo, "push", "--quiet", "-u", "origin", "main")
        git(self.repo, "remote", "set-head", "origin", "main")
        git(self.repo, "checkout", "--quiet", "-b", "feature/NN-1")
        write(os.path.join(self.repo, "b.txt"), "2\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "feat: b")
        git(self.repo, "push", "--quiet", "-u", "origin", "feature/NN-1")
        git(self.repo, "remote", "set-url", "origin", "https://github.com/acme/loja.git")
        self.block = {"pr": {"token": "t", "targets": TARGETS}}
        self.text = "# feat: b\n\n## What\n\nB.\n"

    def test_um_pull_request_por_destino(self):
        fake = Forge()
        found = open_pr.open_all(self.repo, self.block, "acme", "NN-1", self.text, opener=fake, env={}, draft=True)
        self.assertEqual([p["base"] for p in found], ["qa", "hml", "main"])
        posts = [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/pulls")]
        self.assertEqual([(b["base"], b["draft"], b["title"]) for _, _, b in posts],
                         [("qa", True, "feat: b"), ("hml", False, "feat: b"), ("main", True, "[PRD] feat: b (NN-1)")])
        self.assertTrue(all(b["head"] == "feature/NN-1" for _, _, b in posts))
        labels = [(c[1].rsplit("/", 2)[-2], c[2]) for c in fake.calls if c[1].endswith("/labels")]
        self.assertEqual(labels, [("11", {"labels": ["qa"]}), ("12", {"labels": ["hml"]})])
        reviewers = [c[2] for c in fake.calls if c[1].endswith("/requested_reviewers")]
        self.assertEqual(reviewers, [{"reviewers": ["ana"], "team_reviewers": ["hml-team"]}])
        self.assertTrue(found[2]["always_draft"])
        gets = [c[1] for c in fake.calls if c[0] == "GET"]
        self.assertTrue(all("base=" in u for u in gets))   # um PR por branch E destino

    def test_reviewer_recusado_vira_aviso(self):
        found = open_pr.open_all(self.repo, self.block, "acme", "NN-1", self.text, opener=Forge(refuse_reviewers=True), env={})
        self.assertEqual(len(found), 3)
        self.assertTrue(any("reviewers not requested" in w for w in found[1]["warnings"]))

    def test_sem_targets_um_so_para_a_base_padrao(self):
        fake = Forge()
        found = open_pr.open_all(self.repo, {"pr": {"token": "t"}}, "acme", "NN-1", self.text, opener=fake, env={})
        self.assertEqual([p["base"] for p in found], ["main"])

    def test_destino_igual_a_branch_da_feature_recusa(self):
        block = {"pr": {"token": "t", "targets": [dict(TARGETS[0], base="feature/NN-1")]}}
        with self.assertRaises(open_pr.PrError):
            open_pr.open_all(self.repo, block, "acme", "NN-1", self.text, opener=Forge(), env={})


class ReadyTest(unittest.TestCase):
    def test_pronto_menos_o_que_fica_sempre_em_rascunho(self):
        pulls = [{"number": 1, "draft": True, "node_id": "A", "html_url": "u1", "base": {"ref": "qa"}},
                 {"number": 2, "draft": True, "node_id": "B", "html_url": "u2", "base": {"ref": "main"}},
                 {"number": 3, "draft": False, "node_id": "C", "html_url": "u3", "base": {"ref": "hml"}}]
        marked = []

        def opener(req, timeout=None):
            url = req.full_url
            if url.endswith("/user"):
                return FakeResponse({"login": "acme-bot"})
            if url.endswith("/repos/acme/loja"):
                return FakeResponse({"permissions": {"push": True}})
            if url.endswith("/graphql"):
                marked.append(json.loads(req.data.decode("utf-8"))["variables"]["id"])
                return FakeResponse({"data": {}})
            return FakeResponse(pulls)

        forge = ci_status.Forge("github.com", "acme", "loja", "t", opener, "file", {"pr": {"targets": TARGETS}})
        self.assertEqual(ci_status.mark_ready(forge, "feature/NN-1"), ("READY", "u1"))
        self.assertEqual(marked, ["A"])
        marked.clear()
        only_prd = [p for p in pulls if p["number"] != 1]
        forge = ci_status.Forge("github.com", "acme", "loja", "t", lambda r, timeout=None: opener(r) if "/pulls" not in r.full_url else FakeResponse(only_prd),
                                "file", {"pr": {"targets": TARGETS}})
        self.assertEqual(ci_status.mark_ready(forge, "feature/NN-1")[0], "ALREADY")
        self.assertEqual(marked, [])


class ReadyWithoutBaseTest(unittest.TestCase):
    """Um destino sempre em rascunho sem base (pr.draft: true sem pr.base) é a branch padrão do remoto (2.19.1)."""

    PULLS = [{"number": 1, "draft": True, "node_id": "A", "html_url": "u1", "base": {"ref": "main"}},
             {"number": 2, "draft": True, "node_id": "B", "html_url": "u2", "base": {"ref": "qa"}}]

    def forge(self, marked):
        def opener(req, timeout=None):
            url = req.full_url
            if url.endswith("/user"):
                return FakeResponse({"login": "acme-bot"})
            if url.endswith("/repos/acme/loja"):
                return FakeResponse({"permissions": {"push": True}})
            if url.endswith("/graphql"):
                marked.append(json.loads(req.data.decode("utf-8"))["variables"]["id"])
                return FakeResponse({"data": {}})
            return FakeResponse(self.PULLS)
        block = {"pr": {"targets": [{"base": None, "draft": True}, {"base": "qa", "draft": None}]}}
        return ci_status.Forge("github.com", "acme", "loja", "t", opener, "file", block)

    def test_destino_sem_base_e_a_branch_padrao(self):
        self.assertEqual(ci_status.always_draft({"pr": {"targets": [{"base": None, "draft": True}]}}, "main"), ({"main"}, False))
        self.assertEqual(ci_status.always_draft({"pr": {"targets": [{"base": None, "draft": True}]}}), (set(), True))
        calls, urls = [], []
        self.assertEqual(ci_status.mark_ready(self.forge(calls), "feature/NN-1", "main", urls), ("READY", "u2"))
        self.assertEqual((calls, urls), (["B"], ["u2"]))

    def test_branch_padrao_desconhecida_nao_marca_nenhum(self):
        calls, urls = [], []
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ci_status.mark_ready(self.forge(calls), "feature/NN-1", None, urls)[0], "ALREADY")
        self.assertEqual((calls, urls), ([], []))
        self.assertIn("WARN", out.getvalue())

    def test_registro_dos_pull_requests_deixa_de_mostrar_rascunho(self):
        with tempfile.TemporaryDirectory() as plan:
            open_pr.write_prs(plan, "NN-1", [{"base": "main", "url": "u1", "draft": True, "always_draft": True},
                                             {"base": "qa", "url": "u2", "draft": True}])
            open_pr.mark_prs_ready(plan, ["u2"])
            self.assertEqual([r["draft"] for r in open_pr.read_prs(plan)], [True, False])
            open_pr.mark_prs_ready(os.path.join(plan, "nada"), ["u2"])   # sem registro: nada a fazer, sem erro


class PushEveryBaseTest(unittest.TestCase):
    """O conflito é conferido com cada base dos destinos: um conflito com HML para o push, mesmo sem conflito com QA."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.remote = os.path.join(self.tmp.name, "loja.git")
        subprocess.run(["git", "init", "--bare", "--quiet", "--initial-branch=main", self.remote], check=True)
        self.repo = os.path.join(self.tmp.name, "loja")
        subprocess.run(["git", "clone", "--quiet", self.remote, self.repo], check=True, capture_output=True)
        git(self.repo, "config", "user.email", "t@t")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "checkout", "--quiet", "-B", "main")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "chore: start")
        git(self.repo, "push", "--quiet", "-u", "origin", "main")
        for name, text in (("qa", None), ("hml", "hml mudou\n")):
            git(self.repo, "checkout", "--quiet", "-b", name, "main")
            if text:
                write(os.path.join(self.repo, "a.txt"), text)
                git(self.repo, "commit", "--quiet", "-am", f"chore: {name}")
            git(self.repo, "push", "--quiet", "-u", "origin", name)
        git(self.repo, "remote", "set-head", "origin", "main")
        git(self.repo, "checkout", "--quiet", "-b", "feature/NN-1", "main")
        write(os.path.join(self.repo, "a.txt"), "feature mudou\n")
        git(self.repo, "commit", "--quiet", "-am", "feat: a")
        self.plan = os.path.join(self.tmp.name, "Plan", "NN-1")
        os.makedirs(self.plan)
        with open(os.path.join(self.tmp.name, "pr.md"), "w", encoding="utf-8") as f:
            f.write("---\ntargets:\n  - base: qa\n  - base: hml\n---\nregras\n")
        self.cfg = os.path.join(self.tmp.name, "jarvis.config.json")
        write(self.cfg, json.dumps({"companies": [{"id": "acme", "name": "Acme", "custom_agents": {"pull_request": "pr.md"}}]}))

    def test_conflito_com_uma_das_bases(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg}), redirect_stdout(out):
            code = push_feature.main([self.plan, "--root", self.repo, "--no-chain", "--company", "acme", "--dry-run"])
        self.assertEqual(code, 5, out.getvalue())
        self.assertIn("result=CONFLICT base=origin/hml", out.getvalue())

    def test_base_explicita_vence(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg}), redirect_stdout(out):
            code = push_feature.main([self.plan, "--root", self.repo, "--no-chain", "--company", "acme", "--dry-run",
                                      "--base-branch", "qa"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("result=DRY_RUN", out.getvalue())


if __name__ == "__main__":
    unittest.main()
