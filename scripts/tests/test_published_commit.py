#!/usr/bin/env python3
"""Testes do commit publicado: o Build aprovado é o do código do HEAD (git_tree + validate_state), o push confirma o
remoto e grava push.json (push_feature.py) e o pull request só abre a partir desse commit (open_pr.py).

Rode: python3 scripts/tests/test_published_commit.py
"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import git_tree  # noqa: E402
import open_pr  # noqa: E402
import push_feature  # noqa: E402
import validate_state  # noqa: E402
from test_sdlc_pipeline import FakeResponse  # noqa: E402
from test_validators import commit_all, git, git_repo, run_capture, write  # noqa: E402


class ContentTreeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = git_repo(self._tmp.name)
        # the helper commits with autocrlf off; git_tree reads the repository's own config: keep them the same
        git(self.repo, "config", "core.autocrlf", "false")
        write(os.path.join(self.repo, ".gitignore"), "build/\n")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        commit_all(self.repo, "chore: a")

    def test_limpo_e_a_arvore_do_head(self):
        self.assertEqual(git_tree.content_tree(self.repo), git_tree.head_tree(self.repo))

    def test_mesmo_codigo_antes_e_depois_do_commit(self):
        write(os.path.join(self.repo, "a.txt"), "2\n")
        write(os.path.join(self.repo, "novo.txt"), "n\n")          # não rastreado entra
        write(os.path.join(self.repo, "build", "out.bin"), "x")   # ignorado fica de fora
        before = git_tree.content_tree(self.repo)
        self.assertNotEqual(before, git_tree.head_tree(self.repo))
        commit_all(self.repo, "feat: b")
        self.assertEqual(before, git_tree.head_tree(self.repo))
        self.assertTrue(git_tree.same_code_as_head(self.repo, before))

    def test_nao_mexe_no_index_real(self):
        write(os.path.join(self.repo, "a.txt"), "3\n")
        git(self.repo, "add", "a.txt")
        write(os.path.join(self.repo, "b.txt"), "b\n")
        staged = git(self.repo, "diff", "--cached", "--name-only")
        git_tree.content_tree(self.repo)
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only"), staged)
        self.assertIn("?? b.txt", git(self.repo, "status", "--porcelain"))

    def test_fora_do_git_e_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(git_tree.content_tree(tmp))
            self.assertIsNone(git_tree.head_tree(tmp))


class GateAtHeadTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = git_repo(self._tmp.name)
        write(os.path.join(self.repo, "a.txt"), "1\n")
        commit_all(self.repo, "feat: a")
        self.fdir = os.path.join(self._tmp.name, "NN-1")
        os.makedirs(self.fdir)

    def check(self, records, profile="full"):
        write(os.path.join(self.fdir, "gate-log.jsonl"), "\n".join(json.dumps(r) for r in records) + "\n")
        errors, warnings = [], []
        validate_state._check_gate_log(self.fdir, errors, warnings, "NN-1", profile, self.repo)
        return errors, warnings

    def rec(self, level="build", content=None, exit=0, result="PASS"):
        return {"level": level, "exit": exit, "result": result, "tests_total": 5, "content": content}

    def test_build_no_codigo_do_head_passa(self):
        tree = git_tree.head_tree(self.repo)
        self.assertEqual(self.check([self.rec(content=tree)]), ([], []))

    def test_commit_depois_do_build_e_erro(self):
        tree = git_tree.head_tree(self.repo)
        write(os.path.join(self.repo, "a.txt"), "corrigido\n")
        commit_all(self.repo, "fix: a")
        errors, _ = self.check([self.rec(content=tree), self.rec("quick", content=git_tree.head_tree(self.repo))])
        self.assertTrue(any("no build gate passed on the code of HEAD" in e for e in errors), errors)

    def test_perfil_compacto_aceita_quick_no_head(self):
        tree = git_tree.head_tree(self.repo)
        self.assertEqual(self.check([self.rec("quick", content=tree)], profile="quick"), ([], []))

    def test_build_que_falhou_no_head_nao_conta(self):
        tree = git_tree.head_tree(self.repo)
        errors, _ = self.check([self.rec(content=tree, result="FAIL"), self.rec("quick", content=tree)])
        self.assertTrue(any("on the code of HEAD" in e for e in errors), errors)

    def test_log_antigo_sem_content_so_avisa(self):
        errors, warnings = self.check([{"level": "build", "exit": 0, "tests_total": 5}])
        self.assertEqual(errors, [])
        self.assertTrue(any("records no code tree" in w for w in warnings), warnings)


class PushRecordTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name
        self.repo = git_repo(self.tmp)
        self.remote = os.path.join(self.tmp, "remote.git")
        git(self.tmp, "init", "-q", "--bare", self.remote)
        git(self.repo, "remote", "add", "origin", self.remote)
        git(self.repo, "checkout", "-q", "-b", "feature/nn-1")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        self.head = commit_all(self.repo, "feat(a): um")
        self.plan = os.path.join(self.tmp, "Plan", "NN-1")
        os.makedirs(self.plan)

    def push(self):
        rc, out = run_capture(push_feature.main, [self.plan, "--root", self.repo, "--no-chain"])
        return rc, out.strip().splitlines()[-1]

    def test_grava_o_commit_publicado_e_confirmado(self):
        rc, last = self.push()
        self.assertEqual(rc, 0, last)
        self.assertIn(f"sha={self.head}", last)
        data = push_feature.read_push(self.plan)
        self.assertEqual((data["sha"], data["branch"], data["remote"], data["verified"], data["result"]),
                         (self.head, "feature/nn-1", "origin", True, "PUSHED"))

    def test_branch_movida_no_remoto_depois_da_validacao_para(self):
        self.assertEqual(self.push()[0], 0)
        other = os.path.join(self.tmp, "other")
        git(self.tmp, "clone", "-q", "-b", "feature/nn-1", self.remote, other)
        write(os.path.join(other, "x.txt"), "x\n")
        commit_all(other, "chore: alguém")
        git(other, "push", "-q", "origin", "feature/nn-1")
        rc, last = self.push()  # a referência local ainda diz que está em dia
        self.assertEqual(rc, 4, last)
        self.assertTrue(last.startswith("result=REMOTE_MOVED"), last)


class FakePr:
    def __init__(self, head_sha):
        self.head_sha, self.calls = head_sha, []

    def __call__(self, req, timeout=None):
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        self.calls.append((req.get_method(), req.full_url, body))
        if req.get_method() == "GET":
            return FakeResponse([])
        return FakeResponse({"html_url": "https://github.com/acme/loja/pull/8", "number": 8, "node_id": "PR_x",
                             "draft": bool(body.get("draft")), "head": {"sha": self.head_sha}})


class PrFromPublishedCommitTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = self._tmp.name
        remote = os.path.join(tmp, "loja.git")
        git(tmp, "init", "-q", "--bare", "--initial-branch=main", remote)
        self.repo = git_repo(tmp, "loja")
        git(self.repo, "remote", "add", "origin", remote)
        git(self.repo, "push", "-q", "-u", "origin", "main")
        git(self.repo, "remote", "set-head", "origin", "main")
        git(self.repo, "checkout", "-q", "-b", "feature/NN-1")
        write(os.path.join(self.repo, "b.txt"), "2\n")
        self.head = commit_all(self.repo, "feat: b")
        git(self.repo, "push", "-q", "-u", "origin", "feature/NN-1")
        git(self.repo, "remote", "set-url", "origin", "https://github.com/acme/loja.git")
        self.block = {"enabled": True, "pr": {"token": "ghp_x"}}
        self.text = "# feat: b\n\n## What\n\nB.\n"

    def test_abre_do_commit_publicado_e_devolve_os_detalhes(self):
        fake, details = FakePr(self.head), {}
        result = open_pr.open_pr(self.repo, self.block, "acme", "NN-1", self.text, opener=fake, env={},
                                 pushed={"sha": self.head}, draft=True, details=details)
        self.assertEqual(result, ("OPENED", "https://github.com/acme/loja/pull/8"))
        self.assertTrue(fake.calls[-1][2]["draft"])
        self.assertEqual((details["number"], details["head_sha"], details["node_id"]), (8, self.head, "PR_x"))

    def test_head_diferente_do_publicado_recusa_sem_chamar_a_forja(self):
        fake = FakePr(self.head)
        with self.assertRaises(open_pr.PrError) as ctx:
            open_pr.open_pr(self.repo, self.block, "acme", "NN-1", self.text, opener=fake, env={}, pushed={"sha": "0" * 40})
        self.assertEqual(ctx.exception.result, "NOT_PUSHED")
        self.assertEqual(fake.calls, [])

    def test_pull_request_com_outro_head_falha(self):
        with self.assertRaises(open_pr.PrError) as ctx:
            open_pr.open_pr(self.repo, self.block, "acme", "NN-1", self.text, opener=FakePr("f" * 40), env={},
                            pushed={"sha": self.head})
        self.assertEqual(ctx.exception.result, "FAILED")


if __name__ == "__main__":
    unittest.main()
