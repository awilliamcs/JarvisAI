"""--root of the scripts and UTF-8 stdin of the hooks (1.23.1).

- stats.py: `cd <repo> && stats.py ... --root <repo>` in a session that started in another repository realigns the
  project (it used to keep the old one, because the --root equal to the cwd was taken as "not given").
- decisions_log.py without --root: the project of the session bound to the ID_Task, else the cwd with a warning.
- stdin_text.read_stdin: UTF-8 bytes behind a cp1252 stdin (Windows) are read as UTF-8.

Standard library only.
"""

import argparse
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import check_commit  # noqa: E402
import decisions_log  # noqa: E402
import stats  # noqa: E402
import stdin_text  # noqa: E402


def cp1252_stdin(text):
    return io.TextIOWrapper(io.BytesIO(text.encode("utf-8")), encoding="cp1252")


class StdinTest(unittest.TestCase):
    def test_utf8_bytes_behind_a_cp1252_stdin(self):
        with mock.patch("sys.stdin", cp1252_stdin('{"q": "regra de negócio"}')):
            self.assertEqual(json.loads(stdin_text.read_stdin())["q"], "regra de negócio")

    def test_text_stream_without_buffer_and_non_utf8_bytes(self):
        with mock.patch("sys.stdin", io.StringIO("já é texto")):
            self.assertEqual(stdin_text.read_stdin(), "já é texto")
        with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO("negócio".encode("cp1252")), encoding="cp1252")):
            self.assertIn("neg", stdin_text.read_stdin())  # not UTF-8: falls back to the locale, never raises

    def test_check_commit_reads_the_message_as_utf8(self):
        args = argparse.Namespace(message=None, msgfile=None)
        stdin = cp1252_stdin("feat(regras): explica a regra de negócio\n")
        stdin.isatty = lambda: False
        with mock.patch("sys.stdin", stdin):
            self.assertIn("negócio", check_commit.read_message(args))


class RootGivenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-root-")
        self.store = stats.Store(os.path.join(self.tmp, "art"))
        self.repo = os.path.join(self.tmp, "fintech")
        self.other = os.path.join(self.tmp, "jarvis")
        for d in (self.repo, self.other):
            os.makedirs(d)
        self.cwd = os.getcwd()
        os.chdir(self.repo)
        os.makedirs(os.path.dirname(self.store.session_state("s1")), exist_ok=True)
        with open(self.store.session_state("s1"), "w", encoding="utf-8") as f:
            json.dump({"sid": "s1", "cwd": self.other, "project": "jarvis"}, f)

    def tearDown(self):
        os.chdir(self.cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def given(self, root, sid="s1"):
        return stats._root_given(self.store, argparse.Namespace(root=root), sid)

    def test_root_equal_to_cwd_counts_when_the_session_knows_another_repository(self):
        self.assertTrue(self.given(self.repo))                 # the case of the D12 run: cd <repo> --root <repo>
        self.assertFalse(self.given("."))                      # no --root: the session keeps what it knows
        self.assertFalse(self.given(self.repo, sid=None))      # no Claude session: as before
        self.assertTrue(self.given(self.other))                # differs from the cwd: as before
        with open(self.store.session_state("s1"), "w", encoding="utf-8") as f:
            json.dump({"sid": "s1", "cwd": self.repo}, f)
        self.assertFalse(self.given(self.repo))                # the session already is in this repository


class DecisionsRootTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-dlog-")
        self.store = stats.Store(os.path.join(self.tmp, "art"))
        self.project_dir = os.path.join(self.tmp, "art", "Acme", "billing")
        os.makedirs(os.path.dirname(self.store.session_state("s1")), exist_ok=True)
        with open(self.store.session_state("s1"), "w", encoding="utf-8") as f:
            json.dump({"sid": "s1", "task": "docs-as-is", "tk_dir": self.project_dir, "project_dir": self.project_dir}, f)
        self.env = mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "s1"})
        self.env.start()
        self.from_env = mock.patch.object(stats.Store, "from_env", return_value=self.store)
        self.from_env.start()

    def tearDown(self):
        self.from_env.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def args(self, task, root="."):
        return argparse.Namespace(task=task, root=root, project=None, base=None, group=None, company=None)

    def test_without_root_uses_the_bound_session(self):
        self.assertEqual(decisions_log._plan_dir(self.args("docs-as-is")),
                         os.path.join(self.project_dir, "Plan", "docs-as-is"))

    def test_another_task_or_explicit_root_does_not_use_the_session(self):
        err = io.StringIO()
        with redirect_stderr(err), mock.patch.object(decisions_log.jp, "from_args") as fa:
            fa.return_value.task.return_value = "X"
            self.assertEqual(decisions_log._plan_dir(self.args("NN-1")), "X")
        self.assertIn("no --root", err.getvalue())
        with mock.patch.object(decisions_log.jp, "from_args") as fa:
            fa.return_value.task.return_value = "Y"
            self.assertEqual(decisions_log._plan_dir(self.args("docs-as-is", root=self.tmp)), "Y")


if __name__ == "__main__":
    unittest.main()
