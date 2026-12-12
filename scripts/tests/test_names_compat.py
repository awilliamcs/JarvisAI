#!/usr/bin/env python3
"""Compatibilidade dos nomes em inglês com os nomes antigos em português.

Arquivos: final-validation.md, qa-tests.md, decisions.md, questions.jsonl e executions.json são os nomes
gravados; validacao-final.md, testes-qa.md (e testes-manuais.md), decisoes.md, perguntas.jsonl e
execucoes.json continuam lidos, e uma feature que já tem o nome antigo continua com ele.
Comandos: --write (alias --escrever), --language (alias --idioma), --kind gap|flow (lacuna|fluxo),
--by user|assumption|automatic (usuario|premissa|automatico), --docs/--only tests|decisions (testes|decisoes).

Rode: python3 scripts/tests/test_names_compat.py
"""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import artifact_labels as al  # noqa: E402
import decisions_log  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import validate_resume  # noqa: E402
import validate_tasks  # noqa: E402
from test_delivery import DEC_OK  # noqa: E402
from test_validators import git_repo, run_capture, write  # noqa: E402


def touch(path, text="x\n"):
    write(path, text)
    return path


class TestFileNames(unittest.TestCase):
    def test_pasta_nova_usa_o_nome_em_ingles(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("final-validation.md", "qa-tests.md", "decisions.md", "questions.jsonl", "executions.json"):
                self.assertEqual(jp.file_name(d, name), name)
                self.assertEqual(jp.file_name(d, name, write=True), name)
            self.assertEqual(jp.latest(d, "decisions.md"), os.path.join(d, "decisions.md"))
            self.assertEqual(os.path.basename(jp.doc_for_write(d, "decisions.md", 1)), "decisions_v1.md")

    def test_nome_antigo_existente_e_mantido(self):
        with tempfile.TemporaryDirectory() as d:
            old = touch(os.path.join(d, "decisoes_v1.md"), "v1\n")
            self.assertEqual(jp.file_name(d, "decisions.md"), "decisoes.md")
            self.assertEqual(jp.latest(d, "decisions.md"), old)
            self.assertTrue(jp.has_doc(d, "decisions.md"))
            new = jp.doc_for_write(d, "decisions.md", 2)  # a nova versão segue o nome que a feature já usa
            self.assertEqual(os.path.basename(new), "decisoes_v2.md")
            with open(new, encoding="utf-8") as f:
                self.assertEqual(f.read(), "v1\n")  # cópia da versão anterior
            self.assertFalse(any(n.startswith("decisions") for n in os.listdir(d)))  # nunca dois arquivos

    def test_nome_antigo_passado_resolve_igual(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(jp.file_name(d, "validacao-final.md"), "final-validation.md")
            touch(os.path.join(d, "validacao-final.md"))
            self.assertEqual(jp.file_name(d, "final-validation.md"), "validacao-final.md")
            self.assertEqual(jp.file_name(d, "validacao-final.md"), "validacao-final.md")

    def test_ingles_tem_precedencia_quando_os_dois_existem(self):
        with tempfile.TemporaryDirectory() as d:
            touch(os.path.join(d, "testes-qa_v1.md"))
            en = touch(os.path.join(d, "qa-tests_v2.md"))
            self.assertEqual(jp.latest(d, "qa-tests.md"), en)

    def test_testes_manuais_so_leitura(self):
        with tempfile.TemporaryDirectory() as d:
            old = touch(os.path.join(d, "testes-manuais.md"))
            self.assertEqual(jp.latest(d, "qa-tests.md"), old)
            self.assertEqual(os.path.basename(jp.doc_for_write(d, "qa-tests.md", 1)), "qa-tests_v1.md")
            touch(os.path.join(d, "testes-qa_v1.md"))  # testes-qa tem precedência sobre testes-manuais
            self.assertEqual(jp.file_name(d, "qa-tests.md"), "testes-qa.md")

    def test_correcoes_lidas_do_relatorio_antigo(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(validate_tasks.CORRECTIONS_DOC, "final-validation.md")
            touch(os.path.join(d, "validacao-final_v2.md"), "## Correções\n\n| Commit | Apontamento |\n| --- | --- |\n| `abc1234` | R1-01 |\n")
            self.assertEqual(validate_tasks.correction_hashes(d), ["abc1234"])


class TestExecutions(unittest.TestCase):
    def test_feature_nova_grava_executions_json(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(jp.execution_number(d, "s#1", sid="s"), 1)
            self.assertTrue(os.path.isfile(os.path.join(d, "executions.json")))
            self.assertFalse(os.path.exists(os.path.join(d, "execucoes.json")))
            self.assertEqual(jp.read_executions(d)["execucoes"][0]["ex"], "s#1")

    def test_feature_com_execucoes_json_continua_nele(self):
        with tempfile.TemporaryDirectory() as d:
            write(os.path.join(d, "execucoes.json"), json.dumps({"task": "NN-1", "execucoes": [{"n": 1, "ex": "a#1"}]}))
            self.assertEqual(jp.read_executions(d)["execucoes"][0]["ex"], "a#1")
            self.assertEqual(jp.execution_number(d, "a#1", create=False), 1)
            self.assertEqual(jp.execution_number(d, "b#1", sid="b"), 2)
            self.assertFalse(os.path.exists(os.path.join(d, "executions.json")))
            with open(os.path.join(d, "execucoes.json"), encoding="utf-8") as f:
                self.assertEqual([e["n"] for e in json.load(f)["execucoes"]], [1, 2])


class TestPathsCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = self.tmp.name
        env = {"JARVIS_STATS_DIR": os.path.join(base, ".stats"), "CLAUDE_CODE_SESSION_ID": "compat",
               "JARVIS_COMPANY": "", "JARVIS_GROUP": "", "JARVIS_PROJECT": "", "JARVIS_PROJECTS_ROOT": ""}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.args = ["--base", base, "--project", "proj", "--group", "G", "--task", "NN-1"]
        self.resume = os.path.join(base, "G", "proj", "Resume", "NN-1")

    def path(self, *argv):
        rc, out = run_capture(jp.main, self.args + list(argv))
        self.assertEqual(rc, 0, out)
        return out.strip()

    def test_write_e_alias_escrever(self):
        p1 = self.path("--doc", "decisions", "--write")
        self.assertEqual(os.path.basename(p1), "decisions_v1.md")
        self.assertEqual(self.path("--doc", "decisions", "--escrever"), p1)  # mesma execução, mesmo arquivo
        self.assertEqual(self.path("--doc", "decisoes"), os.path.join(self.resume, "decisions.md"))

    def test_nome_logico_antigo_e_feature_antiga(self):
        touch(os.path.join(self.resume, "testes-qa_v1.md"))
        self.assertEqual(os.path.basename(self.path("--doc", "qa-tests")), "testes-qa_v1.md")
        self.assertEqual(os.path.basename(self.path("--doc", "testes-qa")), "testes-qa_v1.md")
        written = self.path("--doc", "qa-tests", "--write")
        self.assertTrue(os.path.basename(written).startswith("testes-qa_v"), written)
        self.assertFalse(any(n.startswith("qa-tests") for n in os.listdir(self.resume)))

    def test_alias_no_doc_dir(self):
        paths = jp.Paths(self.tmp.name, "proj", "G")
        self.assertEqual(paths.doc_dir("NN-1", "validacao-final")[1], "final-validation.md")
        self.assertEqual(paths.doc_dir("NN-1", "testes-manuais")[1], "qa-tests.md")
        with self.assertRaises(jp.PathError):
            paths.doc_dir("NN-1", "nao-existe")


class TestLabels(unittest.TestCase):
    def test_tipos_antigos_leem_os_pares_novos(self):
        self.assertEqual(al.kind_of("Resume/NN-1/decisions_v2.md"), "decisions")
        self.assertEqual(al.kind_of("Resume/NN-1/decisoes_v2.md"), "decisions")
        self.assertEqual(al.name("Perguntas do fluxo", "decisions", "en"), "Flow questions")
        self.assertEqual(al.name("Perguntas do fluxo", "decisoes", "en"), "Flow questions")
        self.assertNotIn("decisoes", al.kinds())
        self.assertNotIn("testes-qa", al.kinds())


class TestDecisionsLog(unittest.TestCase):
    def add(self, plan, *argv):
        return run_capture(decisions_log.main, ["add", plan, "--stage", "Specify", "--context", "c", *argv])

    def test_registro_novo_em_ingles(self):
        with tempfile.TemporaryDirectory() as plan:
            rc, out = self.add(plan, "--kind", "lacuna", "--question", "q1", "--decision", "d", "--by", "premissa")
            self.assertEqual(rc, 0, out)
            self.assertTrue(os.path.isfile(os.path.join(plan, "questions.jsonl")))
            self.assertFalse(os.path.exists(os.path.join(plan, "perguntas.jsonl")))
            raw = decisions_log.read_log(plan, normalize=False)
            self.assertEqual((raw[0]["kind"], raw[0]["by"]), ("gap", "assumption"))
            self.add(plan, "--kind", "flow", "--question", "q2", "--decision", "d")
            self.assertEqual(decisions_log.read_log(plan)[1]["by"], "user")
            with self.assertRaises(SystemExit), mock.patch("sys.stderr"):  # valor fora das opções e dos aliases
                self.add(plan, "--kind", "outro", "--question", "q3", "--decision", "d")

    def test_registro_antigo_lido_e_mantido(self):
        with tempfile.TemporaryDirectory() as plan:
            old = {"id": "D-01", "stage": "Specify", "kind": "lacuna", "by": "premissa", "context": "c",
                   "question": "q1", "options": [], "recommended": "", "decision": "d"}
            write(os.path.join(plan, "perguntas.jsonl"), json.dumps(old, ensure_ascii=False) + "\n")
            self.add(plan, "--kind", "fluxo", "--question", "q2", "--decision", "d", "--by", "automatico")
            self.assertFalse(os.path.exists(os.path.join(plan, "questions.jsonl")))  # a feature segue no arquivo antigo
            raw = decisions_log.read_log(plan, normalize=False)
            self.assertEqual([(e["kind"], e["by"]) for e in raw], [("lacuna", "premissa"), ("flow", "automatic")])
            entries = decisions_log.read_log(plan)
            self.assertEqual([(e["kind"], e["by"]) for e in entries], [("gap", "assumption"), ("flow", "automatic")])
            self.assertEqual(run_capture(decisions_log.main, ["count", plan])[1].strip(), "gap=1 flow=1")
            md = run_capture(decisions_log.main, ["list", plan, "--md", "--idioma", "pt-BR"])[1]
            self.assertIn("d *(premissa assumida, sem pergunta)*", md)
            md_en = run_capture(decisions_log.main, ["list", plan, "--md", "--language", "en"])[1]
            self.assertIn("## Flow questions", md_en)


class TestResumeNames(unittest.TestCase):
    def test_feature_antiga_com_decisoes_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = git_repo(tmp)
            resume = os.path.join(tmp, "art", "repo", "Resume", "NN-1")
            write(os.path.join(resume, "decisoes_v1.md"), DEC_OK)
            run = lambda *argv: run_capture(validate_resume.main, [resume, "--root", repo, "--no-chain", *argv])  # noqa: E731
            rc, out = run("--docs", "decisions")
            self.assertEqual(rc, 0, out)
            self.assertIn("selected documents: decisoes.md", out)
            rc, out = run("--only", "decisoes")  # alias de --only
            self.assertEqual(rc, 0, out)
            rc, out = run("--only", "testes")
            self.assertEqual(rc, 1)
            self.assertIn("qa-tests.md: missing", out)
            with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                run("--only", "spec")


if __name__ == "__main__":
    unittest.main()
