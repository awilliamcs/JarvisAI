#!/usr/bin/env python3
"""Testes do worktree por feature e da trava por pasta de trabalho (worktree.py), e da trava aplicada pelo run_gate.py,
check_commit.py e push_feature.py: duas features nunca dividem a mesma árvore de trabalho.

Rode: python3 scripts/tests/test_worktree_lock.py
"""

import datetime
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import check_commit  # noqa: E402
import push_feature  # noqa: E402
import worktree  # noqa: E402
from test_run_gate import Env  # noqa: E402
from test_validators import commit_all, git, git_repo, run_capture, write  # noqa: E402


def cli(*argv):
    rc, out = run_capture(worktree.main, list(argv))
    return rc, out.strip().splitlines()[-1], out


class SettingsTest(unittest.TestCase):
    def test_ligado_por_padrao(self):
        self.assertEqual(worktree.settings(None), {"enabled": True, "dir": None, "branch": "feature/{key}",
                                                     "copy": [], "setup": None})
        self.assertFalse(worktree.settings({"enabled": False})["enabled"])
        self.assertFalse(worktree.settings(False)["enabled"])
        self.assertTrue(worktree.settings({"enabled": None, "dir": "../wt", "branch": "jarvis/{key}"})["enabled"])

    def test_padrao_de_branch_precisa_da_chave(self):
        self.assertEqual(worktree.branch_name("jarvis/{key}", "NN-1"), "jarvis/NN-1")
        with self.assertRaises(worktree.WorktreeError):
            worktree.branch_name("develop", "NN-1")


class LockTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = git_repo(self._tmp.name)

    def test_trava_fica_no_git_dir_e_nao_aparece_no_status(self):
        worktree.take(self.repo, "NN-1")
        self.assertTrue(worktree.lock_path(self.repo).replace("\\", "/").endswith(".git/jarvis-feature.lock"))
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertEqual(worktree.read_lock(self.repo)["feature"], "NN-1")

    def test_outra_feature_e_recusada_a_mesma_renova(self):
        worktree.take(self.repo, "NN-1")
        first = worktree.read_lock(self.repo)
        worktree.take(self.repo, "nn-1")  # o mesmo ID, sem diferenciar maiúsculas
        self.assertEqual(worktree.read_lock(self.repo)["since"], first["since"])
        with self.assertRaises(worktree.WorktreeError) as ctx:
            worktree.take(self.repo, "NN-2")
        self.assertEqual(ctx.exception.result, "BUSY")
        self.assertIn("in use by feature NN-1", str(ctx.exception))
        self.assertIn("worktree.py ensure NN-2", str(ctx.exception))
        self.assertIsNotNone(worktree.guard(self.repo, "NN-2", take_it=False))
        self.assertIsNone(worktree.guard(self.repo, "NN-1", take_it=False))

    def test_trava_abandonada_e_assumida(self):
        old = (datetime.datetime.now() - datetime.timedelta(hours=worktree.LOCK_STALE_HOURS + 1)).replace(microsecond=0).isoformat()
        write(worktree.lock_path(self.repo), json.dumps({"feature": "NN-1", "since": old, "touched": old}))
        stale = worktree.take(self.repo, "NN-2")
        self.assertEqual(stale["feature"], "NN-1")
        self.assertEqual(worktree.read_lock(self.repo)["feature"], "NN-2")

    def test_unlock_so_do_dono_ou_com_force(self):
        worktree.take(self.repo, "NN-1")
        self.assertEqual(cli("unlock", "NN-2", "--root", self.repo)[1], "result=BUSY")
        self.assertEqual(cli("status", "--root", self.repo)[1].split(" since=")[0], "result=LOCKED feature=NN-1")
        self.assertEqual(cli("unlock", "NN-2", "--root", self.repo, "--force")[1], "result=UNLOCKED")
        self.assertEqual(cli("status", "--root", self.repo)[1], "result=FREE")


class RepoCase(unittest.TestCase):
    """Repositório com remoto e a main publicada; a configuração da empresa num arquivo temporário."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = self._tmp.name
        self.remote = os.path.join(tmp, "loja.git")
        git(tmp, "init", "-q", "--bare", "--initial-branch=main", self.remote)
        self.repo = git_repo(tmp, "loja")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        commit_all(self.repo, "chore: a")
        git(self.repo, "remote", "add", "origin", self.remote)
        git(self.repo, "push", "-q", "-u", "origin", "main")
        git(self.repo, "remote", "set-head", "origin", "main")
        self.cfg = os.path.join(tmp, "jarvis.config.json")
        self.config({})

    def config(self, block):
        write(self.cfg, json.dumps({"companies": [{"id": "acme", "worktree": block}]}))

    def ensure(self, key="NN-1"):
        return cli("ensure", key, "--company", "acme", "--root", self.repo, "--config", self.cfg)


class EnsureTest(RepoCase):
    def test_cria_fora_do_repositorio_trava_e_reaproveita(self):
        rc, last, out = self.ensure()
        self.assertEqual(rc, 0, out)
        path = os.path.join(os.path.dirname(self.repo), "loja-worktrees", "NN-1")
        self.assertIn("result=CREATED", last)
        self.assertTrue(worktree.same(last.split("path=")[1].split(" branch=")[0], path))
        self.assertTrue(last.endswith("branch=feature/NN-1"))
        self.assertEqual(git(path, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "origin/main"))
        self.assertEqual(worktree.read_lock(path)["feature"], "NN-1")
        self.assertIsNone(worktree.read_lock(self.repo))           # o checkout principal segue livre
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD"), "main")
        self.assertIn("result=EXISTING", self.ensure()[1])
        self.assertIn("result=CREATED", self.ensure("NN-2")[1])     # outra feature, outra pasta, em paralelo

    def test_parte_da_base_em_que_o_checkout_principal_esta(self):
        git(self.repo, "checkout", "-q", "-b", "develop")
        write(os.path.join(self.repo, "d.txt"), "d\n")
        commit_all(self.repo, "chore: develop")
        git(self.repo, "push", "-q", "-u", "origin", "develop")
        last = self.ensure()[1]
        path = last.split("path=")[1].split(" branch=")[0]
        self.assertEqual(git(path, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "origin/develop"))
        git(self.repo, "checkout", "-q", "-b", "feature/outra")      # numa branch de outra feature: parte do padrão
        last = self.ensure("NN-3")[1]
        path = last.split("path=")[1].split(" branch=")[0]
        self.assertEqual(git(path, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "origin/main"))

    def test_feature_comecada_no_checkout_principal_segue_nele(self):
        git(self.repo, "checkout", "-q", "-b", "feature/NN-1")
        rc, last, _ = self.ensure()
        self.assertIn("result=MAIN", last)
        self.assertEqual(worktree.read_lock(self.repo)["feature"], "NN-1")

    def test_desligado_trabalha_no_repositorio_com_a_trava(self):
        self.config({"enabled": False})
        rc, last, _ = self.ensure()
        self.assertEqual(rc, 0)
        self.assertIn("result=DISABLED", last)
        self.assertEqual(worktree.read_lock(self.repo)["feature"], "NN-1")
        rc, last, out = self.ensure("NN-2")
        self.assertEqual((rc, last), (3, "result=BUSY"), out)

    def test_remove_so_limpo(self):
        path = self.ensure()[1].split("path=")[1].split(" branch=")[0]
        write(os.path.join(path, "wip.txt"), "x\n")
        self.assertEqual(cli("remove", "NN-1", "--company", "acme", "--root", self.repo, "--config", self.cfg)[1], "result=KEPT")
        os.remove(os.path.join(path, "wip.txt"))
        self.assertEqual(cli("remove", "NN-1", "--company", "acme", "--root", self.repo, "--config", self.cfg)[1], "result=REMOVED")
        self.assertFalse(os.path.exists(path))
        self.assertEqual(git(self.repo, "rev-parse", "--verify", "feature/NN-1")[:7] != "", True)  # a branch fica


class ListPruneTest(RepoCase):
    """Só os worktrees concluídos saem: limpos, com a branch já na base e sem trava viva."""

    def path(self, key):
        return self.ensure(key)[1].split("path=")[1].split(" branch=")[0]

    def run_cli(self, action, *extra):
        return cli(action, "--company", "acme", "--root", self.repo, "--config", self.cfg, *extra)

    def test_lista_e_remove_so_o_que_terminou(self):
        live = self.path("NN-1")                     # trava viva: recém-criado, ainda sem commits
        done = self.path("NN-2")
        write(os.path.join(done, "b.txt"), "b\n")
        commit_all(done, "feat(b): pronto")
        git(self.repo, "merge", "-q", "--ff-only", "feature/NN-2")
        git(self.repo, "push", "-q", "origin", "main")
        worktree.release(done, "NN-2")               # publicado: o push libera a trava
        dirty = self.path("NN-3")
        worktree.release(dirty, "NN-3")
        write(os.path.join(dirty, "wip.txt"), "x\n")
        rc, last, out = self.run_cli("list")
        self.assertEqual((rc, last), (0, "result=LISTED count=4"), out)
        self.assertIn("lock NN-1", out)
        self.assertIn("uncommitted changes", out)
        rc, last, out = self.run_cli("prune", "--dry-run")
        self.assertEqual(last, "result=PRUNED removed=1 dry_run=yes", out)
        self.assertTrue(os.path.isdir(done))
        rc, last, out = self.run_cli("prune")
        self.assertEqual((rc, last), (0, "result=PRUNED removed=1"), out)
        self.assertFalse(os.path.exists(done))
        self.assertTrue(os.path.isdir(live) and os.path.isdir(dirty))
        self.assertTrue(git(self.repo, "branch", "--list", "feature/NN-2"))  # a branch fica

    def test_catch_up_so_sem_commits_proprios(self):
        path = self.path("NN-1")
        write(os.path.join(self.repo, "m.txt"), "m\n")
        commit_all(self.repo, "chore: base andou")
        git(self.repo, "push", "-q", "origin", "main")
        git(path, "fetch", "-q", "origin")
        self.assertEqual(worktree.catch_up(path, "origin/main"), "UPDATED")
        self.assertEqual(worktree.catch_up(path, "origin/main"), "CURRENT")
        write(os.path.join(path, "x.txt"), "x\n")
        self.assertEqual(worktree.catch_up(path, "origin/main"), "DIRTY")
        commit_all(path, "feat(x): meu")
        self.assertEqual(worktree.catch_up(path, "origin/main"), "OWN_COMMITS")
        self.assertEqual(worktree.catch_up(path, "origin/nada"), "NONE")


class GuardedScriptsTest(unittest.TestCase):
    def test_run_gate_toma_a_trava_e_recusa_outra_feature(self):
        e = Env()
        self.addCleanup(e.close)
        git(e.repo, "init", "-q", "-b", "main")
        git(e.repo, "commit", "-q", "--allow-empty", "-m", "chore: init")
        e.tasks(quick=e.pyprint("1 passed"))
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 0, out)
        self.assertEqual(worktree.read_lock(e.repo)["feature"], "NN-1234")
        worktree.release(e.repo, "NN-1234")
        worktree.take(e.repo, "NN-9")
        rc, out = e.run("NN-1234", "--level", "quick")
        self.assertEqual(rc, 2, out)
        self.assertIn("in use by feature NN-9", out)
        self.assertIn("result=FAIL", out)

    def test_check_commit_recusa_commit_de_outra_feature(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = git_repo(tmp)
            worktree.take(repo, "NN-9")
            rc, out = run_capture(check_commit.main, ["--message", "feat(a): b\n\nRefs: NN-1", "--card", "NN-1", "--root", repo, "--no-eol"])
            self.assertEqual(rc, 1, out)
            self.assertIn("in use by feature NN-9", out)
            rc, out = run_capture(check_commit.main, ["--message", "feat(a): b\n\nRefs: NN-9", "--card", "NN-9", "--root", repo, "--no-eol"])
            self.assertEqual(rc, 0, out)

    def test_push_recusa_outra_feature_e_libera_ao_publicar(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = git_repo(tmp)
            remote = os.path.join(tmp, "r.git")
            git(tmp, "init", "-q", "--bare", remote)
            git(repo, "remote", "add", "origin", remote)
            git(repo, "checkout", "-q", "-b", "feature/nn-1")
            write(os.path.join(repo, "a.txt"), "1\n")
            commit_all(repo, "feat: a")
            worktree.take(repo, "NN-9")
            rc, out = run_capture(push_feature.main, ["NN-1", "--root", repo, "--no-chain"])
            self.assertEqual(rc, 1, out)
            self.assertIn("result=BLOCKED motivo=folder-in-use", out)
            worktree.release(repo, "NN-9")
            worktree.take(repo, "NN-1")
            rc, out = run_capture(push_feature.main, ["NN-1", "--root", repo, "--no-chain"])
            self.assertEqual(rc, 0, out)
            self.assertIsNone(worktree.read_lock(repo))


if __name__ == "__main__":
    unittest.main()
