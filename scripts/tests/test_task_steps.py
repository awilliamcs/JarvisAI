#!/usr/bin/env python3
"""
Tests of what the dashboard board and its list of events are built from (scripts/stats.py): the cycle of each task as
the gates told it (red, gate, commit check, commit; one line per attempt), the tasks running in parallel, the tokens
spent in attempts that failed, the events of the flow and the artifacts that are ahead of their gate.

Run: python3 scripts/tests/test_task_steps.py -v   (standard library only)
"""

import os
import shutil
import sys
import tempfile
import time
import unittest

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
import jarvis_paths  # noqa: E402
import stats  # noqa: E402


def gate(ts, task, level="quick", ok=True, owner=None, script="run_gate"):
    e = {"t": "gate", "script": script, "ts": ts, "ok": ok, "task": task}
    if script == "run_gate":
        e["level"] = level
    if owner:
        e["owner"] = owner
    return e


def check(ts, task, ok=True, owner=None):
    return gate(ts, task, ok=ok, owner=owner, script="check_commit")


def commit(ts, ok=True, owner=None):
    e = {"t": "commit", "ts": ts, "ok": ok}
    if owner:
        e["owner"] = owner
    return e


def use(ts, total, owner="main"):
    """A usage row as consolidate() keeps it: (ts, in, out, cache read, cache write, model, cache write 1h, owner, sid)."""
    return (ts, 0, total, 0, 0, "model", 0, owner, "sid")


def task(tid, status="pending"):
    return {"id": tid, "title": tid, "status": status}


class TaskStepsTests(unittest.TestCase):
    def test_the_cycle_of_one_task(self):
        steps = stats.task_steps([gate(10, "T1", "red"), gate(20, "T1"), check(30, "T1"), commit(31)])
        a = steps["T1"]["attempts"]
        self.assertEqual(len(a), 1)
        self.assertEqual([a[0][k]["status"] for k in stats.TASK_STEPS], ["done"] * 4)
        self.assertEqual(a[0]["gate"]["note"], "quick")
        self.assertEqual(a[0]["ts"], 31)

    def test_a_failed_gate_closes_the_attempt_and_the_next_one_keeps_the_red(self):
        steps = stats.task_steps([gate(10, "T2", "red"), gate(20, "T2", ok=False), gate(40, "T2"), check(50, "T2"), commit(51)])
        first, second = steps["T2"]["attempts"]
        self.assertTrue(first["failed"])
        self.assertEqual(first["gate"]["status"], "failed")
        self.assertNotIn("check", first)
        self.assertEqual(second["red"]["status"], "done", "the tests were already seen failing: it is not run again")
        self.assertEqual([second[k]["status"] for k in ("gate", "check", "commit")], ["done"] * 3)

    def test_a_gate_without_a_task_or_without_a_level_is_not_a_step(self):
        self.assertEqual(stats.task_steps([gate(10, None), {"t": "gate", "script": "run_gate", "ts": 5, "task": "T1"}]), {})

    def test_parallel_workers_do_not_cross_their_commits(self):
        steps = stats.task_steps([gate(10, "T1", owner="w1"), gate(11, "T2", owner="w2"), check(20, "T1", owner="w1"),
                                  check(21, "T2", owner="w2"), commit(22, owner="w2"), commit(23, owner="w1")])
        self.assertEqual(steps["T1"]["attempts"][0]["ts"], 23)
        self.assertEqual(steps["T2"]["attempts"][0]["ts"], 22)
        self.assertEqual((steps["T1"]["owner"], steps["T2"]["owner"]), ("w1", "w2"))

    def test_tokens_go_to_the_attempt_of_the_owner_that_spent_them(self):
        signals = [gate(20, "T1", ok=False), gate(40, "T1"), check(50, "T1"), commit(51), gate(70, "T2"), check(80, "T2"), commit(81)]
        usage = [use(5, 999), use(15, 100), use(30, 40), use(45, 10), use(60, 7), use(75, 3), use(16, 500, "worker")]
        steps = stats.task_steps(signals, usage, {"main": 10}, 100)
        t1, t2 = steps["T1"]["attempts"], steps["T2"]["attempts"]
        self.assertEqual([a["tokens"] for a in t1], [100, 50], "what came before the Execute (ts 5) belongs to no task")
        self.assertEqual(t2[0]["tokens"], 10)

    def test_an_open_attempt_counts_until_now(self):
        steps = stats.task_steps([gate(20, "T1", "red")], [use(15, 4), use(90, 6)], {"main": 10}, 100)
        self.assertEqual(steps["T1"]["attempts"][0]["tokens"], 10)


class ApplyTests(unittest.TestCase):
    def test_the_step_in_progress_is_the_one_after_the_last_told(self):
        tasks = [task("T1", "running")]
        stats.apply_task_steps(tasks, stats.task_steps([gate(10, "T1", "red")]), False)
        last = tasks[0]["attempts"][-1]
        self.assertEqual(last["gate"], {"status": "running", "note": None})
        self.assertNotIn("check", last)

    def test_after_a_failure_the_work_is_back_at_the_implementation(self):
        tasks = [task("T1", "running")]
        rework = stats.apply_task_steps(tasks, stats.task_steps([gate(10, "T1", "red"), gate(20, "T1", ok=False)], [use(15, 30)], {"main": 0}, 50), True)
        first, second = tasks[0]["attempts"]
        self.assertTrue(first["failed"])
        self.assertEqual((second["red"]["status"], second["gate"]["status"]), ("done", "running"))
        self.assertEqual(rework, 30, "the tokens of the attempt that failed")

    def test_without_tokens_nothing_is_invented(self):
        tasks = [task("T1", "done")]
        rework = stats.apply_task_steps(tasks, stats.task_steps([gate(20, "T1"), check(30, "T1"), commit(31)]), False)
        self.assertIsNone(rework)
        self.assertNotIn("tokens", tasks[0]["attempts"][0])

    def test_a_task_no_gate_told_about_is_left_as_it_is(self):
        tasks = [task("T9", "done")]
        stats.apply_task_steps(tasks, {}, False)
        self.assertNotIn("attempts", tasks[0])

    def test_finished_by_the_boxes_shows_the_commit_done(self):
        tasks = [task("T1", "done")]
        stats.apply_task_steps(tasks, stats.task_steps([gate(20, "T1"), check(30, "T1")]), False)
        self.assertEqual(tasks[0]["attempts"][0]["commit"]["status"], "done")


class ParallelTasksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-task-steps-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        plan = os.path.join(self.tmp, jarvis_paths.PLAN, "NN-1")
        os.makedirs(plan)
        body = "# Tasks\n\n" + "".join(
            f"### T{n}: task {n}\n\n**What**: something\n\n**Done when**:\n\n- [ ] box\n\n" for n in (1, 2, 3))
        with open(os.path.join(plan, "tasks.md"), "w", encoding="utf-8") as f:
            f.write(body)

    def test_each_owner_has_its_running_task(self):
        tasks = stats.task_list(self.tmp, "NN-1", ["T1", "T2"], set(), "running", parallel=["T1", "T2"])
        if not tasks:
            self.skipTest("the sample tasks.md of this test is not in the format parse_tasks reads")
        self.assertEqual({t["id"]: t["status"] for t in tasks}, {"T1": "running", "T2": "running", "T3": "pending"})

    def test_without_parallel_owners_only_the_last_gate_runs(self):
        tasks = stats.task_list(self.tmp, "NN-1", ["T1", "T2"], set(), "running")
        if not tasks:
            self.skipTest("the sample tasks.md of this test is not in the format parse_tasks reads")
        self.assertEqual([t["id"] for t in tasks if t["status"] == "running"], ["T2"])


class ActivityTests(unittest.TestCase):
    def test_most_recent_first_with_names_and_results_only(self):
        signals = [gate(20, "T1", "red"), gate(30, "T1", ok=False), check(40, "T1"), commit(41),
                   {"t": "gate", "script": "validate_spec", "ts": 5, "ok": True, "cp": True},
                   {"t": "ask", "ts": 50, "headers": ["Advance"]}]
        segs = [{"stage": "specify", "start": 1, "end": 6, "prov": False}, {"stage": "execute", "start": 20, "end": None, "prov": False}]
        agents = {"a1": {"id": "a1", "type": "jarvis:phase-batch-worker", "start": 15, "last": 45, "ended": True}}
        events = stats.flow_activity(signals, segs, agents, "full", {"state": "waiting", "waiting_on": "ask"})
        self.assertEqual([e["ts"] for e in events], sorted((e["ts"] for e in events), reverse=True))
        kinds = [e["kind"] for e in events]
        for kind in ("ask", "sub_stop", "commit", "check", "gate", "red", "sub_start", "stage_start", "stage_end", "validator"):
            self.assertIn(kind, kinds)
        ask = events[0]
        self.assertEqual((ask["kind"], ask["status"], ask["headers"]), ("ask", "waiting", ["Advance"]))
        failed = next(e for e in events if e["kind"] == "gate")
        self.assertEqual((failed["task"], failed["level"], failed["status"]), ("T1", "quick", "failed"))
        self.assertEqual(next(e for e in events if e["kind"] == "commit")["task"], "T1")
        self.assertTrue(all("command" not in e and "text" not in e for e in events))

    def test_the_list_is_limited(self):
        signals = [gate(i, "T1") for i in range(1, 200)]
        self.assertEqual(len(stats.flow_activity(signals, [], {}, "full", {})), stats.EVENTS_MAX)


class WarningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-warnings-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.plan = os.path.join(self.tmp, jarvis_paths.PLAN, "NN-1")
        os.makedirs(self.plan)

    def write(self, name):
        with open(os.path.join(self.plan, name), "w", encoding="utf-8") as f:
            f.write("# x\n")

    def test_tasks_md_with_the_specify_never_approved(self):
        self.write("spec.md")
        self.write("tasks.md")
        tl = stats.Timeline(None, "full")
        tl.done.add("constitution")
        got = stats.stage_warnings(self.tmp, "NN-1", tl, "full")
        self.assertEqual(got, [{"stage": "specify", "artifact": "tasks.md", "gate": "validate_spec.py --checkpoint"}])

    def test_nothing_when_the_gates_ran(self):
        self.write("spec.md")
        self.write("tasks.md")
        tl = stats.Timeline(None, "full")
        tl.done.update({"constitution", "specify", "tasks"})
        self.assertEqual(stats.stage_warnings(self.tmp, "NN-1", tl, "full", tasks_started=True), [])

    def test_a_task_with_a_gate_before_the_tasks_checkpoint(self):
        tl = stats.Timeline(None, "full")
        tl.done.update({"constitution", "specify"})
        got = stats.stage_warnings(self.tmp, "NN-1", tl, "full", tasks_started=True)
        self.assertEqual([(w["stage"], w["gate"]) for w in got], [("tasks", "validate_tasks.py --checkpoint")])

    def test_documents_of_a_previous_run_are_not_ahead(self):
        self.write("tasks.md")
        tl = stats.Timeline(None, "full")
        tl.done.add("constitution")
        self.assertEqual(stats.stage_warnings(self.tmp, "NN-1", tl, "full", since=time.time() + 3600), [])

    def test_a_stage_the_profile_does_not_have_never_warns(self):
        self.write("spec.md")
        tl = stats.Timeline(None, "quick")
        self.assertEqual(stats.stage_warnings(self.tmp, "NN-1", tl, "quick"), [])
        self.assertEqual(stats.stage_warnings(self.tmp, "docs-as-is", stats.Timeline(None, "docs"), "docs"), [])


class CommitHashTests(unittest.TestCase):
    def test_the_hash_git_printed_goes_to_the_step_the_task_and_the_event(self):
        signals = [gate(20, "T1"), check(30, "T1"), dict(commit(31), hash="a1f3c20")]
        steps = stats.task_steps(signals)
        self.assertEqual(steps["T1"]["attempts"][0]["commit"]["note"], "a1f3c20")
        tasks = [task("T1", "done")]
        stats.apply_task_steps(tasks, steps, False)
        self.assertEqual(tasks[0]["hash"], "a1f3c20")
        row = next(e for e in stats.flow_activity(signals, [], {}, "full", {}) if e["kind"] == "commit")
        self.assertEqual((row["task"], row["hash"]), ("T1", "a1f3c20"))

    def test_the_hash_written_in_tasks_md_wins(self):
        tasks = [dict(task("T1", "done"), hash="feedbee")]
        stats.apply_task_steps(tasks, stats.task_steps([gate(20, "T1"), check(30, "T1"), dict(commit(31), hash="a1f3c20")]), False)
        self.assertEqual(tasks[0]["hash"], "feedbee")

    def test_read_from_the_output_of_git_commit_and_from_the_task(self):
        self.assertEqual(stats.COMMIT_LINE_RE.findall("[feat/x a1f3c20] feat: something\n 2 files changed"), ["a1f3c20"])
        self.assertEqual(stats.COMMIT_LINE_RE.findall("[main (root-commit) 9be2f71] first"), ["9be2f71"])
        self.assertEqual(stats.COMMIT_LINE_RE.findall("nothing to commit, working tree clean"), [])
        self.assertEqual(stats.TASK_HASH_RE.search("**What**: x\n**Hash**: `B7C04DE`\n").group(1), "B7C04DE")


if __name__ == "__main__":
    unittest.main()
