#!/usr/bin/env python3
"""
Tests of the OpenAI Codex support: the `codex` target of setups/install.py (skills, custom agents in TOML, hooks.json),
the session of the tool (jarvis_paths.session_id), the hook called as `stats.py hook codex` (gates by exit code, tokens
from PostModelRequest) and `rtk_bridge.py hook codex`.

Codex itself is not exercised here: the formats come from its documentation (documents/codex.md lists what is unverified).

Run: python3 scripts/tests/test_codex.py -v   (standard library only)
"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from contextlib import redirect_stdout
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(TESTS_DIR)
ROOT = os.path.dirname(SCRIPTS_DIR)
for _p in (SCRIPTS_DIR, TESTS_DIR, os.path.join(ROOT, "setups")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import agent_driver  # noqa: E402
import install  # noqa: E402
import jarvis_paths  # noqa: E402
import rtk_bridge  # noqa: E402
import stats  # noqa: E402
from test_stats import Env, S, T0  # noqa: E402

CODEX_SID = "thr_codex_0001"


class SkillTest(unittest.TestCase):
    def skill(self, name):
        with open(os.path.join(ROOT, "skills", name, "SKILL.md"), encoding="utf-8") as f:
            return f.read()

    def test_frontmatter_has_only_name_and_description(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "skills"))):
            out = install.to_codex_skill(self.skill(name), name)
            lines, body = install.split_frontmatter(out)
            self.assertEqual([ln.split(":", 1)[0] for ln in lines], ["name", "description"], name)
            self.assertEqual(install.frontmatter_value(lines, "name"), name)
            self.assertLessEqual(len(json.loads(lines[1].split(": ", 1)[1])), install.CODEX_DESCRIPTION_MAX, name)
            self.assertNotIn("CLAUDE_PLUGIN_ROOT", "\n".join(lines))
            self.assertNotIn(install.BASE_PLACEHOLDER, out)

    def test_notes_come_right_after_the_title(self):
        out = install.to_codex_skill(self.skill("jarvis-dev"), "jarvis-dev")
        _, body = install.split_frontmatter(out)
        title_at, notes_at = body.index("\n# "), body.index("Running in OpenAI Codex")
        self.assertLess(title_at, notes_at)
        self.assertLess(notes_at, body.index("**Version:**"))
        self.assertIn("`$jarvis-dev <args>`", out)

    def test_source_body_is_kept(self):
        src = self.skill("jarvis-sdlc")
        _, body = install.split_frontmatter(src)
        out = install.to_codex_skill(src, "jarvis-sdlc")
        notes = install.CODEX_NOTES.replace("{skill}", "jarvis-sdlc")
        self.assertEqual(install.split_frontmatter(out)[1].replace(notes, "", 1), body)

    def test_long_description_without_a_short_one_is_cut_at_a_sentence(self):
        long = "First sentence. " + "word " * 400 + "end."
        out = install.codex_description("unknown-skill", long)
        self.assertLessEqual(len(out), install.CODEX_DESCRIPTION_MAX)
        self.assertEqual(install.codex_description("unknown-skill", "short one"), "short one")

    def test_other_targets_are_untouched(self):
        src = self.skill("jarvis")
        self.assertEqual(install.skill_md_for("copilot", src, "/base"), install.strip_hooks(src))
        self.assertEqual(install.skill_md_for("claude", src, "/base"), src.replace(install.BASE_PLACEHOLDER, "/base"))


class AgentTest(unittest.TestCase):
    def test_every_agent_becomes_valid_toml(self):
        names = set()
        for _category, fname, path in install.iter_agents():
            with open(path, encoding="utf-8") as f:
                text = f.read()
            name, toml = install.to_codex_agent(text, fname[:-3])
            data = tomllib.loads(toml)
            self.assertEqual(data["name"], name)
            self.assertEqual(set(data), {"name", "description", "developer_instructions"}, fname)
            self.assertTrue(data["description"].strip() and data["developer_instructions"].strip(), fname)
            body = install.split_frontmatter(text)[1].lstrip("\n")
            self.assertTrue(data["developer_instructions"].endswith(body), fname)  # the instructions survive the escaping
            names.add(name)
        self.assertGreater(len(names), 50)
        self.assertFalse(names & {"default", "worker", "explorer"})  # the built-in agents of Codex

    def test_agent_without_edit_tools_gets_the_read_only_line(self):
        ro = "---\nname: reviewer\ndescription: \"Reviews.\"\nmodel: opus\ntools: Bash, Read, Grep, Glob\n---\n\nBody.\n"
        rw = ro.replace("Grep, Glob", "Edit, Write")
        self.assertIn("designed without file-editing tools", tomllib.loads(install.to_codex_agent(ro)[1])["developer_instructions"])
        self.assertEqual(tomllib.loads(install.to_codex_agent(rw)[1])["developer_instructions"], "Body.\n")
        self.assertNotIn("model", tomllib.loads(install.to_codex_agent(ro)[1]))

    def test_toml_string_escapes(self):
        tricky = 'a "quoted" \\path\\ and """ three\ttab\nline \x07 bell é'
        self.assertEqual(tomllib.loads("v = " + install.toml_string(tricky))["v"], tricky)


class HooksTest(unittest.TestCase):
    def test_hooks_cover_the_statistics_events_and_rtk(self):
        hooks = install.codex_hooks("C:\\base dir\\.agents")
        self.assertEqual(set(hooks), {"PreToolUse", *install.CODEX_STATS_EVENTS})
        self.assertEqual(hooks["PreToolUse"][0]["matcher"], "Bash")
        pre = hooks["PreToolUse"][0]["hooks"][0]
        self.assertIn("rtk_bridge.py", pre["command"])
        self.assertNotIn("async", pre)  # a rewrite has to be synchronous
        for event in install.CODEX_STATS_EVENTS:
            h = hooks[event][0]["hooks"][0]
            self.assertTrue(h["async"] and "stats.py" in h["command"] and h["command"].startswith("python3 -c "), event)
            self.assertTrue(h["commandWindows"].startswith("python -c "), event)
            self.assertNotIn("\\", h["command"])
        self.assertIn("git_guard.py", hooks["PreToolUse"][0]["hooks"][1]["command"])   # never merge, never main/master
        stats = install.codex_hooks("/b", "stats")["PreToolUse"][0]["hooks"]
        self.assertEqual([("rtk_bridge.py" in h["command"], "git_guard.py" in h["command"]) for h in stats], [(False, True)])
        self.assertEqual(install.codex_hooks("/b", "none"), {})

    def test_command_runs_the_script_and_never_fails_without_it(self):
        tmp = tempfile.mkdtemp(prefix="jarvis-codex-")
        try:
            os.makedirs(os.path.join(tmp, "scripts"))
            with open(os.path.join(tmp, "scripts", "stats.py"), "w", encoding="utf-8") as f:
                f.write("import sys\nprint('ran', sys.argv[1:])\n")
            cmd = install.codex_hook_command(sys.executable.replace("\\", "/"), tmp, "stats.py")
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "ran ['hook', 'codex']"), r.stderr)
            missing = install.codex_hook_command(sys.executable.replace("\\", "/"), os.path.join(tmp, "gone"), "stats.py")
            r = subprocess.run(missing, shell=True, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)  # exit 2 would block the tool call in Codex
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_merge_keeps_the_user_hooks_and_replaces_ours(self):
        mine = {"type": "command", "command": "echo mine"}
        existing = {"description": "my hooks",
                    "hooks": {"Stop": [{"hooks": [mine]}], "SessionStart": [{"matcher": "startup", "hooks": [mine]}]}}
        once = install.merge_codex_hooks(existing, install.codex_hooks("/old"))
        twice = install.merge_codex_hooks(once, install.codex_hooks("/new"))
        self.assertEqual(twice["description"], "my hooks")
        self.assertEqual(twice["hooks"]["SessionStart"], existing["hooks"]["SessionStart"])
        stop = [h["command"] for g in twice["hooks"]["Stop"] for h in g["hooks"]]
        self.assertEqual(len(stop), 2)
        self.assertIn("echo mine", stop)
        self.assertTrue(any("/new/scripts/stats.py" in c for c in stop))
        self.assertFalse(any("/old/" in json.dumps(g) for groups in twice["hooks"].values() for g in groups))
        self.assertEqual(existing["hooks"]["Stop"], [{"hooks": [mine]}])  # the input is not changed

    def test_install_writes_backup_and_leaves_invalid_json_alone(self):
        tmp = tempfile.mkdtemp(prefix="jarvis-codex-")
        try:
            path = os.path.join(tmp, "hooks.json")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(install.install_codex_hooks(path, "/b", "all", False), path)
                install.install_codex_hooks(path, "/b", "all", False)  # same content: no backup
                self.assertEqual([n for n in os.listdir(tmp) if ".bak-" in n], [])
                install.install_codex_hooks(path, "/other", "all", False)
                self.assertEqual(len([n for n in os.listdir(tmp) if ".bak-" in n]), 1)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("{ not json")
                alt = install.install_codex_hooks(path, "/b", "all", False)
            self.assertEqual(os.path.basename(alt), "hooks.jarvis.json")
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "{ not json")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class InstallTest(unittest.TestCase):
    def test_project_scope_layout(self):
        tmp = tempfile.mkdtemp(prefix="jarvis-codex-")
        try:
            with redirect_stdout(io.StringIO()), mock.patch.dict(os.environ, {"CODEX_HOME": os.path.join(tmp, "never-used")}):
                self.assertEqual(install.main(["--target", "codex", "--scope", "project", "--project", tmp]), 0)
            base = os.path.join(tmp, ".agents")
            for sub in ("skills/jarvis/SKILL.md", "skills/jarvis-dev/references/quick.md", "scripts/stats.py", "scripts/rtk_bridge.py",
                        "agents/tools/verifier.md", "agents/_templates", "documents", "VERSION"):
                self.assertTrue(os.path.exists(os.path.join(base, *sub.split("/"))), sub)
            self.assertFalse(os.path.exists(os.path.join(base, "scripts", "tests")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, ".codex", "agents", "verifier.toml")))
            with open(os.path.join(tmp, ".codex", "hooks.json"), encoding="utf-8") as f:
                hooks = json.load(f)["hooks"]
            self.assertIn(base.replace("\\", "/") + "/scripts/stats.py", hooks["Stop"][0]["hooks"][0]["command"])
            self.assertFalse(os.path.exists(os.path.join(tmp, "never-used")))
            with open(os.path.join(base, "agents", "tools", "verifier.md"), encoding="utf-8") as f:
                self.assertNotIn("rtk_bridge.py", install.split_frontmatter(f.read())[0].__str__())  # no Claude hook in the copy
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_user_scope_uses_codex_home(self):
        with mock.patch.dict(os.environ, {"CODEX_HOME": "/x/codex-home"}):
            self.assertEqual(install.codex_dir("user", "/proj"), "/x/codex-home")
        self.assertEqual(install.codex_dir("project", "/proj"), os.path.join("/proj", ".codex"))
        skills, agents, _docs, _setups = install.destinations("codex", "user", "/proj")
        self.assertEqual(os.path.basename(os.path.dirname(skills)), ".agents")
        self.assertEqual(os.path.dirname(skills), os.path.dirname(agents))


class SessionIdTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-codex-")
        self.stats = os.path.join(self.tmp, ".stats")
        os.makedirs(os.path.join(self.stats, "sessions"))
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, "sub"))
        self.env = mock.patch.dict(os.environ, {})
        self.env.start()
        for name in jarvis_paths.SESSION_ENVS:
            os.environ.pop(name, None)
        self.dir = mock.patch.object(jarvis_paths, "stats_dir", lambda base=None: self.stats)
        self.dir.start()

    def tearDown(self):
        self.dir.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def session(self, sid, cwd, tool="codex", age=0):
        path = os.path.join(self.stats, "sessions", sid + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"sid": sid, "cwd": cwd, **({"tool": tool} if tool else {})}, f)
        when = time.time() - age
        os.utime(path, (when, when))

    def test_environment_order(self):
        self.assertIsNone(jarvis_paths.session_id(self.repo))
        os.environ["CODEX_THREAD_ID"] = "thr_1"
        self.assertEqual(jarvis_paths.session_id(self.repo), "thr_1")
        os.environ["JARVIS_SESSION_ID"] = "neutral"
        self.assertEqual(jarvis_paths.session_id(self.repo), "neutral")
        os.environ["CLAUDE_CODE_SESSION_ID"] = "claude-sid"
        self.assertEqual(jarvis_paths.session_id(self.repo), "claude-sid")  # Claude Code always wins

    def test_codex_session_of_the_folder(self):
        self.session("claude-like", self.repo, tool=None)          # a Claude Code session is never picked
        self.session("elsewhere", os.path.join(self.tmp, "other"))
        self.session("old", self.repo, age=jarvis_paths.CODEX_SESSION_MAX_AGE + 60)
        self.assertIsNone(jarvis_paths.session_id(self.repo))
        self.session("first", self.repo, age=120)
        self.session("latest", self.repo, age=5)
        self.assertEqual(jarvis_paths.session_id(self.repo), "latest")
        self.assertEqual(jarvis_paths.session_id(os.path.join(self.repo, "sub")), "latest")  # a folder inside the session's
        self.assertIsNone(jarvis_paths.session_id(self.tmp))                                    # but not the parent

    def test_current_execution_follows_the_codex_session(self):
        self.session("thr_9", os.getcwd())
        self.assertEqual(jarvis_paths.current_execution("proj"), ("thr_9", "thr_9#1"))
        os.remove(os.path.join(self.stats, "sessions", "thr_9.json"))
        self.assertEqual(jarvis_paths.current_execution("proj"), ("manual-proj", "manual-proj#1"))


class CodexResponseTest(unittest.TestCase):
    def test_exit_code_sources(self):
        ok = stats.codex_tool_ok
        self.assertTrue(ok({"exit_code": 0}))
        self.assertFalse(ok({"output": "x", "metadata": {"exit_code": 1}}))
        self.assertFalse(ok({"success": False}))
        self.assertFalse(ok("boom", "boom\nExit code: 2"))
        self.assertFalse(ok(None, "validate_spec: 2 error(s), 0 warning(s)"))
        self.assertTrue(ok(None, "validate_spec: 0 error(s), 1 warning(s)"))
        self.assertTrue(ok(None, "anything"))
        self.assertEqual(stats.codex_response('{"output": "a", "metadata": {"exit_code": 3}}')["metadata"]["exit_code"], 3)
        self.assertEqual(stats.codex_response("plain text"), "plain text")

    def test_usage_split(self):
        self.assertEqual(stats.codex_usage({"input_tokens": 1000, "cached_input_tokens": 800, "output_tokens": 50,
                                            "reasoning_output_tokens": 20}), {"in": 200, "out": 50, "cr": 800})
        self.assertEqual(stats.codex_usage({"prompt_tokens": 10, "completion_tokens": 4,
                                            "input_tokens_details": {"cached_tokens": 6}}), {"in": 4, "out": 4, "cr": 6})
        self.assertIsNone(stats.codex_usage(None))
        self.assertIsNone(stats.codex_usage({"input_tokens": 0}))


class CodexHookTest(unittest.TestCase):
    """A Codex session: no CLAUDE_CODE_SESSION_ID, no transcript; every signal comes from `hook codex`."""

    def setUp(self):
        self.e = Env()
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)  # Env's patch.dict restores it on close

    def tearDown(self):
        self.e.close()

    def hook(self, offset, event, **extra):
        self.e.at(offset)
        payload = {"hook_event_name": event, "session_id": CODEX_SID, "cwd": self.e.repo, "model": "gpt-test",
                   "transcript_path": os.path.join(self.e.tmp, "rollout.jsonl"), **extra}
        return stats.handle_hook(payload, self.e.store, tool="codex")

    def bash(self, offset, command, exit_code=0, output=""):
        return self.hook(offset, "PostToolUse", tool_name="Bash", tool_input={"command": command}, tool_use_id=f"call_{int(offset)}",
                         tool_response=json.dumps({"output": output, "metadata": {"exit_code": exit_code}}))

    def state(self):
        return stats.read_json(self.e.store.session_state(CODEX_SID))

    def stats(self):
        return self.e.stats()

    def test_flow_with_gates_tokens_and_manual_commands(self):
        e = self.e
        self.hook(0, "UserPromptSubmit", prompt="$jarvis-dev NN-1234 export orders")
        st = self.state()
        self.assertEqual((st["tool"], st["tp"], st["ex"]), ("codex", None, f"{CODEX_SID}#1"))
        self.assertTrue(st["rollout"].endswith("rollout.jsonl"))

        # a command run by the agent inside Codex has no session variable: it finds the session the hooks registered
        e.at(5)
        with redirect_stdout(io.StringIO()) as out:
            stats.main(["start", "--root", e.repo])
        self.assertIn(f"execution {CODEX_SID}#1 already opened", out.getvalue())
        self.assertEqual(jarvis_paths.session_id(e.repo), CODEX_SID)

        self.bash(100, S + "validate_constitution.py")
        self.bash(410, S + "jarvis_paths.py --task NN-1234 --mkdir")
        self.hook(420, "PostModelRequest", status="completed",
                  token_usage={"input_tokens": 1000, "cached_input_tokens": 800, "output_tokens": 50})
        self.bash(900, S + "validate_spec.py NN-1234", exit_code=1, output="validate_spec: 1 error(s), 0 warning(s)")
        self.hook(905, "PostModelRequest", status="completed", token_usage={"input_tokens": 300, "output_tokens": 30})
        self.hook(906, "PostModelRequest", status="failed", token_usage=None)  # nothing to count
        self.bash(1000, S + "validate_spec.py NN-1234")
        self.hook(1010, "Stop")

        s = self.stats()
        self.assertTrue(s["tokens_available"])
        tokens = s["totals"]["tokens"]
        self.assertEqual((tokens["input"], tokens["cache_read"], tokens["output"], tokens["messages"]), (500, 800, 80, 2))
        self.assertEqual([m["name"] for m in s["models"]], ["gpt-test"])
        status = {r["key"]: r["status"] for r in s["stages"]}
        self.assertEqual(status["constitution"], "done")
        spec = next(r for r in s["stages"] if r["key"] == "specify")
        self.assertEqual(spec["status"], "running")  # no --checkpoint yet
        gates = [e2 for e2 in stats.read_jsonl(stats.target_for(e.store, self.state()).events) if e2.get("t") == "gate"]
        self.assertEqual([(g["script"], g["ok"]) for g in gates],
                         [("validate_constitution", True), ("validate_spec", False), ("validate_spec", True)])

    def test_subagent_tokens_go_to_the_agent(self):
        self.hook(0, "UserPromptSubmit", prompt="$jarvis-dev NN-1234")
        self.bash(100, S + "validate_constitution.py")
        self.bash(410, S + "jarvis_paths.py --task NN-1234 --mkdir")
        self.hook(500, "SubagentStart", agent_id="ag1", agent_type="verifier")
        self.hook(510, "PostModelRequest", agent_id="ag1", agent_type="verifier", token_usage={"input_tokens": 70, "output_tokens": 7})
        self.hook(520, "PostModelRequest", token_usage={"input_tokens": 11, "output_tokens": 1})
        self.hook(530, "SubagentStop", agent_id="ag1", agent_type="verifier")
        s = self.stats()
        agent = next(a for a in s["subagents"] if a["id"] == "ag1")
        self.assertEqual((agent["type"], agent["tokens"]["input"], agent["tokens"]["output"]), ("verifier", 70, 7))
        self.assertEqual(s["totals"]["tokens"]["input"], 81)

    def test_claude_hook_ignores_codex_only_events(self):
        e = self.e
        os.environ["CLAUDE_CODE_SESSION_ID"] = "claude-session"
        e.at(0)
        payload = {"hook_event_name": "PostModelRequest", "session_id": "claude-session", "cwd": e.repo,
                   "token_usage": {"input_tokens": 5, "output_tokens": 5}}
        stats.handle_hook(payload, e.store)  # no tool: Claude Code
        st = stats.read_json(e.store.session_state("claude-session"))
        self.assertNotIn("tool", st)
        events = stats.read_jsonl(stats.target_for(e.store, st).events)
        self.assertFalse([x for x in events if x.get("t") == "usage"])
        e.at(1)
        stats.handle_hook({"hook_event_name": "UserPromptSubmit", "session_id": "claude-session", "cwd": e.repo,
                           "prompt": "$jarvis-dev NN-1"}, e.store)
        self.assertIsNone(stats.read_json(e.store.session_state("claude-session")).get("ex"))  # `$skill` opens nothing there


class RtkCodexTest(unittest.TestCase):
    PAYLOAD = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git status"}}

    def run_hook(self, tool):
        answer = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                    "updatedInput": {"command": "rtk git status"}}})
        done = subprocess.CompletedProcess([], 0, stdout=answer, stderr="")
        cfg = {"enabled": True, "exclude": [], "skip_permission_modes": ["auto"], "configured": True}
        out = io.StringIO()
        with mock.patch("stdin_text.read_stdin", return_value=json.dumps(self.PAYLOAD)), \
                mock.patch.object(rtk_bridge, "load_rtk_config", return_value=(None, cfg)), \
                mock.patch.object(rtk_bridge, "rtk_bin", return_value="rtk"), \
                mock.patch.object(rtk_bridge.subprocess, "run", return_value=done) as run, \
                mock.patch.dict(os.environ, {"JARVIS_RTK": "1"}), mock.patch.object(sys, "stdout", out):
            self.assertEqual(rtk_bridge.cmd_hook(tool) if tool else rtk_bridge.cmd_hook(), 0)
        return run.call_args[0][0], out.getvalue()

    def test_codex_goes_to_rtk_hook_codex(self):
        argv, out = self.run_hook("codex")
        self.assertEqual(argv[1:], ["hook", "codex"])
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_default_is_still_rtk_hook_claude(self):
        argv, _ = self.run_hook(None)
        self.assertEqual(argv[1:], ["hook", "claude"])


class DriverTest(unittest.TestCase):
    def test_artifact_folders_go_as_writable_roots(self):
        argv = agent_driver.build_command("codex", dirs=["C:\\art\\Projeto", "/other"])
        self.assertNotIn("--add-dir", argv)
        self.assertEqual(argv[-1], "-")  # the prompt still comes from stdin
        override = argv[argv.index("-c") + 1]
        key, _, value = override.partition("=")
        self.assertEqual(key, "sandbox_workspace_write.writable_roots")
        self.assertEqual(tomllib.loads("v = " + value)["v"], ["C:/art/Projeto", "/other"])
        self.assertNotIn("-c", agent_driver.build_command("codex"))


if __name__ == "__main__":
    unittest.main()
