#!/usr/bin/env python3
"""
Tests file of a company (`tests` in the configuration file): one JSON per company, in lists, with the environments,
the projects, the accounts, the data and the recipes of its acceptance tests.

Covers: the template of the configuration file, acceptance_config.py (path of the file, validation, inheritance,
dependencies in start order, secrets by variable name, what a profile needs on the machine), jarvis_company.py
(`resolve` line, `tests` command and its exit codes) and setups/setup.py (--enable / --disable / --remove tests).

Run: python3 scripts/tests/test_acceptance_config.py -v   (standard library only; nothing is started or called)
"""

import copy
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETUPS_DIR = os.path.join(os.path.dirname(SCRIPTS_DIR), "setups")
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, SETUPS_DIR)
import acceptance_config as ac  # noqa: E402
import config_template as ct  # noqa: E402
import jarvis_company as jc  # noqa: E402

EXAMPLE = os.path.join(SETUPS_DIR, "tests.example.json")


def example():
    return ac.load(EXAMPLE)


def errors_of(data):
    return ac.validate(data)[0]


class TemplateTest(unittest.TestCase):
    def test_block_starts_null_and_upgrade_keeps_values(self):
        self.assertEqual(ct.COMPANY["tests"], {"enabled": None, "file": None})
        cfg = {"companies": [{"id": "acme", "tests": {"file": "t.json"}}, {"id": "beta"}, {"id": "old", "tests": "t.json"}]}
        added, _ = ct.upgrade(cfg)
        self.assertIn("companies[beta].tests", added)
        self.assertIn("companies[acme].tests.enabled", added)
        self.assertEqual(cfg["companies"][0]["tests"], {"file": "t.json", "enabled": None})
        self.assertEqual(cfg["companies"][2]["tests"], "t.json")  # only the path: left as it is

    def test_null_is_the_same_as_absent(self):
        self.assertIsNone(ac.normalize_tests(None))
        self.assertIsNone(ac.normalize_tests(copy.deepcopy(ct.COMPANY["tests"])))
        self.assertIsNone(ac.normalize_tests({"enabled": True, "file": ""}))


class PropertyTest(unittest.TestCase):
    def test_path_relative_to_the_configuration_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = ac.normalize_tests({"file": "tests/acme.tests.json"}, tmp)
            self.assertEqual(t, {"enabled": True, "path": os.path.normpath(os.path.join(tmp, "tests", "acme.tests.json")), "exists": False})
            self.assertFalse(ac.normalize_tests({"enabled": False, "file": "x.json"}, tmp)["enabled"])
            self.assertEqual(ac.normalize_tests("x.json", tmp)["path"], os.path.normpath(os.path.join(tmp, "x.json")))
            self.assertIn("MISSING FILE", ac.tests_label(t))
        self.assertEqual(ac.tests_label(None), "-")

    def test_secret_variable_has_the_company_prefix(self):
        self.assertEqual(ac.secret_env_name("acme", "QA_PASSWORD"), "JARVIS_TEST_ACME_QA_PASSWORD")
        self.assertEqual(ac.secret_env_name("grupo-x.br", "key"), "JARVIS_TEST_GRUPO_X_BR_KEY")


class ValidationTest(unittest.TestCase):
    def test_example_and_model_are_valid(self):
        errors, warnings = ac.validate(example())
        self.assertEqual((errors, warnings), ([], []))
        errors, warnings = ac.validate(ac.template())
        self.assertEqual(errors, [])
        self.assertTrue(any("no project configured" in w for w in warnings))

    def test_version_lists_and_ids(self):
        data = example()
        data["version"] = 2
        data["accounts"] = {"admin": {}}
        data["projects"].append(copy.deepcopy(data["projects"][0]))
        data["data"].append({"value": 1})
        found = "\n".join(errors_of(data))
        self.assertIn("version: expected 1", found)
        self.assertIn("accounts: a list was expected", found)
        self.assertIn("projects[acme-backoffice-front]: duplicated id", found)
        self.assertIn("data[2]: `id` is missing", found)

    def test_broken_references(self):
        data = example()
        data["projects"][0]["environment"] = "hml"
        data["projects"][0]["auth"]["account"] = "ghost"
        data["projects"][1]["depends_on"] = ["acme-payments-api", "nowhere"]
        data["data"][1]["projects"] = ["nowhere"]
        data["recipes"][0]["project"] = "nowhere"
        found = "\n".join(errors_of(data))
        for text in ("unknown environment 'hml'", "unknown account 'ghost'", "does not depend on itself",
                     "depends_on: unknown project 'nowhere'", "data[approved_order_without_invoice].projects: unknown project",
                     "recipes[new_order].project: unknown project"):
            self.assertIn(text, found)

    def test_cycle_in_the_dependencies(self):
        data = example()
        data["projects"][1]["depends_on"] = ["acme-backoffice-front"]
        self.assertTrue(any(e.startswith("cycle in depends_on: ") for e in errors_of(data)), errors_of(data))

    def test_a_secret_in_the_file_is_an_error(self):
        data = example()
        data["accounts"][0]["password"] = "hunter2"
        data["environments"][0]["vars"]["DB_PASSWORD"] = "x"
        data["projects"][1]["auth"]["key_env"] = "not a name"
        found = "\n".join(errors_of(data))
        self.assertIn("accounts[admin].password: a secret is written in the file", found)
        self.assertIn("environments[local].vars.DB_PASSWORD: looks like a secret", found)
        self.assertIn("auth.key_env: expected the NAME of a variable", found)
        self.assertNotIn("hunter2", found)  # the value never goes to the message

    def test_a_local_target_says_how_to_start_and_stop(self):
        data = example()
        for field in ("up", "down", "ready"):
            del data["projects"][1][field]
        del data["projects"][0]["base_url"]
        found = "\n".join(errors_of(data))
        for text in ("projects[acme-payments-api].up: is missing", "projects[acme-payments-api].down: is missing",
                     "projects[acme-payments-api].ready.url: is missing", "projects[acme-backoffice-front].base_url: is missing"):
            self.assertIn(text, found)

    def test_suite_kinds_and_auth(self):
        data = example()
        data["projects"][0]["suite"] = "external"
        data["projects"][0]["kinds"] = ["ui", "load"]
        data["projects"][1]["auth"] = {"mode": "sso"}
        found = "\n".join(errors_of(data))
        self.assertIn("command: is missing (the suite `external`", found)
        self.assertIn("kinds: expected a list with api and / or ui", found)
        self.assertIn("auth.mode: expected one of", found)

    def test_default_env_file_is_a_warning_not_an_error(self):
        data = example()
        data["projects"][1]["env_file"] = "config/.env"
        data["environments"][0]["env_file"] = ".env"
        errors, warnings = ac.validate(data)
        self.assertEqual(errors, [])
        self.assertEqual(len([w for w in warnings if "points to the default `.env`" in w]), 2)

    def test_data_is_a_value_or_a_lookup_and_a_recipe_cleans_up(self):
        data = example()
        data["data"][0]["lookup"] = "GET /x"
        del data["recipes"][0]["cleanup"]
        errors, warnings = ac.validate(data)
        self.assertTrue(any("exactly one of `value`" in e for e in errors))
        self.assertTrue(any("recipes[new_order].cleanup: is missing" in w for w in warnings))


class ResolutionTest(unittest.TestCase):
    def test_inheritance_environment_and_dependencies(self):
        data = example()
        data["defaults"]["timeout_s"] = 600
        data["projects"][0]["publish"] = {"attach": "pdf"}
        p = ac.resolve_project(data, "acme-backoffice-front", company_id="acme", environ={})
        self.assertEqual((p["timeout_s"], p["suite"], p["kinds"]), (600, "generated", ["ui"]))
        self.assertEqual(p["publish"], {"jira_comment": True, "attach": "pdf"})  # merged field by field
        self.assertEqual((p["target"], p["environment"]["id"], p["environment"]["vars"]), ("local", "local", {"LOG_LEVEL": "warn"}))
        self.assertEqual(p["env_file"], ".env.test")  # from the environment: the project names none
        self.assertEqual([(d["id"], d["up"], d["env_file"]) for d in p["depends_on"]],
                         [("acme-payments-api", "make test-up", ".env.test")])
        self.assertFalse(p["interactive_auth"])

    def test_transitive_dependencies_start_first_and_once(self):
        data = example()
        base = {"environment": "local", "up": "u", "down": "d", "ready": {"url": "http://x"}, "api_url": "http://x", "kinds": ["api"]}
        data["projects"] += [dict(base, id="auth-api"), dict(base, id="gateway", depends_on=["auth-api", "acme-payments-api"])]
        data["projects"][1]["depends_on"] = ["auth-api"]
        data["projects"][0]["depends_on"] = ["gateway", "acme-payments-api"]
        self.assertEqual(errors_of(data), [])
        self.assertEqual(ac.dependency_order(data, "acme-backoffice-front"), ["auth-api", "acme-payments-api", "gateway"])

    def test_secrets_by_name_never_by_value(self):
        env = {"JARVIS_TEST_ACME_QA_USER": "bot", "JARVIS_TEST_ACME_QA_PASSWORD": "s3cret", "QA_OPER_USER": "ignored: no prefix"}
        p = ac.resolve_project(example(), "acme-backoffice-front", company_id="acme", environ=env)
        self.assertEqual([(s["name"], s["env"], s["set"]) for s in p["secrets"]],
                         [("QA_USER", "JARVIS_TEST_ACME_QA_USER", True), ("QA_PASSWORD", "JARVIS_TEST_ACME_QA_PASSWORD", True),
                          ("QA_OPER_USER", "JARVIS_TEST_ACME_QA_OPER_USER", False),
                          ("QA_OPER_PASSWORD", "JARVIS_TEST_ACME_QA_OPER_PASSWORD", False)])
        self.assertNotIn("s3cret", json.dumps(p))
        api = ac.resolve_project(example(), "acme-payments-api", company_id="acme", environ={})
        self.assertEqual([s["name"] for s in api["secrets"]], ["PAYMENTS_API_KEY", "QA_USER", "QA_PASSWORD"])  # operator: front only

    def test_data_and_recipes_of_the_project(self):
        front = ac.resolve_project(example(), "acme-backoffice-front", environ={})
        api = ac.resolve_project(example(), "acme-payments-api", environ={})
        self.assertEqual([d["id"] for d in front["data"]], ["default_distributor"])
        self.assertEqual([d["id"] for d in api["data"]], ["default_distributor", "approved_order_without_invoice"])
        self.assertEqual(([r["id"] for r in front["recipes"]], [r["id"] for r in api["recipes"]]), ([], ["new_order"]))
        self.assertEqual(len(api["rules"]), 2)

    def test_repository_found_by_name_path_or_id(self):
        data = example()
        data["projects"][1]["repo"] = "services/Acme-Payments-API"
        self.assertEqual(ac.find_project(data, "C:/dev/acme-payments-api/")["id"], "acme-payments-api")
        self.assertEqual(ac.find_project(data, "ACME-BACKOFFICE-FRONT")["id"], "acme-backoffice-front")
        self.assertIsNone(ac.find_project(data, "another-repo"))
        self.assertIsNone(ac.resolve_project(data, "another-repo", environ={}))

    def test_interactive_auth_is_flagged(self):
        data = example()
        data["projects"][0]["auth"] = {"mode": "manual"}
        self.assertTrue(ac.resolve_project(data, "acme-backoffice-front", environ={})["interactive_auth"])


class MachineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-acc-")
        self.front = os.path.join(self.tmp, "acme-backoffice-front")
        self.api = os.path.join(self.tmp, "acme-payments-api")
        os.makedirs(self.front)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def profile(self, environ=None):
        return ac.resolve_project(example(), "acme-backoffice-front", company_id="acme", environ=environ or {}, root=self.front)

    def test_everything_missing_is_listed_at_once(self):
        p = self.profile()
        self.assertEqual((os.path.normpath(p["dir"]), os.path.normpath(p["depends_on"][0]["dir"])), (self.front, self.api))
        found = "\n".join(ac.check_machine(p)[0])
        self.assertIn("projects[acme-backoffice-front].env_file: file not found", found)
        self.assertIn("projects[acme-payments-api]: repository not found on this machine", found)
        self.assertIn("secret QA_PASSWORD: the variable JARVIS_TEST_ACME_QA_PASSWORD is not set", found)

    def test_ready_machine(self):
        os.makedirs(self.api)
        for folder in (self.front, self.api):
            with open(os.path.join(folder, ".env.test"), "w", encoding="utf-8") as f:
                f.write("X=1\n")
        env = {ac.secret_env_name("acme", n): "v" for n in ("QA_USER", "QA_PASSWORD", "QA_OPER_USER", "QA_OPER_PASSWORD")}
        self.assertEqual(ac.check_machine(self.profile(env)), ([], []))

    def test_explicit_path_and_projects_root(self):
        data = example()
        data["projects"][1]["path"] = "services/payments"
        root = os.path.join(self.tmp, "repos")
        p = ac.resolve_project(data, "acme-backoffice-front", environ={}, projects_root=root, root=self.front)
        self.assertEqual(os.path.normpath(p["depends_on"][0]["dir"]), os.path.join(root, "services", "payments"))

    def test_unanswered_personal_data_counts_as_true(self):
        data = example()
        data["defaults"]["personal_data"]["env_has_real"] = None
        p = ac.resolve_project(data, "acme-payments-api", environ={}, root=self.front)
        self.assertTrue(any("env_has_real" in w for w in ac.check_machine(p)[1]))


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-acc-cli-")
        self.file = os.path.join(self.tmp, "tests", "acme.tests.json")
        os.makedirs(os.path.dirname(self.file))
        shutil.copy2(EXAMPLE, self.file)
        self.repos = os.path.join(self.tmp, "repos")
        self.front = os.path.join(self.repos, "acme-backoffice-front")
        os.makedirs(self.front)
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"companies": [
                {"id": "acme", "artifacts": {"projects_root": self.repos}, "tests": {"enabled": True, "file": "tests/acme.tests.json"}},
                {"id": "off", "tests": {"enabled": False, "file": "tests/acme.tests.json"}},
                {"id": "gone", "tests": {"file": "tests/missing.json"}}, {"id": "beta"}]}, f)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = jc.main(["--config", self.cfg, *argv])
        return rc, out.getvalue(), err.getvalue()

    def test_resolve_shows_the_line(self):
        rc, out, _ = self.run_cli("resolve", "acme")
        self.assertEqual(rc, 0)
        self.assertRegex(next(x for x in out.splitlines() if x.startswith("tests")), r"^tests\s+enabled \(.*acme\.tests\.json\)")
        self.assertRegex(next(x for x in self.run_cli("resolve", "beta")[1].splitlines() if x.startswith("tests")), r"^tests\s+- ")
        self.assertIn("MISSING FILE", next(x for x in self.run_cli("resolve", "gone")[1].splitlines() if x.startswith("tests")))

    def test_lists_the_projects(self):
        rc, out, _ = self.run_cli("tests", "acme")
        self.assertEqual(rc, 0)
        self.assertRegex(out, r"acme-backoffice-front\s+acme-backoffice-front\s+local\s+local\s+ui\s+generated\s+acme-payments-api")
        self.assertTrue(out.rstrip().endswith("result=OK"))

    def test_nothing_to_run_is_exit_1_and_missing_file_is_3(self):
        self.assertEqual(self.run_cli("tests", "beta")[0], 1)
        rc, out, _ = self.run_cli("tests", "off")
        self.assertEqual(rc, 1)
        self.assertIn("turned off", out)
        rc, _, err = self.run_cli("tests", "gone")
        self.assertEqual(rc, 3)
        self.assertIn("tests file not found", err)
        rc, out, _ = self.run_cli("tests", "acme", "--project", "another-repo")
        self.assertEqual(rc, 1)
        self.assertIn("has no entry in `projects`", out)
        self.assertTrue(out.rstrip().endswith("result=SKIP"))

    def test_profile_of_a_project_never_prints_a_secret(self):
        with mock.patch.dict(os.environ, {"JARVIS_TEST_ACME_QA_PASSWORD": "s3cret"}):
            rc, out, _ = self.run_cli("tests", "acme", "--project", "acme-backoffice-front", "--root", self.front)
        self.assertEqual(rc, 0)
        self.assertIn("QA_PASSWORD <- JARVIS_TEST_ACME_QA_PASSWORD (set)", out)
        self.assertIn("QA_USER <- JARVIS_TEST_ACME_QA_USER (MISSING)", out)
        self.assertNotIn("s3cret", out)
        self.assertRegex(out, r"starts first\s+acme-payments-api")

    def test_check_uses_the_repository_of_the_root_and_fails_on_a_gap(self):
        rc, out, _ = self.run_cli("tests", "acme", "--check", "--root", self.front, "--json")
        data = json.loads(out)
        self.assertEqual(rc, 4)
        self.assertEqual(data["profile"]["id"], "acme-backoffice-front")
        self.assertTrue(any("repository not found" in e for e in data["errors"]))

    def test_invalid_file_is_exit_4(self):
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "projects": [{"id": "a"}]}, f)
        rc, out, _ = self.run_cli("tests", "acme")
        self.assertEqual(rc, 4)
        self.assertIn("ERROR     projects[a].environment: is missing", out)
        self.assertTrue(out.rstrip().endswith("result=INVALID"))
        with open(self.file, "w", encoding="utf-8") as f:
            f.write("{ not json")
        self.assertEqual(self.run_cli("tests", "acme")[0], 4)


class SetupTest(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("jarvis_setup_acceptance", os.path.join(SETUPS_DIR, "setup.py"))
        self.setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.setup)
        self.tmp = tempfile.mkdtemp(prefix="jarvis-acc-setup-")
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"companies": [{"id": "acme", "name": "Acme"}, {"id": "beta"}]}, f)
        self.patch = mock.patch.object(self.setup, "persist_env", lambda *a, **k: None)  # never the real registry
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_setup(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                rc = self.setup.main(["--config", self.cfg, "--non-interactive", *argv])
        except SystemExit as e:
            rc = e.code
        return rc, out.getvalue() + err.getvalue()

    def company(self, cid):
        with open(self.cfg, encoding="utf-8") as f:
            return next(c for c in json.load(f)["companies"] if c["id"] == cid)

    def test_enable_creates_the_model_and_points_to_it(self):
        rc, out = self.run_setup("--enable", "tests", "--company", "acme")
        self.assertEqual(rc, 0, out)
        path = os.path.join(self.tmp, "tests", "acme.tests.json")
        self.assertEqual(ac.load(path), ac.template())
        self.assertEqual(self.company("acme")["tests"], {"enabled": True, "file": os.path.join("tests", "acme.tests.json")})
        self.assertEqual(self.company("beta")["tests"], {"enabled": None, "file": None})  # only the target company
        self.assertNotIn("[1/5]", out)  # tests-only operation

    def test_enable_never_overwrites_an_existing_file(self):
        target = os.path.join(self.tmp, "shared", "acme.json")
        os.makedirs(os.path.dirname(target))
        shutil.copy2(EXAMPLE, target)
        rc, out = self.run_setup("--enable", "tests", "--company", "acme", "--tests-file", target)
        self.assertEqual(rc, 0, out)
        self.assertEqual(ac.load(target), example())
        self.assertEqual(self.company("acme")["tests"]["file"], target)

    def test_disable_keeps_the_path_and_remove_drops_the_block(self):
        self.run_setup("--enable", "tests", "--company", "acme")
        rc, out = self.run_setup("--disable", "tests", "--company", "acme")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.company("acme")["tests"], {"enabled": False, "file": os.path.join("tests", "acme.tests.json")})
        rc, out = self.run_setup("--remove", "tests", "--company", "acme")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.company("acme")["tests"], {"enabled": None, "file": None})
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "tests", "acme.tests.json")))  # the file itself stays

    def test_requires_a_company(self):
        rc, out = self.run_setup("--enable", "tests")
        self.assertEqual(rc, 2)
        self.assertIn("per company", out)


if __name__ == "__main__":
    unittest.main()
