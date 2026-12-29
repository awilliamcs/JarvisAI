#!/usr/bin/env python3
"""jarvis-sdlc, several cards on one machine and an independent review: one worktree per card (sdlc.worktree) - created
outside the repository, reused, never over the main checkout, removed at the close when clean - and the review on a
tool that wrote none of the card's code (sdlc.review.independent_tool), the credential pool never falling back to an
author. Git is real; the LLM and the forge are fake."""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import agent_pool  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import open_pr  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
from test_sdlc import CARD, FakeGates, FakeTool, config  # noqa: E402
from test_sdlc_pipeline import git, write  # noqa: E402

HIGH = {"level": "High", "file": "src/a.py", "line": 10, "title": "Limit not checked", "detail": "An order above the limit is approved."}


def review(*findings):
    return {"status": "done", "summary": "reviewed", "findings": list(findings)}


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.remote = os.path.join(self.tmp.name, "loja.git")
        subprocess.run(["git", "init", "--bare", "--quiet", "--initial-branch=main", self.remote], check=True)
        self.repo = os.path.join(self.tmp.name, "loja")
        subprocess.run(["git", "clone", "--quiet", self.remote, self.repo], check=True, capture_output=True)
        git(self.repo, "config", "user.email", "t@t")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "checkout", "--quiet", "-B", "main")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "chore: start")
        git(self.repo, "push", "--quiet", "-u", "origin", "main")
        git(self.repo, "remote", "set-head", "origin", "main")
        self.block = {"enabled": True, "worktree": {"enabled": True}}


class WorktreeSettingsTest(unittest.TestCase):
    def test_off_unless_true(self):
        self.assertFalse(open_pr.worktree_on({}))
        self.assertFalse(open_pr.worktree_on({"worktree": {"enabled": None}}))
        self.assertFalse(open_pr.worktree_on({"worktree": "yes"}))
        self.assertTrue(open_pr.worktree_on({"worktree": True}))
        self.assertEqual(open_pr.worktree_settings({"worktree": {"enabled": True, "dir": " wt "}}),
                         {"enabled": True, "dir": "wt", "copy": [], "setup": None})

    def test_null_inherits_the_company_worktree_on_by_default_and_off_under_ci(self):
        self.assertTrue(open_pr.worktree_on({}, {}, env={}))
        self.assertTrue(open_pr.worktree_on({"worktree": {"enabled": None}}, {"enabled": None}, env={}))
        self.assertFalse(open_pr.worktree_on({}, {"enabled": False}, env={}))
        self.assertFalse(open_pr.worktree_on({}, {}, env={"CI": "true"}))
        self.assertFalse(open_pr.worktree_on({}, {}, env={"GITHUB_ACTIONS": "true"}))
        self.assertTrue(open_pr.worktree_on({}, {}, env={"CI": "false"}))
        self.assertTrue(open_pr.worktree_on({"worktree": True}, {"enabled": False}, env={"CI": "1"}))  # the card's own word wins
        self.assertFalse(open_pr.worktree_on({"worktree": False}, {}, env={}))
        cfg = open_pr.worktree_settings({}, {"dir": "../trees", "copy": [".env"], "setup": "npm ci"}, env={})
        self.assertEqual(cfg, {"enabled": True, "dir": "../trees", "copy": [".env"], "setup": "npm ci"})
        self.assertEqual(open_pr.worktree_settings({"worktree": {"dir": "cards"}}, {"dir": "../trees"}, env={})["dir"], "cards")


class WorktreeTest(RepoCase):
    def test_card_gets_its_own_worktree_outside_the_repository_and_reuses_it(self):
        result, path, branch = open_pr.ensure_worktree(self.repo, self.block, "NN-1")
        self.assertEqual((result, branch), ("CREATED", "feature/NN-1"))
        self.assertTrue(same(path, os.path.join(self.tmp.name, "loja-worktrees", "NN-1")))
        self.assertEqual(git(path, "rev-parse", "--abbrev-ref", "HEAD"), "feature/NN-1")
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD"), "main")  # the main checkout is never switched
        self.assertEqual(git(path, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "origin/main"))
        self.assertEqual(open_pr.ensure_worktree(self.repo, self.block, "NN-1")[0], "EXISTING")
        # from inside the worktree the same card resolves to the same folder, and the project is still the repository's
        self.assertEqual(open_pr.ensure_worktree(path, self.block, "NN-1")[0], "EXISTING")
        self.assertEqual(jp.detect_project(path), "loja")

    def test_two_cards_side_by_side_with_a_dirty_main_checkout(self):
        write(os.path.join(self.repo, "a.txt"), "someone is working here\n")
        _, one, _ = open_pr.ensure_worktree(self.repo, self.block, "NN-1")
        _, two, _ = open_pr.ensure_worktree(self.repo, self.block, "NN-2")
        self.assertFalse(same(one, two))
        write(os.path.join(one, "one.txt"), "1\n")
        git(one, "add", "-A")
        git(one, "commit", "--quiet", "-m", "feat: one")
        self.assertFalse(os.path.exists(os.path.join(two, "one.txt")))
        self.assertEqual(git(self.repo, "status", "--porcelain"), "M a.txt")  # the person's change is untouched

    def test_existing_branch_and_branch_only_on_the_remote(self):
        git(self.repo, "branch", "feature/NN-3")
        self.assertEqual(open_pr.ensure_worktree(self.repo, self.block, "NN-3")[0], "EXISTING")
        git(self.repo, "push", "--quiet", "origin", "main:feature/NN-4")
        _, path, _ = open_pr.ensure_worktree(self.repo, self.block, "NN-4")
        self.assertEqual(git(path, "rev-parse", "--abbrev-ref", "@{u}"), "origin/feature/NN-4")

    def test_branch_already_in_the_main_checkout_goes_on_there(self):
        git(self.repo, "checkout", "--quiet", "-b", "feature/NN-1")
        result, path, _ = open_pr.ensure_worktree(self.repo, self.block, "NN-1")
        self.assertEqual(result, "MAIN")
        self.assertTrue(same(path, self.repo))

    def test_dir_inside_the_repository_is_refused_and_a_relative_dir_is_from_the_parent(self):
        with self.assertRaises(open_pr.PrError):
            open_pr.worktree_path(self.repo, {"worktree": {"enabled": True, "dir": "loja/wt"}}, "NN-1")
        path = open_pr.worktree_path(self.repo, {"worktree": {"enabled": True, "dir": "cards"}}, "NN/1")
        self.assertTrue(same(path, os.path.join(self.tmp.name, "cards", "NN-1")))

    def test_a_windows_short_name_is_the_same_folder(self):
        """A runner's temp folder may come as C:\\Users\\RUNNER~1\\...; git always prints the long name."""
        if os.name != "nt":
            self.skipTest("short names exist only on Windows")
        import ctypes
        long_parent = os.path.join(self.tmp.name, "a-long-folder-name-for-the-cards")
        os.makedirs(long_parent)
        buf = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetShortPathNameW(long_parent, buf, 1024)
        if not buf.value or buf.value.lower() == long_parent.lower():
            self.skipTest("this volume does not generate short names")
        moved = os.path.join(long_parent, "loja")
        os.rename(self.repo, moved)
        short_repo = os.path.join(buf.value, "loja")
        self.assertTrue(open_pr._same(short_repo, moved))
        _, path, _ = open_pr.ensure_worktree(short_repo, self.block, "NN-1")
        self.assertEqual(open_pr.ensure_worktree(short_repo, self.block, "NN-1")[0], "EXISTING")
        self.assertEqual(open_pr.remove_worktree(short_repo, self.block, "NN-1"), "REMOVED")
        self.assertFalse(os.path.exists(path))

    def test_new_worktree_is_prepared_with_the_companys_copy_and_setup(self):
        write(os.path.join(self.repo, ".env.local"), "PORT=3000\n")
        setup = f'"{sys.executable}" -c "open(\'ready.txt\', \'w\').write(\'ok\')"'
        _, path, _ = open_pr.ensure_worktree(self.repo, self.block, "NN-1", {"copy": [".env.local"], "setup": setup},
                                             log=lambda *_: None)
        self.assertTrue(os.path.isfile(os.path.join(path, ".env.local")))
        self.assertTrue(os.path.isfile(os.path.join(path, "ready.txt")))

    def test_a_branch_without_commits_of_its_own_catches_up_with_the_base(self):
        _, path, _ = open_pr.ensure_worktree(self.repo, self.block, "NN-1", log=lambda *_: None)
        write(os.path.join(self.repo, "b.txt"), "base moved\n")  # the base moves while the card waits for approval
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "chore: base")
        git(self.repo, "push", "--quiet", "origin", "main")
        self.assertEqual(open_pr.ensure_worktree(self.repo, self.block, "NN-1", log=lambda *_: None)[0], "EXISTING")
        self.assertEqual(git(path, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "origin/main"))
        write(os.path.join(path, "c.txt"), "card\n")  # once the card has commits of its own, its branch is never moved
        git(path, "add", "-A")
        git(path, "commit", "--quiet", "-m", "feat: card")
        mine = git(path, "rev-parse", "HEAD")
        write(os.path.join(self.repo, "d.txt"), "base again\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "--quiet", "-m", "chore: base again")
        git(self.repo, "push", "--quiet", "origin", "main")
        open_pr.ensure_worktree(self.repo, self.block, "NN-1", log=lambda *_: None)
        self.assertEqual(git(path, "rev-parse", "HEAD"), mine)

    def test_remove_only_when_clean(self):
        self.assertEqual(open_pr.remove_worktree(self.repo, self.block, "NN-1"), "NONE")
        _, path, _ = open_pr.ensure_worktree(self.repo, self.block, "NN-1")
        write(os.path.join(path, "wip.txt"), "x\n")
        self.assertEqual(open_pr.remove_worktree(self.repo, self.block, "NN-1"), "KEPT")
        os.remove(os.path.join(path, "wip.txt"))
        self.assertEqual(open_pr.remove_worktree(self.repo, self.block, "NN-1"), "REMOVED")
        self.assertFalse(os.path.exists(path))
        self.assertIn("feature/NN-1", git(self.repo, "branch", "--list", "feature/NN-1"))  # the branch stays


class OrchestratorWorktreeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.tree = os.path.join(self.tmp.name, "loja-worktrees", "NN-1")
        self.branches, self.cleanups = [], []

    def make(self, script=None, cfg=None):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg or config(), tool="claude")
        self.tool = FakeTool(script)
        self.roots = []
        tool = self.tool

        def agent(prompt, stage, c):
            self.roots.append((stage, c.root))
            return tool(prompt, stage, c)

        def branch():
            self.branches.append(ctx.root)
            return self.tree

        def cleanup():
            self.cleanups.append(True)
            return "REMOVED"
        return sdlc_run.Orchestrator(ctx, agent=agent, gate=FakeGates(), out=lambda *_: None, jira=lambda *a, **k: None,
                                     branch=branch, cleanup=cleanup, acceptance=lambda c: False)

    def test_run_and_review_work_in_the_cards_worktree_and_close_removes_it(self):
        orch = self.make({"review": [review()]})
        orch.plan()
        planning = [root for _, root in self.roots]
        self.assertTrue(all(root == os.path.abspath(self.tmp.name) for root in planning))  # the planning reads the repository
        orch.approve("Maria Souza", "https://x/p1")
        self.assertEqual(orch.run(CARD), 0)
        self.assertEqual(orch.ctx.root, os.path.abspath(self.tree))
        self.assertTrue(all(root == os.path.abspath(self.tree) for stage, root in self.roots[len(planning):]))
        self.assertEqual(orch.review(), 0)
        self.assertEqual(len(self.branches), 2)  # the review also puts the card on its branch first
        events = sr.read_jsonl(self.dir, sr.EVENTS_FILE)
        self.assertIn("worktree", [e["event"] for e in events])
        self.assertEqual(orch.close(), 0)
        self.assertEqual(self.cleanups, [True])
        self.assertIn("worktree_removed", [e["event"] for e in sr.read_jsonl(self.dir, sr.EVENTS_FILE)])

    def test_with_worktrees_the_planning_also_runs_in_the_cards_worktree(self):
        orch = self.make({"review": [review()]})
        orch.branch.worktree = True
        orch.plan()
        self.assertTrue(self.roots)
        self.assertTrue(all(root == os.path.abspath(self.tree) for _, root in self.roots))
        self.assertEqual(len(self.branches), 1)

    def test_a_branch_failure_stops_the_review(self):
        orch = self.make({"review": [review()]})
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        orch.run(CARD)

        def broken():
            raise open_pr.PrError("FAILED", "worktree busy")
        orch.branch = broken
        self.assertEqual(orch.review(), 1)
        result = sr.load(self.dir)
        self.assertEqual((result["stop"], result["command"]), ("branch", "review"))


class IndependentReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")

    def make(self, script=None, order=None, roles=None, independent=True, tool=None):
        cfg = config(review={"independent_tool": independent})
        cfg["agents"].update(default="claude", order=order or ["claude", "codex", "copilot"], roles=roles or {})
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg, tool=tool)
        self.tool = FakeTool(script)
        self.seen = []
        fake = self.tool

        def agent(prompt, stage, c):
            self.seen.append((stage, c.tool_for(stage), tuple(c.exclude_tools.get(stage) or ())))
            return fake(prompt, stage, c)
        orch = sdlc_run.Orchestrator(ctx, agent=agent, gate=FakeGates(), out=lambda *_: None, jira=lambda *a, **k: None,
                                     acceptance=lambda c: False)
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        self.assertEqual(orch.run(CARD), 0)
        return orch

    def reviews(self):
        return [s for s in self.seen if s[0] == "review"]

    def test_the_review_runs_on_a_tool_that_wrote_no_code(self):
        orch = self.make({"review": [review(HIGH), review()]})
        self.assertEqual(orch.review(), 0)
        first, second = self.reviews()
        self.assertEqual(first, ("review", "codex", ("claude",)))
        self.assertEqual(second, ("review", "codex", ("claude",)))
        events = [e for e in sr.read_jsonl(self.dir, sr.EVENTS_FILE) if e["event"] == "review_tool"]
        self.assertEqual([(e["tool"], e["authors"]) for e in events], [("codex", ["claude"])] * 2)
        result = sr.load(self.dir)
        self.assertEqual([s["tool"] for s in result["stages"] if s["name"].startswith("review-")], ["codex", "codex"])

    def test_a_fix_by_another_tool_makes_it_an_author_too(self):
        orch = self.make({"review": [review(HIGH), review()]}, roles={"fix": "codex"})
        self.assertEqual(orch.review(), 0)
        self.assertEqual([s[1] for s in self.reviews()], ["codex", "copilot"])

    def test_the_tool_asked_for_the_review_is_kept_when_it_wrote_nothing(self):
        orch = self.make({"review": [review()]}, roles={"review": "copilot"})
        self.assertEqual(orch.review(), 0)
        self.assertEqual(self.reviews()[0][1], "copilot")

    def test_the_rule_beats_a_forced_tool_and_off_keeps_the_old_behaviour(self):
        orch = self.make({"review": [review()]}, tool="claude")
        self.assertEqual(orch.review(), 0)
        self.assertEqual(self.reviews()[0][1], "codex")
        self.tearDown_dir()
        orch = self.make({"review": [review()]}, independent=None)
        self.assertEqual(orch.review(), 0)
        self.assertEqual(self.reviews()[0], ("review", "claude", ()))

    def tearDown_dir(self):
        import shutil
        shutil.rmtree(os.path.join(self.tmp.name, "Plan"), ignore_errors=True)

    def test_no_other_tool_stops_the_card(self):
        orch = self.make({"review": [review()]}, order=["claude"])
        self.assertEqual(orch.review(), 1)
        result = sr.load(self.dir)
        self.assertEqual(result["stop"], "review-tool")
        self.assertIn("claude", result["error"])
        self.assertEqual(self.reviews(), [])


class PoolExcludeTest(unittest.TestCase):
    def test_the_fallback_never_lands_on_an_excluded_provider(self):
        cfg = {"agents": {"default": "claude", "order": ["claude", "codex"], "tools": {}}}
        pool = agent_pool.Pool(cfg, env={})
        seen = []

        def runner(provider, prompt, **kw):
            seen.append(provider)
            return {"ok": True, "limit": False, "tool": provider}
        run = agent_pool.run_with_pool(pool, "p", first="claude", runner=runner, exclude=["claude"])
        self.assertEqual((run["provider"], seen), ("codex", ["codex"]))
        none = agent_pool.run_with_pool(pool, "p", first="claude", runner=runner, exclude=["claude", "codex"])
        self.assertTrue(none["limit"])

    def test_a_provider_on_the_authors_tool_is_still_another_model(self):
        cfg = {"agents": {"default": "claude", "order": ["claude", "deepseek"],
                          "tools": {"deepseek": {"driver": "claude", "api_key": "k", "api_key_env": "ANTHROPIC_AUTH_TOKEN",
                                                 "env": {"ANTHROPIC_BASE_URL": "https://example.invalid/anthropic"}}}}}
        lease = agent_pool.Pool(cfg, env={}).acquire("claude", exclude=["claude"])
        self.assertEqual((lease.provider, lease.driver, lease.kind), ("deepseek", "claude", "api_key"))

    def test_run_agent_passes_the_authors_to_the_pool(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = sdlc_run.Context("NN-1", "acme", tmp, os.path.join(tmp, "Plan", "NN-1", "sdlc"),
                                   cfg={"agents": {"default": "claude", "order": ["claude", "codex"], "tools": {}}})
            ctx.pool = agent_pool.Pool(ctx.cfg, env={})
            ctx.tool_override["review"], ctx.exclude_tools["review"] = "codex", ["claude"]
            orig = agent_pool.run_with_pool
            calls = []
            agent_pool.run_with_pool = lambda pool, prompt, **kw: calls.append(kw) or {"ok": True}
            try:
                sdlc_run.run_agent("p", "review", ctx)
            finally:
                agent_pool.run_with_pool = orig
        self.assertEqual((calls[0]["first"], calls[0]["exclude"]), ("codex", ["claude"]))


if __name__ == "__main__":
    unittest.main()
