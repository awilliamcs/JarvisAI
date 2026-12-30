"""Guardrails de conta do pull request (pr_settings.py, open_pr.verify_account): só o token da empresa, o login da conta
da empresa (pr.account) e os owners da empresa (pr.owners) - nunca o login do gh, nunca o token genérico fora de um runner."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import open_pr  # noqa: E402
import pr_settings  # noqa: E402
import push_feature  # noqa: E402
from test_sdlc_pipeline import FakeGitHub, git, write  # noqa: E402


class SettingsTest(unittest.TestCase):
    def test_pr_da_empresa_vence_o_sdlc_pr(self):
        cfg = {"companies": [{"id": "acme", "sdlc": {"branch": "sdlc/{key}", "pr": {"base": "develop", "draft": True, "token": "s"}},
                              "pr": {"base": "qa", "draft": None, "account": " Acme-Bot ", "owners": "Acme"}}]}
        block = pr_settings.effective_block(cfg, "ACME")
        self.assertEqual(block["branch"], "sdlc/{key}")
        self.assertEqual((block["pr"]["base"], block["pr"]["draft"], block["pr"]["token"]), ("qa", True, "s"))
        self.assertEqual((block["pr"]["account"], block["pr"]["owners"]), ("Acme-Bot", ["acme"]))
        self.assertNotIn("account", cfg["companies"][0]["sdlc"]["pr"])   # a configuração não é alterada

    def test_token_do_github_da_empresa_quando_o_pr_nao_tem(self):
        cfg = {"companies": [{"id": "acme", "github": {"token": "gh-da-empresa"}}]}
        self.assertEqual(pr_settings.merged_pr(cfg, "acme")["token"], "gh-da-empresa")
        pr = pr_settings.effective_block({}, "acme")["pr"]
        self.assertEqual((pr["owners"], pr["account"], pr["base"], pr["draft"], len(pr["targets"])), ([], None, None, None, 1))


class VerifyAccountTest(unittest.TestCase):
    def verify(self, block, fake, source="file", owner="acme"):
        return open_pr.verify_account("github.com", owner, "loja", "t", source, block, fake)

    def test_login_da_conta_da_empresa(self):
        self.assertEqual(self.verify({"pr": {"account": "jarvis-bot"}}, FakeGitHub()), "jarvis-bot")
        with self.assertRaises(open_pr.PrError) as ctx:
            self.verify({"pr": {"account": "acme-bot"}}, FakeGitHub(login="pessoal"))
        self.assertEqual(ctx.exception.result, "WRONG_ACCOUNT")
        self.assertIn("pessoal", str(ctx.exception))

    def test_sem_conta_configurada_o_token_precisa_poder_publicar(self):
        self.assertEqual(self.verify({}, FakeGitHub()), "jarvis-bot")
        with self.assertRaises(open_pr.PrError) as ctx:
            self.verify({}, FakeGitHub(push=False))
        self.assertEqual(ctx.exception.result, "WRONG_ACCOUNT")

    def test_owner_fora_da_empresa(self):
        fake = FakeGitHub()
        with self.assertRaises(open_pr.PrError) as ctx:
            self.verify({"pr": {"owners": ["acme"]}}, fake, owner="globex")
        self.assertEqual(ctx.exception.result, "WRONG_ACCOUNT")
        self.assertEqual(fake.account_calls, [])     # nem pergunta à forja

    def test_token_do_runner_nao_e_conferido_alem_do_owner(self):
        fake = FakeGitHub(login="github-actions")
        self.assertIsNone(self.verify({"pr": {"account": "acme-bot"}}, fake, source="runner"))
        self.assertEqual(fake.account_calls, [])


class OpenPrWrongAccountTest(unittest.TestCase):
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
        self.text = "# feat: b\n\n## What\n\nB.\n"

    def test_conta_errada_nada_e_enviado(self):
        fake = FakeGitHub(login="pessoal")
        block = {"pr": {"token": "t", "account": "acme-bot"}}
        with self.assertRaises(open_pr.PrError) as ctx:
            open_pr.open_pr(self.repo, block, "acme", "NN-1", self.text, opener=fake, env={})
        self.assertEqual(ctx.exception.result, "WRONG_ACCOUNT")
        self.assertEqual([c for c in fake.calls if c[0] != "GET"], [])   # nenhum POST/PATCH

    def test_conta_certa_abre_e_informa_a_conta(self):
        details = {}
        fake = FakeGitHub(login="acme-bot")
        result = open_pr.open_pr(self.repo, {"pr": {"token": "t", "account": "acme-bot"}}, "acme", "NN-1", self.text,
                                 opener=fake, env={}, details=details)
        self.assertEqual(result[0], "OPENED")
        self.assertEqual(details["account"], "acme-bot")

    def test_sem_token_da_empresa_nao_usa_o_generico_fora_de_ci(self):
        with self.assertRaises(open_pr.PrError) as ctx:
            open_pr.open_pr(self.repo, {}, "acme", "NN-1", self.text, opener=FakeGitHub(), env={"GITHUB_TOKEN": "g", "GH_TOKEN": "h"})
        self.assertEqual(ctx.exception.result, "NO_TOKEN")


class PushOwnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "loja")
        os.makedirs(self.repo)
        git(self.repo, "init", "--quiet", "--initial-branch=feature/NN-1")
        git(self.repo, "config", "user.email", "t@t")
        git(self.repo, "config", "user.name", "t")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "feat: a")
        git(self.repo, "remote", "add", "origin", "https://github.com/globex/loja.git")
        self.plan = os.path.join(self.tmp.name, "Plan", "NN-1")
        os.makedirs(self.plan)
        self.cfg = os.path.join(self.tmp.name, "jarvis.config.json")
        write(self.cfg, json.dumps({"companies": [{"id": "acme", "name": "Acme", "pr": {"owners": ["acme"]}}]}))

    def test_remoto_de_outro_owner_nao_publica(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg}), redirect_stdout(out):
            code = push_feature.main([self.plan, "--root", self.repo, "--no-chain", "--company", "acme", "--dry-run"])
        self.assertEqual(code, 6, out.getvalue())
        self.assertIn("result=WRONG_ACCOUNT", out.getvalue())
        self.assertIn("globex", out.getvalue())


if __name__ == "__main__":
    unittest.main()
