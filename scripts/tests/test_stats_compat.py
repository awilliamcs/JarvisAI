#!/usr/bin/env python3
"""
Compatibility of stats.py and of the dashboard with the names and values written before the English ones.

- The commands have English names; the Portuguese ones stay as aliases with the same behavior (`inicio`, `resumo`,
  `raias`, `escopo`; `--recalcular`, `--roteador`, `--escopo`, `--idioma`; `mark fim`; scope `Pequeno`... ).
- statistics.json is written with English values; JSON written before (Portuguese values - statuses, labels, scope,
  forecast basis, artifact names...) is converted by stats.english_values() when stats.py loads it, and still shows the
  same in both languages: statistics.md byte for byte, and the dashboard page (run in Node, when available).
- Comparisons with stored values accept both spellings.

Run: python3 scripts/tests/test_stats_compat.py -v   (standard library only)
"""

import copy
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(TESTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, TESTS_DIR)
import stats  # noqa: E402
import stats_dashboard  # noqa: E402
import test_lang_stats  # noqa: E402
import test_stats  # noqa: E402

FIXTURE = os.path.join(TESTS_DIR, "fixtures", "single_flow_before_multi_system.json")


def old_fixture():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


class CommandAliasTest(unittest.TestCase):
    """The Portuguese subcommands and options reach the same handler, with the same arguments, as the English ones."""

    def parse(self, argv):
        got = {}

        def handler(args):
            got.update(vars(args))
            return 0
        names = ("cmd_resumo", "cmd_scope", "cmd_mark", "cmd_inicio", "cmd_raias", "cmd_url", "cmd_render", "cmd_profile")
        with mock.patch.multiple(stats, **{n: handler for n in names}):
            self.assertEqual(stats.main(argv), 0)
        return got

    def test_subcomandos_e_opcoes(self):
        pairs = [
            (["start"], ["inicio"], {"cmd": "start"}),
            (["summary", "--company", "acme", "--recompute"], ["resumo", "--company", "acme", "--recalcular"],
             {"cmd": "summary", "recompute": True, "company": "acme"}),
            (["lanes", "--task", "X", "--roots", "a,b"], ["raias", "--task", "X", "--roots", "a,b"], {"cmd": "lanes", "task": "X"}),
            (["scope", "Large"], ["escopo", "Large"], {"cmd": "scope", "scope": "Large"}),
            (["start", "--profile", "quick"], ["inicio", "--perfil", "quick"], {"cmd": "start", "profile": "quick"}),
            (["profile", "quick", "--task", "X"], ["perfil", "quick", "--task", "X"], {"cmd": "profile", "profile": "quick", "task": "X"}),
            (["mark", "end", "--scope", "Small"], ["mark", "end", "--escopo", "Small"], {"cmd": "mark", "scope": "Small"}),
            (["url", "--router"], ["url", "--roteador"], {"cmd": "url", "router": True}),
            (["render", "--language", "pt-BR"], ["render", "--idioma", "pt-BR"], {"cmd": "render", "language": "pt-BR"}),
        ]
        for english, portuguese, expected in pairs:
            a, b = self.parse(english), self.parse(portuguese)
            self.assertEqual(a, b, english)
            for k, v in expected.items():
                self.assertEqual(a[k], v, (english, k))

    def test_valores_de_escopo_e_fim(self):
        for given, kept in (("Pequeno", "Small"), ("Médio", "Medium"), ("medio", "Medium"), ("Grande", "Large"),
                            ("Complexo", "Complex"), ("small", "Small"), ("Complex", "Complex")):
            self.assertEqual(stats.normalize_scope(given), kept)
        recorded = []
        with mock.patch.object(stats, "_manual_event", lambda args, rec: (recorded.append(rec), (None, {}, None))[1]), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for word in ("end", "fim", "END"):
                self.assertEqual(stats.main(["mark", word]), 0)
            self.assertEqual(stats.main(["escopo", "Médio"]), 0)
            self.assertEqual(stats.main(["scope", "nenhum"]), 2)
            self.assertEqual(stats.main(["perfil", "compacto"]), 0)
            self.assertEqual(stats.main(["profile", "nenhum"]), 2)
        self.assertEqual(recorded, [{"t": "mark", "stage": "end"}] * 3 + [{"t": "scope", "scope": "Medium"},
                                                                          {"t": "profile", "profile": "quick"}])
        self.assertEqual(stats.normalize_stage("delivery"), "resume")
        self.assertEqual(stats.normalize_stage("summary"), "resume")
        self.assertEqual(stats.normalize_stage("entrega"), "resume")

    def test_marca_e_evento_de_escopo_gravados_antes(self):
        """Events written before: `mark fim` and the scope in Portuguese still close the flow and set the scope."""
        e = test_stats.Env()
        try:
            e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis:jarvis-dev", "args": "NN-1234"})
            e.bash(10, test_stats.S + "jarvis_paths.py --task NN-1234 --mkdir")
            st = stats.read_json(e.store.session_state(test_stats.SID))
            stats.append_jsonl(e.store.session_events(test_stats.SID), [
                {"t": "scope", "ts": test_stats.T0 + 20, "sid": test_stats.SID, "scope": "Grande", "ex": st["ex"], "tk": st["tk"]},
                {"t": "mark", "ts": test_stats.T0 + 30, "sid": test_stats.SID, "stage": "fim", "ex": st["ex"], "tk": st["tk"]}])
            e.bash(40, test_stats.S + "validate_spec.py NN-1234")
            s = e.stats()
            self.assertEqual(s["scope"], "Large")
            self.assertEqual(s["status"], "completed")
        finally:
            e.close()


class TextRecognitionTest(unittest.TestCase):
    """What stats.py recognizes in the commands of the transcript and of the hooks: both spellings."""

    def test_opcao_com_valor_nos_dois_nomes(self):
        for opt in ("--language", "--idioma"):
            gates = stats.classify(f"python3 /s/validate_spec.py {opt} pt-BR NN-77 --checkpoint")
            self.assertEqual(gates[0]["target"], "NN-77", opt)
            self.assertTrue(gates[0]["cp"], opt)

    def test_idioma_pedido_no_comando(self):
        for opt in ("--language", "--idioma"):
            e = test_stats.Env()
            try:
                with mock.patch.dict(os.environ, {"JARVIS_LANGUAGE": "en"}):
                    os.environ.pop("JARVIS_COMPANY", None)
                    e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis:jarvis-dev", "args": "NN-1234"})
                    e.bash(10, test_stats.S + "jarvis_paths.py --task NN-1234 --mkdir")
                    e.bash(20, test_stats.S + f"validate_spec.py NN-1234 {opt} pt-BR")
                    self.assertEqual(stats.read_json(os.path.join(e.task_dir, "statistics_v1.json"))["language"], "pt-BR", opt)
            finally:
                e.close()


class OldJsonTest(unittest.TestCase):
    """statistics.json written before the English values."""

    def test_valores_convertidos(self):
        old = old_fixture()["statistics.json"]
        self.assertEqual(old["status"], "concluída")  # the fixture is a JSON written before
        new = stats.english_values(old)
        self.assertEqual(new["status"], "completed")
        self.assertEqual(new["scope"], "Medium")
        self.assertEqual(new["scope_source"], "declared")
        self.assertEqual(new["totals"]["ended_reason"], "completed")
        self.assertTrue(all(r["status_label"] in ("Completed", "Skipped", "Running", "Queued") for r in new["stages"]))
        self.assertTrue(all(a["status"] in ("completed", "in progress") for a in new["subagents"]))
        self.assertEqual(stats.english_values(new), new, "English values pass unchanged")
        self.assertEqual(old, old_fixture()["statistics.json"], "the input is not changed")
        for pt, en in (("Estatísticas v2", "Statistics v2"), ("Validação final", "Final validation"), ("sem etapa", "no stage"),
                       ("histórico (3 feature(s))", "history (3 feature(s))"), ("histórico (1 execução anteriores)",
                       "history (1 previous run(s))"), ("histórico (4 execuções anteriores)", "history (4 previous run(s))"),
                       ("média dos 2 sistemas", "average of the 2 systems"), ("estimativa inicial (sem histórico)",
                       "initial estimate (no history)"), ("nova execução", "new run"), ("principal", "main")):
            self.assertEqual(stats.legacy_value(pt), en)
        data = stats.english_values({"phase": "Fase 2 - API", "errors": ["orquestração s#1: x"], "title": "principal"})
        self.assertEqual(data, {"phase": "Phase 2 - API", "errors": ["orchestration s#1: x"], "title": "principal"})

    def test_documento_igual_nos_dois_idiomas(self):
        """statistics.md of an old JSON = of the same JSON converted, byte for byte, in Portuguese and in English."""
        for name, build in test_lang_stats.CASES.items():
            for language in ("pt-BR", "en"):
                self.assertEqual(stats.render_md(build(), language), stats.render_md(stats.english_values(build()), language),
                                 f"{name} ({language})")
            self.assertEqual(test_lang_stats.sha(stats.render_md(stats.english_values(build()), "pt-BR")),
                             test_lang_stats.EXPECTED_PT_SHA256[name], name)

    def test_comparacoes_aceitam_os_dois(self):
        for value in ("completed", "concluída", "concluído"):
            self.assertTrue(stats.is_done(value))
        for value in ("in progress", "em andamento", None, ""):
            self.assertFalse(stats.is_done(value))
        s = copy.deepcopy(old_fixture()["statistics_v1.json"])
        self.assertEqual(stats.progress(s, [], s["project"])["pct"], 100)  # status "concluída"
        s["status"], s["stages"] = "em andamento", s["steps"]  # forecast works on the eight internal steps
        hist = [{"project": s["project"], "scope": "Médio", "stages": {"specify": 600}, "per_task_s": 100}] * 2
        s["scope"] = "Medium"
        fc = stats.forecast(s, hist, s["project"], 0)
        self.assertEqual(fc["basis"], "history (2 previous run(s))")  # history written with the Portuguese scope
        self.assertEqual(fc["scope_used"], "Medium")

    def test_resumo_geral_gravado_antes_chega_em_ingles(self):
        """/api/geral serves the stored general summary converted (stats_dashboard.py reads it with stats.read_stats)."""
        tmp = tempfile.mkdtemp(prefix="jarvis-compat-")
        try:
            store = stats.Store(tmp)
            old = {"kind": "geral", "company": {"id": "acme", "name": "Acme"}, "errors": ["orquestração s#1: x"],
                   "tasks": [{"key": "p/A-1", "status": "concluída", "scope": "Pequeno", "ended_reason": "concluída"},
                             {"key": "p/A-2", "status": "em andamento", "scope": "Complexo", "ended_reason": "ociosa"}],
                   "orquestracoes": [{"status": "concluída", "ended_reason": "concluída"}]}
            stats.write_json(stats.summary_path(store, "acme"), old)

            class Monitor:
                pass
            mon = Monitor()
            mon.store = store
            with socket.socket() as sk:
                sk.bind(("127.0.0.1", 0))
                port = sk.getsockname()[1]
            srv = stats_dashboard.ThreadingHTTPServer(("127.0.0.1", port), stats_dashboard.make_handler(mon, port))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/geral?empresa=acme", timeout=5) as r:
                    got = json.loads(r.read().decode("utf-8"))
            finally:
                srv.shutdown()
                srv.server_close()
            self.assertEqual([(t["status"], t["scope"], t["ended_reason"]) for t in got["tasks"]],
                             [("completed", "Small", "completed"), ("in progress", "Complex", "idle")])
            self.assertEqual(got["errors"], ["orchestration s#1: x"])
            self.assertEqual(got["orquestracoes"][0]["status"], "completed")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_artefatos_com_nome_antigo(self):
        """A feature that started with the Portuguese file names keeps them; the labels are English."""
        tmp = tempfile.mkdtemp(prefix="jarvis-compat-")
        try:
            for rel in ("Plan/X-1/validacao-final_v2.md", "Resume/X-1/testes-qa.md", "Resume/X-1/decisoes.md",
                        "Resume/X-1/testes-manuais.md", "Plan/X-2/final-validation.md", "Resume/X-2/qa-tests_v1.md"):
                path = os.path.join(tmp, *rel.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w").close()
            old = {(a["name"], a["file"]) for a in stats.list_artifacts(tmp, "X-1")}
            self.assertTrue({("Final validation v2", "Plan/X-1/validacao-final_v2.md"), ("QA tests", "Resume/X-1/testes-qa.md"),
                             ("Decisions", "Resume/X-1/decisoes.md"), ("Manual tests", "Resume/X-1/testes-manuais.md")} <= old, old)
            new = {(a["name"], a["file"]) for a in stats.list_artifacts(tmp, "X-2")}
            self.assertTrue({("Final validation", "Plan/X-2/final-validation.md"), ("QA tests v1", "Resume/X-2/qa-tests_v1.md")} <= new, new)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


PAGE_SPEC = r"""
const fs = require("node:fs");
const html = fs.readFileSync(process.argv[2], "utf8");
const cases = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const dict = /<script id="jarvis-i18n"[^>]*>([\s\S]*?)<\/script>/.exec(html)[1];
const block = /\n  const I18N = [\s\S]*?\n(?=  const MOCK = )/.exec(html)[0];
function load(meta) {
  const document = { getElementById: () => ({ textContent: dict }), querySelector: () => ({ getAttribute: () => meta }) };
  const localStorage = { getItem: () => null };
  return new Function("document", "localStorage", block + "\n  return { TD, tBasis, tPhase, isDone, V };")(document, localStorage);
}
const pt = load("pt-BR"), en = load("en");
const show = (x, c) => (c.kind === "basis" ? x.tBasis(c.value) : c.kind === "phase" ? x.tPhase(c.value) : x.TD(c.value, c.ctx));
process.stdout.write(JSON.stringify(cases.map((c) => [show(pt, c), show(en, c)])));
"""

# Values stats.py used to write in Portuguese, how the page showed them in each language, and the context of the call.
OLD_DISPLAY = [
    # (old value, context, Portuguese shown, English shown)
    ("concluída", None, "concluída", "completed"), ("em andamento", None, "em andamento", "in progress"),
    ("concluído", "agent", "concluído", "completed"), ("em andamento", "agent", "em andamento", "in progress"),
    ("Finalizada", "task", "Finalizada", "Completed"), ("Em execução", "task", "Em execução", "Running"),
    ("Na fila", "task", "Na fila", "Queued"), ("Finalizado", None, "Finalizado", "Completed"), ("Pulada", None, "Pulada", "Skipped"),
    ("Concluída", "feature", "Concluída", "Completed"), ("Entre etapas", "feature", "Entre etapas", "Between stages"),
    ("Pequeno", None, "Pequeno", "Small"), ("Médio", None, "Médio", "Medium"), ("Grande", None, "Grande", "Large"),
    ("Complexo", None, "Complexo", "Complex"), ("principal", None, "principal", "main"), ("Memória", None, "Memória", "Memory"),
    ("Validação final", None, "Validação final", "Final validation"), ("Testes QA", None, "Testes QA", "QA tests"),
    ("Decisões", None, "Decisões", "Decisions"), ("Testes manuais", None, "Testes manuais", "Manual tests"),
    ("Estatísticas", None, "Estatísticas", "Statistics"), ("Lições", None, "Lições", "Lessons"),
    ("State (decisões e handoff)", None, "State (decisões e handoff)", "State (decisions and handoff)"),
    ("estimativa inicial", "basis", "estimativa inicial", "initial estimate"),
    ("histórico (4 feature(s))", "basis", "histórico (4 feature(s))", "history (4 feature(s))"),
    ("média dos 3 sistemas", "basis", "média dos 3 sistemas", "average of the 3 systems"),
    # shown in Portuguese in both languages before; now translated in English
    ("Estatísticas v2", None, "Estatísticas v2", "Statistics v2"), ("desconhecido", None, "desconhecido", "unknown"),
    ("sem etapa", None, "sem etapa", "no stage"), ("Fase 2 - API", "phase", "Fase 2 - API", "Phase 2 - API"),
]


class OldJsonOnThePageTest(unittest.TestCase):
    """A value written before, converted by stats.py, shows on the page as it did: in Portuguese, the same word."""

    def test_valores_antigos_no_painel(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node not installed")
        cases = []
        for old, ctx, _, _ in OLD_DISPLAY:
            key = "phase" if ctx == "phase" else None
            value = stats.english_values({key: old})[key] if key else stats.legacy_value(old)
            kind = ctx if ctx in ("basis", "phase") else "value"
            cases.append({"value": value, "ctx": None if kind != "value" else ctx, "kind": kind})
        tmp = tempfile.mkdtemp(prefix="jarvis-compat-")
        try:
            spec, data = os.path.join(tmp, "spec.js"), os.path.join(tmp, "cases.json")
            with open(spec, "w", encoding="utf-8") as f:
                f.write(PAGE_SPEC)
            with open(data, "w", encoding="utf-8") as f:
                json.dump(cases, f, ensure_ascii=False)
            r = subprocess.run([node, spec, stats_dashboard.HTML_FILE, data], capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            shown = json.loads(r.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        for (old, ctx, pt, en), (got_pt, got_en) in zip(OLD_DISPLAY, shown):
            self.assertEqual((got_pt, got_en), (pt, en), f"{old} ({ctx})")


if __name__ == "__main__":
    unittest.main()
