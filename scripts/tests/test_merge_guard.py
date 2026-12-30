"""Regras absolutas do Jarvis (git_guard.py): nunca merge, aprovação ou auto-merge de pull request (R1) e nunca merge,
commit ou push direto em main/master (R2) - acima de qualquer agente da empresa, configuração ou resposta."""

import glob
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import git_guard  # noqa: E402
import open_pr  # noqa: E402
import push_feature  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
import worktree  # noqa: E402

# R1: o que nenhum script do Jarvis pode chamar. git_guard.py guarda estes padrões para o hook e fica de fora.
FORBIDDEN_CALLS = [
    (r"\bgh\s+pr\s+merge\b", "gh pr merge"),
    (r"/pulls/[^\"'\s]*/merge\b", "endpoint REST de merge"),
    (r"\bmergePullRequest\b", "mutation GraphQL de merge"),
    (r"\benablePullRequestAutoMerge\b", "auto-merge (GraphQL)"),
    (r"\bauto_merge\b", "auto-merge (REST)"),
    (r"[\"']event[\"']\s*:\s*[\"']APPROVE[\"']", "aprovação de review"),
    (r"--approve\b", "gh pr review --approve"),
]


def git(cwd, *argv):
    out = subprocess.run(["git", "-C", cwd] + list(argv), capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0:
        raise AssertionError(f"git {' '.join(argv)}: {out.stderr}")
    return out.stdout.strip()


def repo(path):
    os.makedirs(path, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")
    commit(path, "a.txt", "base")
    return path


def commit(path, name, text):
    with open(os.path.join(path, name), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    git(path, "add", name)
    git(path, "commit", "-q", "-m", f"chore: {name}")
    return git(path, "rev-parse", "HEAD")


class NoMergeInScriptsTest(unittest.TestCase):
    def test_nenhum_script_mescla_aprova_ou_liga_auto_merge(self):
        found = []
        for path in sorted(glob.glob(os.path.join(SCRIPTS, "*.py"))):
            if os.path.basename(path) == "git_guard.py":
                continue
            with open(path, encoding="utf-8") as f:
                for n, line in enumerate(f, 1):
                    for pattern, what in FORBIDDEN_CALLS:
                        if re.search(pattern, line):
                            found.append(f"{os.path.basename(path)}:{n} ({what}): {line.strip()[:100]}")
        self.assertEqual(found, [], "R1: o merge e a aprovação do pull request são sempre de uma pessoa")


class ForbiddenBranchTest(unittest.TestCase):
    def test_main_e_master_em_qualquer_forma(self):
        for name in ("main", "master", "MAIN", "refs/heads/main", "+refs/heads/master", "refs/remotes/origin/main"):
            self.assertTrue(git_guard.is_forbidden(name), name)
        self.assertTrue(git_guard.is_forbidden("origin/main", remote_prefixed=True))
        for name in ("feature/main", "main-fix", "develop", "release/1.0", "feature/NN-1", ""):
            self.assertFalse(git_guard.is_forbidden(name), name)

    def test_padrao_de_branch_que_vira_main_e_recusado(self):
        with self.assertRaises(worktree.WorktreeError):
            worktree.branch_name("{key}", "main")
        with self.assertRaises(open_pr.PrError):
            open_pr.branch_name({"branch": "{key}"}, "master")
        self.assertEqual(worktree.branch_name("feature/{key}", "NN-1"), "feature/NN-1")


class PushForbiddenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.remote = os.path.join(self.tmp.name, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", self.remote], check=True)
        self.repo = repo(os.path.join(self.tmp.name, "repo"))
        git(self.repo, "remote", "add", "origin", self.remote)
        self.plan = os.path.join(self.tmp.name, "Plan", "NN-1")
        os.makedirs(self.plan)

    def push(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            code = push_feature.main([self.plan, "--root", self.repo, "--no-chain"] + list(extra))
        return code, out.getvalue()

    def test_main_nunca_nem_com_autorizacao(self):
        for extra in ((), ("--allow-protected",)):
            code, out = self.push(*extra)
            self.assertEqual(code, 3, out)
            self.assertIn("result=FORBIDDEN", out)
        self.assertEqual(git(self.remote, "for-each-ref"), "")   # nada chegou ao remoto

    def test_master_tambem(self):
        git(self.repo, "branch", "-m", "master")
        code, out = self.push("--allow-protected")
        self.assertEqual((code, "result=FORBIDDEN" in out), (3, True), out)

    def test_outra_protegida_continua_aceitando_autorizacao(self):
        git(self.repo, "checkout", "-q", "-b", "develop")
        code, out = self.push()
        self.assertIn("result=PROTECTED", out)
        code, out = self.push("--allow-protected")
        self.assertEqual(code, 0, out)
        self.assertIn("result=PUSHED", out)


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = repo(os.path.join(self.tmp.name, "repo"))
        git(self.repo, "checkout", "-q", "-b", "feature/NN-1")
        self.card = commit(self.repo, "b.txt", "card")

    def test_main_com_o_trabalho_do_card_conta(self):
        before = git_guard.snapshot(self.repo)
        self.assertIn("refs/heads/main", before)
        git(self.repo, "branch", "-f", "main", "feature/NN-1")
        changes = git_guard.moved(self.repo, before)
        self.assertEqual([c[0] for c in changes], ["refs/heads/main"])
        self.assertIn("refs/heads/main", git_guard.describe(changes))

    def test_main_que_andou_com_trabalho_alheio_nao_conta(self):
        before = git_guard.snapshot(self.repo)
        git(self.repo, "checkout", "-q", "main")
        commit(self.repo, "c.txt", "colega")
        git(self.repo, "checkout", "-q", "feature/NN-1")
        self.assertEqual(git_guard.moved(self.repo, before), [])

    def test_ref_remota_atualizada_por_push_conta(self):
        remote = os.path.join(self.tmp.name, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
        git(self.repo, "remote", "add", "origin", remote)
        git(self.repo, "push", "-q", "origin", "main")
        git(self.repo, "fetch", "-q", "origin")
        before = git_guard.snapshot(self.repo)
        self.assertIn("refs/remotes/origin/main", before)
        git(self.repo, "push", "-q", "origin", "HEAD:main")
        self.assertEqual([c[0] for c in git_guard.moved(self.repo, before)], ["refs/remotes/origin/main"])

    def test_fora_de_repositorio(self):
        self.assertEqual(git_guard.snapshot(self.tmp.name), {})
        self.assertEqual(git_guard.moved(self.tmp.name, {}), [])


class SdlcGuardTest(unittest.TestCase):
    """O jarvis-sdlc conduz ferramentas sem hooks: confere main/master e o pull request depois de cada etapa de agente."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = repo(os.path.join(self.tmp.name, "repo"))
        git(self.repo, "checkout", "-q", "-b", "feature/NN-1")
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        cfg = {"agents": {"default": None, "tools": {}},
               "companies": [{"id": "acme", "sdlc": {"enabled": True, "approvers": ["Maria"], "attempts": 2}}]}
        self.ctx = sdlc_run.Context("NN-1", "acme", self.repo, self.dir, cfg=cfg, tool="claude")

    def tool(self, action=None):
        def run(prompt, stage, ctx):
            if action:
                action()
            os.makedirs(ctx.sdlc_dir, exist_ok=True)
            with open(ctx.stage_file, "w", encoding="utf-8") as f:
                f.write('{"status": "done", "summary": "ok"}')
            return {"ok": True, "limit": False, "exit": 0}
        return run

    def orch(self, tool, merged=None):
        return sdlc_run.Orchestrator(self.ctx, agent=tool, gate=lambda argv, ctx: (0, "ok"), acceptance=lambda c: False,
                                     jira=lambda *a, **k: None, out=lambda *_: None, merged=merged)

    def test_etapa_que_poe_o_card_na_main_reprova_sem_nova_tentativa(self):
        calls = []

        def merge_into_main():
            calls.append(1)
            commit(self.repo, "x.txt", "card")
            git(self.repo, "branch", "-f", "main", "HEAD")

        self.orch(self.tool(merge_into_main)).plan()
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"]), (sr.FAILED, "main-moved"))
        self.assertEqual(len(calls), 1)
        self.assertIn("refs/heads/main", result["error"])

    def test_etapa_que_mescla_o_pull_request_reprova(self):
        answers = [["https://github.com/acme/loja/pull/1"]]
        state = {"before": True}

        def merged():
            if state["before"]:
                state["before"] = False
                return []
            return answers[0]

        orch = self.orch(self.tool(), merged=merged)
        result = {"key": "NN-1", "stages": [], "pr_url": "https://github.com/acme/loja/pull/1"}
        code = orch.run_stage("review-1", True, False, result, kind="review")
        self.assertIsNotNone(code)
        self.assertEqual((result["status"], result["stop"]), (sr.FAILED, "pr-merged"))

    def test_pull_request_mesclado_antes_da_etapa_nao_conta(self):
        orch = self.orch(self.tool(), merged=lambda: ["https://github.com/acme/loja/pull/1"])
        result = {"key": "NN-1", "stages": [], "pr_url": "https://github.com/acme/loja/pull/1"}
        orch.run_stage("specify", True, False, result)
        self.assertNotEqual(result.get("stop"), "pr-merged")


class MergedUnreadTest(SdlcGuardTest):
    """Sem conseguir ler o forge, o orquestrador não confirma que o pull request não foi mesclado: para o card."""

    def test_forja_ilegivel_antes_da_etapa_para_sem_rodar_a_ferramenta(self):
        calls = []
        orch = self.orch(self.tool(lambda: calls.append(1)), merged=lambda: None)
        result = {"key": "NN-1", "stages": [], "pr_url": "https://github.com/acme/loja/pull/1"}
        self.assertIsNotNone(orch.run_stage("review-1", True, False, result, kind="review"))
        self.assertEqual((result["status"], result["stop"]), (sr.FAILED, "pr-merged"))
        self.assertIn("could not be read", result["error"])
        self.assertEqual(calls, [])

    def test_forja_ilegivel_depois_da_etapa_para(self):
        answers = iter([[], None])
        orch = self.orch(self.tool(), merged=lambda: next(answers))
        result = {"key": "NN-1", "stages": [], "pr_url": "https://github.com/acme/loja/pull/1"}
        self.assertIsNotNone(orch.run_stage("review-1", True, False, result, kind="review"))
        self.assertEqual((result["status"], result["stop"]), (sr.FAILED, "pr-merged"))
        self.assertIn("after the stage", result["error"])

    def test_sem_pull_request_nao_le_o_forge(self):
        orch = self.orch(self.tool(), merged=lambda: None)
        result = {"key": "NN-1", "stages": []}
        orch.run_stage("specify", True, False, result)
        self.assertNotEqual(result.get("stop"), "pr-merged")

    def test_le_de_novo_uma_vez_antes_de_desistir(self):
        import open_pr
        seen = []

        def flaky(*a, **k):
            seen.append(1)
            if len(seen) == 1:
                raise open_pr.PrError("FAILED", "timeout")
            return []
        with mock.patch.object(open_pr, "merged_prs", flaky):
            self.assertEqual(sdlc_run.make_merged(self.ctx)(), [])
        with mock.patch.object(open_pr, "merged_prs", side_effect=open_pr.PrError("FAILED", "down")):
            self.assertIsNone(sdlc_run.make_merged(self.ctx)())


class HookTest(unittest.TestCase):
    """PreToolUse das skills e agentes: nega o comando que quebra R1 ou R2; o resto passa."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = repo(os.path.join(self.tmp.name, "repo"))

    def denied(self, command, cwd=None):
        return git_guard.check_command(command, cwd or self.repo)

    def test_r1_merge_aprovacao_e_auto_merge(self):
        for cmd in ("gh pr merge 12 --squash", "gh pr merge --auto --merge", "gh pr review 3 --approve -b ok",
                    "gh api -X PUT repos/acme/loja/pulls/12/merge", "curl -X PUT https://api.github.com/repos/a/b/pulls/7/merge",
                    "gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {}) { clientMutationId } }'",
                    "gh api graphql -f query='mutation { mergePullRequest(input: {}) { clientMutationId } }'",
                    "glab mr merge 4", "az repos pr update --id 9 --auto-complete true"):
            self.assertIsNotNone(self.denied(cmd), cmd)

    def test_r1_o_que_pode(self):
        for cmd in ("gh pr create --draft --title t --body b", "gh pr view 3", "gh pr ready 3", "gh pr review 3 --comment -b x",
                    "gh pr list --state merged", "git log --merges", "git merge-base HEAD origin/main"):
            self.assertIsNone(self.denied(cmd), cmd)

    def test_r2_commit_e_merge_na_main(self):
        self.assertIsNotNone(self.denied('git commit -m "feat: x"'))
        self.assertIsNotNone(self.denied("git merge feature/NN-1"))
        self.assertIsNotNone(self.denied("git cherry-pick abc123"))
        self.assertIsNone(self.denied("git merge --abort"))
        self.assertIsNone(self.denied("git status && git log -1"))
        git(self.repo, "checkout", "-q", "-b", "feature/NN-1")
        self.assertIsNone(self.denied('git commit -m "feat: x"'))
        self.assertIsNone(self.denied("git merge origin/main"))     # trazer a base para a feature pode
        self.assertIsNotNone(self.denied(f'git -C "{self.repo}" checkout main && git commit -m x', cwd=self.tmp.name) or
                             self.denied("git checkout main; git push"))

    def test_r2_git_menos_c_e_cd(self):
        self.assertIsNotNone(self.denied(f'git -C "{self.repo}" commit -m x', cwd=self.tmp.name))
        self.assertIsNotNone(self.denied(f'cd "{self.repo}" && git merge x', cwd=self.tmp.name))
        git(self.repo, "checkout", "-q", "-b", "feature/NN-1")
        self.assertIsNone(self.denied(f'git -C "{self.repo}" commit -m x', cwd=self.tmp.name))

    def test_r2_push(self):
        git(self.repo, "checkout", "-q", "-b", "feature/NN-1")
        for cmd in ("git push origin main", "git push origin HEAD:main", "git push origin +HEAD:refs/heads/master",
                    "git push --all origin", "git push --mirror", "git push origin --delete main", "git push -f origin x:master"):
            self.assertIsNotNone(self.denied(cmd), cmd)
        for cmd in ("git push", "git push -u origin feature/NN-1", "git push origin HEAD", "git push origin HEAD:feature/NN-1",
                    "git push origin main-fix"):
            self.assertIsNone(self.denied(cmd), cmd)
        git(self.repo, "checkout", "-q", "main")
        self.assertIsNotNone(self.denied("git push"))
        self.assertIsNotNone(self.denied("git push origin HEAD"))

    def test_r2_mover_a_ref(self):
        self.assertIsNotNone(self.denied("git branch -f main feature/NN-1"))
        self.assertIsNotNone(self.denied("git update-ref refs/heads/master abc"))
        self.assertIsNone(self.denied("git branch -f feature/NN-1 main"[:-5] + " HEAD"))

    def test_hook_claude_nega_com_decisao(self):
        out, err = io.StringIO(), io.StringIO()
        payload = '{"tool_name": "Bash", "tool_input": {"command": "gh pr merge 1"}, "cwd": ' + json_str(self.repo) + "}"
        self.assertEqual(git_guard.cmd_hook("claude", stdin=payload, out=out, err=err), 0)
        answer = __import__("json").loads(out.getvalue())["hookSpecificOutput"]
        self.assertEqual((answer["hookEventName"], answer["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("merge", answer["permissionDecisionReason"])

    def test_hook_codex_sai_com_2(self):
        out, err = io.StringIO(), io.StringIO()
        payload = '{"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}, "cwd": ' + json_str(self.repo) + "}"
        self.assertEqual(git_guard.cmd_hook("codex", stdin=payload, out=out, err=err), 2)
        self.assertIn("main", err.getvalue())
        self.assertEqual(out.getvalue(), "")

    def test_hook_deixa_passar_o_resto(self):
        for payload in ('{"tool_name": "Bash", "tool_input": {"command": "git status"}}', '{"tool_name": "Read"}', "nao json", ""):
            out = io.StringIO()
            self.assertEqual(git_guard.cmd_hook("claude", stdin=payload, out=out, err=io.StringIO()), 0)
            self.assertEqual(out.getvalue(), "")


def json_str(text):
    return __import__("json").dumps(text)


class HookWiringTest(unittest.TestCase):
    """O hook está nas três skills, nos agentes instalados e no Codex."""

    def test_skills(self):
        root = os.path.dirname(SCRIPTS)
        for skill in ("jarvis", "jarvis-dev", "jarvis-docs"):
            with open(os.path.join(root, "skills", skill, "SKILL.md"), encoding="utf-8") as f:
                front = f.read().split("\n---", 1)[0]
            self.assertIn('/scripts/git_guard.py" hook', front, skill)

    def test_agentes_e_codex(self):
        sys.path.insert(0, os.path.join(os.path.dirname(SCRIPTS), "setups"))
        import install
        out = install.agent_md_for("claude", "---\nname: x\ndescription: y\n---\n# X\n", "/b")
        self.assertIn("/b/scripts/git_guard.py", out)
        for mode in ("all", "stats"):
            pre = install.codex_hooks("/b", mode)["PreToolUse"][0]["hooks"]
            self.assertTrue(any("git_guard.py" in h["command"] for h in pre), mode)


if __name__ == "__main__":
    unittest.main()
