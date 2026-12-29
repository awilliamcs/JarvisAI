#!/usr/bin/env python3
"""
Tests of the Google Antigravity support: the `antigravity` target of setups/install.py (skills, flat subagents, hooks.json,
the `.agents` folder shared with Codex), the session of the tool (jarvis_paths.session_id), the hook called as
`stats.py hook antigravity` (camelCase payload), `rtk_bridge.py hook antigravity`, the instruction files of the digest and
the `antigravity` driver of jarvis-sdlc (`agy`).

Antigravity itself is not exercised here: the formats come from its documentation (documents/antigravity.md lists what is
unverified).

Run: python3 scripts/tests/test_antigravity.py -v   (standard library only)
"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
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
import plugin_install  # noqa: E402
import rtk_bridge  # noqa: E402
import stats  # noqa: E402
import validate_constitution  # noqa: E402
from test_stats import Env, S  # noqa: E402

CONV = "conv-root-0001"
AGENT_KEYS = {"name", "description", "tools", "model", "subagent", "mainAgent", "commandExecutionPolicy"}


def skill(name):
    with open(os.path.join(ROOT, "skills", name, "SKILL.md"), encoding="utf-8") as f:
        return f.read()


def frontmatter(md):
    """{key: raw value} of a converted agent (one line per key)."""
    lines, body = install.split_frontmatter(md)
    return {ln.split(":", 1)[0]: ln.split(":", 1)[1].strip() for ln in lines}, body


class SkillTest(unittest.TestCase):
    def test_frontmatter_has_only_name_and_description(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "skills"))):
            out = install.skill_md_for("antigravity", skill(name), "/base", name)
            lines, body = install.split_frontmatter(out)
            self.assertEqual([ln.split(":", 1)[0] for ln in lines], ["name", "description"], name)
            self.assertNotIn("hooks:", out.split("\n# ", 1)[0])
            self.assertIn("Running in Google Antigravity", body, name)
            self.assertNotIn("Running in OpenAI Codex", body, name)
            self.assertNotIn(install.BASE_PLACEHOLDER, out)

    def test_notes_come_right_after_the_title_and_name_the_tools(self):
        out = install.skill_md_for("antigravity", skill("jarvis-dev"), "/base", "jarvis-dev")
        _, body = install.split_frontmatter(out)
        self.assertLess(body.index("\n# "), body.index("Running in Google Antigravity"))
        self.assertLess(body.index("Running in Google Antigravity"), body.index("**Version:**"))
        for word in ("invoke_subagent", "run_command", "read_file", "GEMINI.md", "`/jarvis-dev <args>`"):
            self.assertIn(word, out)

    def test_source_body_is_kept(self):
        src = skill("jarvis-sdlc")
        _, body = install.split_frontmatter(src)
        out = install.to_agents_skill(src, "jarvis-sdlc", ["antigravity"])
        notes = install.ANTIGRAVITY_NOTES.replace("{skill}", "jarvis-sdlc")
        self.assertEqual(install.split_frontmatter(out)[1].replace(notes, "", 1), body)

    def test_codex_alone_is_unchanged(self):
        src = skill("jarvis")
        self.assertEqual(install.skill_md_for("codex", src, "/base", "jarvis"), install.to_codex_skill(src, "jarvis"))
        self.assertEqual(install.to_agents_skill(src, "jarvis", ["codex"]), install.to_codex_skill(src, "jarvis"))
        self.assertNotIn("Antigravity", install.to_codex_skill(src, "jarvis"))

    def test_shared_folder_carries_both_notes(self):
        out = install.skill_md_for("antigravity", skill("jarvis"), "/base", "jarvis", ["codex", "antigravity"])
        codex_at = out.index("When this session runs in OpenAI Codex")
        agy_at = out.index("When this session runs in Google Antigravity")
        self.assertLess(codex_at, agy_at)
        self.assertNotIn("This copy was installed for Codex.", out)
        self.assertEqual(out, install.skill_md_for("codex", skill("jarvis"), "/base", "jarvis", ["antigravity", "codex"]))


class AgentTest(unittest.TestCase):
    def test_every_agent_converts(self):
        self.assertEqual(install.check_antigravity_agents(), [])
        names = set()
        for _category, fname, path in install.iter_agents():
            with open(path, encoding="utf-8") as f:
                text = f.read()
            name, md = install.to_antigravity_agent(text, fname[:-3])
            head, body = frontmatter(md)
            self.assertTrue(set(head) <= AGENT_KEYS, (fname, set(head) - AGENT_KEYS))
            self.assertEqual((head["name"], head["subagent"], head["mainAgent"]), (name, "true", "false"), fname)
            self.assertIn(head["model"], ("inherit", "flash", "pro"), fname)
            self.assertTrue(json.loads(head["description"]) if head["description"].startswith('"') else head["description"])
            if "tools" in head:
                tools = json.loads(head["tools"])
                self.assertTrue(set(tools) <= {"read_file", "edit_file", "write_file", "run_command", "manage_task", "search_web"},
                                fname)
            source_body = install.split_frontmatter(install.strip_hooks(text))[1].lstrip("\n")
            self.assertTrue(body.endswith(source_body), fname)
            names.add(name)
        self.assertGreater(len(names), 50)

    def test_mapping_model_and_read_only(self):
        ro = "---\nname: reviewer\ndescription: \"Reviews.\"\nmodel: opus\ncolor: red\ntools: Bash, Read, Grep, Glob\n---\n\nBody.\n"
        name, md = install.to_antigravity_agent(ro)
        head, body = frontmatter(md)
        self.assertEqual(name, "reviewer")
        self.assertEqual(json.loads(head["tools"]), ["run_command", "manage_task", "read_file"])
        self.assertEqual(head["model"], "pro")
        self.assertNotIn("color", head)
        self.assertIn("designed without file-editing tools", body)
        rw = ro.replace("Grep, Glob", "Edit, Write").replace("opus", "haiku")
        head, body = frontmatter(install.to_antigravity_agent(rw)[1])
        self.assertEqual((head["model"], body), ("flash", "Body.\n"))
        head, _ = frontmatter(install.to_antigravity_agent(ro.replace("opus", "sonnet"))[1])
        self.assertEqual(head["model"], "inherit")

    def test_scripts_get_the_auto_policy_and_no_tools_means_the_session_ones(self):
        body = "Run `python3 <jarvis-root>/scripts/run_gate.py`.\n"
        with_tools = "---\nname: a\ndescription: d\ntools: Bash, Read\n---\n\n" + body
        self.assertEqual(frontmatter(install.to_antigravity_agent(with_tools)[1])[0]["commandExecutionPolicy"], "auto")
        no_shell = with_tools.replace("Bash, Read", "Read")
        self.assertNotIn("commandExecutionPolicy", frontmatter(install.to_antigravity_agent(no_shell)[1])[0])
        no_tools = "---\nname: b\ndescription: d\n---\n\n" + body
        head, text = frontmatter(install.to_antigravity_agent(no_tools)[1])
        self.assertNotIn("tools", head)
        self.assertNotIn("designed without file-editing tools", text)
        self.assertEqual(head["commandExecutionPolicy"], "auto")

    def test_unmapped_tool_fails_the_installation(self):
        bad = "---\nname: x\ndescription: d\ntools: Read, NotebookEdit\n---\n\nBody.\n"
        with self.assertRaises(install.InstallError) as ctx:
            install.to_antigravity_agent(bad)
        self.assertIn("NotebookEdit", str(ctx.exception))
        tmp = tempfile.mkdtemp(prefix="jarvis-agy-")
        try:
            with mock.patch.object(install, "check_antigravity_agents", return_value=["x.md: tool(s) with no Antigravity equivalent: Y"]), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
                self.assertEqual(install.main(["--target", "antigravity", "--scope", "project", "--project", tmp]), 2)
            self.assertIn("ANTIGRAVITY_TOOLS", err.getvalue())
            self.assertFalse(os.path.exists(os.path.join(tmp, ".agents", "skills")))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class HooksTest(unittest.TestCase):
    def test_hooks_cover_the_statistics_events(self):
        hooks = install.antigravity_hooks("C:\\base dir\\.agents", python="python3")
        entry = hooks[install.ANTIGRAVITY_HOOK_NAME]
        self.assertTrue(entry["enabled"])
        self.assertEqual(set(entry) - {"enabled"}, set(install.ANTIGRAVITY_STATS_EVENTS))
        self.assertNotIn("UserPromptSubmit", entry)  # Antigravity has no such event
        self.assertEqual(entry["PostToolUse"][0]["matcher"], "run_command")
        for event in install.ANTIGRAVITY_STATS_EVENTS:
            groups = entry[event]
            handler = groups[0]["hooks"][0] if event == "PostToolUse" else groups[0]
            self.assertEqual((handler["type"], handler["timeout"]), ("command", 30), event)
            self.assertTrue(handler["command"].startswith("python3 -c "), event)
            self.assertIn("stats.py", handler["command"])
            self.assertNotIn("\\", handler["command"])
        self.assertEqual(install.antigravity_hooks("/b", "none"), {})

    def test_command_runs_the_script_and_never_fails_without_it(self):
        tmp = tempfile.mkdtemp(prefix="jarvis-agy-")
        try:
            os.makedirs(os.path.join(tmp, "scripts"))
            with open(os.path.join(tmp, "scripts", "stats.py"), "w", encoding="utf-8") as f:
                f.write("import sys\nprint('ran', sys.argv[1:])\n")
            py = sys.executable.replace("\\", "/")
            r = subprocess.run(install.antigravity_hook_command(tmp, "stats.py", py), shell=True, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "ran ['hook', 'antigravity']"), r.stderr)
            gone = install.antigravity_hook_command(os.path.join(tmp, "gone"), "stats.py", py)
            r = subprocess.run(gone, shell=True, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_merge_keeps_the_user_hooks_and_replaces_ours(self):
        mine = {"enabled": True, "Stop": [{"type": "command", "command": "echo mine"}]}
        existing = {"my-hook": mine}
        once = install.merge_antigravity_hooks(existing, install.antigravity_hooks("/old"))
        twice = install.merge_antigravity_hooks(once, install.antigravity_hooks("/new"))
        self.assertEqual(set(twice), {"my-hook", install.ANTIGRAVITY_HOOK_NAME})
        self.assertEqual(twice["my-hook"], mine)
        self.assertNotIn("/old/", json.dumps(twice))
        self.assertIn("/new/scripts/stats.py", json.dumps(twice))
        renamed = {"older-name": install.antigravity_hooks("/old")[install.ANTIGRAVITY_HOOK_NAME]}
        self.assertNotIn("older-name", install.merge_antigravity_hooks(renamed, {}))  # found by the mark, not the name
        self.assertEqual(existing, {"my-hook": mine})  # the input is not changed

    def test_install_writes_backup_and_leaves_invalid_json_alone(self):
        tmp = tempfile.mkdtemp(prefix="jarvis-agy-")
        try:
            path = os.path.join(tmp, "hooks.json")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(install.install_antigravity_hooks(path, "/b", "stats", False), path)
                install.install_antigravity_hooks(path, "/b", "stats", False)  # same content: no backup
                self.assertEqual([n for n in os.listdir(tmp) if ".bak-" in n], [])
                install.install_antigravity_hooks(path, "/other", "stats", False)
                self.assertEqual(len([n for n in os.listdir(tmp) if ".bak-" in n]), 1)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("{ not json")
                alt = install.install_antigravity_hooks(path, "/b", "stats", False)
            self.assertEqual(os.path.basename(alt), "hooks.jarvis.json")
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "{ not json")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-agy-")
        self.home = mock.patch.dict(os.environ, {"CODEX_HOME": os.path.join(self.tmp, "codex-home"),
                                                 "HOME": os.path.join(self.tmp, "home"),
                                                 "USERPROFILE": os.path.join(self.tmp, "home")})
        self.home.start()

    def tearDown(self):
        self.home.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def install(self, target):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(install.main(["--target", target, "--scope", "project", "--project", self.tmp]), 0)

    def test_project_scope_layout(self):
        self.install("antigravity")
        base = os.path.join(self.tmp, ".agents")
        for sub in ("skills/jarvis/SKILL.md", "skills/jarvis-dev/references/quick.md", "scripts/stats.py", "agents/tools/verifier.md",
                    "agents/verifier.md", "agents/_templates", "documents", "VERSION", "hooks.json", install.TARGETS_FILE):
            self.assertTrue(os.path.exists(os.path.join(base, *sub.split("/"))), sub)
        self.assertFalse(os.path.exists(os.path.join(base, "scripts", "tests")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, ".codex")))
        with open(os.path.join(base, "agents", "verifier.md"), encoding="utf-8") as f:
            self.assertIn("subagent: true", f.read())
        with open(os.path.join(base, "agents", "tools", "verifier.md"), encoding="utf-8") as f:
            self.assertNotIn("hooks:", install.split_frontmatter(f.read())[0].__str__())
        with open(os.path.join(base, "hooks.json"), encoding="utf-8") as f:
            hooks = json.load(f)
        self.assertIn(base.replace("\\", "/") + "/scripts/stats.py", json.dumps(hooks))

    def test_codex_and_antigravity_share_the_skills_folder(self):
        self.install("codex")
        skill_md = os.path.join(self.tmp, ".agents", "skills", "jarvis", "SKILL.md")
        with open(skill_md, encoding="utf-8") as f:
            self.assertNotIn("Antigravity", f.read())
        self.install("antigravity")
        with open(skill_md, encoding="utf-8") as f:
            both = f.read()
        self.assertIn("When this session runs in OpenAI Codex", both)
        self.assertIn("When this session runs in Google Antigravity", both)
        self.install("codex")  # reinstalling one keeps the notes of the other
        with open(skill_md, encoding="utf-8") as f:
            self.assertEqual(f.read(), both)
        with open(os.path.join(self.tmp, ".agents", install.TARGETS_FILE), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["targets"], ["codex", "antigravity"])

    def test_user_scope_destinations(self):
        skills, agents, _docs, _setups = install.destinations("antigravity", "user", "/proj")
        self.assertEqual(os.path.dirname(skills), os.path.join(os.path.expanduser("~"), ".gemini", "config"))
        self.assertEqual(os.path.dirname(skills), os.path.dirname(agents))
        skills, _a, _d, _s = install.destinations("antigravity", "project", "/proj")
        self.assertEqual(os.path.dirname(skills), os.path.join("/proj", ".agents"))
        with self.assertRaises(ValueError):
            install.destinations("nope", "user", "/proj")

    def test_plugin_install_dry_run(self):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = plugin_install.run(os.path.join(self.tmp, "IA"), ["antigravity"], dry_run=True)
        self.assertEqual(rc, 0, out.getvalue())
        text = out.getvalue()
        self.assertIn(plugin_install.ANTIGRAVITY_DIRNAME, text)
        self.assertIn(os.path.join(".gemini", "config", "skills", "jarvis"), text)
        self.assertIn("hooks.json", text)


class SessionIdTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-agy-")
        self.stats = os.path.join(self.tmp, ".stats")
        os.makedirs(os.path.join(self.stats, "sessions"))
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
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

    def session(self, sid, tool, age=0):
        path = os.path.join(self.stats, "sessions", sid + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"sid": sid, "cwd": self.repo, **({"tool": tool} if tool else {})}, f)
        when = time.time() - age
        os.utime(path, (when, when))

    def test_antigravity_session_of_the_folder(self):
        self.session("claude-like", None)
        self.assertIsNone(jarvis_paths.session_id(self.repo))
        self.session(CONV, "antigravity", age=5)
        self.assertEqual(jarvis_paths.session_id(self.repo), CONV)
        self.assertIsNone(jarvis_paths.codex_session_for(self.repo))  # the Codex lookup stays Codex-only
        os.environ["JARVIS_SESSION_ID"] = "override"
        self.assertEqual(jarvis_paths.session_id(self.repo), "override")


class PayloadTest(unittest.TestCase):
    def test_conversion(self):
        conv = stats.antigravity_payload
        self.assertIsNone(conv({"hookEventName": "PreToolUse", "conversationId": CONV}))
        self.assertIsNone(conv({"hookEventName": "Stop"}))
        start = conv({"hookEventName": "SessionStart", "conversationId": CONV, "workspacePaths": ["/repo"]})
        self.assertEqual((start["hook_event_name"], start["session_id"], start["cwd"]), ("SessionStart", CONV, "/repo"))
        sub = conv({"hookEventName": "Stop", "conversationId": "child", "rootConversationId": CONV, "cwd": "/r"})
        self.assertEqual((sub["session_id"], sub["agent_id"]), (CONV, "child"))
        prompt = conv({"hookEventName": "PreInvocation", "conversationId": CONV, "lastUserInput": "/jarvis-dev NN-1"})
        self.assertEqual((prompt["hook_event_name"], prompt["prompt"]), ("UserPromptSubmit", "/jarvis-dev NN-1"))
        shell = conv({"hookEventName": "PostToolUse", "conversationId": CONV, "result": "done",
                      "toolCall": {"id": "s1", "name": "run_command", "args": {"CommandLine": "python3 x.py"}}})
        self.assertEqual((shell["tool_name"], shell["tool_input"], shell["tool_use_id"]), ("Bash", {"command": "python3 x.py"}, "s1"))
        self.assertEqual(shell["tool_response"], {"stdout": "done"})
        failed = conv({"hookEventName": "PostToolUse", "conversationId": CONV, "result": None, "error": "exit status 1",
                       "toolCall": {"name": "run_command", "args": {"command": "false"}}})
        self.assertFalse(stats.codex_tool_ok(failed["tool_response"], stats.tool_output(failed["tool_response"])))
        other = conv({"hookEventName": "PostToolUse", "conversationId": CONV, "toolCall": {"name": "read_file", "args": {"path": "a"}}})
        self.assertEqual((other["tool_name"], other["tool_input"]), ("read_file", {"path": "a"}))


class AntigravityHookTest(unittest.TestCase):
    """An Antigravity conversation: no session variable, no transcript; every signal comes from `hook antigravity`."""

    def setUp(self):
        self.e = Env()
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)  # Env's patch.dict restores it on close

    def tearDown(self):
        self.e.close()

    def hook(self, offset, event, **extra):
        self.e.at(offset)
        payload = {"hookEventName": event, "conversationId": CONV, "workspacePaths": [self.e.repo],
                   "transcriptPath": os.path.join(self.e.tmp, "conv.pb"), **extra}
        return stats.handle_hook(payload, self.e.store, tool="antigravity")

    def shell(self, offset, command, result="", error=None):
        return self.hook(offset, "PostToolUse", toolCall={"id": f"s{int(offset)}", "name": "run_command",
                                                          "args": {"CommandLine": command}}, result=result, error=error)

    def state(self):
        return stats.read_json(self.e.store.session_state(CONV))

    def test_flow_with_gates_and_no_tokens(self):
        e = self.e
        self.hook(0, "SessionStart")
        self.hook(1, "PreInvocation", lastUserInput="/jarvis-dev NN-1234 export orders", invocationNum=0)
        st = self.state()
        self.assertEqual((st["tool"], st["tp"], st["ex"]), ("antigravity", None, f"{CONV}#1"))
        self.hook(2, "PreInvocation", lastUserInput="/jarvis-dev NN-1234 export orders", invocationNum=1)
        self.assertEqual(self.state()["ex"], f"{CONV}#1")  # the next model call of the same turn opens nothing

        e.at(5)
        with redirect_stdout(io.StringIO()) as out:
            stats.main(["start", "--root", e.repo])
        self.assertIn(f"execution {CONV}#1 already opened", out.getvalue())

        self.shell(100, S + "validate_constitution.py")
        self.shell(410, S + "jarvis_paths.py --task NN-1234 --mkdir")
        self.shell(900, S + "validate_spec.py NN-1234", result="validate_spec: 1 error(s), 0 warning(s)")
        self.shell(950, S + "validate_spec.py NN-1234", error="exit status 1")
        self.shell(1000, S + "validate_spec.py NN-1234", result="validate_spec: 0 error(s), 0 warning(s)")
        self.hook(1010, "Stop")

        s = e.stats()
        self.assertFalse(s["tokens_available"])
        gates = [g for g in stats.read_jsonl(stats.target_for(e.store, self.state()).events) if g.get("t") == "gate"]
        self.assertEqual([(g["script"], g["ok"]) for g in gates],
                         [("validate_constitution", True), ("validate_spec", False), ("validate_spec", False), ("validate_spec", True)])

    def test_a_new_input_is_a_new_prompt(self):
        self.hook(0, "PreInvocation", lastUserInput="/jarvis-dev NN-1")
        self.shell(100, S + "validate_constitution.py")
        self.shell(410, S + "jarvis_paths.py --task NN-1 --mkdir")
        self.hook(500, "PreInvocation", lastUserInput="/jarvis-dev NN-1 again")
        self.assertEqual(self.state()["ex"], f"{CONV}#2")
        self.hook(600, "PreInvocation", conversationId="child", rootConversationId=CONV, lastUserInput="verify")
        self.assertEqual(self.state()["ex"], f"{CONV}#2")  # a subagent's input is not the user's


class RtkTest(unittest.TestCase):
    def test_hook_antigravity_does_nothing(self):
        with mock.patch.object(rtk_bridge.subprocess, "run") as run, mock.patch("stdin_text.read_stdin", return_value="{}"):
            self.assertEqual(rtk_bridge.cmd_hook("antigravity"), 0)
        run.assert_not_called()


class InstructionFilesTest(unittest.TestCase):
    def test_antigravity_loads_agents_and_gemini(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("CLAUDE.md", "AGENTS.md", "GEMINI.md"):
                with open(os.path.join(root, name), "w", encoding="utf-8") as f:
                    f.write("# rules\n")
            loaded = validate_constitution.loaded_instruction_files
            self.assertEqual(loaded(root, {"JARVIS_TOOL": "antigravity"}), ["AGENTS.md", "GEMINI.md"])
            self.assertEqual(loaded(root, {"JARVIS_TOOL": "codex"}), ["AGENTS.md"])
            self.assertEqual(loaded(root, {"CLAUDECODE": "1"}), ["CLAUDE.md"])
            self.assertEqual(loaded(root, {"JARVIS_TOOL": "copilot"}), [])
            self.assertEqual(loaded(root, {}), [])


class FakeProc:
    def __init__(self, code, out, err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


class DriverTest(unittest.TestCase):
    ENVELOPE = {"conversation_id": "c1", "status": "SUCCESS", "response": "stage done", "error": None, "duration_seconds": 12.5,
                "num_turns": 7, "usage": {"input_tokens": 1000, "output_tokens": 80, "thinking_tokens": 40,
                                          "cache_read_tokens": 600, "total_tokens": 1720}}

    def test_command_and_prompt_file(self):
        seen = {}

        def popen(argv, **kw):
            path = argv[-1].split("in the file ", 1)[1].split(". Read", 1)[0]
            with open(path, encoding="utf-8") as f:
                seen.update(argv=argv, kw=kw, prompt=f.read(), path=path)
            return FakeProc(0, json.dumps(self.ENVELOPE))
        long_prompt = "do the stage\n" + "x" * 200000
        run = agent_driver.run("antigravity", long_prompt, cwd="/repo", popen=popen, dirs=["/art"],
                               cfg={"agents": {"tools": {"antigravity": {"models": {"default": "pro"}}}}})
        argv = seen["argv"]
        self.assertEqual(argv[:5], ["agy", "--output-format", "json", "--mode", "accept-edits"])
        self.assertEqual(argv[argv.index("--model") + 1], "pro")
        self.assertEqual(argv[-2], "-p")
        self.assertLess(len(argv[-1]), 400)  # the prompt never goes on the command line
        self.assertEqual(seen["prompt"], long_prompt)
        self.assertIs(seen["kw"]["stdin"], subprocess.DEVNULL)
        self.assertNotIn("input", seen["kw"])
        self.assertIn("/art", argv)
        self.assertIn(os.path.dirname(seen["path"]).replace("\\", "/"), [a.replace("\\", "/") for a in argv])
        self.assertNotIn("--dangerously-skip-permissions", argv)
        self.assertFalse(os.path.exists(seen["path"]))  # the temporary folder is removed
        self.assertEqual(seen["kw"]["env"]["JARVIS_TOOL"], "antigravity")
        self.assertTrue(run["ok"])
        self.assertEqual(run["text"], "stage done")
        self.assertEqual((run["usage"]["input_tokens"], run["usage"]["thinking_tokens"], run["usage"]["turns"]), (1000, 40, 7))

    def test_status_other_than_success_fails(self):
        for status in ("ERROR", "CANCELED", "INTERRUPTED", "INVALID", "WAITING"):
            env = dict(self.ENVELOPE, status=status, response="")
            run = agent_driver.run("antigravity", "p", popen=lambda argv, **kw: FakeProc(0, json.dumps(env)))
            self.assertFalse(run["ok"], status)
            self.assertIn(status, run["text"])
        env = dict(self.ENVELOPE, error={"message": "quota exceeded"}, response="")
        run = agent_driver.run("antigravity", "p", popen=lambda argv, **kw: FakeProc(0, json.dumps(env)))
        self.assertEqual((run["ok"], run["limit"]), (False, True))

    def test_soft_denied_action_is_not_a_success(self):
        notice = "Permission denied: run_command(git push) requires approval; skipped in headless mode\n"
        run = agent_driver.run("antigravity", "p", popen=lambda argv, **kw: FakeProc(0, json.dumps(self.ENVELOPE), notice))
        self.assertEqual((run["ok"], run["exit"], run["denials"]), (False, 0, 1))
        clean = agent_driver.run("antigravity", "p", popen=lambda argv, **kw: FakeProc(0, json.dumps(self.ENVELOPE), "loading...\n"))
        self.assertEqual((clean["ok"], clean["denials"]), (True, 0))

    def test_capabilities_and_validation(self):
        caps = agent_driver.capabilities("antigravity")
        self.assertEqual({k for k, v in caps.items() if v}, {"usage"})
        self.assertFalse(agent_driver.DRIVERS["antigravity"]["validated"])
        self.assertIn("antigravity", agent_driver.tools())
        self.assertEqual(agent_driver.DRIVERS["antigravity"]["api_key_env"], "GEMINI_API_KEY")


if __name__ == "__main__":
    unittest.main()
