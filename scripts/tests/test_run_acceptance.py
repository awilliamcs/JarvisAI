#!/usr/bin/env python3
"""
run_acceptance.py - the deterministic half of the acceptance tests stage: prepare, up, down and report.

The up / down tests start real processes: two tiny HTTP servers, each one a "project" in its own git repository,
the front depending on the API. Nothing leaves the machine and every process started is stopped.

Run: python3 scripts/tests/test_run_acceptance.py -v   (standard library only)
"""

import base64
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
import run_acceptance as ra  # noqa: E402
import validate_acceptance as va  # noqa: E402

SECRET = "s3cr3t-value-9f2c"
PY = f'"{sys.executable}"'
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
SERVER = '''import http.server, os, sys
open("env.txt", "w").write(os.environ.get("LOG_LEVEL", "") + "|" + os.environ.get("JARVIS_TEST_ENV_FILE", "") + "|" + os.environ.get("KEEP", ""))
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()
    def log_message(self, *a):
        pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
'''
TASKS = """# Tasks - T-1

**Status**: Approved

## Acceptance Scenarios

| ID | Scenario | Requirement | Task | Kind | Expected result |
|---|---|---|---|---|---|
| CT-01 | Create an order with a valid payload | REQ-01 | T1 | api | 201 with the order id |
| CT-02 | Order list shows the new order | REQ-02 | T2 | ui | The order is on the first row |
| CT-03 | E-mail reaches the customer | REQ-03 | T2 | manual - needs a real inbox | E-mail received |

**Not covered**: none
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def git_repo(path):
    os.makedirs(path)
    with open(os.path.join(path, "server.py"), "w", encoding="utf-8") as f:
        f.write(SERVER)
    with open(os.path.join(path, ".env.test"), "w", encoding="utf-8") as f:
        f.write("NEVER_READ=1\n")
    for argv in (["init", "-q"], ["add", "."],
                 ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "init"]):
        subprocess.run(["git", "-C", path] + argv, check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-acc-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.web, self.api = os.path.join(self.tmp, "repos", "web"), os.path.join(self.tmp, "repos", "api")
        git_repo(self.web)
        git_repo(self.api)
        self.web_port, self.api_port = free_port(), free_port()
        self.tests = {
            "version": 1,
            "defaults": {"personal_data": {"env_has_real": False}},
            "environments": [{"id": "local", "target": "local", "env_file": ".env.test", "vars": {"LOG_LEVEL": "warn", "KEEP": "file"}}],
            "projects": [
                {"id": "web", "repo": "web", "kinds": ["api", "ui"], "environment": "local",
                 "up": f"{PY} server.py {self.web_port}", "down": f'{PY} -c "print(1)"',
                 "ready": {"url": f"http://127.0.0.1:{self.web_port}/health", "timeout_s": 40},
                 "base_url": f"http://127.0.0.1:{self.web_port}", "depends_on": ["api"],
                 "auth": {"mode": "api_key", "key_env": "API_KEY"}},
                {"id": "api", "repo": "api", "kinds": ["api"], "environment": "local",
                 "up": f"{PY} server.py {self.api_port}", "down": f'{PY} -c "print(1)"',
                 "ready": {"url": f"http://127.0.0.1:{self.api_port}/health", "timeout_s": 40},
                 "api_url": f"http://127.0.0.1:{self.api_port}",
                 "seed": f"{PY} -c \"open('seeded.txt','w').write('ok')\""},
            ],
        }
        self.art = os.path.join(self.tmp, "art")
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        self.tests_path = os.path.join(self.tmp, "acme.tests.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"companies": [{"id": "acme", "artifacts": {"dir": self.art, "projects_root": os.path.join(self.tmp, "repos")},
                                      "tests": {"file": "acme.tests.json"}}]}, f)
        self.save_tests()
        self.plan_dir = os.path.join(self.art, "web", "Plan", "T-1")
        os.makedirs(self.plan_dir)
        self.write_tasks(TASKS)
        env = {"JARVIS_CONFIG": self.cfg, "JARVIS_ARTIFACTS_DIR": self.art, "JARVIS_COMPANY": "", "JARVIS_GROUP": "",
               "JARVIS_PROJECT": "", "JARVIS_PROJECTS_ROOT": "", "JARVIS_STATS_DIR": os.path.join(self.tmp, ".stats"),
               "CLAUDE_CODE_SESSION_ID": "acc-test", "JARVIS_TEST_ACME_API_KEY": SECRET, "KEEP": "process"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("LOG_LEVEL", None)

    def save_tests(self):
        with open(self.tests_path, "w", encoding="utf-8") as f:
            json.dump(self.tests, f)

    def write_tasks(self, text):
        with open(os.path.join(self.plan_dir, "tasks.md"), "w", encoding="utf-8") as f:
            f.write(text)

    def run_cmd(self, command, *extra, company="acme"):
        argv = [command, "T-1", "--root", self.web] + (["--company", company] if company else []) + list(extra)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = ra.main(argv)
        return code, out.getvalue()

    def run_dir(self):
        return ra.latest_run(os.path.join(self.art, "web", "Resume", "T-1"))

    def answers(self, port):
        return ra.probe(f"http://127.0.0.1:{port}/health", timeout=2)

    def wait_gone(self, port, seconds=15):
        end = time.time() + seconds
        while time.time() < end and self.answers(port):
            time.sleep(0.3)
        return not self.answers(port)


class PrepareTest(Base):
    def test_ready_writes_the_plan_without_any_secret(self):
        code, out = self.run_cmd("prepare")
        self.assertEqual(code, 0, out)
        self.assertIn("result=READY", out.splitlines()[-1])
        self.assertIn("starts     api -> web", out)
        self.assertIn("JARVIS_TEST_ACME_API_KEY", out)
        self.assertNotIn(SECRET, out)
        run_dir = self.run_dir()
        self.assertEqual(os.path.basename(run_dir), "acceptance_v1")
        with open(os.path.join(run_dir, "plan.json"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn(SECRET, text)
        self.assertNotIn("NEVER_READ", text)
        plan = json.loads(text)
        self.assertEqual([s["id"] for s in plan["scenarios"]], ["CT-01", "CT-02", "CT-03"])
        self.assertEqual([s["kind"] for s in plan["scenarios"]], ["api", "ui", "manual"])
        self.assertEqual(plan["secrets"], [{"name": "API_KEY", "env": "JARVIS_TEST_ACME_API_KEY"}])
        self.assertEqual([d["id"] for d in plan["depends_on"]], ["api"])
        self.assertTrue(plan["publish"]["evidence_allowed"])
        self.assertTrue(os.path.isdir(plan["evidence_dir"]))
        self.assertTrue(ra.inside(plan["results"], os.path.join(self.art, "web", "Resume", "T-1")))

    def test_same_execution_reuses_the_folder(self):
        self.run_cmd("prepare")
        self.run_cmd("prepare")
        self.assertEqual([n for n, _ in ra.run_dirs(os.path.join(self.art, "web", "Resume", "T-1"))], [1])

    def test_skip_when_there_is_nothing_to_run(self):
        code, out = self.run_cmd("prepare", company=None)
        self.assertEqual((code, out.splitlines()[-1]), (1, "result=SKIP"))
        self.write_tasks("# Tasks\n\n## Phases\n")
        code, out = self.run_cmd("prepare")
        self.assertEqual((code, out.splitlines()[-1]), (1, "result=SKIP"))
        self.write_tasks("# Tasks\n\n## Acceptance Scenarios\n\nN/A - internal refactoring, nothing observable from outside\n")
        code, out = self.run_cmd("prepare")
        self.assertEqual(code, 1)
        self.assertIn("internal refactoring", out)
        self.write_tasks(TASKS)
        self.tests["projects"][0]["repo"] = "other"
        self.tests["projects"][0]["id"] = "other"
        self.save_tests()
        code, out = self.run_cmd("prepare")
        self.assertEqual(code, 1)
        self.assertIn("has no entry in `projects`", out)
        self.assertIsNone(self.run_dir())

    def test_blocked_before_anything_starts(self):
        self.tests["environments"][0]["protected"] = True
        self.tests["projects"][0]["auth"] = {"mode": "storage_state"}
        self.save_tests()
        code, out = self.run_cmd("prepare", "--unattended")
        self.assertEqual((code, out.splitlines()[-1]), (5, "result=BLOCKED"))
        self.assertIn("is protected", out)
        self.assertIn("needs a person at the keyboard", out)
        self.tests["environments"][0] = {"id": "local", "target": "environment"}
        self.save_tests()
        code, out = self.run_cmd("prepare")
        self.assertEqual(code, 5)
        self.assertIn("target `environment` is not supported yet", out)
        self.assertIsNone(self.run_dir())

    def test_invalid_when_the_machine_lacks_something(self):
        del os.environ["JARVIS_TEST_ACME_API_KEY"]
        code, out = self.run_cmd("prepare")
        self.assertEqual((code, out.splitlines()[-1]), (4, "result=INVALID"))
        self.assertIn("JARVIS_TEST_ACME_API_KEY is not set", out)
        os.environ["JARVIS_TEST_ACME_API_KEY"] = SECRET
        os.remove(os.path.join(self.api, ".env.test"))
        code, out = self.run_cmd("prepare")
        self.assertEqual(code, 4)
        self.assertIn("projects[api].env_file: file not found", out)

    def test_commands_need_a_prepared_run(self):
        for command in ("up", "down", "report"):
            code, out = self.run_cmd(command)
            self.assertEqual((code, out.splitlines()[-1]), (4, "result=INVALID"), command)


class StackTest(Base):
    def tearDown(self):
        self.run_cmd("down")

    def test_up_starts_in_order_and_down_stops_what_it_started(self):
        self.run_cmd("prepare")
        code, out = self.run_cmd("up")
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("up         api"), out.index("up         web"))
        self.assertTrue(self.answers(self.api_port) and self.answers(self.web_port))
        self.assertTrue(os.path.isfile(os.path.join(self.api, "seeded.txt")))
        with open(os.path.join(self.web, "env.txt"), encoding="utf-8") as f:
            level, env_file, keep = f.read().split("|")
        self.assertEqual(level, "warn")                    # `vars` of the environment reach the command
        self.assertEqual(keep, "process")                  # ...but the process environment wins
        real = lambda p: os.path.normcase(os.path.realpath(p))  # noqa: E731 - the temp folder may come as a short (8.3) path
        self.assertEqual(real(env_file), real(os.path.join(self.web, ".env.test")))
        state = ra.load_run(self.run_dir())
        self.assertEqual((state["status"], [u["id"] for u in state["started"]]), ("up", ["api", "web"]))
        self.assertTrue(all(u["pid"] and u["stamp"] for u in state["started"]))

        code, out = self.run_cmd("up")
        self.assertEqual(code, 1)
        self.assertIn("already up", out)

        code, out = self.run_cmd("down")
        self.assertEqual((code, out.splitlines()[-1].split()[0]), (0, "result=DOWN"))
        self.assertTrue(self.wait_gone(self.web_port) and self.wait_gone(self.api_port))
        self.assertEqual(ra.load_run(self.run_dir())["started"], [])

    def test_a_failing_project_stops_what_was_already_up(self):
        self.tests["projects"][0]["up"] = f'{PY} -c "import sys; print(\'boom {SECRET}\'); sys.exit(3)"'
        self.save_tests()
        self.run_cmd("prepare")
        code, out = self.run_cmd("up")
        self.assertEqual((code, out.splitlines()[-1]), (1, "result=FAILED"))
        self.assertIn("projects[web]: `up` ended with exit code 3", out)
        self.assertIn("boom ***", out)
        self.assertNotIn(SECRET, out)
        self.assertTrue(self.wait_gone(self.api_port))
        self.assertEqual(ra.load_run(self.run_dir())["status"], "failed")

    def test_something_already_answering_is_an_error_unless_reused(self):
        other = subprocess.Popen([sys.executable, "server.py", str(self.api_port)], cwd=self.api,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        end = time.time() + 20
        while time.time() < end and not self.answers(self.api_port):
            time.sleep(0.2)
        self.run_cmd("prepare")
        code, out = self.run_cmd("up")
        self.assertEqual(code, 1)
        self.assertIn("already answers before `up`", out)
        code, out = self.run_cmd("up", "--reuse")
        self.assertEqual(code, 0, out)
        self.assertIn("reused     api", out)
        self.run_cmd("down")
        self.assertTrue(self.wait_gone(self.web_port))
        self.assertTrue(self.answers(self.api_port))       # not started by the run: left alone
        self.assertIsNone(other.poll())


class ReportTest(Base):
    def setUp(self):
        super().setUp()
        self.run_cmd("prepare")
        self.dir = self.run_dir()

    def evidence(self, name, content):
        path = os.path.join(self.dir, "evidence", name)
        with open(path, "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return f"evidence/{name}"

    def results(self, *entries):
        with open(os.path.join(self.dir, "results.json"), "w", encoding="utf-8") as f:
            json.dump({"scenarios": list(entries)}, f)

    def passing(self):
        return [
            {"id": "CT-01", "status": "passed", "obtained": "201 with id 42",
             "evidence": [self.evidence("CT-01-response.http", f"HTTP/1.1 201\nAuthorization: Bearer abc.def\nx-key: {SECRET}\n\n{{\"id\": 42}}")]},
            {"id": "CT-02", "status": "passed", "obtained": "order 42 on the first row", "evidence": [self.evidence("CT-02.png", PNG)]},
        ]

    def test_pass_writes_results_and_a_self_contained_report(self):
        self.results(*self.passing())
        code, out = self.run_cmd("report")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-1].split()[0], "result=PASS")
        self.assertIn("2 passed · 0 failed · 0 not executed · 1 manual", out)
        self.assertIn("a secret was found and masked in: evidence/CT-01-response.http", out)
        with open(os.path.join(self.dir, "results.json"), encoding="utf-8") as f:
            results = json.load(f)
        self.assertEqual((results["verdict"], results["round"], results["project"]), ("PASS", 1, "web"))
        self.assertEqual(results["totals"], {"passed": 2, "failed": 0, "not_run": 0, "manual": 1})
        by_id = {s["id"]: s for s in results["scenarios"]}
        self.assertEqual(by_id["CT-01"]["expected"], "201 with the order id")
        self.assertEqual((by_id["CT-03"]["status"], by_id["CT-03"]["notes"]), ("manual", "manual - needs a real inbox"))
        with open(os.path.join(self.dir, "report.html"), encoding="utf-8") as f:
            report = f.read()
        self.assertIn("data:image/png;base64,", report)
        self.assertIn("Create an order with a valid payload", report)
        self.assertNotIn("<script", report)
        self.assertNotIn("http://", report.replace("http://127.0.0.1", ""))   # nothing loaded from outside
        with open(os.path.join(self.dir, "evidence", "CT-01-response.http"), encoding="utf-8") as f:
            saved = f.read()
        for text in (report, saved):
            self.assertNotIn(SECRET, text)
            self.assertNotIn("abc.def", text)
            self.assertIn("***", text)

    def test_portuguese_labels_follow_the_language_of_the_company(self):
        plan_path = os.path.join(self.dir, "plan.json")
        plan = ra.read_json(plan_path)
        plan["language"] = "pt-BR"
        ra.write_json(plan_path, plan)
        self.results(*self.passing())
        self.run_cmd("report")
        with open(os.path.join(self.dir, "report.html"), encoding="utf-8") as f:
            report = f.read()
        self.assertIn("Testes de aceitação - T-1", report)
        self.assertIn("Esperado", report)

    def test_fail_and_incomplete_block_and_rounds_are_counted(self):
        first = self.passing()
        self.results(first[0])                             # CT-02 not reported
        code, out = self.run_cmd("report")
        self.assertEqual((code, out.splitlines()[-1].split()[0]), (1, "result=INCOMPLETE"))
        self.assertIn("NOT-RUN    CT-02", out)
        first[1].update(status="failed", obtained="the list is empty")
        self.results(*first)
        code, out = self.run_cmd("report")
        self.assertEqual((code, out.splitlines()[-1].split()[0]), (1, "result=FAIL"))
        self.assertIn("FAILED     CT-02 [REQ-02 · T2] the list is empty", out)
        first[1].update(status="passed", obtained="order on the first row")
        self.results(*first)
        code, out = self.run_cmd("report")
        self.assertEqual(code, 0, out)
        self.assertEqual([r["verdict"] for r in ra.load_run(self.dir)["rounds"]], ["INCOMPLETE", "FAIL", "PASS"])
        code, out = self.run_cmd("report")                 # reading the file it completed itself
        self.assertEqual(code, 0, out)

    def test_evidence_or_zero(self):
        outside = os.path.join(self.tmp, "outside.txt")
        open(outside, "w").close()
        self.results({"id": "CT-01", "status": "passed", "obtained": "ok", "evidence": []},
                     {"id": "CT-02", "status": "passed", "obtained": "ok", "evidence": ["evidence/missing.png", outside]},
                     {"id": "CT-03", "status": "skipped"},
                     {"id": "CT-09", "status": "passed"},
                     {"id": "CT-01", "status": "failed"})
        code, out = self.run_cmd("report")
        self.assertEqual((code, out.splitlines()[-1]), (4, "result=INVALID"))
        for expected in ("CT-01: passed without an evidence file", "file not found (evidence/missing.png)",
                         "is outside the folder of the run", "CT-03.status: expected one of", "`CT-09` is not a scenario of the plan",
                         "CT-01: reported twice"):
            self.assertIn(expected, out)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "report.html")))

    def test_failed_needs_what_happened_and_not_run_needs_why(self):
        self.results({"id": "CT-01", "status": "failed"}, {"id": "CT-02", "status": "not-run"})
        code, out = self.run_cmd("report")
        self.assertEqual(code, 4)
        self.assertIn("CT-01.obtained: is missing", out)
        self.assertIn("CT-02.notes: is missing", out)

    def test_evidence_is_not_published_without_the_personal_data_answer(self):
        self.tests["defaults"] = {}
        self.save_tests()
        self.run_cmd("prepare")
        self.results(*self.passing())
        code, out = self.run_cmd("report")
        self.assertEqual(code, 0, out)
        self.assertIn("the evidence is not published to the tracker", out)
        self.assertFalse(ra.read_json(os.path.join(self.dir, "results.json"))["publish"]["evidence_allowed"])


class GateTest(Base):
    def gate(self, *extra, target="T-1", company="acme"):
        argv = [target, "--root", self.web] + (["--company", company] if company else []) + list(extra)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = va.main(argv)
        return code, out.getvalue()

    def report(self, status="passed"):
        self.run_cmd("prepare")
        run_dir = self.run_dir()
        with open(os.path.join(run_dir, "evidence", "CT-01.http"), "w", encoding="utf-8") as f:
            f.write("HTTP/1.1 201")
        with open(os.path.join(run_dir, "evidence", "CT-02.png"), "wb") as f:
            f.write(PNG)
        with open(os.path.join(run_dir, "results.json"), "w", encoding="utf-8") as f:
            json.dump({"scenarios": [
                {"id": "CT-01", "status": "passed", "obtained": "201", "evidence": ["evidence/CT-01.http"]},
                {"id": "CT-02", "status": status, "obtained": "row", "evidence": ["evidence/CT-02.png"]}]}, f)
        return self.run_cmd("report")

    def commit(self):
        with open(os.path.join(self.web, "change.txt"), "a", encoding="utf-8") as f:
            f.write("x")
        for argv in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fix"]):
            subprocess.run(["git", "-C", self.web] + argv, check=True, capture_output=True)

    def test_skip_when_the_stage_does_not_apply(self):
        code, out = self.gate(company=None)
        self.assertEqual((code, out.splitlines()[-1]), (0, "result=SKIP"))
        self.write_tasks("# Tasks\n\n## Phases\n")
        code, out = self.gate()
        self.assertEqual((code, out.splitlines()[-1]), (0, "result=SKIP"))
        self.assertIn("has no `## Acceptance Scenarios` section", out)
        self.write_tasks(TASKS.replace("| api |", "| manual - no API yet |").replace("| ui |", "| manual - no screen yet |"))
        code, out = self.gate()
        self.assertEqual(code, 0)
        self.assertIn("every scenario is manual", out)
        self.write_tasks(TASKS)
        self.tests["environments"][0]["protected"] = True
        self.save_tests()
        code, out = self.gate()
        self.assertEqual((code, out.splitlines()[-1]), (0, "result=SKIP"))
        self.assertIn("is protected", out)

    def test_interactive_authentication_skips_only_when_unattended(self):
        self.tests["projects"][0]["auth"] = {"mode": "manual"}
        self.save_tests()
        self.assertEqual(self.gate()[0], 1)
        code, out = self.gate("--unattended")
        self.assertEqual((code, out.splitlines()[-1]), (0, "result=SKIP"))

    def test_scenarios_without_a_run_block(self):
        code, out = self.gate()
        self.assertEqual((code, out.splitlines()[-1]), (1, "result=MISSING"))
        self.run_cmd("prepare")
        code, out = self.gate(target=self.plan_dir)          # the Plan/<ID_Task> directory, as push_feature passes it
        self.assertEqual((code, out.splitlines()[-1]), (1, "result=MISSING"))

    def test_pass_only_on_the_commit_that_is_going_out(self):
        self.assertEqual(self.report()[0], 0)
        code, out = self.gate()
        self.assertEqual((code, out.splitlines()[-1].split()[0]), (0, "result=PASS"))
        self.assertIn("2 passed", out)
        self.commit()
        code, out = self.gate()
        self.assertEqual((code, out.splitlines()[-1].split()[0]), (1, "result=STALE"))

    def test_the_state_feeds_the_delivery_package_and_the_pr_gate(self):
        import argparse
        import delivery_prepare
        import validate_resume
        args = argparse.Namespace(root=self.web, company="acme", project=None, base=None, group=None)
        self.assertEqual(va.state("T-1", self.web)["result"], "SKIP")           # no company: nothing to report
        self.assertEqual(self.report()[0], 0)
        state = va.state(self.plan_dir, self.web, "acme")
        self.assertEqual((state["result"], state["results"]["totals"]["passed"]), ("PASS", 2))
        lines, result = delivery_prepare.acceptance_section(args, self.plan_dir)
        text = "\n".join(lines)
        self.assertEqual(result, "PASS")
        self.assertIn("- Result: **passed** on", text)
        self.assertIn("2 passed · 0 failed", text)
        self.assertEqual(sum(1 for ln in lines if ln.startswith("  - passed · ")), 2)   # one line per scenario
        self.assertNotIn("CT-01", text)                                          # the sentence, never the ID
        self.assertNotIn(self.run_dir(), text)                                   # no path of the flow in the PR text
        pr = ["## Tests", "", "- **Automated:** 4 tests"]
        self.assertEqual(len(validate_resume.check_pr_acceptance(pr, state)[0]), 1)
        self.assertEqual(validate_resume.check_pr_acceptance(pr + ["- **Acceptance tests:** 2 scenarios, 2 passed"], state), ([], []))
        self.commit()
        lines, result = delivery_prepare.acceptance_section(args, self.plan_dir)
        self.assertEqual(result, "STALE")
        self.assertIn("the text cannot state that they did", "\n".join(lines))
        self.gate("--waive", "environment down; decided by the user on 2026-12-29")
        lines, result = delivery_prepare.acceptance_section(args, self.plan_dir)
        self.assertEqual(result, "WAIVED")
        self.assertIn("**not run** - waived by decision: environment down; decided by the user on 2026-12-29", "\n".join(lines))

    def test_a_failed_scenario_blocks_until_a_person_decides(self):
        self.assertEqual(self.report("failed")[0], 1)
        code, out = self.gate()
        self.assertEqual((code, out.splitlines()[-1].split()[0]), (1, "result=FAIL"))
        self.assertIn("CT-02 failed: row", out)
        self.assertEqual(self.gate("--waive", "short")[0], 2)
        code, out = self.gate("--waive", "environment down; decided by the user on 2026-12-29")
        self.assertEqual((code, out.splitlines()[-1].split()[0]), (0, "result=WAIVED"))
        self.assertEqual(self.gate()[0], 0)                  # the decision holds for this HEAD
        self.commit()
        self.assertEqual(self.gate()[0], 1)                  # ...and not for the next one

    def test_nothing_of_the_run_stays_up(self):
        self.report()
        run_dir = self.run_dir()
        ra.write_json(os.path.join(run_dir, "run.json"), dict(ra.load_run(run_dir), status="up"))
        code, out = self.gate()
        self.assertEqual((code, out.splitlines()[-1].split()[0]), (1, "result=STACK_UP"))

    def test_push_is_blocked_by_the_gate(self):
        import push_feature
        import validate_validation
        out = io.StringIO()
        with mock.patch.object(validate_validation, "main", return_value=0), redirect_stdout(out), redirect_stderr(out):
            code = push_feature.main([self.plan_dir, "--root", self.web, "--company", "acme", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("result=BLOCKED motivo=acceptance", out.getvalue())
        self.report()
        out = io.StringIO()
        with mock.patch.object(validate_validation, "main", return_value=0), redirect_stdout(out), redirect_stderr(out):
            code = push_feature.main([self.plan_dir, "--root", self.web, "--company", "acme", "--dry-run"])
        self.assertIn("acceptance tests PASS", out.getvalue())
        self.assertNotIn("motivo=acceptance", out.getvalue())

    def test_compact_profile_never_requires_the_section(self):
        import argparse
        import validate_tasks as vt
        args = argparse.Namespace(company="acme", root=self.web, require_scenarios=False)
        self.write_tasks("# Tasks\n\n**Status**: Draft\n")
        path = os.path.join(self.plan_dir, "tasks.md")
        self.assertEqual(vt.scenarios_mode(vt.read_tasks(path), args), "required")
        self.write_tasks("# Tasks\n\n**Status**: Draft\n**Profile**: quick\n")
        self.assertEqual(vt.scenarios_mode(vt.read_tasks(path), args), "optional")


class HelpersTest(unittest.TestCase):
    def test_mask(self):
        text = "token=abcd1234\nCookie: sid=1; other=2\n  \"x-api-key\": \"k\",\nbody abcd1234 end"
        clean = ra.mask(text, ["abcd1234"])
        self.assertNotIn("abcd1234", clean)
        self.assertIn("Cookie: ***", clean)
        self.assertIn('"x-api-key": ***', clean)
        self.assertEqual(ra.secret_values({"secrets": [{"env": "A"}, {"env": "B"}, {"env": "C"}]}, {"A": "abc", "B": "longer-secret"}),
                         ["longer-secret"])

    def test_env_file_is_only_a_path(self):
        unit = {"dir": os.path.join("x", "repo"), "env_file": ".env.test", "up": "compose --env-file {env_file} up", "vars": {"A": "file", "B": 1}}
        path = os.path.normpath(os.path.join("x", "repo", ".env.test"))
        self.assertEqual(ra.command_of(unit, "up"), f'compose --env-file "{path}" up')
        env = ra.unit_env(unit, {"A": "process"})
        self.assertEqual((env["A"], env["B"], env["JARVIS_TEST_ENV_FILE"]), ("process", "1", path))
        self.assertEqual(ra.command_of({"up": None}, "up"), "")

    def test_verdict(self):
        mk = lambda *statuses: [{"status": s} for s in statuses]  # noqa: E731
        self.assertEqual(ra.verdict_of(mk("passed", "manual")), "PASS")
        self.assertEqual(ra.verdict_of(mk("passed", "not-run")), "INCOMPLETE")
        self.assertEqual(ra.verdict_of(mk("not-run", "failed")), "FAIL")

    def test_wait_ready_gives_up_after_the_timeout(self):
        ticks = iter(range(0, 1000, 30))
        with mock.patch.object(ra, "probe", return_value=False):
            reason = ra.wait_ready({"ready": {"url": "http://x/health", "timeout_s": 60}}, None, sleep=lambda _s: None,
                                   clock=lambda: next(ticks))
        self.assertEqual(reason, "http://x/health did not answer 200 in 60s")


if __name__ == "__main__":
    unittest.main()
