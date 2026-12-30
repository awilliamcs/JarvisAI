#!/usr/bin/env python3
"""
Acceptance scenarios in the tasks.md (`## Acceptance Scenarios`): what the acceptance tests stage runs after the
Validation, mapped to the requirement each scenario proves and to the task that delivers it.

Covers validate_tasks.py: the section is checked whenever it is present; when it is missing, the result depends on
whether the stage applies to the repository (the company's tests file has an entry for it) and on the status of the
tasks - error while a Draft, warning once approved, nothing without the stage - and --require-scenarios.

Run: python3 scripts/tests/test_acceptance_scenarios.py -v   (standard library only)
"""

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
ROOT_DIR = os.path.dirname(SCRIPTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)
import validate_tasks as vt  # noqa: E402

TASKS = """# Export Tasks

## Execution Protocol (MANDATORY -- do not skip)

Use the jarvis-dev skill.

---

**Spec**: inline - export the orders as CSV
**Plan**: N/A - Plan skipped with the user's confirmation: small scope
**Status**: Draft
**Approved by**: user
**Date**: 2026-12-29
**Advance mode**: confirmed
**Language**: en
**Cycle**: tdd
**Decisions**: none - one export endpoint, no implementation decision

## Test Coverage Matrix

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Service | unit | all branches | src/**/*.spec.ts | yarn test |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Check | end of phase | yarn tsc |
| Quick | unit | yarn vitest related --run {changed:ts} |
| Full | e2e | yarn test:all |
| Build | verifier | yarn build && yarn test:all |
| Sensor | mutation | yarn vitest run {tests} |

## Pre-PR Coverage

| Step | Covered by |
| ---- | ---------- |
| Lint | n/a - the project has no linter configured |
| Typecheck | `yarn build` |
| Build | `yarn build` |
| Tests | `yarn test:all` |

{scenarios}## Execution Plan

### Phase 1: Foundation

```
T1 → T2
```

## Task Breakdown

### T1: Create the export service

**What**: service
**Where**: `src/export.ts`
**Depends on**: None
**Requirement**: inline

**Done when**:

- [ ] done

**Tests**: unit
**Gate**: quick

### T2: Expose the export route

**What**: route
**Where**: `src/routes/export.ts`
**Depends on**: T1
**Requirement**: inline

**Done when**:

- [ ] done

**Tests**: unit
**Gate**: quick
"""

SCENARIOS = """## Acceptance Scenarios

| ID | Scenario | Requirement | Task | Kind | Expected result |
| -- | -------- | ----------- | ---- | ---- | --------------- |
| CT-01 | Exporting the orders of a period returns the CSV | inline | T1, T2 | api | 200, `text/csv`, one line per order |
| CT-02 | The export button downloads the file | inline | T2 | ui | The file `orders.csv` is downloaded |
| CT-03 | The file opens in the accounting system | inline | T2 | manual - the accounting system has no test environment | The import shows no error |

"""


def tasks(scenarios=SCENARIOS, **replace):
    text = TASKS.replace("{scenarios}", scenarios)
    for old, new in replace.items():
        text = text.replace(old, new)
    return text


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-scen-")
        self.path = os.path.join(self.tmp, "NN-1", "tasks.md")
        os.makedirs(os.path.dirname(self.path))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, text, mode="optional", spec_ids=None):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)
        with mock.patch.object(vt, "load_spec_ids", lambda _dir: spec_ids):
            return vt.check(self.path, scenarios=mode)

    def scenario_errors(self, text, **kw):
        return [e for e in self.check(text, **kw)[0] if "CT-" in e or "Acceptance Scenarios" in e or "(no ID)" in e]


class SectionTest(Base):
    def test_valid_section_passes_in_every_mode(self):
        for mode in ("optional", "expected", "required"):
            errors, warnings = self.check(tasks(), mode)
            self.assertEqual(errors, [], mode)
            self.assertFalse([w for w in warnings if "Acceptance" in w], mode)

    def test_missing_section_depends_on_the_mode(self):
        without = tasks("")
        errors, warnings = self.check(without, "optional")
        self.assertEqual((errors, [w for w in warnings if "Acceptance" in w]), ([], []))
        errors, warnings = self.check(without, "expected")
        self.assertEqual(errors, [])
        self.assertTrue(any("## Acceptance Scenarios missing" in w and "older than the stage" in w for w in warnings), warnings)
        errors, _ = self.check(without, "required")
        self.assertTrue(any("required section missing: ## Acceptance Scenarios" in e for e in errors), errors)

    def test_not_applicable_with_a_reason(self):
        na = "## Acceptance Scenarios\n\nN/A - internal refactoring: no behavior changes for whoever calls the service\n\n"
        self.assertEqual(self.check(tasks(na), "required")[0], [])
        bare = "## Acceptance Scenarios\n\nN/A\n\n"
        self.assertTrue(any("without any real row" in e for e in self.check(tasks(bare), "required")[0]))

    def test_placeholders_are_not_rows(self):
        placeholder = SCENARIOS.split("| CT-01")[0] + "| [CT-01] | [behavior] | [ID] | [T-N] | [api/ui/manual] | [result] |\n\n"
        self.assertTrue(any("without any real row" in e for e in self.scenario_errors(tasks(placeholder))))

    def test_missing_column(self):
        broken = SCENARIOS.replace("| Kind ", "").replace("| ---- | ---------------", "| ---------------")
        errors = self.scenario_errors(tasks(broken))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("column(s) missing in the table: kind", errors[0])

    def test_parse_gives_the_rows_to_the_stage(self):
        sc = vt.parse_scenarios(tasks().splitlines())
        self.assertEqual([r["id"] for r in sc["rows"]], ["CT-01", "CT-02", "CT-03"])
        self.assertEqual((sc["rows"][0]["task"], sc["rows"][1]["kind"]), ("T1, T2", "ui"))
        self.assertIsNone(vt.parse_scenarios(tasks("").splitlines()))


class RowTest(Base):
    def test_id_format_and_repetition(self):
        errors = self.scenario_errors(tasks(SCENARIOS.replace("| CT-02 |", "| CT-01 |").replace("| CT-03 |", "| Case 3 |")))
        self.assertTrue(any("CT-01 repeated" in e for e in errors), errors)
        self.assertTrue(any("ID 'Case 3' invalid (expected CT-NN" in e for e in errors), errors)

    def test_kind(self):
        errors = self.scenario_errors(tasks(SCENARIOS.replace("| api |", "| load |").replace(
            "| manual - the accounting system has no test environment |", "| manual |")))
        self.assertTrue(any("CT-01: `Kind` = 'load' invalid" in e for e in errors), errors)
        self.assertTrue(any("CT-03: `Kind: manual` without the reason" in e for e in errors), errors)

    def test_task_and_expected_result(self):
        errors = self.scenario_errors(tasks(SCENARIOS.replace("| inline | T1, T2 |", "| inline | T1, T9 |").replace(
            "| inline | T2 | ui | The file `orders.csv` is downloaded |", "| inline | - | ui |  |")))
        self.assertTrue(any("CT-01: `Task` cites T9, which is not in the Task Breakdown" in e for e in errors), errors)
        self.assertTrue(any("CT-02: `Task` empty" in e for e in errors), errors)
        self.assertTrue(any("CT-02: `Expected result` empty" in e for e in errors), errors)

    def test_requirement_against_the_spec(self):
        with_spec = tasks(SCENARIOS.replace("| inline | T1, T2 |", "| EXP-01 | T1, T2 |").replace("| inline | T2 | ui", "| EXP-09 | T2 | ui")
                          .replace("| inline | T2 | manual", "|  | T2 | manual"),
                          **{"**Spec**: inline - export the orders as CSV": "**Spec**: `spec.md`", "**Requirement**: inline": "**Requirement**: EXP-01, EXP-02"})
        errors, warnings = self.check(with_spec, spec_ids={"EXP-01", "EXP-02"})
        self.assertTrue(any("CT-02: `Requirement` cites ID(s) that do not exist in the spec: EXP-09" in e for e in errors), errors)
        self.assertTrue(any("CT-03: `Requirement` empty" in e for e in errors), errors)
        self.assertTrue(any("requirement(s) without a scenario: EXP-02" in w for w in warnings), warnings)

    def test_not_covered_silences_the_warning(self):
        text = tasks(SCENARIOS.replace("| inline |", "| EXP-01 |") + "**Not covered**: EXP-02 - an internal log, nothing to observe\n\n",
                     **{"**Spec**: inline - export the orders as CSV": "**Spec**: `spec.md`", "**Requirement**: inline": "**Requirement**: EXP-01, EXP-02"})
        errors, warnings = self.check(text, spec_ids={"EXP-01", "EXP-02"})
        self.assertEqual(errors, [])
        self.assertFalse([w for w in warnings if "without a scenario" in w], warnings)


class ModeTest(Base):
    """The stage applies when the company's tests file has an entry for the repository of --root."""

    def setUp(self):
        super().setUp()
        self.repo = os.path.join(self.tmp, "acme-payments-api")
        os.makedirs(self.repo)
        shutil.copy2(os.path.join(ROOT_DIR, "setups", "tests.example.json"), os.path.join(self.tmp, "acme.tests.json"))
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"companies": [{"id": "acme", "tests": {"file": "acme.tests.json"}},
                                     {"id": "off", "tests": {"enabled": False, "file": "acme.tests.json"}}, {"id": "beta"}]}, f)

    def args(self, company="acme", root=None, require=False):
        import argparse
        return argparse.Namespace(company=company, config=self.cfg, root=root or self.repo, require_scenarios=require)

    def test_applies_only_with_an_entry_for_the_repository(self):
        self.assertTrue(vt.acceptance_applies(self.args()))
        other = os.path.join(self.tmp, "another-repo")
        os.makedirs(other)
        self.assertFalse(vt.acceptance_applies(self.args(root=other)))
        for company in ("off", "beta", None, "ghost"):
            self.assertFalse(vt.acceptance_applies(self.args(company=company)), company)

    def test_draft_requires_and_approved_only_warns(self):
        draft, approved = tasks().splitlines(), tasks(**{"**Status**: Draft": "**Status**: In Progress"}).splitlines()
        self.assertEqual(vt.scenarios_mode(draft, self.args()), "required")
        self.assertEqual(vt.scenarios_mode(approved, self.args()), "expected")
        self.assertEqual(vt.scenarios_mode(draft, self.args(company="beta")), "optional")
        self.assertEqual(vt.scenarios_mode(approved, self.args(company="beta", require=True)), "required")

    def run_cli(self, text, *argv):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = vt.main([self.path, "--no-jev", "--config", self.cfg, "--root", self.repo, *argv])
        return rc, out.getvalue()

    def test_command_line(self):
        rc, out = self.run_cli(tasks(""), "--company", "acme")
        self.assertEqual(rc, 1)
        self.assertIn("ERROR required section missing: ## Acceptance Scenarios", out)
        self.assertEqual(self.run_cli(tasks(), "--company", "acme")[0], 0)
        self.assertEqual(self.run_cli(tasks(""), "--company", "beta")[0], 0)  # no stage: older tasks.md keep passing
        self.assertEqual(self.run_cli(tasks(""))[0], 0)
        self.assertEqual(self.run_cli(tasks(""), "--require-scenarios")[0], 1)
        rc, out = self.run_cli(tasks("", **{"**Status**: Draft": "**Status**: Approved"}), "--company", "acme")
        self.assertEqual(rc, 0)
        self.assertIn("WARN  ## Acceptance Scenarios missing", out)


class TemplateTest(unittest.TestCase):
    def test_both_templates_and_the_reference_carry_the_section(self):
        ref = os.path.join(ROOT_DIR, "skills", "jarvis-dev", "references")
        for name in ("tasks-template.md", "tasks-template.pt-BR.md"):
            with open(os.path.join(ref, name), encoding="utf-8") as f:
                text = f.read()
            block = text.split("````markdown", 1)[1].split("````", 1)[0]
            sc = vt.parse_scenarios(block.splitlines())
            self.assertIsNotNone(sc, name)
            self.assertEqual(sc["columns"], [], name)
            self.assertLess(block.index("## Gate Check Commands"), block.index("## Acceptance Scenarios"), name)
            self.assertLess(block.index("## Acceptance Scenarios"), block.index("## Execution Plan"), name)
        with open(os.path.join(ref, "tasks.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("### 4.5. Map the acceptance scenarios", text)
        self.assertIn("jarvis_company.py tests <id> --project <repo>", text)


if __name__ == "__main__":
    unittest.main()
