#!/usr/bin/env python3
"""
Testes do run_gate.py (scripts/run_gate.py): parser da tabela Gate Check
Commands, contagem de testes por runner (amostras reais de saída), execução de verdade num
diretório temporário (o próprio interpretador simula a saída de um runner), regra de contagem
que caiu (com e sem --allow-decrease), --dry-run e erros de uso.

Rodar: python3 scripts/tests/test_run_gate.py -v   (só biblioteca padrão)
"""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

# Este arquivo mora em scripts/tests/; os módulos testados, um nível acima.
SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
import run_gate  # noqa: E402

PY = f'"{sys.executable}"'  # comando cross-platform: o interpretador atual imprime o que um runner imprimiria
FINAL_RE = re.compile(r"^run_gate: level=(\w+) exit=(\S+) tests=(\S+) passed=(\S+) failed=(\S+) runner=(\S+) result=(PASS|FAIL|n/d) log=(.+)$")

# ---- amostras reais de saída dos runners

PYTEST_OUT = """============================= test session starts ==============================
platform win32 -- Python 3.12.1, pytest-8.0.0, pluggy-1.4.0
collected 7 items

tests/test_a.py ...s.F.                                                  [100%]

=================================== FAILURES ===================================
____________________________________ test_x ____________________________________
AssertionError: assert 1 == 2
=========================== short test summary info ============================
FAILED tests/test_a.py::test_x - AssertionError: assert 1 == 2
==================== 1 failed, 5 passed, 1 skipped in 0.42s ====================
"""

PYTEST_ERRORS_OUT = "==================== 2 failed, 3 passed, 1 error in 1.20s ====================\n"

JEST_OUT = """PASS src/a.test.ts
FAIL src/b.test.ts
  ● soma › falha

Test Suites: 1 failed, 1 passed, 2 total
Tests:       1 failed, 2 skipped, 1 todo, 5 passed, 9 total
Snapshots:   0 total
Time:        1.532 s
Ran all test suites.
"""

JEST_ANSI_OUT = "\x1b[1mTests:\x1b[22m       \x1b[1m\x1b[32m3 passed\x1b[39m\x1b[22m, 3 total\n"

VITEST_OUT = """ ✓ src/a.test.ts (3)
 ❯ src/b.test.ts (3)
   × falha

 Test Files  1 failed | 1 passed (2)
      Tests  1 failed | 5 passed (6)
   Start at  10:00:00
   Duration  1.20s (transform 120ms, setup 0ms, collect 80ms, tests 40ms)
"""

GO_OUT = """=== RUN   TestSum
--- PASS: TestSum (0.00s)
=== RUN   TestTable
=== RUN   TestTable/neg
    --- PASS: TestTable/neg (0.00s)
--- PASS: TestTable (0.00s)
=== RUN   TestSkip
    a_test.go:20: pulado
--- SKIP: TestSkip (0.00s)
=== RUN   TestBroken
    a_test.go:30: esperado 2, veio 3
--- FAIL: TestBroken (0.00s)
FAIL
FAIL\texample.com/m/pkg\t0.012s
"""

GO_QUIET_OUT = "ok  \texample.com/m/pkg\t0.012s\n?   \texample.com/m/cmd\t[no test files]\n"

GO_JSON_OUT = (
    '{"Time":"2026-09-30T10:00:00Z","Action":"run","Package":"example.com/m/pkg","Test":"TestSum"}\n'
    '{"Time":"2026-09-30T10:00:00Z","Action":"output","Package":"example.com/m/pkg","Test":"TestSum","Output":"--- PASS: TestSum (0.00s)\\n"}\n'
    '{"Time":"2026-09-30T10:00:00Z","Action":"pass","Package":"example.com/m/pkg","Test":"TestSum","Elapsed":0}\n'
    '{"Time":"2026-09-30T10:00:00Z","Action":"pass","Package":"example.com/m/pkg","Elapsed":0.012}\n'
)

DOTNET_OUT = """  Determining projects to restore...
  All projects are up-to-date for restore.
Test run for C:\\src\\A.Tests\\bin\\Debug\\net8.0\\A.Tests.dll (.NETCoreApp,Version=v8.0)
Microsoft (R) Test Execution Command Line Tool Version 17.9.0 (x64)
Starting test execution, please wait...
A total of 1 test files matched the specified pattern.

Passed!  - Failed:     0, Passed:    42, Skipped:     1, Total:    43, Duration: 1 s - A.Tests.dll (net8.0)
"""

DOTNET_OLD_OUT = """Starting test execution, please wait...

Total tests: 42
     Passed: 40
     Failed: 1
    Skipped: 1
 Total time: 1.2345 Seconds
"""

CARGO_OUT = """   Compiling mylib v0.1.0
    Finished test [unoptimized + debuginfo] target(s) in 1.02s
     Running unittests src/lib.rs

running 3 tests
test tests::a ... ok
test tests::b ... ok
test tests::c ... ignored

test result: ok. 2 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests mylib

running 1 test
test src/lib.rs - add (line 5) ... ok

test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.10s
"""

UNKNOWN_OUT = """Build succeeded.
    0 Warning(s)
    0 Error(s)

Time Elapsed 00:00:05.12
"""

TASKS_MD = """# Feature Tasks

**Spec**: inline
**Status**: Approved

## Test Coverage Matrix

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Service | unit | tudo | src/**/*.spec.ts | yarn test |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | unit | {quick} |
| Full | e2e | {full} |
| Build | fase | {build} |

## Execution Plan

### Phase 1

```
T1
```

## Task Breakdown

### T1: x

**Tests**: unit
**Gate**: quick
"""


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


class ParseTestsTest(unittest.TestCase):
    def check(self, out, runner, total, passed, failed, skipped):
        self.assertEqual(run_gate.parse_tests(out), {"runner": runner, "total": total, "passed": passed, "failed": failed, "skipped": skipped})

    def test_pytest(self):
        self.check(PYTEST_OUT, "pytest", 7, 5, 1, 1)
        self.check(PYTEST_ERRORS_OUT, "pytest", 6, 3, 3, 0)  # errors somam nas falhas
        self.check("3 passed", "pytest", 3, 3, 0, 0)          # a simulação usada nos testes de execução
        self.check("collected 5 items\n", "pytest", 5, None, None, None)
        self.check("============ no tests ran in 0.01s ============", "pytest", 0, 0, 0, 0)

    def test_jest(self):
        self.check(JEST_OUT, "jest", 9, 5, 1, 3)  # skipped + todo
        self.check(JEST_ANSI_OUT, "jest", 3, 3, 0, 0)  # códigos de cor não atrapalham
        self.check("Tests:       4 passed, 4 total\n", "jest", 4, 4, 0, 0)

    def test_vitest(self):
        self.check(VITEST_OUT, "vitest", 6, 5, 1, 0)
        self.check("      Tests  2 skipped | 8 passed (10)\n", "vitest", 10, 8, 0, 2)

    def test_go(self):
        self.check(GO_OUT, "go", 5, 3, 1, 1)                 # subtestes indentados contam
        self.check(GO_QUIET_OUT, "go", None, None, None, None)  # sem -v não há linhas por teste
        self.check(GO_JSON_OUT, "go", None, None, None, None)   # -json: ignorado

    def test_dotnet(self):
        self.check(DOTNET_OUT, "dotnet", 43, 42, 0, 1)
        self.check(DOTNET_OLD_OUT, "dotnet", 42, 40, 1, 1)
        self.check(DOTNET_OUT + DOTNET_OUT.replace("42", "8").replace("43", "9"), "dotnet", 52, 50, 0, 2)  # dois projetos somam
        self.check("Test summary: total: 12, failed: 1, succeeded: 10, skipped: 1, duration: 0.9s\n", "dotnet", 12, 10, 1, 1)

    def test_cargo(self):
        self.check(CARGO_OUT, "cargo", 4, 3, 0, 1)  # unit + doc-tests somam; ignored = pulados

    def test_unknown(self):
        self.check(UNKNOWN_OUT, "unknown", None, None, None, None)
        self.check("", "unknown", None, None, None, None)
        self.check(None, "unknown", None, None, None, None)


class GateTableTest(unittest.TestCase):
    def test_crases_pipe_escapado_e_nivel_sem_maiusculas(self):
        md = TASKS_MD.format(quick="`yarn test`", full="`yarn test:all 2>&1 \\| tail -20`", build="yarn build && yarn test:all")
        table = run_gate.parse_gate_table(md.splitlines())
        self.assertEqual(table, {"quick": "yarn test", "full": "yarn test:all 2>&1 | tail -20", "build": "yarn build && yarn test:all"})
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "tasks.md")
            write(path, md)
            self.assertEqual(run_gate.gate_command(path, "QUICK"), ("yarn test", "quick"))
            self.assertEqual(run_gate.gate_command(path, "Build"), ("yarn build && yarn test:all", "build"))
            # tasks.md anterior ao nível Check: cai no Build; Sensor não tem substituto
            self.assertEqual(run_gate.gate_command(path, "check"), ("yarn build && yarn test:all", "build"))
            with self.assertRaises(ValueError):
                run_gate.gate_command(path, "sensor")
            write(path, md.replace("| Quick |", "| Check | fim de fase | `yarn lint` |\n| Sensor | mutação | yarn test {tests} |\n| Quick |"))
            self.assertEqual(run_gate.gate_command(path, "check"), ("yarn lint", "check"))
            self.assertEqual(run_gate.gate_command(path, "sensor"), ("yarn test {tests}", "sensor"))

    def test_sem_secao_ou_sem_linha(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "tasks.md")
            write(path, "# Tasks\n\n### T1: x\n")
            with self.assertRaises(ValueError):
                run_gate.gate_command(path, "quick")
            write(path, TASKS_MD.format(quick="yarn test", full="yarn e2e", build="yarn build").replace("| Build | fase | yarn build |\n", ""))
            with self.assertRaises(ValueError):
                run_gate.gate_command(path, "build")
            self.assertEqual(run_gate.gate_command(path, "full"), ("yarn e2e", "full"))
            write(path, TASKS_MD.format(quick="[comando]", full="yarn e2e", build="yarn build"))
            with self.assertRaises(ValueError):
                run_gate.gate_command(path, "quick")  # placeholder do template


class Env:
    """<artefatos>/meu-servico/Plan/NN-1234/tasks.md num diretório temporário; --base/--root/--project explícitos."""

    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-run-gate-")
        self.base = os.path.join(self.tmp, "artefatos")
        self.repo = os.path.join(self.tmp, "meu-servico")
        os.makedirs(self.repo)
        self.feature = os.path.join(self.base, "meu-servico", "Plan", "NN-1234")
        self.tasks_path = os.path.join(self.feature, "tasks.md")
        self.log_path = os.path.join(self.feature, run_gate.LOG_NAME)
        cfg = os.path.join(self.tmp, "jarvis.config.json")  # isola dos dados reais de setups/jarvis.config.json
        write(cfg, "{}")
        self.patch = mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": self.base, "JARVIS_CONFIG": cfg, "JARVIS_PROJECT": "meu-servico"})
        self.patch.start()
        for k in ("JARVIS_COMPANY", "JARVIS_GROUP", "JARVIS_PROJECTS_ROOT"):
            os.environ.pop(k, None)

    def close(self):
        self.patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def pyprint(text):
        return f"{PY} -c \"print('{text}')\""

    def tasks(self, quick, full="echo full", build="echo build"):
        write(self.tasks_path, TASKS_MD.format(quick=quick, full=full, build=build))

    def run(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = run_gate.main([*argv, "--base", self.base, "--root", self.repo, "--project", "meu-servico"])
        return rc, out.getvalue()

    def log(self):
        return run_gate.read_log(self.log_path)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    @staticmethod
    def final(out):
        last = [ln for ln in out.splitlines() if ln.strip()][-1]
        m = FINAL_RE.match(last)
        assert m, f"última linha fora do formato: {last!r}"
        return m.groups()

    def test_executa_conta_e_grava_o_registro(self):
        e = self.e
        e.tasks(quick=e.pyprint("3 passed"))
        rc, out = e.run("NN-1234", "--level", "quick", "--task", "T1")
        self.assertEqual(rc, 0, out)
        self.assertIn("3 passed", out)          # cauda da saída do comando
        self.assertIn("exit code: 0", out)
        self.assertEqual(self.final(out), ("quick", "0", "3", "3", "0", "pytest", "PASS", e.log_path))
        recs = e.log()
        self.assertEqual(len(recs), 1)
        r = recs[0]
        self.assertEqual(list(r), ["ts", "feature", "level", "command", "task", "stage", "head", "tree", "content", "scoped", "eol_fixed",
                                   "allow_decrease", "no_red", "base_ref", "exit", "tests_total", "tests_passed", "tests_failed", "tests_skipped",
                                   "runner", "duration_s", "result", "timeout"])
        self.assertEqual((r["stage"], r["result"], r["tree"], r["timeout"]), ("execute", "PASS", None, None))  # fora do git: sem árvore
        self.assertRegex(r["ts"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
        self.assertEqual((r["feature"], r["level"], r["command"], r["exit"]), ("NN-1234", "quick", e.pyprint("3 passed"), 0))
        self.assertEqual((r["tests_total"], r["tests_passed"], r["tests_failed"], r["tests_skipped"], r["runner"]), (3, 3, 0, 0, "pytest"))
        self.assertIsInstance(r["duration_s"], float)
        self.assertEqual((r["task"], r["allow_decrease"]), ("T1", None))

    def test_comando_roda_na_raiz_do_repositorio(self):
        e = self.e
        e.tasks(quick=f"{PY} -c \"import os; print(os.getcwd())\"")
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 0, out)
        cwd = next(ln for ln in out.splitlines() if os.path.isdir(ln.strip())).strip()  # what the command printed
        self.assertTrue(os.path.samefile(cwd, e.repo), out)  # the same folder, whatever the form of the path
        self.assertEqual(self.final(out)[1:6], ("0", "n/d", "n/d", "n/d", "unknown"))
        self.assertEqual((e.log()[0]["tests_total"], e.log()[0]["runner"]), (None, "unknown"))

    def test_comando_com_erro_reprova_mas_grava(self):
        e = self.e
        e.tasks(quick=f"{PY} -c \"import sys; print('1 failed, 2 passed'); sys.exit(3)\"")
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 1)
        self.assertIn("exited with code 3", out)
        self.assertEqual(self.final(out)[:7], ("quick", "3", "3", "2", "1", "pytest", "FAIL"))
        self.assertEqual((e.log()[0]["exit"], e.log()[0]["tests_failed"]), (3, 1))

    def test_contagem_caiu(self):
        e = self.e
        e.tasks(quick=e.pyprint("3 passed"))
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 0)
        e.tasks(quick=e.pyprint("2 passed"))
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 1)  # o comando passou, mas a contagem caiu
        self.assertIn('ERROR test count dropped (3 → 2) - tests deleted/skipped? use --allow-decrease "<reason>" if intentional', out)
        self.assertEqual(self.final(out)[1:3], ("0", "2"))
        self.assertEqual(self.final(out)[6], "FAIL")  # o comando saiu com 0, mas o gate reprovou: o veredito diz FAIL
        self.assertEqual(len(e.log()), 2)  # grava mesmo assim
        self.assertEqual((e.log()[1]["exit"], e.log()[1]["tests_total"], e.log()[1]["allow_decrease"]), (0, 2, None))
        # com o motivo: não reprova, grava o motivo e a contagem vira a nova base
        rc, out = e.run("NN-1234", "--level", "quick", "--allow-decrease", "testes obsoletos removidos")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  test count dropped (3 → 2)", out)
        self.assertEqual(self.final(out)[6], "PASS")
        self.assertEqual(e.log()[2]["allow_decrease"], "testes obsoletos removidos")
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 0)  # 2 de novo, sem motivo: base é 2
        e.tasks(quick=e.pyprint("1 passed"))
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 1)  # caiu de novo (2 -> 1)
        self.assertEqual(run_gate.previous_max(e.log(), "quick"), 2)

    def test_skipped_tests_rose(self):
        e = self.e
        e.tasks(quick=e.pyprint("3 passed"))
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 0)
        e.tasks(quick=e.pyprint("2 passed, 1 skipped"))  # same total: the count rule does not see it
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 1)
        self.assertNotIn("test count dropped", out)
        self.assertIn('ERROR skipped tests rose (0 → 1) - a test turned into a skip? use --allow-decrease "<reason>" if intentional', out)
        self.assertEqual(self.final(out)[1:3], ("0", "3"))
        self.assertEqual(self.final(out)[6], "FAIL")
        self.assertEqual((e.log()[1]["exit"], e.log()[1]["tests_skipped"], e.log()[1]["result"]), (0, 1, "FAIL"))
        # with the reason: it passes and 1 becomes the new baseline
        rc, out = e.run("NN-1234", "--level", "quick", "--allow-decrease", "depends on a service that is being replaced")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  skipped tests rose (0 → 1)", out)
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 0)
        self.assertEqual(run_gate.previous_min_skipped(e.log(), "quick"), 1)
        e.tasks(quick=e.pyprint("1 passed, 2 skipped"))
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 1)  # rose again (1 -> 2)

    def test_skipped_baseline_ignores_failed_runs_levels_and_slices(self):
        recs = [{"level": "quick", "exit": 0, "tests_total": 5, "tests_skipped": 2},
                {"level": "quick", "exit": 1, "tests_total": 1, "tests_skipped": 0},   # collection error: no skip reported
                {"level": "quick", "exit": 0, "tests_total": 2, "tests_skipped": 0, "scoped": True},
                {"level": "full", "exit": 0, "tests_total": 9, "tests_skipped": 1},
                {"level": "quick", "exit": 0, "tests_total": None, "tests_skipped": None}]
        self.assertEqual(run_gate.previous_min_skipped(recs, "quick"), 2)
        self.assertEqual(run_gate.previous_min_skipped(recs, "full"), 1)
        self.assertIsNone(run_gate.previous_min_skipped(recs, "build"))

    def test_contagem_e_por_nivel_e_ignora_runner_desconhecido(self):
        e = self.e
        e.tasks(quick=e.pyprint("10 passed"), full=e.pyprint("2 passed"), build="echo build ok")
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 0)
        self.assertEqual(e.run("NN-1234", "--level", "full")[0], 0)   # 2 < 10, mas é outro nível
        self.assertEqual(e.run("NN-1234", "--level", "build")[0], 0)  # sem contagem: não compara
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 0)
        self.assertIsNone(run_gate.previous_max(e.log(), "build"))
        self.assertEqual(run_gate.previous_max(e.log(), "full"), 2)

    def test_dry_run_nao_executa_nem_grava(self):
        e = self.e
        e.tasks(quick=e.pyprint("3 passed"))
        rc, out = e.run("NN-1234", "--level", "quick", "--dry-run")
        self.assertEqual(rc, 0)
        self.assertIn(e.pyprint("3 passed"), out)
        self.assertNotIn("exit code:", out)
        self.assertTrue(out.rstrip().endswith("(dry-run)"))
        self.assertIn("run_gate: level=quick exit=n/d", out)
        self.assertIn("result=n/d", out)
        self.assertFalse(os.path.exists(e.log_path))

    def test_alvo_pode_ser_caminho(self):
        e = self.e
        e.tasks(quick=e.pyprint("1 passed"))
        rc, out = e.run(e.tasks_path, "--level", "quick")
        self.assertEqual(rc, 0, out)
        rc, out = e.run(e.feature, "--level", "Quick")
        self.assertEqual(rc, 0, out)
        self.assertEqual([r["feature"] for r in e.log()], ["NN-1234", "NN-1234"])

    def test_erros_de_uso(self):
        e = self.e
        rc, out = e.run("NN-1234", "--level", "quick")  # sem tasks.md
        self.assertEqual(rc, 2)
        self.assertIn("tasks.md", out)
        write(e.tasks_path, "# Tasks\n\n### T1: x\n")  # sem a tabela
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 2)
        self.assertIn("Gate Check Commands", out)
        e.tasks(quick="echo q", full="echo f", build="echo b")
        with open(e.tasks_path, encoding="utf-8") as f:
            md = f.read().replace("| Build | fase | echo b |\n", "")
        write(e.tasks_path, md)
        rc, out = e.run("NN-1234", "--level", "build")
        self.assertEqual(rc, 2)
        self.assertIn("level Build", out)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            run_gate.main(["NN-1234", "--level", "rapido", "--base", e.base, "--root", e.repo])
        self.assertEqual(cm.exception.code, 2)
        self.assertFalse(os.path.exists(e.log_path))

    def test_timeout_mata_o_comando_e_reprova(self):
        e = self.e
        e.tasks(quick=f"{PY} -c \"import time; time.sleep(30)\"")
        rc, out = e.run("NN-1234", "--level", "quick", "--timeout", "1")
        self.assertEqual(rc, 1)
        self.assertIn("exceeded the limit of 1s", out)
        r = e.log()[0]
        self.assertEqual((r["exit"], r["timeout"], r["result"]), (run_gate.TIMEOUT_EXIT, True, "FAIL"))
        self.assertLess(r["duration_s"], 15)

    def test_timeout_padrao_env_e_zero(self):
        self.assertEqual(run_gate.resolve_timeout(None, "build"), run_gate.DEFAULT_TIMEOUT["build"])
        self.assertEqual(run_gate.resolve_timeout(5, "build"), 5)
        self.assertIsNone(run_gate.resolve_timeout(0, "build"))
        with mock.patch.dict(os.environ, {run_gate.ENV_TIMEOUT: "77"}):
            self.assertEqual(run_gate.resolve_timeout(None, "quick"), 77)

    def test_partes_em_paralelo(self):
        e = self.e
        e.tasks(quick=e.pyprint("2 passed") + " +++ " + e.pyprint("lint ok"))
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 0, out)
        self.assertIn("[1/2]", out)
        self.assertEqual(e.log()[0]["tests_total"], 2)
        # a parte que falha derruba a que ainda roda e define o exit
        e.tasks(quick=f"{PY} -c \"import time; time.sleep(30)\" +++ {PY} -c \"import sys; sys.exit(4)\"")
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 1)
        self.assertIn("interrupted", out)
        self.assertEqual(e.log()[1]["exit"], 4)
        self.assertLess(e.log()[1]["duration_s"], 15)

    def test_check_sem_linha_cai_no_build_e_sensor_devolve_o_exit_do_comando(self):
        e = self.e
        e.tasks(quick="echo q", build=e.pyprint("4 passed"))
        rc, out = e.run("NN-1234", "--level", "check")
        self.assertEqual(rc, 0, out)
        self.assertIn("has no Check row - using level build", out)
        self.assertEqual(e.log()[0]["level"], "build")
        rc, out = e.run("NN-1234", "--level", "sensor", "--tests", "a.test.ts")  # sem a linha Sensor
        self.assertEqual(rc, 2)
        with open(e.tasks_path, encoding="utf-8") as f:
            md = f.read()
        row = f"| Sensor | mutação | {PY} -c \"import sys; print('{{tests}}: 1 failed'); sys.exit(1)\" |\n"
        write(e.tasks_path, md.replace("| Quick |", row + "| Quick |"))
        rc, out = e.run("NN-1234", "--level", "sensor")  # {tests} sem --tests
        self.assertEqual(rc, 2)
        rc, out = e.run("NN-1234", "--level", "sensor", "--tests", "a.test.ts")
        self.assertEqual(rc, 1)  # os testes pegaram a mutação: é o exit do comando, não um veredito de gate
        self.assertIn("a.test.ts: 1 failed", out)
        self.assertEqual(self.final(out)[6], "n/d")
        r = e.log()[-1]
        self.assertEqual((r["level"], r["stage"], r["result"]), ("sensor", "verifier", "n/d"))
        # o sensor e o check não entram na regra de contagem
        self.assertEqual(run_gate.previous_max(e.log(), "build"), 4)

    def red_env(self, cycle=True, tests="unit"):
        """tasks.md with the Sensor row (`{tests}` decides the exit: a name with `fail` fails) and, optionally, Cycle: tdd."""
        e = self.e
        e.tasks(quick=e.pyprint("3 passed"))
        with open(e.tasks_path, encoding="utf-8") as f:
            md = f.read()
        code = "import sys; t='{tests}'; bad='fail' in t; print('1 failed, 1 passed' if bad else '2 passed'); sys.exit(1 if bad else 0)"
        md = md.replace("| Quick |", f'| Sensor | mutation | {PY} -c "{code}" |\n| Quick |')
        md = md.replace("**Tests**: unit", f"**Tests**: {tests}")
        if cycle:
            md = md.replace("**Status**: Approved", "**Status**: Approved\n**Cycle**: tdd")
        write(e.tasks_path, md)
        return e

    def test_red_level_inverts_the_verdict(self):
        e = self.red_env()
        rc, out = e.run("NN-1234", "--level", "red", "--task", "T1")  # {tests} without --tests
        self.assertEqual(rc, 2)
        rc, out = e.run("NN-1234", "--level", "red", "--task", "T1", "--tests", "a_fail.test.ts")
        self.assertEqual(rc, 0, out)  # the tests failed: the red was seen
        self.assertEqual(self.final(out)[6], "PASS")
        self.assertIn("1 test(s) failed before the implementation", out)
        self.assertIn("1 test(s) already pass before the implementation", out)
        r = e.log()[-1]
        self.assertEqual((r["level"], r["task"], r["stage"], r["exit"], r["result"], r["red"]), ("red", "T1", "execute", 1, "PASS", "tests"))
        rc, out = e.run("NN-1234", "--level", "red", "--task", "T1", "--tests", "a.test.ts")
        self.assertEqual(rc, 1, out)  # the tests pass without the implementation: they prove nothing
        self.assertIn("pass without the implementation", out)
        self.assertEqual((e.log()[-1]["result"], e.log()[-1]["red"]), ("FAIL", None))
        # the same tree is never answered from the cache, and the red stays out of the count rule
        rc, out = e.run("NN-1234", "--level", "red", "--task", "T1", "--tests", "a_fail.test.ts")
        self.assertNotIn("(cache)", out)

    def test_red_without_a_failing_test_in_the_count(self):
        e = self.e
        e.tasks(quick="echo q")
        with open(e.tasks_path, encoding="utf-8") as f:
            md = f.read()
        row = f"| Red | test first | {PY} -c \"import sys; print('undefined: NewThing'); sys.exit(2)\" |\n"
        write(e.tasks_path, md.replace("| Quick |", row + "| Quick |"))
        rc, out = e.run("NN-1234", "--level", "red", "--task", "T1")  # its own row, without {tests}
        self.assertEqual(rc, 0, out)
        self.assertIn("without a failing test in the count", out)
        self.assertEqual(e.log()[-1]["red"], "error")

    def test_green_gate_demands_the_red_of_the_task(self):
        e = self.red_env()
        rc, out = e.run("NN-1234", "--level", "quick", "--task", "T1")
        self.assertEqual(rc, 1, out)
        self.assertIn("T1 has tests and no red run recorded", out)
        self.assertEqual(self.final(out)[6], "FAIL")
        self.assertEqual(e.log(), [])  # nothing ran, nothing recorded
        rc, out = e.run("NN-1234", "--level", "quick", "--task", "T1", "--dry-run")
        self.assertEqual(rc, 0, out)
        rc, out = e.run("NN-1234", "--level", "red", "--task", "T1", "--tests", "a.test.ts")  # a red that did not fail does not count
        self.assertEqual(rc, 1, out)
        self.assertEqual(e.run("NN-1234", "--level", "quick", "--task", "T1")[0], 1)
        self.assertEqual(e.run("NN-1234", "--level", "red", "--task", "t1", "--tests", "a_fail.test.ts")[0], 0)
        rc, out = e.run("NN-1234", "--level", "quick", "--task", "T1")
        self.assertEqual(rc, 0, out)
        self.assertIsNone(e.log()[-1]["no_red"])

    def test_no_red_reason_and_what_is_not_demanded(self):
        e = self.red_env()
        rc, out = e.run("NN-1234", "--level", "quick", "--task", "T1", "--no-red", "refactoring, no behavior change")
        self.assertEqual(rc, 0, out)
        self.assertIn("runs without a red - allowed: refactoring", out)
        self.assertEqual(e.log()[-1]["no_red"], "refactoring, no behavior change")
        os.remove(e.log_path)
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 0)  # no --task: a gate of the round, not of a task
        self.assertEqual(e.run("NN-1234", "--level", "quick", "--task", "T9")[0], 0)  # task that is not in the tasks.md
        self.assertEqual(self.red_env(tests="none").run("NN-1234", "--level", "quick", "--task", "T1")[0], 0)
        os.remove(e.log_path)
        self.assertEqual(self.red_env(cycle=False).run("NN-1234", "--level", "quick", "--task", "T1")[0], 0)  # older tasks.md

    def test_marcadores_de_escopo(self):
        files = ["src/a.ts", "src/b test.tsx", "pkg/x/y.go", "README.md"]
        ex = run_gate.expand_placeholders
        self.assertEqual(ex("yarn test", files), ("yarn test", False))
        self.assertEqual(ex("eslint {changed:ts,tsx} && vitest related --run {changed:ts,tsx}", files),
                         ('eslint src/a.ts "src/b test.tsx" && vitest related --run src/a.ts "src/b test.tsx"', True))
        self.assertEqual(ex("go vet {changed_dirs:go} && go test {changed_dirs:go}", files), ("go vet ./pkg/x && go test ./pkg/x", True))
        self.assertEqual(ex("ruff check {changed:py} && echo ok", files), ("echo ok", True))  # trecho sem arquivos é pulado
        self.assertEqual(ex("ruff check {changed:py}", files), ("", True))
        self.assertEqual(ex("eslint {changed:ts} +++ go vet {changed_dirs:py}", files), ("eslint src/a.ts", True))
        self.assertEqual(ex("prettier --check {changed}", ["a.md"]), ("prettier --check a.md", True))
        self.assertEqual(ex("lint {changed_dirs}", ["a.md", "x/b.md"]), ("lint . ./x", True))


def git(cwd, *args):
    import subprocess
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *args],
                          cwd=cwd, capture_output=True, text=True)


@unittest.skipUnless(shutil.which("git"), "git não instalado")
class GitTest(unittest.TestCase):
    """Cache por árvore, escopo pelos arquivos alterados e fim de linha: precisam de um repositório de verdade."""

    def setUp(self):
        self.e = Env()
        git(self.e.repo, "init", "-q")
        git(self.e.repo, "config", "core.autocrlf", "false")
        self.put("a.py", b"x = 1\n")
        self.commit("base")

    def tearDown(self):
        self.e.close()

    def put(self, name, data):
        path = os.path.join(self.e.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def read(self, name):
        with open(os.path.join(self.e.repo, name), "rb") as f:
            return f.read()

    def commit(self, msg):
        git(self.e.repo, "add", "-A")
        git(self.e.repo, "commit", "-q", "-m", msg)

    def counter(self):
        """Comando que conta quantas vezes rodou (num arquivo fora do repositório)."""
        mark = os.path.join(self.e.tmp, "runs.txt").replace("\\", "/")
        return mark, f"{PY} -c \"open(r'{mark}','a').write('x'); print('3 passed')\""

    def test_mesma_arvore_nao_roda_de_novo(self):
        e = self.e
        mark, cmd = self.counter()
        e.tasks(quick=cmd, build=cmd)
        self.assertEqual(e.run("NN-1234", "--level", "build", "--task", "T2")[0], 0)
        rc, out = e.run("NN-1234", "--level", "build", "--stage", "verifier")  # o Verifier no mesmo HEAD
        self.assertEqual(rc, 0, out)
        self.assertIn("not run again", out)
        self.assertTrue(out.rstrip().endswith("(cache)"))
        self.assertEqual(os.path.getsize(mark), 1)
        first, second = e.log()
        self.assertEqual((second["cached"], second["cached_from"], second["tests_total"], second["duration_s"], second["stage"]),
                         (True, first["ts"], 3, 0.0, "verifier"))
        self.assertEqual((first["tree"], first["head"]), (second["tree"], second["head"]))
        self.assertTrue(first["tree"])
        # o build cobre os níveis abaixo dele, sem contagem (o comando não é o mesmo)
        e.tasks(quick=cmd + " ", build=cmd)
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertIn("(cache)", out)
        self.assertIsNone(e.log()[-1]["tests_total"])
        # --no-cache força; árvore alterada (arquivo novo ou diff) roda
        self.assertEqual(e.run("NN-1234", "--level", "build", "--no-cache")[0], 0)
        self.assertEqual(os.path.getsize(mark), 2)
        self.put("novo.py", b"y = 2\n")
        self.assertEqual(e.run("NN-1234", "--level", "build")[0], 0)
        self.put("a.py", b"x = 3\n")
        self.assertEqual(e.run("NN-1234", "--level", "build")[0], 0)
        self.assertEqual(os.path.getsize(mark), 4)

    def test_gate_reprovado_nao_vira_cache(self):
        e = self.e
        e.tasks(quick=f"{PY} -c \"import sys; sys.exit(1)\"")
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 1)
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 1)
        self.assertNotIn("(cache)", out)

    def test_escopo_usa_os_arquivos_alterados_e_nao_conta_testes(self):
        e = self.e
        e.tasks(quick=f"{PY} -c \"import sys; print(sys.argv[1:], '5 passed')\" {{changed:py}}")
        self.put("pkg/b.py", b"z = 1\n")
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 0, out)
        self.assertIn("['pkg/b.py']", out)
        self.assertTrue(e.log()[0]["scoped"])
        self.commit("b")  # árvore limpa: vale o último commit
        self.assertEqual(run_gate.changed_files(e.repo), ["pkg/b.py"])
        e.tasks(quick=f"{PY} -c \"print('2 passed')\" {{changed:py}}")
        self.assertEqual(e.run("NN-1234", "--level", "quick")[0], 0)  # 2 < 5, mas recorte não entra na contagem
        self.assertIsNone(run_gate.previous_max(e.log(), "quick"))
        e.tasks(quick="echo {changed:ts}")
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 0)
        self.assertIn("(no files in scope)", out)

    def test_fim_de_linha_dos_alterados_e_normalizado_antes_do_gate(self):
        e = self.e
        e.tasks(quick="echo ok")
        self.put("a.py", b"x = 1\r\ny = 2\r\n")      # versionado em LF, regravado em CRLF
        self.put("novo.py", b"a = 1\r\nb = 2\r\n")    # novo: os .py do repositório são LF
        self.put("misto.txt", b"a\r\nb\nc\n")         # novo, sem referência: vale o dominante do arquivo
        self.put("bin.dat", b"\x00\x01\r\n\x02")
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 0, out)
        self.assertIn("line ending normalized in 3 changed file(s)", out)
        self.assertEqual(self.read("a.py"), b"x = 1\ny = 2\n")
        self.assertEqual(self.read("novo.py"), b"a = 1\nb = 2\n")
        self.assertEqual(self.read("misto.txt"), b"a\nb\nc\n")
        self.assertEqual(self.read("bin.dat"), b"\x00\x01\r\n\x02")
        self.assertEqual(e.log()[0]["eol_fixed"], 3)
        rc, out = e.run("NN-1234", "--level", "quick", "--no-cache")
        self.assertNotIn("line ending", out)
        self.put("a.py", b"x = 1\r\n")
        rc, out = e.run("NN-1234", "--level", "quick", "--no-eol")
        self.assertEqual(self.read("a.py"), b"x = 1\r\n")

    def test_commit_reprova_stage_com_fim_de_linha_errado(self):
        import check_commit
        e = self.e
        self.put("a.py", b"x = 1\r\n")
        self.put("fora.py", b"k = 1\r\n")  # alterado, mas fora do stage: não é deste commit
        git(e.repo, "add", "a.py")

        def commit_check(*extra):
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                rc = check_commit.main(["--message", "fix(core): adjust value", "--root", e.repo, *extra])
            return rc, out.getvalue()

        rc, out = commit_check()
        self.assertEqual(rc, 1)
        self.assertIn("line ending: a.py: CRLF, expected LF", out)
        self.assertNotIn("fora.py", out)
        self.assertEqual(commit_check("--no-eol")[0], 0)
        import check_eol
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(check_eol.main(["--root", e.repo, "--staged", "--fix"]), 0)
        self.assertEqual(self.read("a.py"), b"x = 1\n")
        self.assertEqual(self.read("fora.py"), b"k = 1\r\n")
        git(e.repo, "add", "a.py")
        self.assertEqual(commit_check()[0], 0)

    def test_fim_de_linha_esperado_segue_gitattributes_editorconfig_e_autocrlf(self):
        import check_eol
        e = self.e
        self.put(".gitattributes", b"*.bat text eol=crlf\n")
        self.put(".editorconfig", b"root = true\n[*]\nend_of_line = lf\n[*.{cs,csproj}]\nend_of_line = crlf\n")
        self.commit("config")
        self.put("run.bat", b"echo 1\n")          # .gitattributes manda CRLF
        self.put("App.cs", b"class A {}\n")       # .editorconfig manda CRLF para .cs
        self.put("doc.md", b"# t\r\n")            # .editorconfig manda LF para o resto
        found = {p["path"]: (p["found"], p["expected"]) for p in check_eol.scan(e.repo)}
        self.assertEqual(found, {"run.bat": ("lf", "crlf"), "App.cs": ("lf", "crlf"), "doc.md": ("crlf", "lf")})
        # core.autocrlf=true: LF no índice é CRLF na árvore de trabalho
        git(e.repo, "config", "core.autocrlf", "true")
        self.assertEqual(check_eol._worktree_eol("lf", "", "true"), "crlf")
        self.assertEqual(check_eol._worktree_eol("lf", "text eol=lf", "true"), "lf")
        self.assertEqual(check_eol.scan(os.path.join(e.tmp, "artefatos-inexistente")), [])  # fora do git: nada


TEST_A = b"""def test_one():
    assert total() == 3


def test_two():
    assert total() != 0
"""


@unittest.skipUnless(shutil.which("git"), "git not installed")
class NamesTest(unittest.TestCase):
    """Name rule: a test that existed at the base of the branch and is gone or skipped fails the gate."""

    put, commit, tearDown = GitTest.put, GitTest.commit, GitTest.tearDown

    def setUp(self):
        GitTest.setUp(self)
        self.put("tests/test_a.py", TEST_A)
        self.commit("tests")
        git(self.e.repo, "branch", "-M", "main")
        git(self.e.repo, "checkout", "-q", "-b", "feature/x")
        self.e.tasks(quick=self.e.pyprint("2 passed"))

    def test_skip_marker_keeps_the_count_and_fails(self):
        e = self.e
        self.put("tests/test_a.py", TEST_A.replace(b"def test_one", b"@pytest.mark.skip(reason='later')\ndef test_one"))
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 1, out)
        self.assertNotIn("test count dropped", out)
        self.assertIn("ERROR 1 test(s) that existed at the base", out)
        self.assertIn("SKIP  tests/test_a.py::test_one", out)
        r = e.log()[-1]
        self.assertEqual((r["exit"], r["result"], r["tests_skipped_new"], r["tests_gone"], r["tests_ack"]),
                         (0, "FAIL", ["tests/test_a.py::test_one"], None, None))
        self.assertEqual(RunTest.final(out)[6], "FAIL")
        # the reason accepts the names of that run; the following runs do not point them out again
        rc, out = e.run("NN-1234", "--level", "quick", "--allow-decrease", "the task replaces this behaviour")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  1 test(s) of the base", out)
        self.assertEqual(e.log()[-1]["tests_ack"], ["tests/test_a.py::test_one"])
        rc, out = e.run("NN-1234", "--level", "quick", "--no-cache")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("gone or skipped", out)
        self.assertIsNone(e.log()[-1]["tests_skipped_new"])

    def test_deleted_test_replaced_by_another_fails_even_after_the_commit(self):
        e = self.e
        self.put("tests/test_a.py", TEST_A.replace(b"def test_one():\n    assert total() == 3", b"def test_trivial():\n    assert True"))
        self.commit("swap")  # committed on the branch: the comparison is with the base, not with HEAD
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 1, out)
        self.assertIn("GONE  tests/test_a.py::test_one", out)
        self.assertEqual(e.log()[-1]["tests_gone"], ["tests/test_a.py::test_one"])

    def test_deleted_test_file_fails_with_nothing_in_scope(self):
        e = self.e
        e.tasks(quick="echo {changed:py}")
        os.remove(os.path.join(e.repo, "tests", "test_a.py"))
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 1, out)
        self.assertIn("GONE  tests/test_a.py::test_one", out)
        self.assertIn("GONE  tests/test_a.py::test_two", out)
        self.assertIn("(no files in scope)", out)
        self.assertEqual((RunTest.final(out)[6], e.log()[-1]["result"]), ("FAIL", "FAIL"))

    def test_moved_test_and_untouched_tests_pass(self):
        e = self.e
        one, two = TEST_A.split(b"\n\n\n")
        self.put("tests/test_a.py", two)
        self.put("tests/test_b.py", one + b"\n")  # untracked: the test moved there
        self.put("src/x.py", b"y = 2\n")
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("gone or skipped", out)
        self.assertEqual((e.log()[-1]["tests_gone"], e.log()[-1]["tests_skipped_new"]), (None, None))
        self.assertTrue(e.log()[-1]["tests_base"])

    def test_check_level_does_not_compare_and_base_ref_must_exist(self):
        e = self.e
        write(e.tasks_path, TASKS_MD.format(quick="echo q", full="echo f", build="echo b").replace(
            "| Quick |", "| Check | lint | echo check |\n| Quick |"))
        os.remove(os.path.join(e.repo, "tests", "test_a.py"))
        rc, out = e.run("NN-1234", "--level", "check")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("tests_base", e.log()[-1])
        rc, out = e.run("NN-1234", "--level", "quick", "--base-ref", "no-such-ref")
        self.assertEqual(rc, 2)
        self.assertIn("--base-ref 'no-such-ref' is not a ref", out)
        rc, out = e.run("NN-1234", "--level", "quick", "--base-ref", "HEAD")  # recorded: the choice of the base is visible
        self.assertEqual(rc, 1, out)
        self.assertEqual(e.log()[-1]["base_ref"], "HEAD")

    def test_without_a_base_branch_it_warns_and_does_not_fail(self):
        e = self.e
        git(e.repo, "checkout", "-q", "main")
        os.remove(os.path.join(e.repo, "tests", "test_a.py"))
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  test names not compared with the base of the branch", out)


class ValidatorsTest(unittest.TestCase):
    def gate_warnings(self, rows):
        import validate_tasks
        lines = ["## Gate Check Commands", "", "| Gate Level | When to Use | Command |", "| - | - | - |", *rows, "", "## Execution Plan"]
        errors, warnings = [], []
        validate_tasks.check_gate_commands(lines, errors, warnings)
        return errors, " | ".join(warnings)

    def test_quick_sem_recorte_e_niveis_novos_viram_aviso(self):
        base = ["| Full | e2e | go test -count=1 ./... |", "| Build | fase | go build ./... && go test -count=1 ./... |"]
        errors, w = self.gate_warnings(["| Quick | unit | go test -count=1 ./... |", *base])
        self.assertEqual(errors, [])
        for text in ("has no Check row", "has no Sensor row", "runs the whole suite", "-count=1"):
            self.assertIn(text, w)
        errors, w = self.gate_warnings(["| Quick | unit | `go vet {changed_dirs:go} && go test {changed_dirs:go}` |", *base,
                                        "| Check | fim de fase | go build ./... && go vet ./... |",
                                        "| Sensor | mutação | go test {tests} |"])
        self.assertEqual((errors, w), ([], ""))
        self.assertIn("runs the whole suite", self.gate_warnings(["| Quick | unit | npx vitest run |", *base])[1])
        self.assertNotIn("runs the whole suite", self.gate_warnings(["| Quick | unit | npx vitest run src/cart |", *base])[1])
        self.assertIn("does not use {tests}", self.gate_warnings(["| Quick | u | x {changed} |", *base, "| Sensor | m | npx vitest run |"])[1])

    def test_fechamento_ignora_o_sensor_e_os_recortes(self):
        import validate_state
        with tempfile.TemporaryDirectory() as tmp:
            recs = [{"level": "quick", "exit": 0, "tests_total": 9, "scoped": True},
                    {"level": "build", "exit": 0, "tests_total": 40},
                    {"level": "sensor", "exit": 1, "tests_total": 1}]
            write(os.path.join(tmp, "gate-log.jsonl"), "\n".join(json.dumps(r) for r in recs) + "\n")
            errors, warnings = [], []
            validate_state._check_gate_log(tmp, errors, warnings, "NN-1")
            self.assertEqual((errors, warnings), ([], []))


if __name__ == "__main__":
    unittest.main()
