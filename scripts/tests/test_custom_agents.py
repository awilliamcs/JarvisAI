#!/usr/bin/env python3
"""
Custom agents per company (`custom_agents` in the configuration file): an extra agent run at the end of Execute,
Validation or Entrega, in the full and in the compact flows, recorded in the statistics.

Covers: the template of the configuration file, jarvis_company.py (normalization of the paths and the `custom-agent`
command), stats.py (`custom-agent` command, `[custom]` subagents, inline run, MISSING, timeline untouched, statistics.md).

Run: python3 scripts/tests/test_custom_agents.py -v   (standard library only)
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
import stats  # noqa: E402
import test_stats  # noqa: E402
from test_stats import S, SID, Transcript  # noqa: E402


class TemplateTest(unittest.TestCase):
    def test_block_with_the_three_stages(self):
        self.assertEqual(ct.COMPANY["custom_agents"], {"execute": None, "validation": None, "delivery": None, "pull_request": None})

    def test_upgrade_adds_the_block_without_touching_values(self):
        cfg = {"companies": [{"id": "acme", "custom_agents": {"execute": "a.md"}}, {"id": "beta"}]}
        added, _ = ct.upgrade(cfg)
        self.assertIn("companies[acme].custom_agents.validation", added)
        self.assertIn("companies[beta].custom_agents", added)
        self.assertEqual(cfg["companies"][0]["custom_agents"],
                         {"execute": "a.md", "validation": None, "delivery": None, "pull_request": None})


class CompanyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-custom-")
        os.makedirs(os.path.join(self.tmp, "agents"))
        self.agent = os.path.join(self.tmp, "agents", "standards.md")
        with open(self.agent, "w", encoding="utf-8") as f:
            f.write("---\nname: acme-standards\ndescription: x\n---\n\nCheck the Acme standards.\n")
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"companies": [{"id": "acme", "custom_agents": {
                "execute": "agents/standards.md", "validation": os.path.join(self.tmp, "missing.md"),
                "delivery": None, "specify": "agents/standards.md"}}, {"id": "beta"}]}, f)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = jc.main(["--config", self.cfg, *argv])
        return rc, out.getvalue(), err.getvalue()

    def test_normalization(self):
        c = jc.resolve("acme", self.cfg)
        ca = c["custom_agents"]
        self.assertEqual(ca["stages"]["execute"], {"path": os.path.normpath(self.agent), "name": "acme-standards", "exists": True})
        self.assertFalse(ca["stages"]["validation"]["exists"])
        self.assertEqual(ca["stages"]["validation"]["name"], "missing")
        self.assertIsNone(ca["stages"]["delivery"])
        self.assertEqual(ca["ignored"], ["specify"])  # only execute, validation and delivery
        self.assertEqual(jc.resolve("beta", self.cfg)["custom_agents"]["stages"],
                         {"execute": None, "validation": None, "delivery": None})

    def test_home_path(self):
        ca = jc.normalize_custom_agents({"delivery": "~/agents/x.md"}, self.tmp)
        self.assertEqual(ca["stages"]["delivery"]["path"], os.path.normpath(os.path.expanduser("~/agents/x.md")))

    def test_resolve_shows_the_line(self):
        rc, out, _ = self.run_cli("resolve", "acme")
        self.assertEqual(rc, 0)
        line = next(x for x in out.splitlines() if x.startswith("custom agents"))
        self.assertIn("execute=acme-standards", line)
        self.assertIn("MISSING FILE", line)
        self.assertIn("delivery=-", line)
        self.assertIn("ignored keys", line)

    def test_custom_agent_command(self):
        rc, out, _ = self.run_cli("custom-agent", "acme", "--stage", "execute")
        self.assertEqual(rc, 0)
        self.assertIn(os.path.normpath(self.agent), out)
        self.assertIn("acme-standards", out)
        rc, out, err = self.run_cli("custom-agent", "acme", "--stage", "validacao")  # alias
        self.assertEqual(rc, 3)
        self.assertIn("MISSING", out)
        self.assertIn("MISSING", err)
        self.assertEqual(self.run_cli("custom-agent", "acme", "--stage", "entrega")[0], 1)  # not configured
        self.assertEqual(self.run_cli("custom-agent", "acme", "--stage", "specify")[0], 2)  # stage without agents
        rc, out, _ = self.run_cli("custom-agent", "acme", "--stage", "execute", "--json")
        self.assertEqual(json.loads(out)["agent"]["name"], "acme-standards")


class DescriptionTest(unittest.TestCase):
    def test_custom_desc(self):
        self.assertEqual(stats.custom_desc("[custom] Execute - acme-standards"), ("execute", "acme-standards"))
        self.assertEqual(stats.custom_desc("[svc-a] [custom] Validation - sec"), ("validation", "sec"))
        self.assertEqual(stats.custom_desc("[custom] Entrega: docs"), ("resume", "docs"))
        self.assertEqual(stats.custom_desc("[custom] Delivery - docs"), ("resume", "docs"))
        self.assertIsNone(stats.custom_desc("[custom] Specify - x"))  # stage without custom agents
        self.assertIsNone(stats.custom_desc("Execute lote 1"))


class StatsTest(test_stats.ProfileTest):
    """The compact flow of test_stats.ProfileTest plus the company's custom agents."""

    def sub(self, aid, desc, offsets, finished=True):
        e = self.e
        d = os.path.join(e.tp[:-6], "subagents")
        w = Transcript(os.path.join(d, f"agent-{aid}.jsonl"))
        for i, off in enumerate(offsets):
            w.reply(off, out=200 + i, cr=2000)
        with open(os.path.join(d, f"agent-{aid}.meta.json"), "w", encoding="utf-8") as f:
            json.dump({"agentType": "general-purpose", "description": desc, "finished": finished}, f)

    def custom(self, offset, *argv):
        self.e.at(offset)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            rc = stats.main(["custom-agent", *argv, "--task", "NN-1234", "--root", self.e.repo])
        return rc, out.getvalue()

    def test_subagent_run_recorded_without_moving_the_timeline(self):
        e = self.e
        self.quick_flow()  # Validation ends at 900 (validate_validation.py)
        # custom agent of the Execute dispatched while the Validation was already running: stays in Execute,
        # without bringing the timeline back to it
        rc, out = self.custom(830, "--stage", "execute", "--agent", "C:/acme/agents/standards.md", "--name", "acme-standards",
                              "--phase", "start")
        self.assertEqual(rc, 0)
        report = next(x for x in out.splitlines() if x.startswith("report: "))[len("report: "):]
        self.assertEqual(os.path.basename(report), "execute-acme-standards_v1.md")
        self.assertTrue(os.path.isdir(os.path.dirname(report)))
        self.assertEqual(os.path.normpath(os.path.dirname(report)),
                         os.path.normpath(os.path.join(e.base, "meu-servico", "Plan", "NN-1234", "custom")))
        e.hook(831, "SubagentStart", agent_id="ca1", agent_type="general-purpose")
        self.sub("ca1", "[custom] Execute - acme-standards", [835, 850])
        e.hook(855, "SubagentStop", agent_id="ca1", agent_type="general-purpose")
        given = os.path.join(e.base, "x", "execute-acme-standards_v1.md")  # absolute on every system (C:/... is not, on Linux)
        rc, out = self.custom(860, "--stage", "execute", "--agent", "C:/acme/agents/standards.md", "--name", "acme-standards",
                              "--result", "warn", "--report", given)
        self.assertEqual(rc, 0)
        self.assertIn("recorded", out)
        # custom agent of the Validation, after its gate (the run is already finished: it still counts)
        e.hook(905, "SubagentStart", agent_id="ca2", agent_type="general-purpose")
        self.sub("ca2", "[custom] Validation - acme-sec", [910, 920])
        self.custom(925, "--stage", "validation", "--agent", "C:/acme/agents/sec.md", "--name", "acme-sec", "--result", "FAIL")
        s = self.e.stats()
        self.assertEqual(s["sessions"][0]["path"], ["specify", "tasks", "execute", "validation"])
        self.assertEqual(s["status"], "completed")
        runs = s["custom_agents"]
        self.assertEqual([(r["stage"], r["name"], r["result"], r["mode"]) for r in runs],
                         [("execute", "acme-standards", "WARN", "subagent"), ("validation", "acme-sec", "FAIL", "subagent")])
        self.assertGreater(runs[0]["tokens"]["total"], 0)
        self.assertEqual(runs[0]["duration_s"], 30.0)  # start event (830) -> end event (860)
        self.assertTrue(runs[0]["report"].endswith("execute-acme-standards_v1.md"))
        subs = {a["id"]: a for a in s["subagents"]}
        self.assertEqual((subs["ca1"]["stage"], subs["ca1"]["custom"]), ("execute", "acme-standards"))
        self.assertEqual(subs["ca2"]["stage"], "validation")
        self.assertIn("custom:acme-sec", {a["name"] for a in s["agents_used"]})
        with open(os.path.join(e.task_dir, "statistics.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("## Agentes personalizados", md)
        self.assertIn("| acme-sec | Validation | FAIL | subagente |", md)
        self.assertIn("`" + os.path.abspath(given).replace("\\", "/") + "`", md.replace("\\", "/"))

    def test_inline_and_missing(self):
        self.quick_flow()
        self.custom(910, "--stage", "validation", "--agent", "C:/acme/agents/sec.md", "--phase", "start")
        self.custom(940, "--stage", "validation", "--agent", "C:/acme/agents/sec.md", "--result", "PASS")
        self.custom(950, "--stage", "delivery", "--agent", "C:/acme/agents/gone.md", "--result", "MISSING")
        runs = self.e.stats()["custom_agents"]
        self.assertEqual([(r["stage"], r["name"], r["result"], r["mode"], r["duration_s"]) for r in runs],
                         [("validation", "sec", "PASS", "inline", 30.0), ("resume", "gone", "MISSING", "inline", None)])
        self.assertIsNone(runs[0]["tokens"])

    def test_validation_of_the_command(self):
        self.quick_flow(stop_at="bind")
        self.assertEqual(self.custom(60, "--stage", "specify", "--agent", "x.md", "--result", "PASS")[0], 2)
        self.assertEqual(self.custom(60, "--stage", "execute", "--agent", "x.md")[0], 2)  # end without --result
        self.assertEqual(self.custom(60, "--stage", "execute", "--agent", "x.md", "--result", "maybe")[0], 2)

    def test_without_custom_agents_nothing_changes(self):
        self.quick_flow()
        self.assertNotIn("custom_agents", self.e.stats())


# the ProfileTest scenarios are not repeated here (a None attribute is not collected by unittest)
for _name in [n for n in dir(test_stats.ProfileTest) if n.startswith("test_") and n not in StatsTest.__dict__]:
    setattr(StatsTest, _name, None)


if __name__ == "__main__":
    unittest.main()
