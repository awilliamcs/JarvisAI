#!/usr/bin/env python3
"""Diary of one feature across stages, attempts and tools (task_memory.py)."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import task_memory  # noqa: E402

ENVS = ("JARVIS_RUN_ID", "JARVIS_TASK", "JARVIS_STAGE", "JARVIS_ATTEMPT", "JARVIS_PROJECTS_ROOT", "JARVIS_GROUP",
        "JARVIS_PROJECT", "JARVIS_COMPANY")


class TestDiary(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in ENVS}
        self.tmp = tempfile.TemporaryDirectory()
        self.task_dir = os.path.join(self.tmp.name, "Plan", "NN-1")

    def tearDown(self):
        self.tmp.cleanup()
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_append_takes_the_run_identity_and_cuts_long_text(self):
        os.environ.update(JARVIS_RUN_ID="nn-1-run", JARVIS_ATTEMPT="2")
        rec = task_memory.append(self.task_dir, "specify", "done", "x" * 2000, tool="codex", model="gpt-x")
        self.assertEqual((rec["run"], rec["attempt"], rec["tool"], rec["model"]), ("nn-1-run", 2, "codex", "gpt-x"))
        self.assertLessEqual(len(rec["summary"]), task_memory.SUMMARY_CHARS)
        self.assertEqual(task_memory.read(self.task_dir), [rec])

    def test_a_provider_on_another_tool_is_named_with_it(self):
        rec = task_memory.append(self.task_dir, "execute", "done", "ok", tool="claude", provider="deepseek", model="ds-x")
        self.assertEqual((rec["tool"], rec["provider"]), ("claude", "deepseek"))
        self.assertIn("[deepseek on claude/ds-x]", task_memory.line_of(rec))
        own = task_memory.append(self.task_dir, "plan", "done", "ok", tool="codex")
        self.assertEqual(own["provider"], "codex")
        self.assertIn("[codex]", task_memory.line_of(own))

    def test_brief_keeps_the_newest_and_says_what_was_left_out(self):
        for i in range(30):
            task_memory.append(self.task_dir, "execute", "retry", f"attempt {i} " + "y" * 150,
                               feedback="gate red", at=f"2026-12-29T10:{i:02d}:00Z")
        text = task_memory.brief(self.task_dir, max_chars=1200)
        self.assertLessEqual(len(text), 1300)
        self.assertIn("attempt 29", text.splitlines()[-1])
        self.assertIn("older line(s) left out", text.splitlines()[0])
        self.assertIn("stopped by: gate red", text)

    def test_lines_merged_out_of_order_are_read_in_time_order(self):
        task_memory.append(self.task_dir, "plan", "done", "second", at="2026-12-29T11:00:00Z")
        task_memory.append(self.task_dir, "specify", "done", "first", at="2026-12-29T10:00:00Z")
        with open(task_memory.diary_path(self.task_dir), "a", encoding="utf-8") as f:
            f.write("not json\n")
        self.assertEqual([r["summary"] for r in task_memory.read(self.task_dir)], ["first", "second"])

    def test_cli_note_show_brief(self):
        base = os.path.join(self.tmp.name, "art")
        common = ["--base", base, "--project", "pedidos", "--group", ""]
        out = io.StringIO()
        with redirect_stdout(out):
            task_memory.main(["note", "NN-9", "--stage", "execute", "--summary", "T3 paused at the repository layer",
                              "--tool", "claude", *common])
            task_memory.main(["show", "NN-9", "--json", *common])
            task_memory.main(["brief", "NN-8", *common])
        text = out.getvalue()
        self.assertIn("execute #1 [claude] note: T3 paused", text)
        self.assertIn('"stage": "execute"', text)
        self.assertIn("(no diary for NN-8)", text)
        self.assertTrue(os.path.isfile(os.path.join(base, "pedidos", "Plan", "NN-9", "diary.jsonl")))
        self.assertEqual(json.loads(text[text.index("[\n"):text.rindex("]") + 1])[0]["tool"], "claude")


if __name__ == "__main__":
    unittest.main()
