#!/usr/bin/env python3
"""
English names with the Portuguese ones still accepted, for the Constitution scripts and the code graph.

- validate_constitution.py: --language/--idioma, --resuming/--retomada, --strict-fidelity/--strict-fidelidade and
  --digest tests/testes behave the same; the per-file record is written as Constitution/.sources.json, the older
  Constitution/.fontes.json is still read and, when it is the only one, keeps being the one written.
- validate_jira.py: --language/--idioma.
- code_graph.py: every Portuguese subcommand and option gives the same answer as the English one.

Run (from scripts/):
  python -B -m unittest tests.test_names_compat_constitution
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
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import code_graph  # noqa: E402
import validate_constitution as vc  # noqa: E402
import validate_jira as vj  # noqa: E402
from test_validators import constitution_docs  # noqa: E402

ENV_KEYS = ("JARVIS_ARTIFACTS_DIR", "JARVIS_PROJECTS_ROOT", "JARVIS_GROUP", "JARVIS_PROJECT", "JARVIS_COMPANY",
            "JARVIS_LANGUAGE")


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class CleanEnv(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in ENV_KEYS}
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()
        for k, v in self._saved.items():
            if v is not None:
                os.environ[k] = v


class TestConstitutionOptionAliases(CleanEnv):
    TODAY = "2026-09-25"

    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp.name, "repo")
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "4.19.0"}}\n')
        self.base = os.path.join(self.tmp.name, "art")
        self.constitution = os.path.join(self.base, "proj", "Constitution")
        for name, content in constitution_docs(vc.Sources(self.root).hashes).items():
            write(os.path.join(self.constitution, name), content)

    def run_main(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = vc.main(["--root", self.root, "--base", self.base, "--project", "proj", "--today", self.TODAY,
                          "--no-graph", *extra])
        return rc, out.getvalue() + err.getvalue()

    def gate_call(self, *extra):
        """Arguments the CLI hands to run_gate."""
        with mock.patch.object(vc, "run_gate", return_value=[]) as gate:
            self.assertEqual(self.run_main(*extra)[0], 0)
        return gate.call_args[0]

    def test_language_resuming_and_strict_fidelity_have_portuguese_aliases(self):
        # run_gate(paths, jira, today, max_age, language, resuming, sources, min_age, graph, strict_fidelity)
        official = self.gate_call("--language", "es", "--resuming", "--strict-fidelity")
        alias = self.gate_call("--idioma", "es", "--retomada", "--strict-fidelidade")
        plain = self.gate_call()
        pick = lambda call: (call[4], call[5], call[9])  # noqa: E731
        self.assertEqual(pick(official), ("es", True, True))
        self.assertEqual(pick(alias), pick(official))
        self.assertEqual(pick(plain)[1:], (False, False))

    def test_resuming_alias_downgrades_changed_sources_the_same_way(self):
        for name, content in constitution_docs("000000000000", updated="2026-09-10").items():
            write(os.path.join(self.constitution, name), content)
        self.assertEqual(self.run_main()[0], 1)
        rc_en, out_en = self.run_main("--resuming")
        rc_pt, out_pt = self.run_main("--retomada")
        self.assertEqual((rc_en, rc_pt), (0, 0), out_en + out_pt)
        self.assertEqual(out_en, out_pt)
        self.assertIn("WARN  sources changed since the last update", out_en)

    def test_digest_tests_and_the_portuguese_phase_name(self):
        rc_en, out_en = self.run_main("--digest", "tests")
        rc_pt, out_pt = self.run_main("--digest", "testes")
        self.assertEqual((rc_en, rc_pt), (0, 0), out_en)
        self.assertEqual(out_en, out_pt)
        self.assertIn("digest for the tests phase", out_en)
        self.assertIn("Regras de segurança", out_en)
        self.assertEqual(vc.digest_phase("TESTES"), "tests")
        with self.assertRaises(SystemExit) as cm:
            self.run_main("--digest", "nada")
        self.assertEqual(cm.exception.code, 2)

    def test_help_cites_the_english_names(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            vc.main(["--help"])
        text = out.getvalue()
        for name in ("--language", "--resuming", "--strict-fidelity", "tests"):
            self.assertIn(name, text)
        self.assertNotIn("RESUMO", text)


class TestConstitutionManifest(CleanEnv):
    TODAY = "2026-09-25"

    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp.name, "repo")
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "4.19.0"}}\n')
        self.base = os.path.join(self.tmp.name, "art")
        self.constitution = os.path.join(self.base, "proj", "Constitution")
        for name, content in constitution_docs("", updated="2026-09-01").items():
            write(os.path.join(self.constitution, name), content)
        self.new = os.path.join(self.constitution, vc.MANIFEST_NAME)
        self.old = os.path.join(self.constitution, vc.LEGACY_MANIFEST_NAME)

    def run_main(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            rc = vc.main(["--root", self.root, "--base", self.base, "--project", "proj", "--today", self.TODAY,
                          "--no-graph", *extra])
        return rc, out.getvalue()

    def stamp_all(self):
        self.assertEqual(self.run_main("--stamp", "guidelines.md,business.md,architecture.md")[0], 0)

    def change_sources(self):
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "5.0.0"}}\n')
        return self.run_main("--plan", "--today", "2026-10-10")[1]

    def test_names(self):
        self.assertEqual(vc.MANIFEST_NAME, ".sources.json")
        self.assertEqual(vc.LEGACY_MANIFEST_NAME, ".fontes.json")

    def test_new_constitution_writes_the_english_file(self):
        self.stamp_all()
        self.assertTrue(os.path.isfile(self.new))
        self.assertFalse(os.path.exists(self.old))
        data = read_json(self.new)
        self.assertIn("package.json", data["documentos"]["guidelines.md"]["arquivos"])  # stored keys unchanged
        self.assertIn("changed: package.json", self.change_sources())  # incremental plan reads it

    def test_existing_portuguese_file_is_read_and_kept(self):
        self.stamp_all()
        os.replace(self.new, self.old)  # a Constitution stamped before the rename
        self.assertIn("changed: package.json", self.change_sources())  # the older record is read
        self.assertEqual(self.run_main("--stamp", "guidelines.md")[0], 0)
        self.assertTrue(os.path.isfile(self.old))
        self.assertFalse(os.path.exists(self.new))  # never two records for the same Constitution
        self.assertEqual(read_json(self.old)["documentos"]["guidelines.md"]["fontes_hash"],
                         vc.Sources(self.root).hashes["guidelines.md"])

    def test_english_file_wins_when_both_exist(self):
        self.stamp_all()
        shutil.copyfile(self.new, self.old)
        write(self.old, '{"documentos": {}}\n')
        self.assertIn("changed: package.json", self.change_sources())
        self.assertEqual(self.run_main("--stamp", "business.md")[0], 0)
        self.assertEqual(read_json(self.old), {"documentos": {}})  # the older file is left alone


class TestJiraLanguageAlias(CleanEnv):
    def test_language_and_idioma(self):
        card = os.path.join(self.tmp.name, "nn-1.md")
        write(card, "# NN-1\n")
        seen = []

        def fake_check(path, today=None, idioma=None):
            seen.append(idioma)
            return [], []

        with mock.patch.object(vj, "check", fake_check), redirect_stdout(io.StringIO()):
            self.assertEqual(vj.main([card, "--language", "es"]), 0)
            self.assertEqual(vj.main([card, "--idioma", "es"]), 0)
        self.assertEqual(seen, ["es", "es"])
        issue = vj.language_issue("O pedido deve ter pelo menos um item e não pode ficar vazio. Quando o usuário "
                                  "enviar o formulário, o sistema não deve aceitar a requisição e deve exibir uma "
                                  "mensagem de erro para o cliente. " * 4, "en")
        self.assertIsNotNone(issue)
        self.assertIn("--language", issue)


FILES = {
    "pkg/__init__.py": "",
    "pkg/mod.py": "def hello(x):\n    return x\n\n\ndef other():\n    return hello(1)\n",
    "pkg/use.py": "from pkg.mod import hello\n\n\ndef run():\n    return hello(2)\n",
    "app/main.py": "from pkg.use import run\n\n\ndef main():\n    return run()\n",
    "tests/test_mod.py": "from pkg.mod import hello\n\n\ndef test_hello():\n    assert hello(1) == 1\n",
    "ARCH.md": "## Componentes\n`pkg` e `pkg/sumiu.py`\n",
}


class TestCodeGraphAliases(CleanEnv):
    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp.name, "repo")
        for rel, text in FILES.items():
            write(os.path.join(self.root, rel), text)
        self.store = os.path.join(self.tmp.name, "idx", "graph.json")
        os.environ["JARVIS_ARTIFACTS_DIR"] = os.path.join(self.tmp.name, "art")
        os.environ["JARVIS_LANGUAGE"] = "en"  # structure --md follows the artifacts' language

    def cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()), \
                mock.patch.object(code_graph, "store_for", lambda a: self.store):
            rc = code_graph.main([*args, "--root", self.root])
        return rc, out.getvalue()

    def same(self, official, alias):
        self.cli("build")  # warm index: both runs see the same footer
        a, b = self.cli(*official), self.cli(*alias)
        self.assertEqual(a, b, (official, alias))
        self.assertEqual(a[0], 0, a[1])
        return a[1]

    def test_every_portuguese_subcommand_and_option(self):
        cases = [
            (("symbol", "hello"), ("simbolo", "hello")),
            (("symbol", "hello", "--file", "pkg/mod.py", "--no-body"), ("simbolo", "hello", "--arquivo", "pkg/mod.py", "--sem-corpo")),
            (("symbol", "hello", "--body", "--lines", "1"), ("simbolo", "hello", "--corpo", "--linhas", "1")),
            (("usages", "hello"), ("usos", "hello")),
            (("impact", "pkg/mod.py"), ("impacto", "pkg/mod.py")),
            (("tests-for", "pkg/mod.py"), ("testes-de", "pkg/mod.py")),
            (("search", "hello"), ("buscar", "hello")),
            (("slice", "--where", "pkg/mod.py, pkg/novo.py"), ("recorte", "--where", "pkg/mod.py, pkg/novo.py")),
            (("structure", "--level", "1"), ("estrutura", "--nivel", "1")),
            (("structure", "--md"), ("estrutura", "--md")),
            (("check", os.path.join(self.root, "ARCH.md")), ("conferir", os.path.join(self.root, "ARCH.md"))),
        ]
        for official, alias in cases:
            with self.subTest(official=official):
                self.same(official, alias)
        self.assertIn("pkg/mod.py", self.same(("symbol", "hello"), ("simbolo", "hello")))
        self.assertIn("generated by code_graph.py structure --md", self.same(("structure", "--md"), ("estrutura", "--md")))
        self.assertIn("check: 1 nonexistent path(s)", self.cli("check", os.path.join(self.root, "ARCH.md"))[1])

    def test_callers_and_alias_on_a_git_range(self):
        def git(*a):
            subprocess.run(["git", "-C", self.root, "-c", "user.email=t@t", "-c", "user.name=t", *a], check=True,
                           capture_output=True)
        git("init", "-q")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        write(os.path.join(self.root, "pkg/mod.py"), FILES["pkg/mod.py"].replace("return x", "return x * 2"))
        git("commit", "-q", "-am", "change")
        out = self.same(("callers", "--range", "HEAD~1..HEAD"), ("chamadores", "--range", "HEAD~1..HEAD"))
        self.assertIn("hello", out)

    def test_help_lists_english_names_with_aliases(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            code_graph.main(["--help"])
        text = out.getvalue()
        for alias, official in code_graph.COMMAND_ALIASES.items():
            self.assertIn(f"{official} ({alias})", text)
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            code_graph.main(["symbol", "--help"])
        for name in ("--file FILE", "--body", "--no-body", "--lines N", "NAME"):
            self.assertIn(name, out.getvalue())


if __name__ == "__main__":
    unittest.main()
