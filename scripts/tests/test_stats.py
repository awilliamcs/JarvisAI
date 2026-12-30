#!/usr/bin/env python3
"""
Testes do painel de estatísticas do jarvis-dev (scripts/stats.py).

Simula uma execução completa da skill com payloads de hook, relógio controlado, um transcript no
formato do Claude Code (mesma mensagem em várias linhas, uma por bloco de conteúdo) e transcripts
de subagentes - incluindo um commit feito dentro de um worker, que nenhum hook vê.

Rodar: python3 scripts/tests/test_stats.py -v   (só biblioteca padrão)
"""

import datetime
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

# Este arquivo mora em scripts/tests/; os módulos testados, um nível acima.
SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
import stats  # noqa: E402

T0 = 1_790_000_000.0  # relógio fictício
SID = "11111111-2222-3333-4444-555555555555"


def z(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


class Transcript:
    """Escreve linhas no formato do transcript do Claude Code (tempos em segundos a partir de T0)."""

    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8").close()
        self.n = 0

    def _w(self, obj):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj) + "\n")

    def reply(self, offset, out=100, inp=5, cr=1000, cw=200, blocks=2, tool=None, stop="tool_use", model="claude-teste-principal", cw1h=0):
        """Uma resposta do modelo, repetida em `blocks` linhas com o mesmo usage (como o Claude Code grava).

        cw1h: parte do cache gravado com TTL de 1 h (usage.cache_creation.ephemeral_1h_input_tokens), para o custo.
        """
        ts = T0 + offset
        self.n += 1
        mid = f"msg_{self.n:04d}"
        usage = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr, "cache_creation_input_tokens": cw}
        if cw1h:
            usage["cache_creation"] = {"ephemeral_5m_input_tokens": cw - cw1h, "ephemeral_1h_input_tokens": cw1h}
        for i in range(blocks):
            content = [{"type": "text", "text": "..."}]
            if tool and i == blocks - 1:
                content = [{"type": "tool_use", "id": tool[0], "name": "Bash", "input": {"command": tool[1]}}]
            self._w({"type": "assistant", "timestamp": z(ts), "message": {"id": mid, "model": model, "usage": usage, "content": content,
                                                                          "stop_reason": stop if i == blocks - 1 else None}})
        return inp + out + cr + cw

    def result(self, offset, tuid, is_error=False):
        self._w({"type": "user", "timestamp": z(T0 + offset), "message": {"content": [{"type": "tool_result", "tool_use_id": tuid, "is_error": is_error}]}})


class Env:
    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-stats-")
        self.base = os.path.join(self.tmp, "artefatos")
        self.repo = os.path.join(self.tmp, "meu-servico")
        os.makedirs(self.repo)
        self.tp = os.path.join(self.tmp, "claude", f"{SID}.jsonl")
        self.transcript = Transcript(self.tp)
        self.clock = T0
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")  # isola dos dados reais de setups/jarvis.config.json
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write("{}")
        self.patches = [
            mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": self.base, "JARVIS_STATS_DASHBOARD": "0", "JARVIS_CONFIG": self.cfg,
                                         "JARVIS_PROJECT": "meu-servico", "CLAUDE_CODE_SESSION_ID": SID,
                                         "JARVIS_LANGUAGE": "pt-BR"}),  # o statistics.md conferido aqui é o português
            mock.patch.object(stats, "now", lambda: self.clock),
        ]
        for p in self.patches:
            p.start()
        self.store = stats.Store(self.base)

    def close(self):
        for p in reversed(self.patches):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def at(self, offset):
        self.clock = T0 + offset
        return self.clock

    def hook(self, offset, event, **extra):
        self.at(offset)
        payload = {"hook_event_name": event, "session_id": SID, "transcript_path": self.tp, "cwd": self.repo, **extra}
        return stats.handle_hook(payload, self.store)

    def bash(self, offset, command, ok=True, tuid=None):
        tuid = tuid or f"tu_{int(offset)}"
        self.transcript.reply(offset - 1, tool=(tuid, command))
        self.transcript.result(offset, tuid, is_error=not ok)
        return self.hook(offset, "PostToolUse" if ok else "PostToolUseFailure",
                         tool_name="Bash", tool_input={"command": command}, tool_use_id=tuid,
                         **({} if ok else {"error": "Exit code 1"}))

    @property
    def task_dir(self):
        return os.path.join(self.base, "meu-servico", "Resume", "NN-1234")

    def stats(self):
        return stats.read_json(os.path.join(self.task_dir, "statistics.json"))


S = "python3 C:\\Users\\dev\\.claude\\skills\\jarvis-dev\\scripts\\"


class ClassifyTest(unittest.TestCase):
    def test_gates_and_targets(self):
        g = stats.classify(S + "validate_spec.py NN-1234 --checkpoint")
        self.assertEqual(g, [{"t": "gate", "script": "validate_spec", "cp": True, "planmode": False, "target": "NN-1234"}])
        g = stats.classify("python3 s/validate_constitution.py --plan --jira NN-9")[0]
        self.assertTrue(g["planmode"])
        self.assertEqual(g["target"], "NN-9")
        g = stats.classify("python3 s/validate_tasks.py /x/Plan/exportar-pedidos/tasks.md")[0]
        self.assertEqual(g["target"], "exportar-pedidos")

    def test_chained_and_commits(self):
        cmd = "python3 s/check_commit.py --message 'feat: x' && git add -A && git commit -m 'feat: x'"
        self.assertEqual([g["t"] for g in stats.classify(cmd)], ["gate", "commit"])
        self.assertEqual(stats.classify("git commit --amend --no-edit"), [])
        self.assertEqual(stats.classify("git -C repo commit -m 'fix: y'"), [{"t": "commit"}])

    def test_task_from_command(self):
        self.assertEqual(stats.task_from_command(S + "jarvis_paths.py --task NN-1234 --mkdir"), "NN-1234")
        self.assertEqual(stats.task_from_command("python3 s/validate_state.py exportar-pedidos"), "exportar-pedidos")
        self.assertIsNone(stats.task_from_command("python3 s/stats.py bind NN-1"))
        self.assertIsNone(stats.task_from_command("python3 s/validate_constitution.py --plan"))

    def test_run_gate_e_gate_do_execute(self):
        g = stats.classify(S + "run_gate.py NN-1234 --level build --task T3")
        self.assertEqual(g, [{"t": "gate", "script": "run_gate", "cp": False, "planmode": False, "target": "NN-1234", "level": "build", "task": "T3"}])
        # mesmo efeito do check_commit: sinaliza Execute em andamento e não encerra etapa, passe ou falhe
        self.assertEqual(stats.gate_effect(dict(g[0], ok=True)), ("execute", None))
        self.assertEqual(stats.gate_effect(dict(g[0], ok=False)), ("execute", None))
        self.assertEqual(stats.task_from_command("python3 s/run_gate.py --level quick NN-7 --root ."), "NN-7")
        self.assertTrue(stats.INTEREST_RE.search("python3 s/run_gate.py NN-1 --level full"))
        self.assertIn("run_gate", stats.GATE_SCRIPTS)

    # ---- citar o nome de um script não é executá-lo
    def test_citar_nao_e_executar(self):
        for cmd in (
            'S="C:/u/.claude/scripts"; grep -n "count_tests" $S/run_gate.py | head -30',
            "cat run_gate.py && sed -n 1,20p check_commit.py && head validate_state.py",
            "printf '%s\\n' \"- grep em run_gate.py/check_commit.py abre Execute\" >> MEMORY.md",
            'echo "python3 s/validate_resume.py NN-1" && grep -n "git commit" implement.md',
            "python3 - <<'EOF'\nimport subprocess\nsubprocess.run('python3 s/run_gate.py NN-1 --level quick', shell=True)\nEOF",
            "python3 s/run_gate.py NN-1 --level quick --dry-run",
            'python -c "import run_gate" && python -m validate_spec',
            "grep -rn 'jarvis_paths.py --task' references/*.md",
        ):
            self.assertEqual(stats.classify(cmd), [], cmd)
            self.assertIsNone(stats.task_from_command(cmd), cmd)

    def test_formas_de_executar(self):
        g = stats.classify('& python "C:\\Users\\a\\.claude\\skills\\jarvis-dev\\scripts\\run_gate.py" NN-1 --level quick --task T2')
        self.assertEqual((g[0]["script"], g[0]["target"], g[0]["level"], g[0]["task"]), ("run_gate", "NN-1", "quick", "T2"))
        self.assertTrue(stats.classify("uv run --with pyyaml python s/validate_spec.py NN-1 --checkpoint")[0]["cp"])
        self.assertEqual(stats.classify("if python3 s/validate_state.py NN-1; then echo ok; fi")[0]["script"], "validate_state")
        self.assertEqual(stats.classify("./validate_tasks.py NN-1")[0]["target"], "NN-1")
        self.assertEqual(stats.classify("cd repo && git -C . -c user.name=x commit -m 'fix: y'"), [{"t": "commit"}])
        # caminho do script entre aspas: o ID vem certo (antes saía nulo por causa da aspa de fechamento)
        g = stats.classify('R="C:/r"; python3 "C:/u/scripts/validate_tasks.py" NN-388 --root "$R" --checkpoint 2>&1 | tail -1')
        self.assertEqual((g[0]["target"], g[0]["cp"]), ("NN-388", True))
        # o corpo do heredoc é ignorado; o gate depois dele conta
        cmd = "python3 - \"$P\" <<'PY'\nprint('run_gate.py')\nPY\npython3 s/validate_tasks.py NN-1"
        self.assertEqual([x["script"] for x in stats.classify(cmd)], ["validate_tasks"])

    def test_root_dentro_dos_artefatos_nao_vira_projeto(self):
        e = Env()
        os.environ.pop("JARVIS_PROJECT", None)  # o projeto sai do --root/cwd, como numa sessão real (o patch restaura)
        try:
            const = os.path.join(e.base, "meu-servico", "Constitution")
            os.makedirs(os.path.join(e.base, "meu-servico", "Plan", "NN-1"), exist_ok=True)
            os.makedirs(const, exist_ok=True)
            self.assertFalse(stats.valid_repo_root(const, e.store))
            self.assertFalse(stats.valid_repo_root(stats.SCRIPTS_DIR, e.store))
            self.assertTrue(stats.valid_repo_root(e.repo, e.store))
            self.assertTrue(stats.bad_project_dir("Constitution", const))
            self.assertTrue(stats.bad_project_dir("NN-1", os.path.join(e.base, "meu-servico", "Plan", "NN-1")))
            self.assertTrue(stats.bad_project_dir("meu-servico`", os.path.join(e.base, "meu-servico`")))
            self.assertFalse(stats.bad_project_dir("meu-servico", os.path.join(e.base, "meu-servico")))
            e.bash(10, S + "jarvis_paths.py --task NN-1 --mkdir")
            st = stats.read_json(e.store.session_state(SID))
            self.assertEqual(st["project"], "meu-servico")
            # o modelo roda um validador de dentro dos artefatos com --root . e um --project com crase de markdown
            e.bash(20, f'cd "{const}" && python3 s/validate_jira.py NN-1 --root .')
            e.bash(30, S + "validate_spec.py NN-1 --project meu-servico`")
            st = stats.read_json(e.store.session_state(SID))
            self.assertEqual((st["project"], st["tk"]), ("meu-servico", "meu-servico/NN-1"))
            self.assertFalse(os.path.isdir(os.path.join(const, "Resume")))
            # número de tarefa, nome de arquivo ou feature que não existe nos artefatos nunca trocam a feature
            for i, cmd in enumerate(("python3 s/validate_state.py T3", "python3 s/validate_tasks.py validate_tasks.py",
                                     "python3 s/validate_spec.py regra")):
                e.bash(40 + i, cmd)
            self.assertEqual(stats.read_json(e.store.session_state(SID))["tk"], "meu-servico/NN-1")
        finally:
            e.close()

    def test_ask_link_mostra_o_painel_sem_decidir_nada(self):
        e = Env()
        try:
            def run(url):
                out = io.StringIO()
                with mock.patch.object(stats, "dashboard_url", lambda store: url), \
                        mock.patch.dict(os.environ, {"JARVIS_STATS_DASHBOARD": "1"}), \
                        mock.patch("sys.stdin", io.StringIO(json.dumps({"session_id": SID, "tool_name": "AskUserQuestion"}))), \
                        redirect_stdout(out):
                    self.assertEqual(stats.cmd_ask_link(), 0)
                return out.getvalue()
            d = json.loads(run("http://127.0.0.1:8765/"))
            self.assertEqual(set(d), {"systemMessage"})  # nenhum campo de decisão: a pergunta e a permissão seguem iguais
            self.assertEqual(d["systemMessage"], f"📊 Dashboard: http://127.0.0.1:8765/?sid={SID}")
            self.assertEqual(run(None), "")  # painel fora do ar: mudo
        finally:
            e.close()

    def test_aliases_da_etapa_final(self):
        for alias in ("entrega", "pr", "resumo", "resume", "Entrega"):
            self.assertEqual(stats.normalize_stage(alias), "resume", alias)


class TasksObrigatorioTest(unittest.TestCase):
    """O Execute só começa depois do Tasks aprovado, mesmo com o Plan pulado. Sinal fraco antes do checkpoint do
    Tasks (run_gate/check_commit sem --task, validador sem ID, evento de uma simples menção) é ignorado."""

    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    def ate_o_specify(self):
        e = self.e
        e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis-dev", "args": "NN-1234"})
        e.bash(100, S + "validate_constitution.py")
        e.bash(410, S + "jarvis_paths.py --task NN-1234 --mkdir")
        with redirect_stdout(io.StringIO()):
            stats.main(["escopo", "Grande", "--root", e.repo])  # alias em português; Large: depois do Specify viria o Plan
        e.bash(900, S + "validate_spec.py NN-1234")
        e.bash(1000, S + "validate_spec.py NN-1234 --checkpoint")
        e.hook(1010, "Stop")
        e.hook(1300, "UserPromptSubmit", prompt="pode pular o plan")
        plan_dir = os.path.join(e.base, "meu-servico", "Plan", "NN-1234")
        os.makedirs(plan_dir, exist_ok=True)
        with open(os.path.join(plan_dir, "tasks.md"), "w", encoding="utf-8") as f:
            f.write("# Tasks\n\n### T1: a\n\n### T2: b\n")

    def status(self):
        return {r["key"]: r["status"] for r in self.e.stats()["stages"]}

    def test_grep_e_linha_de_base_no_tasks_nao_abrem_o_execute(self):
        e = self.e
        self.ate_o_specify()
        e.bash(1320, 'S="C:/u/scripts"; grep -n "count_tests" $S/run_gate.py | head -30')
        e.bash(1330, "printf '%s\\n' 'grep em run_gate.py e check_commit.py' >> MEMORY.md")
        e.bash(1340, S + "run_gate.py NN-1234 --level quick")  # linha de base no Tasks: sem --task, sinal fraco
        e.bash(1400, S + "validate_tasks.py NN-1234")
        e.hook(1410, "Stop")
        st = self.status()
        self.assertEqual((st["plan"], st["tasks"], st["execute"]), ("skipped", "running", "pending"), st)
        self.assertEqual(e.stats()["current_stage"], "tasks")
        e.hook(1500, "UserPromptSubmit", prompt="aprovado")
        e.bash(1600, S + "validate_tasks.py NN-1234 --checkpoint")
        e.bash(1700, S + "run_gate.py NN-1234 --level quick --task T1")
        st = self.status()
        self.assertEqual((st["plan"], st["tasks"], st["execute"]), ("skipped", "done", "running"), st)

    def test_eventos_falsos_ja_gravados_sao_ignorados(self):
        """Histórico: eventos que o hook antigo gravou a partir de um grep somem da linha do tempo na reconsolidação."""
        e = self.e
        self.ate_o_specify()
        st = stats.read_json(e.store.session_state(SID))
        gate = {"t": "gate", "cp": False, "planmode": False, "sid": SID, "ok": True}
        stats.append_jsonl(stats.target_for(e.store, st).events, stats._stamp(st, [
            dict(gate, script="run_gate", target=None, level=None, task=None, ts=T0 + 1320),
            dict(gate, script="check_commit", task=None, ts=T0 + 1330),
            dict(gate, script="validate_state", target=None, ts=T0 + 1335),
        ]))
        e.bash(1400, S + "validate_tasks.py NN-1234")
        e.hook(1410, "Stop")
        st = self.status()
        self.assertEqual((st["plan"], st["tasks"], st["execute"]), ("skipped", "running", "pending"), st)
        self.assertNotIn("run_gate", {g["script"] for g in e.stats()["gates"]})  # run_gate sem --level não é execução

    def test_commit_real_antes_do_checkpoint_abre_o_execute(self):
        """Sinal forte continua valendo: se o código foi commitado sem o checkpoint do Tasks, o painel mostra isso."""
        e = self.e
        self.ate_o_specify()
        e.bash(1400, "git add -A && git commit -m 'feat: t1'")
        st = self.status()
        self.assertEqual((st["tasks"], st["execute"]), ("skipped", "running"), st)


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    def run_flow(self, stop_at=None):
        e, tr = self.e, self.e.transcript
        e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis:jarvis-dev", "args": "NN-1234"})
        e.bash(10, S + "validate_constitution.py --plan", ok=False)
        tr.reply(50, out=300)
        e.bash(100, S + "validate_constitution.py")
        tr.reply(105, out=50, stop="end_turn")
        e.hook(110, "Stop")
        # 5 min aguardando confirmação para avançar
        e.hook(400, "UserPromptSubmit", prompt="pode seguir")
        e.bash(410, S + "jarvis_paths.py --task NN-1234 --mkdir")
        with redirect_stdout(io.StringIO()):
            stats.main(["scope", "Medium", "--root", e.repo])
        tr.reply(600, out=900)
        e.bash(900, S + "validate_spec.py NN-1234")
        e.hook(950, "Stop")
        e.hook(1000 - 20, "UserPromptSubmit", prompt="aprovado")
        e.bash(1000, S + "validate_spec.py NN-1234 --checkpoint")
        e.hook(1010, "Stop")
        e.hook(1300, "UserPromptSubmit", prompt="pode pular o plan")
        plan_dir = os.path.join(e.base, "meu-servico", "Plan", "NN-1234")
        os.makedirs(plan_dir, exist_ok=True)
        with open(os.path.join(plan_dir, "tasks.md"), "w", encoding="utf-8") as f:
            f.write("# Tasks\n\n### T1: a\n\n### T2: b\n\n### T3: c\n")
        e.bash(1320, S + "validate_tasks.py NN-1234")
        e.bash(1600, S + "validate_tasks.py NN-1234 --checkpoint")
        if stop_at == "tasks":
            return
        e.hook(1610, "Stop")
        e.hook(1650, "UserPromptSubmit", prompt="executa")
        e.bash(1700, "git add -A && git commit -m 'feat: t1'")
        if stop_at == "t1":
            return
        e.bash(2000, "git commit -m 'feat: t2'")
        # T3 dentro de um worker: o hook do agente principal não vê o commit
        e.hook(2010, "SubagentStart", agent_id="aw1", agent_type="jarvis:tools:phase-batch-worker")
        w = Transcript(os.path.join(e.tp[:-6], "subagents", "agent-aw1.jsonl"))
        w.reply(2100, out=400, cr=5000, tool=("tw1", "git commit -m 'feat: t3'"))
        w.result(2200, "tw1")
        w.reply(2210, out=20, stop="end_turn")
        with open(os.path.join(e.tp[:-6], "subagents", "agent-aw1.meta.json"), "w", encoding="utf-8") as f:
            json.dump({"agentType": "jarvis:tools:phase-batch-worker", "description": "Lote 1"}, f)
        e.hook(2600, "SubagentStart", agent_id="av1", agent_type="jarvis:tools:verifier")
        v = Transcript(os.path.join(e.tp[:-6], "subagents", "agent-av1.jsonl"))
        v.reply(2700, out=800, cr=8000, model="claude-teste-haiku")
        v.reply(2900, out=100, stop="end_turn", model="claude-teste-haiku")
        e.bash(3000, S + "validate_state.py NN-1234")
        e.hook(3010, "Stop")
        # Validation: negócio + code review da feature; a correção e o Verifier de novo ficam na própria etapa
        e.hook(3020, "UserPromptSubmit", prompt="segue para a validation")
        e.hook(3030, "SubagentStart", agent_id="ab1", agent_type="jarvis:tools:business-validator")
        e.hook(3031, "SubagentStart", agent_id="ar1", agent_type="jarvis:tools:feature-code-reviewer")
        e.bash(3040, S + "validate_validation.py NN-1234 --no-chain")
        e.bash(3050, "git commit -m 'fix: trata lista vazia'")
        e.hook(3060, "SubagentStart", agent_id="av2", agent_type="jarvis:tools:verifier")
        e.bash(3070, S + "validate_state.py NN-1234")
        e.bash(3080, S + "validate_validation.py NN-1234")
        e.hook(3090, "Stop")
        e.hook(3100, "UserPromptSubmit", prompt="gera o resumo")
        e.hook(3110, "SubagentStart", agent_id="ap1", agent_type="jarvis:tools:pull-request-writer")
        e.bash(3500, S + "validate_resume.py NN-1234")

    def test_full_flow(self):
        self.run_flow()
        s = self.e.stats()
        status = {r["key"]: r["status"] for r in s["stages"]}
        self.assertEqual(status, {"constitution": "done", "specify": "done", "plan": "skipped", "tasks": "done",
                                  "execute": "done", "validation": "done", "resume": "done"})
        ex_row = next(r for r in s["stages"] if r["key"] == "execute")
        self.assertEqual(ex_row["verifier"]["status"], "done")  # o Verifier é o passo de encerramento do Execute
        self.assertEqual(ex_row["end"], ex_row["verifier"]["end"])
        val = next(r for r in s["stages"] if r["key"] == "validation")
        self.assertGreaterEqual(val["start_ts"], ex_row["end_ts"])  # a correção e o Verifier de novo não reabrem o Execute
        self.assertGreater(ex_row["tokens"]["total"], ex_row["verifier"]["tokens"]["total"])
        self.assertEqual(s["status"], "completed")
        self.assertEqual(s["scope"], "Medium")
        self.assertEqual(s["execute"], {"tasks_total": 3, "done": 3, "commits": 4, "rework_commits": 1, "gate_log": None})
        self.assertEqual(s["sessions"][0]["path"], ["constitution", "specify", "tasks", "execute", "validation", "resume"])
        # a espera de 5 min entre Constitution e Specify fica fora das duas etapas
        self.assertGreaterEqual(s["totals"]["between_stages_s"], 280)
        const = next(r for r in s["stages"] if r["key"] == "constitution")
        self.assertAlmostEqual(const["active_s"], 100, delta=1)
        # tokens: cada message.id conta uma vez, e a soma por etapa bate com o total
        self.assertEqual(sum(r["tokens"]["total"] for r in s["stages"]), s["totals"]["tokens"]["total"])
        uniq = {}
        for path in (self.e.tp, os.path.join(self.e.tp[:-6], "subagents", "agent-aw1.jsonl"),
                     os.path.join(self.e.tp[:-6], "subagents", "agent-av1.jsonl")):
            for d in stats.read_jsonl(path):
                if d.get("type") == "assistant":
                    u = d["message"]["usage"]
                    uniq[(path, d["message"]["id"])] = sum(u.values())
        self.assertEqual(s["totals"]["tokens"]["total"], sum(uniq.values()))
        types = {a["type"]: a for a in s["subagents"]}
        first_verifier = next(a for a in s["subagents"] if a["type"] == "jarvis:tools:verifier")
        self.assertEqual((first_verifier["stage"], first_verifier["step"]), ("execute", "verifier"))
        self.assertEqual(types["jarvis:tools:verifier"]["stage"], "validation")  # o Verifier de novo, depois da correção
        self.assertEqual(types["jarvis:tools:business-validator"]["stage"], "validation")
        self.assertEqual(types["jarvis:tools:feature-code-reviewer"]["stage"], "validation")
        self.assertEqual(types["jarvis:tools:phase-batch-worker"]["tokens"]["output"], 420)
        gates = {g["script"]: g for g in s["gates"]}
        self.assertEqual(gates["validate_constitution"]["fails"], 1)
        # arquivos
        with open(os.path.join(self.e.task_dir, "statistics.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("# Estatísticas - NN-1234", md)
        self.assertIn("| Plan | ⏭ pulada |", md)
        self.assertFalse(os.path.exists(self.e.store.pending_stats(SID)), "o fluxo provisório deveria ter sumido no bind")
        hist = stats.read_json(self.e.store.history)
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0]["task"], "NN-1234")

    def test_subagente_concluido_pelo_meta_finished(self):
        # O Claude Code atual não grava a resposta final (end_turn) no transcript do subagente: ele termina no último
        # tool_result. O fim vem do `finished` do .meta.json; sem ele o subagente continua em andamento.
        self.run_flow(stop_at="t1")
        e = self.e
        sub_dir = os.path.join(e.tp[:-6], "subagents")
        for aid, offset, finished in (("apc1", 1750, True), ("apc2", 1850, None)):
            e.hook(offset, "SubagentStart", agent_id=aid, agent_type="code-reviewer-precommit")
            t = Transcript(os.path.join(sub_dir, f"agent-{aid}.jsonl"))
            t.reply(offset + 1, out=50, cr=3000, tool=(f"t{aid}", "git diff --staged"))
            t.result(offset + 15, f"t{aid}")
            meta = {"agentType": "code-reviewer-precommit", "description": f"Pré-commit {aid}"}
            if finished is not None:
                meta["finished"] = finished
            with open(os.path.join(sub_dir, f"agent-{aid}.meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f)
        e.bash(2000, "git commit -m 'feat: t2'")  # evento importante: consolida
        s = e.stats()
        self.assertNotEqual(s["status"], "completed")
        subs = {a["id"]: a for a in s["subagents"]}
        self.assertEqual(subs["apc1"]["status"], "completed")
        self.assertAlmostEqual(subs["apc1"]["duration_s"], 15, delta=1)
        self.assertEqual(subs["apc2"]["status"], "in progress")

    def test_forecast_mid_execute(self):
        self.run_flow(stop_at="t1")
        s = self.e.stats()
        self.assertEqual(s["current_stage"], "execute")
        fc = s["forecast"]
        self.assertIn("initial estimate", fc["basis"])
        self.assertIn("execute", fc["per_stage"])
        self.assertNotIn("plan", fc["per_stage"])  # Plan pulado não entra na previsão
        # 1 de 3 tarefas em ~50 s ativos -> ~100 s restantes no Execute
        self.assertAlmostEqual(fc["per_step"]["execute"], 2 * next(r for r in s["stages"] if r["key"] == "execute")["active_s"], delta=1)
        self.assertGreater(fc["per_stage"]["execute"], fc["per_step"]["execute"])  # a etapa pública inclui o Verifier previsto
        self.assertGreater(fc["remaining_s"], fc["per_stage"]["execute"])

    def test_history_feeds_next_forecast(self):
        self.run_flow()
        stats.write_json(self.e.store.history, stats.read_json(self.e.store.history) * 2)
        # uma feature nova, recém-começada, no mesmo projeto
        target = stats.Target(self.e.store, "meu-servico", os.path.join(self.e.base, "meu-servico"), "NN-2")
        stats.append_jsonl(target.events, [{"t": "skill", "ts": T0 + 9000, "sid": "outra"},
                                           {"t": "scope", "ts": T0 + 9001, "sid": "outra", "scope": "Médio"}])  # evento gravado antes: escopo em português
        s = stats.consolidate(target, T0 + 9010)
        fc = s["forecast"]
        self.assertIn("history (2", fc["basis"])
        hist = stats.read_json(self.e.store.history)[0]["stages"]
        self.assertAlmostEqual(fc["per_stage"]["specify"], hist["specify"], delta=1)
        self.assertNotIn("plan", fc["per_stage"])

    def test_pending_before_bind(self):
        e = self.e
        e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis:jarvis-dev"})
        e.bash(100, S + "validate_constitution.py")
        pending = stats.read_json(e.store.pending_stats(SID))
        self.assertTrue(pending["pending_task"])
        self.assertEqual(next(r for r in pending["stages"] if r["key"] == "constitution")["status"], "done")
        e.bash(200, S + "jarvis_paths.py --task NN-1234 --mkdir")
        s = e.stats()
        self.assertEqual(next(r for r in s["stages"] if r["key"] == "constitution")["status"], "done")
        self.assertFalse(os.path.exists(e.store.pending_stats(SID)))

    def test_verifier_fail_rework(self):
        e = self.e
        self.run_flow(stop_at="tasks")
        e.bash(1700, "git commit -m 'feat: t1'")
        e.hook(1710, "SubagentStart", agent_id="v1", agent_type="verifier")
        e.bash(1800, S + "validate_state.py NN-1234", ok=False)
        e.bash(1900, "git commit -m 'fix: gap'")
        e.hook(1910, "SubagentStart", agent_id="v2", agent_type="verifier")
        e.bash(2000, S + "validate_state.py NN-1234")
        s = e.stats()
        rows = {r["key"]: r for r in s["stages"]}
        self.assertEqual(rows["execute"]["segments"], 2)
        self.assertEqual(rows["execute"]["verifier"]["segments"], 2)
        self.assertEqual(rows["execute"]["verifier"]["status"], "done")
        self.assertNotIn("verifier", rows)
        self.assertEqual(s["execute"]["rework_commits"], 1)
        self.assertEqual({g["script"]: g["fails"] for g in s["gates"]}["validate_state"], 1)
        # o laço Execute -> Verifier -> Execute fica dentro do Execute público (o grafo mostra pelos commits de retrabalho)
        self.assertEqual(s["sessions"][0]["path"][-2:], ["tasks", "execute"])

    def test_path_registra_a_volta_para_etapa_anterior(self):
        """Grafo Fluxo de etapas: a sequência real das etapas chega ao statistics.json, ao agregado e ao resumo."""
        e = self.e
        self.run_flow(stop_at="t1")
        with redirect_stdout(io.StringIO()):
            stats.main(["mark", "plan", "--root", e.repo])  # volta explícita: o plano precisou ser refeito
        e.bash(2500, "git commit -m 'feat: t2'")
        s = e.stats()
        run = s["sessions"][0]
        self.assertEqual(run["path"], ["constitution", "specify", "tasks", "execute", "plan", "execute"])
        resumo = stats._summary_task(s, "statistics.json")
        self.assertEqual(resumo["runs"][0]["path"], run["path"])
        self.assertEqual(stats.stage_path([{"stage": "execute", "start": 1}, {"stage": "verifier", "start": 2},
                                           {"stage": "validation", "start": 3}, {"stage": "execute", "start": 4}]),
                         ["execute", "validation", "execute"])

    def test_run_gate_sinaliza_execute_com_ok_e_falha(self):
        e = self.e
        self.run_flow(stop_at="tasks")
        e.hook(1610, "Stop")
        e.hook(1650, "UserPromptSubmit", prompt="executa")
        e.bash(1700, S + "run_gate.py NN-1234 --level quick --task T1")
        s = e.stats()
        rows = {r["key"]: r["status"] for r in s["stages"]}
        self.assertEqual((rows["tasks"], rows["execute"]), ("done", "running"))
        self.assertEqual(s["current_stage"], "execute")
        e.bash(1800, S + "run_gate.py NN-1234 --level build", ok=False)  # exit != 0 -> PostToolUseFailure
        s = e.stats()
        gates = {g["script"]: g for g in s["gates"]}
        self.assertEqual((gates["run_gate"]["runs"], gates["run_gate"]["fails"]), (2, 1))
        self.assertEqual(s["current_stage"], "execute")  # gate reprovado não muda nem encerra a etapa
        self.assertEqual(s["execute"]["commits"], 0)     # gate não é commit: não conta tarefa concluída
        evs = [x for x in stats.read_jsonl(e.store.session_events(SID)) if x.get("script") == "run_gate"]
        self.assertEqual([(x["level"], x["ok"]) for x in evs], [("quick", True), ("build", False)])

    def test_painel_so_sobe_em_evento_importante(self):
        e = self.e
        e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis:jarvis-dev", "args": "NN-1234"})
        with mock.patch.object(stats, "ensure_dashboard") as ed:
            e.hook(20, "PostToolUse", tool_name="Read", tool_input={"file_path": "src/a.py"}, tool_use_id="tu_read")
            ed.assert_not_called()  # tool call comum (não importante) não sobe o painel
            e.bash(40, S + "validate_constitution.py")
            ed.assert_called_once()  # evento de gate sobe
            self.assertEqual(ed.call_args.args[0], e.store)

    def test_precos_casam_com_o_id_do_transcript(self):
        """price_for: prefixo mais longo, sem data/provedor/versão; desconhecido = None; override por arquivo."""
        self.assertEqual(stats.price_for("claude-opus-4-1-20250805")["key"], "claude-opus-4-1")
        self.assertEqual(stats.price_for("claude-opus-4")["key"], "claude-opus-4")
        self.assertEqual(stats.price_for("claude-opus-5-5")["key"], "claude-opus-5-5")
        self.assertEqual(stats.price_for("claude-opus-5")["key"], "claude-opus-5")
        self.assertEqual(stats.price_for("claude-sonnet-5-5")["input"], 2)
        self.assertEqual(stats.price_for("us.anthropic.claude-haiku-4-5-20251001-v1:0")["key"], "claude-haiku-4-5")
        self.assertEqual(stats.price_for("claude-opus-4-5@20251101")["key"], "claude-opus-4-5")
        self.assertEqual(stats.price_for("claude-fable-5-1")["cache_read"], 0.25)
        self.assertIsNone(stats.price_for("claude-teste-principal"))
        self.assertIsNone(stats.price_for("claude-opus-45"))  # fronteira: não é prefixo de versão
        self.assertIsNone(stats.price_for(None))
        c = stats.cost_of({"input": 1_000_000, "output": 100_000, "cache_read": 1_000_000, "cache_write": 200_000, "cache_write_1h": 50_000},
                          stats.price_for("claude-opus-5-5"))
        self.assertAlmostEqual(c["input_usd"], 4.0)
        self.assertAlmostEqual(c["output_usd"], 2.0)
        self.assertAlmostEqual(c["cache_read_usd"], 0.20)
        self.assertAlmostEqual(c["cache_write_usd"], 150_000 * 5 / 1e6 + 50_000 * 8 / 1e6)
        self.assertAlmostEqual(c["total_usd"], 4.0 + 2.0 + 0.20 + 0.75 + 0.40)
        self.assertIsNone(stats.cost_of({"input": 1}, None))
        e = Env()
        try:
            stats.write_json(os.path.join(e.store.dir, stats.LLM_PRICES_FILE),
                             {"claude-teste-principal": {"input": 1, "output": 2, "cache_write_5m": 1.25, "cache_write_1h": 2, "cache_read": 0.1},
                              "claude-opus-5-5": {"output": 30}})
            prices = stats.load_prices(e.store)
            self.assertEqual(stats.price_for("claude-teste-principal", prices)["output"], 2)
            self.assertEqual(stats.price_for("claude-opus-5-5", prices)["output"], 30)  # sobrescreve só o campo informado
            self.assertEqual(stats.price_for("claude-opus-5-5", prices)["input"], 4)
        finally:
            e.close()

    def test_custo_estimado_por_modelo_etapa_e_total(self):
        """totals.cost, models[].cost e stages[].cost_usd a partir do transcript; modelo sem preço fica fora e é listado."""
        e = Env()
        try:
            e.hook(0, "UserPromptSubmit")
            with redirect_stdout(io.StringIO()):
                stats.main(["bind", "NN-1234", "--root", e.repo])
            e.transcript.reply(1, inp=1000, out=100, cr=10_000, cw=2_000, cw1h=500, model="claude-opus-5-5", stop="end_turn")
            e.transcript.reply(2, inp=400, out=40, cr=0, cw=0, model="claude-teste-principal", stop="end_turn")
            e.hook(3, "Stop")
            s = e.stats()
            c = s["totals"]["cost"]
            expected = 1000 * 4 / 1e6 + 100 * 20 / 1e6 + 10_000 * 0.20 / 1e6 + 1500 * 5 / 1e6 + 500 * 8 / 1e6
            self.assertAlmostEqual(c["total_usd"], expected, places=6)
            self.assertAlmostEqual(c["cache_write_usd"], 1500 * 5 / 1e6 + 500 * 8 / 1e6, places=6)
            self.assertEqual(c["unknown_models"], ["claude-teste-principal"])
            self.assertEqual(c["unpriced_tokens"], 440)
            self.assertEqual(c["cache_write_1h_tokens"], 500)
            self.assertEqual(s["totals"]["tokens"]["cache_write_1h"], 500)
            models = {m["name"]: m for m in s["models"]}
            self.assertEqual(models["claude-opus-5-5"]["cost"]["price_key"], "claude-opus-5-5")
            self.assertIsNone(models["claude-teste-principal"]["cost"])
            self.assertAlmostEqual(sum(r["cost_usd"] for r in s["stages"]), expected, places=6)
            self.assertEqual(s["pricing"]["models"], {"claude-opus-5-5": "claude-opus-5-5", "claude-teste-principal": None})
            self.assertIn("as_of", s["pricing"])
            with open(os.path.join(e.task_dir, "statistics.md"), encoding="utf-8") as f:
                md = f.read()
            self.assertNotIn("Custo estimado", md)  # valores em US$ não são mais mostrados
            self.assertNotIn("US$", md)
            self.assertNotIn("sem preço cadastrado", md)  # sem valores em US$ no statistics.md
        finally:
            e.close()

    def test_evento_jev_entra_no_resumo_e_no_md(self):
        """Decisões assistidas pelo JEV (jev.py record_usage) viram o bloco `jev` do statistics.json e a seção do .md."""
        import argparse
        import jev
        e = Env()
        try:
            e.hook(0, "UserPromptSubmit")
            with redirect_stdout(io.StringIO()):
                stats.main(["bind", "NN-1234", "--root", e.repo])
            ns = argparse.Namespace(root=e.repo, project=None, group=None, company=None, base=None, task="NN-1234")
            e.at(10)
            self.assertTrue(jev.record_usage(ns, {"decision": "agent", "scope": "company", "company": "acme", "model": "jev-1.13.0",
                                                  "calls": 1, "input_tokens": 300, "output_tokens": 12, "latency_ms": 120,
                                                  "cached": False, "shadow": True, "action": "shadow", "confidence": 0.82,
                                                  "answer": "python-engineer", "agree": True, "ok": True}))
            e.at(20)
            jev.record_usage(ns, {"decision": "spec-criteria", "scope": "company", "company": "acme", "model": "jev-1.13.0",
                                  "calls": 2, "input_tokens": 900, "output_tokens": 30, "latency_ms": 300, "cached": False,
                                  "shadow": False, "action": "act", "confidence": None, "answer": "1/2", "agree": None, "ok": True})
            s = e.stats()
            j = s["jev"]
            self.assertEqual((j["events"], j["api_calls"], j["input_tokens"]), (2, 3, 1200))
            self.assertEqual(j["actions"], {"shadow": 1, "act": 1})
            self.assertEqual((j["compared"], j["agreed"]), (1, 1))
            self.assertAlmostEqual(j["cost_usd"], 1200 / 1e6 * 0.042)
            self.assertEqual([d["decision"] for d in j["by_decision"]], ["agent", "spec-criteria"])
            self.assertEqual(j["models"], ["jev-1.13.0"])
            with open(os.path.join(e.task_dir, "statistics.md"), encoding="utf-8") as f:
                md = f.read()
            self.assertIn("## JEV (TypeSafe)", md)
            self.assertIn("concordância LLM×JEV (sombra ou desfecho): 1/1", md)
            self.assertIn("| agent | 1 |", md)
        finally:
            e.close()

    def test_progresso_do_processo_na_etiqueta(self):
        """progress.pct: ponderado pelo tempo previsto por etapa; Plan fora da conta no escopo Médio; 100 só com a feature concluída."""
        e = self.e
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": ""}):
            os.environ.pop("CLAUDE_CODE_SESSION_ID")
            with redirect_stdout(io.StringIO()):
                e.at(0)
                stats.main(["mark", "constitution", "--root", e.repo])
                e.at(60)
                stats.main(["mark", "specify", "--task", "NN-1234", "--root", e.repo])
            p1 = e.stats()["progress"]
            self.assertTrue(0 < p1["pct"] < 99, p1)
            self.assertEqual(p1["stages"]["constitution"]["progress"], 1.0)
            self.assertEqual(p1["stages"]["specify"]["status"], "running")
            self.assertNotIn("plan", p1["stages"])  # escopo Médio (padrão) sem Plan iniciado: fora da conta
            self.assertEqual(p1["basis"], "initial estimate")
            # Pesos: estimativa inicial do escopo Médio (Execute = por tarefa × DEFAULT_TASKS)
            d = stats.DEFAULT_MINUTES["Medium"]
            total = (d["constitution"] + d["specify"] + d["tasks"] + d["execute_task"] * stats.DEFAULT_TASKS["Medium"] + d["verifier"] + d["validation"] + d["resume"]) * 60
            self.assertEqual(p1["pct"], round(100 * d["constitution"] * 60 / total))
            with redirect_stdout(io.StringIO()):
                e.at(600)
                stats.main(["mark", "tasks", "--root", e.repo])
            p2 = e.stats()["progress"]
            self.assertGreater(p2["pct"], p1["pct"])
            self.assertEqual(p2["stages"]["specify"]["progress"], 1.0)
            with redirect_stdout(io.StringIO()):
                e.at(1200)
                stats.main(["mark", "end", "--root", e.repo])
            s = e.stats()
            self.assertEqual(s["progress"], {"pct": 100, "basis": "completed", "stages": {}})
            with open(os.path.join(e.task_dir, "statistics.md"), encoding="utf-8") as f:
                self.assertIn("**Progresso:** 100% do processo", f.read())

    def test_manual_marks_without_hooks(self):
        """Harness sem hooks (Copilot): só as marcações manuais, sem sessão do Claude Code."""
        e = self.e
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": ""}):
            os.environ.pop("CLAUDE_CODE_SESSION_ID")
            with redirect_stdout(io.StringIO()):
                e.at(0)
                stats.main(["mark", "constitution", "--root", e.repo])
                e.at(300)
                stats.main(["mark", "specify", "--task", "NN-1234", "--root", e.repo])
                e.at(900)
                stats.main(["mark", "tasks", "--root", e.repo])
                e.at(1200)
                stats.main(["mark", "fim", "--root", e.repo])  # alias em português de `end`
        s = e.stats()
        status = {r["key"]: r["status"] for r in s["stages"]}
        self.assertEqual(status["constitution"], "done")
        self.assertEqual(status["plan"], "skipped")
        self.assertEqual(s["status"], "completed")
        self.assertFalse(s["tokens_available"])


    # ---- campos do painel: início/fim, tokens de entrada/saída, modelo, agentes, rótulos por etapa, prompt e artefatos
    def test_novos_campos_do_painel(self):
        self.run_flow()
        s = self.e.stats()
        self.assertEqual(s["model"], "claude-teste-principal")
        models = {m["name"]: m for m in s["models"]}
        self.assertIn("verifier", models["claude-teste-haiku"]["owners"])
        self.assertIn("main", models["claude-teste-principal"]["owners"])
        self.assertEqual(sum(m["tokens"]["total"] for m in s["models"]), s["totals"]["tokens"]["total"])
        self.assertEqual({a["name"] for a in s["agents_used"]}, {"phase-batch-worker", "verifier", "business-validator", "feature-code-reviewer", "pull-request-writer"})
        self.assertEqual(s["totals"]["ended_reason"], "completed")
        self.assertEqual(s["totals"]["ended"], s["live"]["since"])
        labels = {r["key"]: r["status_label"] for r in s["stages"]}
        self.assertEqual((labels["plan"], labels["execute"]), ("Skipped", "Completed"))
        files = {a["file"] for a in s["artifacts"]}
        self.assertIn("Plan/NN-1234/tasks.md", files)
        self.assertIn("Resume/NN-1234/statistics.md", files)
        self.assertIsNone(s["prompt"])
        self.assertEqual(s["project_dir"], os.path.join(self.e.base, "meu-servico"))
        with open(os.path.join(self.e.task_dir, "statistics.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("**Modelo:** claude-teste-principal", md)
        self.assertIn("## Artefatos", md)

    def test_prompt_inicial_e_fim_ao_ficar_ociosa(self):
        e = self.e
        self.run_flow(stop_at="t1")
        with redirect_stdout(io.StringIO()):
            e.at(1750)
            self.assertEqual(stats.main(["prompt", "--text", "Exportar pedidos em CSV; contexto: src/orders e o card NN-1234.",
                                         "--files", "src/orders/service.py, docs/pedidos.md", "--root", e.repo]), 0)
        s = e.stats()
        self.assertEqual(s["prompt"]["summary"], "Exportar pedidos em CSV; contexto: src/orders e o card NN-1234.")
        self.assertEqual(s["prompt"]["files"], ["src/orders/service.py", "docs/pedidos.md"])
        self.assertIsNone(s["totals"]["ended"])  # trabalhando: ainda sem fim
        self.assertEqual(next(r for r in s["stages"] if r["key"] == "execute")["status_label"], "Running")
        self.assertEqual(next(r for r in s["stages"] if r["key"] == "execute")["verifier"]["status_label"], "Queued")
        e.hook(1800, "Stop")
        s = e.stats()
        self.assertEqual(s["live"]["state"], "waiting")
        self.assertEqual(s["totals"]["ended_reason"], "idle")
        self.assertEqual(s["totals"]["ended"], stats.iso(T0 + 1800))
        e.hook(1900, "UserPromptSubmit", prompt="segue")
        self.assertIsNone(e.stats()["totals"]["ended"])
        self.assertIn("Exportar pedidos em CSV", open(os.path.join(e.task_dir, "statistics.md"), encoding="utf-8").read())


class DashboardServerTest(unittest.TestCase):
    def test_descobre_tarefas_em_dir_por_empresa_e_valida_artefato(self):
        import stats_dashboard
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "cfg.json")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"companies": []}, f)
            with mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": tmp, "JARVIS_CONFIG": cfg}):
                store = stats.Store(tmp)
                # arquivos de sessão no diretório único: `s` passou por duas features; `sid-1` só por B-2; `sid-2` ainda sem ID_Task
                pa, pb = os.path.join(tmp, "proj-a"), os.path.join(tmp, "Acme", "proj-b")
                stats.append_jsonl(store.session_events("s"), [
                    {"t": "skill", "ts": T0, "sid": "s"},
                    {"t": "bind", "ts": T0 + 1, "sid": "s", "task": "A-1", "tk": "proj-a/A-1", "project": "proj-a", "project_dir": pa},
                    {"t": "bind", "ts": T0 + 50, "sid": "s", "task": "B-2", "tk": "proj-b/B-2", "project": "proj-b", "project_dir": pb}])
                stats.append_jsonl(store.session_events("sid-1"), [
                    {"t": "bind", "ts": T0 + 10, "sid": "sid-1", "task": "B-2", "tk": "proj-b/B-2", "project": "proj-b", "project_dir": pb}])
                stats.append_jsonl(store.session_events("sid-2"), [{"t": "skill", "ts": T0, "sid": "sid-2"}])
                stats.write_json(store.session_state("sid-2"), {"sid": "sid-2", "project": "proj-a", "project_dir": pa})
                found = stats_dashboard.Monitor(store).targets()
                self.assertEqual(set(found), {"proj-a/A-1#s", "proj-b/B-2#s", "proj-b/B-2#sid-1", "sessao/sid-2"})  # fluxo = sessão × feature
                pd = pb
                os.makedirs(os.path.join(pd, "Plan", "B-2"))
                open(os.path.join(pd, "Plan", "B-2", "spec.md"), "w").close()
                self.assertTrue(stats_dashboard.resolve_artifact(pd, "Plan/B-2/spec.md"))
                self.assertIsNone(stats_dashboard.resolve_artifact(pd, "../proj-a/Resume/A-1/events.jsonl"))
                self.assertIsNone(stats_dashboard.resolve_artifact(pd, "Plan/B-2/spec.exe"))
                self.assertIsNone(stats_dashboard.resolve_artifact(pd, "Plan/B-2/nao-existe.md"))
                # a página segue a sessão: sessão -> fluxo, e a URL do `stats.py url` leva o sid
                stats.write_json(store.session_state("sid-1"), {"sid": "sid-1", "project": "proj-b", "project_dir": pd, "task": "B-2", "tk": "proj-b/B-2"})
                stats.write_json(store.session_state("s"), {"sid": "s", "project": "proj-b", "project_dir": pd, "task": "B-2", "tk": "proj-b/B-2"})
                m = stats_dashboard.Monitor(store)
                m.scan()
                sessions = m.state()["sessions"]
                self.assertEqual(sessions["sid-1"], "proj-b/B-2#sid-1")
                self.assertEqual(sessions["s"], "proj-b/B-2#s")  # a feature atual da sessão
                self.assertEqual(sessions["sid-2"], "sessao/sid-2")
                self.assertEqual({t["task_key"] for t in m.state()["tasks"]}, {"proj-a/A-1", "proj-b/B-2", None})
                flow_a = next(t for t in m.state()["tasks"] if t["key"] == "proj-a/A-1#s")
                self.assertEqual(flow_a["superseded_by"], "proj-b/B-2")  # a sessão seguiu para B-2
                self.assertEqual(stats.dashboard_link("http://127.0.0.1:8765/", sid="sid-1"), "http://127.0.0.1:8765/?sid=sid-1")
                self.assertEqual(stats.dashboard_link("http://127.0.0.1:8765/", task_key="proj-b/B-2"), "http://127.0.0.1:8765/?task=proj-b%2FB-2")


class SummaryTest(unittest.TestCase):
    """Resumo geral: sempre de UMA empresa, a partir dos statistics.json agregados das features dela."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-resumo-")
        self.cfg = os.path.join(self.tmp, "cfg.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"artifacts": {"dir": self.tmp}, "companies": [
                {"id": "acme", "name": "Acme", "artifacts": {"dir": os.path.join(self.tmp, "Acme")}},
                {"id": "globex", "name": "Globex", "artifacts": {"dir": os.path.join(self.tmp, "Globex")}}]}, f)
        self.env = mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": self.tmp, "JARVIS_CONFIG": self.cfg,
                                                "JARVIS_STATS_DASHBOARD": "0"})
        self.env.start()
        self.store = stats.Store(self.tmp)
        self.agg("Acme", "proj-a", "A-1", "acme", "concluída", 3600, 1000)
        self.agg("Acme", "proj-b", "B-2", "acme", "em andamento", 600, 250, profile="quick")
        self.agg("Globex", "proj-c", "C-3", "globex", "concluída", 120, 10)
        stats.write_json(os.path.join(self.tmp, "Acme", "proj-a", "Resume", "A-1", "statistics_v1.json"), {"aggregate": False})
        stats.write_json(os.path.join(self.tmp, "Acme", "proj-x", "Resume", "X-9", "statistics.json"), {"aggregate": False})

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def agg(self, group, project, task, company, status, active, tokens, profile=None):
        d = os.path.join(self.tmp, group, project, "Resume", task)
        stats.write_json(os.path.join(d, "statistics.json"), {
            "aggregate": True, "company": company, "project": project, "task": task, "task_key": f"{project}/{task}",
            "status": status, "scope": "Médio", "tokens_available": True, "execucoes_count": 2, "sessions_count": 1,
            **({"profile": profile} if profile else {}),
            "totals": {"started": "2026-10-01T10:00:00", "started_ts": T0, "active_s": active, "waiting_s": 30,
                       "tokens": {"input": tokens, "output": 5, "total": tokens + 5}, "cost": {"total_usd": 1.5}},
            "stages": [{"key": "execute", "name": "Execute", "status": "done", "active_s": active, "tokens": {"total": tokens}}],
            "sessions": [{"execucao": 2, "sid": "abcdef0123", "active_s": active}, {"execucao": 1, "sid": "abcdef0123"}],
            "jev": {"events": 3, "input_tokens": 900, "cost_usd": 0.0001}})
        with open(os.path.join(d, "statistics.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(f"# Estatísticas - {task}\n")

    def test_resumo_por_empresa(self):
        snap = stats.build_summary(self.store, "acme")
        self.assertEqual(snap["company"], {"id": "acme", "name": "Acme"})
        self.assertEqual(sorted(t["key"] for t in snap["tasks"]), ["proj-a/A-1", "proj-b/B-2"])  # só agregados, só da Acme
        a1 = next(t for t in snap["tasks"] if t["key"] == "proj-a/A-1")
        self.assertEqual((a1["active_s"], a1["tokens"]["total"], a1["cost_usd"], a1["execucoes"]), (3600, 1005, 1.5, 2))
        self.assertEqual([r["execucao"] for r in a1["runs"]], [1, 2])
        self.assertEqual((a1["profile"], a1["runs"][0]["profile"]), ("full", "full"))  # gravado sem o campo: full
        self.assertEqual(next(t for t in snap["tasks"] if t["key"] == "proj-b/B-2")["profile"], "quick")
        self.assertTrue(os.path.isfile(stats.summary_path(self.store, "acme")))
        self.assertEqual([t["key"] for t in stats.build_summary(self.store, "globex")["tasks"]], ["proj-c/C-3"])
        with self.assertRaises(Exception):
            stats.build_summary(self.store, "inexistente")

    def test_comando_exige_empresa_e_imprime_o_link(self):
        out = io.StringIO()
        with mock.patch.object(stats, "ensure_dashboard", lambda store, wait=0.0: "http://127.0.0.1:8765/"), redirect_stdout(out):
            self.assertEqual(stats.main(["summary", "--company", "acme"]), 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0], "http://127.0.0.1:8765/?view=geral&empresa=acme")
        self.assertIn("2 task(s) (1 completed)", lines[1])
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(stats.main(["summary"]), 2)  # sempre por empresa
            self.assertEqual(stats.main(["resumo", "--company", "nao-existe"]), 2)

    def test_rotas_do_painel(self):
        import socket
        import threading
        import urllib.error
        import urllib.request
        import stats_dashboard
        with socket.socket() as sk:
            sk.bind(("127.0.0.1", 0))
            port = sk.getsockname()[1]
        srv = stats_dashboard.ThreadingHTTPServer(("127.0.0.1", port), stats_dashboard.make_handler(stats_dashboard.Monitor(self.store), port))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def get(path):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
                        return r.status, r.read().decode("utf-8")
                except urllib.error.HTTPError as e:
                    return e.code, e.read().decode("utf-8")
            code, body = get("/api/geral?empresa=acme")  # sem resumo gravado: gera na hora
            self.assertEqual(code, 200)
            self.assertEqual(len(json.loads(body)["tasks"]), 2)
            self.assertEqual(get("/api/geral?empresa=acme&atualizar=1")[0], 200)
            self.assertEqual(get("/api/geral?empresa=nao-existe")[0], 404)
            self.assertEqual(get("/api/geral")[0], 400)
            code, body = get("/geral-arquivo?empresa=acme&task=proj-a%2FA-1&nome=statistics.md")
            self.assertEqual((code, body), (200, "# Estatísticas - A-1\n"))
            self.assertEqual(get("/geral-arquivo?empresa=acme&task=proj-a%2FA-1&nome=..%2F..%2Fcfg.json")[0], 404)
            self.assertEqual(get("/geral-arquivo?empresa=acme&task=proj-c%2FC-3&nome=statistics.md")[0], 404)  # outra empresa
        finally:
            srv.shutdown()
            srv.server_close()


class DashboardPageTest(unittest.TestCase):
    """A página é um único <script>: um `const` repetido na mesma função é SyntaxError e deixa o painel em "Aguardando dados"."""

    def _script(self, path):
        import re
        with open(path, encoding="utf-8") as f:
            html = f.read()
        blocks = re.findall(r"<script>(.*?)</script>", html, re.S)
        self.assertTrue(blocks, path)
        return html, blocks[-1]  # o mock tem um <script> de dados antes do script da página

    def test_pagina_e_mock_sem_declaracao_duplicada(self):
        import re
        import shutil
        import subprocess
        import stats_dashboard
        mock_page = os.path.join(os.path.dirname(stats_dashboard.HTML_FILE), "stats_dashboard.mock.html")
        for path in [stats_dashboard.HTML_FILE] + ([mock_page] if os.path.exists(mock_page) else []):
            html, script = self._script(path)
            self.assertIn('<link rel="icon" href="data:,">', html, "sem favicon o navegador registra um 404 a cada abertura")
            node = shutil.which("node")
            if node:  # com Node disponível, a checagem é a do próprio motor JS
                js = os.path.join(tempfile.mkdtemp(prefix="jarvis-painel-"), "painel.js")
                with open(js, "w", encoding="utf-8") as f:
                    f.write(script)
                r = subprocess.run([node, "--check", js], capture_output=True, text=True, encoding="utf-8", errors="replace")
                self.assertEqual(r.returncode, 0, f"{os.path.basename(path)}: {r.stderr}")
            # sem Node: dentro de cada função de nível 1 (indentação 2), nenhum `const/let` repetido no nível 2 (indentação 4)
            for m in re.finditer(r"^  (?:async )?function (\w+)\(.*?\{\n(.*?)^  \}\n", script, re.S | re.M):
                seen = set()
                for d in re.finditer(r"^    (?:const|let) (\w+)\b", m.group(2), re.M):
                    self.assertNotIn(d.group(1), seen, f"{os.path.basename(path)}: `{d.group(1)}` declarado duas vezes em {m.group(1)}()")
                    seen.add(d.group(1))


GRAPH_MODEL_TESTS = r"""
const assert = require("node:assert/strict");
const G = require(process.argv[2]);
const STAGES = G.STAGE_ORDER.map((k) => ({ key: k, name: k[0].toUpperCase() + k.slice(1) }));
const st = (o) => G.STAGE_ORDER.map((k) => ({ key: k, active_s: o[k] || 0, tokens: (o[k] || 0) * 10 }));
const T = (project, task, tokens, active, extra) => Object.assign({ key: `${project}/${task}`, project, task, status: "concluída",
  tokens: { input: 1, output: 2, cache_read: 3, cache_write: 0, total: tokens }, active_s: active, waiting_s: active / 4,
  execucoes: 1, sessions: 1, stages: st({}), runs: [], execute: { rework_commits: 0 } }, extra || {});
const out = {};
const test = (name, fn) => { try { fn(); out[name] = "ok"; } catch (e) { out[name] = String(e && e.stack || e); } };

const tasks = [
  T("a", "A-1", 900, 100), T("a", "A-2", 400, 900), T("a", "A-3", 100, 50, { status: "em andamento" }),
  T("b", "B-1", 800, 10), T("b", "B-2", 50, 5),
  T("c", "C-1", 10, 1),
];

test("agrupamento por projeto e somas", () => {
  const tr = G.projectTree(tasks, { root: "Acme", topN: 0 });
  assert.equal(tr.nodes[0].id, "root");
  assert.equal(tr.nodes[0].sum.tokens.total, 2260);
  const p = tr.nodes.filter((n) => n.kind === "project");
  assert.deepEqual(p.map((n) => n.project), ["a", "b", "c"]);       // ordem pela métrica
  assert.deepEqual(p.map((n) => n.n), [3, 2, 1]);
  assert.equal(p[0].value, 1400);
  assert.equal(p[0].sum.running, 1);
  assert.equal(tr.nodes.filter((n) => n.kind === "task").length, 6);
  assert.equal(tr.hiddenTasks, 0);
  assert.equal(tr.edges.length, 3 + 6);
  assert.ok(tr.nodes.every((n) => n.kind !== "more"));
});

test("top N agrupa o resto em +X tarefas por projeto", () => {
  const tr = G.projectTree(tasks, { topN: 2 });                       // A-1 (900) e B-1 (800)
  const shown = tr.nodes.filter((n) => n.kind === "task").map((n) => n.label).sort();
  assert.deepEqual(shown, ["A-1", "B-1"]);
  const more = Object.fromEntries(tr.nodes.filter((n) => n.kind === "more").map((n) => [n.project, n]));
  assert.equal(more.a.n, 2); assert.equal(more.a.label, "+2 tasks"); assert.equal(more.a.value, 500);
  assert.equal(more.b.label, "+1 task");
  assert.equal(more.c.n, 1);                                          // projeto sem nenhuma no top: só o "+X"
  assert.equal(tr.shownTasks, 2); assert.equal(tr.hiddenTasks, 4);
  assert.ok(tr.edges.some((e) => e.source === "p:c" && e.target === "m:c" && e.kind === "more"));
});

test("expandir um projeto mostra todas as tarefas dele; a selecionada sempre aparece", () => {
  const tr = G.projectTree(tasks, { topN: 2, expanded: ["a"], selected: "c/C-1" });
  const shown = tr.nodes.filter((n) => n.kind === "task").map((n) => n.label).sort();
  assert.deepEqual(shown, ["A-1", "A-2", "A-3", "B-1", "C-1"]);
  assert.ok(!tr.nodes.some((n) => n.id === "m:a" || n.id === "m:c"));
  assert.ok(tr.nodes.some((n) => n.id === "m:b"));
});

test("tamanho pela métrica escolhida, raiz quadrada e mínimo legível", () => {
  const byTok = G.projectTree(tasks, { topN: 0 }), byAct = G.projectTree(tasks, { topN: 0, metric: "active" });
  const r = (tr, l) => tr.nodes.find((n) => n.label === l).r;
  assert.equal(r(byTok, "A-1"), 20);                                  // maior = rMax
  assert.ok(Math.abs(r(byTok, "B-2") - (5 + 15 * Math.sqrt(50 / 900))) < 1e-9);
  assert.equal(r(byAct, "A-2"), 20);                                  // trocou a métrica, trocou o maior
  assert.equal(G.radius(0, 10, 5, 20), 5);
  assert.equal(G.radius(5, 0, 5, 20), 5);
  const e = byTok.edges.find((x) => x.target === "t:a/A-2");
  assert.equal(e.w, 7);                                               // espessura = tempo ativo (A-2 é o maior)
  assert.equal(byTok.nodes.find((n) => n.label === "A-1").waitFrac, 0.2);
  const ex = G.projectTree(tasks, { topN: 1, metric: "execs" });
  assert.equal(ex.shownTasks, 1);
});

test("vizinhos e layout radial sem sobreposição de ângulos", () => {
  const tr = G.projectTree(tasks, { topN: 0 }), lay = G.radialLayout(tr);
  assert.deepEqual(tr.nodes.find((n) => n.id === "p:a").nb.sort(), ["root", "t:a/A-1", "t:a/A-2", "t:a/A-3"].sort());
  const ang = tr.nodes.filter((n) => n.kind === "task").map((n) => lay.pos[n.id].a).sort((x, y) => x - y);
  for (let i = 1; i < ang.length; i++) assert.ok(ang[i] - ang[i - 1] > 0.5);
  assert.ok(lay.R2 > lay.R1);
  for (const n of tr.nodes) assert.ok(lay.pos[n.id], n.id);
});

test("totais por etapa iguais aos do card Tempo por etapa", () => {
  const ts = [T("a", "1", 1, 1, { stages: st({ specify: 100, execute: 300 }) }), T("a", "2", 1, 1, { stages: st({ execute: 100 }) })];
  const tot = Object.fromEntries(G.stageTotals(ts, STAGES).map((s) => [s.key, s]));
  assert.deepEqual([tot.execute.total, tot.execute.n, tot.execute.mean, tot.execute.tokens], [400, 2, 200, 4000]);
  assert.deepEqual([tot.specify.total, tot.specify.n], [100, 1]);
  assert.deepEqual([tot.plan.total, tot.plan.mean], [0, 0]);
  const flow = G.stageFlow(ts, STAGES);
  assert.deepEqual(flow.nodes.map((n) => n.total), G.stageTotals(ts, STAGES).map((s) => s.total));
  assert.equal(flow.nodes.length, 7);
});

test("transições contadas por tarefa, com retrabalho e etapa pulada", () => {
  const P = (...p) => ({ path: p });
  const ts = [
    T("a", "1", 1, 1, { runs: [P("constitution", "specify", "tasks", "execute", "validation", "execute", "validation", "resume")] }),
    // duas execuções com a mesma volta: conta uma vez para a tarefa
    T("a", "2", 1, 1, { runs: [P("specify", "plan", "tasks", "execute", "plan"), P("plan", "execute")] }),
    T("a", "3", 1, 1, { runs: [P("constitution", "specify", "plan")], execute: { rework_commits: 2 } }),
  ];
  const f = G.stageFlow(ts, STAGES);
  const E = Object.fromEntries(f.edges.map((e) => [e.from + ">" + e.to, e]));
  assert.equal(E["specify>tasks"].kind, "skip");
  assert.equal(E["validation>execute"].kind, "back");
  assert.deepEqual(E["validation>execute"].tasks, ["a/1"]);
  assert.equal(E["execute>plan"].kind, "back");
  assert.equal(E["execute>plan"].count, 1);
  assert.equal(E["plan>execute"].kind, "skip");
  assert.equal(E["execute>validation"].count, 1);                    // a mesma transição duas vezes na tarefa 1: uma
  assert.equal(E["specify>plan"].count, 2);
  assert.equal(E["specify>plan"].kind, "forward");
  assert.equal(E["execute>execute"].kind, "loop");                   // commits de retrabalho depois do Verifier
  assert.deepEqual(E["execute>execute"].tasks, ["a/3"]);
  assert.equal(f.reworkTasks, 3);
  assert.equal(f.inferred, 0);
  assert.ok(f.perTask["a/1"].edges.includes("f:validation>execute"));
  assert.ok(f.perTask["a/3"].stages.includes("execute"));
  const max = Math.max(...f.edges.map((e) => e.count));
  assert.ok(f.edges.filter((e) => e.count === max).every((e) => e.w === 8));
  assert.ok(f.nodes.find((n) => n.key === "validation").nb.includes("s:execute"));
});

test("sem sequência registrada: caminho linear inferido das etapas com tempo", () => {
  const ts = [T("a", "1", 1, 1, { stages: st({ constitution: 5, specify: 5, tasks: 5, execute: 5 }), runs: [{ path: null }, {}] })];
  const f = G.stageFlow(ts, STAGES);
  assert.equal(f.inferred, 1);
  assert.deepEqual(f.edges.map((e) => e.from + ">" + e.to), ["constitution>specify", "specify>tasks", "tasks>execute"]);
  assert.ok(f.edges.every((e) => e.kind !== "back"));
  assert.equal(f.perTask["a/1"].inferred, true);
  assert.equal(G.stageFlow([T("a", "2", 1, 1)], STAGES).edges.length, 0);  // nenhuma etapa com tempo: nenhuma aresta
});

test("código lido: arquivos somados entre tarefas, pastas, top N e totais", () => {
  const L = (files, extra) => Object.assign({ available: true, navigation: { calls: 10, tokens: 1000 }, rereads: { calls: 2, tokens: 200 },
    graph: { calls: 3, tokens: 30 }, diff: { calls: 1, tokens: 50 }, top_files: files }, extra || {});
  const F = (file, reads, tokens, agents) => ({ file, reads, tokens, agents });
  const ts = [
    T("a", "A-1", 1, 1, { leitura: L([F("src/cart/Cart.tsx", 3, 900, 2), F("src/cart/util.ts", 1, 100, 1)]) }),
    T("a", "A-2", 1, 1, { leitura: L([F("src/cart/Cart.tsx", 1, 300, 1), F("internal/app/uc/usecase.go", 1, 500, 1)]) }),
    T("b", "B-1", 1, 1, { leitura: L([F("src/cart/Cart.tsx", 1, 50, 1)]) }),   // outro projeto: outro arquivo
    T("b", "B-2", 1, 1),                                                         // sem leitura registrada
    T("b", "B-3", 1, 1, { leitura: { available: false } }),
  ];
  const tr = G.codeTree(ts, { root: "Acme", topN: 0 });
  assert.equal(tr.withData, 3);
  assert.equal(tr.files, 4);
  assert.deepEqual(tr.totals, { navCalls: 30, navTokens: 3000, rereadCalls: 6, rereadTokens: 600, graphCalls: 9, graphTokens: 90, diffTokens: 150 });
  const f = Object.fromEntries(tr.nodes.filter((n) => n.kind === "file").map((n) => [n.id, n]));
  const cart = f["f:a/src/cart/Cart.tsx"];
  assert.deepEqual([cart.reads, cart.tokens, cart.agents, cart.reread, cart.r], [4, 1200, 2, true, 20]);
  assert.deepEqual(cart.tasks, ["a/A-1", "a/A-2"]);
  assert.equal(f["f:a/src/cart/util.ts"].reread, false);
  assert.equal(f["f:b/src/cart/Cart.tsx"].tokens, 50);
  const dirs = tr.nodes.filter((n) => n.kind === "project");
  assert.deepEqual(dirs.map((d) => d.id), ["d:a:src/cart", "d:a:app/uc", "d:b:src/cart"]);  // por tokens; 2 últimos níveis
  assert.equal(dirs[0].value, 1300);
  assert.equal(cart.parent, "d:a:src/cart");
  const lay = G.radialLayout(tr);
  for (const n of tr.nodes) assert.ok(lay.pos[n.id], n.id);
  const top = G.codeTree(ts, { topN: 2 });
  assert.equal(top.shownFiles, 2); assert.equal(top.hiddenFiles, 2);
  assert.deepEqual(top.nodes.filter((n) => n.kind === "file").map((n) => n.label).sort(), ["Cart.tsx", "usecase.go"]);
  assert.equal(G.codeTree([T("a", "1", 1, 1)], {}).withData, 0);
});

process.stdout.write(JSON.stringify(out));
"""


class ProfileTest(unittest.TestCase):
    """Perfil da execução: `full` (fluxo inteiro) ou `quick` (fluxo compacto: Specify → Tasks → Execute → Validation).
    No quick, Constitution, Plan, Verifier e Resume não se aplicam (status `na`): nunca pendentes, fora do progresso e da
    previsão; a execução termina quando a Validation termina. Execuções sem o evento (as antigas) são `full`."""

    NA = ("constitution", "plan", "resume")

    def setUp(self):
        self.e = Env()
        self.dash = mock.patch.object(stats, "ensure_dashboard", lambda store, wait=0.0: "http://127.0.0.1:8765/")
        self.dash.start()

    def tearDown(self):
        self.dash.stop()
        self.e.close()

    def start(self, offset, *argv):
        self.e.at(offset)
        out = io.StringIO()
        with redirect_stdout(out):
            stats.main(["start", *argv, "--root", self.e.repo])
        return out.getvalue()

    def quick_flow(self, stop_at=None):
        """Fluxo compacto completo: Specify → Tasks → Execute → Validation, aberto por `start --profile quick`."""
        e, tr = self.e, self.e.transcript
        self.start(0, "--profile", "quick")
        e.hook(5, "UserPromptSubmit", prompt="/jarvis-dev NN-1234 quick")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        tr.reply(50, out=300)
        if stop_at == "bind":
            return
        e.bash(100, S + "validate_spec.py NN-1234")
        e.bash(200, S + "validate_spec.py NN-1234 --checkpoint")
        e.hook(210, "Stop")
        e.hook(300, "UserPromptSubmit", prompt="tasks")
        plan_dir = os.path.join(e.base, "meu-servico", "Plan", "NN-1234")
        os.makedirs(plan_dir, exist_ok=True)
        with open(os.path.join(plan_dir, "tasks.md"), "w", encoding="utf-8") as f:
            f.write("# Tasks\n\n### T1: a\n\n### T2: b\n")
        e.bash(400, S + "validate_tasks.py NN-1234 --checkpoint")
        e.hook(410, "Stop")
        e.hook(500, "UserPromptSubmit", prompt="executa")
        e.bash(600, "git add -A && git commit -m 'feat: t1'")
        if stop_at == "t1":
            return
        e.bash(700, "git commit -m 'feat: t2'")
        e.bash(750, S + "validate_state.py NN-1234")  # gate do Verifier: no quick não abre etapa nenhuma
        e.hook(760, "Stop")
        e.hook(800, "UserPromptSubmit", prompt="validation")
        e.hook(810, "SubagentStart", agent_id="ab1", agent_type="jarvis:tools:business-validator")
        e.bash(900, S + "validate_validation.py NN-1234")

    def test_docs_run_tasks_generation_and_own_verification(self):
        """Perfil docs (jarvis-docs): Escopo → Tasks → Geração → Verificação → Aprovação → Publicação. Specify e Plan não
        existem no fluxo (ocultos, não N/A); as tasks são os documentos (ID do pacote), com o estado nas caixas; a
        Verificação é etapa própria (não é fundida na Geração); o progresso da Geração conta documentos carimbados."""
        e = self.e
        self.start(0, "--profile", "docs")
        e.hook(5, "UserPromptSubmit", prompt="/jarvis-docs as-is")
        e.transcript.reply(50, out=300)
        for off, argv in ((60, ["bind", "docs-as-is"]), (70, ["mark", "scope"]), (300, ["mark", "tasks"])):
            e.at(off)
            with redirect_stdout(io.StringIO()):
                stats.main([*argv, "--root", e.repo])
        plan_dir = os.path.join(e.base, "meu-servico", "Plan", "docs-as-is")
        os.makedirs(plan_dir, exist_ok=True)
        with open(os.path.join(plan_dir, "tasks_v1.md"), "w", encoding="utf-8") as f:
            f.write("# Tasks\n\n## Execution Plan\n\n### Phase 1: Discovery\n\nD2\n\n### Phase 2: Independent packages\n\n"
                    "D1 · D7\n\n## Tasks\n\n"
                    "### D2: Codebase\n\nDone when:\n- [x] opened\n- [x] stamped\n\n"
                    "### D1: Architecture\n\nDone when:\n- [x] opened\n- [ ] stamped\n\n"
                    "### D7: Data\n\nDone when:\n- [ ] opened\n- [ ] stamped\n")
        for off, argv in ((400, ["mark", "generation"]), (700, ["mark", "verification"])):
            e.at(off)
            with redirect_stdout(io.StringIO()):
                stats.main([*argv, "--root", e.repo])
        e.hook(710, "SubagentStart", agent_id="dv1", agent_type="docs-verifier")
        e.transcript.reply(750, out=100)
        s = stats.read_json(os.path.join(e.base, "meu-servico", "Resume", "docs-as-is", "statistics_v1.json"))
        self.assertEqual(s["profile"], "docs")
        rows = {r["key"]: r for r in s["stages"]}
        self.assertTrue(rows["specify"]["hidden"] and rows["plan"]["hidden"])
        self.assertNotIn("hidden", rows["tasks"])
        self.assertEqual(rows["tasks"]["status"], "done")
        self.assertEqual((rows["execute"]["name"], rows["execute"]["status"]), ("Generation", "done"))
        self.assertEqual((rows["verifier"]["name"], rows["verifier"]["status"]), ("Verification", "running"))
        self.assertNotIn("verifier", rows["execute"])  # não fundida na Geração
        self.assertEqual(s["current_stage"], "verifier")
        tasks = s["execute"]["tasks"]
        self.assertEqual([(t["id"], t["status"], t["phase"]) for t in tasks],
                         [("D2", "done", "Phase 1 - Discovery"), ("D1", "running", "Phase 2 - Independent packages"),
                          ("D7", "pending", "Phase 2 - Independent packages")])
        self.assertEqual((s["execute"]["tasks_total"], s["execute"]["done"]), (3, 1))
        agg = stats.read_json(os.path.join(e.base, "meu-servico", "Resume", "docs-as-is", "statistics.json"))
        arows = {r["key"]: r for r in agg["stages"]}
        self.assertTrue(arows["specify"].get("hidden") and "verifier" in arows)
        self.assertEqual(arows["constitution"]["name"], "Scope")
        self.assertEqual((agg["execute"]["tasks_total"], agg["execute"]["done"]), (3, 1))
        with open(os.path.join(e.base, "meu-servico", "Resume", "docs-as-is", "statistics_v1.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("## Geração", md)
        self.assertIn("Documentos: 1/3 gerados", md)
        self.assertNotIn("| Specify |", md)

    def test_docs_task_without_the_profile_flag_is_still_docs(self):
        """Execução do jarvis-docs aberta sem `--profile docs` (o hook abriu antes, ou `start` sem a opção): a tarefa
        docs-<modo> só existe no jarvis-docs - o perfil é docs, sem Specify/Plan e sem os arquivos do jarvis-dev."""
        e = self.e
        self.start(0)
        e.hook(5, "UserPromptSubmit", prompt="/jarvis-docs as-is D12")
        e.transcript.reply(50, out=300)
        for off, argv in ((60, ["bind", "docs-as-is"]), (70, ["mark", "scope"])):
            e.at(off)
            with redirect_stdout(io.StringIO()):
                stats.main([*argv, "--root", e.repo])
        s = stats.read_json(os.path.join(e.base, "meu-servico", "Resume", "docs-as-is", "statistics_v1.json"))
        self.assertEqual(s["profile"], "docs")
        rows = {r["key"]: r for r in s["stages"]}
        self.assertTrue(rows["specify"].get("hidden"))
        self.assertEqual(rows["constitution"]["name"], "Scope")
        agg = stats.read_json(os.path.join(e.base, "meu-servico", "Resume", "docs-as-is", "statistics.json"))
        self.assertEqual(agg["profile"], "docs")

    def test_quick_run_until_the_validation_ends(self):
        self.quick_flow()
        s = self.e.stats()
        self.assertEqual(s["profile"], "quick")
        status = {r["key"]: r["status"] for r in s["stages"]}
        self.assertEqual(status, {"constitution": "na", "specify": "done", "plan": "na", "tasks": "done",
                                  "execute": "done", "validation": "done", "resume": "na"})
        for r in s["stages"]:
            if r["key"] in self.NA:
                self.assertEqual((r["status_label"], r["start"], r["segments"], r["active_s"]), ("N/A", None, 0, 0), r["key"])
        ex_row = next(r for r in s["stages"] if r["key"] == "execute")
        self.assertEqual(ex_row["verifier"]["status"], "na")  # validate_state.py não abriu o Verifier
        self.assertEqual(ex_row["verifier"]["segments"], 0)
        # termina no fim da Validation, como o Resume termina o fluxo completo
        self.assertEqual(s["status"], "completed")
        self.assertEqual(s["totals"]["ended_reason"], "completed")
        self.assertEqual(s["progress"]["pct"], 100)
        self.assertEqual((s["live"]["state"], s["live"]["stage"]), ("done", "validation"))
        self.assertEqual(s["sessions"][0]["path"], ["specify", "tasks", "execute", "validation"])
        self.assertEqual(s["sessions"][0]["profile"], "quick")
        self.assertEqual(s["sessions"][0]["stages_done"], ["specify", "tasks", "execute", "validation"])
        self.assertEqual(s["execute"]["done"], 2)
        # tokens de antes da primeira etapa caem no Specify (primeira etapa aplicável), não no Constitution
        self.assertEqual(sum(r["tokens"]["total"] for r in s["stages"]), s["totals"]["tokens"]["total"])
        with open(os.path.join(self.e.task_dir, "statistics.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("· **Perfil:** Compacto ·", md)
        self.assertIn("| Constitution | N/A |", md)
        self.assertIn("| Resume | N/A |", md)
        hist = stats.read_json(self.e.store.history)
        self.assertEqual([(h["task"], h["profile"]) for h in hist], [("NN-1234", "quick")])
        self.assertNotIn("resume", hist[0]["stages"])
        ev = [x for x in stats.read_jsonl(self.e.store.session_events(SID)) if x["t"] == "execucao"]
        self.assertEqual(ev[0]["profile"], "quick")  # gravado como evento

    def test_quick_run_first_stage_progress_and_forecast(self):
        self.quick_flow(stop_at="bind")
        s = self.e.stats()
        status = {r["key"]: r["status"] for r in s["stages"]}
        self.assertEqual(status["specify"], "running")  # a primeira etapa provisória é o Specify, não o Constitution
        self.assertTrue(next(r for r in s["stages"] if r["key"] == "specify")["provisional"])
        self.assertEqual([status[k] for k in self.NA], ["na"] * 3)
        self.e.bash(100, S + "validate_spec.py NN-1234 --checkpoint")
        s = self.e.stats()
        self.assertEqual(s["status"], "in progress")
        self.assertIsNone(s["current_stage"])
        self.assertLess(s["progress"]["pct"], 100)
        self.assertEqual(sorted(s["progress"]["stages"]), ["execute", "specify", "tasks", "validation"])  # nenhuma N/A
        fc = s["forecast"]
        self.assertEqual(sorted(fc["per_step"]), ["execute", "tasks", "validation"])  # Specify concluído; nada N/A
        self.assertEqual(fc["scope_used"], "Medium")
        self.assertIn("initial estimate", fc["basis"])
        # estimativas iniciais do quick: a linha Small (Tasks 3 min, Validation 5 min), com o resto zerado
        self.assertAlmostEqual(fc["per_step"]["tasks"], 3 * 60, delta=1)
        self.assertAlmostEqual(fc["per_step"]["validation"], 5 * 60, delta=1)
        self.assertEqual(stats.QUICK_MINUTES["constitution"], 0)
        self.assertEqual(stats.QUICK_MINUTES["resume"], 0)

    def test_profile_command_after_the_start(self):
        e = self.e
        e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis:jarvis-dev", "args": "NN-1234"})
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        self.assertEqual(e.stats()["profile"], "full")  # sem o evento: full
        with redirect_stdout(io.StringIO()):
            e.at(20)
            self.assertEqual(stats.main(["profile", "quick", "--root", e.repo]), 0)
        s = e.stats()
        self.assertEqual(s["profile"], "quick")
        self.assertEqual({r["key"]: r["status"] for r in s["stages"]}["constitution"], "na")
        with redirect_stdout(io.StringIO()):
            e.at(30)
            self.assertEqual(stats.main(["perfil", "Completo", "--root", e.repo]), 0)  # alias em português
        self.assertEqual(e.stats()["profile"], "full")
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(stats.main(["profile", "turbo", "--root", e.repo]), 2)
            self.assertEqual(stats.main(["start", "--profile", "turbo", "--root", e.repo]), 2)

    def test_start_with_profile_after_the_hook_opened_the_execution(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="/jarvis-dev NN-1234 quick")  # o hook abre a execução primeiro
        out = self.start(2, "--perfil", "compacto")
        self.assertIn("already opened", out)
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        s = e.stats()
        self.assertEqual(s["profile"], "quick")
        ev = stats.read_jsonl(e.store.session_events(SID))
        self.assertEqual([x["profile"] for x in ev if x["t"] == "profile"], ["quick"])
        self.assertNotIn("profile", next(x for x in ev if x["t"] == "execucao"))

    def test_mark_end_finishes_a_quick_run(self):
        """Harness sem hooks: só as marcações manuais."""
        e = self.e
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": ""}):
            os.environ.pop("CLAUDE_CODE_SESSION_ID")
            with redirect_stdout(io.StringIO()):
                self.start(0, "--profile", "quick")
                e.at(100)
                stats.main(["mark", "specify", "--task", "NN-1234", "--root", e.repo])
                e.at(400)
                stats.main(["mark", "tasks", "--root", e.repo])
                e.at(700)
                stats.main(["mark", "execute", "--root", e.repo])
                e.at(900)
                stats.main(["mark", "end", "--root", e.repo])
        s = e.stats()
        status = {r["key"]: r["status"] for r in s["stages"]}
        self.assertEqual(status, {"constitution": "na", "specify": "done", "plan": "na", "tasks": "done",
                                  "execute": "done", "validation": "done", "resume": "na"})
        self.assertEqual((s["profile"], s["status"], s["progress"]["pct"]), ("quick", "completed", 100))

    def test_old_runs_and_old_statistics_are_full(self):
        case = FlowTest("test_full_flow")
        case.setUp()
        try:
            case.run_flow()  # fluxo completo aberto pelo hook, sem evento de perfil
            s = case.e.stats()
            self.assertEqual(s["profile"], "full")
            self.assertEqual([r["profile"] for r in s["sessions"]], ["full"])
            self.assertEqual({r["key"]: r["status"] for r in s["stages"]}["plan"], "skipped")  # "pulada" continua existindo
            with open(os.path.join(case.e.task_dir, "statistics.md"), encoding="utf-8") as f:
                self.assertIn("· **Perfil:** Completo ·", f.read())
            hist = stats.read_json(case.e.store.history)
            self.assertEqual(hist[0]["profile"], "full")
        finally:
            case.tearDown()
        # statistics.json gravado antes do campo existir
        fixture = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "single_flow_before_multi_system.json")
        with open(fixture, encoding="utf-8") as f:
            old = json.load(f)["statistics.json"]
        old.pop("profile", None)
        for r in old["sessions"]:
            r.pop("profile", None)
        self.assertEqual(stats.profile_of(old), "full")
        row = stats._summary_task(old, "x")
        self.assertEqual((row["profile"], row["runs"][0]["profile"]), ("full", "full"))
        self.assertNotIn("Perfil", stats.render_md(old, "pt-BR"))  # documento antigo: inalterado
        self.assertEqual(stats.progress(old, [], old["project"])["pct"], 100)
        self.assertEqual(stats._estimator({"scope": "Medium"}, [{"profile": "quick", "scope": "Medium", "stages": {"specify": 1}},
                                                               {"scope": "Medium", "stages": {"specify": 9}}], "p")[1],
                         [{"scope": "Medium", "stages": {"specify": 9}}])  # histórico: só as execuções do mesmo perfil

    def test_aggregate_takes_the_profile_of_the_latest_session(self):
        e = self.e
        self.quick_flow(stop_at="bind")
        e.bash(100, S + "validate_spec.py NN-1234 --checkpoint")
        e.hook(110, "Stop")
        self.assertEqual(e.stats()["profile"], "quick")
        e.hook(1000, "UserPromptSubmit", prompt="/jarvis-dev NN-1234 tasks")  # execução 2, sem perfil: full
        e.bash(1010, S + "validate_tasks.py NN-1234")
        s = e.stats()
        self.assertEqual(s["profile"], "full")
        self.assertEqual([(r["execucao"], r["profile"]) for r in s["sessions"]], [(1, "quick"), (2, "full")])
        status = {r["key"]: r["status"] for r in s["stages"]}
        # a execução 2 (full) não rodou o Constitution e já passou do Specify herdado: "pulada" vence o N/A da execução 1
        self.assertEqual((status["constitution"], status["specify"], status["tasks"]), ("skipped", "done", "running"))
        v1 = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-1234", 1))
        self.assertEqual(v1["profile"], "quick")

    def test_timeline_skips_the_stages_the_profile_does_not_run(self):
        tl = stats.Timeline("Large", "quick")
        self.assertEqual((tl.first, tl.final), ("specify", "validation"))
        self.assertEqual(tl._next_after("specify"), "tasks")  # Plan não entra nem no escopo Large
        self.assertEqual(tl._next_after("execute"), "validation")
        self.assertIsNone(tl._next_after("validation"))
        tl.signal("constitution", 1.0, explicit=True)
        tl.end("constitution", 2.0, explicit=True)
        self.assertEqual((tl.segs, tl.done), ([], set()))
        tl.activity(3.0)
        self.assertEqual(tl.current(), "specify")
        full = stats.Timeline("Large")
        self.assertEqual((full.first, full.final, full._next_after("specify")), ("constitution", "resume", "plan"))
        self.assertEqual(stats.normalize_profile("Compacto"), "quick")
        self.assertIsNone(stats.normalize_profile("x"))

    def test_dashboard_pages_carry_the_profile(self):
        import stats_dashboard
        for path in (stats_dashboard.HTML_FILE, os.path.join(os.path.dirname(stats_dashboard.HTML_FILE), "stats_dashboard.mock.html")):
            with open(path, encoding="utf-8") as f:
                page = f.read()
            for needle in ('na: TK("N/A")', 'data-gf="perfil"', '"Profile": "Perfil"', '"Compact": "Compacto"', ".pill.na"):
                self.assertIn(needle, page, os.path.basename(path))


class GraphModelTest(unittest.TestCase):
    """Card Grafos do resumo geral: a transformação dados -> nós/arestas (JarvisGraph) é JS puro dentro da página;
    estes testes a extraem e rodam no Node (sem Node, o teste é pulado)."""

    def test_modelo_dos_grafos(self):
        import re
        import shutil
        import subprocess
        import stats_dashboard
        node = shutil.which("node")
        if not node:
            self.skipTest("Node não instalado")
        with open(stats_dashboard.HTML_FILE, encoding="utf-8") as f:
            m = re.search(r'<script id="jarvis-graph-model">(.*?)</script>', f.read(), re.S)
        self.assertTrue(m, "bloco do modelo dos grafos não encontrado na página")
        tmp = tempfile.mkdtemp(prefix="jarvis-grafos-")
        try:
            model, spec = os.path.join(tmp, "model.js"), os.path.join(tmp, "spec.js")
            with open(model, "w", encoding="utf-8") as f:
                f.write(m.group(1))
            with open(spec, "w", encoding="utf-8") as f:
                f.write(GRAPH_MODEL_TESTS)
            r = subprocess.run([node, spec, model], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            results = json.loads(r.stdout)
            self.assertEqual(len(results), 9)
            for name, res in results.items():
                with self.subTest(name):
                    self.assertEqual(res, "ok", res)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TaskListTest(unittest.TestCase):
    """No Execute por lotes o worker não edita o tasks.md (as caixas só são marcadas no fim do lote): a tarefa aparece
    Finalizada assim que o commit dela passa, pelo par check_commit --task T[N] + git commit com sucesso."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        plan = os.path.join(self.tmp, "Plan", "NN-1234")
        os.makedirs(plan)
        with open(os.path.join(plan, "tasks.md"), "w", encoding="utf-8") as f:
            f.write("# Tasks\n\n"
                    + "".join(f"### T{n}: tarefa {n}\n\n**Done when**:\n- [ ] critério\n\n" for n in (1, 2, 3, 4)))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def check(ts, task, ok=True):
        return {"t": "gate", "script": "check_commit", "task": task, "ok": ok, "ts": ts}

    @staticmethod
    def commit(ts, ok=True):
        return {"t": "commit", "ok": ok, "ts": ts}

    def test_commit_do_worker_finaliza_a_tarefa_sem_caixas_marcadas(self):
        signals = [
            {"t": "gate", "script": "run_gate", "level": "quick", "task": "T1", "ts": 1},
            self.check(2, "T1"), self.commit(2),  # check_commit && git commit no mesmo comando
            {"t": "gate", "script": "run_gate", "level": "quick", "task": "T2", "ts": 3},
            self.check(4, "T2"), self.commit(4, ok=False),  # commit falhou: T2 não está pronta
            {"t": "gate", "script": "run_gate", "level": "quick", "task": "T3", "ts": 5},
            self.check(6, "T3", ok=False), self.commit(6, ok=False),  # mensagem reprovada, commit nem rodou
            self.commit(7),  # commit sem check_commit --task: não atribui tarefa
        ]
        self.assertEqual(stats.committed_tasks(signals), {"T1"})
        gate_tasks = [e["task"] for e in signals if e.get("t") == "gate" and e.get("task")]
        tasks = stats.task_list(self.tmp, "NN-1234", gate_tasks, stats.committed_tasks(signals), "running")
        self.assertEqual([t["status_label"] for t in tasks], ["Completed", "Queued", "Running", "Queued"])

    def test_nova_tentativa_do_commit_vale_o_check_commit_anterior(self):
        signals = [self.check(1, "T1"), self.commit(1, ok=False), self.commit(2),
                   self.check(3, "t2"), {"t": "commit", "ok": True, "pending": True, "ts": 4}]
        self.assertEqual(stats.committed_tasks(signals), {"T1"})  # commit em segundo plano sem resultado não conta


class ExecutionTest(unittest.TestCase):
    """Cada invocação da skill é uma EXECUÇÃO: estatísticas próprias (v1, v2...) e o mesmo N no _vN dos documentos."""

    def setUp(self):
        self.e = Env()
        self.dash = mock.patch.object(stats, "ensure_dashboard", lambda store, wait=0.0: "http://127.0.0.1:8765/")
        self.dash.start()
        import jarvis_paths
        self.jp = jarvis_paths
        self.plan = os.path.join(self.e.base, "meu-servico", "Plan", "NN-1234")

    def tearDown(self):
        self.dash.stop()
        self.e.close()

    def inicio(self, offset):
        self.e.at(offset)
        out = io.StringIO()
        with redirect_stdout(out):
            stats.main(["start", "--root", self.e.repo])
        return out.getvalue()

    def state(self):
        return stats.read_json(self.e.store.session_state(SID))

    def test_duas_execucoes_na_mesma_sessao_e_documentos_versionados(self):
        e, tr = self.e, self.e.transcript
        # execução 1: Constitution -> Specify
        e.hook(0, "UserPromptSubmit", prompt="/jarvis-dev NN-1234 constitution")  # hook ainda não ativo na 1ª invocação: sem efeito real
        out = self.inicio(5)
        self.assertIn(f"?sid={SID}", out.splitlines()[0])
        ex1 = self.state()["ex"]
        self.assertEqual(ex1, f"{SID}#1")
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        os.makedirs(self.plan, exist_ok=True)
        tr.reply(50, out=300)
        e.bash(100, S + "validate_constitution.py")
        spec1 = self.jp.from_args(mock.Mock(root=e.repo, project="meu-servico", base=e.base, group=None, company=None), "t").doc("NN-1234", "spec", write=True)
        self.assertTrue(spec1.endswith("spec_v1.md"))
        with open(spec1, "w", encoding="utf-8") as f:
            f.write("# Spec v1\n")
        e.bash(200, S + "validate_spec.py NN-1234 --checkpoint")
        e.hook(210, "Stop")
        # execução 2 na MESMA sessão: o hook do /jarvis-dev abre; o `inicio` logo depois reaproveita
        e.hook(1000, "UserPromptSubmit", prompt="/jarvis-dev NN-1234 tasks")
        out = self.inicio(1005)
        self.assertIn("already opened", out)
        ex2 = self.state()["ex"]
        self.assertEqual(ex2, f"{SID}#2")
        self.assertIsNone(self.state()["task"])  # nada da execução 2 vaza para a feature da execução 1
        e.bash(1010, S + "validate_tasks.py NN-1234")
        st = self.state()
        self.assertEqual((st["task"], st["n"]), ("NN-1234", 2))
        reg = self.jp.read_executions(self.plan)["execucoes"]
        self.assertEqual([(r["n"], r["ex"]) for r in reg], [(1, ex1), (2, ex2)])
        paths = self.jp.from_args(mock.Mock(root=e.repo, project="meu-servico", base=e.base, group=None, company=None), "t")
        spec2 = paths.doc("NN-1234", "spec", write=True)  # cópia na escrita: v2 nasce de v1, v1 intacto
        self.assertTrue(spec2.endswith("spec_v2.md"))
        with open(spec2, encoding="utf-8") as f:
            self.assertEqual(f.read(), "# Spec v1\n")
        self.assertEqual(paths.doc("NN-1234", "spec"), spec2)  # leitura: a última versão
        e.bash(1300, S + "validate_tasks.py NN-1234 --checkpoint")
        # um fluxo por execução, com os números e o .md de cada uma
        v1 = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-1234", 1))
        v2 = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-1234", 2))
        self.assertEqual((v1["key"], v2["key"]), ("meu-servico/NN-1234#v1", "meu-servico/NN-1234#v2"))
        self.assertEqual((v1["execucao"], v2["execucao"]), (1, 2))
        g1 = {g["script"] for g in v1["gates"]}
        g2 = {g["script"] for g in v2["gates"]}
        self.assertIn("validate_constitution", g1)
        self.assertNotIn("validate_tasks", g1)
        self.assertEqual(g2, {"validate_tasks"})
        rows2 = {r["key"]: r for r in v2["stages"]}
        self.assertTrue(rows2["constitution"]["inherited"])  # a execução 2 parte do que a 1 concluiu
        for n in (1, 2):
            self.assertTrue(os.path.isfile(os.path.join(e.task_dir, f"statistics_v{n}.md")))
        with open(os.path.join(e.task_dir, "statistics_v2.md"), encoding="utf-8") as f:
            self.assertIn("execução v2", f.read())
        agg = e.stats()
        self.assertEqual(agg["execucoes_count"], 2)
        self.assertEqual(sorted(r["execucao"] for r in agg["sessions"]), [1, 2])
        names = [a["name"] for a in agg["artifacts"]]
        self.assertIn("Spec v1", names)
        self.assertIn("Spec v2", names)
        self.assertIn("Statistics v2", names)

    def _execucao_1_ate_validation(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="/jarvis-dev NN-1234")
        self.inicio(5)
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        os.makedirs(self.plan, exist_ok=True)
        with open(os.path.join(self.plan, "tasks.md"), "w", encoding="utf-8") as f:
            f.write("# Tasks\n\n### T1: a\n")
        e.bash(100, S + "validate_constitution.py")
        e.bash(200, S + "validate_spec.py NN-1234 --checkpoint")
        e.bash(300, S + "validate_tasks.py NN-1234 --checkpoint")
        e.bash(400, "git commit -m 'feat: a'")
        e.bash(500, S + "validate_state.py NN-1234")
        e.bash(600, S + "validate_validation.py NN-1234")
        e.hook(610, "Stop")

    def test_execucao_que_refaz_o_specify_nao_herda_specify_nem_seguintes(self):
        """A execução 2 não herda a Validation da 1 quando refaz o Specify (senão ficaria "Validation em execução"
        com o trabalho no Specify)."""
        e = self.e
        self._execucao_1_ate_validation()
        e.hook(1000, "UserPromptSubmit", prompt="/jarvis-dev NN-1234 refaz a spec")
        self.inicio(1005)
        e.bash(1010, S + "validate_constitution.py")  # toda execução revalida o Constitution: continua herdado
        e.bash(1100, S + "validate_spec.py NN-1234")
        e.bash(1200, S + "validate_spec.py NN-1234 --checkpoint")
        v2 = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-1234", 2))
        rows = {r["key"]: r for r in v2["stages"]}
        self.assertEqual(rows["specify"]["status"], "done")
        self.assertFalse(rows["specify"]["inherited"])
        self.assertIsNotNone(rows["specify"]["start"])
        self.assertNotEqual(rows["validation"]["status"], "done")  # a Validation da execução 1 não vale mais aqui
        self.assertFalse(rows["validation"]["inherited"])

    def test_retomada_continua_herdando(self):
        e = self.e
        self._execucao_1_ate_validation()
        e.hook(1000, "UserPromptSubmit", prompt="/jarvis-dev retomar NN-1234")
        self.inicio(1005)
        e.bash(1010, S + "validate_constitution.py --resuming")
        e.bash(1020, S + "validate_tasks.py NN-1234 --commits")
        e.bash(1100, S + "validate_resume.py NN-1234")
        v2 = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-1234", 2))
        rows = {r["key"]: r for r in v2["stages"]}
        for k in ("specify", "tasks", "execute", "validation"):
            self.assertTrue(rows[k]["inherited"], k)
        self.assertEqual(rows["resume"]["status"], "done")

    def test_constitution_da_nova_execucao_nao_cai_na_feature_anterior(self):
        e = self.e
        self.inicio(0)
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.bash(100, S + "validate_spec.py NN-1234 --checkpoint")
        e.hook(110, "Stop")
        # outra invocação, outra feature: o Constitution acontece ANTES do ID_Task existir
        e.hook(500, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis-dev", "args": "NN-9"})
        e.bash(520, S + "validate_constitution.py --plan")
        e.bash(600, S + "jarvis_paths.py --task NN-9 --mkdir")
        old = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-1234", 1))
        new = stats.read_json(e.store.exec_stats(SID, "meu-servico", "NN-9", 1))
        self.assertNotIn("validate_constitution", {g["script"] for g in old["gates"]})
        self.assertIn("validate_constitution", {g["script"] for g in new["gates"]})
        self.assertEqual(old["superseded_by"], "new run")


class RobustnessTest(unittest.TestCase):
    def test_hook_never_fails(self):
        cases = ["", "não é json", json.dumps({"hook_event_name": "Stop"}), json.dumps({"session_id": "x"}),
                 json.dumps({"hook_event_name": "PostToolUse", "session_id": "x", "cwd": "/nao/existe",
                             "tool_name": "Bash", "tool_input": None})]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": tmp, "JARVIS_STATS_DIR": os.path.join(tmp, ".stats"), "JARVIS_STATS_DASHBOARD": "0",
                                                                              "JARVIS_CONFIG": os.path.join(tmp, "nao-existe.json")}):
            for raw in cases:
                out = io.StringIO()
                with mock.patch("sys.stdin", io.StringIO(raw)), redirect_stdout(out):
                    self.assertEqual(stats.cmd_hook(None), 0)
                self.assertEqual(out.getvalue(), "")

    def test_hook_noop_without_base(self):
        """Sem JARVIS_ARTIFACTS_DIR e sem artifacts.dir no arquivo de configuração: o hook não grava nada em lugar nenhum."""
        env = {k: v for k, v in os.environ.items() if k not in ("JARVIS_ARTIFACTS_DIR", "JARVIS_CONFIG")}
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "vazio.json")
            with open(cfg, "w", encoding="utf-8") as f:
                f.write("{}")
            env["JARVIS_CONFIG"] = cfg
            with mock.patch.dict(os.environ, env, clear=True), mock.patch("sys.stdin", io.StringIO('{"hook_event_name":"Stop","session_id":"x"}')):
                self.assertEqual(stats.cmd_hook(None), 0)
            self.assertEqual(os.listdir(tmp), ["vazio.json"])

    def test_disabled(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": tmp, "JARVIS_STATS_DIR": os.path.join(tmp, ".stats"), "JARVIS_STATS": "0"}):
            with mock.patch("sys.stdin", io.StringIO(json.dumps({"hook_event_name": "Stop", "session_id": "x", "cwd": tmp}))):
                stats.cmd_hook(None)
            self.assertFalse(os.path.exists(os.path.join(tmp, ".stats")))

    def test_partial_transcript_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = stats.Store(tmp)
            path = os.path.join(tmp, "t.jsonl")
            line = json.dumps({"type": "assistant", "timestamp": z(T0), "message": {"id": "m1", "usage": {"input_tokens": 1, "output_tokens": 2}}})
            with open(path, "w", encoding="utf-8") as f:
                f.write(line + "\n" + line[:20])  # última linha ainda sendo escrita
            c = stats.scan_transcript(store, path)
            self.assertEqual(list(c["recs"]), ["m1"])
            with open(path, "a", encoding="utf-8") as f:
                f.write(line[20:].replace("m1", "m2", 0) + "\n")
            c = stats.scan_transcript(store, path)
            self.assertEqual(len(c["recs"]), 1)  # a mesma mensagem, completada, não duplica


class PromptInicialTest(unittest.TestCase):
    """Prompt inicial = o que o usuário digitou ao chamar a skill (segredos mascarados); Prompt Final = resumo da skill."""

    def setUp(self):
        self.e = Env()
        self.dash = mock.patch.object(stats, "ensure_dashboard", lambda store, wait=0.0: "http://127.0.0.1:8765/")
        self.dash.start()

    def tearDown(self):
        self.dash.stop()
        self.e.close()

    def user(self, offset, content, **extra):
        self.e.transcript._w({"type": "user", "timestamp": z(T0 + offset), "message": {"role": "user", "content": content}, **extra})

    def exec_snap(self):
        return stats.read_json(self.e.store.exec_stats(SID, "meu-servico", "NN-1234", 1))

    def test_mascara_segredos(self):
        # Segredos falsos montados em partes: o arquivo não pode conter texto com o formato de um token real.
        atlassian = "ATATT" + "3xFfGF0" + "abcdefghijklmnopqrstuvwxyz"
        anthropic = "sk-" + "ant-api03" + "-abcdefghijklmnopqrst"
        txt = (f"usa o token {atlassian} e Authorization: Bearer abcdefghijklmnop123456; "
               f"senha=Sup3rS3creta, api_key: 'xyz-123', https://user:pass@host/repo e {anthropic}; "
               "o card é NN-1234 e o token de acesso fica no vault")
        out = stats.redact_secrets(txt)
        for secret in ("ATATT" + "3xFfGF0", "abcdefghijklmnop123456", "Sup3rS3creta", "xyz-123", "user:pass", "sk-" + "ant-api03"):
            self.assertNotIn(secret, out)
        self.assertIn("NN-1234", out)
        self.assertIn("o token de acesso fica no vault", out)  # texto comum não é mascarado

    def test_comando_de_barra_vira_texto_legivel(self):
        raw = "<command-message>jarvis-dev</command-message>\n<command-name>/jarvis-dev</command-name>\n<command-args>NN-1234 senha=abc123</command-args>"
        self.assertEqual(stats.clean_user_prompt(raw), "/jarvis-dev NN-1234 senha=[hidden]")
        self.assertTrue(stats.clean_user_prompt("x" * (stats.USER_PROMPT_MAX + 50)).endswith("[…]"))

    def test_ultima_mensagem_digitada_ignora_mensagens_internas(self):
        self.user(0, [{"type": "text", "text": "<ide_opened_file>arquivo aberto</ide_opened_file>"},
                      {"type": "text", "text": "implementa o card NN-1234 com cache"}])
        self.user(1, "Base directory for this skill: ...", isMeta=True)  # conteúdo da skill
        self.user(2, [{"type": "tool_result", "tool_use_id": "tu_1", "content": "ok"}])
        self.user(3, "<task-notification><task-id>b1</task-id></task-notification>")
        self.user(4, "<system-reminder>lembrete</system-reminder>")
        last = lambda: stats.clean_user_prompt(stats.last_user_prompt(self.e.tp, before=T0 + 10))  # noqa: E731
        self.assertEqual(last(), "implementa o card NN-1234 com cache")
        self.user(20, "mensagem depois da abertura")  # depois da abertura da execução: não conta
        self.assertEqual(last(), "implementa o card NN-1234 com cache")

    def test_skill_aberta_pela_ferramenta_grava_o_prompt_do_transcript(self):
        e = self.e
        self.user(0, [{"type": "text", "text": "implementa o NN-1234; token=" + "ghp" + "_abcdefghijklmnopqrstuvwxyz123456"},
                      {"type": "image", "source": {"type": "base64", "data": "..."}}])
        e.hook(5, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis-dev", "args": "NN-1234"})
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        e.at(20)
        with redirect_stdout(io.StringIO()):
            stats.main(["prompt", "--root", e.repo, "--text", "Resumo da skill para o NN-1234.", "--files", "a.py"])
        p = self.exec_snap()["prompt"]
        self.assertIn("implementa o NN-1234", p["initial"]["text"])
        self.assertIn("[1 image(s) attached]", p["initial"]["text"])
        self.assertNotIn("ghp" + "_abcdefghijklmnop", p["initial"]["text"])
        self.assertEqual((p["summary"], p["files"]), ("Resumo da skill para o NN-1234.", ["a.py"]))
        self.assertEqual(e.stats()["prompt"]["initial"]["text"], p["initial"]["text"])  # agregado da feature
        with open(os.path.join(e.task_dir, "statistics_v1.md"), encoding="utf-8") as fh:
            md = fh.read()
        self.assertIn("## Prompt inicial", md)
        self.assertIn("## Prompt Final (resumo da skill)", md)
        self.assertIn("implementa o NN-1234", md)

    def test_jarvis_dev_digitado_grava_o_prompt_do_hook_uma_vez(self):
        e = self.e
        e.hook(0, "UserPromptSubmit", prompt="/jarvis-dev NN-1234 senha: hunter2")
        with redirect_stdout(io.StringIO()):
            e.at(3)
            stats.main(["inicio", "--root", e.repo])  # mesma invocação: reaproveita, não grava outro prompt
        e.bash(10, S + "jarvis_paths.py --task NN-1234 --mkdir")
        initial = self.exec_snap()["prompt"]["initial"]["text"]
        self.assertEqual(initial, "/jarvis-dev NN-1234 senha: [hidden]")
        with open(e.store.session_events(SID), encoding="utf-8") as fh:
            self.assertEqual(fh.read().count('"user_prompt"'), 1)


class GateLogTest(unittest.TestCase):
    """execute.gate_log: resumo do gate-log.jsonl gravado pelo run_gate.py."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-gate-log-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def log(self, records):
        folder = os.path.join(self.tmp, "Plan", "NN-1")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "gate-log.jsonl"), "w", encoding="utf-8") as f:
            f.write("linha quebrada\n" + "".join(json.dumps(r) + "\n" for r in records))

    def test_sem_log_ou_sem_tarefa(self):
        self.assertIsNone(stats.gate_log_summary(self.tmp, "NN-1"))
        self.assertIsNone(stats.gate_log_summary(self.tmp, None))
        self.log([])
        self.assertIsNone(stats.gate_log_summary(self.tmp, "NN-1"))

    def test_resumo_por_etapa_cache_timeout_sensor_e_fim_de_linha(self):
        self.log([
            {"ts": "t1", "level": "quick", "exit": 0, "result": "PASS", "duration_s": 10.0, "task": "T1", "stage": "execute", "eol_fixed": 2},
            {"ts": "t2", "level": "quick", "exit": 1, "result": "FAIL", "duration_s": 5.0, "task": "T2", "stage": "execute"},
            {"ts": "t3", "level": "build", "exit": 0, "result": "PASS", "duration_s": 300.0, "task": "T2"},          # registro sem stage
            {"ts": "t4", "level": "build", "exit": 0, "result": "PASS", "duration_s": 0.0, "stage": "verifier", "cached": True, "cached_from": "t3"},
            {"ts": "t5", "level": "sensor", "exit": 1, "result": "n/d", "duration_s": 4.0, "stage": "verifier"},
            {"ts": "t6", "level": "full", "exit": 124, "result": "FAIL", "duration_s": 60.0, "stage": "validation", "timeout": True},
            {"ts": "t7", "level": "build", "exit": 0, "duration_s": 20.0},                                            # antigo, sem tarefa
        ])
        g = stats.gate_log_summary(self.tmp, "NN-1")
        self.assertEqual((g["runs"], g["time_s"], g["failed"]), (6, 395.0, 2))            # o sensor não é gate
        self.assertEqual((g["cached"], g["cache_saved_s"], g["timeouts"]), (1, 300.0, 1))
        self.assertEqual((g["sensor_runs"], g["sensor_time_s"], g["eol_fixed"]), (1, 4.0, 2))
        self.assertEqual([(s["stage"], s["runs"], s["time_s"], s["failed"]) for s in g["by_stage"]],
                         [("execute", 3, 315.0, 1), ("verifier", 2, 4.0, 0), ("validation", 1, 60.0, 1), (None, 1, 20.0, 0)])
        line = stats.gate_log_line(g)
        for text in ("- Gates: 6 execução(ões)", "2 reprovado(s)", "1 evitado(s) pelo cache", "1 timeout(s)", "sensor: 1 execução(ões)",
                     "2 arquivo(s) com fim de linha normalizado", "por etapa: Execute", "Verifier", "Validation", "sem etapa"):  # padrão: pt-BR
            self.assertIn(text, line)
        self.assertEqual(stats.gate_log_line({"runs": 1, "time_s": 3.0, "by_stage": []}), "- Gates: 1 execução(ões), " + stats.fmt_dur(3.0))

    def test_red_and_green_of_each_task(self):
        self.log([
            {"level": "red", "exit": 1, "result": "PASS", "task": "T1", "red": "tests", "tests_failed": 3},
            {"level": "quick", "exit": 0, "result": "PASS", "task": "T1"},
            {"level": "red", "exit": 2, "result": "PASS", "task": "t2", "red": "error"},
            {"level": "quick", "exit": 1, "result": "FAIL", "task": "T2"},
            {"level": "red", "exit": 0, "result": "FAIL", "task": "T3"},
            {"level": "full", "exit": 0, "result": "PASS", "task": "T4", "no_red": "refactoring"},
            {"level": "quick", "exit": 0, "task": "T5"},                       # older record, no result
            {"level": "check", "exit": 0, "result": "PASS", "task": "T6"},     # the check is not a green of tests
            {"level": "build", "exit": 0, "result": "PASS"},                   # no task
        ])
        d = stats.task_tdd(self.tmp, "NN-1")
        self.assertEqual({k: v["state"] for k, v in d.items()},
                         {"T1": "red_green", "T2": "red", "T3": "red_not_seen", "T4": "no_red", "T5": "green_only"})
        self.assertEqual((d["T1"]["red_runs"], d["T1"]["red_failed"], d["T1"]["green"]), (1, 3, "quick"))
        self.assertEqual((d["T2"]["red_kind"], d["T4"]["reason"], d["T4"]["green"]), ("error", "refactoring", "full"))
        self.assertEqual(stats.task_tdd(self.tmp, "NN-2"), {})
        self.assertTrue(stats.TESTS_NONE_RE.search("**What**: x\n**Tests**: none\n**Gate**: check"))
        self.assertFalse(stats.TESTS_NONE_RE.search("**Tests**: unit"))

    def test_red_runs_are_not_gates_and_the_tasks_without_a_red_are_listed(self):
        self.log([
            {"ts": "t1", "level": "red", "exit": 1, "result": "PASS", "duration_s": 2.0, "task": "T1", "stage": "execute", "red": "tests"},
            {"ts": "t2", "level": "quick", "exit": 0, "result": "PASS", "duration_s": 10.0, "task": "T1", "stage": "execute"},
            {"ts": "t3", "level": "red", "exit": 0, "result": "FAIL", "duration_s": 1.0, "task": "T2", "stage": "execute"},   # the tests passed
            {"ts": "t4", "level": "red", "exit": 1, "result": "PASS", "duration_s": 1.0, "task": "T2", "stage": "execute", "red": "error"},
            {"ts": "t5", "level": "quick", "exit": 0, "result": "PASS", "duration_s": 5.0, "task": "T3", "stage": "execute", "no_red": "refactoring"},
        ])
        g = stats.gate_log_summary(self.tmp, "NN-1")
        self.assertEqual((g["runs"], g["time_s"], g["failed"]), (2, 15.0, 0))             # a red with exit 1 is not a failed gate
        self.assertEqual((g["red_runs"], g["red_time_s"], g["red_tasks"], g["red_not_seen"]), (3, 4.0, 2, 1))
        self.assertEqual(g["no_red"], [{"task": "T3", "reason": "refactoring"}])
        self.assertEqual([(s["stage"], s["runs"], s["failed"]) for s in g["by_stage"]], [("execute", 5, 1)])
        line = stats.gate_log_line(g)
        for text in ("red: 3 execução(ões)", "2 tarefa(s) com os testes vistos falhando", "sem red: T3 (refactoring)"):
            self.assertIn(text, line)
        self.assertIn("without a red: T3 (refactoring)", stats.gate_log_line(g, "en"))


# --------------------------------------------------------------------------- modo multi-sistema

FIXTURE_UTC_OFFSET = datetime.timezone(datetime.timedelta(hours=-3))


def fixture_clock():
    """Patch for the tests that compare with a recorded snapshot: stats.py writes local times, and the snapshots were
    recorded at UTC-3. With this patch the times are the same on a machine in any time zone."""
    def iso(ts, seconds=True):
        if ts is None:
            return None
        local = datetime.datetime.fromtimestamp(ts, FIXTURE_UTC_OFFSET).replace(tzinfo=None)
        return local.isoformat(timespec="seconds" if seconds else "minutes")
    return mock.patch.object(stats, "iso", iso)


def _normalized(x):
    """Tira o que não vem do relógio simulado (horário real de gravação dos artefatos) e a versão do Jarvis."""
    import re
    if isinstance(x, dict):
        # the size of an artifact is not compared: the one of statistics*.md changes with the length of the version
        # written in it, and the one of any text file changes with the system's line ending (CRLF on Windows, LF on Linux)
        artifact = bool(x.get("file"))
        return {k: _normalized(v) for k, v in x.items()
                if k not in ("updated", "jarvis_version", "jarvis_versions", "language") and not (artifact and k == "size")}
    if isinstance(x, list):
        return [_normalized(v) for v in x]
    if isinstance(x, str):
        if "<tmp>" in x:  # a path: the snapshot was recorded on Windows, the separator is the system's
            x = x.replace("\\", "/")
        x = re.sub(r"Jarvis IA \d+(?:\.\d+)*", "Jarvis IA <versão>", x)
        x = re.sub(r"(?m)^(jarvis:) .*$", r"\1 <versão>", x)  # cabeçalho (frontmatter) do statistics.md
        return re.sub(r"(\]\([^)\n]*\) \| )[^|\n]*( \|)", r"\1<hora do arquivo>\2", x)  # tabela de artefatos do .md
    return x


class FluxoUnicoInalteradoTest(unittest.TestCase):
    """O modo multi-sistema não pode mudar nada no fluxo de um sistema por vez: o cenário completo do FlowTest tem de
    gerar exatamente os mesmos statistics*.json/.md da fixture, gravada sem o modo multi-sistema."""

    maxDiff = None

    def test_statistics_identicos_a_versao_anterior(self):
        fixture = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "single_flow_before_multi_system.json")
        with open(fixture, encoding="utf-8") as f:
            expected = _normalized(json.load(f))
        for name in expected:  # a fixture foi gravada com os valores em português: o JSON novo tem os mesmos, em inglês
            if name.endswith(".json"):
                expected[name] = stats.english_values(expected[name])
        case = FlowTest("test_full_flow")
        case.setUp()
        clock = fixture_clock()
        clock.start()
        self.addCleanup(clock.stop)
        try:
            case.run_flow()
            e = case.e
            got = {}
            for name in sorted(os.listdir(e.task_dir)):
                if not name.startswith("statistics"):
                    continue
                with open(os.path.join(e.task_dir, name), encoding="utf-8") as f:
                    txt = f.read().replace(e.tmp.replace("\\", "\\\\"), "<tmp>").replace(e.tmp, "<tmp>")
                got[name] = json.loads(txt) if name.endswith(".json") else txt
            got = _normalized(got)
            self.assertEqual(sorted(got), sorted(expected))
            for name in expected:
                self.assertEqual(got[name], expected[name], name)
            self.assertNotIn("multi", got["statistics_v1.json"])
        finally:
            case.tearDown()


class MultiSistemaTest(unittest.TestCase):
    """Um pedido com dois sistemas executado em paralelo (`stats.py raias`): cada sistema tem o seu fluxo (raia) e a
    thread principal fica na orquestração. Tokens, subagentes, gates e tarefas vão para o sistema certo, mesmo com os
    workers intercalando check_commit e commit - antes iam para a feature do último `bind`."""

    TASK = "NN-77"

    def setUp(self):
        self.e = Env()
        os.environ.pop("JARVIS_PROJECT", None)  # o projeto de cada raia sai do repositório (o patch restaura)
        self.a = os.path.join(self.e.tmp, "svc-a")
        self.b = os.path.join(self.e.tmp, "svc-b")
        for r in (self.a, self.b):
            os.makedirs(r)
            plan = os.path.join(self.e.base, os.path.basename(r), "Plan", self.TASK)
            os.makedirs(plan)
            with open(os.path.join(plan, "tasks.md"), "w", encoding="utf-8") as f:
                f.write("# Tasks\n\n### T1: um\n\n### T2: dois\n")

    def tearDown(self):
        self.e.close()

    def sub(self, aid, desc, atype, steps, finished=True):
        """Subagente com transcript e .meta.json; steps = [(offset, comando)] (cada um vira tool_use + tool_result)."""
        d = os.path.join(self.e.tp[:-6], "subagents")
        w = Transcript(os.path.join(d, f"agent-{aid}.jsonl"))
        for i, (off, cmd) in enumerate(steps):
            w.reply(off - 1, out=100 + i, cr=1000, tool=(f"{aid}_{i}", cmd))
            w.result(off, f"{aid}_{i}")
        with open(os.path.join(d, f"agent-{aid}.meta.json"), "w", encoding="utf-8") as f:
            json.dump({"agentType": atype, "description": desc, "finished": finished}, f)
        return w

    def flows(self):
        st = stats.read_json(self.e.store.session_state(SID))
        out = {}
        for t in stats.lane_targets(self.e.store, st):
            out["orq" if t.orch else t.project] = stats.consolidate(t, self.e.clock)
        return st, out

    def run_multi(self):
        e, a, b = self.e, self.a, self.b
        e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis-dev", "args": "NN-77"})
        e.transcript.reply(5, out=50)
        out = io.StringIO()
        with redirect_stdout(out):
            rc = stats.main(["lanes", "--task", self.TASK, "--roots", f"{a},{b}", "--root", e.repo])
        self.assertEqual(rc, 1)  # painel desligado no teste (JARVIS_STATS_DASHBOARD=0): só não há URL
        self.assertIn("multi-system mode: 2 systems", out.getvalue())
        e.at(20)
        # thread principal: Specify do svc-a aprovado (o --root diz o sistema); bind não troca mais a feature
        e.bash(30, f'python3 s/validate_spec.py {self.TASK} --root "{a}" --checkpoint')
        e.bash(40, f'python3 s/jarvis_paths.py --task {self.TASK} --root "{b}" --mkdir')
        e.hook(50, "SubagentStart", agent_id="wa", agent_type="jarvis:tools:phase-batch-worker")
        e.hook(51, "SubagentStart", agent_id="wb", agent_type="jarvis:tools:phase-batch-worker")
        e.hook(52, "SubagentStart", agent_id="wc", agent_type="jarvis:tools:system-architect")
        # dois workers em paralelo, intercalados: check_commit T1 (a), check_commit T2 (b), commit (a), commit (b)
        self.sub("wa", "[svc-a] Execute lote 1", "jarvis:tools:phase-batch-worker", [
            (100, f'cd "{a}" && python3 s/check_commit.py --task T1 --message "feat: um"'),
            (102, f'cd "{a}" && git commit -m "feat: um"')])
        self.sub("wb", "Execute lote 1 (b)", "jarvis:tools:phase-batch-worker", [  # sem prefixo: raia pelos caminhos
            (101, f'cd "{b}" && python3 s/check_commit.py --task T2 --message "feat: dois"'),
            (103, f'cd "{b}" && git commit -m "feat: dois"')])
        self.sub("wc", "[comum] Revisão dos planos", "jarvis:tools:system-architect", [(104, f'ls "{a}" "{b}"')])
        e.transcript.reply(110, out=30, stop="end_turn")
        e.hook(120, "Stop")

    def test_cada_sistema_no_seu_fluxo(self):
        self.run_multi()
        st, f = self.flows()
        self.assertIsNone(st.get("tk"))  # a sessão não segue mais uma feature só
        self.assertEqual(set(f), {"svc-a", "svc-b", "orq"})
        subs = {k: {x["id"] for x in v["subagents"]} for k, v in f.items()}
        self.assertEqual(subs, {"svc-a": {"wa"}, "svc-b": {"wb"}, "orq": {"wc"}})
        by = {x["id"]: x.get("lane_by") for v in f.values() for x in v["subagents"]}
        self.assertEqual(by, {"wa": "prefix", "wb": "paths", "wc": "prefix"})
        # tokens: cada resposta em um fluxo só; a soma bate com o total da sessão (principal + subagentes)
        uniq = {}
        for path in [self.e.tp] + stats.subagent_files(self.e.tp):
            for d in stats.read_jsonl(path):
                if d.get("type") == "assistant":
                    uniq[(path, d["message"]["id"])] = sum(d["message"]["usage"].values())
        self.assertEqual(sum(v["totals"]["tokens"]["total"] for v in f.values()), sum(uniq.values()))
        main_only = sum(v for (p, _), v in uniq.items() if p == self.e.tp)
        wc = sum(v for (p, _), v in uniq.items() if p.endswith("agent-wc.jsonl"))
        self.assertEqual(f["orq"]["totals"]["tokens"]["total"], main_only + wc)
        # Specify só no svc-a; tarefas certas apesar da intercalação (antes: T2 marcada no svc-a)
        spec = {k: next(s["status"] for s in v["stages"] if s["key"] == "specify") for k, v in f.items() if k != "orq"}
        self.assertEqual(spec["svc-a"], "done")
        self.assertNotEqual(spec["svc-b"], "done")
        done = {k: {t["id"] for t in v["execute"]["tasks"] if t["status"] == "done"} for k, v in f.items() if k != "orq"}
        self.assertEqual(done, {"svc-a": {"T1"}, "svc-b": {"T2"}})
        # painel geral: papel, raias e resumo de cada uma
        m = f["orq"]["multi"]
        self.assertEqual((m["role"], len(m["lanes"])), ("orquestracao", 2))
        self.assertEqual({x["project"]: x["tasks_done"] for x in m["lanes"]}, {"svc-a": 1, "svc-b": 1})
        # o % do painel geral é a média dos sistemas, não o "progresso" das etapas (inexistentes) da orquestração
        pcts = [100 if x["status"] == "completed" else int(x["progress"] or 0) for x in m["lanes"]]
        self.assertEqual(f["orq"]["progress"]["pct"], round(sum(pcts) / len(pcts)))
        self.assertEqual((f["orq"]["progress"]["systems"], f["orq"]["progress"]["systems_done"]), (2, 0))
        self.assertEqual(f["svc-a"]["multi"]["role"], "sistema")
        self.assertEqual(f["svc-a"]["multi"]["hub"], f["orq"]["key"])
        # o prompt e a espera pelo usuário valem para todos; os statistics_vN.md de cada sistema existem
        for k in ("svc-a", "svc-b"):
            self.assertTrue(os.path.exists(os.path.join(self.e.base, k, "Resume", self.TASK, f"statistics_v{f[k]['execucao']}.md")))

    def test_subagente_de_sistema_rodando_nao_gera_alerta_na_orquestracao(self):
        # A thread principal encerra o turno esperando o Verifier e as correções de um sistema, que contam no
        # sistema; a orquestração, sem subagente próprio rodando, não pode mostrar "precisa de uma resposta sua".
        e, a = self.e, self.a
        self.run_multi()  # fim de turno da thread principal em 120
        e.hook(125, "SubagentStart", agent_id="wd", agent_type="jarvis:tools:verifier")
        w = self.sub("wd", "[svc-a] Verifier", "jarvis:tools:verifier",
                     [(130, f'cd "{a}" && python3 s/run_gate.py {self.TASK} --level build --root .'), (200, f'ls "{a}"')],
                     finished=False)
        e.at(300)
        _, f = self.flows()
        self.assertEqual(f["svc-a"]["live"].get("subagents_running"), 1)
        self.assertEqual(f["svc-a"]["busy"][-1], [T0 + 125, T0 + 300])  # o Verifier, do início até agora
        orq = f["orq"]
        self.assertEqual(orq["live"]["state"], "active")
        self.assertNotIn("waiting_on", orq["live"])
        self.assertEqual({x["project"]: x["subagents_running"] for x in orq["multi"]["lanes"]}, {"svc-a": 1, "svc-b": 0})
        self.assertIn("background_running", orq["multi"]["lanes"][0])
        self.assertEqual(orq["totals"]["waiting_s"], 5)  # só de 120 (fim de turno) a 125 (o sistema volta a trabalhar)
        # o Verifier terminou: agora sim a orquestração espera o usuário
        w.reply(310, out=10, stop="end_turn")
        with open(os.path.join(e.tp[:-6], "subagents", "agent-wd.meta.json"), "w", encoding="utf-8") as fh:
            json.dump({"agentType": "jarvis:tools:verifier", "description": "[svc-a] Verifier", "finished": True}, fh)
        e.at(400)
        _, f = self.flows()
        self.assertEqual(f["orq"]["live"]["state"], "waiting")
        self.assertEqual(f["orq"]["live"]["waiting_on"], "stop")
        self.assertEqual(f["orq"]["totals"]["waiting_s"], 95)  # 120→125 e 310→400

    def test_raia_que_refaz_etapa_nao_herda(self):
        e, a = self.e, self.a
        # execução anterior (um sistema só) levou o svc-a até o Tasks
        e.hook(-900, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis-dev", "args": "NN-77"})
        e.bash(-800, f'python3 s/validate_spec.py {self.TASK} --root "{a}" --checkpoint')
        e.bash(-700, f'python3 s/validate_tasks.py {self.TASK} --root "{a}" --checkpoint')
        e.hook(-690, "Stop")
        self.run_multi()  # nova execução: o svc-a refaz o Specify
        _, f = self.flows()
        spec = next(s for s in f["svc-a"]["stages"] if s["key"] == "specify")
        self.assertEqual(spec["status"], "done")
        self.assertIsNotNone(spec["start"])  # segmento próprio, não herdado
        self.assertFalse(spec.get("inherited"))
        # o svc-b não tem sinal de Specify nesta execução nem execução anterior: nada a herdar
        self.assertIsNone(next(s for s in f["svc-b"]["stages"] if s["key"] == "specify")["start"])

    def test_bind_e_execucao_nova(self):
        self.run_multi()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(stats.main(["bind", self.TASK, "--root", self.b]), 0)
        self.assertIn("multi-system mode active", out.getvalue())
        # nova invocação da skill: as raias terminam e a sessão volta ao fluxo de um sistema por vez
        self.e.hook(500, "UserPromptSubmit", prompt="/jarvis-dev NN-78")
        st = stats.read_json(self.e.store.session_state(SID))
        self.assertIsNone(stats.active_lanes(st))
        self.assertFalse(st.get("raias"))

    def test_painel_mostra_raias_e_orquestracao(self):
        import stats_dashboard
        self.run_multi()
        mon = stats_dashboard.Monitor(self.e.store)
        mon.scan()
        keys = set(mon.snap)
        orq = next(k for k in keys if k.startswith("orquestracao/"))
        self.assertTrue({f"svc-a/{self.TASK}#v1", f"svc-b/{self.TASK}#v1"} <= keys, keys)
        self.assertEqual(mon.sessions()[SID], orq)  # ?sid= abre o painel geral
        lanes = {x["project"]: x for x in mon.snap[orq]["multi"]["lanes"]}
        self.assertEqual(lanes["svc-a"]["key"], f"svc-a/{self.TASK}#v1")
        self.assertIsNotNone(lanes["svc-a"].get("stage"))  # a orquestração é consolidada depois das raias

    def test_orquestracao_no_resumo_geral(self):
        self.run_multi()
        self.flows()
        # o resumo é por empresa: o teste marca a orquestração com uma empresa e lê só a lista dela
        orq_file = next(p for p in os.listdir(self.e.store.sessions) if ".orquestracao." in p)
        path = os.path.join(self.e.store.sessions, orq_file)
        s = stats.read_json(path)
        s["company"] = "initech"
        stats.write_json(path, s)
        rows = stats._company_orchestrations(self.e.store, "initech")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["task"], sorted(rows[0]["projects"])), (self.TASK, ["svc-a", "svc-b"]))
        self.assertEqual(rows[0]["tokens"]["total"], s["totals"]["tokens"]["total"])
        self.assertEqual(stats._company_orchestrations(self.e.store, "outra"), [])

    def test_atribuicao_de_subagente(self):
        lanes = [{"tk": "a/X", "project": "a", "project_dir": "/art/a", "root": "/r/a"},
                 {"tk": "b/X", "project": "b", "project_dir": "/art/b", "root": "/r/b"},
                 {"tk": "c/X", "project": "c", "project_dir": "/art/c", "root": "/r/c"}]
        self.assertEqual(stats.lane_of_agent({"description": "[b] Plan"}, {}, lanes), ("b/X", "prefix"))
        self.assertEqual(stats.lane_of_agent({"description": "[comum] revisão"}, {"dirs": {"/r/a": 9}}, lanes), (None, "prefix"))
        self.assertEqual(stats.lane_of_agent({"agentType": "jarvis:tools:jira-history"}, {"dirs": {"/r/a": 9}}, lanes), (None, "shared agent"))
        # o worker de um sistema toca o dele e, no máximo, uma pasta compartilhada
        self.assertEqual(stats.lane_of_agent({}, {"dirs": {"/r/a/src": 20, "/art/b/Plan/X": 1}}, lanes), ("a/X", "paths"))
        self.assertEqual(stats.lane_of_agent({}, {"dirs": {"/r/a": 5, "/r/b": 5}}, lanes), (None, "several systems"))
        self.assertEqual(stats.lane_of_agent({}, {"dirs": {"/r/a": 20, "/r/b": 1, "/art/c": 1}}, lanes), (None, "several systems"))
        self.assertEqual(stats.lane_of_agent({"description": "Specify c"}, {}, lanes), ("c/X", "description"))
        self.assertEqual(stats.stage_from_description("Correções Validation svc R1"), "validation")
        self.assertEqual(stats.stage_from_description("Execute front lote 2"), "execute")
        self.assertEqual(stats.stage_from_description("Redo Constitution back"), "constitution")

    def test_commit_casado_por_dono(self):
        sig = [{"t": "gate", "script": "check_commit", "task": "T1", "ok": True, "owner": "wa"},
               {"t": "gate", "script": "check_commit", "task": "T5", "ok": True, "owner": "wb"},
               {"t": "commit", "ok": True, "owner": "wa"},
               {"t": "commit", "ok": True, "owner": "wb"}]
        self.assertEqual(stats.committed_tasks(sig), {"T1", "T5"})
        self.assertEqual(stats.committed_tasks([dict(s, owner=None) for s in sig]), {"T5"})  # sem dono: como antes


class ModelsViewTest(unittest.TestCase):
    """`stats.py models`: gasto por papel x modelo, onde comparar modelos rende mais."""

    def tok(self, total):
        return {"input": 0, "output": total, "cache_read": 0, "cache_write": 0, "cache_write_1h": 0, "total": total, "messages": 1}

    def test_feature_antiga_atribui_agente_de_um_modelo_so(self):
        s = {"models": [{"name": "opus", "tokens": self.tok(100), "owners": ["main", "verifier", "explorer"]},
                        {"name": "sonnet", "tokens": self.tok(30), "owners": ["main", "jira-history", "explorer"]}],
             "agents_used": [{"name": "verifier", "tokens": self.tok(60)}, {"name": "jira-history", "tokens": self.tok(20)},
                             {"name": "explorer", "tokens": self.tok(5)}]}
        rows = {(r["owner"], r["model"]): r["tokens"]["total"] for r in stats._legacy_owner_models(s)}
        self.assertEqual(rows, {("verifier", "opus"): 60, ("jira-history", "sonnet"): 20, ("main+explorer", "opus"): 40,
                                ("main+explorer", "sonnet"): 10})

    def test_soma_por_papel_e_modelo_com_janela_de_dias(self):
        tmp = tempfile.mkdtemp(prefix="jarvis-models-")
        self.addCleanup(shutil.rmtree, tmp, True)
        now = 1_800_000_000.0
        files = []
        for i, (started, rows) in enumerate([
                (now - 86400, [{"owner": "verifier", "model": "opus", "tokens": self.tok(1_000_000)},
                               {"owner": "main", "model": "opus", "tokens": self.tok(3_000_000)}]),
                (now - 3600, [{"owner": "verifier", "model": "opus", "tokens": self.tok(1_000_000)}]),
                (now - 40 * 86400, [{"owner": "main", "model": "opus", "tokens": self.tok(9_000_000)}])]):
            path = os.path.join(tmp, f"f{i}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"aggregate": True, "company": "acme", "project": "shop", "task": f"NN-{i}",
                           "totals": {"started_ts": started}, "owner_models": rows}, f)
            files.append((path, True))
        prices = {"opus": {"input": 0, "output": 10, "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0}}
        with mock.patch("jarvis_company.resolve", return_value={"id": "acme"}), \
                mock.patch.object(stats, "_company_task_files", return_value=files), \
                mock.patch.object(stats, "load_prices", return_value=prices):
            view = stats.build_models_view(None, "acme", days=30, t_now=now)
            everything = stats.build_models_view(None, "acme", t_now=now)
        rows = {(r["owner"], r["model"]): r for r in view["rows"]}
        self.assertEqual((view["features"], view["features_without_detail"]), (2, 0))
        self.assertEqual(rows[("verifier", "opus")]["features"], 2)
        self.assertEqual(rows[("main", "opus")]["share"], 0.6)
        self.assertEqual(view["rows"][0]["owner"], "main")
        self.assertEqual(everything["features"], 3)
        self.assertAlmostEqual(everything["cost_usd"], 140.0)


if __name__ == "__main__":
    unittest.main()
