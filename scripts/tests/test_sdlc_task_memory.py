#!/usr/bin/env python3
"""jarvis-sdlc: the session belongs to the card - the tool of each stage (agents.roles), the model recorded, the
card's diary written by the orchestrator and handed to the next stage and to each new attempt."""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import agent_driver  # noqa: E402
import sdlc_run  # noqa: E402
import task_memory  # noqa: E402
from test_sdlc import CARD, FakeGates, FakeTool, config  # noqa: E402


def with_roles(roles, models=None):
    cfg = config()
    cfg["agents"]["roles"] = roles
    if models:
        cfg["agents"]["tools"] = {"codex": {"models": models}}
    return cfg


class TestToolPerRole(unittest.TestCase):
    def test_roles_choose_the_tool_and_unknown_names_fall_back(self):
        cfg = with_roles({"execute": "codex", "review": "Copilot", "plan": "deepthought"})
        self.assertEqual(agent_driver.tool_for(cfg, "execute"), "codex")
        self.assertEqual(agent_driver.tool_for(cfg, "review"), "copilot")
        self.assertEqual(agent_driver.tool_for(cfg, "plan"), "claude")
        self.assertEqual(agent_driver.tool_for(cfg, "specify", "codex"), "codex")
        self.assertEqual(agent_driver.tool_for({}, "execute"), "claude")

    def test_context_follows_roles_unless_tool_is_forced(self):
        cfg = with_roles({"execute": "codex"})
        with tempfile.TemporaryDirectory() as tmp:
            free = sdlc_run.Context("NN-1", "acme", tmp, os.path.join(tmp, "Plan", "NN-1", "sdlc"), cfg=cfg)
            forced = sdlc_run.Context("NN-1", "acme", tmp, os.path.join(tmp, "Plan", "NN-1", "sdlc"), cfg=cfg, tool="copilot")
            self.assertEqual((free.tool_for("execute"), free.tool_for("specify")), ("codex", "claude"))
            self.assertEqual((forced.tool_for("execute"), forced.tool_for("specify")), ("copilot", "copilot"))
            self.assertEqual(free.task_dir, os.path.join(tmp, "Plan", "NN-1"))

    def test_run_agent_calls_the_tool_of_the_stage_and_records_the_model(self):
        cfg = with_roles({"execute": "codex"}, models={"execute": "gpt-5-codex"})
        seen = []

        def popen(argv, **kw):
            seen.append(argv)
            return type("P", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        with tempfile.TemporaryDirectory() as tmp:
            ctx = sdlc_run.Context("NN-1", "acme", tmp, os.path.join(tmp, "Plan", "NN-1", "sdlc"), cfg=cfg)
            orig = agent_driver.run
            agent_driver.run = lambda tool, prompt, **kw: orig(tool, prompt, popen=popen, **kw)
            try:
                run = sdlc_run.run_agent("prompt", "execute", ctx)
            finally:
                agent_driver.run = orig
        self.assertEqual((run["tool"], run["model"]), ("codex", "gpt-5-codex"))
        self.assertIn("gpt-5-codex", seen[0])


class TestMakeContext(unittest.TestCase):
    def test_without_tool_option_roles_apply_and_with_it_the_tool_is_forced(self):
        import argparse
        import json
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {"agents": {"default": "claude", "roles": {"execute": "codex"}, "tools": {}},
                   "companies": [{"id": "acme", "artifacts": {"dir": os.path.join(tmp, "art")}, "sdlc": {"enabled": True}}]}
            path = os.path.join(tmp, "jarvis.config.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cfg, f)
            saved = os.environ.get("JARVIS_CONFIG")
            try:
                def args(tool):
                    return argparse.Namespace(key="NN-1", company="acme", root=tmp, config=path, tool=tool, offline=True,
                                              project="pedidos", base=None, group=None)
                free = sdlc_run.make_context(args(None))
                forced = sdlc_run.make_context(args("copilot"))
            finally:
                if saved is None:
                    os.environ.pop("JARVIS_CONFIG", None)
                else:
                    os.environ["JARVIS_CONFIG"] = saved
            self.assertEqual((free.tool, free.tool_for("execute"), free.tool_for("plan")), ("claude", "codex", "claude"))
            self.assertEqual((forced.tool_for("execute"), forced.tool_for("plan")), ("copilot", "copilot"))


class TestCardDiary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")

    def make(self, tool, gates=None):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=config(), tool="claude")
        self.tool, self.gates = tool, gates or FakeGates()
        return sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.gates, acceptance=lambda c: False,
                                     jira=lambda *a, **k: None, out=lambda *_: None)

    def test_every_attempt_goes_to_the_diary_and_the_next_stage_reads_it(self):
        tool = FakeTool({"specify": [{"status": "done", "summary": "spec with 4 criteria"}]})
        orch = self.make(tool, FakeGates(red={"validate_spec.py": 1}))
        self.assertEqual(orch.plan(), 11)
        rows = task_memory.read(os.path.join(self.tmp.name, "Plan", "NN-1"))
        self.assertEqual([(r["stage"], r["attempt"], r["outcome"]) for r in rows],
                         [("constitution", 1, "done"), ("specify", 1, "retry"), ("specify", 2, "done"), ("plan", 1, "done")])
        self.assertIn("exit gate red", rows[1]["feedback"])
        self.assertTrue(all(r["run"] == orch.ctx.run_id for r in rows))
        # the second attempt of the specify and the plan saw what happened before them
        specify_retry, plan_prompt = tool.prompts[2], tool.prompts[3]
        self.assertIn("## What this card went through so far", specify_retry)
        self.assertIn("specify #1", specify_retry)
        self.assertIn("stopped by: exit gate red", specify_retry)
        self.assertIn("spec with 4 criteria", plan_prompt)
        self.assertNotIn("## What this card went through so far", tool.prompts[0])  # nothing yet on the first stage

    def test_a_question_and_a_failure_are_recorded(self):
        tool = FakeTool({"specify": [{"status": "needs_input", "summary": "two readings of the limit",
                                      "question": {"text": "Which limit applies?", "options": [], "stop": "ambiguity"}}]})
        orch = self.make(tool)
        self.assertEqual(orch.plan(), 10)
        rows = task_memory.read(os.path.join(self.tmp.name, "Plan", "NN-1"))
        self.assertEqual(rows[-1]["outcome"], "needs_input")
        self.assertEqual(rows[-1]["feedback"], "Which limit applies?")

    def test_run_segment_keeps_working_when_the_diary_cannot_be_written(self):
        orch = self.make(FakeTool())
        orig = task_memory.append
        task_memory.append = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
        try:
            self.assertEqual(orch.plan(), 11)
        finally:
            task_memory.append = orig
        orch.approve("Maria Souza", "https://x/p1")
        self.assertEqual(orch.run(CARD), 0)


if __name__ == "__main__":
    unittest.main()
