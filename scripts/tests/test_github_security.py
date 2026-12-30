"""Segurança das chamadas ao GitHub: só https, redirecionamento para outro host ou para http recusado (o token iria
junto), e segredos mascarados nas referências e nas mensagens de erro. Nenhum teste usa a rede.

Run: python3 scripts/tests/test_github_security.py -v   (standard library only)
"""

import io
import os
import shutil
import sys
import tempfile
import unittest
import urllib.request
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
for _p in (SCRIPTS, os.path.join(ROOT, "setups"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import github_api  # noqa: E402
import github_issues_client as gic  # noqa: E402
from test_github_issues import TOKEN, FakeGitHubIssues, http_error, write_config  # noqa: E402

PAT = "github_pat_11ABCDEFG0123456789_abcdefghijklmnop"


class Never:
    """Opener que falha o teste se for chamado: a recusa tem que vir antes de qualquer requisição."""

    def __init__(self):
        self.calls = 0

    def __call__(self, req, timeout=None):
        self.calls += 1
        raise AssertionError(f"unexpected request to {req.full_url}")


class HttpsTest(unittest.TestCase):
    def test_endereco_sem_https_e_recusado_antes_da_requisicao(self):
        never = Never()
        for base in ("http://ghe.acme.com/api/v3", "ftp://x", "", "ghe.acme.com/api/v3"):
            with self.assertRaises(github_api.GitHubApiError) as ctx:
                github_api.request(base, TOKEN, "GET", "/user", opener=never)
            self.assertIn("must be https", str(ctx.exception))
        self.assertEqual(never.calls, 0)

    def test_https_segue_normal(self):
        fake = FakeGitHubIssues()
        github_api.request("https://api.github.com", TOKEN, "GET", "/repos/acme/orders/issues/7", opener=fake)
        self.assertEqual(len(fake.calls), 1)


class RedirectTest(unittest.TestCase):
    def setUp(self):
        self.handler = github_api._SameHostRedirect()
        self.req = urllib.request.Request("https://api.github.com/repos/acme/orders/issues/7")
        self.req.add_header("Authorization", "Bearer " + TOKEN)

    def follow(self, newurl):
        return self.handler.redirect_request(self.req, io.BytesIO(b""), 302, "Found", {}, newurl)

    def test_mesmo_host_em_https_e_seguido(self):
        new = self.follow("https://api.github.com/repositories/1/issues/7")
        self.assertEqual(new.full_url, "https://api.github.com/repositories/1/issues/7")
        new = self.follow("/repositories/1/issues/7")
        self.assertEqual(new.full_url, "https://api.github.com/repositories/1/issues/7")

    def test_outro_host_ou_http_e_recusado(self):
        for target in ("https://evil.example/collect", "http://api.github.com/repos/acme/orders/issues/7",
                       "https://api.github.com.evil.example/x"):
            with self.assertRaises(github_api.RedirectRefused):
                self.follow(target)

    def test_recusa_vira_erro_claro_sem_o_token(self):
        def opener(req, timeout=None):
            raise github_api.RedirectRefused("GitHub redirected api.github.com/x to https://evil.example: refused")
        with self.assertRaises(github_api.GitHubApiError) as ctx:
            github_api.request("https://api.github.com", TOKEN, "GET", "/x", opener=opener)
        self.assertIn("refused on GET /x", str(ctx.exception))
        self.assertNotIn(TOKEN, str(ctx.exception))

    def test_opener_padrao_usa_o_redirecionamento_seguro(self):
        kinds = [type(h) for h in github_api._OPENER.handlers]
        self.assertIn(github_api._SameHostRedirect, kinds)
        self.assertNotIn(urllib.request.HTTPRedirectHandler, kinds)


class RedactTest(unittest.TestCase):
    def test_mascara_credenciais_parametros_e_tokens(self):
        cases = {
            f"https://user:{TOKEN}@github.com/acme/orders/issues/7": "https://***@github.com/acme/orders/issues/7",
            "https://github.com/acme/orders/issues/7?access_token=abc&tab=x": "https://github.com/acme/orders/issues/7?access_token=***&tab=x",
            f"token {PAT} expired": "token *** expired",
            "ghp_abcdefghijklmnopqrstuvwxyz0123456789 and gho_abcdefgh12345678": "*** and ***",
            "nothing secret here": "nothing secret here",
        }
        for raw, expected in cases.items():
            self.assertEqual(github_api.redact(raw), expected, raw)

    def test_erro_da_api_mascara_o_corpo_devolvido(self):
        fake = FakeGitHubIssues()
        fake.fail["/issues/7"] = (422, f'{{"message":"bad token {PAT}"}}', {})
        with self.assertRaises(github_api.GitHubApiError) as ctx:
            github_api.request("https://api.github.com", TOKEN, "GET", "/repos/acme/orders/issues/7", opener=fake)
        self.assertNotIn(PAT, str(ctx.exception))
        self.assertNotIn(PAT, ctx.exception.detail)

    def test_referencia_com_credencial_e_entendida_e_mascarada(self):
        ref = f"https://x-access-token:{TOKEN}@github.com/acme/orders/issues/7?token=abc"
        self.assertEqual(gic.parse_ref(ref), {"number": 7, "repo": "acme/orders", "host": "github.com", "form": "url"})
        found = gic.find_refs(f"implement {ref} please")
        self.assertEqual(len(found), 1)
        self.assertNotIn(TOKEN, found[0])
        self.assertEqual(gic.parse_ref(found[0])["number"], 7)

    def test_mensagem_do_cliente_nunca_mostra_o_token(self):
        client = gic.Client("acme/orders", TOKEN, opener=FakeGitHubIssues())
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            client.number(f"https://u:{TOKEN}@github.com/outra/app/issues/1")
        self.assertNotIn(TOKEN, str(ctx.exception))


class CompanyHttpsTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="jarvis-ghsec-")
        self.saved = os.environ.pop("JARVIS_GITHUB_TOKEN_ACME", None)

    def tearDown(self):
        if self.saved is not None:
            os.environ["JARVIS_GITHUB_TOKEN_ACME"] = self.saved
        shutil.rmtree(self.d, ignore_errors=True)

    def test_api_url_sem_https_e_configuracao_invalida(self):
        path = write_config(self.d, [{"id": "acme", "tracker": "github",
                                      "github": {"repo": "acme/orders", "api_url": "http://ghe.acme.com/api/v3", "token": TOKEN}}])
        never = Never()
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            gic.from_company("acme", path, opener=never).get_issue("GH-7")
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("must be https", str(ctx.exception))
        self.assertEqual(never.calls, 0)

    def test_url_de_outro_host_com_token_nao_vaza(self):
        path = write_config(self.d, [{"id": "acme", "tracker": "github", "github": {"repo": "acme/orders", "token": TOKEN}}])
        with self.assertRaises(gic.GitHubIssuesError) as ctx:
            gic.from_company("acme", path, ref=f"https://bob:{PAT}@ghe.outra.com/outra/app/issues/1")
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("ghe.outra.com", str(ctx.exception))
        self.assertNotIn(PAT, str(ctx.exception))

    def test_setup_recusa_api_sem_https(self):
        import setup
        company = {"id": "acme", "tracker": "github", "github": {}}
        args = SimpleNamespace(github_repo="acme/orders", github_api_url="http://ghe.acme.com/api/v3", github_token=TOKEN,
                               non_interactive=True, skip_test=True)
        self.assertFalse(setup.configure_github(company, args, True))


if __name__ == "__main__":
    unittest.main()
