#!/usr/bin/env python3
"""Testes da seção `## Pre-PR Coverage` do tasks.md (validate_tasks.py): cada etapa do CI de um pull request - lint,
typecheck, build, testes - é uma parte do comando do Build, que roda no commit publicado.

Rode: python3 scripts/tests/test_pre_pr_coverage.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import validate_tasks as vt  # noqa: E402

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

GATES = """## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | unit | npx vitest related --run {changed:ts} |
| Full | e2e | npx vitest run |
| Build | verifier | `npm run lint +++ npx tsc -b +++ npm run build +++ npx vitest run` |

"""


def coverage(*rows):
    return "## Pre-PR Coverage\n\n| Step | Covered by |\n| ---- | ---------- |\n" + "".join(f"| {a} | {b} |\n" for a, b in rows) + "\n"


FULL = (("Lint", "`npm run lint`"), ("Typecheck", "`npx tsc -b`"), ("Build", "`npm run build`"), ("Tests", "`npx vitest run`"))


def check(text, mode="required"):
    errors, warnings = [], []
    vt.check_pre_pr(text.splitlines(), mode, errors, warnings)
    return errors, warnings


class CheckTest(unittest.TestCase):
    def test_cada_etapa_no_build_passa(self):
        self.assertEqual(check(GATES + coverage(*FULL)), ([], []))

    def test_etapa_fora_do_build_e_erro(self):
        rows = list(FULL)
        rows[0] = ("Lint", "`npx eslint .`")
        errors, _ = check(GATES + coverage(*rows))
        self.assertEqual(len(errors), 1)
        self.assertIn("Lint is covered by `npx eslint .`, which is not part of the Build command", errors[0])

    def test_na_precisa_de_motivo(self):
        rows = list(FULL)
        rows[1] = ("Typecheck", "n/a - JavaScript project, no type checker")
        self.assertEqual(check(GATES + coverage(*rows))[0], [])
        rows[1] = ("Typecheck", "n/a")
        self.assertIn("without a reason", check(GATES + coverage(*rows))[0][0])

    def test_linha_faltando_e_placeholder(self):
        errors, _ = check(GATES + coverage(*FULL[:3]))
        self.assertTrue(any("no row for Tests" in e for e in errors), errors)
        rows = list(FULL)
        rows[2] = ("Build", "[e.g. `npm run build`]")
        self.assertTrue(any("Build still a placeholder" in e for e in check(GATES + coverage(*rows))[0]))

    def test_aceita_nomes_proximos(self):
        rows = (("Lint", "`npm run lint`"), ("Type check", "`npx tsc -b`"), ("Build", "`npm run build`"), ("Test", "`npx vitest run`"))
        self.assertEqual(check(GATES + coverage(*rows)), ([], []))

    def test_secao_faltando_segue_o_modo(self):
        self.assertIn("required section missing: ## Pre-PR Coverage", check(GATES, "required")[0][0])
        errors, warnings = check(GATES, "expected")
        self.assertEqual(errors, [])
        self.assertIn("Pre-PR Coverage missing", warnings[0])
        self.assertEqual(check(GATES, "optional"), ([], []))

    def test_modo_pelo_status_perfil_e_flag(self):
        class A:
            require_ci_parity = False
        draft = ["**Status**: Draft"]
        self.assertEqual(vt.pre_pr_mode(draft, A()), "required")
        self.assertEqual(vt.pre_pr_mode(["**Status**: Approved"], A()), "expected")
        self.assertEqual(vt.pre_pr_mode(["**Status**: Draft", "**Perfil**: quick"], A()), "optional")  # canonical names
        A.require_ci_parity = True
        self.assertEqual(vt.pre_pr_mode(["**Status**: Approved"], A()), "required")


class TemplateTest(unittest.TestCase):
    def test_os_dois_templates_trazem_a_secao_depois_dos_gates(self):
        ref = os.path.join(ROOT_DIR, "skills", "jarvis-dev", "references")
        for name in ("tasks-template.md", "tasks-template.pt-BR.md"):
            with open(os.path.join(ref, name), encoding="utf-8") as f:
                block = f.read().split("````markdown", 1)[1].split("````", 1)[0]
            self.assertLess(block.index("## Gate Check Commands"), block.index("## Pre-PR Coverage"), name)
            self.assertLess(block.index("## Pre-PR Coverage"), block.index("## Acceptance Scenarios"), name)
            for step in ("| Lint |", "| Typecheck |", "| Build |", "| Tests |"):
                self.assertIn(step, block, name)

    def test_o_fluxo_desassistido_exige_a_secao(self):
        import sdlc_run
        with open(os.path.join(ROOT_DIR, "skills", "jarvis-sdlc", "references", "stages", "tasks.md"), encoding="utf-8") as f:
            self.assertIn("--require-ci-parity", f.read())
        self.assertIn("--require-ci-parity", open(sdlc_run.__file__, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
