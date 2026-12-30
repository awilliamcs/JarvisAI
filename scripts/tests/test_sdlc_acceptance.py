#!/usr/bin/env python3
"""
Acceptance tests in jarvis-sdlc: the `tests` stage of the orchestrator, the secrets and the tests file on the runner,
and what of a run travels in the artifacts repository.

The tool, the gates and the scripts of the acceptance tests are fakes: nothing is started.

Run: python3 scripts/tests/test_sdlc_acceptance.py -v   (standard library only)
"""

import json
import os
import sys
import tempfile
import unittest

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifacts_sync  # noqa: E402
import sdlc_ci  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
from test_sdlc import CARD, FakeTool, config  # noqa: E402


class Scripts:
    """The gates and the scripts of the acceptance tests: each call answers what the script of the test says."""

    def __init__(self, prepare="READY", up="UP", verdicts=("PASS",)):
        self.prepare, self.up, self.verdicts, self.calls = prepare, up, list(verdicts), []

    def __call__(self, argv, ctx):
        self.calls.append(argv)
        name, sub = argv[0], argv[1]
        if name == "run_acceptance.py":
            word = {"prepare": self.prepare, "up": self.up, "down": "DOWN"}[sub]
            return {"READY": 0, "UP": 0, "DOWN": 0, "SKIP": 1, "FAILED": 1, "INVALID": 4, "BLOCKED": 5}[word], \
                f"line of {sub}\nresult={word}" + (" run_dir=/art/NN-1/acceptance_v1" if word == "READY" else "")
        if name == "validate_acceptance.py":
            if "--waive" in argv:
                return 0, "result=WAIVED"
            word = self.verdicts.pop(0) if len(self.verdicts) > 1 else self.verdicts[0]
            return (0 if word == "PASS" else 1), f"  ERROR CT-02 failed: the list is empty\nresult={word}"
        if name == "publish_acceptance.py":
            return 0, "result=PUBLISHED card=NN-1"
        return 0, "ok"

    def names(self):
        return [" ".join(a[:2]) if a[0] == "run_acceptance.py" else a[0] for a in self.calls]


class TestsStageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")

    decisions = None   # sdlc.run_decisions of the company (None = the default, autonomous)

    def make(self, scripts=None, tool=None, applies=True, offline=False):
        cfg = config(**({"run_decisions": self.decisions} if self.decisions else {}))
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg, tool="claude", offline=offline)
        self.tool = tool or self.__dict__.get("tool") or FakeTool()
        self.scripts = scripts or self.__dict__.get("scripts") or Scripts()
        orch = sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.scripts, acceptance=lambda c: applies,
                                     jira=lambda *a, **k: None, out=lambda *_: None)
        return orch

    def approved(self, **kw):
        orch = self.make(**kw)
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        return orch

    def test_stage_sits_between_the_validation_and_the_push(self):
        names = list(sdlc_run.STAGE_NAMES)
        self.assertEqual(names[names.index("validation"):names.index("push") + 1], ["validation", "tests", "push"])
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=config())
        result = sr.new("NN-1", "acme", "claude")
        self.assertIn("--unattended", sdlc_run.gate_commands("push", ctx, result)[0])
        self.assertNotIn("--require-scenarios", sdlc_run.gate_commands("tasks", ctx, result)[0])
        self.assertIn("--require-scenarios", sdlc_run.gate_commands("tasks", ctx, result, scenarios=True)[0])

    def test_company_without_acceptance_tests_skips_without_calling_anything(self):
        orch = self.approved(applies=False)
        self.assertEqual(orch.run(CARD), 0)
        self.assertNotIn("tests", self.tool.calls)
        self.assertFalse([c for c in self.scripts.calls if c[0] in ("run_acceptance.py", "validate_acceptance.py")])
        self.assertEqual(sr.stage_entry(sr.load(self.dir), "tests")["status"], "skipped")

    def test_pass_runs_prepare_up_tool_down_gate_publish_and_goes_on_to_the_push(self):
        orch = self.approved()
        self.assertEqual(orch.run(CARD), 0)
        names = self.scripts.names()
        start = names.index("run_acceptance.py prepare")
        self.assertEqual(names[start:start + 6], ["run_acceptance.py prepare", "run_acceptance.py up", "run_acceptance.py down",
                                                  "validate_acceptance.py", "publish_acceptance.py", "push_feature.py"])
        self.assertIn("--require-scenarios", next(c for c in self.scripts.calls if c[0] == "validate_tasks.py"))
        self.assertIn("--unattended", self.scripts.calls[start])
        self.assertEqual(self.tool.calls[self.tool.calls.index("validation") + 1:], ["tests", "delivery"])
        result = sr.load(self.dir)
        entry = sr.stage_entry(result, "tests")
        self.assertEqual((entry["status"], [r["result"] for r in entry["rounds"]]), ("done", ["PASS"]))
        self.assertEqual(sr.stage_entry(result, "tests-1")["status"], "done")
        prompt = self.tool.prompts[self.tool.calls.index("tests")]
        self.assertIn("acceptance-tester.md", prompt)
        self.assertIn("Acceptance tests: round 1", prompt)
        self.assertIn("Plan of the run: `/art/NN-1/acceptance_v1/plan.json`", prompt)
        self.assertIn("run_acceptance.py report NN-1 --company acme", prompt)

    def test_stage_that_does_not_apply_to_the_runner_is_skipped_with_the_reason(self):
        orch = self.approved(scripts=Scripts(prepare="BLOCKED"))
        self.assertEqual(orch.run(CARD), 0)
        entry = sr.stage_entry(sr.load(self.dir), "tests")
        self.assertEqual(entry["status"], "skipped")
        self.assertIn("acceptance tests not run", entry["summary"])
        self.assertNotIn("run_acceptance.py up", self.scripts.names())

    def test_a_failed_scenario_goes_to_a_fix_and_every_scenario_runs_again(self):
        orch = self.approved(scripts=Scripts(verdicts=("FAIL", "PASS")))
        self.assertEqual(orch.run(CARD), 0)
        after = self.tool.calls[self.tool.calls.index("validation") + 1:]
        self.assertEqual(after, ["tests", "fix", "tests", "delivery"])
        names = self.scripts.names()
        self.assertEqual((names.count("run_acceptance.py up"), names.count("run_acceptance.py down")), (2, 2))
        self.assertEqual(names.count("publish_acceptance.py"), 2)             # the card is told about every round
        fix = self.tool.prompts[len(self.tool.calls) - 1 - self.tool.calls[::-1].index("fix")]
        self.assertIn("CT-02 failed: the list is empty", fix)
        self.assertIn("Acceptance CT-NN", fix)
        self.assertIn("Never change a scenario", fix)
        entry = sr.stage_entry(sr.load(self.dir), "tests")
        self.assertEqual([r["result"] for r in entry["rounds"]], ["FAIL", "PASS"])

    def test_after_three_rounds_a_person_decides(self):
        self.decisions = "ask"
        orch = self.approved(scripts=Scripts(verdicts=("FAIL",)))
        self.assertEqual(orch.run(CARD), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stage"], result["stop"]), (sr.NEEDS_INPUT, "tests", "acceptance-rounds"))
        self.assertEqual(self.tool.calls.count("tests"), 3)
        self.assertEqual(self.tool.calls.count("fix"), 2)
        self.assertNotIn("push_feature.py", self.scripts.names())
        self.assertNotIn("delivery", self.tool.calls)

        orch.answer("fix it once more", by="Ana")                           # one more round
        self.scripts.verdicts = ["PASS"]
        orch = self.make()
        self.assertEqual(orch.resume(), 0)
        self.assertEqual((self.tool.calls.count("tests"), self.tool.calls.count("fix")), (4, 3))
        self.assertIn("push_feature.py", self.scripts.names())

    def test_proceed_records_the_decision_of_the_person_and_publishes(self):
        self.decisions = "ask"
        orch = self.approved(scripts=Scripts(verdicts=("FAIL",)))
        self.assertEqual(orch.run(CARD), 10)
        orch.answer("Proceed: the QA environment is down until Monday", by="Ana")
        orch = self.make()
        self.assertEqual(orch.resume(), 0)
        waive = next(c for c in self.scripts.calls if "--waive" in c)
        self.assertIn("decided by Ana", waive[waive.index("--waive") + 1])
        self.assertEqual(self.tool.calls.count("tests"), 3)                  # no new round
        entry = sr.stage_entry(sr.load(self.dir), "tests")
        self.assertEqual((entry["status"], entry["waived_by"]), ("done", "Ana"))
        self.assertIn("push_feature.py", self.scripts.names())

    def test_something_missing_on_the_runner_is_a_question(self):
        self.decisions = "ask"
        orch = self.approved(scripts=Scripts(prepare="INVALID"))
        self.assertEqual(orch.run(CARD), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["stage"], result["stop"]), ("tests", "acceptance-invalid"))
        self.assertIn("line of prepare", result["question"]["text"])
        self.assertNotIn("tests", self.tool.calls)
        orch.answer("variable created", by="Ana")
        self.scripts.prepare = "READY"
        self.assertEqual(self.make().resume(), 0)
        self.assertEqual(self.tool.calls.count("tests"), 1)

    def test_a_project_that_does_not_start_fails_the_card(self):
        orch = self.approved(scripts=Scripts(up="FAILED"))
        self.assertEqual(orch.run(CARD), 1)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"]), (sr.FAILED, "acceptance-up"))
        self.assertNotIn("tests", self.tool.calls)

    def test_down_runs_even_when_the_tool_cannot_finish(self):
        orch = self.approved(tool=FakeTool({"tests": [{"silent": True}, {"silent": True}]}))
        self.assertEqual(orch.run(CARD), 1)
        names = self.scripts.names()
        self.assertEqual(names.count("run_acceptance.py down"), 1)
        self.assertNotIn("push_feature.py", names)

    def test_offline_does_not_touch_the_card(self):
        orch = self.approved(offline=True)
        self.assertEqual(orch.run(), 0)
        self.assertNotIn("publish_acceptance.py", self.scripts.names())

    def test_a_fix_of_the_review_runs_the_scenarios_again_before_the_push(self):
        high = {"level": "High", "file": "src/a.py", "line": 3, "title": "t", "detail": "d"}
        tool = FakeTool({"review": [{"status": "done", "summary": "r", "findings": [high]},
                                    {"status": "done", "summary": "r", "findings": []}]})
        orch = self.approved(tool=tool)
        self.assertEqual(orch.run(CARD), 0)
        before = len(self.scripts.calls)
        self.assertEqual(orch.review(), 0)
        names = [n for n in Scripts.names(type("S", (), {"calls": self.scripts.calls[before:]})())]
        self.assertLess(names.index("run_acceptance.py up"), names.index("push_feature.py"))
        self.assertEqual(sr.stage_entry(sr.load(self.dir), "tests-r1")["status"], "done")


class RunnerTest(unittest.TestCase):
    def test_test_secrets_get_the_company_prefix(self):
        env = {"TEST_SECRETS": json.dumps({"QA_PASSWORD": "p4ss", "api_key": "k3y"}), "JARVIS_TEST_ACME_API_KEY": "already"}
        self.assertEqual(sdlc_ci.map_test_secrets(env, "acme"), ["JARVIS_TEST_ACME_QA_PASSWORD", "JARVIS_TEST_ACME_API_KEY"])
        self.assertEqual((env["JARVIS_TEST_ACME_QA_PASSWORD"], env["JARVIS_TEST_ACME_API_KEY"]), ("p4ss", "already"))
        self.assertEqual(sdlc_ci.map_test_secrets({}, "acme"), [])
        for bad in ("not json", "[1]", json.dumps({"bad name": "x"}), json.dumps({"A": 1})):
            with self.assertRaises(sdlc_ci.CiError) as ctx:
                sdlc_ci.map_test_secrets({"TEST_SECRETS": bad}, "acme")
            self.assertNotIn("p4ss", str(ctx.exception))

    def test_relative_tests_file_is_looked_up_in_the_artifacts_of_the_company(self):
        with tempfile.TemporaryDirectory() as d:
            base = os.path.join(d, "art")
            cfg = {"companies": [{"id": "acme", "tests": {"enabled": True, "file": "tests/acme.tests.json"}},
                                 {"id": "beta", "tests": "beta.tests.json"},
                                 {"id": "abs", "tests": {"file": os.path.join(d, "x.json")}}, {"id": "none"}]}
            env = {"JARVIS_CONFIG_JSON": json.dumps(cfg), "SDLC_ARTIFACTS_BASE": base}
            with open(sdlc_ci.write_config(env, d), encoding="utf-8") as f:
                written = {c["id"]: c for c in json.load(f)["companies"]}
            self.assertEqual(written["acme"]["tests"], {"enabled": True, "file": os.path.join(base, "acme", "tests/acme.tests.json")})
            self.assertEqual(written["beta"]["tests"]["file"], os.path.join(base, "beta", "beta.tests.json"))
            self.assertEqual(written["abs"]["tests"]["file"], os.path.join(d, "x.json"))
            self.assertNotIn("tests", written["none"])

    def test_evidence_suite_and_logs_never_travel(self):
        joined = " ".join(artifacts_sync.EXCLUDES)
        for folder in ("evidence", "suite", "logs"):
            self.assertIn(f"**/acceptance_v*/{folder}/**", joined)
        for workflow in ("jarvis-sdlc.yml", "jarvis-sdlc-retry.yml"):
            path = os.path.join(os.path.dirname(SCRIPTS_DIR), "setups", "github", "workflows", workflow)
            with open(path, encoding="utf-8") as f:
                self.assertIn("TEST_SECRETS: ${{ secrets.JARVIS_TEST_SECRETS }}", f.read(), workflow)


if __name__ == "__main__":
    unittest.main()
