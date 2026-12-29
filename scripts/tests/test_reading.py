#!/usr/bin/env python3
"""
Testes da economia de leitura: diff_blocks.py (o diff inteiro em blocos que cabem numa saída) e
validate_state.py --reuse-digest (o que a re-verificação reaproveita do relatório anterior).

Rodar: python3 scripts/tests/test_reading.py -v   (só biblioteca padrão; precisa de git)
"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
import diff_blocks  # noqa: E402
import stats  # noqa: E402
import validate_state  # noqa: E402

HAS_GIT = shutil.which("git") is not None


def run(main, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


@unittest.skipUnless(HAS_GIT, "git not available")
class DiffBlocksTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.git("config", "core.autocrlf", "false")
        self.write("base.txt", "base\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def git(self, *a):
        return subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True, text=True,
                              encoding="utf-8").stdout

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def commit(self, files):
        for name, text in files.items():
            self.write(name, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "change")

    def blocks(self, *extra):
        code, out, _ = run(diff_blocks.main, ["HEAD~1..HEAD", "--root", self.root, *extra])
        self.assertEqual(code, 0, out)
        return out

    def show(self, n, *extra):
        code, out, err = run(diff_blocks.main, ["HEAD~1..HEAD", "--root", self.root, "--show", str(n), *extra])
        self.assertEqual(code, 0, err)
        return out

    def count(self, plan):
        return sum(1 for ln in plan.splitlines() if ln.startswith("block "))

    def test_diff_pequeno_cabe_num_bloco_e_e_o_git_diff_cru(self):
        self.commit({"a.py": "x = 1\n", "b.py": "y = 2\n"})
        plan = self.blocks()
        self.assertEqual(self.count(plan), 1)
        self.assertIn("Fits in one output", plan)
        self.assertEqual(self.show(1), self.git("diff", "--no-color", "HEAD~1..HEAD"))

    def test_blocos_de_arquivos_inteiros_abaixo_do_limite_e_nada_se_perde(self):
        files = {f"src/m{i:02d}.py": "".join(f"line_{i}_{j} = {j}\n" for j in range(60)) for i in range(12)}
        self.commit(files)
        plan = self.blocks("--max-chars", "3000")
        n = self.count(plan)
        self.assertGreater(n, 3)
        joined = ""
        for i in range(1, n + 1):
            part = self.show(i, "--max-chars", "3000")
            self.assertLessEqual(len(part), 3000)
            self.assertTrue(part.startswith("diff --git "))
            joined += part
        self.assertEqual(joined, self.git("diff", "--no-color", "HEAD~1..HEAD"))

    def test_arquivo_maior_que_o_limite_vira_partes_com_cabecalho(self):
        big = "".join(f"value_{j} = {j} * 2  # padding padding padding\n" for j in range(400))
        self.commit({"big.py": big})
        plan = self.blocks("--max-chars", "4000")
        n = self.count(plan)
        self.assertGreater(n, 1)
        self.assertIn("part 1/", plan)
        added = []
        for i in range(1, n + 1):
            part = self.show(i, "--max-chars", "4000")
            self.assertLessEqual(len(part), 4000)
            self.assertTrue(part.startswith("diff --git a/big.py b/big.py"))
            added += [ln for ln in part.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
        self.assertEqual(added, ["+" + ln for ln in big.splitlines()])

    def test_pathspec_filtra_os_arquivos(self):
        self.commit({"keep/a.py": "a = 1\n", "drop/b.py": "b = 2\n"})
        out = self.show(1, "--", "keep")
        self.assertIn("keep/a.py", out)
        self.assertNotIn("drop/b.py", out)
        self.assertIn("-- keep", self.blocks("--", "keep"))

    def test_bloco_inexistente_e_erro_de_uso(self):
        self.commit({"a.py": "a = 1\n"})
        code, _, err = run(diff_blocks.main, ["HEAD~1..HEAD", "--root", self.root, "--show", "5"])
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err)

    def test_diff_vazio(self):
        self.commit({"a.py": "a = 1\n"})
        out = self.blocks("--", "nada")
        self.assertIn("(empty diff)", out)

    def test_git_falha(self):
        code, _, err = run(diff_blocks.main, ["naoexiste..HEAD", "--root", self.root])
        self.assertEqual(code, 1)
        self.assertIn("git diff failed", err)


REPORT_EN = """# Export Validation

**Date**: 2026-12-01
**Spec**: `Plan/NN-1/spec.md`
**Diff range**: abc123^..def456
**Verifier**: independent subagent (author ≠ verifier)
**Verification**: full
**Verdict**: PASS
<!-- The **Verdict** line is the canonical line.
     multi-line comment -->

The narrative paragraph of the verdict, long and not reused.

---

## Task completion

| Task | Status | Notes |
| T1 | ✅ Completed | - |

---

## Spec-anchored acceptance criteria

| Criterion (WHEN X THEN Y) | Outcome defined in the spec | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| WHEN export THEN csv | csv | `tests/x.test.ts:12` - `expect(a).toBe(b)` | ✅ PASS |

---

## Discrimination Sensor

| Mutation | File:line | Description | Killed? |
| 1 | `src/x.ts:4` | inverted | ✅ Killed |

---

## Code quality

| Principle | Status |
| Minimal code | ✅ |

---

## Edge cases

- [x] empty list handled

---

## Gate Check

- **Result**: 10 passed, 0 failed, 0 skipped

---

## Fix plans (if issues are found)

### Fix 1: none

---

## Requirement Traceability Update

| Requirement | Previous status | New status |

---

## Summary

**Overall**: ✅ Ready
"""

REPORT_PT = """# Validação da exportação

**Data**: 2026-12-01
**Intervalo do diff**: abc123^..def456
**Verificação**: completa
**Veredito**: PASS

Parágrafo narrativo do veredito.

## Conclusão das tarefas

| T1 | ✅ Concluída | - |

## Critérios de aceite ancorados na spec

| QUANDO exportar ENTÃO csv | csv | `tests/x.test.ts:12` - `expect(a).toBe(b)` | ✅ PASS |

## Discrimination Sensor

| 1 | `src/x.ts:4` | invertida | ✅ Morto |

## Qualidade de código

| Código mínimo | ✅ |

## Casos de borda

- [x] lista vazia tratada

## Gate Check

- **Resultado**: 10 passaram, 0 falharam

## Planos de correção (se problemas forem encontrados)

### Correção 1: nenhuma

## Resumo

**Geral**: ✅ Pronto
"""


class ReuseDigestTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def digest(self, text, name="validation_v1.md"):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        code, out, err = run(validate_state.main, ["--reuse-digest", path])
        self.assertEqual(code, 0, err)
        return out

    def assert_kept_and_dropped(self, out, kept, dropped):
        for k in kept:
            self.assertIn(k, out)
        for d in dropped:
            self.assertNotIn(d, out)

    def test_relatorio_em_ingles(self):
        out = self.digest(REPORT_EN)
        self.assert_kept_and_dropped(out, [
            "# Export Validation", "**Diff range**: abc123^..def456", "**Verdict**: PASS", "**Verification**: full",
            "## Spec-anchored acceptance criteria", "`tests/x.test.ts:12` - `expect(a).toBe(b)`",
            "## Discrimination Sensor", "✅ Killed", "## Edge cases", "empty list handled",
            "## Gate Check", "10 passed", "## Fix plans", "### Fix 1: none",
        ], [
            "narrative paragraph", "multi-line comment", "## Task completion", "## Code quality", "Minimal code",
            "## Requirement Traceability", "## Summary", "Ready",
        ])
        last = out.strip().splitlines()[-1]
        self.assertTrue(last.startswith("reuse-digest: "))
        self.assertIn("left out (re-derived in this run): Task completion, Code quality", last)

    def test_relatorio_em_portugues(self):
        out = self.digest(REPORT_PT)
        self.assert_kept_and_dropped(out, [
            "**Intervalo do diff**: abc123^..def456", "**Veredito**: PASS", "## Critérios de aceite ancorados na spec",
            "✅ Morto", "## Casos de borda", "lista vazia tratada", "10 passaram", "### Correção 1: nenhuma",
        ], [
            "Parágrafo narrativo", "## Conclusão das tarefas", "## Qualidade de código", "## Resumo", "Pronto",
        ])

    def test_linhas_iguais_as_do_arquivo(self):
        out = self.digest(REPORT_EN)
        original = set(REPORT_EN.splitlines())
        for ln in out.strip().splitlines()[:-1]:
            if ln:
                self.assertIn(ln, original)

    def test_relatorio_inexistente(self):
        code, _, err = run(validate_state.main, ["--reuse-digest", os.path.join(self.dir, "nao.md")])
        self.assertEqual(code, 2)
        self.assertIn("report not found", err)


class GraphUsageStatsTest(unittest.TestCase):
    """stats.py records which code_graph.py command each graph query ran, by whom and in which stage."""

    def test_command_of_the_query(self):
        nav = stats.nav_class
        self.assertEqual(nav("Bash", {"command": 'python3 "$J/scripts/code_graph.py" outline a.go --root . --company x'}), ["q", "outline"])
        self.assertEqual(nav("Bash", {"command": "rtk python3 scripts/code_graph.py simbolo Foo --root ."}), ["q", "symbol"])
        self.assertEqual(nav("PowerShell", {"command": "python C:\\j\\scripts\\code_graph.py tests-for a.go --root ."}), ["q", "tests-for"])
        self.assertEqual(nav("Bash", {"command": "python3 scripts/code_graph.py structure --hash --root . | head -1"}), ["q", "structure"])
        self.assertEqual(nav("Bash", {"command": "python3 scripts/code_graph.py --help"}), ["q", "?"])
        self.assertEqual(nav("Bash", {"command": "python3 scripts/code_graph.py <query> --root ."}), ["q", "?"])
        # the script kept in a variable: the first subcommand after it
        self.assertEqual(nav("Bash", {"command": 'G="python $S/code_graph.py"; C="--root $R"; $G buscar limite $C; $G outline a.go $C'}),
                         ["q", "search"])
        self.assertEqual(nav("Bash", {"command": 'G="python $S/code_graph.py"; for t in T1 T2; do ${G} recorte FK-1 --task $t; done'}),
                         ["q", "slice"])

    def test_split_by_command_agent_and_stage(self):
        rows = [(1, "q", 360, "structure", "main"),
                (2, "r", 3600, "src/a.go", "main"),
                (3, "q", 720, "search", "main"),
                (4, "q", 360, "outline", "a1"),
                (5, "q", 360, "outline", "a1"),
                (6, "q", 36, "", "a1")]          # row cached before the command was recorded
        got = stats.summarize_reading(rows, lambda ts: "constitution" if ts < 3 else "execute",
                                      lambda o: "main" if o == "main" else "phase-batch-worker")
        gu = got["graph_usage"]
        self.assertEqual(gu["by_command"], [{"command": "outline", "calls": 2, "tokens": 200},
                                            {"command": "search", "calls": 1, "tokens": 200},
                                            {"command": "structure", "calls": 1, "tokens": 100},
                                            {"command": "?", "calls": 1, "tokens": 10}])
        self.assertEqual(gu["by_agent"], [{"agent": "phase-batch-worker", "calls": 3, "tokens": 210},
                                          {"agent": "main", "calls": 2, "tokens": 300}])
        self.assertEqual(gu["by_stage"], [{"stage": "execute", "calls": 4, "tokens": 410},
                                          {"stage": "constitution", "calls": 1, "tokens": 100}])
        self.assertEqual(got["graph"], {"calls": 5, "tokens": 510})
        self.assertEqual(got["navigation"], {"calls": 6, "tokens": 1510})   # the graph still counts in the navigation

    def test_merge_adds_up_and_accepts_a_run_without_the_counter(self):
        one = stats.summarize_reading([(1, "q", 360, "outline", "main")], lambda ts: "execute", lambda o: o)
        old = stats.summarize_reading([(1, "q", 360, "", "main")])
        del old["graph_usage"]
        merged = stats._merge_reading([one, one, old])
        self.assertEqual(merged["graph_usage"]["by_command"], [{"command": "outline", "calls": 2, "tokens": 200}])
        self.assertEqual(merged["graph"]["calls"], 3)

    def test_statistics_md_and_summary_row(self):
        lei = stats.summarize_reading([(1, "q", 360, "outline", "main"), (2, "q", 720, "search", "a1")],
                                      lambda ts: "execute", lambda o: "main" if o == "main" else "verifier")
        fixture = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "single_flow_before_multi_system.json")
        with open(fixture, encoding="utf-8") as f:
            s = json.load(f)["statistics.json"]
        s["leitura"] = lei
        md = stats.render_md(s, "en")
        self.assertIn("- Code graph by command: search 1 (~200) · outline 1 (~100)", md)
        self.assertIn("  - By agent: verifier 1 (~200) · main 1 (~100)", md)
        self.assertIn("- Grafo de código por comando: search 1", stats.render_md(s, "pt-BR"))
        row = stats._summary_task(s, "x")
        self.assertEqual(row["leitura"]["graph_usage"]["by_stage"], [{"stage": "execute", "calls": 2, "tokens": 300}])


if __name__ == "__main__":
    unittest.main()
