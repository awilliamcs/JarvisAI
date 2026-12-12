#!/usr/bin/env python3
"""
Testes do RTK e da versão do Jarvis IA: rtk_bridge.py (configuração, exclusões, hook, gain), o `rtk` como prefixo de
comando no stats.py, a economia por execução (leitura inicial e final) e o controle de versão (jarvis_version.py,
setups/bump_version.py).

Rodar: python3 scripts/tests/test_rtk.py -v   (só biblioteca padrão)
"""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(SCRIPTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, os.path.join(REPO_ROOT, "setups"))
import jarvis_version  # noqa: E402
import rtk_bridge  # noqa: E402
import stats  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_stats import SID, Env  # noqa: E402

S = "python3 C:\\Users\\dev\\.claude\\skills\\jarvis-dev\\scripts\\"


def gain(cmds, inp, out):
    return {"total_commands": cmds, "total_input": inp, "total_output": out, "total_saved": inp - out, "total_time_ms": 0}


class ConfigTest(unittest.TestCase):
    def test_sem_bloco_fica_desligado(self):
        cfg = rtk_bridge.normalize_rtk(None)
        self.assertFalse(cfg["enabled"])
        self.assertEqual(cfg["exclude"], ["git diff", "git show"])

    def test_bloco_ligado_e_exclude_proprio(self):
        cfg = rtk_bridge.normalize_rtk({"enabled": True, "exclude": ["git diff", " ", "docker logs"]})
        self.assertTrue(cfg["enabled"])
        self.assertEqual(cfg["exclude"], ["git diff", "docker logs"])

    def test_enabled_precisa_ser_true(self):
        self.assertFalse(rtk_bridge.normalize_rtk({"enabled": "sim"})["enabled"])


class ExcludedTest(unittest.TestCase):
    EX = ["git diff", "git show"]

    def test_diff_e_show_ficam_fora(self):
        for cmd in ("git diff --staged", "git diff", "cd repo && git diff abc^..HEAD", "GIT_PAGER=cat git show HEAD",
                    "git status; git diff"):
            self.assertTrue(rtk_bridge.excluded(cmd, self.EX), cmd)

    def test_comandos_comuns_passam(self):
        for cmd in ("git status", "git log --oneline -20", "git difftool", "grep -rn foo src", "pytest -q"):
            self.assertFalse(rtk_bridge.excluded(cmd, self.EX), cmd)

    def test_ja_com_rtk_nao_reescreve(self):
        self.assertTrue(rtk_bridge.excluded("rtk git status", self.EX))
        self.assertTrue(rtk_bridge.excluded("/c/Users/x/.local/bin/rtk.exe bypass git diff", self.EX))


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-rtk-")
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        self.env = mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg, "JARVIS_RTK": ""})
        self.env.start()
        self.write({"rtk": {"enabled": True, "exclude": ["git diff", "git show"]}})

    def tearDown(self):
        self.env.stop()
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, cfg):
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def hook(self, command, tool="Bash"):
        payload = json.dumps({"tool_name": tool, "tool_input": {"command": command}})
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(payload)), redirect_stdout(out):
            self.assertEqual(rtk_bridge.cmd_hook(), 0)
        return out.getvalue()

    def fake_run(self, stdout="", code=0):
        return mock.patch.object(rtk_bridge.subprocess, "run", return_value=subprocess.CompletedProcess([], code, stdout=stdout, stderr=""))

    def test_hook_repassa_a_reescrita_do_rtk(self):
        rewrite = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": {"command": "rtk git status"}}})
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run(rewrite) as run:
            out = self.hook("git status")
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["updatedInput"]["command"], "rtk git status")
        self.assertEqual(run.call_args.args[0], ["rtk", "hook", "claude"])

    def test_hook_vale_para_powershell(self):
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run('{"ok": 1}'):
            self.assertEqual(self.hook("git status", tool="PowerShell"), '{"ok": 1}')

    def test_hook_mudo_nos_casos_sem_reescrita(self):
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run('{"ok": 1}') as run:
            self.assertEqual(self.hook("git diff --staged"), "")             # exclude
            self.assertEqual(self.hook("ls", tool="Read"), "")               # outra ferramenta
            with mock.patch.dict(os.environ, {"JARVIS_RTK": "0"}):
                self.assertEqual(self.hook("git status"), "")                # desligado na hora
            run.assert_not_called()
        self.write({"rtk": {"enabled": False}})
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run('{"ok": 1}') as run:
            self.assertEqual(self.hook("git status"), "")                    # desligado no arquivo
            run.assert_not_called()

    def hook_raw(self, payload):
        """The payload as UTF-8 bytes behind a cp1252 text stdin - what Windows gives a hook (python3 without UTF-8 mode)."""
        stdin = io.TextIOWrapper(io.BytesIO(json.dumps(payload, ensure_ascii=False).encode("utf-8")), encoding="cp1252")
        out = io.StringIO()
        with mock.patch("sys.stdin", stdin), redirect_stdout(out):
            self.assertEqual(rtk_bridge.cmd_hook(), 0)
        return out.getvalue()

    def test_hook_le_o_payload_em_utf8(self):
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run('{"ok": 1}') as run:
            self.hook_raw({"tool_name": "Bash", "tool_input": {"command": "git commit -m 'regra de negócio'"}})
        self.assertIn("negócio", run.call_args.kwargs["input"])
        self.assertNotIn("negÃ³cio", run.call_args.kwargs["input"])

    def test_hook_nao_reescreve_no_modo_automatico(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "git status"}, "permission_mode": "auto"}
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run('{"ok": 1}') as run:
            self.assertEqual(self.hook_raw(payload), "")  # auto mode refuses a rewritten input: no rewrite
            run.assert_not_called()
            self.assertEqual(self.hook_raw(dict(payload, permission_mode="default")), '{"ok": 1}')
        self.write({"rtk": {"enabled": True, "skip_permission_modes": []}})  # list of the file: auto rewrites again
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run('{"ok": 1}'):
            self.assertEqual(self.hook_raw(payload), '{"ok": 1}')
        self.assertEqual(rtk_bridge.normalize_rtk({"enabled": True})["skip_permission_modes"], ["auto"])

    def test_hook_sem_rtk_instalado_ou_com_erro(self):
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value=None):
            self.assertEqual(self.hook("git status"), "")
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), \
                mock.patch.object(rtk_bridge.subprocess, "run", side_effect=subprocess.TimeoutExpired("rtk", 3)):
            self.assertEqual(self.hook("git status"), "")
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run("não é json"):
            self.assertEqual(self.hook("git status"), "")
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run('{"ok": 1}', code=2):
            self.assertEqual(self.hook("git status"), "")

    def test_status(self):
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), mock.patch.object(rtk_bridge, "rtk_version", return_value="0.49.0"):
            with mock.patch.object(rtk_bridge, "agents_hook", return_value=True):
                self.assertEqual(rtk_bridge.status()["label"], "RTK active (0.49.0) - agents: hook")
            with mock.patch.object(rtk_bridge, "agents_hook", return_value=False):
                self.assertEqual(rtk_bridge.status()["label"], "RTK active (0.49.0) - agents: payload line")
                self.assertEqual(rtk_bridge.status()["agents"], "payload")
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value=None):
            self.assertEqual(rtk_bridge.status()["state"], "ausente")
        self.write({})
        self.assertEqual(rtk_bridge.status()["state"], "desabilitado")

    def test_gain_le_o_resumo_do_projeto(self):
        out = json.dumps({"summary": {"total_commands": 4, "total_input": 135, "total_output": 35, "total_saved": 100,
                                      "avg_savings_pct": 74.0, "total_time_ms": 188, "oversized_excluded": 2}})
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), self.fake_run(out) as run:
            g = rtk_bridge.gain(self.tmp)
        self.assertEqual(g, {"total_commands": 4, "total_input": 135, "total_output": 35, "total_saved": 100, "total_time_ms": 188,
                             "oversized_excluded": 2})
        self.assertEqual(run.call_args.args[0], ["rtk", "gain", "-p", "-f", "json"])
        self.assertEqual(run.call_args.kwargs["cwd"], os.path.abspath(self.tmp))
        self.write({})
        self.assertIsNone(rtk_bridge.gain(self.tmp))


class PrefixTest(unittest.TestCase):
    def test_rtk_e_prefixo_de_commit_e_gate(self):
        self.assertEqual(stats.classify('rtk git commit -m "feat: x"'), [{"t": "commit"}])
        self.assertEqual(stats.classify("/c/Users/x/.local/bin/rtk.exe git commit -m x"), [{"t": "commit"}])
        g = stats.classify(f"rtk {S}run_gate.py NN-1 --level quick --task T2")
        self.assertEqual((g[0]["script"], g[0]["task"]), ("run_gate", "T2"))
        self.assertEqual(stats.classify("rtk git status"), [])


class SummarizeTest(unittest.TestCase):
    def ev(self, kind, ts, g, state="ativo"):
        return {"t": "rtk", "kind": kind, "ts": ts, "state": state, "root": "/r", "gain": g}

    def test_diferenca_entre_inicio_e_fim(self):
        r = stats.summarize_rtk(None, [self.ev("inicio", 1, gain(10, 1000, 400)), self.ev("fim", 9, gain(14, 1800, 500))], open_flow=False)
        self.assertEqual((r["state"], r["commands"], r["input_tokens"], r["output_tokens"], r["saved_tokens"]), ("ativo", 4, 800, 100, 700))
        self.assertEqual(r["savings_pct"], 87.5)
        self.assertTrue(r["final"])

    def test_execucao_aberta_le_ao_vivo(self):
        with mock.patch.object(stats, "rtk_live", return_value={"state": "ativo", "gain": gain(12, 1300, 400)}) as live:
            r = stats.summarize_rtk(None, [self.ev("inicio", 1, gain(10, 1000, 400))], open_flow=True)
        live.assert_called_once()
        self.assertEqual((r["commands"], r["saved_tokens"], r["final"]), (2, 300, False))

    def test_estados_sem_numeros(self):
        self.assertEqual(stats.summarize_rtk(None, [], open_flow=False)["state"], "sem_leitura")
        r = stats.summarize_rtk(None, [self.ev("inicio", 1, None, state="desabilitado")], open_flow=True)
        self.assertEqual((r["state"], r["saved_tokens"]), ("desabilitado", 0))

    def test_diferenca_negativa_vira_zero(self):  # retenção do RTK apagou registros no meio da execução
        r = stats.summarize_rtk(None, [self.ev("inicio", 1, gain(50, 9000, 2000)), self.ev("fim", 9, gain(5, 800, 300))], open_flow=False)
        self.assertEqual((r["commands"], r["saved_tokens"]), (0, 0))

    def test_saidas_grandes_fora_da_conta(self):  # oversized_excluded: diferença entre as leituras, somada no agregado
        g0, g1 = dict(gain(10, 1000, 400), oversized_excluded=3), dict(gain(14, 1800, 500), oversized_excluded=5)
        r = stats.summarize_rtk(None, [self.ev("inicio", 1, g0), self.ev("fim", 9, g1)], open_flow=False)
        self.assertEqual(r["oversized_excluded"], 2)
        r0 = stats.summarize_rtk(None, [self.ev("inicio", 1, gain(1, 10, 5)), self.ev("fim", 9, gain(2, 20, 5))], open_flow=False)
        self.assertEqual(r0["oversized_excluded"], 0)  # leitura anterior à 1.16, sem o campo
        self.assertEqual(stats._merge_rtk([r, dict(r)])["oversized_excluded"], 4)

    def test_merge_soma_execucoes_ativas(self):
        a = {"state": "ativo", "commands": 3, "input_tokens": 900, "output_tokens": 300, "saved_tokens": 600, "cost_avoided_usd": 0.5, "final": True}
        b = {"state": "desabilitado", "commands": 0, "input_tokens": 0, "output_tokens": 0, "saved_tokens": 0, "cost_avoided_usd": 0, "final": True}
        m = stats._merge_rtk([a, b, dict(a)])
        self.assertEqual((m["state"], m["commands"], m["saved_tokens"], m["cost_avoided_usd"]), ("ativo", 6, 1200, 1.0))
        self.assertAlmostEqual(m["savings_pct"], 66.7)


class AgentHookTest(unittest.TestCase):
    """O instalador põe o hook do RTK no frontmatter dos agentes (Claude Code) e o rtk_bridge detecta quando ele vale."""

    AGENT = "---\nname: verifier\ndescription: \"x\"\nmodel: opus\ntools: Bash, Read\n---\n\n# Verifier\n"

    def setUp(self):
        import install
        self.install = install
        self.tmp = tempfile.mkdtemp(prefix="jarvis-rtk-agents-")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_claude_recebe_o_hook_com_a_base(self):
        out = self.install.agent_md_for("claude", self.AGENT, "C:\\Users\\dev\\.claude")
        front, body = self.install.split_frontmatter(out)
        self.assertEqual(body, "\n# Verifier\n")
        self.assertIn("hooks:", front)
        self.assertIn('    - matcher: "Bash|PowerShell"', front)
        cmd = next(ln for ln in front if "command:" in ln)
        self.assertIn('"C:/Users/dev/.claude/scripts/rtk_bridge.py"', cmd)
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", cmd)  # o Claude Code recusa a variável no hook de agente fora de plugin
        self.assertNotIn(self.install.BASE_PLACEHOLDER, out)
        self.assertIn(rtk_bridge.AGENT_HOOK_MARK, cmd)
        self.assertEqual(self.install.AGENT_HOOK_MARK, rtk_bridge.AGENT_HOOK_MARK)

    def test_idempotente_e_sem_frontmatter(self):
        once = self.install.agent_md_for("claude", self.AGENT, "/b")
        self.assertEqual(self.install.agent_md_for("claude", once, "/b"), once)  # já tem hooks: não duplica
        self.assertEqual(self.install.agent_md_for("claude", "# sem frontmatter\n", "/b"), "# sem frontmatter\n")

    def test_copilot_sem_hook(self):
        once = self.install.agent_md_for("claude", self.AGENT, "/b")
        for src in (self.AGENT, once):
            out = self.install.agent_md_for("copilot", src, "/b")
            self.assertNotIn("hooks:", out)
            self.assertNotIn("rtk_bridge", out)
            self.assertNotIn("model:", out)
            self.assertIn("tools: ['execute', 'read']", out)

    def test_todos_os_agentes_do_repositorio(self):
        n = 0
        for _, _, path in self.install.iter_agents():
            with open(path, encoding="utf-8") as f:
                src = f.read()
            self.assertFalse(any(ln.startswith("hooks:") for ln in self.install.split_frontmatter(src)[0]), path)
            front, _ = self.install.split_frontmatter(self.install.agent_md_for("claude", src, "/b"))
            self.assertTrue(any(rtk_bridge.AGENT_HOOK_MARK in ln for ln in front), path)
            n += 1
        self.assertGreater(n, 20)

    def write_agent(self, base, text):
        path = os.path.join(base, ".claude", "agents", "tools", "verifier.md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_deteccao_do_hook_nos_agentes_instalados(self):
        home, proj = os.path.join(self.tmp, "home"), os.path.join(self.tmp, "proj")
        os.makedirs(home)
        os.makedirs(proj)
        with mock.patch.object(rtk_bridge.os.path, "expanduser", return_value=home):
            self.assertFalse(rtk_bridge.agents_hook(proj))                    # nada instalado (plugin)
            self.write_agent(home, self.AGENT)
            self.assertFalse(rtk_bridge.agents_hook(proj))                    # instalado sem o hook (versão < 1.16)
            self.write_agent(home, self.AGENT + 'texto citando /scripts/rtk_bridge.py" fora do frontmatter\n')
            self.assertFalse(rtk_bridge.agents_hook(proj))
            self.write_agent(proj, self.install.agent_md_for("claude", self.AGENT, proj))
            self.assertTrue(rtk_bridge.agents_hook(proj))                     # escopo de projeto
            self.write_agent(home, self.install.agent_md_for("claude", self.AGENT, home))
            self.assertTrue(rtk_bridge.agents_hook(os.path.join(self.tmp, "outro")))  # escopo de usuário

    def test_plugin_install_grava_os_agentes_com_o_hook(self):
        import plugin_install
        out = io.StringIO()
        with redirect_stdout(out):
            root, _ = plugin_install.build_plugin(self.tmp, plugin_install.Log(), False, os.path.join(self.tmp, "bk"))
        with open(os.path.join(root, "agents", "tools", "verifier.md"), encoding="utf-8") as f:
            front, _ = self.install.split_frontmatter(f.read())
        cmd = next(ln for ln in front if rtk_bridge.AGENT_HOOK_MARK in ln)
        self.assertIn(root.replace("\\", "/") + "/scripts/rtk_bridge.py", cmd)


class QuietTest(unittest.TestCase):
    """`suppress_hook_warning = true` no config.toml do RTK (o aviso "No hook installed - run rtk init -g")."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-rtk-quiet-")
        self.path = os.path.join(self.tmp, "rtk", "config.toml")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def write(self, text):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def backups(self):
        return [n for n in os.listdir(os.path.dirname(self.path)) if n.startswith("config.toml.bak-")]

    def test_troca_false_por_true_com_backup(self):
        self.write("[tracking]\nenabled = true\n\n[hooks]\nexclude_commands = []\nsuppress_hook_warning = false\n\n[limits]\nx = 1\n")
        self.assertEqual(rtk_bridge.set_suppress_warning(self.path), "changed")
        text = self.read()
        self.assertIn("suppress_hook_warning = true", text)
        self.assertNotIn("suppress_hook_warning = false", text)
        self.assertIn("[limits]\nx = 1", text)
        self.assertEqual(len(self.backups()), 1)
        self.assertEqual(rtk_bridge.set_suppress_warning(self.path), "unchanged")
        self.assertEqual(len(self.backups()), 1)

    def test_secao_sem_a_chave_e_arquivo_sem_secao(self):
        self.write("[hooks]\nexclude_commands = []\n[limits]\nx = 1\n")
        rtk_bridge.set_suppress_warning(self.path)
        self.assertEqual(self.read(), "[hooks]\nsuppress_hook_warning = true\nexclude_commands = []\n[limits]\nx = 1\n")
        self.write("[tracking]\nenabled = true\n")
        rtk_bridge.set_suppress_warning(self.path)
        self.assertEqual(self.read(), "[tracking]\nenabled = true\n\n[hooks]\nsuppress_hook_warning = true\n")

    def test_chave_de_outra_secao_nao_conta(self):
        self.write("[display]\nsuppress_hook_warning = true\n")
        self.assertEqual(rtk_bridge.set_suppress_warning(self.path), "changed")
        self.assertIn("[hooks]\nsuppress_hook_warning = true", self.read())

    def test_sem_arquivo_cria(self):
        self.assertEqual(rtk_bridge.set_suppress_warning(self.path), "changed")
        self.assertEqual(self.read(), "[hooks]\nsuppress_hook_warning = true\n")
        self.assertEqual(self.backups(), [])

    def test_quiet_sem_rtk(self):
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value=None):
            self.assertFalse(rtk_bridge.quiet()[0])

    def test_quiet_acha_o_arquivo_pelo_rtk_config(self):
        self.write("[hooks]\nsuppress_hook_warning = false\n")
        out = f"Config: {self.path}\n\n[hooks]\n"
        with mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), \
                mock.patch.object(rtk_bridge.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=out, stderr="")):
            ok, msg = rtk_bridge.quiet()
        self.assertTrue(ok, msg)
        self.assertIn("suppress_hook_warning = true", self.read())


class ExecutionRtkTest(unittest.TestCase):
    """Leitura inicial no `stats.py start`, final quando a execução termina; versão do Jarvis no fluxo e no agregado."""

    def setUp(self):
        self.e = Env()
        self.snaps = iter([gain(10, 1000, 400), gain(16, 2600, 700), gain(20, 3000, 800), gain(25, 3500, 900)])
        self.patches = [
            mock.patch.object(stats, "ensure_dashboard", lambda store, wait=0.0: "http://127.0.0.1:8765/"),
            mock.patch.object(stats, "rtk_snapshot", lambda root: {"state": "ativo", "root": root, "gain": next(self.snaps)}),
            mock.patch.object(stats, "rtk_live", lambda store, root: {"state": "ativo", "gain": gain(99, 9900, 900)}),
            mock.patch.object(stats, "jarvis_version", lambda: "1.5"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.e.close()

    def test_economia_por_execucao_e_versao(self):
        e = self.e
        e.at(0)
        out = io.StringIO()
        with redirect_stdout(out):
            stats.main(["start", "--root", e.repo])
        self.assertIn("Jarvis IA 1.5", out.getvalue())
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.bash(100, S + "validate_spec.py NN-1234 --checkpoint")
        # nova invocação da skill: fecha a execução 1 (leitura final) e abre a 2 (leitura inicial)
        e.hook(500, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis-dev", "args": "NN-9"})
        e.bash(600, S + "jarvis_paths.py --task NN-9 --mkdir")
        old = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-1234", 1))
        new = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-9", 1))
        self.assertEqual(old["superseded_by"], "new run")
        self.assertEqual((old["rtk"]["commands"], old["rtk"]["saved_tokens"], old["rtk"]["final"]), (6, 1300, True))
        self.assertEqual((new["rtk"]["state"], new["rtk"]["final"]), ("ativo", False))  # aberta: leitura ao vivo
        self.assertEqual(new["rtk"]["commands"], 99 - 16)
        self.assertEqual(old["jarvis_version"], "1.5")
        agg = stats.read_json(os.path.join(e.base, "meu-servico", "Resume", "NN-1234", "statistics.json"))
        self.assertEqual((agg["rtk"]["saved_tokens"], agg["jarvis_version"], agg["jarvis_versions"]), (1300, "1.5", ["1.5"]))
        with open(os.path.join(e.base, "meu-servico", "Resume", "NN-1234", "statistics.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("## RTK", md)
        self.assertIn("jarvis: 1.5", md)

    def test_delivery_aprovada_grava_leitura_final(self):
        e = self.e
        e.at(0)
        with redirect_stdout(io.StringIO()):
            stats.main(["inicio", "--root", e.repo])  # alias em português de `start`
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.bash(900, S + "validate_resume.py NN-1234")
        rows = [r for r in stats.read_jsonl(e.store.session_events(SID)) if r.get("t") == "rtk"]
        self.assertEqual([r["kind"] for r in rows], ["inicio", "fim"])
        self.assertEqual(rows[1]["tk"], "meu-servico/NN-1234")


class VersionTest(unittest.TestCase):
    def test_versao_vem_do_arquivo_version(self):
        with open(os.path.join(REPO_ROOT, "VERSION"), encoding="utf-8") as f:
            expected = f.read().strip()
        self.assertEqual(jarvis_version.version(), expected)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(jarvis_version.main([]), 0)
        self.assertEqual(out.getvalue().strip(), f"Jarvis IA {expected}")

    def test_sem_version_usa_o_metadata_da_skill(self):
        with mock.patch.object(jarvis_version, "VERSION_FILE", os.path.join(REPO_ROOT, "nao-existe")):
            value, source = jarvis_version.version_info()
        self.assertEqual(value, jarvis_version._from_version_file()[0])
        self.assertTrue(source.endswith("SKILL.md"))

    def test_todos_os_lugares_batem_com_o_version(self):
        import bump_version
        self.assertEqual(bump_version.check(bump_version.current()), [])

    def test_semver_do_plugin(self):
        import bump_version
        self.assertEqual(bump_version.semver("1.5"), "1.5.0")
        self.assertEqual(bump_version.semver("1.5.2"), "1.5.2")

    def test_bump_writes_both_readmes_and_both_changelogs(self):
        """English README/CHANGELOG plus the Portuguese *.pt-BR.md: each CHANGELOG gets the section in its own language."""
        import bump_version
        with tempfile.TemporaryDirectory() as root:
            def put(rel, text):
                path = os.path.join(root, *rel.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                return path
            version_file = put("VERSION", "1.0\n")
            plugin = put(".claude-plugin/plugin.json", '{"name": "jarvis", "version": "1.0.0"}\n')
            put("skills/x/SKILL.md", '---\nname: x\nmetadata:\n  version: "1.0"\n---\n\n**Version:** 1.0\n')
            readmes = (put("README.md", "# X\n\n**Version:** 1.0 · `/jarvis version`\n"),
                       put("README.pt-BR.md", "# X\n\n**Versão:** 1.0 · `/jarvis version`\n"))
            en = put("CHANGELOG.md", "# Changelog\n\nIntro.\n\n## [1.0] - 2020-01-01\n\n- first\n")
            pt = put("CHANGELOG.pt-BR.md", "# Changelog\n\nIntro.\n\n## [1.0] - 2020-01-01\n\n- primeira\n")
            changelogs = ((en, "- (describe the changes of this version)"), (pt, "- (descreva as mudanças desta versão)"))
            with mock.patch.multiple(bump_version, ROOT=root, VERSION_FILE=version_file, PLUGIN_JSON=plugin,
                                     SKILLS_DIR=os.path.join(root, "skills"), READMES=readmes, CHANGELOGS=changelogs):
                # plugin.json, SKILL.md (metadata and body line), the 2 READMEs and the 2 CHANGELOGs
                self.assertEqual(len(bump_version.check("2.0")), 7)
                bump_version.apply("2.0")
                self.assertEqual(bump_version.check("2.0"), [])
            for path in readmes:
                with open(path, encoding="utf-8") as f:
                    self.assertIn(":** 2.0 ·", f.read())
            with open(en, encoding="utf-8") as f:
                text = f.read()
            self.assertLess(text.index("## [2.0]"), text.index("## [1.0]"))
            self.assertIn("- (describe the changes of this version)", text)
            with open(pt, encoding="utf-8") as f:
                text = f.read()
            self.assertLess(text.index("## [2.0]"), text.index("## [1.0]"))
            self.assertIn("- (descreva as mudanças desta versão)", text)


CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008


class NoConsoleWindowTest(unittest.TestCase):
    """Windows: nada que o Jarvis dispara em segundo plano pode abrir janela de console (piscava a cada `rtk gain`)."""

    def test_chamadas_do_rtk_rodam_sem_janela(self):
        expected = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
        self.assertEqual(rtk_bridge.NO_WINDOW, expected)
        done = subprocess.CompletedProcess([], 0, stdout='{"summary": {}}', stderr="")
        with mock.patch.object(rtk_bridge, "status", return_value={"state": "ativo", "bin": "rtk"}), \
                mock.patch.object(rtk_bridge.subprocess, "run", return_value=done) as run:
            rtk_bridge.gain(".")
            rtk_bridge.rtk_version("rtk")
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            for key, value in expected.items():
                self.assertEqual(call.kwargs.get(key), value)

    def test_painel_sobe_com_console_invisivel(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mock.Mock(dir=tmp, base=tmp)
            with mock.patch.object(stats, "dashboard_enabled", return_value=True), \
                    mock.patch.object(stats, "dashboard_url", return_value=None), \
                    mock.patch.object(stats, "_wait_url", return_value=None), \
                    mock.patch.object(stats.os, "name", "nt"), \
                    mock.patch("subprocess.Popen") as popen:
                stats.ensure_dashboard(store)
        flags = popen.call_args.kwargs["creationflags"]
        self.assertTrue(flags & CREATE_NO_WINDOW)
        self.assertFalse(flags & DETACHED_PROCESS)  # sem console, cada `rtk`/`git` do painel abria uma janela

    @unittest.skipUnless(os.name == "nt", "só no Windows")
    def test_processo_do_painel_tem_console_para_os_filhos_herdarem(self):
        probe = "import ctypes, sys; sys.exit(0 if ctypes.windll.kernel32.GetConsoleCP() else 3)"
        for flags, has_console in ((stats.DASHBOARD_FLAGS_NT, True), (DETACHED_PROCESS, False)):
            code = subprocess.run([sys.executable, "-c", probe], creationflags=flags, timeout=30).returncode
            self.assertEqual(code == 0, has_console, hex(flags))


if __name__ == "__main__":
    unittest.main()
