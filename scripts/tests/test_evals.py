"""Evals do próprio Jarvis (evals_run.py): estrutura dos casos, hash do que um caso depende, sandbox git, avaliadores,
ledger e gate de versão, candidatos a partir de uma feature real, suíte de gatilho e casos de etapa - sempre com
ferramenta e gates falsos: nenhum teste chama uma LLM."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.join(ROOT, "setups"))

import evals_run as ev  # noqa: E402

REPORT_FIX = """STATUS: FIX
Round: 1/5 · Range: a..b · Files: 2
Count: High 1 · Medium 0 · Low 1

## High
### app/calc.py:7
[🔴 High] Correctness
**Problem:** divides by zero when the list is empty.
**Suggestion:** return 0 for an empty list.

## Low
### `app/calc.py`:3
[🔵 Low] Naming
**Problem:** short name.
"""
REPORT_OK = "STATUS: APPROVED\nRound: 1/5 · Range: a..b · Files: 2\nCount: High 0 · Medium 0 · Low 0\n"
AGENT = "---\nname: reviewer\ndescription: \"Reviews a change.\"\nmodel: opus\ntools: Bash, Read\n---\n\n# Reviewer\n\nReview the range.\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def case_json(**over):
    case = {"kind": "agent", "target": "reviewer", "fixture": "shop", "set": "regression", "trials": 2,
            "payload": "Range: {range} in {root}\n{digest}",
            "graders": [{"type": "regex", "pattern": r"^STATUS:\s*FIX", "flags": "m"},
                        {"type": "finding", "file": "app/calc.py", "lines": [7, 7], "levels": ["High"], "pattern": "zero"}]}
    case.update(over)
    return json.dumps(case)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-evals-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "jarvis")
        write(os.path.join(self.root, "VERSION"), "9.9\n")
        write(os.path.join(self.root, "agents", "tools", "reviewer.md"), AGENT)
        write(os.path.join(self.root, "skills", "demo", "SKILL.md"),
              "---\nname: demo\ndescription: Does the demo.\nmetadata:\n  version: \"9.9\"\n---\n\n# Demo\n\n**Version:** 9.9\n\nBody.\n")
        fx = os.path.join(self.root, "evals", "fixtures", "shop")
        write(os.path.join(fx, "repo", "app", "calc.py"), "def total(xs):\n    return sum(xs)\n")
        write(os.path.join(fx, "repo", "README.md"), "# shop\n")
        write(os.path.join(fx, "digest.md"), "- Tests: unittest.\n")
        self.case_dir = os.path.join(self.root, "evals", "agents", "finds-zero")
        write(os.path.join(self.case_dir, "case.json"), case_json())
        write(os.path.join(self.case_dir, "overlay", "app", "calc.py"), "def total(xs):\n    return sum(xs)\n\n\ndef mean(xs):\n    return sum(xs) / len(xs)\n")
        self.layout = ev.Layout(self.root, state=os.path.join(self.tmp, "state"))
        self.calls = []

    def case(self, name="finds-zero"):
        return next(c for c in ev.discover(self.layout) if c["id"] == name)

    def runner(self, text=REPORT_FIX, ok=True, **extra):
        def run(tool, prompt, **kwargs):
            self.calls.append({"tool": tool, "prompt": prompt, **kwargs})
            return dict({"tool": tool, "ok": ok, "exit": 0 if ok else 1, "text": text() if callable(text) else text,
                         "usage": {"cost_usd": 0.25}, "limit": False, "timeout": False, "seconds": 1.0, "stderr": ""}, **extra)
        return run

    def opts(self, runner=None, **over):
        opts = {"tool": "claude", "cfg": {}, "runner": runner or self.runner(), "trials": None, "max_cost": None,
                "keep": False, "keep_failed": False, "progress": lambda case, trials: None}
        opts.update(over)
        return opts

    def main(self, *argv, runner=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ev.main(["--jarvis-root", self.root] + list(argv), runner=runner)
        return code, out.getvalue() + err.getvalue()


class StructureTest(Base):
    def test_caso_bem_formado_nao_tem_problema(self):
        self.assertEqual(ev.validate(self.layout, self.case(), {}), [])

    def test_problemas_de_estrutura_sao_apontados(self):
        bad = {"sem-fixture": case_json(fixture="nope"),
               "sem-agente": case_json(target="ghost"),
               "avaliador-desconhecido": case_json(graders=[{"type": "magic"}]),
               "regex-invalida": case_json(graders=[{"type": "regex", "pattern": "("}]),
               "sem-payload": case_json(payload=" "),
               "conjunto-invalido": case_json(set="smoke"),
               "watch-vazio": case_json(watch=["skills/none/*.md"]),
               "avaliador-de-etapa": case_json(graders=[{"type": "stage_status", "expect": "done"}])}
        for name, text in bad.items():
            write(os.path.join(self.root, "evals", "agents", name, "case.json"), text)
        for name in bad:
            self.assertTrue(ev.validate(self.layout, self.case(name), {}), name)
        write(os.path.join(self.root, "evals", "agents", "quebrado", "case.json"), "{not json")
        self.assertIn("unreadable", ev.validate(self.layout, self.case("quebrado"), {})[0])

    def test_id_repetido_em_duas_suites_reprova(self):
        write(os.path.join(self.root, "evals", "other", "finds-zero", "case.json"), case_json())
        seen, problems = {}, []
        for case in ev.discover(self.layout):
            problems += ev.validate(self.layout, case, seen)
        self.assertTrue(any("id repeated" in p for p in problems))

    def test_fixtures_e_results_nao_sao_casos(self):
        write(os.path.join(self.root, "evals", "fixtures", "shop", "repo", "case.json"), "{}")
        write(os.path.join(self.root, "evals", "results", "x", "case.json"), "{}")
        self.assertEqual([c["id"] for c in ev.discover(self.layout)], ["finds-zero"])

    def test_check_do_cli(self):
        code, out = self.main("check")
        self.assertEqual(code, 0, out)
        self.assertIn("result=PASS cases=1", out)
        write(os.path.join(self.case_dir, "case.json"), case_json(kind="other"))
        code, out = self.main("check")
        self.assertEqual(code, 1)
        self.assertIn("result=FAIL", out)

    def test_os_casos_do_repositorio_estao_bem_formados(self):
        layout, seen = ev.Layout(), {}
        cases = ev.discover(layout)
        self.assertTrue(cases, "evals/ sem casos")
        for case in cases:
            self.assertEqual(ev.validate(layout, case, seen), [], case["id"])


class HashTest(Base):
    def test_muda_com_o_agente_com_o_caso_e_com_a_fixture(self):
        before = ev.case_hash(self.layout, self.case())
        write(os.path.join(self.root, "agents", "tools", "reviewer.md"), AGENT + "\nOne more rule.\n")
        after_agent = ev.case_hash(self.layout, self.case())
        self.assertNotEqual(before, after_agent)
        write(os.path.join(self.root, "evals", "fixtures", "shop", "repo", "README.md"), "# shop 2\n")
        after_fixture = ev.case_hash(self.layout, self.case())
        self.assertNotEqual(after_agent, after_fixture)
        write(os.path.join(self.case_dir, "case.json"), case_json(trials=3))
        self.assertNotEqual(after_fixture, ev.case_hash(self.layout, self.case()))

    def test_bump_de_versao_num_arquivo_observado_nao_muda(self):
        write(os.path.join(self.case_dir, "case.json"), case_json(watch=["skills/demo/SKILL.md"]))
        before = ev.case_hash(self.layout, self.case())
        skill = os.path.join(self.root, "skills", "demo", "SKILL.md")
        with open(skill, encoding="utf-8") as f:
            text = f.read()
        write(skill, text.replace("9.9", "10.0"))
        self.assertEqual(before, ev.case_hash(self.layout, self.case()))
        write(skill, text.replace("Body.", "Another body."))
        self.assertNotEqual(before, ev.case_hash(self.layout, self.case()))

    def test_fim_de_linha_nao_muda(self):
        before = ev.case_hash(self.layout, self.case())
        path = os.path.join(self.root, "agents", "tools", "reviewer.md")
        with open(path, "wb") as f:
            f.write(AGENT.replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual(before, ev.case_hash(self.layout, self.case()))

    def test_gatilho_depende_so_da_descricao_das_skills(self):
        d = os.path.join(self.root, "evals", "trigger", "fires-demo")
        write(os.path.join(d, "prompt.md"), "---\nmax_turns: 3\n---\n\nRun the demo.\n")
        write(os.path.join(d, "graders", "fired.md"), "---\ntype: tool_used\ntool: Skill\n---\n")
        case = self.case("fires-demo")
        self.assertEqual((case["kind"], case["suite"]), ("trigger", "trigger"))
        self.assertEqual(ev.validate(self.layout, case, {}), [])
        before = ev.case_hash(self.layout, case)
        skill = os.path.join(self.root, "skills", "demo", "SKILL.md")
        with open(skill, encoding="utf-8") as f:
            text = f.read()
        write(skill, text.replace("Body.", "Another body."))
        self.assertEqual(before, ev.case_hash(self.layout, case))
        write(skill, text.replace("Does the demo.", "Does something else."))
        self.assertNotEqual(before, ev.case_hash(self.layout, case))


class GradersTest(Base):
    def test_blocos_de_achado_em_ingles_e_portugues(self):
        blocks = ev.finding_blocks(REPORT_FIX)
        self.assertEqual([(b["file"], b["line"], b["level"]) for b in blocks],
                         [("app/calc.py", 7, "High"), ("app/calc.py", 3, "Low")])
        pt = "## Alto\n### src/a.py:10\n[🔴 Alto] Segurança\n**Problema:** x\n\n## Médio\n### src/b.py:2\n[🟡 Médio] DRY\n"
        self.assertEqual([(b["file"], b["level"]) for b in ev.finding_blocks(pt)], [("src/a.py", "High"), ("src/b.py", "Medium")])
        self.assertEqual(ev.finding_blocks(REPORT_OK), [])

    def test_finding_exige_arquivo_linha_nivel_e_padrao(self):
        out, box, case = {"text": REPORT_FIX}, {"repo": self.tmp}, {}
        g = {"type": "finding", "file": "app/calc.py", "lines": [7, 7], "levels": ["High"], "pattern": "zero"}
        self.assertTrue(ev.grade(g, out, box, case)[0])
        self.assertTrue(ev.grade(dict(g, lines=[9, 9]), out, box, case)[0], "a folga padrão é de 2 linhas")
        self.assertFalse(ev.grade(dict(g, lines=[20, 22]), out, box, case)[0])
        self.assertFalse(ev.grade(dict(g, levels=["Medium"]), out, box, case)[0])
        self.assertFalse(ev.grade(dict(g, pattern="injection"), out, box, case)[0])
        self.assertFalse(ev.grade(dict(g, file="app/other.py"), out, box, case)[0])

    def test_max_findings_conta_so_os_niveis_pedidos(self):
        g = {"type": "max_findings", "levels": ["High", "Medium"], "max": 0}
        self.assertFalse(ev.grade(g, {"text": REPORT_FIX}, {}, {})[0])
        self.assertTrue(ev.grade(g, {"text": REPORT_OK}, {}, {})[0])
        self.assertTrue(ev.grade(dict(g, levels=["Medium"]), {"text": REPORT_FIX}, {}, {})[0])

    def test_regex_contem_nao_contem_e_contagem(self):
        out = {"text": "| a | ✅ Met |\n| b | ❌ Not met |\n"}
        self.assertTrue(ev.grade({"type": "regex", "pattern": "not met", "flags": "i"}, out, {}, {})[0])
        self.assertFalse(ev.grade({"type": "regex", "pattern": "not met"}, out, {}, {})[0])
        self.assertFalse(ev.grade({"type": "regex", "pattern": "❌", "match": "not_contains"}, out, {}, {})[0])
        self.assertTrue(ev.grade({"type": "regex", "pattern": r"^\|", "flags": "m", "match": "count:2"}, out, {}, {})[0])

    def test_regex_sobre_arquivo_do_repositorio_e_file_exists(self):
        box = {"repo": os.path.join(self.root, "evals", "fixtures", "shop", "repo")}
        self.assertTrue(ev.grade({"type": "regex", "pattern": "def total", "target": "file:app/calc.py"}, {}, box, {})[0])
        self.assertFalse(ev.grade({"type": "regex", "pattern": "x", "target": "file:app/missing.py"}, {}, box, {})[0])
        self.assertTrue(ev.grade({"type": "file_exists", "path": "app/*.py"}, {}, box, {})[0])
        self.assertTrue(ev.grade({"type": "file_exists", "path": "docs/*.md", "exists": False}, {}, box, {})[0])

    def test_juiz_precisa_do_veredito_na_ultima_linha(self):
        g = {"type": "llm", "rubric": "PASS if polite."}
        self.assertTrue(ev.grade(g, {"text": "hi"}, {}, {}, judge=lambda p: "It is polite.\nVERDICT: PASS")[0])
        self.assertFalse(ev.grade(g, {"text": "hi"}, {}, {}, judge=lambda p: "VERDICT: PASS\nbut then\nVERDICT: FAIL")[0])
        self.assertFalse(ev.grade(g, {"text": "hi"}, {}, {}, judge=lambda p: "looks fine")[0])
        self.assertFalse(ev.grade(g, {"text": "hi"}, {}, {})[0])


class SandboxTest(Base):
    def test_fixture_vira_commit_base_e_overlay_vira_o_commit_revisado(self):
        work = os.path.join(self.tmp, "work")
        os.makedirs(work)
        box = ev.materialize(self.layout, self.case(), work)
        self.assertEqual(os.path.basename(box["repo"]), "shop")
        self.assertNotEqual(box["base"], box["head"])
        names = ev.git(box["repo"], "diff", "--name-only", box["range"])
        self.assertEqual(names, "app/calc.py")
        self.assertEqual(ev.git(box["repo"], "status", "--porcelain"), "")
        self.assertEqual(ev.git(box["repo"], "rev-parse", "--abbrev-ref", "HEAD"), "feature/change")
        other = os.path.join(self.tmp, "work2")
        os.makedirs(other)
        self.assertEqual(ev.materialize(self.layout, self.case(), other)["head"], box["head"], "o hash do commit é reprodutível")

    def test_delete_remove_arquivo_no_commit_revisado(self):
        write(os.path.join(self.case_dir, "case.json"), case_json(delete=["README.md"]))
        work = os.path.join(self.tmp, "work")
        os.makedirs(work)
        box = ev.materialize(self.layout, self.case(), work)
        self.assertFalse(os.path.exists(os.path.join(box["repo"], "README.md")))
        self.assertIn("README.md", ev.git(box["repo"], "diff", "--name-only", box["range"]))


class RunTest(Base):
    def test_prompt_leva_o_corpo_do_agente_e_o_payload_renderizado(self):
        result = ev.run_case(self.layout, self.case(), self.opts())
        self.assertTrue(result["passed"], result)
        self.assertEqual((result["ran"], result["pass_rate"], result["cost_usd"]), (2, 1.0, 0.5))
        prompt = self.calls[0]["prompt"]
        self.assertIn("# Reviewer", prompt)
        self.assertNotIn("model: opus", prompt)
        self.assertNotIn("{range}", prompt)
        self.assertIn("- Tests: unittest.", prompt)
        self.assertRegex(prompt, r"Range: [0-9a-f]{12}\.\.[0-9a-f]{12} in ")
        self.assertEqual(self.calls[0]["role"], "reviewer")
        self.assertEqual(self.calls[0]["cfg"]["agents"]["tools"]["claude"]["models"]["reviewer"], "opus")

    def test_modelo_configurado_pela_pessoa_vence_o_do_agente(self):
        cfg = {"agents": {"tools": {"claude": {"models": {"default": "sonnet"}}}}}
        ev.run_case(self.layout, self.case(), self.opts(cfg=cfg))
        self.assertEqual(self.calls[0]["cfg"]["agents"]["tools"]["claude"]["models"]["reviewer"], "sonnet")
        self.calls.clear()
        ev.run_case(self.layout, self.case(), self.opts(tool="codex"))
        self.assertEqual(self.calls[0]["cfg"], {})

    def test_uma_tentativa_reprovada_reprova_o_caso(self):
        answers = iter([REPORT_FIX, REPORT_OK])
        result = ev.run_case(self.layout, self.case(), self.opts(self.runner(lambda: next(answers))))
        self.assertFalse(result["passed"])
        self.assertEqual(result["pass_rate"], 0.5)
        failed = [g for g in result["trials"][1]["graders"] if not g["passed"]]
        self.assertEqual(len(failed), 2)

    def test_min_pass_rate_do_caso(self):
        write(os.path.join(self.case_dir, "case.json"), case_json(min_pass_rate=0.5))
        answers = iter([REPORT_FIX, REPORT_OK])
        self.assertTrue(ev.run_case(self.layout, self.case(), self.opts(self.runner(lambda: next(answers))))["passed"])

    def test_tentativa_que_nao_rodou_nao_e_veredito(self):
        result = ev.run_case(self.layout, self.case(), self.opts(self.runner("", ok=False, limit=True)))
        self.assertEqual((result["ran"], result["errors"], result["complete"], result["passed"]), (0, 2, False, False))
        self.assertEqual(result["trials"][0]["error"], "usage limit")
        ev.record(self.layout, [result], "claude")
        self.assertEqual(ev.load_ledger(self.layout)["cases"], {})

    def test_teto_de_custo_para_de_iniciar_tentativas(self):
        result = ev.run_case(self.layout, self.case(), self.opts(max_cost=0.2))
        self.assertEqual((len(result["trials"]), result["complete"]), (1, False))

    def test_sandbox_de_tentativa_reprovada_e_mantido_com_a_saida(self):
        result = ev.run_case(self.layout, self.case(), self.opts(self.runner(REPORT_OK), keep_failed=True, trials=1))
        kept = result["trials"][0]["sandbox"]
        self.addCleanup(shutil.rmtree, kept, True)
        with open(os.path.join(kept, "output.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), REPORT_OK)


class CompareTest(Base):
    """Mesmos casos em vários modelos: o modelo em uso sempre roda, nada vai para o ledger, a sugestão nunca é aplicada."""

    COST = {"opus": 0.9, "sonnet": 0.3, "haiku": 0.1}

    def setUp(self):
        super().setUp()
        other = os.path.join(self.root, "evals", "agents", "finds-zero-2")
        write(os.path.join(other, "case.json"), case_json(trials=3))
        write(os.path.join(other, "overlay", "app", "calc.py"), "def mean(xs):\n    return sum(xs) / len(xs)\n")
        write(os.path.join(self.case_dir, "case.json"), case_json(trials=3))

    def model_runner(self, weak=("haiku",)):
        def run(tool, prompt, **kwargs):
            model = (((kwargs.get("cfg") or {}).get("agents") or {}).get("tools") or {}).get(tool, {}).get("models", {}).get(kwargs.get("role"))
            self.calls.append({"model": model, "role": kwargs.get("role")})
            return {"tool": tool, "ok": True, "exit": 0, "text": REPORT_OK if model in weak else REPORT_FIX,
                    "usage": {"cost_usd": self.COST.get(model, 0.5)}, "limit": False, "timeout": False, "seconds": 2.0, "stderr": ""}
        return run

    def compare(self, *extra, runner=None):
        with mock.patch.object(ev, "user_config", return_value={}):
            return self.main("compare", "--models", "sonnet,haiku", "--max-cost-usd", "100", *extra,
                             runner=runner or self.model_runner())

    def test_roda_o_modelo_em_uso_e_sugere_o_mais_barato_que_mede_igual(self):
        code, out = self.compare()
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted({c["model"] for c in self.calls}), ["haiku", "opus", "sonnet"])  # opus = frontmatter
        self.assertIn("reviewer: sonnet measured at least as well as opus for 67% less per trial", out)
        with open(re.search(r"report=(\S+)", out).group(1), encoding="utf-8") as f:
            report = json.load(f)
        rows = {r["model"]: r for r in report["rows"]}
        self.assertTrue(rows["opus"]["baseline"])
        self.assertEqual((rows["haiku"]["pass_rate"], rows["haiku"]["found_rate"]), (0.0, 0.0))
        self.assertEqual((rows["sonnet"]["cases"], rows["sonnet"]["trials"]), (2, 6))
        self.assertEqual(ev.load_ledger(self.layout)["cases"], {})

    def test_modelo_mais_barato_pior_nao_e_sugerido(self):
        code, out = self.compare(runner=self.model_runner(weak=("haiku", "sonnet")))
        self.assertIn("reviewer: keep opus: no cheaper model measured as well", out)

    def test_poucos_casos_ou_tentativas_nao_sugerem(self):
        _, out = self.compare("--case", "finds-zero")
        self.assertIn("not enough evidence", out)
        _, out = self.compare("--trials", "1")
        self.assertIn("not enough evidence", out)

    def test_modelo_configurado_pela_pessoa_e_a_base(self):
        cfg = {"agents": {"tools": {"claude": {"models": {"reviewer": "sonnet"}}}}}
        with mock.patch.object(ev, "user_config", return_value=cfg):
            code, out = self.main("compare", "--models", "haiku", "--max-cost-usd", "100", runner=self.model_runner())
        self.assertEqual(sorted({c["model"] for c in self.calls}), ["haiku", "sonnet"])
        self.assertIn("sonnet*", out)

    def test_teto_de_custo_obrigatorio_e_respeitado(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            ev.main(["--jarvis-root", self.root, "compare", "--models", "haiku"])
        with mock.patch.object(ev, "user_config", return_value={}):
            code, out = self.main("compare", "--models", "sonnet,haiku", "--max-cost-usd", "1", runner=self.model_runner())
        self.assertEqual(code, 2)
        self.assertIn("result=PARTIAL", out)

    def test_with_model_nao_mexe_no_original_nem_no_juiz(self):
        cfg = {"agents": {"tools": {"claude": {"models": {"judge": "opus"}}}}}
        forced = ev.with_model(cfg, "claude", "reviewer", "haiku")
        self.assertEqual(forced["agents"]["tools"]["claude"]["models"], {"judge": "opus", "reviewer": "haiku"})
        self.assertNotIn("reviewer", cfg["agents"]["tools"]["claude"]["models"])
        self.assertEqual(ev.with_model(cfg, "claude", "reviewer", ev.DEFAULT_MODEL), cfg)


class SeedTest(Base):
    """Sementes compartilhadas: código no commit sob revisão, artefatos com placeholders depois do commit, empresa de
    sandbox durante o agente e o alvo artifact: dos avaliadores."""

    def setUp(self):
        super().setUp()
        seeds = os.path.join(self.root, "evals", "seeds")
        write(os.path.join(seeds, "base", "overlay", "app", "cancel.py"), "def cancel():\n    return 1\n")
        write(os.path.join(seeds, "base", "artifacts", "Plan", "EV-1", "tasks.md"), "**Hash**: {head}\n")
        write(os.path.join(seeds, "done", "artifacts", "Plan", "EV-1", "tasks.md"), "**Hash**: {head} (done)\n")
        write(os.path.join(seeds, "done", "artifacts", "Plan", "EV-1", "gate-log.jsonl"), '{"content": "{content}"}\n')
        self.case_dir = os.path.join(self.root, "evals", "agents", "seeded")
        write(os.path.join(self.case_dir, "case.json"), case_json(
            seed=["base", "done"], company=True,
            graders=[{"type": "regex", "target": "artifact:Plan/{key}/tasks*.md", "pattern": "done"},
                     {"type": "gate", "script": "validate_state.py", "args": ["{key}"], "exit": 0}]))
        write(os.path.join(self.case_dir, "overlay", "app", "calc.py"), "def total(xs):\n    return sum(xs) + 0\n")

    def test_sementes_viram_codigo_e_artefatos_renderizados(self):
        case = self.case("seeded")
        self.assertEqual(ev.validate(self.layout, case), [])
        work = tempfile.mkdtemp(prefix="jarvis-seed-")
        self.addCleanup(shutil.rmtree, work, True)
        box = ev.materialize(self.layout, case, work)
        self.assertTrue(os.path.isfile(os.path.join(box["repo"], "app", "cancel.py")))
        changed = ev.git(box["repo"], "diff", "--name-only", "HEAD^", "HEAD").split()
        self.assertEqual(sorted(changed), ["app/calc.py", "app/cancel.py"])
        plan = os.path.join(box["artifacts"], "shop", "Plan", "EV-1")
        with open(os.path.join(plan, "tasks.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), f"**Hash**: {box['head']} (done)\n")
        with open(os.path.join(plan, "gate-log.jsonl"), encoding="utf-8") as f:
            content = json.load(f)["content"]
        self.assertRegex(content, r"^[0-9a-f]{40}$")

    def test_bytecode_nao_entra_no_commit_nem_suja_a_arvore(self):
        write(os.path.join(self.root, "evals", "fixtures", "shop", "repo", "app", "__pycache__", "calc.cpython-311.pyc"), "x")
        work = tempfile.mkdtemp(prefix="jarvis-seed-")
        self.addCleanup(shutil.rmtree, work, True)
        box = ev.materialize(self.layout, self.case("seeded"), work)
        self.assertNotIn("__pycache__", ev.git(box["repo"], "ls-files"))
        write(os.path.join(box["repo"], "app", "__pycache__", "calc.cpython-311.pyc"), "y")
        self.assertEqual(ev.git(box["repo"], "status", "--porcelain"), "")

    def test_agente_roda_com_a_empresa_de_sandbox_e_o_alvo_artifact_le_a_ultima_versao(self):
        import jarvis_company
        seen = {}

        def run(tool, prompt, **kwargs):
            seen["config"] = os.environ.get(jarvis_company.ENV_CONFIG)
            seen["dirs"] = kwargs.get("dirs")
            with open(seen["config"], encoding="utf-8") as f:
                seen["company"] = json.load(f)["companies"][0]
            return {"tool": tool, "ok": True, "exit": 0, "text": "done", "usage": {"cost_usd": 0.1}, "limit": False,
                    "timeout": False, "seconds": 1.0, "stderr": ""}
        result = ev.run_case(self.layout, self.case("seeded"), self.opts(run, trials=1, script=lambda argv, box: (0, "")))
        self.assertTrue(result["passed"], result)
        company = seen["company"]
        self.assertEqual(company["id"], ev.COMPANY)
        self.assertIn(company["artifacts"]["dir"], seen["dirs"])
        self.assertNotEqual(os.environ.get(jarvis_company.ENV_CONFIG), seen["config"])

    def test_semente_que_nao_existe_e_problema_do_caso(self):
        write(os.path.join(self.case_dir, "case.json"), case_json(seed="missing", company="yes"))
        problems = ev.validate(self.layout, self.case("seeded"))
        self.assertIn("seed: evals/seeds/missing/ is missing", problems)
        self.assertIn("company: true or false", problems)


class LedgerTest(Base):
    def test_gate_exige_passe_valido_de_cada_caso_de_regressao(self):
        self.assertEqual([s for _, s in ev.gate_problems(self.layout)], ["NEW"])
        ev.record(self.layout, [ev.run_case(self.layout, self.case(), self.opts())], "claude")
        self.assertEqual(ev.gate_problems(self.layout), [])
        entry = ev.load_ledger(self.layout)["cases"]["finds-zero"]
        self.assertEqual((entry["passed"], entry["trials"], entry["version"], entry["tool"]), (True, 2, "9.9", "claude"))
        write(os.path.join(self.root, "agents", "tools", "reviewer.md"), AGENT + "\nChanged.\n")
        self.assertEqual([s for _, s in ev.gate_problems(self.layout)], ["STALE"])
        ev.record(self.layout, [ev.run_case(self.layout, self.case(), self.opts(self.runner(REPORT_OK)))], "claude")
        self.assertEqual([s for _, s in ev.gate_problems(self.layout)], ["FAIL"])

    def test_caso_de_capacidade_nao_segura_o_gate(self):
        write(os.path.join(self.case_dir, "case.json"), case_json(set="capability"))
        self.assertEqual(ev.gate_problems(self.layout), [])

    def test_passe_com_menos_tentativas_que_o_caso_pede_nao_vale(self):
        smoke = ev.run_case(self.layout, self.case(), self.opts(trials=1))
        self.assertTrue(smoke["passed"])
        self.assertFalse(smoke["full"])
        ev.record(self.layout, [smoke], "claude")
        self.assertEqual([s for _, s in ev.gate_problems(self.layout)], ["NEW"])
        ev.record(self.layout, [ev.run_case(self.layout, self.case(), self.opts(self.runner(REPORT_OK), trials=1))], "claude")
        self.assertEqual([s for _, s in ev.gate_problems(self.layout)], ["FAIL"], "uma reprovação vale com qualquer número de tentativas")

    def test_cli_run_gate_e_stale(self):
        code, out = self.main("gate")
        self.assertEqual(code, 1)
        self.assertIn("NEW   finds-zero", out)
        code, out = self.main("run", runner=self.runner())
        self.assertEqual(code, 0, out)
        self.assertIn("result=PASS cases=1 passed=1", out)
        self.assertEqual(self.main("gate")[0], 0)
        runs = os.listdir(os.path.join(self.root, ".stats", "evals", "runs"))
        self.assertEqual(len(runs), 1)
        before = len(self.calls)
        code, out = self.main("run", "--stale", runner=self.runner())
        self.assertEqual((code, len(self.calls)), (0, before), out)
        self.assertIn("nothing selected", out)

    def test_cli_run_reprova_com_1_e_parcial_com_2(self):
        code, out = self.main("run", runner=self.runner(REPORT_OK))
        self.assertEqual(code, 1, out)
        self.assertIn("result=FAIL", out)
        self.assertIn("trial 1: finding - no finding at app/calc.py", out)
        for kept in re.findall(r"sandbox kept in (\S+)", out):
            shutil.rmtree(kept, True)
        code, out = self.main("run", runner=self.runner("", ok=False, timeout=True))
        self.assertEqual(code, 2, out)
        self.assertIn("did not run - time limit", out)

    def test_cli_run_recusa_caso_malformado_e_ferramenta_desconhecida(self):
        self.assertEqual(self.main("run", "--tool", "nope", runner=self.runner())[0], 3)
        write(os.path.join(self.case_dir, "case.json"), case_json(target="ghost"))
        self.assertEqual(self.main("run", runner=self.runner())[0], 3)
        self.assertEqual(self.calls, [])

    def test_selecao_por_suite_e_por_caso(self):
        write(os.path.join(self.root, "evals", "other", "second", "case.json"), case_json(set="capability"))
        code, out = self.main("run", "--suite", "other", "--trials", "1", runner=self.runner())
        self.assertEqual(code, 0, out)
        self.assertIn("cases=1", out)
        self.assertIn("second", out)
        code, out = self.main("run", "--case", "finds-*", "--trials", "1", runner=self.runner())
        self.assertIn("finds-zero", out)
        self.assertNotIn("second ", out)


class CandidatesTest(Base):
    def setUp(self):
        super().setUp()
        self.project = os.path.join(self.tmp, "artifacts", "Shop")
        write(os.path.join(self.project, "lessons.json"), json.dumps({"lessons": [
            {"id": "L-001", "key": "k1", "signal": "review_finding", "text": "Every listing handles the empty return of the repository",
             "features": ["NN-1", "NN-7"], "evidence": ["R1-01"], "recurrence": 2},
            {"id": "L-002", "key": "k2", "signal": "spec_precision_gap", "text": "State the rounding of every monetary value",
             "features": ["NN-2"], "evidence": ["AC-3"], "recurrence": 1}]}))
        write(os.path.join(self.project, "Plan", "NN-1", "sdlc", "result.json"), json.dumps({
            "key": "NN-1", "company": "acme", "status": "FAILED", "stop": "gate-red",
            "error": "validate_state.py: no red run for T3", "limit": False,
            "stages": [{"name": "tasks", "status": "done", "attempts": 2, "tool": "codex", "gate": {"command": "validate_tasks.py NN-1 --checkpoint"}},
                       {"name": "execute", "status": "failed", "attempts": 3, "tool": "codex"},
                       {"name": "specify", "status": "done", "attempts": 1}],
            "review": {"rounds": [{"round": 1, "blocking": 1, "findings": [{"level": "High", "title": "Token in the log"}]}]}}))

    def test_sinais_da_feature_viram_candidatos_com_alvo(self):
        found = ev.collect_candidates(self.project, "NN-1", "9.9", "acme")
        by = {c["signal"]: c for c in found}
        self.assertEqual(sorted(by), ["gate_retry", "pr_review_finding", "review_finding", "sdlc_failed"])
        self.assertEqual(by["review_finding"]["targets"], ["execute", "feature-code-reviewer"])
        self.assertEqual(by["sdlc_failed"]["targets"], ["execute"])
        self.assertEqual(by["gate_retry"]["targets"], ["tasks"])
        self.assertEqual((by["sdlc_failed"]["project"], by["sdlc_failed"]["company"], by["sdlc_failed"]["jarvis_version"]), ("Shop", "acme", "9.9"))

    def test_capture_nao_duplica_e_limite_de_uso_nao_e_candidato(self):
        self.assertEqual(ev.capture(self.project, "NN-1"), (4, 4))
        self.assertEqual(ev.capture(self.project, "NN-1"), (0, 4))
        self.assertEqual(ev.capture(self.project, "NN-2"), (1, 5))
        self.assertEqual(len(ev.read_candidates(self.project)), 5)
        path = os.path.join(self.project, "Plan", "NN-1", "sdlc", "result.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["limit"] = True
        write(path, json.dumps(data))
        self.assertNotIn("sdlc_failed", [c["signal"] for c in ev.collect_candidates(self.project, "NN-1")])

    def test_feature_sem_sinal_nao_gera_arquivo(self):
        self.assertEqual(ev.capture(self.project, "NN-99"), (0, 0))
        self.assertFalse(os.path.exists(os.path.join(self.project, "evals")))
        self.assertEqual(ev.capture_quietly(os.path.join(self.tmp, "missing"), "NN-1"), (0, 0))


class TriggerTest(Base):
    def setUp(self):
        super().setUp()
        for name in ("fires-demo", "fires-none"):
            d = os.path.join(self.root, "evals", "trigger", name)
            write(os.path.join(d, "prompt.md"), "---\nmax_turns: 3\n---\n\nRun the demo.\n")
            write(os.path.join(d, "graders", "fired.md"), "---\ntype: tool_used\ntool: Skill\n---\n")
        write(os.path.join(self.root, "evals", "trigger", "fires-demo", "set"), "regression\n")
        self.cases = [c for c in ev.discover(self.layout) if c["kind"] == "trigger"]

    def fake(self, payload, code=0):
        def run(cmd, **kwargs):
            self.calls.append(cmd)
            if payload is not None:
                write(cmd[cmd.index("--json") + 1], json.dumps(payload))
            return subprocess.CompletedProcess(cmd, code, "", "boom")
        return run

    def test_pontuacao_do_runner_da_ferramenta_vira_resultado(self):
        payload = {"schemaVersion": 1, "costUsd": 0.4, "cases": [{"name": "fires-demo", "aggregates": {"score": 1}},
                                                                 {"name": "fires-none", "aggregates": {"score": 0.67}}]}
        results = ev.run_trigger(self.layout, self.cases, self.opts(trials=3), runner=self.fake(payload))
        by = {r["id"]: r for r in results}
        self.assertEqual((by["fires-demo"]["passed"], by["fires-demo"]["set"]), (True, "regression"))
        self.assertEqual((by["fires-none"]["passed"], by["fires-none"]["pass_rate"]), (False, 0.67))
        cmd = self.calls[0]
        self.assertEqual(cmd[1:4], ["plugin", "eval", self.layout.root])
        self.assertIn("--no-publish", cmd)
        self.assertEqual(cmd[cmd.index("--runs") + 1], "3")
        ev.record(self.layout, results, "claude")
        self.assertEqual(ev.gate_problems(self.layout, self.cases), [])

    def test_sem_resultado_legivel_ou_fora_do_claude_code_nao_e_veredito(self):
        results = ev.run_trigger(self.layout, self.cases, self.opts(), runner=self.fake(None, code=1))
        self.assertTrue(all(not r["complete"] and "no readable result" in r["trials"][0]["error"] for r in results))
        results = ev.run_trigger(self.layout, self.cases, self.opts(tool="codex"), runner=self.fake({}))
        self.assertTrue(all(not r["complete"] and "only with Claude Code" in r["trials"][0]["error"] for r in results))
        self.assertEqual(len(self.calls), 1)
        payload = {"cases": [{"name": "fires-demo", "aggregates": {"score": 1}}]}
        by = {r["id"]: r for r in ev.run_trigger(self.layout, self.cases, self.opts(), runner=self.fake(payload))}
        self.assertFalse(by["fires-none"]["complete"])

    def test_resultado_aninhado_do_runner(self):
        scores, cost = ev.parse_trigger({"result": {"cases": [{"name": "a", "aggregates": {"score": 0.5}}], "costUsd": 1}})
        self.assertEqual(scores, {"a": 0.5})


class StageTest(Base):
    """Uma etapa pelo mesmo caminho de um card: prompt do contrato, stage.json e gate - com ferramenta e gate falsos."""

    def setUp(self):
        super().setUp()
        self.stage_dir = os.path.join(self.root, "evals", "stages", "specify-done")
        write(os.path.join(self.stage_dir, "case.json"), json.dumps({
            "kind": "stage", "target": "specify", "fixture": "shop", "set": "regression", "trials": 1, "key": "EV-7",
            "context": "## The card\n\nCancel an order in {root}.",
            "graders": [{"type": "stage_status", "expect": "done"}, {"type": "max_attempts", "max": 1}]}))
        self.gates = []

    def stage_runner(self, status="done", **extra):
        def run(tool, prompt, **kwargs):
            self.calls.append({"prompt": prompt, **kwargs})
            path = re.search(r"`([^`\n]*stage\.json)`", prompt).group(1)
            write(path, json.dumps(dict({"status": status, "summary": "spec written"}, **extra)))
            return {"tool": tool, "ok": True, "exit": 0, "text": "ok", "usage": {"cost_usd": 0.1}, "limit": False,
                    "timeout": False, "seconds": 1.0, "stderr": "", "reduced": []}
        return run

    def gate(self, code=0):
        def run(argv, ctx):
            self.gates.append((argv, ctx.company, os.path.basename(ctx.root), ctx.offline))
            return code, "gate output"
        return run

    def test_etapa_concluida_com_gate_verde(self):
        result = ev.run_case(self.layout, self.case("specify-done"), self.opts(self.stage_runner(), gate=self.gate()))
        self.assertTrue(result["passed"], result)
        prompt = self.calls[0]["prompt"]
        self.assertIn("stage specify of the card EV-7", prompt)
        self.assertIn("## The card", prompt)
        self.assertNotIn("{root}", prompt)
        argv, company, project, offline = self.gates[0]
        self.assertEqual((argv[0], company, project, offline), ("validate_spec.py", "evals", "shop", True))
        self.assertIn("EV-7", argv)

    def test_gate_vermelho_gasta_tentativas_e_reprova(self):
        result = ev.run_case(self.layout, self.case("specify-done"), self.opts(self.stage_runner(), gate=self.gate(1)))
        self.assertFalse(result["passed"])
        evidence = {g["name"]: g["evidence"] for g in result["trials"][0]["graders"]}
        self.assertEqual(evidence["stage_status"], "status=failed stop=gate-red")
        self.assertGreater(len(self.calls), 1, "o gate vermelho devolve a etapa para a ferramenta")

    def test_caso_que_espera_pergunta_a_uma_pessoa(self):
        with open(os.path.join(self.stage_dir, "case.json"), encoding="utf-8") as f:
            data = json.load(f)
        data["graders"] = [{"type": "stage_status", "expect": "needs_input", "stop": "ambiguous-requirement"}]
        write(os.path.join(self.stage_dir, "case.json"), json.dumps(data))
        runner = self.stage_runner("needs_input", question={"text": "Which rounding?", "options": ["up", "down"], "stop": "ambiguous-requirement"})
        self.assertTrue(ev.run_case(self.layout, self.case("specify-done"), self.opts(runner, gate=self.gate()))["passed"])
        self.assertEqual(self.gates, [])

    def test_configuracao_da_pessoa_volta_ao_fim(self):
        import jarvis_company
        before = os.environ.get(jarvis_company.ENV_CONFIG)
        ev.run_case(self.layout, self.case("specify-done"), self.opts(self.stage_runner(), gate=self.gate()))
        self.assertEqual(os.environ.get(jarvis_company.ENV_CONFIG), before)

    def test_bake_congela_o_estado_e_um_caso_parte_dele(self):
        target = ev.bake(self.layout, "shop", "specify", "EV-7", self.opts(self.stage_runner(), gate=self.gate()), out=lambda *_: None)
        self.assertTrue(os.path.isfile(os.path.join(target, "repo.bundle")))
        self.assertTrue(os.path.isfile(os.path.join(target, "artifacts", "Plan", "EV-7", "sdlc", "result.json")))
        self.assertEqual([g[0][0] for g in self.gates], ["validate_constitution.py", "validate_spec.py"])
        with open(os.path.join(self.stage_dir, "case.json"), encoding="utf-8") as f:
            data = json.load(f)
        data.update(target="plan", baked="specify")
        write(os.path.join(self.stage_dir, "case.json"), json.dumps(data))
        case = self.case("specify-done")
        self.assertEqual(ev.validate(self.layout, case, {}), [])
        self.assertTrue(ev.run_case(self.layout, case, self.opts(self.stage_runner(), gate=self.gate()))["passed"])
        data["baked"] = "tasks"
        write(os.path.join(self.stage_dir, "case.json"), json.dumps(data))
        self.assertIn("repo.bundle is missing", " ".join(ev.validate(self.layout, self.case("specify-done"), {})))

    def test_bake_para_quando_a_etapa_pede_uma_pessoa(self):
        runner = self.stage_runner("needs_input", question={"text": "Which rounding?", "options": [], "stop": "x"})
        with self.assertRaises(ev.EvalError) as ctx:
            ev.bake(self.layout, "shop", "specify", "EV-7", self.opts(runner, gate=self.gate()), out=lambda *_: None)
        self.assertIn("Which rounding?", str(ctx.exception))
        kept = re.search(r"kept: (.+)$", str(ctx.exception)).group(1)
        shutil.rmtree(kept, True)


class HooksTest(CandidatesTest):
    """Onde o fluxo chama a captura (push da feature, fim de um card) e o gate de versão."""

    def test_push_da_feature_registra_os_candidatos(self):
        import argparse
        import types
        from unittest import mock
        import push_feature
        args = argparse.Namespace(target="NN-1", company="acme")
        out = io.StringIO()
        with mock.patch.object(push_feature.jp, "from_args", return_value=types.SimpleNamespace(project_dir=self.project)), redirect_stdout(out):
            push_feature._eval_candidates(args)
            push_feature._eval_candidates(args)
        self.assertEqual(out.getvalue().count("eval candidates: 4 new"), 1)
        self.assertEqual(len(ev.read_candidates(self.project)), 4)
        with mock.patch.object(push_feature.jp, "from_args", side_effect=SystemExit(2)):
            push_feature._eval_candidates(args)  # um caminho que não resolve nunca derruba o push
        push_feature._eval_candidates(argparse.Namespace(target=self.project, company=None))
        self.assertEqual(len(ev.read_candidates(self.project)), 4)

    def test_fim_de_um_card_registra_os_candidatos_e_execucao_offline_nao(self):
        import sdlc_result as sr
        import sdlc_run
        for offline, expected in ((True, 0), (False, 4)):
            ctx = sdlc_run.Context("NN-1", "acme", self.tmp, os.path.join(self.project, "Plan", "NN-1", "sdlc"),
                                   offline=offline, artifacts_dir=self.project)
            orch = sdlc_run.Orchestrator(ctx, out=lambda *_: None)
            orch._finish(orch._load(), sr.FAILED, stop="gate-red", error="validate_state.py: no red run for T3")
            self.assertEqual(len(ev.read_candidates(self.project)), expected, f"offline={offline}")
        ctx.artifacts_dir = None
        self.assertEqual(sdlc_run.Orchestrator(ctx, out=lambda *_: None)._finish(orch._load(), sr.NEEDS_INPUT), 10)

    def test_bump_recusa_versao_com_eval_de_regressao_pendente(self):
        from unittest import mock
        import bump_version
        written = []
        err = io.StringIO()
        with mock.patch.object(bump_version, "apply", written.append), \
                mock.patch.object(bump_version, "evals_pending", return_value=["finds-zero (STALE)"]), \
                redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(bump_version.main(["9.9"]), 3)
            self.assertEqual(written, [])
            self.assertIn("finds-zero (STALE)", err.getvalue())
            bump_version.main(["9.9", "--skip-evals", "primeira versão dos evals"])
            self.assertEqual(written, ["9.9"])
            self.assertEqual(bump_version.main(["9.9", "--skip-evals", "  "]), 3)
        with mock.patch.object(bump_version, "apply", written.append), \
                mock.patch.object(bump_version, "evals_pending", return_value=[]), redirect_stdout(io.StringIO()):
            bump_version.main(["9.9"])
        self.assertEqual(written, ["9.9", "9.9"])

    def test_evals_pending_le_o_ledger_do_repositorio(self):
        import bump_version
        self.assertEqual(bump_version.evals_pending(self.root), ["finds-zero (NEW)"])
        layout = ev.Layout(self.root)
        ev.record(layout, [ev.run_case(layout, self.case(), self.opts())], "claude")
        self.assertEqual(bump_version.evals_pending(self.root), [])
        self.assertEqual(bump_version.evals_pending(os.path.join(self.tmp, "no-evals")), [])


if __name__ == "__main__":
    unittest.main()
