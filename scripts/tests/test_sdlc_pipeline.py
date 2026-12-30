"""jarvis-sdlc, peças da esteira: credenciais por provedor (assinaturas por prioridade, depois as chaves de API),
sincronização dos artefatos por git, branch e pull request do card, mensagens de início e fim no Slack e a ligação
de tudo isso no orquestrador. Git de verdade em repositórios temporários; Slack, GitHub e a LLM são falsos."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import agent_driver  # noqa: E402
import agent_pool  # noqa: E402
import artifacts_sync  # noqa: E402
import open_pr  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
import slack_notify  # noqa: E402
from test_sdlc import CARD, FakeGates, FakeResponse, FakeTool, config  # noqa: E402


def git(cwd, *argv):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    out = subprocess.run(["git", "-C", cwd] + list(argv), capture_output=True, text=True, encoding="utf-8", env=env)
    if out.returncode != 0:
        raise AssertionError(f"git {' '.join(argv)}: {out.stderr}")
    return out.stdout.strip()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


DEEPSEEK = {"driver": "claude", "api_key_env": "ANTHROPIC_AUTH_TOKEN",
            "env": {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic"}}


def pool_config(order=("claude", "codex", "gemini", "deepseek"), **agents):
    """claude (assinatura + chave), codex (só chave), gemini pelo antigravity (só chave), deepseek pelo claude (só chave)."""
    block = {"default": None, "order": list(order), "tools": {
        "claude": {"subscription": "sub-claude", "api_key": "key-claude"},
        "codex": {"api_key": "key-codex"},
        "gemini": {"driver": "antigravity", "api_key": "key-gemini"},
        "deepseek": dict(DEEPSEEK, api_key="key-deepseek"),
    }}
    block.update(agents)
    return {"agents": block}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class PoolTest(unittest.TestCase):
    def pool(self, cfg, env=None):
        self.clock = Clock()
        return agent_pool.Pool(cfg, env=env if env is not None else {}, clock=self.clock)

    def drain(self, pool):
        """Ids na ordem de uso, marcando cada credencial como no limite."""
        seen = []
        while True:
            lease = pool.acquire()
            if lease is None:
                return seen
            seen.append(lease.id)
            pool.mark_limited(lease)

    def test_assinaturas_por_prioridade_depois_as_chaves_na_mesma_ordem(self):
        cfg = pool_config()
        cfg["agents"]["tools"]["copilot"] = {"subscription": "sub-copilot"}
        cfg["agents"]["order"].insert(2, "copilot")
        self.assertEqual(self.drain(self.pool(cfg)), [
            "claude-subscription", "copilot-subscription",
            "claude-api_key", "codex-api_key", "gemini-api_key", "deepseek-api_key"])

    def test_nunca_troca_contas_do_mesmo_provedor(self):
        ids = [c[0] + "-" + c[2] for c in self.pool(pool_config()).candidates()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual([i for i in ids if i.startswith("claude-")], ["claude-subscription", "claude-api_key"])

    def test_cada_credencial_na_variavel_da_sua_ferramenta_e_so_ela(self):
        env = {"PATH": "x", "ANTHROPIC_API_KEY": "herdada", "CLAUDE_CODE_OAUTH_TOKEN": "herdado", "CODEX_API_KEY": "herdada",
               "JARVIS_AGENT_CLAUDE_SUBSCRIPTION": "s", "JARVIS_AGENT_DEEPSEEK_API_KEY": "d", "AGENT_KEYS": "{}"}
        pool = self.pool(pool_config(), env=env)
        lease = pool.acquire()
        self.assertEqual(lease.env["CLAUDE_CODE_OAUTH_TOKEN"], "sub-claude")
        for gone in ("ANTHROPIC_API_KEY", "CODEX_API_KEY", "JARVIS_AGENT_CLAUDE_SUBSCRIPTION", "JARVIS_AGENT_DEEPSEEK_API_KEY",
                     "AGENT_KEYS"):
            self.assertNotIn(gone, lease.env)  # o código do repositório que a etapa roda não lê nenhuma outra chave
        self.assertEqual(lease.env["PATH"], "x")
        pool.mark_limited(lease)
        lease = pool.acquire()
        self.assertEqual((lease.id, lease.env["ANTHROPIC_API_KEY"]), ("claude-api_key", "key-claude"))
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", lease.env)  # o token teria outra precedência

    def test_deepseek_pelo_claude_com_a_url_dele_e_sem_o_token_do_claude(self):
        pool = self.pool(pool_config(order=["deepseek"]), env={"CLAUDE_CODE_OAUTH_TOKEN": "herdado"})
        lease = pool.acquire()
        self.assertEqual((lease.id, lease.driver), ("deepseek-api_key", "claude"))
        self.assertEqual(lease.env["ANTHROPIC_AUTH_TOKEN"], "key-deepseek")
        self.assertEqual(lease.env["ANTHROPIC_BASE_URL"], "https://api.deepseek.com/anthropic")
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", lease.env)

    def test_gemini_pelo_antigravity_na_variavel_do_gemini(self):
        lease = self.pool(pool_config(order=["gemini"])).acquire()
        self.assertEqual((lease.id, lease.driver, lease.env["GEMINI_API_KEY"]), ("gemini-api_key", "antigravity", "key-gemini"))

    def test_sem_nada_configurado_usa_o_login_da_maquina_como_assinatura(self):
        cfg = {"agents": {"order": ["claude", "codex", "deepseek"], "tools": {"deepseek": dict(DEEPSEEK)}}}
        pool = self.pool(cfg, env={"X": "1", "ANTHROPIC_API_KEY": "da-maquina", "CODEX_API_KEY": "da-maquina"})
        self.assertEqual([c[0] + "-" + c[2] for c in pool.candidates()], ["claude-ambient", "codex-ambient"])  # deepseek: só chave
        lease = pool.acquire()
        self.assertEqual(lease.env.get("ANTHROPIC_API_KEY"), "da-maquina")  # o login da máquina é da própria ferramenta
        self.assertNotIn("CODEX_API_KEY", lease.env)                        # e só dela

    def test_limite_expira_e_a_assinatura_volta_antes_das_chaves(self):
        pool = self.pool(pool_config(cooldown_s=600))
        lease = pool.acquire()
        pool.mark_limited(lease)
        self.assertEqual(pool.acquire().id, "claude-api_key")
        self.clock.now += 601
        self.assertEqual(pool.acquire().id, "claude-subscription")

    def test_lista_antiga_de_tokens_e_recusada_com_o_caminho_novo(self):
        cfg = {"agents": {"tools": {"claude": {"credentials": ["t1", "t2"]}}}}
        with self.assertRaises(agent_driver.DriverError) as e:
            self.pool(cfg).acquire()
        self.assertIn("agents.tools.claude.subscription", str(e.exception))

    def test_ferramenta_sem_variavel_de_assinatura_nao_recebe_segredo(self):
        cfg = {"agents": {"default": "codex", "tools": {"codex": {"subscription": "c1"}}}}
        with self.assertRaises(agent_driver.DriverError):
            self.pool(cfg).acquire()

    def test_credenciais_pelas_variaveis_do_runner(self):
        env = {"JARVIS_AGENT_CLAUDE_SUBSCRIPTION": "s", "JARVIS_AGENT_CLAUDE_API_KEY": "k"}
        self.assertEqual(agent_pool.secret_of({}, "claude", "subscription", env), "s")
        self.assertEqual(agent_pool.secret_of({}, "claude", "api_key", env), "k")
        cfg = {"agents": {"tools": {"claude": {"subscription": "arquivo"}}}}
        self.assertEqual(agent_pool.secret_of(cfg, "claude", "subscription", env), "arquivo")  # o arquivo vence

    def test_segredo_nunca_aparece_no_estado_nem_na_representacao(self):
        pool = self.pool(pool_config())
        lease = pool.acquire()
        dump = json.dumps(pool.status()) + repr(lease)
        for secret in ("sub-claude", "key-claude", "key-codex", "key-gemini", "key-deepseek"):
            self.assertNotIn(secret, dump)
        self.assertEqual([r["id"] for r in pool.status()][:2], ["claude-subscription", "claude-api_key"])

    def test_ferramentas_a_instalar_no_runner(self):
        self.assertEqual(agent_pool.drivers(pool_config()), ["claude", "codex", "antigravity"])
        self.assertEqual(agent_pool.drivers(pool_config(), first="codex"), ["codex", "claude", "antigravity"])
        self.assertEqual(agent_pool.drivers({}), ["claude"])

    def test_run_with_pool_troca_no_limite_e_registra_provedor_e_tipo(self):
        pool = self.pool(pool_config(order=["claude", "codex"]))
        seen = []

        def runner(provider, prompt, env=None, **kw):
            seen.append(env.get("CLAUDE_CODE_OAUTH_TOKEN") or env.get("ANTHROPIC_API_KEY") or env.get("CODEX_API_KEY"))
            return {"ok": len(seen) == 3, "limit": len(seen) < 3, "tool": provider}
        run = agent_pool.run_with_pool(pool, "p", runner=runner)
        self.assertEqual(seen, ["sub-claude", "key-claude", "key-codex"])
        self.assertEqual((run["ok"], run["provider"], run["credential"], run["credential_kind"]),
                         (True, "codex", "codex-api_key", "api_key"))
        self.assertEqual(run["tried"], ["claude-subscription", "claude-api_key", "codex-api_key"])

    def test_run_with_pool_esgotado(self):
        pool = self.pool(pool_config(order=["claude"]))
        run = agent_pool.run_with_pool(pool, "p", runner=lambda p, prompt, env=None, **kw: {"ok": False, "limit": True})
        self.assertEqual((run["ok"], run["limit"], run["credential"], run["tried"]),
                         (False, True, None, ["claude-subscription", "claude-api_key"]))


class DriverProviderTest(unittest.TestCase):
    def test_provedor_roda_pela_ferramenta_e_custo_de_outra_api_nao_vale(self):
        cfg = pool_config()
        out = json.dumps({"result": "ok", "total_cost_usd": 1.5, "usage": {"input_tokens": 10, "output_tokens": 2}})
        calls = []

        def popen(argv, **kw):
            calls.append((argv, kw["env"]))
            return type("P", (), {"returncode": 0, "stdout": out, "stderr": ""})()
        run = agent_driver.run("deepseek", "p", cfg=cfg, popen=popen, env={"PATH": "x"})
        self.assertEqual((run["tool"], run["provider"], calls[0][0][0]), ("claude", "deepseek", "claude"))
        self.assertIsNone(run["usage"]["cost_usd"])           # o Claude Code mede pelo preço da Anthropic
        self.assertEqual(run["usage"]["input_tokens"], 10)     # os tokens continuam
        run = agent_driver.run("claude", "p", cfg=cfg, popen=popen, env={"PATH": "x"})
        self.assertEqual(run["usage"]["cost_usd"], 1.5)

    def test_provedores_aceitos_e_padrao_pela_ordem(self):
        cfg = pool_config(order=["codex", "claude"])
        self.assertIn("deepseek", agent_driver.providers(cfg))
        self.assertIn("gemini", agent_driver.providers(cfg))
        self.assertNotIn("gemini", agent_driver.providers({}))
        self.assertEqual(agent_driver.default_tool(cfg), "codex")
        self.assertEqual(agent_driver.default_tool({"agents": {"default": "claude", "order": ["codex"]}}), "claude")


class ArtifactsSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.remote = os.path.join(self.tmp.name, "artifacts.git")
        subprocess.run(["git", "init", "--bare", "--quiet", self.remote], check=True)
        self.a, self.b = os.path.join(self.tmp.name, "runner-a", "art"), os.path.join(self.tmp.name, "runner-b", "art")

    def test_sem_repositorio_nao_faz_nada(self):
        self.assertEqual(artifacts_sync.pull("", self.a), "NO_REPO")
        self.assertEqual(artifacts_sync.push(None, self.a), "NO_REPO")
        self.assertFalse(os.path.exists(self.a))

    def test_clone_recognized_through_another_form_of_the_same_path(self):
        """git answers with the long form of the path; the folder may come in another form (the short 8.3 name on
        Windows, a link on Linux and macOS). It is the same folder: `push` must not refuse it as if it were not a clone."""
        self.assertEqual(artifacts_sync.pull(self.remote, self.a), "CLONED")
        other = None
        if os.name == "nt":
            import ctypes
            buf = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.kernel32.GetShortPathNameW(self.a, buf, 1024) and buf.value.lower() != self.a.lower():
                other = buf.value
        if other is None:
            link = os.path.join(self.tmp.name, "link-to-a")
            try:
                os.symlink(self.a, link, target_is_directory=True)
                other = link
            except (OSError, NotImplementedError):
                self.skipTest("no other form of the same path on this machine (no 8.3 name, no permission to link)")
        self.assertTrue(artifacts_sync.is_clone(other))
        self.assertEqual(artifacts_sync.push(self.remote, other), "UP_TO_DATE")
        self.assertFalse(artifacts_sync.is_clone(self.tmp.name))  # the folder above the clone is not the clone

    def test_um_runner_publica_e_o_outro_recebe(self):
        self.assertEqual(artifacts_sync.pull(self.remote, self.a), "CLONED")
        self.assertEqual(artifacts_sync.push(self.remote, self.a), "UP_TO_DATE")
        write(os.path.join(self.a, "Proj", "Plan", "NN-1", "spec.md"), "# spec\n")
        write(os.path.join(self.a, "Proj", "Plan", "NN-1", "sdlc", "result.json"), "{}\n")
        write(os.path.join(self.a, "Proj", "Plan", "NN-1", "sdlc", "run.lock"), "1\n")
        write(os.path.join(self.a, ".stats", "sessions", "x.jsonl"), "{}\n")
        write(os.path.join(self.a, ".sdlc-locks", "lock-claude-1.lock"), "1\n")
        self.assertEqual(artifacts_sync.push(self.remote, self.a, "jarvis-sdlc: NN-1 plan"), "SYNCED")
        self.assertEqual(artifacts_sync.push(self.remote, self.a), "UP_TO_DATE")
        self.assertEqual(artifacts_sync.pull(self.remote, self.b), "CLONED")
        self.assertTrue(os.path.isfile(os.path.join(self.b, "Proj", "Plan", "NN-1", "spec.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.b, "Proj", "Plan", "NN-1", "sdlc", "result.json")))
        for private in ((".stats",), (".sdlc-locks",), ("Proj", "Plan", "NN-1", "sdlc", "run.lock")):
            self.assertFalse(os.path.exists(os.path.join(self.b, *private)), private)
        self.assertEqual(git(self.b, "log", "-1", "--format=%s"), "jarvis-sdlc: NN-1 plan")

    def test_dois_runners_em_cards_diferentes_nao_se_atropelam(self):
        artifacts_sync.pull(self.remote, self.a)
        write(os.path.join(self.a, "base.md"), "x\n")
        artifacts_sync.push(self.remote, self.a)
        artifacts_sync.pull(self.remote, self.b)
        write(os.path.join(self.a, "Plan", "NN-1", "spec.md"), "a\n")
        write(os.path.join(self.b, "Plan", "NN-2", "spec.md"), "b\n")
        self.assertEqual(artifacts_sync.push(self.remote, self.a), "SYNCED")
        self.assertEqual(artifacts_sync.push(self.remote, self.b), "SYNCED")  # rebase sobre o que o outro publicou
        self.assertEqual(artifacts_sync.pull(self.remote, self.a), "SYNCED")
        self.assertTrue(os.path.isfile(os.path.join(self.a, "Plan", "NN-2", "spec.md")))
        self.assertEqual(artifacts_sync.pull(self.remote, self.a), "UP_TO_DATE")

    def test_conflito_no_mesmo_arquivo_falha_sem_perder_o_local(self):
        artifacts_sync.pull(self.remote, self.a)
        write(os.path.join(self.a, "spec.md"), "base\n")
        artifacts_sync.push(self.remote, self.a)
        artifacts_sync.pull(self.remote, self.b)
        write(os.path.join(self.a, "spec.md"), "versão A\n")
        write(os.path.join(self.b, "spec.md"), "versão B\n")
        artifacts_sync.push(self.remote, self.a)
        with self.assertRaises(artifacts_sync.SyncError):
            artifacts_sync.push(self.remote, self.b)
        with open(os.path.join(self.b, "spec.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "versão B\n")
        self.assertEqual(git(self.b, "status", "--porcelain"), "")  # nenhum rebase deixado pela metade

    def test_diretorio_com_arquivos_que_nao_e_clone_nao_e_tocado(self):
        write(os.path.join(self.a, "antigo.md"), "x\n")
        with self.assertRaises(artifacts_sync.SyncError):
            artifacts_sync.pull(self.remote, self.a)
        self.assertEqual(os.listdir(self.a), ["antigo.md"])
        with self.assertRaises(artifacts_sync.SyncError):
            artifacts_sync.push(self.remote, self.a)


class FakeGitHub:
    """`account_calls`: the identity checks before a write (GET /user, GET /repos/<o>/<r>), kept apart from `calls`."""

    def __init__(self, existing=None, login="jarvis-bot", push=True):
        self.existing, self.calls, self.account_calls = existing or [], [], []
        self.login, self.push = login, push

    def __call__(self, req, timeout=None):
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        if req.full_url.endswith("/user") or re.search(r"/repos/[^/]+/[^/?]+$", req.full_url):
            self.account_calls.append(req.full_url)
            if req.full_url.endswith("/user"):
                return FakeResponse({"login": self.login})
            return FakeResponse({"permissions": {"push": self.push, "admin": False, "maintain": False}})
        self.calls.append((req.get_method(), req.full_url, body, req.get_header("Authorization")))
        if req.get_method() == "GET":
            return FakeResponse(self.existing)
        if req.get_method() == "PATCH":
            return FakeResponse({"html_url": "https://github.com/acme/loja/pull/7"})
        return FakeResponse({"html_url": "https://github.com/acme/loja/pull/8", "number": 8})


class BranchAndPrTest(unittest.TestCase):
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
        git(self.repo, "remote", "set-head", "origin", "main")
        self.block = {"enabled": True, "pr": {"token": "ghp_segredo"}}
        self.text = "# feat(orders): approval above the limit\n\n## What\n\nOrders above the limit wait.\n"

    def commit_on_branch(self, push=True):
        open_pr.ensure_branch(self.repo, self.block, "NN-1")
        write(os.path.join(self.repo, "b.txt"), "2\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "feat: b")
        if push:
            git(self.repo, "push", "--quiet", "-u", "origin", "feature/NN-1")
        git(self.repo, "remote", "set-url", "origin", "https://github.com/acme/loja.git")

    def test_branch_do_card_criada_e_reaproveitada(self):
        self.assertEqual(open_pr.ensure_branch(self.repo, self.block, "NN-1"), ("CREATED", "feature/NN-1"))
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD"), "feature/NN-1")
        self.assertEqual(open_pr.ensure_branch(self.repo, self.block, "NN-1"), ("EXISTING", "feature/NN-1"))
        git(self.repo, "checkout", "--quiet", "main")
        self.assertEqual(open_pr.ensure_branch(self.repo, self.block, "NN-1"), ("EXISTING", "feature/NN-1"))
        self.assertEqual(open_pr.ensure_branch(self.repo, dict(self.block, branch="sdlc/{key}"), "NN-2"), ("CREATED", "sdlc/NN-2"))

    def test_branch_nasce_do_padrao_do_remoto_e_nao_do_que_esta_local(self):
        git(self.repo, "checkout", "--quiet", "-b", "outra")
        write(os.path.join(self.repo, "local.txt"), "x\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "wip")
        open_pr.ensure_branch(self.repo, self.block, "NN-1")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "origin/main"))

    def test_arvore_suja_e_padrao_sem_chave_recusam(self):
        write(os.path.join(self.repo, "a.txt"), "mudou\n")
        with self.assertRaises(open_pr.PrError) as ctx:
            open_pr.ensure_branch(self.repo, self.block, "NN-1")
        self.assertEqual(ctx.exception.result, "DIRTY")
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD"), "main")
        with self.assertRaises(open_pr.PrError):
            open_pr.branch_name({"branch": "develop"}, "NN-1")

    def test_abre_o_pull_request_com_o_texto_da_entrega(self):
        self.commit_on_branch()
        fake = FakeGitHub()
        self.assertEqual(open_pr.open_pr(self.repo, self.block, "acme", "NN-1", self.text, opener=fake, env={}),
                         ("OPENED", "https://github.com/acme/loja/pull/8"))
        method, url, body, auth = fake.calls[-1]
        self.assertEqual((method, url), ("POST", "https://api.github.com/repos/acme/loja/pulls"))
        self.assertEqual((body["title"], body["head"], body["base"], body["draft"]),
                         ("feat(orders): approval above the limit", "feature/NN-1", "main", False))
        self.assertTrue(body["body"].startswith("## What"))
        self.assertEqual(auth, "Bearer ghp_segredo")
        self.assertIn("head=acme%3Afeature%2FNN-1", fake.calls[0][1])

    def test_pull_request_ja_aberto_e_atualizado(self):
        self.commit_on_branch()
        fake = FakeGitHub(existing=[{"number": 7, "html_url": "https://github.com/acme/loja/pull/7"}])
        self.assertEqual(open_pr.open_pr(self.repo, self.block, "acme", "NN-1", self.text, opener=fake, env={}),
                         ("UPDATED", "https://github.com/acme/loja/pull/7"))
        self.assertEqual([c[0] for c in fake.calls], ["GET", "PATCH"])

    def expect(self, result, block, text):
        fake = FakeGitHub()
        with self.assertRaises(open_pr.PrError) as ctx:
            open_pr.open_pr(self.repo, block, "acme", "NN-1", text, opener=fake, env={})
        self.assertEqual(ctx.exception.result, result)
        self.assertEqual(fake.calls, [])  # nada foi enviado na recusa

    def test_recusa_na_branch_protegida_e_sem_push(self):
        fake = FakeGitHub()
        self.assertEqual(open_pr.open_pr(self.repo, {"pr": {"enabled": False}}, "acme", "NN-1", self.text, opener=fake), ("DISABLED", None))
        self.expect("FAILED", self.block, self.text)  # ainda na branch padrão
        self.commit_on_branch(push=False)
        self.expect("NOT_PUSHED", self.block, self.text)

    def test_recusa_sem_texto_e_sem_token(self):
        self.commit_on_branch()
        self.expect("NO_TEXT", self.block, "sem título")
        self.expect("NO_TEXT", self.block, "# só o título\n")
        self.expect("NO_TOKEN", {"enabled": True}, self.text)

    def test_token_da_empresa_antes_do_generico(self):
        env = {"JARVIS_GITHUB_TOKEN_ACME": "da-empresa", "GITHUB_TOKEN": "do-runner", "JARVIS_GITHUB_TOKEN_OUTRA": "x"}
        self.assertEqual(open_pr.token_for({}, "acme", env), "da-empresa")
        self.assertEqual(open_pr.token_for({"pr": {"token": "arquivo"}}, "acme", env), "arquivo")
        self.assertEqual(open_pr.token_for({}, "globex", env), "")    # fora de um runner, o genérico nunca vale
        self.assertEqual(open_pr.token_for({}, "globex", dict(env, CI="true")), "do-runner")
        self.assertEqual(open_pr.token_source({}, "globex", dict(env, GITHUB_ACTIONS="true")), ("do-runner", "runner"))
        self.assertEqual(open_pr.token_for({}, "acme", {}), "")

    def test_enderecos_de_remoto(self):
        for url in ("https://github.com/acme/loja.git", "git@github.com:acme/loja.git", "ssh://git@github.com/acme/loja",
                    "https://x-access-token:abc@github.com/acme/loja"):
            self.assertEqual(open_pr.parse_remote(url), ("github.com", "acme", "loja"), url)
        self.assertEqual(open_pr.api_base("github.com"), "https://api.github.com")
        self.assertEqual(open_pr.api_base("github.acme.com"), "https://github.acme.com/api/v3")
        self.assertIsNone(open_pr.parse_remote("/tmp/loja.git"))


class FakeSlack:
    def __init__(self, answers=None):
        self.answers = list(answers or [])
        self.calls = []

    def __call__(self, req, timeout=None):
        self.calls.append((req.full_url, json.loads(req.data.decode("utf-8")), req.get_header("Authorization")))
        answer = self.answers.pop(0) if self.answers else {"ok": True, "channel": "C1", "ts": f"170.{len(self.calls)}"}
        if isinstance(answer, Exception):
            raise answer
        return FakeResponse(answer)


class SlackTest(unittest.TestCase):
    CFG = {"channel": "C1", "token": "xoxb-segredo", "webhook": ""}

    def test_configuracao_pelo_arquivo_e_pelas_variaveis_da_empresa(self):
        block = {"slack": {"channel": "C1"}}
        env = {"JARVIS_SLACK_TOKEN_ACME": "xoxb-a", "JARVIS_SLACK_TOKEN_OUTRA": "xoxb-o"}
        self.assertEqual(slack_notify.settings(block, "acme", env), {"channel": "C1", "token": "xoxb-a", "webhook": ""})
        self.assertEqual(slack_notify.missing(slack_notify.settings(block, "acme", env)), "")
        self.assertIn("a token", slack_notify.missing(slack_notify.settings(block, "globex", env)))  # nunca o de outra empresa
        self.assertIn("sdlc.slack.channel", slack_notify.missing(slack_notify.settings({}, "acme", {})))
        self.assertEqual(slack_notify.missing({"channel": "", "token": "", "webhook": "https://hooks/x"}), "")

    def test_primeira_mensagem_abre_a_thread_e_as_seguintes_respondem_nela(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeSlack()
            slack_notify.send(self.CFG, "início", d, opener=fake)
            slack_notify.send(self.CFG, "fim", d, opener=fake)
            self.assertNotIn("thread_ts", fake.calls[0][1])
            self.assertEqual(fake.calls[1][1]["thread_ts"], "170.1")
            self.assertEqual(fake.calls[0][2], "Bearer xoxb-segredo")
            self.assertEqual(slack_notify.read_thread(d), {"channel": "C1", "ts": "170.1"})

    def test_thread_do_planejamento_ja_registrada_e_usada(self):
        with tempfile.TemporaryDirectory() as d:
            slack_notify.write_thread(d, "C9", "111.222")
            fake = FakeSlack()
            slack_notify.send(self.CFG, "início", d, opener=fake)
            self.assertEqual((fake.calls[0][1]["channel"], fake.calls[0][1]["thread_ts"]), ("C9", "111.222"))

    def test_tenta_tres_vezes_e_depois_devolve_o_erro(self):
        fake = FakeSlack([OSError("rede"), {"ok": False, "error": "ratelimited"}, {"ok": True, "channel": "C1", "ts": "1.1"}])
        slack_notify.send(self.CFG, "x", opener=fake, sleep=lambda s: None)
        self.assertEqual(len(fake.calls), 3)
        fake = FakeSlack([OSError("rede")] * 3)
        with self.assertRaises(slack_notify.SlackError):
            slack_notify.send(self.CFG, "x", opener=fake, sleep=lambda s: None)
        fake = FakeSlack([{"ok": False, "error": "channel_not_found"}])
        with self.assertRaises(slack_notify.SlackError) as ctx:
            slack_notify.send(self.CFG, "x", opener=fake, sleep=lambda s: None)
        self.assertEqual(len(fake.calls), 1)  # erro definitivo: não insiste
        self.assertNotIn("segredo", str(ctx.exception))
        with self.assertRaises(slack_notify.SlackError):
            slack_notify.send({"channel": "", "token": "", "webhook": ""}, "x", opener=fake)

    def test_texto_de_inicio_e_de_cada_fim(self):
        self.assertEqual(slack_notify.start_text("NN-1", "run", "claude", "pt-BR", "Limite de aprovação"),
                         ":arrow_forward: *NN-1* · Limite de aprovação - iniciando desenvolvimento (claude)")
        self.assertIn("planning started (codex)", slack_notify.start_text("NN-1", "plan", "codex"))
        base = {"key": "NN-1", "stage": "execute", "stages": [
            {"name": "tasks", "status": "done", "seconds": 95, "reduced": []},
            {"name": "execute", "status": "failed", "seconds": 30, "reduced": ["subagents"]}]}
        done = slack_notify.end_text(dict(base, status="DONE", stage=None, pr_url="https://github.com/acme/loja/pull/8"), "pt")
        self.assertIn("concluído", done)
        self.assertIn("Pull request: https://github.com/acme/loja/pull/8", done)
        self.assertIn("Etapas: tasks 1min · execute 30s", done)
        self.assertIn("Rodou em modo reduzido: subagents", done)
        ask = slack_notify.end_text(dict(base, status="NEEDS_INPUT",
                                         question={"text": "Por pedido ou cliente?", "options": ["Pedido", "Cliente"]}), "pt")
        self.assertIn("*Pergunta:* Por pedido ou cliente?", ask)
        self.assertIn("*Opções:* Pedido · Cliente", ask)
        fail = slack_notify.end_text(dict(base, status="FAILED", error="gate red\nmore"))
        self.assertIn("failed at execute", fail)
        self.assertIn("*Reason:* gate red", fail)
        self.assertNotIn("more", fail)
        self.assertIn("usage limit reached on every subscription and API key",
                      slack_notify.end_text(dict(base, status="FAILED", limit=True, error="x")))
        billed = dict(base, status="DONE", stages=[
            {"name": "tasks", "status": "done", "seconds": 60, "provider": "claude", "credential_kind": "subscription"},
            {"name": "execute", "status": "done", "seconds": 30, "provider": "deepseek", "credential_kind": "api_key"}])
        self.assertIn("Rodou em API key (cobrança por uso): execute (deepseek)", slack_notify.end_text(billed, "pt"))
        self.assertNotIn("API key", slack_notify.end_text(dict(base, status="DONE")))
        self.assertIn("waiting for the OK", slack_notify.end_text({"key": "NN-1", "status": "AWAITING_APPROVAL"}))


class WiringTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.messages, self.branches = [], []

    def make(self, tool=None, gates=None, branch=None):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=config(), tool="claude", language="pt-BR")
        self.tool, self.gates = tool or FakeTool(), gates or FakeGates()
        return sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.gates, jira=lambda *a, **k: None, out=lambda *_: None,
                                     notify=self.messages.append, branch=branch or (lambda: self.branches.append(1)))

    def test_toda_execucao_manda_inicio_e_fim(self):
        orch = self.make()
        orch.plan()
        self.assertEqual(len(self.messages), 2)
        self.assertIn("iniciando planejamento", self.messages[0])
        self.assertIn("aguardando o OK", self.messages[1])
        orch.approve("Maria Souza", "https://x/p1")
        self.assertEqual(len(self.messages), 2)  # aprovar não é uma execução
        orch.run(CARD)
        self.assertEqual(len(self.messages), 4)
        self.assertIn("Limit - iniciando desenvolvimento", self.messages[2])
        self.assertIn("concluído", self.messages[3])

    def test_fim_tambem_na_falha_e_quando_o_orquestrador_quebra(self):
        orch = self.make(gates=FakeGates({"validate_constitution.py": 9}))
        orch.plan()
        self.assertIn("falhou em constitution", self.messages[-1])
        self.messages.clear()

        def boom(prompt, stage, ctx):
            raise RuntimeError("disco cheio")
        orch = self.make(tool=boom)
        with self.assertRaises(RuntimeError):
            orch.plan()
        self.assertEqual(len(self.messages), 2)
        self.assertIn("disco cheio", self.messages[-1])
        self.assertEqual(sr.load(self.dir)["stop"], "orchestrator")

    def test_recusa_do_card_nao_manda_mensagem_de_inicio(self):
        orch = self.make()
        orch.plan()
        self.messages.clear()
        self.assertEqual(orch.run(CARD), 11)  # sem aprovação
        self.assertEqual(len(self.messages), 1)   # só a recusa, com o motivo: nada começou
        self.assertIn("no approval record", self.messages[0])
        self.assertEqual(self.branches, [])

    def test_branch_do_card_antes_da_primeira_etapa_e_falha_de_branch_para_tudo(self):
        orch = self.make()
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        orch.run(CARD)
        self.assertEqual(self.branches, [1])

        def dirty():
            raise open_pr.PrError("DIRTY", "the repository has uncommitted changes")
        orch = self.make(branch=dirty)
        self.assertEqual(orch.run(CARD, start="tasks"), 1)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"]), (sr.FAILED, "branch"))
        self.assertEqual(self.tool.calls, [])

    def test_url_do_pull_request_vai_para_o_resultado_e_para_o_fim(self):
        class Gates(FakeGates):
            def __call__(self, argv, ctx):
                self.calls.append(argv)
                return (0, "result=OPENED url=https://github.com/acme/loja/pull/8") if argv[0] == "open_pr.py" else (0, "ok")
        orch = self.make(gates=Gates())
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        self.assertEqual(orch.run(CARD), 0)
        self.assertEqual(sr.load(self.dir)["pr_url"], "https://github.com/acme/loja/pull/8")
        self.assertIn("https://github.com/acme/loja/pull/8", self.messages[-1])
        self.assertEqual(self.gates.calls[-1][:3], ["open_pr.py", "open", "NN-1"])

    def test_pull_request_que_nao_abre_falha_e_pode_ser_retomado(self):
        orch = self.make(gates=FakeGates({"open_pr.py": 1}))
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        self.assertEqual(orch.run(CARD), 1)
        self.assertEqual(sr.load(self.dir)["stop"], "pr-open")
        calls = len(self.tool.calls)
        self.assertEqual(orch.resume(), 0)
        self.assertEqual(len(self.tool.calls), calls)  # só o passo do pull request roda de novo

    def test_credencial_usada_fica_registrada_na_etapa(self):
        fake = FakeTool()

        def tool(prompt, stage, ctx):
            return dict(fake(prompt, stage, ctx), tool="claude", provider="deepseek", credential="deepseek-api_key",
                        credential_kind="api_key")
        orch = self.make(tool=tool)
        orch.plan()
        entry = sr.stage_entry(sr.load(self.dir), "specify")
        self.assertEqual((entry["tool"], entry["provider"], entry["credential"], entry["credential_kind"]),
                         ("claude", "deepseek", "deepseek-api_key", "api_key"))

    def test_sem_assinatura_nem_chave_para_com_limite(self):
        orch = self.make(tool=lambda p, s, c: {"ok": False, "limit": True, "credential": None})
        self.assertEqual(orch.plan(), 12)
        self.assertIn("every subscription and every API key", sr.load(self.dir)["error"])


if __name__ == "__main__":
    unittest.main()
