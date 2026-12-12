#!/usr/bin/env python3
"""
Testes dos guard rails e do painel: o fluxo não avança sem confirmação e o painel não fica sem dados.

- approval.py e o checkpoint do tasks.md: aprovação "avanço automático" só com o pedido literal do usuário
  citado; "sessão não interativa" / "registrado como premissa" / "sem interlocutor" reprovam.
- stats.py: comandos manuais e hooks seguem --company/--root (estatísticas na pasta certa dos artefatos),
  `hooks_seen` no statistics.json, aviso quando nenhum hook registrou a sessão, caminhos do Git Bash e `cd`.
- jarvis_company.py: `resolve` aceita --root (a skill passa).

Rodar: python3 scripts/tests/test_guardrails.py -v   (só biblioteca padrão)
"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # scripts/
sys.path.insert(0, HERE)                   # tests/ (fixtures do test_stats)
import approval  # noqa: E402
import jarvis_company  # noqa: E402
import stats  # noqa: E402
import validate_tasks  # noqa: E402
from test_stats import SID, T0, Env, S, Transcript, z  # noqa: E402

AUTO_OK = 'avanço automático autorizado pelo usuário ("siga direto até o fim")'
PRESUMED = "avanço automático (sessão não interativa; registrado como premissa)"


class ApprovalTest(unittest.TestCase):
    def test_nome_e_automatico_citado_passam(self):
        self.assertEqual(approval.check_approval("Maria", "Aprovado por"), [])
        self.assertEqual(approval.check_approval(AUTO_OK, "Aprovado por"), [])
        self.assertEqual(approval.check_approval("confirmado", "Modo de avanço", require_authorized=False), [])
        self.assertEqual(approval.check_approval('automático ("sem pedir confirmação")', "Modo de avanço", require_authorized=False), [])
        self.assertEqual(approval.check_approval("Automático (“--auto”)", "Modo de avanço", require_authorized=False), [])

    def test_automatico_sem_citacao_reprova(self):
        p = approval.check_approval("avanço automático autorizado pelo usuário", "Aprovado por")
        self.assertTrue(p and "without the user's request quoted" in p[0], p)
        p = approval.check_approval('avanço automático ("siga direto")', "Aprovado por")  # citação sem "autorizado pelo usuário"
        self.assertTrue(p, p)
        p = approval.check_approval("automático", "Modo de avanço", require_authorized=False)
        self.assertTrue(p, p)

    def test_justificativa_presumida_reprova(self):
        for value in (PRESUMED, "Sessão não interativa", "automático - sem interlocutor",
                      AUTO_OK + " - registrado como premissa", "non-interactive session"):
            p = approval.check_approval(value, "Aprovado por")
            self.assertTrue(any("never presumed" in x for x in p), (value, p))


class TasksCheckpointTest(unittest.TestCase):
    HEADER = ("# X Tasks\n\n**Spec**: inline - x\n**Status**: Approved\n**Aprovado por**: {who}\n**Data**: 2026-10-05\n"
              "**Modo de avanço**: {mode}\n**Empresa**: acme\n\n## Task Breakdown\n")

    def check(self, who, mode):
        errors = []
        validate_tasks.check_checkpoint(self.HEADER.format(who=who, mode=mode).splitlines(), errors)
        return errors

    def test_confirmado_e_automatico_citado_passam(self):
        self.assertEqual(self.check("Maria", "confirmado"), [])
        self.assertEqual(self.check(AUTO_OK, 'automático ("siga direto até o fim")'), [])

    def test_sessao_nao_interativa_reprova_os_dois_campos(self):
        errors = self.check(PRESUMED, "automático (sessão não interativa; registrado como premissa)")
        self.assertTrue(any("Aprovado por" in e and "never presumed" in e for e in errors), errors)
        self.assertTrue(any("Modo de avanço" in e for e in errors), errors)

    def test_automatico_sem_citacao_reprova(self):
        errors = self.check("avanço automático autorizado pelo usuário", "automático")
        self.assertEqual(sum("without the user's request quoted" in e for e in errors), 2, errors)

    def test_placeholder_do_modelo_continua_sendo_nao_preenchido(self):
        errors = self.check('[nome | avanço automático autorizado pelo usuário ("<trecho>")]', 'confirmado | automático ("<trecho>")')
        self.assertTrue(any("not filled in" in e for e in errors), errors)
        self.assertFalse(any("never presumed" in e for e in errors), errors)


class CompanyScopeTest(unittest.TestCase):
    """Comandos manuais e hooks gravam em <artefatos da empresa>/<Projeto>, como os validadores."""

    def setUp(self):
        self.e = Env()
        self.acme_dir = os.path.join(self.e.base, "Acme")
        with open(self.e.cfg, "w", encoding="utf-8") as f:
            json.dump({"artifacts": {"dir": self.e.base},
                       "companies": [{"id": "acme", "name": "Acme", "jira": {}, "artifacts": {"dir": self.acme_dir}}]}, f)
        self.other = os.path.join(self.e.tmp, "outro-servico")
        os.makedirs(self.other)
        self.wait = mock.patch.object(stats, "HOOK_WAIT_S", 0)
        self.wait.start()

    def tearDown(self):
        self.wait.stop()
        self.e.close()

    def test_prompt_com_company_grava_na_pasta_da_empresa(self):
        e = self.e
        with redirect_stdout(io.StringIO()):
            rc = stats.main(["prompt", "--company", "acme", "--root", e.repo, "--task", "NN-1234", "--text", "resumo do pedido"])
        self.assertEqual(rc, 0)
        s = stats.read_json(os.path.join(self.acme_dir, "meu-servico", "Resume", "NN-1234", "statistics.json"))
        self.assertIsNotNone(s, "estatísticas fora da pasta da empresa")
        self.assertEqual((s["company"], s["prompt"]["summary"]), ("acme", "resumo do pedido"))
        self.assertFalse(os.path.exists(os.path.join(e.base, "meu-servico")), "nada deveria ir para a base padrão")
        st = stats.read_json(e.store.session_state(SID))
        self.assertEqual((st["company"], st["project_dir"]), ("acme", os.path.join(self.acme_dir, "meu-servico")))

    def test_hook_segue_root_do_gate_quando_o_cwd_e_pasta_mae(self):
        e = self.e
        os.makedirs(os.path.join(self.acme_dir, "outro-servico", "Plan", "NN-1234"), exist_ok=True)  # a spec já existe
        cmd = f'cd "{self.other}" && {S}validate_spec.py NN-1234 --company acme --root .'  # S já traz o python3
        with mock.patch.dict(os.environ):
            os.environ.pop("JARVIS_PROJECT", None)  # o projeto vem do --root, não do cwd da sessão (pasta-mãe)
            stats.handle_hook({"hook_event_name": "PostToolUse", "session_id": SID, "transcript_path": e.tp, "cwd": e.tmp,
                               "tool_name": "Bash", "tool_use_id": "tu_root", "tool_input": {"command": cmd}}, e.store)
        st = stats.read_json(e.store.session_state(SID))
        self.assertEqual(st["project"], "outro-servico")
        self.assertEqual(os.path.normcase(st["project_dir"]), os.path.normcase(os.path.join(self.acme_dir, "outro-servico")))
        evs = stats.read_jsonl(e.store.session_events(SID))
        binds = [r for r in evs if r["t"] == "bind"]
        self.assertEqual((binds[-1]["project"], binds[-1]["tk"]), ("outro-servico", "outro-servico/NN-1234"))
        self.assertTrue(any(r["t"] == "gate" and r.get("tk") == "outro-servico/NN-1234" for r in evs), evs)
        self.assertTrue(os.path.exists(e.store.flow_stats(SID, "outro-servico", "NN-1234")))
        self.assertTrue(os.path.exists(os.path.join(self.acme_dir, "outro-servico", "Resume", "NN-1234", "statistics.json")))

    def _pasta_mae(self):
        """Pasta-mãe que é ela mesma um repositório git, com um repositório por sistema (como repos/Acme)."""
        import subprocess
        mae = os.path.join(self.e.tmp, "Empresa")
        sistema = os.path.join(mae, "sistema-a")
        os.makedirs(os.path.join(mae, "Analise"))
        os.makedirs(sistema)
        for d in (mae, sistema):
            if subprocess.run(["git", "init", "-q", d], capture_output=True).returncode != 0:
                self.skipTest("git indisponível")
        return mae, sistema

    def _bash(self, cwd, cmd, tuid):
        stats.handle_hook({"hook_event_name": "PostToolUse", "session_id": SID, "transcript_path": self.e.tp, "cwd": cwd,
                           "tool_name": "Bash", "tool_use_id": tuid, "tool_input": {"command": cmd}}, self.e.store)

    def test_root_em_variavel_do_shell_leva_ao_sistema_e_nao_a_pasta_mae(self):
        """A skill roda `R="<repo>"; cd "$R" && ... --root "$R"`. Sem resolver a variável, a sessão aberta na
        pasta-mãe (repositório git com os repositórios dos sistemas) gravaria a feature num projeto fantasma
        ("Acme/Acme")."""
        e = self.e
        mae, sistema = self._pasta_mae()
        r = sistema.replace("\\", "/")
        with mock.patch.dict(os.environ):
            os.environ.pop("JARVIS_PROJECT", None)
            cwd = os.path.join(mae, "Analise")
            # comando com o ID_Task e sem repositório resolvível: a feature NÃO é associada à pasta-mãe
            self._bash(cwd, f"{S}jarvis_paths.py --company acme --task NN-1234 --mkdir", "tu_1")
            evs = stats.read_jsonl(e.store.session_events(SID))
            self.assertFalse([r_ for r_ in evs if r_["t"] == "bind"], "associou a feature à pasta-mãe")
            self.assertFalse(os.path.exists(os.path.join(self.acme_dir, "Empresa")), "criou o projeto fantasma")
            # o repositório chega numa variável do shell: a associação vai para o sistema
            self._bash(cwd, f'R="{r}"; cd "$R" && {S}jarvis_paths.py --company acme --root "$R" --task NN-1234 --mkdir', "tu_2")
        st = stats.read_json(e.store.session_state(SID))
        self.assertEqual(st["project"], "sistema-a")
        evs = stats.read_jsonl(e.store.session_events(SID))
        self.assertEqual([r_["tk"] for r_ in evs if r_["t"] == "bind"], ["sistema-a/NN-1234"])
        self.assertFalse(os.path.exists(os.path.join(self.acme_dir, "Empresa")), "criou o projeto fantasma")
        self.assertTrue(os.path.exists(stats.index_path(e.store, "sistema-a", os.path.join(self.acme_dir, "sistema-a"), "NN-1234")))

    def test_project_explicito_na_pasta_mae_continua_valendo(self):
        e = self.e
        mae, _ = self._pasta_mae()
        with mock.patch.dict(os.environ):
            os.environ.pop("JARVIS_PROJECT", None)
            self._bash(mae, f"{S}jarvis_paths.py --company acme --project infra-geral --task NN-1234 --mkdir", "tu_1")
        binds = [r for r in stats.read_jsonl(e.store.session_events(SID)) if r["t"] == "bind"]
        self.assertEqual([b["tk"] for b in binds], ["infra-geral/NN-1234"])

    def test_company_sem_root_mantem_o_projeto_da_sessao(self):
        """Sessão aberta numa pasta-mãe: `jev_decide.py --company acme` (sem --root) não recalcula o projeto pelo
        cwd, o que partiria a feature num fluxo falso ("Acme/NN-388")."""
        import argparse
        e, old_cwd = self.e, os.getcwd()
        try:
            os.chdir(e.tmp)  # pasta-mãe dos dois repositórios
            with redirect_stdout(io.StringIO()), mock.patch.dict(os.environ):
                os.environ.pop("JARVIS_PROJECT", None)
                stats.main(["prompt", "--company", "acme", "--root", self.other, "--task", "NN-1234", "--text", "a"])
                stats.main(["scope", "Large", "--company", "acme"])
                ns = argparse.Namespace(root=".", project=None, group=None, company="acme", base=None, task=None)
                stats._manual_event(ns, {"t": "jev", "decision": "skip-plan"})  # o que o jev.py faz
        finally:
            os.chdir(old_cwd)
        binds = [r for r in stats.read_jsonl(e.store.session_events(SID)) if r["t"] == "bind"]
        self.assertEqual([b["tk"] for b in binds], ["outro-servico/NN-1234"])
        st = stats.read_json(e.store.session_state(SID))
        self.assertEqual((st["project"], os.path.normcase(st["cwd"])), ("outro-servico", os.path.normcase(self.other)))
        self.assertEqual(stats.read_json(e.store.flow_stats(SID, "outro-servico", "NN-1234"))["scope"], "Large")

    def test_mudanca_de_projeto_reabre_a_associacao_no_novo_destino(self):
        e = self.e
        with redirect_stdout(io.StringIO()):
            stats.main(["prompt", "--company", "acme", "--root", e.repo, "--task", "NN-1234", "--text", "a"])
            with mock.patch.dict(os.environ):
                os.environ.pop("JARVIS_PROJECT", None)
                stats.main(["escopo", "Médio", "--company", "acme", "--root", self.other, "--task", "NN-1234"])  # aliases em português
        binds = [r for r in stats.read_jsonl(e.store.session_events(SID)) if r["t"] == "bind"]
        self.assertEqual([os.path.basename(b["project_dir"]) for b in binds], ["meu-servico", "outro-servico"])  # novo bind no destino novo
        flow = stats.read_json(e.store.flow_stats(SID, "outro-servico", "NN-1234"))
        self.assertEqual(flow["scope"], "Medium")  # o escopo já foi gravado na feature nova (em inglês)
        idx = stats.read_json(stats.index_path(e.store, "outro-servico", os.path.join(self.acme_dir, "outro-servico"), "NN-1234"))
        self.assertIn(SID, idx["sessions"])


class HookHealthTest(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        self.wait = mock.patch.object(stats, "HOOK_WAIT_S", 0)
        self.wait.start()

    def tearDown(self):
        self.wait.stop()
        self.e.close()

    def test_sem_hooks_avisa_e_hooks_seen_fica_false(self):
        e = self.e
        out = io.StringIO()
        with redirect_stdout(out):
            stats.main(["prompt", "--root", e.repo, "--task", "NN-1234", "--text", "resumo"])
        self.assertIn("warning: no hook", out.getvalue())
        s = e.stats()
        self.assertFalse(s["hooks_seen"])
        self.assertFalse(s["tokens_available"])
        with open(os.path.join(e.task_dir, "statistics.md"), encoding="utf-8") as f:
            self.assertIn("nenhum hook desta skill chegou", f.read())
        # chegou um hook (com transcript_path): some o aviso e hooks_seen vira True
        e.bash(10, S + "validate_constitution.py --plan", ok=False)
        out = io.StringIO()
        with redirect_stdout(out):
            stats.main(["scope", "Medium", "--root", e.repo])
        self.assertNotIn("warning: no hook", out.getvalue())
        self.assertTrue(e.stats()["hooks_seen"])

    def test_sem_sessao_do_claude_code_nao_avisa(self):
        e = self.e
        with mock.patch.dict(os.environ):
            os.environ.pop("CLAUDE_CODE_SESSION_ID")
            out = io.StringIO()
            with redirect_stdout(out):
                stats.main(["mark", "constitution", "--root", e.repo])
        self.assertNotIn("aviso", out.getvalue())


class ShellPathTest(unittest.TestCase):
    def test_caminho_do_git_bash_vira_nativo_no_windows(self):
        if os.name != "nt":
            self.skipTest("conversão só no Windows")
        self.assertEqual(stats._native_path("/c/Users/x"), "C:/Users/x")
        self.assertEqual(stats._native_path("/c"), "C:/")
        self.assertEqual(stats._native_path("C:/x"), "C:/x")
        self.assertEqual(stats._native_path("/tmp/a"), "/tmp/a")

    def test_cd_antes_do_script_define_o_diretorio(self):
        norm = lambda p: os.path.normpath(p).replace("\\", "/")  # noqa: E731
        self.assertEqual(norm(stats._shell_dir("cd C:/repo/x && python3 s.py --root .", "C:/base")), "C:/repo/x")
        self.assertEqual(norm(stats._shell_dir('cd "C:\\repo\\y" && python3 s.py', "C:/base")), "C:/repo/y")
        self.assertEqual(norm(stats._shell_dir("cd sub && python3 s.py", "C:/base")), "C:/base/sub")
        self.assertEqual(norm(stats._shell_dir('S=x; cd "$B" && python3 s.py', "C:/base")), "C:/base")
        self.assertEqual(norm(stats._shell_dir("python3 s.py", "C:/base")), "C:/base")

    def test_root_com_variavel_ou_inexistente_e_ignorado(self):
        self.assertIsNone(stats._root_from_command('python3 s.py --root "$B"', "C:/base"))
        self.assertIsNone(stats._root_from_command("python3 s.py --root C:/nao/existe/mesmo", "C:/base"))
        self.assertIsNone(stats._root_from_command("python3 s.py NN-1", "C:/base"))

    def test_variavel_atribuida_no_proprio_comando_e_resolvida(self):
        self.assertEqual(stats._expand_vars('R="C:/repo/x"; cd "$R" && python3 s.py --root "$R"'),
                         'R="C:/repo/x"; cd "C:/repo/x" && python3 s.py --root "C:/repo/x"')
        self.assertEqual(stats._expand_vars("S=C:/s; R='C:/r'; python3 $S/v.py --root ${R}"),
                         "S=C:/s; R='C:/r'; python3 C:/s/v.py --root C:/r")
        self.assertIn('--root C:/repo/y', stats._expand_vars('$R = "C:/repo/y"; python s.py --root $R'))  # PowerShell
        # sem atribuição literal, ou com valores diferentes (laço/reatribuição): fica como está
        for cmd in ('python3 s.py --root "$B"', 'for p in a b; do python3 s.py --root "C:/x/$p"; done',
                    'R="$HOME/x"; python3 s.py --root "$R"', 'R=C:/a; python3 s.py --root $R; R=C:/b; python3 s.py --root $R'):
            self.assertEqual(stats._expand_vars(cmd), cmd)
        with tempfile.TemporaryDirectory() as tmp:
            repo = tmp.replace("\\", "/")
            got = stats._root_from_command(f'R="{repo}"; cd "$R" && python3 s.py --root "$R"', "C:/base")
            self.assertEqual(os.path.normcase(got), os.path.normcase(os.path.abspath(tmp)))
            norm = lambda p: os.path.normcase(os.path.normpath(p))  # noqa: E731
            self.assertEqual(norm(stats._shell_dir(f'R="{repo}"; cd "$R" && python3 s.py', "C:/base")), norm(tmp))


class CompanyResolveRootTest(unittest.TestCase):
    def test_resolve_aceita_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "jarvis.config.json")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"companies": [{"id": "acme", "name": "Acme", "group": "Acme",
                                          "jira": {"base_url": "https://acme.atlassian.net", "email": "eu@acme.com",
                                                   "token": "tok", "store_token": True}}]}, f)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(jarvis_company.main(["--config", cfg, "resolve", "acme", "--root", tmp]), 0)
                self.assertEqual(jarvis_company.main(["--config", cfg, "list", "--root", tmp]), 0)


class PerSessionTest(unittest.TestCase):
    """Estatísticas por sessão: cada sessão tem o seu arquivo e a sua linha do tempo; a feature é o agregado."""

    def setUp(self):
        self.e = Env()
        self.wait = mock.patch.object(stats, "HOOK_WAIT_S", 0)
        self.wait.start()

    def tearDown(self):
        self.wait.stop()
        self.e.close()

    def other_session(self, sid):
        """Segunda sessão do Claude Code no mesmo repositório, com transcript próprio."""
        tp = os.path.join(self.e.tmp, "claude", f"{sid}.jsonl")
        return tp, Transcript(tp)

    def hook_as(self, sid, tp, offset, command, ok=True):
        e = self.e
        e.at(offset)
        payload = {"hook_event_name": "PostToolUse" if ok else "PostToolUseFailure", "session_id": sid, "transcript_path": tp,
                   "cwd": e.repo, "tool_name": "Bash", "tool_use_id": f"{sid[:4]}_{int(offset)}", "tool_input": {"command": command}}
        return stats.handle_hook(payload, e.store)

    def test_duas_sessoes_simultaneas_no_mesmo_id_task(self):
        e = self.e
        B = "bbbbbbbb-2222-3333-4444-555555555555"
        tpB, _ = self.other_session(B)
        # A e B intercaladas no mesmo NN-1234: A fecha Constitution e Specify; B roda os gates do Tasks ao mesmo tempo
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        self.hook_as(B, tpB, 15, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.bash(100, S + "validate_constitution.py")
        self.hook_as(B, tpB, 120, S + "validate_tasks.py NN-1234")
        e.bash(200, S + "validate_spec.py NN-1234 --checkpoint")
        e.hook(300, "Stop")
        self.hook_as(B, tpB, 330, S + "validate_tasks.py NN-1234 --checkpoint")
        stats.handle_hook({"hook_event_name": "Stop", "session_id": B, "transcript_path": tpB, "cwd": e.repo}, e.store)
        a = stats.read_json(e.store.flow_stats(SID, "meu-servico", "NN-1234"))
        b = stats.read_json(e.store.flow_stats(B, "meu-servico", "NN-1234"))
        self.assertIsNotNone(a)
        self.assertIsNotNone(b)
        self.assertEqual((a["sid"], b["sid"], a["task_key"], a["aggregate"]), (SID, B, "meu-servico/NN-1234", False))
        # o tempo ativo de cada sessão não é cortado pelos pontos da outra
        self.assertAlmostEqual(a["totals"]["active_s"], 300, delta=1)
        self.assertAlmostEqual(b["totals"]["active_s"], 315, delta=1)
        sa = {r["key"]: r["status"] for r in a["stages"]}
        sb = {r["key"]: r["status"] for r in b["stages"]}
        self.assertEqual((sa["constitution"], sa["specify"]), ("done", "done"))
        self.assertEqual(sb["tasks"], "done")
        # agregado da feature: as duas sessões, tempos somados, cada etapa no status mais avançado
        agg = e.stats()
        self.assertTrue(agg["aggregate"])
        self.assertEqual(agg["sessions_count"], 2)
        self.assertEqual([s["sid"] for s in agg["sessions"]], [SID, B])
        self.assertAlmostEqual(agg["totals"]["active_s"], a["totals"]["active_s"] + b["totals"]["active_s"], delta=1)
        st = {r["key"]: r["status"] for r in agg["stages"]}
        self.assertEqual((st["constitution"], st["specify"], st["tasks"]), ("done", "done", "done"))
        with open(os.path.join(e.task_dir, "statistics.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("**Execuções:** 2", md)
        self.assertIn(f"`{B[:8]}`", md)

    def test_sessao_retomada_herda_as_etapas_concluidas(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.bash(100, S + "validate_constitution.py")
        e.bash(200, S + "validate_spec.py NN-1234 --checkpoint")
        e.hook(210, "Stop")
        # outra sessão, uma hora depois, retoma no Tasks (a feature já existe nos artefatos)
        os.makedirs(os.path.join(e.base, "meu-servico", "Plan", "NN-1234"), exist_ok=True)
        B = "cccccccc-2222-3333-4444-555555555555"
        tpB, _ = self.other_session(B)
        self.hook_as(B, tpB, 3800, S + "validate_tasks.py NN-1234")
        self.hook_as(B, tpB, 3900, S + "validate_tasks.py NN-1234 --checkpoint")
        b = stats.read_json(e.store.flow_stats(B, "meu-servico", "NN-1234"))
        rows = {r["key"]: r for r in b["stages"]}
        self.assertEqual((rows["constitution"]["status"], rows["constitution"]["inherited"]), ("done", True))
        self.assertEqual((rows["specify"]["status"], rows["specify"]["inherited"]), ("done", True))
        self.assertEqual((rows["tasks"]["status"], rows["tasks"]["inherited"]), ("done", False))
        self.assertEqual(rows["constitution"]["active_s"], 0)
        agg = e.stats()
        arows = {r["key"]: r for r in agg["stages"]}
        self.assertFalse(arows["constitution"]["inherited"])
        self.assertAlmostEqual(arows["constitution"]["active_s"], 100, delta=1)
        self.assertEqual(agg["sessions_count"], 2)

    def test_sessao_com_duas_features_no_mesmo_arquivo(self):
        e, tr = self.e, self.e.transcript
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        tr.reply(20, out=100)
        e.bash(100, S + "validate_constitution.py")
        # a mesma sessão segue para a segunda feature: só um evento `bind` a mais no mesmo arquivo
        e.bash(200, S + "jarvis_paths.py --task NN-2 --mkdir")
        tr.reply(250, out=700)
        e.bash(300, S + "validate_constitution.py")
        e.hook(310, "Stop")
        evs = stats.read_jsonl(e.store.session_events(SID))
        self.assertEqual([b["tk"] for b in evs if b["t"] == "bind"], ["meu-servico/NN-1234", "meu-servico/NN-2"])
        self.assertFalse(any(r.get("tk") for r in evs if (r.get("ts") or 0) < 10))  # antes do 1º bind não há carimbo
        a = stats.read_json(e.store.flow_stats(SID, "meu-servico", "NN-1234"))
        b = stats.read_json(e.store.flow_stats(SID, "meu-servico", "NN-2"))
        self.assertEqual((a["superseded_by"], b["superseded_by"]), ("meu-servico/NN-2", None))
        # tempo e respostas do modelo de cada fluxo param/começam no instante da troca
        self.assertAlmostEqual(a["totals"]["active_s"], 200, delta=1)
        self.assertAlmostEqual(b["totals"]["active_s"], 110, delta=1)
        self.assertEqual((a["totals"]["tokens"]["output"], b["totals"]["tokens"]["output"]), (400, 800))
        self.assertEqual({r["key"]: r["status"] for r in a["stages"]}["constitution"], "done")
        # índice e agregados: um por feature
        for task in ("NN-1234", "NN-2"):
            idx = stats.read_json(stats.index_path(e.store, "meu-servico", os.path.join(e.base, "meu-servico"), task))
            self.assertEqual(list(idx["sessions"]), [SID], task)
            agg = stats.read_json(os.path.join(e.base, "meu-servico", "Resume", task, "statistics.json"))
            self.assertEqual((agg["aggregate"], agg["sessions_count"]), (True, 1), task)

    def test_stats_dir_configuravel(self):
        e = self.e
        custom = os.path.join(e.tmp, "stats-unico")
        with open(e.cfg, "w", encoding="utf-8") as f:
            json.dump({"artifacts": {"dir": e.base}, "stats": {"dir": custom}, "companies": []}, f)
        self.assertEqual(os.path.normcase(stats.Store.from_env().dir), os.path.normcase(custom))
        with mock.patch.dict(os.environ, {"JARVIS_STATS_DIR": os.path.join(e.tmp, "por-env")}):
            self.assertEqual(os.path.normcase(stats.Store.from_env().dir), os.path.normcase(os.path.join(e.tmp, "por-env")))
        # os hooks gravam no diretório configurado, não em <artefatos>/.stats
        stats.handle_hook({"hook_event_name": "UserPromptSubmit", "session_id": SID, "transcript_path": e.tp, "cwd": e.repo},
                          stats.Store.from_env())
        self.assertTrue(os.path.exists(os.path.join(custom, "sessions", f"{SID}.events.jsonl")))
        self.assertFalse(os.path.exists(os.path.join(e.base, ".stats", "sessions", f"{SID}.events.jsonl")))

    def test_render_imprime_o_agregado_da_feature(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(stats.main(["render", "--root", e.repo]), 0)
        self.assertIn("**Execuções:** 1", out.getvalue())


class WaitingOnUserTest(unittest.TestCase):
    """O turno não termina enquanto uma pergunta da skill ou uma permissão estão pendentes: a espera vem desses hooks."""

    def setUp(self):
        self.e = Env()
        self.wait = mock.patch.object(stats, "HOOK_WAIT_S", 0)
        self.wait.start()

    def tearDown(self):
        self.wait.stop()
        self.e.close()

    def test_pergunta_da_skill_e_permissao_contam_como_espera(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.hook(20, "PreToolUse", tool_name="AskUserQuestion", tool_use_id="q1",
               tool_input={"questions": [{"header": "Constitution", "question": "texto que não pode ser gravado", "options": []}]})
        s = e.stats()
        self.assertEqual((s["live"]["state"], s["live"]["waiting_on"], s["live"]["ask_headers"]), ("waiting", "ask", ["Constitution"]))
        with open(e.store.session_events(SID), encoding="utf-8") as f:
            self.assertNotIn("texto que não pode ser gravado", f.read())  # só o rótulo curto vai para o disco
        e.hook(80, "PostToolUse", tool_name="AskUserQuestion", tool_use_id="q1",
               tool_input={"questions": [{"header": "Constitution"}]}, tool_response={"answers": {"Constitution": "x"}})
        s = e.stats()
        self.assertEqual(s["live"]["state"], "active")
        self.assertNotIn("waiting_on", s["live"])
        self.assertAlmostEqual(s["totals"]["waiting_s"], 60, delta=1)
        # permissão pendente: espera até a ferramenta rodar
        e.hook(100, "PermissionRequest", tool_name="Bash", tool_input={"command": "git commit -m x"})
        s = e.stats()
        self.assertEqual((s["live"]["state"], s["live"]["waiting_on"], s["live"]["permission_tool"]), ("waiting", "permission", "Bash"))
        e.bash(130, S + "validate_constitution.py")
        s = e.stats()
        self.assertEqual(s["live"]["state"], "active")
        self.assertAlmostEqual(s["totals"]["waiting_s"], 90, delta=1)
        self.assertTrue(s["hooks_seen"])


class SubagentsAndTasksTest(unittest.TestCase):
    """Thread principal parada esperando subagentes não é espera pelo usuário; tasks do tasks.md com status e especificação."""

    def setUp(self):
        self.e = Env()
        self.wait = mock.patch.object(stats, "HOOK_WAIT_S", 0)
        self.wait.start()

    def tearDown(self):
        self.wait.stop()
        self.e.close()

    def test_stop_com_subagente_trabalhando_nao_gera_alerta(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.hook(20, "SubagentStart", agent_id="w1", agent_type="jarvis:phase-batch-worker")
        w = Transcript(os.path.join(e.tp[:-6], "subagents", "agent-w1.jsonl"))
        w.reply(25, out=50, tool=("tw", "npm test"))  # o worker está no meio de uma ferramenta (sem fim de turno)
        e.hook(30, "Stop")  # a thread principal terminou o turno e só espera o worker
        e.at(200)
        s = stats.consolidate(stats.Target(e.store, "meu-servico", os.path.join(e.base, "meu-servico"), "NN-1234", SID), e.clock, aggregate=False)
        self.assertEqual(s["live"]["state"], "active")
        self.assertNotIn("waiting_on", s["live"])
        self.assertEqual(s["live"]["subagents_running"], 1)
        # o worker terminou (fim de turno no transcript): agora sim é espera pelo usuário
        w.reply(260, out=10, stop="end_turn")
        e.hook(270, "Stop")
        s = stats.consolidate(stats.Target(e.store, "meu-servico", os.path.join(e.base, "meu-servico"), "NN-1234", SID), e.clock, aggregate=False)
        self.assertIn(s["live"]["state"], ("waiting", "between"))
        self.assertNotIn("subagents_running", s["live"])

    # ---- Verifier inline com o gate build em segundo plano: o fim do turno não é espera pelo usuário, e o painel
    # não mostra "precisa de uma resposta sua no chat" sem nada para responder.
    def consolidate(self):
        e = self.e
        return stats.consolidate(stats.Target(e.store, "meu-servico", os.path.join(e.base, "meu-servico"), "NN-1234", SID),
                                 e.clock, aggregate=False)

    def bg_launch(self, offset, tuid, command, bid):
        e = self.e
        e.transcript.reply(offset - 1, tool=(tuid, command))
        launch = {"stdout": "", "stderr": "", "interrupted": False, "backgroundTaskId": bid}
        e.transcript._w({"type": "user", "timestamp": z(T0 + offset), "toolUseResult": launch,
                         "message": {"content": [{"type": "tool_result", "tool_use_id": tuid,
                                                  "content": f"Command running in background with ID: {bid}. Output is being written to: x"}]}})
        e.hook(offset, "PostToolUse", tool_name="Bash", tool_input={"command": command}, tool_use_id=tuid, tool_response=launch)

    def bg_done(self, offset, tuid, bid, output, code=0):
        e = self.e
        out_file = os.path.join(e.tmp, f"{bid}.output")
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(output)
        note = (f"<task-notification>\n<task-id>{bid}</task-id>\n<tool-use-id>{tuid}</tool-use-id>\n<output-file>{out_file}</output-file>\n"
                f"<status>completed</status>\n<summary>Background command \"gate\" completed (exit code {code})</summary>\n</task-notification>")
        e.transcript._w({"type": "queue-operation", "operation": "enqueue", "timestamp": z(T0 + offset), "content": note})
        e.transcript._w({"type": "user", "timestamp": z(T0 + offset + 0.1), "message": {"role": "user", "content": note}})

    def gate_row(self, s, script):
        return next((g for g in s["gates"] if g["script"] == script), {"runs": 0, "fails": 0})

    def test_stop_com_comando_em_segundo_plano_nao_gera_alerta(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        self.bg_launch(20, "tu_bg", S + "run_gate.py NN-1234 --level build --root . 2>&1 | tail -4", "bk1")
        e.transcript.reply(25, out=10, stop="end_turn")
        e.hook(30, "Stop")  # "Aguardo o gate build terminar": a thread principal só espera o comando
        e.at(200)
        s = self.consolidate()
        self.assertEqual(s["live"]["state"], "active")
        self.assertNotIn("waiting_on", s["live"])
        self.assertEqual(s["live"]["background_running"], 1)
        self.assertEqual(self.gate_row(s, "run_gate")["runs"], 0)  # ainda rodando: sem resultado contado
        # terminou: o shell saiu com 0 (código do `tail`), mas o run_gate reprovou - vale o veredito do script
        self.bg_done(300, "tu_bg", "bk1", "...\nexit code: 1 (duração: 9.0s)\n"
                     "run_gate: level=build exit=1 tests=3 passed=2 failed=1 runner=pytest result=FAIL log=x\n")
        e.transcript.reply(305, out=10, stop="end_turn")
        e.hook(310, "Stop")
        e.at(400)
        s = self.consolidate()
        self.assertIn(s["live"]["state"], ("waiting", "between"))
        self.assertNotIn("background_running", s["live"])
        self.assertEqual((self.gate_row(s, "run_gate")["runs"], self.gate_row(s, "run_gate")["fails"]), (1, 1))
        self.assertEqual(s["totals"]["waiting_s"], 90)  # 30 → 300 foi trabalho (o gate rodando); espera só de 310 a 400

    def test_servidor_em_segundo_plano_nao_segura_o_alerta(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        self.bg_launch(20, "tu_dev", "npm run dev", "bk2")  # servidor nunca termina sozinho
        e.hook(30, "Stop")
        e.at(200)
        s = self.consolidate()
        self.assertIn(s["live"]["state"], ("waiting", "between"))
        self.assertNotIn("background_running", s["live"])

    def test_gate_canalizado_vale_o_veredito_do_run_gate(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(5, S + "jarvis_paths.py --task NN-1234 --mkdir")
        fail_line = "run_gate: level=quick exit=1 tests=3 passed=2 failed=1 runner=pytest result=FAIL log=x"
        cmd = S + "run_gate.py NN-1234 --level quick --task T1 2>&1 | tail -4"
        e.transcript.reply(9, tool=("tu_p", cmd))
        e.transcript.result(10, "tu_p")
        e.hook(10, "PostToolUse", tool_name="Bash", tool_input={"command": cmd}, tool_use_id="tu_p",
               tool_response={"stdout": "ERROR the command of the quick gate exited with code 1\n" + fail_line, "stderr": ""})
        # só no transcript (sem hook): a saída do tool_result traz o veredito
        e.transcript.reply(19, tool=("tu_q", cmd))
        e.transcript._w({"type": "user", "timestamp": z(T0 + 20),
                         "message": {"content": [{"type": "tool_result", "tool_use_id": "tu_q", "content": fail_line}]}})
        e.at(30)
        g = self.gate_row(self.consolidate(), "run_gate")
        self.assertEqual((g["runs"], g["fails"]), (2, 2))

    def test_verifier_inline_aparece_pela_leitura_do_checklist(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.bash(20, S + "validate_tasks.py NN-1234 --checkpoint")
        e.bash(30, "git commit -m 'feat: x'")
        e.at(35)
        self.assertEqual(self.consolidate()["current_step"], "execute")
        # sem subagente: o orquestrador abre o checklist do Verifier e segue em modo degradado
        e.transcript._w({"type": "assistant", "timestamp": z(T0 + 40), "message": {
            "id": "msg_read", "model": "claude-teste-principal", "stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": "tu_read", "name": "Read",
                 "input": {"file_path": "C:\\Users\\dev\\.claude\\skills\\jarvis-dev\\references\\validate.md"}}]}})
        e.bash(50, S + "run_gate.py NN-1234 --level build")  # gate do Verifier (sem --task): não volta para o Execute
        e.at(60)
        self.assertEqual(self.consolidate()["current_step"], "verifier")
        e.bash(70, S + "validate_state.py NN-1234")
        s = self.consolidate()
        ex = next(r for r in s["stages"] if r["key"] == "execute")
        self.assertEqual(ex["verifier"]["status"], "done")  # não mais "dentro do Execute"

    def test_checklist_lido_antes_do_tasks_nao_abre_o_verifier(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.transcript._w({"type": "assistant", "timestamp": z(T0 + 20), "message": {
            "id": "msg_read", "model": "claude-teste-principal", "stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": "tu_read", "name": "Read",
                 "input": {"file_path": "/home/dev/.claude/skills/jarvis-dev/references/validate.md"}}]}})
        e.at(30)
        self.assertNotEqual(self.consolidate()["current_step"], "verifier")

    def test_tasks_na_ordem_com_status_e_especificacao(self):
        e = self.e
        plan = os.path.join(e.base, "meu-servico", "Plan", "NN-1234")
        os.makedirs(plan, exist_ok=True)
        with open(os.path.join(plan, "tasks.md"), "w", encoding="utf-8") as f:
            f.write('# X Tasks\n\n## Execution Plan\n\n### Phase 1: Base\n\n```\nT1 → T2\n```\n\n### Phase 2: Resto\n\n```\nT3\n```\n\n## Task Breakdown\n\n### T1: Primeira\n\n**What**: a\n\n**Done when**:\n\n- [x] feito\n\n---\n\n### T2: Segunda\n\n**What**: b\n\n**Done when**:\n\n- [ ] falta\n\n---\n\n### T3: Terceira\n\n**What**: c\n\n- [ ] falta\n')
        e.hook(0, "UserPromptSubmit", prompt="vai")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.bash(20, S + "run_gate.py NN-1234 --level quick --task T2")
        s = stats.read_json(e.store.flow_stats(SID, "meu-servico", "NN-1234"))
        tasks = s["execute"]["tasks"]
        self.assertEqual([t["id"] for t in tasks], ["T1", "T2", "T3"])
        self.assertEqual([t["status"] for t in tasks], ["done", "running", "pending"])
        self.assertEqual((tasks[0]["phase"], tasks[2]["phase"]), ("Phase 1 - Base", "Phase 2 - Resto"))
        self.assertIn("**What**: b", tasks[1]["spec"])
        self.assertEqual((tasks[1]["checked"], tasks[1]["boxes"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
