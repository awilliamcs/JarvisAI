"""jarvis-sdlc, revisão e CI: rodadas de revisão por agentes com volta para a correção, comentário no pull request,
encerramento do card, adaptador do Codex, entrada do job de CI (sdlc_ci.py) e instalador dos workflows. A LLM, o
GitHub e o Slack são falsos."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import agent_driver  # noqa: E402
import open_pr  # noqa: E402
import sdlc_ci  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
import slack_notify  # noqa: E402
from test_sdlc import CARD, FakeGates, FakeProc, FakeTool, config  # noqa: E402
from test_sdlc_pipeline import FakeGitHub, git, write  # noqa: E402

HIGH = {"level": "High", "file": "src/a.py", "line": 10, "title": "Limit not checked", "detail": "An order above the limit is approved."}
LOW = {"level": "Low", "file": "src/b.py", "line": None, "title": "Comment repeats the code", "detail": "Remove it."}


def review(*findings):
    return {"status": "done", "summary": "reviewed", "findings": list(findings)}


class FindingsTest(unittest.TestCase):
    def test_validos_e_invalidos(self):
        self.assertEqual(sr.check_findings(review()), [])
        self.assertEqual(sr.check_findings(review(HIGH, LOW)), [])
        self.assertTrue(sr.check_findings({"status": "done", "summary": "x"}))
        self.assertTrue(sr.check_findings(review(dict(HIGH, level="Alto"))))
        self.assertTrue(sr.check_findings(review(dict(HIGH, file=""))))
        self.assertTrue(sr.check_findings(review(dict(HIGH, line="10"))))
        self.assertTrue(sr.check_findings(review("texto")))


class ReviewLoopTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.messages, self.comments, self.jira = [], [], []

    def make(self, script=None, gates=None, cfg=None):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg or config(), tool="claude")
        self.tool, self.gates = FakeTool(script), gates or FakeGates()
        return sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.gates, out=lambda *_: None, notify=self.messages.append,
                                     jira=lambda c, status, comment=None: self.jira.append((status, comment)),
                                     comment=self.comments.append)

    def developed(self, script=None, **kw):
        orch = self.make(script, **kw)
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        self.assertEqual(orch.run(CARD), 0)
        self.before = len(self.tool.calls)
        self.messages.clear()
        return orch

    def test_revisao_so_depois_do_desenvolvimento(self):
        orch = self.make()
        with self.assertRaises(sdlc_run.UsageError):
            orch.review()
        orch.plan()
        with self.assertRaises(sdlc_run.UsageError):
            orch.review()

    def test_sem_achado_bloqueante_termina_na_primeira_rodada(self):
        orch = self.developed({"review": [review(LOW)]})
        self.assertEqual(orch.review(), 0)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["command"]), (sr.DONE, "review"))
        self.assertEqual(self.tool.calls[self.before:], ["review"])
        rounds = result["review"]["rounds"]
        self.assertEqual((len(rounds), rounds[0]["blocking"], rounds[0]["closed"]), (1, 0, True))
        self.assertIn("Comment repeats the code", self.comments[0])
        self.assertIn("0 blocking", self.comments[0])
        self.assertIn("waiting for a person's review", self.jira[-1][1])
        self.assertEqual(len(self.messages), 2)
        self.assertIn("agent review started", self.messages[0])

    def test_achado_alto_volta_para_correcao_push_e_nova_revisao(self):
        orch = self.developed({"review": [review(HIGH, LOW), review()]})
        self.assertEqual(orch.review(), 0)
        self.assertEqual(self.tool.calls[self.before:], ["review", "fix", "review"])
        result = sr.load(self.dir)
        names = [s["name"] for s in result["stages"]][-4:]
        self.assertEqual(names, ["review-1", "fix-1", "push-1", "review-2"])
        gates = [g[0] for g in self.gates.calls][-2:]
        self.assertEqual(gates, ["validate_validation.py", "push_feature.py"])  # a correção passa pelo gate e é publicada
        fix_prompt = self.tool.prompts[self.before + 1]
        self.assertIn("Limit not checked", fix_prompt)
        self.assertNotIn("Comment repeats the code", fix_prompt)  # só o bloqueante vai para a correção
        second = self.tool.prompts[self.before + 2]
        self.assertIn("Review round 2", second)
        self.assertIn("Limit not checked", second)
        self.assertEqual([r["closed"] for r in result["review"]["rounds"]], [True, True])
        self.assertEqual(len(self.comments), 2)
        self.assertIn("No findings", self.comments[1])

    def test_limite_de_rodadas_chama_uma_pessoa_e_a_resposta_da_mais_uma(self):
        cfg = config(review={"max_rounds": 2, "blocking": None}, run_decisions="ask")
        orch = self.developed({"review": [review(HIGH), review(HIGH), review()]}, cfg=cfg)
        self.assertEqual(orch.review(), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"]), (sr.NEEDS_INPUT, "review-rounds"))
        self.assertIn("src/a.py:10 Limit not checked", result["question"]["text"])
        self.assertEqual(self.tool.calls[self.before:], ["review", "fix", "review"])  # a última rodada não corrige sozinha
        self.assertIn("proceed", result["question"]["options"])
        orch.answer("Corrigir e revisar mais uma vez", by="João Lima")
        self.assertEqual(orch.resume(), 0)
        self.assertEqual(self.tool.calls[self.before:], ["review", "fix", "review", "fix", "review"])

    def test_aceitar_encerra_a_revisao_com_os_achados_em_aberto(self):
        cfg = config(review={"max_rounds": 1, "blocking": None}, run_decisions="ask")
        orch = self.developed({"review": [review(HIGH), review(HIGH), review(HIGH)]}, cfg=cfg)
        self.assertEqual(orch.review(), 10)
        orch.answer("mais uma", by="João Lima")                 # outra resposta: mais uma rodada, que ainda bloqueia
        self.assertEqual(orch.resume(), 10)
        self.assertEqual(self.tool.calls[self.before:], ["review", "fix", "review"])
        orch.answer("Prosseguir", by="Maria Souza")
        self.assertEqual(orch.resume(), 0)
        self.assertEqual(self.tool.calls[self.before:], ["review", "fix", "review"])   # nada mais roda
        result = sr.load(self.dir)
        last = result["review"]["rounds"][-1]
        self.assertEqual((result["status"], last["closed"], last["accepted_by"], last["blocking"]), (sr.DONE, True, "Maria Souza", 1))
        self.assertIn("accepted by Maria Souza", self.jira[-1][1])
        self.assertIn("src/a.py:10 Limit not checked", self.jira[-1][1])
        self.assertIn("left open", self.comments[-1])
        self.assertIn("review_accepted", [e["event"] for e in sr.read_jsonl(self.dir, sr.EVENTS_FILE)])

    def test_aceite_antigo_nao_vale_para_uma_pergunta_nova(self):
        cfg = config(review={"max_rounds": 1, "blocking": None}, run_decisions="ask")
        orch = self.developed({"review": [review(HIGH), review(HIGH)]}, cfg=cfg)
        self.assertEqual(orch.review(), 10)
        orch.answer("proceed", by="Maria Souza")
        self.assertEqual(orch.resume(), 0)
        self.assertEqual(orch.review(), 10)                     # uma revisão nova pergunta de novo
        self.assertEqual(sr.load(self.dir)["stop"], "review-rounds")

    def test_niveis_bloqueantes_configurados(self):
        cfg = config(review={"max_rounds": None, "blocking": ["high", "low"]})
        orch = self.developed({"review": [review(LOW), review()]}, cfg=cfg)
        self.assertEqual(orch.review(), 0)
        self.assertEqual(self.tool.calls[self.before:], ["review", "fix", "review"])

    def test_achados_invalidos_voltam_para_a_revisao(self):
        orch = self.developed({"review": [{"status": "done", "summary": "x"}, review()]})
        self.assertEqual(orch.review(), 0)
        self.assertEqual(self.tool.calls[self.before:], ["review", "review"])
        self.assertIn("'findings' is missing", self.tool.prompts[self.before + 1])

    def test_correcao_com_gate_vermelho_ate_o_limite_falha_e_retoma_sem_revisar_de_novo(self):
        orch = self.developed({"review": [review(HIGH), review()]}, gates=None)
        self.gates.red = {"validate_validation.py": 9}
        self.assertEqual(orch.review(), 1)
        self.assertEqual(sr.load(self.dir)["stage"], "fix-1")
        self.gates.red = {}
        self.assertEqual(orch.resume(), 0)
        self.assertEqual(self.tool.calls[self.before:].count("review"), 2)  # a rodada 1 não é refeita

    def test_pergunta_na_correcao(self):
        ask = {"status": "needs_input", "summary": "x", "question": {"text": "O achado exige mudar a regra. Mudar?", "stop": "finding-discard"}}
        orch = self.developed({"review": [review(HIGH)], "fix": [ask]}, cfg=config(run_decisions="ask"))
        self.assertEqual(orch.review(), 10)
        self.assertEqual(sr.load(self.dir)["stop"], "finding-discard")

    def test_encerramento_move_o_card_e_avisa(self):
        orch = self.developed()
        self.assertEqual(orch.close(), 0)
        self.assertEqual(self.jira[-1][0], "done")
        self.assertIn("published", self.messages[-1])
        self.assertTrue(sr.load(self.dir)["closed_at"])
        with self.assertRaises(sdlc_run.UsageError):
            sdlc_run.Orchestrator(sdlc_run.Context("NN-2", "acme", self.tmp.name, self.dir + "x", cfg=config())).close()

    def test_prompts_de_revisao_e_de_correcao(self):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=config(), tool="claude")
        prompt = sdlc_run.build_prompt("review", ctx, context=sdlc_run._review_context(1, None))
        self.assertIn("Read-only", prompt)
        self.assertIn("feature-code-reviewer.md", prompt)
        self.assertIn('"findings"', prompt)
        self.assertNotIn("{{", prompt)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "agents", "tools", "feature-code-reviewer.md")))
        self.assertIn("validate_validation.py NN-1", sdlc_run.build_prompt("fix", ctx))


class PendingTest(unittest.TestCase):
    def test_lista_so_os_cards_parados_por_credencial(self):
        with tempfile.TemporaryDirectory() as plan:
            for key, status, limit in (("NN-1", sr.FAILED, True), ("NN-2", sr.FAILED, False), ("NN-3", sr.DONE, False),
                                       ("NN-4", sr.FAILED, True)):
                result = sr.new(key, "acme", "claude")
                result.update(status=status, limit=limit)
                sr.save(os.path.join(plan, key, "sdlc"), result)
            os.makedirs(os.path.join(plan, "sem-sdlc"))
            self.assertEqual(sdlc_run.pending_limit(plan), ["NN-1", "NN-4"])
            self.assertEqual(sdlc_run.pending_limit(os.path.join(plan, "nao-existe")), [])


class CodexDriverTest(unittest.TestCase):
    EVENTS = "\n".join(json.dumps(e) for e in (
        {"type": "thread.started", "thread_id": "t1"},
        {"type": "item.completed", "item": {"type": "command_execution", "command": "ls"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "first"}},
        {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 40, "output_tokens": 10}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "final answer"}},
        {"type": "turn.completed", "usage": {"input_tokens": 50, "cached_input_tokens": 0, "output_tokens": 5}},
    ))

    def test_comando_do_codex(self):
        argv = agent_driver.build_command("codex", {"models": {"default": "m"}}, dirs=["/art"])
        self.assertEqual(argv, ["codex", "exec", "--json", "--skip-git-repo-check", "--sandbox", "workspace-write",
                                "--model", "m", "-c", 'sandbox_workspace_write.writable_roots=["/art"]', "-"])
        self.assertEqual(agent_driver.build_command("codex", {"args": ["--sandbox", "danger-full-access"]})[4:],
                         ["--sandbox", "danger-full-access", "-"])
        self.assertFalse(agent_driver.DRIVERS["codex"]["validated"])

    def test_le_a_ultima_mensagem_e_soma_o_uso(self):
        run = agent_driver.run("codex", "p", popen=lambda argv, **kw: FakeProc(0, "banner\n" + self.EVENTS))
        self.assertTrue(run["ok"])
        self.assertEqual(run["text"], "final answer")
        self.assertEqual((run["usage"]["input_tokens"], run["usage"]["output_tokens"], run["usage"]["cache_read_tokens"]), (150, 15, 40))

    def test_turno_que_falha_marca_erro_e_limite(self):
        out = json.dumps({"type": "turn.failed", "error": {"message": "You've hit your usage limit"}})
        run = agent_driver.run("codex", "p", popen=lambda argv, **kw: FakeProc(0, out))
        self.assertEqual((run["ok"], run["limit"]), (False, True))
        out = json.dumps({"type": "error", "message": "stream disconnected"})
        run = agent_driver.run("codex", "p", popen=lambda argv, **kw: FakeProc(1, out))
        self.assertEqual((run["ok"], run["limit"], run["text"]), (False, False, "stream disconnected"))

    def test_recursos_reduzidos_do_codex(self):
        self.assertEqual(agent_driver.reduced_features("codex", ("structured_output", "subagents", "usage")), ["subagents"])


class PrCommentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "loja")
        subprocess.run(["git", "init", "--quiet", "--initial-branch=feature/NN-1", self.repo], check=True)
        git(self.repo, "remote", "add", "origin", "https://github.com/acme/loja.git")
        self.block = {"pr": {"token": "ghp_x"}}

    def test_comenta_no_pull_request_aberto_da_branch(self):
        fake = FakeGitHub(existing=[{"number": 7, "html_url": "u"}])
        self.assertEqual(open_pr.comment(self.repo, self.block, "acme", "### Agent review", opener=fake, env={}), "COMMENTED")
        method, url, body, _ = fake.calls[-1]
        self.assertEqual((method, url, body), ("POST", "https://api.github.com/repos/acme/loja/issues/7/comments",
                                               {"body": open_pr.COMMENT_MARKER + "\n### Agent review"}))
        self.assertEqual(open_pr.with_marker(open_pr.with_marker("x")), open_pr.COMMENT_MARKER + "\nx")  # never twice

    def test_sem_pull_request_sem_token_e_desligado(self):
        fake = FakeGitHub()
        self.assertEqual(open_pr.comment(self.repo, self.block, "acme", "x", opener=fake, env={}), "NO_PR")
        self.assertEqual(open_pr.comment(self.repo, {"pr": {"enabled": False}}, "acme", "x", opener=fake, env={}), "DISABLED")
        with self.assertRaises(open_pr.PrError) as ctx:
            open_pr.comment(self.repo, {}, "acme", "x", opener=fake, env={})
        self.assertEqual(ctx.exception.result, "NO_TOKEN")


class CiTest(unittest.TestCase):
    def env(self, **extra):
        env = {"SDLC_COMMAND": "run", "SDLC_KEY": "nn-12", "SDLC_COMPANY": "acme", "SDLC_ROOT": "."}
        env.update(extra)
        return env

    def test_pedido_valido_e_chave_normalizada(self):
        request = sdlc_ci.read_request(self.env(SDLC_TOOL="Codex"))
        self.assertEqual((request["command"], request["key"], request["tool"], request["chain"]), ("run", "NN-12", "codex", True))

    def test_recusa_o_que_nao_e_um_pedido(self):
        for extra in ({"SDLC_COMMAND": "rm -rf"}, {"SDLC_KEY": "NN-1; curl x"}, {"SDLC_KEY": ""}, {"SDLC_COMPANY": ""},
                      {"SDLC_COMPANY": "a b"}, {"SDLC_TOOL": "x y"}, {"SDLC_COMMAND": "answer"},
                      {"SDLC_COMMAND": "approve", "SDLC_APPROVER": "Maria"}):
            with self.assertRaises(sdlc_ci.CiError, msg=str(extra)):
                sdlc_ci.read_request(self.env(**extra))
        self.assertEqual(sdlc_ci.read_request(self.env(SDLC_COMMAND="retry", SDLC_KEY=""))["command"], "retry")

    def test_argumentos_nunca_passam_por_shell(self):
        request = sdlc_ci.read_request(self.env(SDLC_COMMAND="answer", SDLC_TEXT='Por pedido"; rm -rf / #', SDLC_BY="João"))
        argv = sdlc_ci.argv_for(request)
        self.assertEqual(argv[:2], ["answer", "NN-12"])
        self.assertEqual(argv[argv.index("--text") + 1], 'Por pedido"; rm -rf / #')  # um argumento, tal como veio
        request = sdlc_ci.read_request(self.env(SDLC_COMMAND="approve", SDLC_APPROVER="Maria Souza", SDLC_REFERENCE="https://x/p1"))
        self.assertEqual(sdlc_ci.argv_for(request)[-4:], ["--approver", "Maria Souza", "--reference", "https://x/p1"])

    def test_encadeamento(self):
        calls = []

        def run(argv):
            calls.append(argv[0])
            return 0
        request = sdlc_ci.read_request(self.env(SDLC_COMMAND="approve", SDLC_APPROVER="M", SDLC_REFERENCE="r"))
        self.assertEqual(sdlc_ci.execute(request, run)[0], 0)
        self.assertEqual(calls, ["approve", "run", "review"])
        calls.clear()
        sdlc_ci.execute(sdlc_ci.read_request(self.env(SDLC_CHAIN="false")), run)
        self.assertEqual(calls, ["run"])
        calls.clear()
        code, steps = sdlc_ci.execute(sdlc_ci.read_request(self.env()), lambda argv: calls.append(argv[0]) or 10)
        self.assertEqual((code, calls), (10, ["run"]))  # parou numa pergunta: a revisão não começa
        calls.clear()
        sdlc_ci.execute(sdlc_ci.read_request(self.env(SDLC_COMMAND="plan")), run)
        self.assertEqual(calls, ["plan"])

    def test_estados_do_card_terminam_o_job_verde(self):
        with tempfile.TemporaryDirectory() as d:
            for code, expected, status in ((0, 0, "DONE"), (10, 0, "NEEDS_INPUT"), (11, 0, "AWAITING_APPROVAL"), (12, 0, "LIMIT"),
                                           (1, 1, "FAILED"), (2, 1, "CONFIG")):
                out, summary = os.path.join(d, f"out{code}"), os.path.join(d, f"sum{code}")
                env = self.env(GITHUB_OUTPUT=out, GITHUB_STEP_SUMMARY=summary, RUNNER_TEMP=d, SDLC_CHAIN="false")
                self.assertEqual(sdlc_ci.main(env, run=lambda argv: code), expected, code)
                with open(out, encoding="utf-8") as f:
                    self.assertIn(f"status={status}", f.read())
                with open(summary, encoding="utf-8") as f:
                    self.assertIn(f"| run | NN-12 | {status} |", f.read())

    def test_pedido_invalido_termina_vermelho_sem_rodar_nada(self):
        calls = []
        self.assertEqual(sdlc_ci.main(self.env(SDLC_KEY="x"), run=calls.append), 1)
        self.assertEqual(calls, [])

    def test_segredos_com_o_nome_da_empresa_e_do_provedor(self):
        keys = {"claude": {"subscription": "s1", "api_key": "k1"}, "codex": {"api_key": "k2"}, "deepseek": {"api_key": "k3"}}
        env = {"JIRA_TOKEN": "j", "SLACK_TOKEN": "s", "PR_TOKEN": "p", "AGENT_KEYS": json.dumps(keys),
               "JARVIS_SLACK_TOKEN_GRUPO_ACME": "ja-existia"}
        sdlc_ci.map_secrets(env, "grupo-acme", "claude")
        self.assertEqual(env["JIRA_API_TOKEN_GRUPO_ACME"], "j")
        self.assertEqual(env["JARVIS_SLACK_TOKEN_GRUPO_ACME"], "ja-existia")  # o que já estava definido não é trocado
        self.assertEqual(env["JARVIS_GITHUB_TOKEN_GRUPO_ACME"], "p")
        self.assertEqual((env["JARVIS_AGENT_CLAUDE_SUBSCRIPTION"], env["JARVIS_AGENT_CLAUDE_API_KEY"]), ("s1", "k1"))
        self.assertEqual((env["JARVIS_AGENT_CODEX_API_KEY"], env["JARVIS_AGENT_DEEPSEEK_API_KEY"]), ("k2", "k3"))
        self.assertNotIn("JARVIS_AGENT_CODEX_SUBSCRIPTION", env)

    def test_chaves_dos_provedores_recusam_lista_e_campo_desconhecido(self):
        for bad in ('{"claude": {"subscription": ["a", "b"]}}', '{"claude": {"credentials": "a"}}', "[1]", "{x"):
            with self.assertRaises(sdlc_ci.CiError, msg=bad):
                sdlc_ci.map_agent_keys({"AGENT_KEYS": bad})
        self.assertEqual(sdlc_ci.map_agent_keys({}), [])

    def test_configuracao_do_job_fora_do_repositorio_com_artefatos_do_runner(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = {"companies": [{"id": "acme", "artifacts": {"dir": "C:/dev/art", "projects_root": "C:/dev"}}, {"id": "outra"}]}
            env = {"JARVIS_CONFIG_JSON": json.dumps(cfg), "SDLC_ARTIFACTS_BASE": os.path.join(d, "art")}
            path = sdlc_ci.write_config(env, os.path.join(d, "tmp"))
            self.assertEqual(env["JARVIS_CONFIG"], path)
            with open(path, encoding="utf-8") as f:
                written = json.load(f)
            self.assertEqual(written["companies"][0]["artifacts"], {"dir": os.path.join(d, "art", "acme"), "projects_root": None})
            self.assertEqual(written["companies"][1]["artifacts"]["dir"], os.path.join(d, "art", "outra"))
            self.assertIsNone(sdlc_ci.write_config({}, d))
            with self.assertRaises(sdlc_ci.CiError):
                sdlc_ci.write_config({"JARVIS_CONFIG_JSON": "{quebrado"}, d)

    def test_retry_retoma_os_pendentes_e_para_quando_continua_sem_credencial(self):
        with tempfile.TemporaryDirectory() as d:
            repo, art = os.path.join(d, "loja"), os.path.join(d, "art")
            os.makedirs(repo)
            cfg = os.path.join(d, "cfg.json")
            write(cfg, json.dumps({"companies": [{"id": "acme", "artifacts": {"dir": art}}]}))
            for key in ("NN-1", "NN-2", "NN-3"):
                result = sr.new(key, "acme", "claude")
                result.update(status=sr.FAILED, limit=True)
                sr.save(os.path.join(art, "loja", "Plan", key, "sdlc"), result)
            old = os.environ.get("JARVIS_CONFIG")
            os.environ["JARVIS_CONFIG"] = cfg
            try:
                request = sdlc_ci.read_request(self.env(SDLC_COMMAND="retry", SDLC_KEY="", SDLC_ROOT=repo))
                codes = iter((0, 12))
                code, steps = sdlc_ci.execute(request, lambda argv: next(codes))
            finally:
                if old is None:
                    os.environ.pop("JARVIS_CONFIG", None)
                else:
                    os.environ["JARVIS_CONFIG"] = old
            self.assertEqual([(s[0], s[1], s[2]) for s in steps], [("resume", "NN-1", 0), ("resume", "NN-2", 12)])
            self.assertEqual(code, 0)


class WorkflowInstallTest(unittest.TestCase):
    def load(self):
        spec = importlib.util.spec_from_file_location("sdlc_github_install", os.path.join(ROOT, "setups", "github", "install.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_instala_nao_sobrescreve_o_que_foi_adaptado_e_forca_quando_pedido(self):
        mod = self.load()
        with tempfile.TemporaryDirectory() as repo:
            self.assertEqual({o for _, o in mod.install(repo, dry_run=True)}, {"installed"})
            self.assertFalse(os.path.exists(os.path.join(repo, ".github")))
            self.assertEqual({o for _, o in mod.install(repo)}, {"installed"})
            self.assertEqual({o for _, o in mod.install(repo)}, {"unchanged"})
            target = os.path.join(repo, ".github", "workflows", "jarvis-sdlc.yml")
            with open(target, "a", encoding="utf-8") as f:
                f.write("# adaptado pelo time\n")
            self.assertEqual(dict(mod.install(repo))["jarvis-sdlc.yml"], "differs")
            with open(target, encoding="utf-8") as f:
                self.assertIn("adaptado pelo time", f.read())
            self.assertEqual(dict(mod.install(repo, force=True))["jarvis-sdlc.yml"], "updated")

    def test_workflows_nao_colam_valores_de_fora_em_comandos(self):
        mod = self.load()
        self.assertEqual(mod.workflows(), ["jarvis-sdlc-close.yml", "jarvis-sdlc-intake.yml", "jarvis-sdlc-retry.yml", "jarvis-sdlc-test.yml", "jarvis-sdlc.yml"])
        for name in mod.workflows():
            with open(os.path.join(mod.SOURCE, name), encoding="utf-8") as f:
                text = f.read()
            in_run = False
            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith("run:"):
                    in_run = True
                elif in_run and stripped and not line.startswith(" " * 10):
                    in_run = False
                if in_run:  # nada do evento, das entradas nem de segredos dentro de um comando
                    for context in ("github.event", "inputs.", "secrets."):
                        self.assertNotIn(context, line, f"{name}: {stripped}")
            self.assertNotIn("merge", text.lower().replace("on_merge", "").replace("is merged", "").replace("the merge", "")
                             .replace("merged", ""), name)  # nenhum passo faz merge


class SlackTextTest(unittest.TestCase):
    def test_inicio_em_portugues_concorda_com_qualquer_segmento(self):
        self.assertIn("iniciando revisão por agentes (claude)", slack_notify.start_text("NN-1", "review", "claude", "pt-BR"))
        self.assertIn("iniciando desenvolvimento", slack_notify.start_text("NN-1", "run", "claude", "pt"))
        self.assertIn("publicado", slack_notify.closed_text("NN-1", "pt", "https://x/pull/8"))
        self.assertIn("https://x/pull/8", slack_notify.closed_text("NN-1", "pt", "https://x/pull/8"))


if __name__ == "__main__":
    unittest.main()
