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


class PushAccountTest(unittest.TestCase):
    """O push prova a conta com que o git entra (2.19.1): o token da empresa no https, o login da chave no ssh."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "loja")
        os.makedirs(self.repo)
        git(self.repo, "init", "--quiet", "--initial-branch=feature/NN-1")
        git(self.repo, "remote", "add", "origin", "https://github.com/acme/loja.git")
        self.cfg = os.path.join(self.tmp.name, "jarvis.config.json")
        self.args = mock.Mock(company="acme", config=None)

    def account(self, pr, url=None, opener=None, run=None, env=None):
        write(self.cfg, json.dumps({"companies": [{"id": "acme", "name": "Acme", "pr": pr}]}))
        if url:
            git(self.repo, "remote", "set-url", "origin", url)
        kwargs = {"run": run} if run else {}
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg}):
            return push_feature._push_account(self.args, self.repo, "origin", env if env is not None else {},
                                              opener, **kwargs)

    def ssh(self, greeting):
        def run(argv, **kw):
            self.assertEqual(argv[0], "ssh")
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr=greeting)
        return run

    def test_token_de_outra_conta_nao_publica(self):
        env, error, _ = self.account({"token": "t", "account": "acme-bot"}, opener=FakeGitHub(login="pessoal"))
        self.assertIsNone(env)
        self.assertIn("pessoal", error)

    def test_token_da_conta_da_empresa_e_o_unico_com_que_o_git_entra(self):
        env, error, note = self.account({"token": "t", "account": "acme-bot"}, opener=FakeGitHub(login="acme-bot"))
        self.assertEqual((error, note), (None, None))
        keys = {env[k]: env[k.replace("KEY", "VALUE")] for k in env if k.startswith("GIT_CONFIG_KEY_")}
        self.assertEqual(keys["credential.helper"], "")
        self.assertTrue(keys["http.https://github.com/.extraheader"].startswith("AUTHORIZATION: basic "))
        self.assertNotIn("t", [v for k, v in env.items() if k != "GIT_CONFIG_COUNT"])   # o token nunca em claro
        headers = [env[k.replace("KEY", "VALUE")] for k in sorted(env) if env[k] == "http.https://github.com/.extraheader"]
        self.assertEqual(headers[0], "")   # zera o cabeçalho de um checkout antes do da empresa

    def test_git_entra_so_com_o_cabecalho_da_empresa(self):
        env = dict(os.environ, **push_feature._token_env("github.com", "t", {}))
        git(self.repo, "config", "http.https://github.com/.extraheader", "AUTHORIZATION: basic outro")
        out = subprocess.run(["git", "-C", self.repo, "config", "--get-all", "http.https://github.com/.extraheader"],
                             capture_output=True, text=True, env=env).stdout.splitlines()
        self.assertEqual(out[-1].startswith("AUTHORIZATION: basic "), True)
        self.assertNotIn("AUTHORIZATION: basic outro", out[out.index(""):] if "" in out else out)

    def test_soma_as_configuracoes_que_ja_existem_no_ambiente(self):
        env = push_feature._token_env("github.com", "t", {"GIT_CONFIG_COUNT": "1"})
        self.assertEqual(env["GIT_CONFIG_COUNT"], "4")
        self.assertIn("GIT_CONFIG_KEY_1", env)
        self.assertNotIn("GIT_CONFIG_KEY_0", env)

    def test_conta_configurada_sem_token_nao_publica(self):
        env, error, _ = self.account({"account": "acme-bot"})
        self.assertIsNone(env)
        self.assertIn("acme-bot", error)

    def test_sem_conta_e_sem_token_publica_com_aviso(self):
        self.assertEqual(self.account({})[:2], (None, None))
        self.assertIn("pr.account", self.account({})[2])

    def test_token_do_runner_nao_e_conferido(self):
        fake = FakeGitHub(login="github-actions")
        result = self.account({"account": "acme-bot"}, opener=fake, env={"CI": "true", "GITHUB_TOKEN": "g"})
        self.assertEqual(result, (None, None, None))
        self.assertEqual(fake.account_calls, [])

    def test_chave_ssh_de_outra_conta_nao_publica(self):
        url = "git@github.com:acme/loja.git"
        _, error, _ = self.account({"account": "acme-bot"}, url=url, run=self.ssh("Hi pessoal! You've successfully authenticated"))
        self.assertIn("pessoal", error)
        self.assertEqual(self.account({"account": "acme-bot"}, url=url,
                                      run=self.ssh("Hi acme-bot! You've successfully authenticated")), (None, None, None))

    def test_chave_ssh_que_nao_se_identifica_nao_publica(self):
        _, error, _ = self.account({"account": "acme-bot"}, url="ssh://git@github.com/acme/loja.git",
                                   run=self.ssh("Permission denied (publickey)."))
        self.assertIn("cannot identify", error)

    def test_remoto_fora_do_github_nao_e_conferido(self):
        self.assertEqual(self.account({"account": "acme-bot"}, url="https://gitlab.com/acme/loja.git"), (None, None, None))

    def test_o_push_para_com_conta_errada(self):
        git(self.repo, "config", "user.email", "t@t")
        git(self.repo, "config", "user.name", "t")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "feat: a")
        plan = os.path.join(self.tmp.name, "Plan", "NN-1")
        os.makedirs(plan)
        write(self.cfg, json.dumps({"companies": [{"id": "acme", "name": "Acme", "pr": {"account": "acme-bot"}}]}))
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg}), redirect_stdout(out):
            code = push_feature.main([plan, "--root", self.repo, "--no-chain", "--company", "acme", "--dry-run"])
        self.assertEqual(code, 6, out.getvalue())
        self.assertIn("result=WRONG_ACCOUNT", out.getvalue())


if __name__ == "__main__":
    unittest.main()
