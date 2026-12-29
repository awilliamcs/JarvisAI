#!/usr/bin/env python3
"""Tests of the leaner Execute and Delivery: the preparation of the Delivery in one call (delivery_prepare.py), the
Decisions document written by its own agent, the QA Tests document outside the stage, the consumption after the end of
the flow in its own bucket (stats.py), the size of the context (`stats.py context`) and the short output of a gate
that passed (run_gate.py).

Run: python3 scripts/tests/test_lean_delivery.py   (standard library only)
"""

import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(SCRIPTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "setups"))

import delivery_prepare  # noqa: E402
import run_gate  # noqa: E402
import sdlc_run  # noqa: E402
import stats  # noqa: E402
import validate_resume  # noqa: E402
from test_run_gate import Env as GateEnv  # noqa: E402
import test_stats  # noqa: E402
from test_stats import T0, z  # noqa: E402
from test_validators import commit_all, git, git_repo, write  # noqa: E402


def read(*parts):
    with open(os.path.join(ROOT, *parts), "r", encoding="utf-8") as f:
        return f.read()


def call(fn, argv):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        rc = fn(argv)
    return rc, out.getvalue()


class DeliveryPrepareTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.repo = git_repo(self.tmp)
        self.base = os.path.join(self.tmp, "art")
        cfg = os.path.join(self.tmp, "jarvis.config.json")
        write(cfg, "{}")
        self.patch = mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": self.base, "JARVIS_CONFIG": cfg})
        self.patch.start()
        for k in ("JARVIS_COMPANY", "JARVIS_GROUP", "JARVIS_PROJECTS_ROOT", "JARVIS_PROJECT", "JARVIS_LANGUAGE"):
            os.environ.pop(k, None)
        write(os.path.join(self.repo, "src", "a.py"), "x = 1\n")
        self.first = commit_all(self.repo, "feat(a): first")
        write(os.path.join(self.repo, "src", "b.py"), "y = 2\n")
        commit_all(self.repo, "feat(b): second")
        self.plan = os.path.join(self.base, "repo", "Plan", "NN-1")
        self.rng = f"{self.first[:7]}^..HEAD"
        write(os.path.join(self.plan, "spec_v1.md"), "# Spec\n")
        write(os.path.join(self.plan, "validation_v1.md"), f"# Validation\n\n**Diff range**: `{self.rng}`\n")

    def tearDown(self):
        self.patch.stop()
        self._tmp.cleanup()

    def prepare(self, *argv):
        return call(delivery_prepare.main, ["NN-1", "--root", self.repo, "--no-chain", *argv])

    def package(self):
        with open(os.path.join(self.plan, delivery_prepare.PACKAGE_NAME), "r", encoding="utf-8") as f:
            return f.read()

    def test_one_call_writes_the_package_with_the_git_surface(self):
        rc, out = self.prepare()
        self.assertEqual(rc, 0, out)
        pkg = self.package()
        self.assertIn(f"Commit range: `{self.rng}`", pkg)
        self.assertIn("feat(a): first", pkg)                    # git log --oneline
        self.assertIn("src/a.py", pkg)                          # git diff --name-status / --stat
        self.assertIn("src/b.py", pkg)
        self.assertIn("spec_v1.md", pkg)                        # the artifacts that exist, by path
        self.assertIn("agent `pull-request-writer`", pkg)
        self.assertIn("agent `decisions-writer`", pkg)
        self.assertIn("decisions_log.py list NN-1 --md", pkg)
        self.assertIn("--digest resume", pkg)
        self.assertNotIn("manual-test-writer", pkg)             # the QA Tests document is not part of the stage
        self.assertNotIn("qa-tests", pkg)
        resume = os.path.join(self.base, "repo", "Resume", "NN-1")
        self.assertTrue(os.path.isdir(resume))
        for name in ("pull-request", "decisions"):                       # write path of this run, resolved once
            self.assertRegex(pkg, re.escape(os.path.join(resume, name)) + r"_v\d+\.md")

    def test_the_summary_is_short_and_carries_no_surface(self):
        rc, out = self.prepare()
        self.assertEqual(rc, 0, out)
        self.assertLessEqual(len(out.splitlines()), 8, out)
        self.assertIn("2 commit(s) · 2 file(s)", out)
        self.assertNotIn("feat(a): first", out)                 # the surface travels in the file, not in the output

    def test_only_the_selected_document_gets_a_write_path(self):
        rc, out = self.prepare("--docs", "decisions")
        self.assertEqual(rc, 0, out)
        pkg = self.package()
        self.assertIn("decisions-writer", pkg)
        self.assertNotIn("pull-request-writer", pkg)
        self.assertNotIn("--digest", pkg)                       # decisions.md needs no Constitution digest

    def test_the_qa_tests_document_is_no_longer_a_selection(self):
        self.assertEqual(self.prepare("--docs", "tests")[0], 2)

    def test_the_package_says_what_happened_to_the_acceptance_tests(self):
        rc, out = self.prepare()
        self.assertEqual(rc, 0, out)
        pkg = self.package()
        self.assertIn("## Acceptance tests (state on the current HEAD)", pkg)
        self.assertIn("- Result: **not run** - no company", pkg)         # nothing configured in this fixture
        self.assertIn("acceptance tests: SKIP", out)
        self.prepare("--docs", "decisions")
        self.assertNotIn("## Acceptance tests", self.package())           # only the PR text reports it

    def test_none_and_invalid_selection_are_usage_errors(self):
        self.assertEqual(self.prepare("--docs", "none")[0], 2)
        self.assertEqual(self.prepare("--docs", "spec")[0], 2)

    def test_without_a_range_the_stage_does_not_start(self):
        write(os.path.join(self.plan, "validation_v1.md"), "# Validation\n")
        rc, out = self.prepare()
        self.assertEqual(rc, 1, out)
        self.assertIn("commit range of the feature not resolved", out)

    def test_the_entry_gate_runs_by_default(self):
        rc, out = call(delivery_prepare.main, ["NN-1", "--root", self.repo])  # no Validation approved in this feature
        self.assertEqual(rc, 1, out)
        self.assertIn("entry gate failed", out)
        self.assertFalse(os.path.exists(os.path.join(self.plan, delivery_prepare.PACKAGE_NAME)))


class SelectionTest(unittest.TestCase):
    def test_all_means_the_two_documents(self):
        self.assertEqual(validate_resume.ALL_DOCS, {"pr", "decisions"})
        self.assertEqual(validate_resume.parse_docs("all"), {"pr", "decisions"})
        self.assertIsNone(validate_resume.parse_docs("tests"))            # the QA Tests document no longer exists
        self.assertEqual(sdlc_run.DELIVERY_DOCS, "pr,decisions")

    def test_the_stage_reference_offers_only_two_documents(self):
        text = read("skills", "jarvis-dev", "references", "resume.md")
        selection = text[text.index("### 2. Select the documents"):text.index("### 3. Prepare the stage")]
        self.assertNotIn("qa-tests", selection.split("A free-text answer")[0])
        self.assertIn("Only `pull-request.md`", selection)
        self.assertIn("Only `decisions.md`", selection)
        self.assertIn("delivery_prepare.py", text)
        self.assertIn("decisions-writer", text)
        self.assertNotIn("QA Tests", text)

    def test_the_unattended_flow_generates_two_documents(self):
        text = read("skills", "jarvis-sdlc", "references", "stages", "delivery.md")
        self.assertIn("the two documents", text)
        self.assertNotIn("`qa-tests.md` and", text)


class DecisionsWriterTest(unittest.TestCase):
    def test_the_agent_is_registered_everywhere(self):
        import install
        agent = read("agents", "tools", "decisions-writer.md")
        self.assertRegex(agent, r"(?m)^name: decisions-writer$")
        self.assertRegex(agent, r"(?m)^tools: .*\bWrite\b")
        self.assertIn("delivery-package.md", agent)
        self.assertIn("--only decisions", agent)
        self.assertIn("decisions-writer", install.INTERNAL_AGENTS)
        self.assertEqual(stats.agent_stage("jarvis:tools:decisions-writer"), "resume")
        self.assertIn("`decisions-writer`", read("skills", "jarvis", "SKILL.md"))
        self.assertIn("### decisions-writer", read("documents", "agents.md"))

    def test_the_writers_read_the_package(self):
        for name in ("pull-request-writer", "decisions-writer"):
            self.assertIn("delivery-package.md", read("agents", "tools", name + ".md"), name)

    def test_the_manual_test_writer_is_gone(self):
        import install
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.assertFalse(os.path.exists(os.path.join(root, "agents", "tools", "manual-test-writer.md")))
        self.assertNotIn("manual-test-writer", install.INTERNAL_AGENTS)
        self.assertNotIn("manual-test-writer", read("documents", "agents.md"))
        self.assertIn("**Acceptance tests:**", read("skills", "jarvis-dev", "references", "resume-template.md"))
        self.assertIn("## Acceptance tests", read("agents", "tools", "pull-request-writer.md"))


class AfterFlowTest(unittest.TestCase):
    """What the session spends after the end of the flow belongs to no stage."""

    setUp, tearDown, run_flow = test_stats.FlowTest.setUp, test_stats.FlowTest.tearDown, test_stats.FlowTest.run_flow

    def tokens(self, s):
        return sum(r["tokens"]["total"] for r in s["stages"])

    def test_without_activity_after_the_end_nothing_changes(self):
        self.run_flow()
        s = self.e.stats()
        self.assertNotIn("after_flow", s)
        self.assertEqual(self.tokens(s), s["totals"]["tokens"]["total"])

    def test_the_closing_turn_stays_in_the_delivery(self):
        self.run_flow()
        before = next(r for r in self.e.stats()["stages"] if r["key"] == "resume")["tokens"]["total"]
        closing = self.e.transcript.reply(3510, out=200, stop="end_turn")   # the summary of the stage
        self.e.hook(3520, "Stop")
        s = self.e.stats()
        self.assertNotIn("after_flow", s)
        self.assertEqual(next(r for r in s["stages"] if r["key"] == "resume")["tokens"]["total"], before + closing)

    def test_what_comes_after_the_next_request_goes_to_its_own_bucket(self):
        e = self.e
        self.run_flow()
        e.transcript.reply(3510, out=200, stop="end_turn")
        e.hook(3520, "Stop")
        delivery = next(r for r in e.stats()["stages"] if r["key"] == "resume")["tokens"]["total"]
        e.hook(3600, "UserPromptSubmit", prompt="abre a PR")
        spent = e.transcript.reply(3610, out=500, cr=40_000)
        e.bash(3700, "gh pr create --fill")                       # one more response (the one that calls the tool)
        s = e.stats()
        after = s["after_flow"]
        self.assertEqual(after["messages"], 2)
        self.assertGreaterEqual(after["tokens"]["total"], spent)
        self.assertEqual(after["since_ts"], T0 + 3600)
        self.assertGreaterEqual(after["cost_usd"], 0)
        self.assertEqual(next(r for r in s["stages"] if r["key"] == "resume")["tokens"]["total"], delivery)  # untouched
        self.assertEqual(self.tokens(s) + after["tokens"]["total"], s["totals"]["tokens"]["total"])          # still in the total
        self.assertEqual(s["status"], "completed")
        with open(os.path.join(e.task_dir, "statistics.md"), "r", encoding="utf-8") as f:
            self.assertIn("**Depois do fim do fluxo:**", f.read())


class ContextTest(unittest.TestCase):
    def transcript(self, tmp, *rows):
        path = os.path.join(tmp, "t.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            for side, inp, cr, cw in rows:
                f.write(json.dumps({"type": "assistant", "isSidechain": side, "timestamp": z(T0),
                                    "message": {"id": "m", "model": "claude-x", "content": [],
                                                "usage": {"input_tokens": inp, "output_tokens": 999,
                                                          "cache_read_input_tokens": cr, "cache_creation_input_tokens": cw}}}) + "\n")
        return path

    def test_last_main_thread_response_is_the_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.transcript(tmp, (False, 10, 100_000, 0), (False, 20, 250_000, 5_000), (True, 5, 30_000, 0))
            self.assertEqual(stats.main_context(path)[0], 255_020)   # output tokens and the subagent do not count
            rc, out = call(stats.main, ["context", "NN-1", "--transcript", path])
            self.assertEqual(rc, 0)
            self.assertIn("offer: yes", out)
            self.assertIn("255k tokens", out)
            rc, out = call(stats.main, ["context", "--transcript", path, "--threshold", "300000"])
            self.assertEqual(rc, 0)
            self.assertIn("offer: no", out)

    def test_without_a_transcript_it_informs_and_does_not_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = call(stats.main, ["context", "--transcript", os.path.join(tmp, "missing.jsonl")])
            self.assertEqual(rc, 0)
            self.assertIn("unavailable", out)
            self.assertIn("offer: no", out)

    def test_the_offer_is_documented_at_both_entries(self):
        for name in ("tasks.md", "resume.md"):
            text = read("skills", "jarvis-dev", "references", name)
            self.assertIn("stats.py context", text, name)
            self.assertIn("never a rule", text, name)


class GateOutputTest(unittest.TestCase):
    def setUp(self):
        self.e = GateEnv()

    def tearDown(self):
        self.e.close()

    def lines(self, out):
        body = out.split("--- output", 1)[1].split("--- end of output ---")[0].splitlines()[1:]
        return [ln for ln in body if ln.strip()]

    def test_a_gate_that_passed_shows_only_the_summary(self):
        e = self.e
        cmd = f"{sys.executable} -c \"[print('line', i) for i in range(60)]; print('3 passed')\""
        e.tasks(quick=cmd)
        rc, out = e.run("NN-1234", "--level", "quick", "--task", "T1")
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.lines(out)), run_gate.TAIL_LINES_PASS)
        self.assertIn("3 passed", out)

    def test_a_gate_that_failed_keeps_the_long_tail(self):
        e = self.e
        cmd = f"{sys.executable} -c \"import sys; [print('line', i) for i in range(60)]; print('1 failed'); sys.exit(1)\""
        e.tasks(quick=cmd)
        rc, out = e.run("NN-1234", "--level", "quick", "--task", "T1")
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(len(self.lines(out)), run_gate.TAIL_LINES)


class BatchThresholdTest(unittest.TestCase):
    def test_batches_are_offered_from_four_tasks(self):
        text = read("skills", "jarvis-dev", "references", "delegation.md")
        self.assertIn("4 tasks or more", text)
        self.assertIn("`T ≤ 3` → inline", text)
        self.assertNotIn("more than ~8 tasks", read("skills", "jarvis-dev", "references", "implement.md"))


if __name__ == "__main__":
    unittest.main()
