#!/usr/bin/env python3
"""Testes da branch contra a base da pull request: conflito detectado antes do push (push_feature.py, saída 5),
publicação mesmo assim com --allow-conflict, o Build no merge com a base (run_gate.py --level merged) e o preparo de
um worktree novo (worktree.prepare: arquivos fora do git e comando de setup).

Rode: python3 scripts/tests/test_base_merge.py
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import push_feature  # noqa: E402
import worktree  # noqa: E402
from test_run_gate import PY, Env  # noqa: E402
from test_validators import commit_all, git, run_capture, write  # noqa: E402


def published_base(tmp, repo):
    """Remoto bare com a main publicada (a.txt) e o HEAD remoto apontando para ela."""
    remote = os.path.join(tmp, "remote.git")
    git(tmp, "init", "-q", "--bare", "--initial-branch=main", remote)
    git(repo, "remote", "add", "origin", remote)
    write(os.path.join(repo, "a.txt"), "linha\n")
    commit_all(repo, "chore: base")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "remote", "set-head", "origin", "main")
    return remote


def move_base(tmp, remote, name, text):
    """Outra pessoa publica na main depois que a branch saiu dela."""
    other = os.path.join(tmp, "other")
    if not os.path.isdir(other):
        git(tmp, "clone", "-q", "-b", "main", remote, other)
    write(os.path.join(other, name), text)
    commit_all(other, f"chore: {name} na main")
    git(other, "push", "-q", "origin", "main")


class ConflictBeforePushTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        self.remote = published_base(self.tmp, self.repo)
        git(self.repo, "checkout", "-q", "-b", "feature/nn-1")
        write(os.path.join(self.repo, "a.txt"), "da feature\n")
        commit_all(self.repo, "feat(a): muda a linha")
        self.plan = os.path.join(self.tmp, "Plan", "NN-1")
        os.makedirs(self.plan)

    def push(self, *extra):
        rc, out = run_capture(push_feature.main, [self.plan, "--root", self.repo, "--no-chain", *extra])
        return rc, out.strip().splitlines()[-1], out

    def test_conflito_com_a_base_para_antes_do_push(self):
        move_base(self.tmp, self.remote, "a.txt", "da main\n")
        rc, last, out = self.push()
        self.assertEqual(rc, 5, out)
        self.assertTrue(last.startswith("result=CONFLICT"), last)
        self.assertIn("base=origin/main", last)
        self.assertIn("files=1", last)
        self.assertIn("a.txt", out)
        self.assertEqual(git(self.repo, "ls-remote", "origin", "feature/nn-1"), "")  # nada foi publicado

    def test_allow_conflict_publica_com_aviso(self):
        move_base(self.tmp, self.remote, "a.txt", "da main\n")
        rc, last, out = self.push("--allow-conflict")
        self.assertEqual(rc, 0, out)
        self.assertIn("published anyway", out)
        self.assertEqual(push_feature.read_push(self.plan)["result"], "PUSHED")

    def test_base_que_andou_sem_conflito_publica(self):
        move_base(self.tmp, self.remote, "b.txt", "outro arquivo\n")
        rc, last, out = self.push()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("conflicts with", out)

    def test_base_pedida_que_nao_existe_so_avisa(self):
        rc, last, out = self.push("--base-branch", "develop")
        self.assertEqual(rc, 0, out)
        self.assertIn("base origin/develop not found", out)

    def test_conflicts_with_lista_os_arquivos(self):
        move_base(self.tmp, self.remote, "a.txt", "da main\n")
        git(self.repo, "fetch", "-q", "origin")
        self.assertEqual(worktree.conflicts_with(self.repo, "origin/main"), ("CONFLICT", ["a.txt"]))
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--ff-only", "origin/main")
        self.assertEqual(worktree.conflicts_with(self.repo, "origin/main")[0], "CLEAN")


class MergedLevelTest(unittest.TestCase):
    """O Build roda numa árvore descartável com o HEAD mesclado com a base, como o CI da pull request."""

    def setUp(self):
        self.env = Env()
        self.addCleanup(self.env.close)
        repo = self.env.repo
        git(repo, "init", "-q", "-b", "main")
        git(repo, "config", "core.autocrlf", "false")
        self.remote = published_base(self.env.tmp, repo)
        git(repo, "checkout", "-q", "-b", "feature/nn-1234")
        write(os.path.join(repo, "f.txt"), "feature\n")
        commit_all(repo, "feat(f): novo")
        build = f"{PY} -c \"import os,sys; sys.exit(0 if os.path.exists('b.txt') and os.path.exists('f.txt') else 3)\""
        self.env.tasks("echo quick", build=build)

    def test_build_no_merge_ve_o_codigo_da_base(self):
        move_base(self.env.tmp, self.remote, "b.txt", "da main\n")
        rc, out = self.env.run("NN-1234", "--level", "merged")
        self.assertEqual(rc, 0, out)
        rec = self.env.log()[-1]
        self.assertEqual((rec["level"], rec["exit"]), ("merged", 0))
        self.assertEqual(rec["merged_base"], git(self.env.repo, "rev-parse", "origin/main"))
        self.assertFalse(os.path.exists(os.path.join(self.env.repo, "b.txt")))  # a árvore da feature fica intacta
        self.assertEqual(len(git(self.env.repo, "worktree", "list").splitlines()), 1)  # a árvore descartável sumiu

    def test_build_na_branch_sozinha_falharia(self):
        move_base(self.env.tmp, self.remote, "b.txt", "da main\n")
        rc, out = self.env.run("NN-1234", "--level", "build")
        self.assertNotEqual(rc, 0, out)  # sem o b.txt da base: prova que o nível merged mede outra coisa

    def test_conflito_no_merge_registra_falha(self):
        write(os.path.join(self.env.repo, "a.txt"), "da feature\n")
        commit_all(self.env.repo, "feat(a): muda")
        move_base(self.env.tmp, self.remote, "a.txt", "da main\n")
        rc, out = self.env.run("NN-1234", "--level", "merged")
        self.assertEqual(rc, 1, out)
        rec = self.env.log()[-1]
        self.assertEqual((rec["level"], rec["result"], rec["conflict"]), ("merged", "FAIL", True))


class PrepareTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.main = os.path.join(self._tmp.name, "loja")
        self.wt = os.path.join(self._tmp.name, "loja-nn-1")
        os.makedirs(self.wt)
        write(os.path.join(self.main, ".env.local"), "PORTA=3000\n")
        write(os.path.join(self.main, "config", "dev.json"), "{}\n")

    def test_copia_sem_sobrescrever_e_roda_o_setup(self):
        write(os.path.join(self.wt, "config", "dev.json"), "{\"ja\": 1}\n")
        setup = f"{PY} -c \"open('pronto.txt','w').write('ok')\""
        warnings = worktree.prepare(self.wt, self.main, {"copy": [".env.local", "config/*.json"], "setup": setup},
                                    log=lambda *_: None)
        self.assertEqual(warnings, [])
        with open(os.path.join(self.wt, ".env.local"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "PORTA=3000\n")
        with open(os.path.join(self.wt, "config", "dev.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "{\"ja\": 1}\n")  # o que já existe no worktree fica
        self.assertTrue(os.path.exists(os.path.join(self.wt, "pronto.txt")))

    def test_setup_que_falha_vira_aviso(self):
        warnings = worktree.prepare(self.wt, self.main, {"setup": f"{PY} -c \"import sys; sys.exit(7)\""},
                                    log=lambda *_: None)
        self.assertEqual(len(warnings), 1)
        self.assertIn("exited with 7", warnings[0])

    def test_padrao_fora_da_pasta_principal_e_ignorado(self):
        write(os.path.join(self._tmp.name, "segredo.txt"), "x\n")
        worktree.prepare(self.wt, self.main, {"copy": ["../segredo.txt"]}, log=lambda *_: None)
        self.assertEqual(sorted(os.listdir(self.wt)), [])


if __name__ == "__main__":
    unittest.main()
