#!/usr/bin/env python3
"""Parallel features of one project: the lock of the shared files, the decisions of state.md numbered by script,
the handoff of each feature, the merge drivers of the artifacts repository and the execution number of a
jarvis-sdlc run shared by its sessions."""

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import artifacts_sync  # noqa: E402
import file_lock  # noqa: E402
import jarvis_paths  # noqa: E402
import lessons  # noqa: E402
import state_memory  # noqa: E402

ENVS = ("JARVIS_PROJECTS_ROOT", "JARVIS_GROUP", "JARVIS_PROJECT", "JARVIS_COMPANY", "JARVIS_RUN_ID", "JARVIS_TASK",
        "JARVIS_STAGE", "JARVIS_ATTEMPT", "JARVIS_CONFIG", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")


def run(fn, argv):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = fn(argv)
    return rc, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in ENVS}
        self.tmp = tempfile.TemporaryDirectory()
        self.base = os.path.join(self.tmp.name, "art")
        self.common = ["--base", self.base, "--project", "pedidos", "--group", ""]

    def tearDown(self):
        self.tmp.cleanup()
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    @property
    def project_dir(self):
        return os.path.join(self.base, "pedidos")


class TestFileLock(Base):
    def test_atomic_write_replaces_and_leaves_no_temporary(self):
        path = os.path.join(self.tmp.name, "x", "f.json")
        file_lock.atomic_write(path, "one\n")
        file_lock.atomic_write(path, "two\n")
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "two\n")
        self.assertEqual(os.listdir(os.path.dirname(path)), ["f.json"])

    def test_lock_times_out_while_held_and_takes_over_a_stale_one(self):
        path = os.path.join(self.tmp.name, "f.json")
        with file_lock.locked(path):
            with self.assertRaises(file_lock.LockTimeout):
                with file_lock.locked(path, timeout=0.2):
                    pass
        self.assertFalse(os.path.exists(file_lock.lock_path(path)))
        with open(file_lock.lock_path(path), "w") as f:
            f.write("dead\n")
        os.utime(file_lock.lock_path(path), (1, 1))
        with file_lock.locked(path, timeout=0.5):
            pass

    def test_parallel_lessons_are_all_kept(self):
        def add(i):
            lessons.main(["add", "--feature", f"NN-{i}", "--signal", "gate_fail", "--source", f"a.py:{i}",
                          "--text", f"Run the build before the commit number {i}", *self.common])
        with redirect_stdout(io.StringIO()):
            threads = [threading.Thread(target=add, args=(i,)) for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        with open(os.path.join(self.project_dir, "lessons.json"), encoding="utf-8") as f:
            data = json.load(f)
        ids = sorted(l["id"] for l in data["lessons"])
        self.assertEqual(len(ids), 8)
        self.assertEqual(len(set(ids)), 8)
        self.assertEqual(data["next_id"], 9)


class TestDecisions(Base):
    def test_add_numbers_supersedes_and_keeps_the_handoff_section(self):
        state = os.path.join(self.project_dir, "state.md")
        os.makedirs(self.project_dir)
        with open(state, "w", encoding="utf-8") as f:
            f.write("# state\n\n## Decisions\n\n## Handoff\n\n- **Feature**: NN-1\n- **Stage**: Execute - in progress\n")
        rc, out = run(state_memory.main, ["decision", "add", "--decision", "Money in cents", "--reason", "no float",
                                          "--trade-off", "conversions", "--scope", "billing", *self.common])
        self.assertEqual((rc, out.strip()), (0, "AD-001"))
        rc, out = run(state_memory.main, ["decision", "add", "--decision", "Money in Decimal", "--reason", "precision",
                                          "--trade-off", "speed", "--scope", "billing", "--supersedes", "AD-001",
                                          *self.common])
        self.assertEqual(out.strip(), "AD-002")
        with open(state, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("- **Status**: superseded by AD-002", text)
        self.assertIn("### AD-002\n- **Decision**: Money in Decimal", text)
        self.assertIn("## Handoff\n\n- **Feature**: NN-1", text)
        self.assertLess(text.index("### AD-002"), text.index("## Handoff"))
        rc, out = run(state_memory.main, ["decision", "list", "--active", *self.common])
        self.assertEqual(out.strip(), "AD-002 (active): Money in Decimal")

    def test_add_creates_state_and_refuses_an_unknown_supersedes(self):
        rc, out = run(state_memory.main, ["decision", "add", "--decision", "d", "--reason", "r", "--trade-off", "t",
                                          "--scope", "s", *self.common])
        self.assertEqual(out.strip(), "AD-001")
        with open(os.path.join(self.project_dir, "state.md"), encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("# state\n\n## Decisions\n\n### AD-001\n"))
        rc, _ = run(state_memory.main, ["decision", "add", "--decision", "d", "--reason", "r", "--trade-off", "t",
                                        "--scope", "s", "--supersedes", "AD-009", *self.common])
        self.assertEqual(rc, 2)

    def test_parallel_adds_take_distinct_numbers(self):
        state = os.path.join(self.project_dir, "state.md")
        nums = []
        threads = [threading.Thread(target=lambda i=i: nums.append(
            state_memory.add_decision(state, f"decision {i}", "r", "t", "s"))) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(nums), [1, 2, 3, 4, 5, 6])

    def test_merge_joins_and_renumbers_a_collision(self):
        base = "# state\n\n## Decisions\n\n" + state_memory.entry_block(1, "A", "r", "t", "s", "2026-12-01") + "\n"
        ours = base + "\n" + state_memory.entry_block(2, "B on this side", "r", "t", "s", "2026-12-02")
        theirs = (base.replace("- **Status**: active", "- **Status**: superseded by AD-002") + "\n"
                  + state_memory.entry_block(2, "C on the other side", "r", "t", "s", "2026-12-02"))
        text, renumbered = state_memory.merge_state(ours, theirs)
        self.assertEqual(renumbered, [(2, 3)])
        self.assertIn("### AD-002\n- **Decision**: B on this side", text)
        self.assertIn("### AD-003\n- **Decision**: C on the other side", text)
        self.assertIn("renumbered at the merge", text)
        # AD-001 was superseded on the other side by its AD-002, which is AD-003 now
        self.assertIn("- **Status**: superseded by AD-003", text)
        again, more = state_memory.merge_state(text, theirs)
        self.assertEqual(more, [])
        self.assertEqual(again.count("### AD-"), 3)


class TestHandoff(Base):
    def test_own_file_then_legacy_then_none(self):
        os.makedirs(self.project_dir)
        with open(os.path.join(self.project_dir, "state.md"), "w", encoding="utf-8") as f:
            f.write("# state\n\n## Decisions\n\n## Handoff\n\n- **Feature**: NN-7 / Plan/NN-7\n- **Stage**: Tasks - completed\n")
        rc, out = run(state_memory.main, ["handoff", "show", "NN-7", *self.common])
        self.assertIn("result=LEGACY", out)
        self.assertIn("**Stage**: Tasks", out)
        rc, out = run(state_memory.main, ["handoff", "show", "NN-8", *self.common])
        self.assertIn("result=NONE", out)
        rc, out = run(state_memory.main, ["handoff", "path", "NN-8", *self.common])
        path = out.strip()
        self.assertEqual(path, os.path.join(self.project_dir, "Plan", "NN-8", "handoff.md"))
        self.assertTrue(os.path.isdir(os.path.dirname(path)))
        with open(path, "w", encoding="utf-8") as f:
            f.write("## Handoff\n\n- **Feature**: NN-8\n- **Etapa**: Execute - em andamento\n")
        rc, out = run(state_memory.main, ["handoff", "show", "NN-8", *self.common])
        self.assertIn("result=FOUND", out)
        rc, out = run(state_memory.main, ["handoff", "list", *self.common])
        self.assertIn("NN-8", out)
        self.assertIn("Execute - em andamento", out)
        self.assertIn("former Handoff in state.md: NN-7", out)


class TestLessonsMerge(Base):
    def lesson(self, lid, text, features, status="candidate"):
        return {"id": lid, "key": lessons._key("gate_fail", text), "text": text, "signal": "gate_fail", "scope": "",
                "status": status, "features": features, "recurrence": len(features), "harmful": 0,
                "evidence": [f"{lid}.py:1"], "created": "2026-12-01T00:00:00Z", "last_seen": "2026-12-01T00:00:00Z"}

    def test_union_by_key_promotes_and_renumbers(self):
        shared_mine = self.lesson("L-001", "Run the build before committing", ["NN-1"])
        shared_theirs = self.lesson("L-001", "Run the build before committing", ["NN-2"])
        ours = {"promote_threshold": 2, "next_id": 3,
                "lessons": [shared_mine, self.lesson("L-002", "Never swallow exceptions here", ["NN-1"])]}
        theirs = {"promote_threshold": 2, "next_id": 3,
                  "lessons": [shared_theirs, self.lesson("L-002", "Dates always in UTC in the API", ["NN-2"])]}
        data, renumbered = lessons.merge_stores(ours, theirs)
        self.assertEqual(renumbered, [("L-002", "L-003")])
        by_id = {l["id"]: l for l in data["lessons"]}
        self.assertEqual(by_id["L-001"]["features"], ["NN-1", "NN-2"])
        self.assertEqual(by_id["L-001"]["status"], "confirmed")
        self.assertEqual(by_id["L-003"]["text"], "Dates always in UTC in the API")
        self.assertEqual(data["next_id"], 4)


class TestMergeDriversInGit(Base):
    def git(self, repo, *argv):
        out = subprocess.run(["git", "-C", repo, "-c", "user.email=t@t", "-c", "user.name=t", "-c", "core.autocrlf=false",
                              *argv], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip()

    def test_two_runners_adding_lessons_and_decisions_rebase_cleanly(self):
        os.environ["GIT_CONFIG_GLOBAL"] = os.path.join(self.tmp.name, "no-gitconfig")
        os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
        remote = os.path.join(self.tmp.name, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", remote], check=True)
        a, b = os.path.join(self.tmp.name, "a"), os.path.join(self.tmp.name, "b")
        seed = os.path.join(self.tmp.name, "seed")
        subprocess.run(["git", "clone", "-q", remote, seed], check=True, capture_output=True)
        self.git(seed, "checkout", "-q", "-b", "main")
        proj = os.path.join(seed, "pedidos")
        state_memory.add_decision(os.path.join(proj, "state.md"), "First", "r", "t", "s", today="2026-12-01")
        with redirect_stdout(io.StringIO()):
            lessons.main(["init", "--base", seed, "--project", "pedidos", "--group", ""])
        self.git(seed, "add", "-A")
        self.git(seed, "commit", "-q", "-m", "seed")
        self.git(seed, "push", "-q", "origin", "main")
        for runner in (a, b):
            self.assertEqual(artifacts_sync.pull(remote, runner), "CLONED")
        for runner, word in ((a, "alpha"), (b, "beta")):
            state_memory.add_decision(os.path.join(runner, "pedidos", "state.md"), f"Decision {word}", "r", "t", "s")
            with redirect_stdout(io.StringIO()):
                lessons.main(["add", "--feature", f"NN-{word}", "--signal", "gate_fail", "--source", "x.py:1",
                              "--text", f"Lesson learned on runner {word}", "--base", runner, "--project", "pedidos",
                              "--group", ""])
        self.assertEqual(artifacts_sync.push(remote, a, "a"), "SYNCED")
        self.assertEqual(artifacts_sync.push(remote, b, "b"), "SYNCED")
        with open(os.path.join(b, "pedidos", "state.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("### AD-002\n- **Decision**: Decision alpha", text)
        self.assertIn("### AD-003\n- **Decision**: Decision beta", text)
        with open(os.path.join(b, "pedidos", "lessons.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(sorted(l["id"] for l in data["lessons"]), ["L-001", "L-002"])
        self.assertFalse([n for n in os.listdir(os.path.join(b, "pedidos")) if n.endswith((".lock", ".tmp"))])


class TestRunExecution(Base):
    def test_sessions_of_one_run_share_the_number(self):
        task_dir = os.path.join(self.tmp.name, "Plan", "NN-1")
        os.environ["JARVIS_RUN_ID"] = "nn-1-20261229-abc"
        n1 = jarvis_paths.execution_number(task_dir, "sess-spec#1", sid="sess-spec")
        n2 = jarvis_paths.execution_number(task_dir, "sess-plan#1", sid="sess-plan")
        self.assertEqual((n1, n2), (1, 1))
        self.assertEqual(jarvis_paths.execution_number(task_dir, "sess-plan#1", create=False), 1)
        os.environ["JARVIS_RUN_ID"] = "nn-1-20261230-def"
        self.assertEqual(jarvis_paths.execution_number(task_dir, "sess-dev#1", sid="sess-dev"), 2)
        os.environ.pop("JARVIS_RUN_ID")
        self.assertEqual(jarvis_paths.execution_number(task_dir, "person#1", sid="person"), 3)
        data = jarvis_paths.read_executions(task_dir)
        self.assertEqual(data["execucoes"][0]["aliases"], [{"ex": "sess-plan#1", "sid": "sess-plan"}])
        self.assertNotIn("run", data["execucoes"][2])

    def test_run_identity_and_stage_env(self):
        self.assertEqual(jarvis_paths.run_identity(), {})
        import sdlc_run
        ctx = sdlc_run.Context("NN-12", "acme", self.tmp.name, self.tmp.name)
        ctx.attempt = 2
        env = sdlc_run.stage_env("specify", ctx)
        self.assertTrue(env["JARVIS_RUN_ID"].startswith("nn-12-"))
        self.assertEqual((env["JARVIS_TASK"], env["JARVIS_STAGE"], env["JARVIS_ATTEMPT"]), ("NN-12", "specify", "2"))
        self.assertEqual(env["JARVIS_SESSION_ID"], f"{env['JARVIS_RUN_ID']}-specify-2")
        os.environ.update(env)
        self.assertEqual(jarvis_paths.run_identity(), {"run": env["JARVIS_RUN_ID"], "task": "NN-12", "stage": "specify",
                                                      "attempt": "2"})

    def test_driver_adds_the_extra_env(self):
        import agent_driver
        seen = {}

        def popen(argv, **kw):
            seen.update(kw["env"])
            return type("P", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        agent_driver.run("claude", "hi", cfg={}, popen=popen, extra_env={"JARVIS_TASK": "NN-3"})
        self.assertEqual(seen.get("JARVIS_TASK"), "NN-3")


if __name__ == "__main__":
    unittest.main()
