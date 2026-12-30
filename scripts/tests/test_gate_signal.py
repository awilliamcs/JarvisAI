#!/usr/bin/env python3
"""
Tests of the gates reporting their own run to the statistics (scripts/gate_signal.py, stats.self_report).

A harness without hooks (GitHub Copilot) used to leave the dashboard on the first stage: no hook saw the gate commands.
Here the gates run as real processes, with no session of a tool in the environment, and the stages must follow them.

Run: python3 scripts/tests/test_gate_signal.py -v   (standard library only)
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
import gate_signal  # noqa: E402
import jarvis_paths  # noqa: E402
import stats  # noqa: E402

SETUPS_DIR = os.path.join(os.path.dirname(SCRIPTS_DIR), "setups")
sys.path.insert(0, SETUPS_DIR)
import install  # noqa: E402


class Sandbox(unittest.TestCase):
    """A repository, an artifacts base and a statistics directory of their own; no tool session in the environment."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-gate-signal-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        self.stats_dir = os.path.join(self.tmp, "stats")
        os.makedirs(self.repo)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        cfg = os.path.join(self.tmp, "jarvis.config.json")
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({"language": "en"}, f)
        self.env = {k: v for k, v in os.environ.items() if k not in jarvis_paths.SESSION_ENVS}
        self.env.update(JARVIS_ARTIFACTS_DIR=os.path.join(self.tmp, "artifacts"), JARVIS_STATS_DIR=self.stats_dir,
                        JARVIS_STATS_DASHBOARD="0", JARVIS_CONFIG=cfg, PYTHONIOENCODING="utf-8")
        self.env.pop("JARVIS_STATS", None)

    def run_script(self, name, *args, env=None):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS_DIR, name), *args], cwd=self.repo, env=env or self.env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")

    def events(self):
        out = []
        sessions = os.path.join(self.stats_dir, "sessions")
        for name in sorted(os.listdir(sessions)) if os.path.isdir(sessions) else []:
            if name.endswith(".events.jsonl"):
                out.extend(stats.read_jsonl(os.path.join(sessions, name)))
        return out

    def snapshot(self):
        sessions = os.path.join(self.stats_dir, "sessions")
        files = [f for f in os.listdir(sessions) if f.endswith(".statistics.json")]
        newest = max(files, key=lambda f: os.path.getmtime(os.path.join(sessions, f)))
        return stats.read_json(os.path.join(sessions, newest))


class SelfReportTests(Sandbox):
    def test_a_gate_run_by_hand_records_nothing(self):
        """Without `stats.py start` there is no run: a gate (a test, a manual check) leaves the statistics alone."""
        self.run_script("validate_spec.py", "NN-1", "--checkpoint")
        self.assertEqual(self.events(), [])

    def test_the_stage_follows_the_gates_without_any_hook(self):
        self.run_script("stats.py", "start")
        self.run_script("jarvis_paths.py", "--task", "NN-1", "--mkdir")
        self.run_script("validate_constitution.py")
        self.run_script("validate_spec.py", "NN-1")
        gates = [e for e in self.events() if e.get("t") == "gate"]
        self.assertEqual([g["script"] for g in gates], ["validate_constitution", "validate_spec"])
        self.assertTrue(all(g.get("src") == stats.SELF_SRC for g in gates))
        self.assertTrue(any(e.get("t") == "bind" and e.get("task") == "NN-1" for e in self.events()),
                        "jarvis_paths.py --task binds the feature, as the hook of the command would")
        snap = self.snapshot()
        self.assertFalse(snap["hooks_seen"], "a gate telling its own run is not a hook of the tool")
        self.assertEqual(snap["self_reports"], 2)
        self.assertEqual(snap["current_stage"], "specify")

    def test_the_exit_code_of_the_gate_is_untouched_and_recorded(self):
        self.run_script("stats.py", "start")
        self.run_script("jarvis_paths.py", "--task", "NN-1", "--mkdir")
        proc = self.run_script("validate_spec.py", "NN-1", "--checkpoint")
        self.assertNotEqual(proc.returncode, 0, "there is no spec.md: the gate fails as it always did")
        gate = [e for e in self.events() if e.get("t") == "gate"][-1]
        self.assertIs(gate["ok"], False)
        self.assertTrue(gate["cp"])

    def test_stats_off_records_nothing(self):
        self.run_script("stats.py", "start")
        before = len(self.events())
        self.run_script("validate_spec.py", "NN-1", env=dict(self.env, JARVIS_STATS="0"))
        self.assertEqual(len(self.events()), before)

    def test_a_session_the_hooks_are_recording_is_left_to_them(self):
        """Claude Code with the hooks working: the session state carries the transcript, so the gate writes nothing."""
        sid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        env = dict(self.env, CLAUDE_CODE_SESSION_ID=sid)
        self.run_script("stats.py", "start", env=env)
        state = os.path.join(self.stats_dir, "sessions", f"{sid}.json")
        data = stats.read_json(state)
        data["tp"] = os.path.join(self.tmp, "transcript.jsonl")
        stats.write_json(state, data)
        self.run_script("validate_spec.py", "NN-1", env=env)
        self.assertFalse([e for e in self.events() if e.get("src") == stats.SELF_SRC])

    def test_a_real_hook_makes_the_self_reports_be_ignored(self):
        """Nothing counted twice: once a hook of the tool has written to the flow, the self-reports are left out."""
        self.run_script("stats.py", "start")
        self.run_script("jarvis_paths.py", "--task", "NN-1", "--mkdir")
        self.run_script("validate_spec.py", "NN-1")
        sessions = os.path.join(self.stats_dir, "sessions")
        name = next(f for f in os.listdir(sessions) if f.endswith(".events.jsonl"))
        last = self.events()[-1]
        stats.append_jsonl(os.path.join(sessions, name), [{"t": "gate", "script": "validate_spec", "cp": False, "planmode": False,
                                                           "target": "NN-1", "ts": last["ts"] + 1, "sid": last["sid"], "ok": True,
                                                           "tk": last.get("tk"), "ex": last.get("ex")}])
        proc = self.run_script("stats.py", "render", "--task", "NN-1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        snap = self.snapshot()
        self.assertTrue(snap["hooks_seen"])
        self.assertNotIn("self_reports", snap, "the key only exists while the gates are the ones telling the stages")
        spec = next(g for g in snap["gates"] if g["script"] == "validate_spec")
        self.assertEqual(spec["runs"], 1, "the run the hook saw, not the hook plus the self-report")

    def test_start_says_when_no_hook_is_known(self):
        out = self.run_script("stats.py", "start").stdout
        self.assertIn("no hooks in this session", out)
        with_tool = self.run_script("stats.py", "start", env=dict(self.env, CLAUDE_CODE_SESSION_ID="s-1")).stdout
        self.assertNotIn("no hooks in this session", with_tool)


class HelperTests(unittest.TestCase):
    def test_exit_code(self):
        self.assertEqual(gate_signal.exit_code(None), 0)
        self.assertEqual(gate_signal.exit_code(0), 0)
        self.assertEqual(gate_signal.exit_code(2), 2)
        self.assertEqual(gate_signal.exit_code("message"), 1)

    def test_run_returns_what_main_returned_even_if_the_report_breaks(self):
        with unittest.mock.patch.object(gate_signal, "_hooks_registered", side_effect=RuntimeError("boom")):
            self.assertEqual(gate_signal.run("validate_spec", lambda: 3, argv=[]), 3)
            with self.assertRaises(SystemExit) as ctx:
                gate_signal.run("validate_spec", lambda: (_ for _ in ()).throw(SystemExit(2)), argv=[])
            self.assertEqual(ctx.exception.code, 2)

    def test_every_gate_script_reports_itself(self):
        for script in sorted(stats.SKILL_SCRIPTS):
            with open(os.path.join(SCRIPTS_DIR, f"{script}.py"), encoding="utf-8") as f:
                self.assertIn(f'gate_signal.run("{script}", main)', f.read(), script)


class CopilotSkillTests(unittest.TestCase):
    def skill(self, name):
        with open(os.path.join(os.path.dirname(SCRIPTS_DIR), "skills", name, "SKILL.md"), encoding="utf-8") as f:
            return f.read()

    def test_the_dashboard_skills_carry_the_note_right_after_the_title(self):
        for name in install.COPILOT_STATS_SKILLS:
            out = install.skill_md_for("copilot", self.skill(name), "/base", skill=name)
            self.assertNotIn("\nhooks:", out.split("\n---\n", 1)[0])
            body = out.split("\n---\n", 1)[1]
            title_at = body.index("\n# ")
            note_at = body.index("Running without hooks (GitHub Copilot)")
            self.assertLess(title_at, note_at)
            self.assertLess(note_at, body.index("\n## "), "before the first section")
            self.assertIn("never skip one", out)

    def test_the_other_skills_only_lose_the_hooks(self):
        src = self.skill("jarvis")
        self.assertEqual(install.skill_md_for("copilot", src, "/base", skill="jarvis"), install.strip_hooks(src))


if __name__ == "__main__":
    unittest.main()
