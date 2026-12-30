"""jarvis-sdlc: aprovação `sdlc` nos checkpoints, blocos novos da configuração, contrato de resultado, adaptador de
ferramenta, cliente Jira, portão de entrada do card e a máquina de estados do orquestrador (com ferramenta e gates
falsos: nenhum teste chama uma LLM, o Jira ou o git)."""

import copy
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.join(ROOT, "setups"))

import agent_driver  # noqa: E402
import approval  # noqa: E402
import card_ready  # noqa: E402
import config_template as ct  # noqa: E402
import jira_client  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402

MARK = "sdlc (OK by Maria Souza, https://acme.slack.com/archives/C1/p1700000000)"
CARD = {"key": "NN-1", "status": "Approved", "summary": "Limit", "description": "Acceptance criteria\n- order above the limit waits"}


def config(**sdlc):
    block = {"enabled": True, "approvers": ["Maria Souza", "João Lima"], "attempts": 2,
             "jira_status": {"approved": "Approved", "in_progress": "In Progress", "in_review": None, "blocked": None, "done": None}}
    block.update(sdlc)
    return {"agents": {"default": None, "tools": {}}, "companies": [{"id": "acme", "sdlc": block}, {"id": "outra"}]}


class ApprovalSdlcTest(unittest.TestCase):
    def test_formato_com_aprovador_e_referencia_passa(self):
        for value in (MARK, "sdlc (OK de João Lima, thread 1700000000.123)", "SDLC (ok por Ana, msg-42)"):
            self.assertEqual(approval.check_approval(value, "Aprovado por"), [], value)
            self.assertEqual(approval.check_approval(value, "Modo de avanço", require_authorized=False), [], value)

    def test_sdlc_sem_aprovador_ou_sem_referencia_reprova(self):
        for value in ("sdlc", "sdlc (OK by Maria)", "sdlc (OK by , link)", "sdlc (OK by <approver>, <reference>)",
                      "sdlc - approved", "sdlc (Maria, link)"):
            problems = approval.check_approval(value, "Aprovado por")
            self.assertEqual(len(problems), 1, value)
            self.assertIn("sdlc advance without who approved", problems[0])

    def test_sdlc_nao_abre_brecha_para_aprovacao_presumida(self):
        problems = approval.check_approval("sdlc (OK by Maria, non-interactive session)", "Aprovado por")
        self.assertTrue(any("never presumed" in p for p in problems))

    def test_regras_anteriores_inalteradas(self):
        self.assertEqual(approval.check_approval("Maria", "Aprovado por"), [])
        self.assertEqual(len(approval.check_approval("avanço automático autorizado pelo usuário", "Aprovado por")), 1)
        self.assertEqual(approval.check_approval('automático ("sem pedir confirmação")', "Modo de avanço", require_authorized=False), [])


class ConfigBlocksTest(unittest.TestCase):
    def test_blocos_novos_entram_nulos_sem_mudar_valores(self):
        cfg = {"language": "pt-BR", "rtk": {"enabled": True}, "companies": [{"id": "acme", "jira": {"email": "a@b.c"}}]}
        before = copy.deepcopy(cfg)
        added, _ = ct.upgrade(cfg)
        self.assertEqual(cfg["language"], before["language"])
        self.assertEqual(cfg["rtk"]["enabled"], True)
        self.assertEqual(cfg["companies"][0]["jira"]["email"], "a@b.c")
        self.assertIsNone(cfg["agents"]["default"])
        self.assertEqual(set(cfg["agents"]["tools"]), {"claude", "codex", "copilot", "antigravity", "gemini", "deepseek"})
        self.assertIsNone(cfg["agents"]["tools"]["claude"]["subscription"])
        self.assertIsNone(cfg["agents"]["tools"]["deepseek"]["api_key"])
        self.assertEqual(cfg["agents"]["tools"]["gemini"]["driver"], "antigravity")
        self.assertNotIn("credentials", cfg["agents"]["tools"]["claude"])
        self.assertNotIn("wait_s", cfg["agents"])
        self.assertEqual(cfg["dashboard"], {"url": None, "public_url": None, "token": None})
        self.assertIsNone(cfg["companies"][0]["sdlc"]["enabled"])
        self.assertIsNone(cfg["companies"][0]["sdlc"]["jira_status"]["approved"])
        self.assertIn("agents", added)
        self.assertIn("companies[acme].sdlc", added)
        added, _ = ct.upgrade({"agents": {"default": "codex"}, "companies": [{"id": "acme", "sdlc": {"enabled": True}}]})
        self.assertIn("agents.order", added)
        self.assertIn("companies[acme].sdlc.approvers", added)
        self.assertNotIn("agents.default", added)
        _, unknown = ct.upgrade({"agents": {"wait_s": 5, "tools": {"claude": {"credentials": ["a"]}}}})
        self.assertEqual(sorted(unknown), ["agents.tools.claude.credentials", "agents.wait_s"])  # chaves que saíram

    def test_segunda_passada_nao_acrescenta_nada(self):
        cfg = ct.template()
        cfg["companies"] = [copy.deepcopy(ct.COMPANY)]
        self.assertEqual(ct.upgrade(cfg), ([], []))

    def test_exemplo_em_disco_e_o_modelo(self):
        with open(ct.EXAMPLE_PATH, encoding="utf-8") as f:
            self.assertEqual(json.load(f), ct.template())

    def test_blocos_nulos_significam_desligado(self):
        cfg = ct.template()
        cfg["companies"] = [dict(copy.deepcopy(ct.COMPANY), id="acme")]
        block = card_ready.sdlc_block(cfg, "acme")
        self.assertEqual(card_ready.check(block, None, CARD), ["jarvis-sdlc is not turned on for the company (companies[].sdlc.enabled = true)"])
        self.assertEqual(agent_driver.default_tool(cfg), "claude")


class ResultTest(unittest.TestCase):
    def test_grava_le_e_codigo_de_saida(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(sr.load(d))
            result = sr.new("NN-1", "acme", "claude")
            sr.stage_entry(result, "tasks")["status"] = "done"
            sr.save(d, result)
            loaded = sr.load(d)
            self.assertTrue(sr.stage_done(loaded, "tasks"))
            self.assertFalse(sr.stage_done(loaded, "execute"))
            for status, code in ((sr.DONE, 0), (sr.NEEDS_INPUT, 10), (sr.AWAITING_APPROVAL, 11), (sr.FAILED, 1)):
                loaded["status"] = status
                self.assertEqual(sr.exit_code(loaded), code)
            loaded["limit"] = True
            self.assertEqual(sr.exit_code(loaded), 12)

    def test_stage_json_valido_e_invalido(self):
        self.assertEqual(sr.check_stage({"status": "done", "summary": "ok"}), [])
        self.assertEqual(sr.check_stage({"status": "needs_input", "summary": "x", "question": {"text": "Qual?", "options": ["a"]}}), [])
        self.assertTrue(sr.check_stage({"status": "done"}))
        self.assertTrue(sr.check_stage({"status": "ok", "summary": "x"}))
        self.assertTrue(sr.check_stage({"status": "needs_input", "summary": "x"}))
        self.assertTrue(sr.check_stage({"status": "failed", "summary": "x"}))
        self.assertTrue(sr.check_stage(["done"]))

    def test_stage_json_ausente_ou_quebrado(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "stage.json")
            self.assertIsNone(sr.read_stage(path)[0])
            with open(path, "w", encoding="utf-8") as f:
                f.write("{not json")
            data, problems = sr.read_stage(path)
            self.assertIsNone(data)
            self.assertIn("not valid JSON", problems[0])


class FakeProc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class DriverTest(unittest.TestCase):
    def test_comando_padrao_do_claude_e_sobrescritas(self):
        argv = agent_driver.build_command("claude")
        self.assertEqual(argv[:4], ["claude", "-p", "--output-format", "json"])
        self.assertIn("--permission-mode", argv)
        argv = agent_driver.build_command("claude", {"command": "npx claude", "args": ["--permission-mode", "plan"],
                                                     "models": {"default": "m-padrao", "validation": "m-revisao"}}, role="validation")
        self.assertEqual(argv, ["npx", "claude", "-p", "--output-format", "json", "--permission-mode", "plan", "--model", "m-revisao"])
        self.assertEqual(agent_driver.build_command("claude", {"models": {"default": "m"}}, role="tasks")[-2:], ["--model", "m"])

    def test_ferramenta_desconhecida_e_recusada(self):
        with self.assertRaises(agent_driver.DriverError):
            agent_driver.build_command("outra")

    def test_copilot_pela_documentacao(self):
        self.assertEqual(agent_driver.build_command("copilot"), ["copilot", "-s", "--no-ask-user", "--allow-all-tools"])
        argv = agent_driver.build_command("copilot", {"models": {"default": "m1", "review": "m2"}}, role="review", dirs=["/art/P"])
        self.assertEqual(argv[-2:], ["--model=m2", "--add-dir=/art/P"])
        narrow = agent_driver.build_command("copilot", {"args": ["--allow-tool=write, shell(git:*)"]})
        self.assertEqual(narrow, ["copilot", "-s", "--no-ask-user", "--allow-tool=write, shell(git:*)"])
        driver = agent_driver.DRIVERS["copilot"]
        self.assertEqual((driver["credential_env"], driver["api_key_env"], driver["validated"]), ("COPILOT_GITHUB_TOKEN", None, False))
        seen = {}

        def popen(argv, **kw):
            seen.update(argv=argv, stdin=kw.get("input"))
            return FakeProc(0, "  Etapa concluída.\n")
        run = agent_driver.run("copilot", "faça a etapa", popen=popen, wanted=("usage", "skills"))
        self.assertTrue(run["ok"])
        self.assertEqual(run["text"], "Etapa concluída.")
        self.assertIsNone(run["usage"])
        self.assertEqual(sorted(run["reduced"]), ["skills", "usage"])
        limited = agent_driver.run("copilot", "p", popen=lambda argv, **kw: FakeProc(1, "", "You have no premium requests left"))
        self.assertTrue(limited["limit"])

    def test_toda_ferramenta_declara_todas_as_capacidades(self):
        for tool in agent_driver.tools():
            self.assertEqual(set(agent_driver.capabilities(tool)), set(agent_driver.CAPABILITY_NAMES), tool)
        self.assertEqual(agent_driver.reduced_features("claude", ("structured_output", "subagents", "usage")), [])
        self.assertEqual(agent_driver.reduced_features("copilot", ("structured_output", "subagents", "usage")),
                         ["structured_output", "subagents", "usage"])

    def test_run_le_resposta_e_uso_do_claude(self):
        seen = {}

        def popen(argv, **kw):
            seen.update(argv=argv, input=kw["input"], cwd=kw["cwd"])
            return FakeProc(0, json.dumps({"type": "result", "result": "feito", "is_error": False, "total_cost_usd": 0.42,
                                           "num_turns": 7, "usage": {"input_tokens": 10, "output_tokens": 20}}))
        run = agent_driver.run("claude", "PROMPT", cwd="/repo", popen=popen)
        self.assertTrue(run["ok"])
        self.assertEqual((run["text"], run["usage"]["cost_usd"], run["usage"]["output_tokens"]), ("feito", 0.42, 20))
        self.assertEqual((seen["input"], seen["cwd"]), ("PROMPT", "/repo"))
        self.assertFalse(run["limit"])

    def test_run_falha_limite_e_tempo(self):
        run = agent_driver.run("claude", "p", popen=lambda argv, **kw: FakeProc(1, "", "Claude usage limit reached. Resets at 5pm"))
        self.assertEqual((run["ok"], run["limit"]), (False, True))
        run = agent_driver.run("claude", "p", popen=lambda argv, **kw: FakeProc(1, "", "boom"))
        self.assertEqual((run["ok"], run["limit"]), (False, False))
        run = agent_driver.run("claude", "p", popen=lambda argv, **kw: FakeProc(0, json.dumps({"result": "x", "is_error": True})))
        self.assertFalse(run["ok"])

        def slow(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 1, output="parcial", stderr="")
        run = agent_driver.run("claude", "p", popen=slow)
        self.assertEqual((run["ok"], run["timeout"], run["exit"]), (False, True, 124))

    def test_saida_que_nao_e_json_vira_texto(self):
        self.assertEqual(agent_driver.parse_output("claude-json", "texto solto"), ("texto solto", None, False, 0))
        self.assertEqual(agent_driver.parse_output("text", " oi \n"), ("oi", None, False, 0))

    def test_pastas_extras_e_acoes_recusadas(self):
        argv = agent_driver.build_command("claude", dirs=["/art/Projeto"])
        self.assertEqual(argv[-2:], ["--add-dir", "/art/Projeto"])
        self.assertEqual(agent_driver.build_command("copilot", {"command": "copilot -p"}, dirs=["/art"])[-1], "--add-dir=/art")
        out = json.dumps({"result": "x", "permission_denials": [{"tool_name": "PowerShell"}]})
        run = agent_driver.run("claude", "p", popen=lambda argv, **kw: FakeProc(0, out))
        self.assertEqual((run["ok"], run["denials"]), (True, 1))

    def test_limite_nao_e_inferido_de_uma_execucao_ok(self):
        run = agent_driver.run("claude", "p", popen=lambda argv, **kw: FakeProc(0, json.dumps({"result": "explained the rate limit"})))
        self.assertEqual((run["ok"], run["limit"]), (True, False))

    def test_ambiente_nao_leva_a_sessao_de_outra_ferramenta(self):
        outer = {"PATH": "p", "CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "abc", "CLAUDE_CODE_OAUTH_TOKEN": "tok",
                 "CODEX_THREAD_ID": "t1", "CODEX_HOME": "/home/.codex"}
        copilot = agent_driver.tool_env("copilot", outer)
        self.assertEqual(copilot, {"PATH": "p", "CLAUDE_CODE_OAUTH_TOKEN": "tok", "JARVIS_TOOL": "copilot"})
        claude = agent_driver.tool_env("claude", outer)
        self.assertEqual((claude.get("CLAUDECODE"), claude.get("CLAUDE_CODE_SESSION_ID")), ("1", "abc"))
        self.assertFalse({"CODEX_THREAD_ID", "CODEX_HOME"} & set(claude))
        codex = agent_driver.tool_env("codex", outer)
        self.assertEqual(codex.get("CODEX_HOME"), "/home/.codex")  # é configuração da própria ferramenta
        self.assertFalse({"CLAUDECODE", "CLAUDE_CODE_SESSION_ID"} & set(codex))
        self.assertEqual(outer["CLAUDECODE"], "1")  # o ambiente recebido não é alterado

    def test_run_entrega_o_ambiente_limpo_e_o_digest_nao_omite_regra(self):
        import validate_constitution
        seen = {}

        def popen(argv, **kw):
            seen["env"] = kw["env"]
            return FakeProc(0, "feito")
        agent_driver.run("copilot", "p", popen=popen, env={"PATH": "p", "CLAUDECODE": "1"})
        self.assertNotIn("CLAUDECODE", seen["env"])
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "CLAUDE.md"), "w", encoding="utf-8") as f:
                f.write("# rules\n")
            # Orquestrador iniciado de dentro do Claude Code: sem a limpeza, o digest da etapa (rodada por outra
            # ferramenta) deixaria as regras do CLAUDE.md para um arquivo que essa ferramenta não carrega.
            self.assertEqual(validate_constitution.loaded_instruction_files(root, env={"CLAUDECODE": "1"}), ["CLAUDE.md"])
            self.assertEqual(validate_constitution.loaded_instruction_files(root, env=seen["env"]), [])


class FakeResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8") if payload is not None else b""

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeJira:
    """Abre as requisições do cliente contra um card em memória."""

    def __init__(self, status="Approved"):
        self.status, self.calls, self.comments = status, [], []

    def __call__(self, req, timeout=None):
        method, url = req.get_method(), req.full_url
        self.calls.append((method, url, req.get_header("Authorization")))
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        if url.endswith("/transitions") and method == "GET":
            return FakeResponse({"transitions": [{"id": "31", "name": "Start", "to": {"name": "In Progress"}},
                                                 {"id": "41", "name": "Block", "to": {"name": "Blocked"}}]})
        if url.endswith("/transitions"):
            self.status = {"31": "In Progress", "41": "Blocked"}[body["transition"]["id"]]
            return FakeResponse(None)
        if "/comment" in url and method == "POST":
            self.comments.append(jira_client.adf_text(body["body"]).strip())
            return FakeResponse({"id": "900"})
        if "/comment" in url:
            return FakeResponse({"total": 1, "comments": [{"id": "1", "author": {"displayName": "Ana"}, "created": "2026-12-01",
                                                          "body": jira_client.to_adf("primeira linha\nsegunda")}]})
        if "/issue/NN-404" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b'{"errorMessages":["Issue does not exist"]}'))
        return FakeResponse({"key": "NN-1", "fields": {"summary": "Limite", "status": {"name": self.status},
                                                       "issuetype": {"name": "Story"},
                                                       "description": jira_client.to_adf("Critérios de aceite\n- pedido aguarda")}})


class JiraClientTest(unittest.TestCase):
    def client(self, fake=None):
        return jira_client.Client("https://acme.atlassian.net/", "bot@acme.com", "segredo", opener=fake or FakeJira())

    def test_le_o_card_reduzido(self):
        fake = FakeJira()
        issue = self.client(fake).get_issue("NN-1")
        self.assertEqual((issue["status"], issue["type"], issue["url"]), ("Approved", "Story", "https://acme.atlassian.net/browse/NN-1"))
        self.assertIn("Critérios de aceite", issue["description"])
        self.assertTrue(fake.calls[0][2].startswith("Basic "))
        self.assertNotIn("segredo", fake.calls[0][2])

    def test_comentarios_e_novo_comentario(self):
        fake = FakeJira()
        client = self.client(fake)
        self.assertEqual(client.comments("NN-1")[0]["text"], "primeira linha\nsegunda")
        self.assertEqual(client.add_comment("NN-1", "linha 1\nlinha 2"), "900")
        self.assertEqual(fake.comments, ["linha 1\nlinha 2"])

    def test_transicao_pelo_nome_do_status_ou_da_transicao(self):
        fake = FakeJira()
        client = self.client(fake)
        self.assertEqual(client.transition("NN-1", "in progress"), "moved")
        self.assertEqual(fake.status, "In Progress")
        self.assertEqual(client.transition("NN-1", "In Progress"), "already")
        self.assertEqual(client.transition("NN-1", "Block"), "moved")
        with self.assertRaises(jira_client.JiraError) as ctx:
            client.transition("NN-1", "Done")
        self.assertEqual(ctx.exception.code, 4)
        self.assertIn("Blocked", str(ctx.exception))

    def test_erro_do_jira_e_credencial_incompleta(self):
        with self.assertRaises(jira_client.JiraError) as ctx:
            self.client().get_issue("NN-404")
        self.assertEqual(ctx.exception.code, 3)
        self.assertNotIn("segredo", str(ctx.exception))
        with self.assertRaises(jira_client.JiraError) as ctx:
            jira_client.Client("https://acme.atlassian.net", "bot@acme.com", "")
        self.assertEqual(ctx.exception.code, 2)

    def test_credenciais_so_da_empresa_pedida(self):
        cfg = {"companies": [
            {"id": "acme", "jira": {"base_url": "https://acme.atlassian.net", "email": "bot@acme.com", "token": "t-acme"}},
            {"id": "outra", "jira": {"base_url": "https://outra.atlassian.net", "email": "bot@outra.com", "token": ""}},
        ]}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "jarvis.config.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cfg, f)
            fake = FakeJira()
            jira_client.from_company("acme", path, opener=fake).get_issue("NN-1")
            self.assertTrue(fake.calls[0][1].startswith("https://acme.atlassian.net/"))
            env = os.environ.pop("JIRA_API_TOKEN_OUTRA", None)
            try:
                with self.assertRaises(jira_client.JiraError) as ctx:  # sem token próprio: nunca usa o de outra empresa
                    jira_client.from_company("outra", path, opener=fake)
                self.assertEqual(ctx.exception.code, 2)
                with self.assertRaises(jira_client.JiraError):
                    jira_client.from_company("desconhecida", path, opener=fake)
            finally:
                if env is not None:
                    os.environ["JIRA_API_TOKEN_OUTRA"] = env


class CardReadyTest(unittest.TestCase):
    def setUp(self):
        self.block = card_ready.sdlc_block(config(), "acme")
        self.approval = {"approver": "maria souza", "reference": "https://x/p1"}

    def test_pronto(self):
        self.assertEqual(card_ready.check(self.block, self.approval, CARD), [])

    def test_aprovador_com_acento_e_caixa_diferentes(self):
        self.assertEqual(card_ready.check(self.block, {"approver": "JOAO LIMA", "reference": "r"}, CARD), [])

    def test_cada_motivo_de_recusa(self):
        cases = (
            (self.block, None, CARD, "no approval record"),
            (self.block, {"approver": "Pedro", "reference": "r"}, CARD, "is not an approver"),
            (self.block, {"approver": "Maria Souza", "reference": ""}, CARD, "no reference"),
            (self.block, {"approver": "", "reference": "r"}, CARD, "does not say who approved"),
            (dict(self.block, approvers=[]), self.approval, CARD, "no approver configured"),
            (self.block, self.approval, dict(CARD, description="Só um título"), "no acceptance criteria"),
            (self.block, self.approval, dict(CARD, status="To Do"), "not in 'Approved'"),
            (dict(self.block, enabled=None), self.approval, CARD, "not turned on"),
        )
        for block, appr, card, expected in cases:
            problems = card_ready.check(block, appr, card)
            self.assertTrue(any(expected in p for p in problems), (expected, problems))

    def test_criterios_em_checklist_e_em_cenario(self):
        for description in ("- [ ] pedido acima do limite aguarda", "Dado um pedido alto quando salvo então aguarda",
                            "Given an order When saved Then it waits", "## Critérios de aceitação\n1. aguarda"):
            self.assertEqual(card_ready.check_card(self.block, dict(CARD, description=description)), [], description)

    def test_sem_status_configurado_nao_exige_status(self):
        block = dict(self.block, jira_status={"approved": None})
        self.assertEqual(card_ready.check(block, self.approval, dict(CARD, status="Qualquer")), [])

    def test_empresa_sem_bloco(self):
        self.assertEqual(card_ready.sdlc_block(config(), "outra"), {})
        self.assertEqual(card_ready.sdlc_block({}, "acme"), {})


class FakeTool:
    """Ferramenta falsa: a cada chamada escreve o stage.json que o roteiro manda (ou nada)."""

    def __init__(self, script=None, reduced=()):
        self.script = script or {}
        self.calls, self.prompts, self.reduced = [], [], list(reduced)

    def __call__(self, prompt, stage, ctx):
        self.calls.append(stage)
        self.prompts.append(prompt)
        steps = self.script.get(stage)
        step = (steps.pop(0) if steps else None) or {"status": "done", "summary": f"{stage} ok"}
        if step.get("limit"):
            return {"ok": False, "limit": True, "exit": 1, "reduced": self.reduced}
        if step.get("silent"):
            return {"ok": False, "limit": False, "exit": 3, "stderr": "crash", "reduced": self.reduced}
        os.makedirs(ctx.sdlc_dir, exist_ok=True)
        with open(ctx.stage_file, "w", encoding="utf-8") as f:
            json.dump(step, f)
        return {"ok": True, "limit": False, "exit": 0, "reduced": self.reduced,
                "usage": {"input_tokens": 100, "output_tokens": 10, "cost_usd": 0.5}}


class FakeGates:
    def __init__(self, red=None):
        self.red = dict(red or {})  # script -> quantas vezes falha antes de passar
        self.calls = []

    def __call__(self, argv, ctx):
        self.calls.append(argv)
        left = self.red.get(argv[0], 0)
        if left:
            self.red[argv[0]] = left - 1
            return 1, f"{argv[0]}: ERROR criterion AC-2 without a test"
        return 0, "ok"


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.jira = []

    def make(self, tool=None, gates=None, cfg=None, name="claude"):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg or config(), tool=name)
        self.tool, self.gates = tool or FakeTool(), gates or FakeGates()
        return sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.gates, acceptance=lambda c: self.acceptance,
                                     jira=lambda c, status, comment=None: self.jira.append((status, comment)), out=lambda *_: None)

    acceptance = False   # the company of these tests has no acceptance tests, unless a test turns them on

    def planned_and_approved(self, **kw):
        orch = self.make(**kw)
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(orch.approve("Maria Souza", "https://x/p1"), 0)
        return orch

    def test_planejamento_termina_aguardando_aprovacao(self):
        orch = self.make()
        self.assertEqual(orch.plan(), 11)
        result = sr.load(self.dir)
        self.assertEqual(result["status"], sr.AWAITING_APPROVAL)
        self.assertEqual(self.tool.calls, ["constitution", "specify", "plan"])
        self.assertEqual([g[0] for g in self.gates.calls], ["validate_constitution.py", "validate_spec.py", "validate_plan.py"])
        self.assertNotIn("--checkpoint", self.gates.calls[1])
        self.assertEqual(self.gates.calls[1][-4:], ["--company", "acme", "--root", os.path.abspath(self.tmp.name)])

    def test_run_recusa_sem_planejamento_e_sem_aprovacao(self):
        orch = self.make()
        with self.assertRaises(sdlc_run.UsageError):
            orch.run(CARD)
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(orch.run(CARD), 11)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"]), (sr.AWAITING_APPROVAL, "card-not-ready"))
        self.assertEqual(self.tool.calls, ["constitution", "specify", "plan"])  # nenhuma etapa de desenvolvimento rodou

    def test_aprovacao_so_de_quem_esta_na_lista(self):
        orch = self.make()
        with self.assertRaises(sdlc_run.UsageError):
            orch.approve("Maria Souza", "r")  # nada planejado ainda
        orch.plan()
        self.assertEqual(orch.approve("Pedro", "https://x/p1"), 1)
        self.assertEqual(orch.approve("Maria Souza", ""), 1)
        self.assertIsNone(orch.ctx.approval())
        self.assertEqual(orch.approve("maria souza", "https://x/p1"), 0)
        self.assertEqual(orch.ctx.approval()["approver"], "maria souza")
        self.assertEqual(self.jira[-1][0], "approved")

    def test_caminho_feliz_ate_done(self):
        orch = self.planned_and_approved()
        self.assertEqual(orch.run(CARD), 0)
        result = sr.load(self.dir)
        self.assertEqual(result["status"], sr.DONE)
        self.assertEqual(self.tool.calls[3:], ["approve", "tasks", "execute", "validation", "delivery"])  # push não chama a ferramenta
        self.assertEqual([s["name"] for s in result["stages"]], list(sdlc_run.STAGE_NAMES))
        self.assertEqual([s["name"] for s in result["stages"] if s["status"] != "done"], ["tests", "ci"])  # nothing configured
        self.assertEqual(sr.stage_entry(result, "tests")["status"], "skipped")
        gates = [g[0] for g in self.gates.calls[3:]]
        self.assertEqual(gates, ["validate_spec.py", "validate_plan.py", "validate_tasks.py", "validate_state.py",
                                 "validate_validation.py", "push_feature.py", "validate_resume.py", "open_pr.py"])
        self.assertIn("--checkpoint", self.gates.calls[3])
        self.assertEqual([j[0] for j in self.jira], ["picked", "approved", "in_progress", "in_review"])
        self.assertEqual(sr.stage_entry(result, "execute")["usage"]["cost_usd"], 0.5)
        self.assertIsNone(sr.stage_entry(result, "push")["tool"])

    def test_gate_de_tasks_exige_o_cabecalho_do_ciclo(self):
        orch = self.planned_and_approved()
        self.assertEqual(orch.run(CARD), 0)
        tasks_gate = next(g for g in self.gates.calls if g[0] == "validate_tasks.py")
        self.assertIn("--require-cycle", tasks_gate)

    def test_tarefas_sem_red_ficam_no_resultado_do_card(self):
        orch = self.planned_and_approved()
        orch.ctx.artifacts_dir = self.tmp.name
        log = os.path.join(self.tmp.name, "Plan", "NN-1", "gate-log.jsonl")
        with open(log, "w", encoding="utf-8") as f:
            f.write(json.dumps({"level": "red", "task": "T1", "result": "PASS"}) + "\n")
            f.write(json.dumps({"level": "quick", "task": "t2", "result": "PASS", "no_red": "refactoring, no behavior change"}) + "\n")
            f.write("not json\n")
            f.write(json.dumps({"level": "quick", "task": "T3", "result": "PASS", "no_red": None}) + "\n")
        self.assertEqual(orch.run(CARD), 0)
        result = sr.load(self.dir)
        self.assertEqual(sr.stage_entry(result, "execute")["no_red"], [{"task": "T2", "reason": "refactoring, no behavior change"}])
        self.assertNotIn("no_red", sr.stage_entry(result, "tasks"))

    def test_sem_gate_log_nao_ha_tarefas_sem_red(self):
        orch = self.planned_and_approved()
        orch.ctx.artifacts_dir = self.tmp.name
        self.assertEqual(orch.run(CARD), 0)
        self.assertNotIn("no_red", sr.stage_entry(sr.load(self.dir), "execute"))

    def test_plan_pulado_nao_exige_checkpoint_do_plano(self):
        tool = FakeTool({"plan": [{"status": "done", "summary": "Small: no plan", "skipped": True}]})
        orch = self.planned_and_approved(tool=tool)
        self.assertEqual(sr.stage_entry(sr.load(self.dir), "plan")["status"], "skipped")
        self.assertNotIn("validate_plan.py", [g[0] for g in self.gates.calls])
        self.assertEqual(orch.run(CARD), 0)
        self.assertNotIn("validate_plan.py", [g[0] for g in self.gates.calls])

    def test_etapa_obrigatoria_nao_pode_ser_pulada(self):
        tool = FakeTool({"specify": [{"status": "done", "summary": "x", "skipped": True}]})
        orch = self.make(tool=tool)
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(self.tool.calls.count("specify"), 2)
        self.assertIn("mandatory and cannot be skipped", self.tool.prompts[2])

    def test_gate_vermelho_volta_para_a_etapa_com_a_saida(self):
        orch = self.make(gates=FakeGates({"validate_spec.py": 1}))
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(self.tool.calls, ["constitution", "specify", "specify", "plan"])
        retry = self.tool.prompts[2]
        self.assertIn("Attempt 2 of 2", retry)
        self.assertIn("criterion AC-2 without a test", retry)
        self.assertEqual(sr.stage_entry(sr.load(self.dir), "specify")["attempts"], 2)

    def test_gate_vermelho_ate_o_limite_falha(self):
        orch = self.make(gates=FakeGates({"validate_spec.py": 9}))
        self.assertEqual(orch.plan(), 1)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stage"], result["stop"]), (sr.FAILED, "specify", "gate-red"))
        self.assertEqual(self.tool.calls, ["constitution", "specify", "specify"])
        self.assertIn("AC-2", result["error"])

    def test_etapa_sem_stage_json_e_repetida_e_depois_falha(self):
        orch = self.make(tool=FakeTool({"constitution": [{"silent": True}, {"silent": True}]}))
        self.assertEqual(orch.plan(), 1)
        self.assertIn("without a valid stage.json", self.tool.prompts[1])
        self.assertIn("exit 3", self.tool.prompts[1])
        self.assertEqual(self.gates.calls, [])  # sem resultado da etapa, o gate nem roda

    def test_pergunta_resposta_e_retomada(self):
        question = {"text": "O limite vale por pedido ou por cliente?", "options": ["Pedido", "Cliente"], "stop": "clarify-question"}
        tool = FakeTool({"specify": [{"status": "needs_input", "summary": "dúvida", "question": question}]})
        orch = self.make(tool=tool)
        self.assertEqual(orch.plan(), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stage"], result["stop"]), (sr.NEEDS_INPUT, "specify", "clarify-question"))
        self.assertEqual(result["question"]["options"], ["Pedido", "Cliente"])
        self.assertEqual(self.gates.calls[-1][0], "validate_constitution.py")  # a pergunta não passa pelo gate
        with self.assertRaises(sdlc_run.UsageError):
            orch.answer("  ")
        orch.answer("Por pedido", by="João Lima")
        self.assertEqual(orch.resume(), 11)
        self.assertEqual(self.tool.calls, ["constitution", "specify", "specify", "plan"])  # constitution não roda de novo
        prompt = self.tool.prompts[2]
        self.assertIn("O limite vale por pedido ou por cliente?", prompt)
        self.assertIn("Por pedido", prompt)
        self.assertIn("João Lima", prompt)
        with self.assertRaises(sdlc_run.UsageError):
            orch.answer("de novo")  # não há pergunta pendente

    def test_resposta_guardada_sem_segredo_e_com_limite(self):
        question = {"text": "Qual o endpoint?", "options": [], "stop": "clarify-question"}
        tool = FakeTool({"specify": [{"status": "needs_input", "summary": "dúvida", "question": question}]})
        orch = self.make(tool=tool)
        self.assertEqual(orch.plan(), 10)
        orch.answer("use token=abc123segredo e ghp_" + "a" * 30 + " " + "x" * 5000, by="João Lima")
        kept = sr.read_jsonl(self.dir, sr.ANSWERS_FILE)[-1]["text"]
        self.assertNotIn("abc123segredo", kept)
        self.assertNotIn("ghp_", kept)
        self.assertLess(len(kept), sdlc_run.ANSWER_MAX + 60)
        self.assertTrue(kept.endswith("characters]"))
        self.assertEqual(orch.resume(), 11)
        self.assertNotIn("abc123segredo", self.tool.prompts[2])   # a etapa recebe o que foi guardado

    def test_falha_declarada_pela_etapa(self):
        tool = FakeTool({"constitution": [{"status": "failed", "summary": "x", "error": "card de outra empresa", "stop": "card-other-company"}]})
        orch = self.make(tool=tool)
        self.assertEqual(orch.plan(), 1)
        result = sr.load(self.dir)
        self.assertEqual((result["stop"], result["error"]), ("card-other-company", "card de outra empresa"))

    def test_limite_da_ferramenta(self):
        orch = self.planned_and_approved(tool=FakeTool({"execute": [{"limit": True}]}))
        self.assertEqual(orch.run(CARD), 12)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["limit"], result["stage"]), (sr.FAILED, True, "execute"))
        self.assertEqual(self.jira[-1][0], "blocked")
        self.tool.script = {}
        self.assertEqual(orch.resume(), 0)  # com credencial disponível, continua de onde parou
        self.assertEqual(self.tool.calls.count("tasks"), 1)
        self.assertEqual(self.tool.calls.count("execute"), 2)

    def test_ferramenta_que_nao_inicia_falha_sem_deixar_a_etapa_em_andamento(self):
        def broken(prompt, stage, ctx):
            raise agent_driver.DriverError("executable not found in PATH: codex")
        orch = self.make(tool=broken, name="codex")
        self.assertEqual(orch.plan(), 1)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"]), (sr.FAILED, "tool-unavailable"))
        self.assertEqual(sr.stage_entry(result, "constitution")["status"], "failed")

    def test_push_recusado_vira_pergunta(self):
        orch = self.planned_and_approved(gates=FakeGates({"push_feature.py": 1}))
        self.assertEqual(orch.run(CARD), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stage"], result["stop"]), (sr.NEEDS_INPUT, "push", "push-rejected"))
        self.assertNotIn("delivery", self.tool.calls)

    def test_cada_recusa_do_push_diz_o_que_corrigir_e_nenhuma_resposta_destrava(self):
        class RefusedGates(FakeGates):
            word = "PROTECTED"

            def __call__(self, argv, ctx):
                if argv[0] == "push_feature.py" and self.word:
                    self.calls.append(argv)
                    return 3, f"result={self.word} branch=main"
                return super().__call__(argv, ctx)
        expected = {"PROTECTED": ("push-protected", "protected"), "REJECTED": ("push-rejected", "refused the push"),
                    "REMOTE_MOVED": ("push-moved", "moved it"), "BLOCKED": ("push-blocked", "did not start"),
                    "FORBIDDEN": ("push-forbidden", "main or master"), "WRONG_ACCOUNT": ("push-account", "never another account")}
        orch = self.planned_and_approved(gates=RefusedGates())
        self.assertEqual(orch.run(CARD), 10)
        for word, (stop, said) in expected.items():
            self.gates.word = word
            orch.answer("proceed", by="Ana Lima")          # nem "proceed" publica: o push roda de novo, igual
            self.assertEqual(orch.resume(), 10)
            result = sr.load(self.dir)
            self.assertEqual((result["stop"], result["question"]["stop"]), (stop, stop))
            self.assertIn(said, result["question"]["text"])
            self.assertEqual(result["question"]["options"], ["try again"])
        pushes = [g for g in self.gates.calls if g[0] == "push_feature.py"]
        self.assertFalse(any("--allow-protected" in g or "--force" in g for g in pushes))
        self.gates.word = None                              # a causa foi corrigida: qualquer resposta segue
        orch.answer("corrigido", by="Ana Lima")
        self.assertEqual(orch.resume(), 0)

    def test_conflito_com_a_base_vira_pergunta_e_proceed_publica_mesmo_assim(self):
        class ConflictGates(FakeGates):
            def __call__(self, argv, ctx):
                if argv[0] == "push_feature.py" and "--allow-conflict" not in argv:
                    self.calls.append(argv)
                    return 5, "  ERROR the branch conflicts with origin/main\nresult=CONFLICT base=origin/main files=1"
                return super().__call__(argv, ctx)
        orch = self.planned_and_approved(gates=ConflictGates(), cfg=config(run_decisions="ask"))
        self.assertEqual(orch.run(CARD), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stage"], result["stop"]), (sr.NEEDS_INPUT, "push", "base-conflict"))
        self.assertIn("proceed", result["question"]["options"])
        self.assertNotIn("delivery", self.tool.calls)
        orch.answer("base trazida para a branch", by="Ana Lima")  # outra resposta: confere de novo, sem a flag
        self.assertEqual(orch.resume(), 10)
        self.assertEqual(sr.load(self.dir)["stop"], "base-conflict")
        orch.answer("proceed", by="Ana Lima")
        self.assertEqual(orch.resume(), 0)
        pushes = [g for g in self.gates.calls if g[0] == "push_feature.py"]
        self.assertEqual(["--allow-conflict" in g for g in pushes], [False, False, True])
        self.assertEqual(sr.stage_entry(sr.load(self.dir), "push")["conflict_accepted_by"], "Ana Lima")
        self.assertIn("delivery", self.tool.calls)

    def test_run_de_novo_depois_de_iniciado_nao_exige_o_status_aprovado(self):
        orch = self.planned_and_approved(gates=FakeGates({"validate_state.py": 9}))
        self.assertEqual(orch.run(CARD), 1)
        self.gates.red = {}
        self.assertEqual(orch.run(dict(CARD, status="Blocked")), 0)

    def test_run_a_partir_de_uma_etapa(self):
        orch = self.planned_and_approved()
        self.assertEqual(orch.run(CARD), 0)
        before = len(self.tool.calls)
        self.assertEqual(orch.run(CARD, start="validation"), 0)
        self.assertEqual(self.tool.calls[before:], ["validation", "delivery"])
        with self.assertRaises(sdlc_run.UsageError):
            orch.run(CARD, start="inexistente")

    def test_recursos_reduzidos_ficam_no_resultado(self):
        orch = self.make(tool=FakeTool(reduced=["subagents", "usage"]), name="codex")
        orch.plan()
        result = sr.load(self.dir)
        self.assertEqual(result["tool"], "codex")
        self.assertEqual(sr.stage_entry(result, "specify")["reduced"], ["subagents", "usage"])

    def test_empresa_desligada_nao_desenvolve(self):
        orch = self.make(cfg=config(enabled=None))
        orch.plan()
        self.assertEqual(orch.approve("Maria Souza", "https://x/p1"), 0)
        self.assertEqual(orch.run(CARD), 11)
        self.assertEqual(self.tool.calls, ["constitution", "specify", "plan"])


class PromptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, os.path.join(self.tmp.name, "sdlc"), cfg=config(), tool="claude",
                                    language="pt-BR")

    def test_toda_etapa_com_ferramenta_tem_prompt_sem_variavel_solta(self):
        os.makedirs(self.ctx.sdlc_dir)
        sr._write_json(os.path.join(self.ctx.sdlc_dir, sr.APPROVAL_FILE),
                       {"approver": "Maria Souza", "reference": "https://x/p1", "at": "2026-12-11T10:00:00Z"})
        for name, _, uses_agent, _ in sdlc_run.STAGES:
            if not uses_agent:
                continue
            prompt = sdlc_run.build_prompt(name, self.ctx)
            self.assertEqual(re.findall(r"\{\{\w+\}\}", prompt), [], name)
            self.assertIn("NN-1", prompt)
            self.assertIn("--company acme", prompt)
            self.assertIn("stage.json", prompt)
            self.assertIn("Stop-point policy", prompt)
        approve = sdlc_run.build_prompt("approve", self.ctx)
        self.assertIn("sdlc (OK by Maria Souza, https://x/p1)", approve)
        self.assertIn("2026-12-11", approve)
        self.assertEqual(approval.check_approval("sdlc (OK by Maria Souza, https://x/p1)", "Aprovado por"), [])

    def test_prompts_levam_o_ciclo_de_teste_primeiro_e_o_digest_da_revisao(self):
        tasks = sdlc_run.build_prompt("tasks", self.ctx)
        self.assertIn("**Cycle**: tdd", tasks)
        self.assertIn("validate_tasks.py NN-1 --checkpoint --require-cycle", tasks)
        execute = sdlc_run.build_prompt("execute", self.ctx)
        self.assertIn("run_gate.py --level red --task T[N]", execute)
        self.assertIn("--no-red", execute)
        self.assertIn("run_gate.py NN-1 --level red --stage validation", sdlc_run.build_prompt("fix", self.ctx))
        review = sdlc_run.build_prompt("review", self.ctx)
        self.assertIn("validate_constitution.py --digest execute --company acme", review)

    def test_prompt_nao_cita_recurso_de_uma_ferramenta(self):
        files = [os.path.join(sdlc_run.REFERENCES, n) for n in ("contract.md", "policy.md")]
        stages = os.path.join(sdlc_run.REFERENCES, "stages")
        files += [os.path.join(stages, n) for n in os.listdir(stages)]
        self.assertEqual(len(files), 2 + sum(1 for s in sdlc_run.STAGES if s[2]) + 3)  # + review, fix and guardrail
        for path in files:
            with open(path, encoding="utf-8") as f:
                text = f.read().lower()
            for word in ("askuserquestion", "claude", "codex", "copilot", "antigravity", "agy ", "/jarvis", "subagent_type"):
                self.assertNotIn(word, text, (os.path.basename(path), word))

    def test_marcadores_da_politica_existem_nas_referencias(self):
        refs = os.path.join(ROOT, "skills", "jarvis-dev", "references")
        found = set()
        for name in os.listdir(refs):
            with open(os.path.join(refs, name), encoding="utf-8") as f:
                found.update(re.findall(r"<!-- stop:([a-z-]+) -->", f.read()))
        with open(os.path.join(sdlc_run.REFERENCES, "policy.md"), encoding="utf-8") as f:
            policy = f.read()
        cited = set(re.findall(r"`([a-z]+(?:-[a-z]+)+)`", policy))
        self.assertEqual(found - cited, set(), "marcador das referências sem regra na política")
        general = {"gate-red", "blast-radius", "automatic-mode", "scope-change", "secret-or-credential", "destructive"}
        self.assertEqual({c for c in cited - found if c not in general and not c.startswith("needs") and c not in ("jarvis-sdlc",)}, set())


class CardLockTest(unittest.TestCase):
    def test_um_orquestrador_por_card(self):
        with tempfile.TemporaryDirectory() as d:
            with sdlc_run.CardLock(d):
                with self.assertRaises(sdlc_run.UsageError):
                    sdlc_run.CardLock(d).__enter__()
            with sdlc_run.CardLock(d):
                pass


if __name__ == "__main__":
    unittest.main()
