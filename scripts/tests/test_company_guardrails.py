#!/usr/bin/env python3
"""
Guardrails of the company (`guardrails` in the configuration file): one agent file whose rules hold in every stage of
jarvis-dev (full and compact) and of jarvis-sdlc, with a read-only check after each stage.

Covers: the template of the configuration file, jarvis_company.py (path, `resolve` line, `guardrails` command, rules
text), stats.py (`guardrail` command, `[guardrail]` subagents, a record separate from the custom agents) and the
orchestrator of jarvis-sdlc (rules in the prompt of every stage, the check as a step of its own, PASS / WARN / FAIL,
FAIL -> question -> "proceed" or fix, missing file, same file as a custom agent).

Run: python3 scripts/tests/test_company_guardrails.py -v   (standard library only; no LLM, Jira or git is called)
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETUPS_DIR = os.path.join(os.path.dirname(SCRIPTS_DIR), "setups")
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, SETUPS_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config_template as ct  # noqa: E402
import jarvis_company as jc  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
import slack_notify  # noqa: E402
import stats  # noqa: E402
import test_stats  # noqa: E402
from test_sdlc import CARD, FakeGates, FakeTool, config  # noqa: E402
from test_stats import Transcript  # noqa: E402

RULES = "---\nname: acme-guardrails\ndescription: x\n---\n\nNever log personal data.\nEvery endpoint checks the tenant.\n"


class TemplateTest(unittest.TestCase):
    def test_property_starts_null_and_upgrade_keeps_values(self):
        self.assertIn("guardrails", ct.COMPANY)
        self.assertIsNone(ct.COMPANY["guardrails"])
        cfg = {"companies": [{"id": "acme", "guardrails": "g.md"}, {"id": "beta"}]}
        added, _ = ct.upgrade(cfg)
        self.assertIn("companies[beta].guardrails", added)
        self.assertNotIn("companies[acme].guardrails", added)
        self.assertEqual(cfg["companies"][0]["guardrails"], "g.md")
        self.assertIsNone(cfg["companies"][1]["guardrails"])


class CompanyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-guard-")
        os.makedirs(os.path.join(self.tmp, "agents"))
        self.agent = os.path.join(self.tmp, "agents", "guard.md")
        with open(self.agent, "w", encoding="utf-8") as f:
            f.write(RULES)
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"companies": [
                {"id": "acme", "guardrails": "agents/guard.md", "custom_agents": {"validation": "agents/guard.md"}},
                {"id": "gone", "guardrails": os.path.join(self.tmp, "missing.md")},
                {"id": "beta"}, {"id": "odd", "guardrails": {"execute": "x.md"}}]}, f)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = jc.main(["--config", self.cfg, *argv])
        return rc, out.getvalue(), err.getvalue()

    def test_path_relative_to_the_config_file_and_name_of_the_frontmatter(self):
        g = jc.resolve("acme", self.cfg)["guardrails"]
        self.assertEqual(os.path.normpath(g["path"]), os.path.normpath(self.agent))
        self.assertEqual((g["name"], g["exists"]), ("acme-guardrails", True))
        self.assertIsNone(jc.resolve("beta", self.cfg)["guardrails"])
        self.assertIsNone(jc.resolve("odd", self.cfg)["guardrails"])  # only a text path counts
        gone = jc.resolve("gone", self.cfg)["guardrails"]
        self.assertEqual((gone["name"], gone["exists"]), ("missing", False))

    def test_rules_are_the_body_without_the_frontmatter(self):
        rules = jc.guardrails_rules(jc.resolve("acme", self.cfg)["guardrails"])
        self.assertTrue(rules.startswith("Never log personal data."))
        self.assertNotIn("name:", rules)
        self.assertEqual(jc.guardrails_rules(jc.resolve("gone", self.cfg)["guardrails"]), "")
        self.assertEqual(jc.guardrails_rules(None), "")

    def test_resolve_shows_the_line(self):
        rc, out, _ = self.run_cli("resolve", "acme")
        self.assertEqual(rc, 0)
        line = next(x for x in out.splitlines() if x.startswith("guardrails"))
        self.assertIn("acme-guardrails", line)
        rc, out, _ = self.run_cli("resolve", "gone")
        self.assertIn("MISSING FILE", next(x for x in out.splitlines() if x.startswith("guardrails")))
        rc, out, _ = self.run_cli("resolve", "beta")
        self.assertRegex(next(x for x in out.splitlines() if x.startswith("guardrails")), r"^guardrails\s+- ")

    def test_guardrails_command(self):
        rc, out, _ = self.run_cli("guardrails", "acme")
        self.assertEqual(rc, 0)
        self.assertIn("acme-guardrails", out)
        self.assertIn("custom agent of validation", out)  # same file: runs once, as the guardrail
        self.assertEqual(self.run_cli("guardrails", "beta")[0], 1)
        rc, _, err = self.run_cli("guardrails", "gone")
        self.assertEqual(rc, 3)
        self.assertIn("MISSING", err)
        rc, out, _ = self.run_cli("guardrails", "acme", "--json")
        data = json.loads(out)
        self.assertEqual((data["guardrails"]["name"], data["same_as_custom_agent"]), ("acme-guardrails", ["validation"]))


class DescriptionTest(unittest.TestCase):
    def test_guardrail_desc(self):
        self.assertEqual(stats.guardrail_desc("[guardrail] Specify - acme-guardrails"), ("specify", "acme-guardrails"))
        self.assertEqual(stats.guardrail_desc("[svc-a] [guardrail] Constitution - g"), ("constitution", "g"))
        self.assertEqual(stats.guardrail_desc("[guardrails] Entrega: g"), ("resume", "g"))
        self.assertIsNone(stats.guardrail_desc("[guardrail] Verifier - g"))  # the Verifier closes the Execute
        self.assertIsNone(stats.guardrail_desc("[custom] Execute - g"))
        self.assertIsNone(stats.custom_desc("[guardrail] Execute - g"))


class StatsTest(test_stats.ProfileTest):
    """The compact flow of test_stats.ProfileTest plus the checks of the company's guardrails."""

    def sub(self, aid, desc, offsets):
        d = os.path.join(self.e.tp[:-6], "subagents")
        w = Transcript(os.path.join(d, f"agent-{aid}.jsonl"))
        for i, off in enumerate(offsets):
            w.reply(off, out=200 + i, cr=2000)
        with open(os.path.join(d, f"agent-{aid}.meta.json"), "w", encoding="utf-8") as f:
            json.dump({"agentType": "general-purpose", "description": desc, "finished": True}, f)

    def cmd(self, name, offset, *argv):
        self.e.at(offset)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            rc = stats.main([name, *argv, "--task", "NN-1234", "--root", self.e.repo])
        return rc, out.getvalue()

    def test_checks_recorded_apart_from_the_custom_agents(self):
        e = self.e
        self.quick_flow()  # Validation ends at 900
        rc, out = self.cmd("guardrail", 830, "--stage", "execute", "--agent", "C:/acme/guard.md", "--name", "acme-guardrails",
                           "--phase", "start")
        self.assertEqual(rc, 0)
        report = next(x for x in out.splitlines() if x.startswith("report: "))[len("report: "):]
        self.assertEqual(os.path.basename(report), "execute-acme-guardrails_v1.md")
        self.assertEqual(os.path.normpath(os.path.dirname(report)),
                         os.path.normpath(os.path.join(e.base, "meu-servico", "Plan", "NN-1234", "guardrails")))
        e.hook(831, "SubagentStart", agent_id="g1", agent_type="general-purpose")
        self.sub("g1", "[guardrail] Execute - acme-guardrails", [835, 850])
        e.hook(855, "SubagentStop", agent_id="g1", agent_type="general-purpose")
        self.cmd("guardrail", 860, "--stage", "execute", "--agent", "C:/acme/guard.md", "--name", "acme-guardrails",
                 "--result", "fail", "--report", report)
        self.cmd("guardrail", 905, "--stage", "specify", "--agent", "C:/acme/guard.md", "--name", "acme-guardrails", "--result", "PASS")
        self.cmd("custom-agent", 925, "--stage", "validation", "--agent", "C:/acme/sec.md", "--name", "acme-sec", "--result", "PASS")
        s = e.stats()
        self.assertEqual(s["sessions"][0]["path"], ["specify", "tasks", "execute", "validation"])  # timeline untouched
        self.assertEqual([(r["stage"], r["name"], r["result"], r["mode"]) for r in s["guardrails"]],
                         [("execute", "acme-guardrails", "FAIL", "subagent"), ("specify", "acme-guardrails", "PASS", "inline")])
        self.assertGreater(s["guardrails"][0]["tokens"]["total"], 0)
        self.assertEqual([(r["stage"], r["name"]) for r in s["custom_agents"]], [("validation", "acme-sec")])
        subs = {a["id"]: a for a in s["subagents"]}
        self.assertEqual((subs["g1"]["stage"], subs["g1"]["guardrail"]), ("execute", "acme-guardrails"))
        self.assertNotIn("custom", subs["g1"])
        self.assertIn("guardrail:acme-guardrails", {a["name"] for a in s["agents_used"]})
        with open(os.path.join(e.task_dir, "statistics.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("## Guardrails", md)
        self.assertIn("| acme-guardrails | Execute | FAIL | subagente |", md)

    def test_validation_of_the_command_and_missing(self):
        self.quick_flow()
        self.assertEqual(self.cmd("guardrail", 910, "--stage", "verifier", "--agent", "x.md", "--result", "PASS")[0], 2)
        self.assertEqual(self.cmd("guardrail", 910, "--stage", "tasks", "--agent", "x.md")[0], 2)  # end without --result
        self.assertEqual(self.cmd("guardrail", 910, "--stage", "tasks", "--agent", "C:/a/gone.md", "--result", "MISSING")[0], 0)
        runs = self.e.stats()["guardrails"]
        self.assertEqual([(r["stage"], r["name"], r["result"]) for r in runs], [("tasks", "gone", "MISSING")])

    def test_without_guardrails_nothing_changes(self):
        self.quick_flow()
        self.assertNotIn("guardrails", self.e.stats())


def check(result, *findings):
    return {"status": "done", "summary": f"check {result}", "guardrail": {"result": result, "findings": list(findings)}}


FINDING = {"rule": "Never log personal data", "where": "src/a.py:3", "detail": "the e-mail goes to the log"}


class ResultContractTest(unittest.TestCase):
    def test_check_guardrail(self):
        self.assertEqual(sr.check_guardrail(check("PASS")), [])
        self.assertEqual(sr.check_guardrail(check("FAIL", FINDING)), [])
        self.assertTrue(sr.check_guardrail({"status": "done", "summary": "x"}))
        self.assertTrue(sr.check_guardrail(check("MAYBE")))
        self.assertTrue(sr.check_guardrail(check("FAIL")))  # a FAIL names the broken rule
        self.assertTrue(sr.check_guardrail(check("WARN", {"rule": "x"})))


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.agent = os.path.join(self.tmp.name, "guard.md")
        with open(self.agent, "w", encoding="utf-8") as f:
            f.write(RULES)

    def make(self, script=None, guardrails="file", gates=None):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=config(), tool="claude")
        if guardrails == "file":
            ctx.guardrails = jc.normalize_guardrails(self.agent)
        elif guardrails == "missing":
            ctx.guardrails = jc.normalize_guardrails(os.path.join(self.tmp.name, "gone.md"))
        self.tool, self.gates = FakeTool(script), gates or FakeGates()
        return sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.gates, jira=lambda *a, **k: None, out=lambda *_: None)

    def stage(self, name):
        return next(s for s in sr.load(self.dir)["stages"] if s["name"] == name)

    def test_without_guardrails_no_extra_session_and_no_section(self):
        orch = self.make(guardrails=None)
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(self.tool.calls, ["constitution", "specify", "plan"])
        self.assertNotIn("## Guardrails of the company", "".join(self.tool.prompts))
        self.assertNotIn("guardrail", self.stage("specify"))

    def test_rules_in_every_stage_and_a_check_after_each_one(self):
        orch = self.make({"guardrail": [check("PASS"), check("WARN", FINDING), check("PASS")]})
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(self.tool.calls, ["constitution", "guardrail", "specify", "guardrail", "plan", "guardrail"])
        stage_prompt, check_prompt = self.tool.prompts[0], self.tool.prompts[1]
        self.assertIn("## Guardrails of the company (`acme-guardrails`)", stage_prompt)
        self.assertIn("Never log personal data.", stage_prompt)
        self.assertIn("do not run that check yourself", stage_prompt)
        self.assertIn("## Rules of the company to check (`acme-guardrails`)", check_prompt)
        self.assertIn("The stage `constitution` has just finished", check_prompt)
        self.assertNotIn("{{", check_prompt)
        self.assertEqual([self.stage(n)["guardrail"]["result"] for n in ("constitution", "specify", "plan")], ["PASS", "WARN", "PASS"])
        self.assertEqual(self.stage("specify")["status"], "done")  # WARN goes on
        events = [e for e in sr.read_jsonl(self.dir, sr.EVENTS_FILE) if e["event"] == "guardrail"]
        self.assertEqual([(e["stage"], e["result"], e["findings"]) for e in events],
                         [("constitution", "PASS", 0), ("specify", "WARN", 1), ("plan", "PASS", 0)])
        self.assertIn("Guardrails: constitution PASS · specify WARN · plan PASS", slack_notify.end_text(sr.load(self.dir)))
        self.assertFalse(os.path.isfile(orch.ctx.stage_file))  # the check's file is not left for the next stage

    def test_run_segment_checks_only_the_stages_that_produce_something(self):
        orch = self.make()
        orch.ctx.guardrails = None
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(orch.approve("Maria Souza", "https://x/p1"), 0)
        orch.ctx.guardrails = jc.normalize_guardrails(self.agent)
        self.tool.script["guardrail"] = [check("PASS") for _ in range(4)]
        self.assertEqual(orch.run(CARD), 0)
        self.assertEqual(self.tool.calls[3:], ["approve", "tasks", "guardrail", "execute", "guardrail", "validation", "guardrail",
                                               "delivery", "guardrail"])
        self.assertNotIn("guardrail", self.stage("approve"))
        self.assertNotIn("guardrail", self.stage("push"))

    def test_fail_stops_with_a_question_and_proceed_accepts(self):
        orch = self.make({"guardrail": [check("PASS"), check("FAIL", FINDING), check("PASS")]})
        self.assertEqual(orch.plan(), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"], result["stage"]), (sr.NEEDS_INPUT, "guardrail-fail", "specify"))
        self.assertIn("Never log personal data", result["question"]["text"])
        self.assertEqual(result["question"]["options"], ["Fix what the check pointed out", "Proceed as it is"])
        self.assertEqual(self.stage("specify")["status"], "needs_input")
        orch.answer("Proceed as it is", by="Maria Souza")
        calls = len(self.tool.calls)
        self.assertEqual(orch.resume(), 11)
        self.assertEqual(self.tool.calls[calls:], ["plan", "guardrail"])  # specify did not run again, nor its check
        record = self.stage("specify")["guardrail"]
        self.assertEqual((record["result"], record["accepted_by"]), ("FAIL", "Maria Souza"))
        self.assertEqual(self.stage("specify")["status"], "done")
        self.assertIn("specify FAIL*", slack_notify.end_text(sr.load(self.dir)))

    def test_fail_then_any_other_answer_is_the_fix_and_the_check_runs_again(self):
        orch = self.make({"guardrail": [check("PASS"), check("FAIL", FINDING), check("PASS"), check("PASS")]})
        self.assertEqual(orch.plan(), 10)
        orch.answer("Remove the e-mail from the log", by="João Lima")
        calls = len(self.tool.calls)
        self.assertEqual(orch.resume(), 11)
        self.assertEqual(self.tool.calls[calls:], ["specify", "guardrail", "plan", "guardrail"])
        fix_prompt = self.tool.prompts[calls]
        self.assertIn("## Guardrails of the company: findings to fix", fix_prompt)
        self.assertIn("the e-mail goes to the log", fix_prompt)
        self.assertIn("Remove the e-mail from the log", fix_prompt)  # the answer of the person
        self.assertEqual(self.stage("specify")["guardrail"]["result"], "PASS")
        self.assertEqual(self.stage("specify")["status"], "done")

    def test_fail_again_after_the_fix_asks_again(self):
        orch = self.make({"guardrail": [check("FAIL", FINDING), check("FAIL", FINDING), check("PASS"), check("PASS")]})
        self.assertEqual(orch.plan(), 10)
        orch.answer("fix it")
        self.assertEqual(orch.resume(), 10)
        self.assertEqual(sr.load(self.dir)["stop"], "guardrail-fail")
        orch.answer("prosseguir assim mesmo", by="Maria Souza")
        self.assertEqual(orch.resume(), 11)
        self.assertEqual(self.stage("constitution")["guardrail"]["accepted_by"], "Maria Souza")

    def test_fail_in_the_run_segment_blocks_the_card_like_any_question(self):
        moves = []
        orch = self.make()
        orch.ctx.block["run_decisions"] = "ask"   # autonomous (the default) fixes and then accepts: test_sdlc_autonomy
        orch.jira = lambda c, status, comment=None: moves.append((status, comment))
        orch.ctx.guardrails = None
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        orch.ctx.guardrails = jc.normalize_guardrails(self.agent)
        self.tool.script["guardrail"] = [check("PASS"), check("FAIL", FINDING)]
        self.assertEqual(orch.run(CARD), 10)
        self.assertEqual(sr.load(self.dir)["stage"], "execute")
        self.assertEqual(moves[-1][0], "blocked")
        self.assertIn("guardrails", moves[-1][1])

    def test_missing_file_never_blocks(self):
        orch = self.make(guardrails="missing")
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(self.tool.calls, ["constitution", "specify", "plan"])
        self.assertNotIn("## Guardrails of the company", self.tool.prompts[0])
        record = self.stage("plan")["guardrail"]
        self.assertEqual(record["result"], "MISSING")
        self.assertIn("gone.md", record["note"])

    def test_invalid_answer_of_the_check_is_retried_and_then_becomes_a_warning(self):
        bad = {"status": "done", "summary": "no block"}
        orch = self.make({"guardrail": [bad, check("PASS"), bad, bad]})  # attempts = 2 in the test configuration
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(self.tool.calls[:5], ["constitution", "guardrail", "guardrail", "specify", "guardrail"])
        self.assertIn("'guardrail' is missing", self.tool.prompts[2])
        self.assertEqual((self.stage("constitution")["guardrail"]["result"], self.stage("constitution")["guardrail"]["attempts"]), ("PASS", 2))
        record = self.stage("specify")["guardrail"]
        self.assertEqual((record["result"], record["note"]), ("WARN", "the check did not return a valid result"))
        self.assertEqual(self.stage("specify")["status"], "done")

    def test_check_without_credential_is_a_warning_not_a_limit(self):
        orch = self.make({"guardrail": [{"limit": True}, check("PASS"), check("PASS")]})
        self.assertEqual(orch.plan(), 11)
        self.assertEqual(self.stage("constitution")["guardrail"]["result"], "WARN")
        self.assertFalse(sr.load(self.dir)["limit"])

    def test_red_gate_runs_no_check(self):
        orch = self.make(gates=FakeGates({"validate_constitution.py": 5}))
        self.assertEqual(orch.plan(), 1)
        self.assertNotIn("guardrail", self.tool.calls)

    def test_same_file_as_the_custom_agent_is_named_in_the_prompt(self):
        orch = self.make({"guardrail": [check("PASS") for _ in range(3)]})
        orch.plan()
        self.assertIn(self.agent.replace("\\", "/"), self.tool.prompts[0])
        self.assertIn("it is this same check", self.tool.prompts[0])


class ReferencesTest(unittest.TestCase):
    def test_policy_and_stage_prompt(self):
        ref = os.path.join(os.path.dirname(SCRIPTS_DIR), "skills", "jarvis-sdlc", "references")
        with open(os.path.join(ref, "policy.md"), encoding="utf-8") as f:
            self.assertIn("| `guardrail-fail` |", f.read())
        with open(os.path.join(ref, "stages", "guardrail.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn('"guardrail": {"result"', text)
        self.assertIn("Read-only", text)

    def test_jarvis_dev_references_point_to_the_section(self):
        ref = os.path.join(os.path.dirname(SCRIPTS_DIR), "skills", "jarvis-dev")
        with open(os.path.join(ref, "references", "delegation.md"), encoding="utf-8") as f:
            self.assertIn("\n## Guardrails of the company\n", f.read())
        for name in ("constitution", "specify", "plan", "tasks", "implement", "final-validation", "resume", "quick"):
            with open(os.path.join(ref, "references", name + ".md"), encoding="utf-8") as f:
                self.assertIn("delegation.md#guardrails-of-the-company", f.read(), name)
        with open(os.path.join(ref, "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("references/delegation.md#guardrails-of-the-company", f.read())


# the ProfileTest scenarios are not repeated here (a None attribute is not collected by unittest)
for _name in [n for n in dir(test_stats.ProfileTest) if n.startswith("test_")]:
    setattr(StatsTest, _name, None)

if __name__ == "__main__":
    unittest.main()
