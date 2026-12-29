#!/usr/bin/env python3
"""Tests of the two structural languages (English and Portuguese) for the Verifier report (validation.md),
state.md and the rendered lessons.md.

Run: python3 -B -m unittest tests.test_lang_verifier   (from scripts/)
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import artifact_labels as al  # noqa: E402
import git_tree  # noqa: E402
import lang_util  # noqa: E402
import lessons  # noqa: E402
import test_validators as tv  # noqa: E402
import validate_state  # noqa: E402

VALIDATION_EN = """# Feature Validation

**Date**: 2026-09-27
**Spec**: spec.md
**Diff range**: abc123..def456
**Verifier**: independent subagent (author ≠ verifier)
**Verification**: full
**Verdict**: PASS

## Task completion

| Task | Status | Notes |
| ---- | ------ | ----- |
| T1 | ✅ Completed | - |

## Spec-anchored acceptance criteria

| Criterion (WHEN X THEN Y) | Outcome defined in the spec | `file:line` + assertion | Result |
| ------------------------- | --------------------------- | ----------------------- | ------ |
| WHEN X THEN Y | 201 | tests/test_a.py:12 - assert r.status == 201 | PASS |

**Status**: ✅ All acceptance criteria covered

## Discrimination Sensor

| Mutation | File:line | Description | Killed? |
| -------- | --------- | ----------- | ------- |
| 1 | src/a.py:42 | inverted condition | ✅ Killed |

**Sensor depth**: lightweight
**Result**: 1/1 killed - PASS ✅

## Code quality

| Principle | Status |
| --------- | ------ |
| Minimal code | ✅ |
| No scope creep | ✅ |

## Edge cases

- [x] Edge case 1: Handled correctly

## Gate Check

- **Gate command**: yarn build && yarn test:all
- **Result**: 10 passed, 0 failed, 0 skipped
- **Test count before the feature**: 8
- **Test count after the feature**: 10

## Summary

**Overall**: ✅ Ready

Everything verified.
"""

# The same report with part of the names in Portuguese (a document being migrated, or written by hand).
VALIDATION_MIXED = (
    VALIDATION_EN
    .replace("**Verdict**: PASS", "**Veredito**: PASS")
    .replace("**Date**:", "**Data**:")
    .replace("## Spec-anchored acceptance criteria", "## Critérios de aceite ancorados na spec")
    .replace("| Mutation | File:line | Description | Killed? |", "| Mutação | File:line | Descrição | Morto? |")
    .replace("✅ Killed", "✅ Morto")
    .replace("## Summary", "## Resumo")
)

SIGNAL_ROW = "| WHEN X THEN Y | 201 | tests/test_a.py:12 - assert r.status == 201 | PASS |"

HANDOFF_PT = """## Handoff

- **Feature**: [ID_Task / path in <artefatos>/Plan/]
- **Empresa**: [company id | nenhuma]
- **Etapa**: [Execute] - [concluída, aguardando confirmação para avançar | em andamento]
- **Phase / Task**: [e.g. Phase 2 / T4]
- **Completed**: [comma-separated task IDs or "none"]
- **In-progress** (file:line): [e.g. `src/a.ts:88`]
- **Next step**: [one sentence]
- **Blockers**: [none | description]
- **Uncommitted files**: [list or "none"]
- **Branch**: [git branch name]
- **Worktree**: [folder of the feature]
- **Modo de avanço**: [confirmado | automático ("<literal excerpt of the prompt>")]
- **Idioma**: [pt-BR | language requested by the user]
"""


def feature(tmp, validation, tasks="### T1: x\n\n- [x] ok\n"):
    """Feature directory outside git, inside <tmp>/art/Plan/ (the parent of Plan/ is where lessons.json lives)."""
    fdir = os.path.join(tmp, "art", "Plan", "NN-1")
    tv.write(os.path.join(fdir, "tasks.md"), tasks)
    tv.write(os.path.join(fdir, "validation.md"), validation)
    return fdir


def run_state(validation):
    with tempfile.TemporaryDirectory() as tmp:
        return tv.run_capture(validate_state.main, [feature(tmp, validation), "--root", tmp])


class TestPairs(unittest.TestCase):
    def test_pairs_files_are_consistent(self):
        self.assertEqual(al.problems(), [])

    def test_kinds_exist(self):
        self.assertIn("validation", al.kinds())
        self.assertIn("state", al.kinds())
        self.assertEqual(al.kind_of("Plan/NN-1/validation_v3.md"), "validation")
        self.assertEqual(al.kind_of("art/state.md"), "state")

    def test_fixed_values(self):
        self.assertEqual(al.value("✅ Killed", "validation"), "✅ Morto")
        self.assertEqual(al.value("❌ Survived → fix task created", "validation"), "❌ Sobreviveu → fix task created")
        self.assertEqual(al.value("⚠️ Spec precision gap", "validation"), "⚠️ Lacuna de precisão da spec")
        self.assertEqual(al.value("✅ Completed", "validation"), "✅ Concluída")
        self.assertEqual(al.name("Intervalo do diff", "validation", "en"), "Diff range")
        self.assertEqual(al.name("Intervalo do diff", "validation", "pt-BR"), "Intervalo do diff")
        # The values of common.json that the report does not use are not converted (a path such as low/x.py stays).
        self.assertEqual(al.value("Low", "validation"), "Low")
        self.assertEqual(al.value("automatic", "state"), "automático")


class TestTemplates(unittest.TestCase):
    def blocks(self, name):
        return lang_util.template_blocks(lang_util.reference(name))

    def test_validation_template_has_the_same_structure_in_both_languages(self):
        en, pt = self.blocks("validate-template.md"), self.blocks("validate-template.pt-BR.md")
        self.assertEqual(len(en), 1)
        self.assertEqual(len(pt), 1)
        self.assertEqual(lang_util.structure_diff(en[0], pt[0], "validation"), [])

    def test_english_template_has_no_portuguese_left(self):
        en = self.blocks("validate-template.md")[0]
        self.assertEqual(lang_util.portuguese_residue(en), [])
        self.assertIn("**Verdict**: [PASS | FAIL]", en)
        self.assertIn("**Date**: [YYYY-MM-DD]", en)
        self.assertNotIn("AAAA", en)

    def test_portuguese_template_keeps_the_portuguese_names(self):
        pt = self.blocks("validate-template.pt-BR.md")[0]
        for name in ("**Veredito**: [PASS | FAIL]", "**Intervalo do diff**", "## Conclusão das tarefas", "✅ Morto", "❌ Sobreviveu"):
            self.assertIn(name, pt)

    def test_state_template_in_memory_md_is_english_and_maps_to_the_portuguese_one(self):
        blocks = self.blocks("memory.md")
        handoff = next(b for b in blocks if b.startswith("## Handoff"))
        for name in ("**Company**", "**Stage**", "**Advance mode**", "**Language**"):
            self.assertIn(name, handoff)
        self.assertEqual(lang_util.portuguese_residue(handoff), [])
        self.assertEqual(lang_util.structure_diff(handoff, HANDOFF_PT, "state"), [])
        canon = al.canon(handoff, "state")
        self.assertIn("concluída, aguardando confirmação para avançar | em andamento", canon)
        filled = al.canon('- **Company**: none\n- **Advance mode**: automatic ("go ahead")\n- **Language**: en\n', "state")
        self.assertEqual(filled, '- **Empresa**: nenhuma\n- **Modo de avanço**: automático ("go ahead")\n- **Idioma**: en\n')

    def test_state_decisions_block_is_the_same_in_both_languages(self):
        decisions = next(b for b in self.blocks("memory.md") if "### AD-001" in b)
        self.assertEqual(lang_util.structure_diff(decisions, decisions, "state"), [])
        self.assertEqual(al.canon(decisions, "state"), decisions)  # Scope/Date stay: English in both


class TestValidateStateEnglish(unittest.TestCase):
    def test_english_report_passes(self):
        rc, out = run_state(VALIDATION_EN)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ERROR", out)
        self.assertNotIn("lesson", out)  # a clean PASS has no signal

    def test_mixed_report_passes(self):
        rc, out = run_state(VALIDATION_MIXED)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ERROR", out)

    def test_portuguese_report_still_passes(self):
        rc, out = run_state(tv.VALIDATION_OK)
        self.assertEqual(rc, 0, out)

    def test_missing_verdict_fails(self):
        rc, out = run_state(VALIDATION_EN.replace("**Verdict**: PASS\n", ""))
        self.assertEqual(rc, 1)
        self.assertIn("without the canonical line '**Verdict / Veredito**: PASS|FAIL'", out)

    def test_placeholder_and_fail_verdict_fail(self):
        rc, out = run_state(VALIDATION_EN.replace("**Verdict**: PASS", "**Verdict**: [PASS | FAIL]"))
        self.assertEqual(rc, 1)
        self.assertIn("is still a placeholder", out)
        rc, out = run_state(VALIDATION_EN.replace("**Verdict**: PASS", "**Verdict**: FAIL"))
        self.assertEqual(rc, 1)
        self.assertIn("is FAIL", out)

    def test_missing_or_placeholder_diff_range_fails(self):
        for bad in (VALIDATION_EN.replace("**Diff range**: abc123..def456\n", ""),
                    VALIDATION_EN.replace("**Diff range**: abc123..def456", "**Diff range**: [a..b]")):
            rc, out = run_state(bad)
            self.assertEqual(rc, 1)
            self.assertIn("'**Diff range / Intervalo do diff**' missing or placeholder", out)

    def test_surviving_mutant_fails(self):
        rc, out = run_state(VALIDATION_EN.replace("| ✅ Killed |", "| ❌ Survived → fix task created |"))
        self.assertEqual(rc, 1)
        self.assertIn("surviving mutant(s)", out)

    def test_sensor_without_mutation_or_section_fails(self):
        rc, out = run_state(VALIDATION_EN.replace("| 1 | src/a.py:42 | inverted condition | ✅ Killed |\n", "")
                            .replace("Killed? |", "Result |").replace("1/1 killed", "0/0"))
        self.assertEqual(rc, 1)
        self.assertIn("with no mutation recorded", out)
        rc, out = run_state(VALIDATION_EN.replace("## Discrimination Sensor", "## Mutations"))
        self.assertEqual(rc, 1)
        self.assertIn("section 'Discrimination Sensor' missing", out)

    def test_gate_with_failures_fails(self):
        rc, out = run_state(VALIDATION_EN.replace("10 passed, 0 failed", "8 passed, 2 failed"))
        self.assertEqual(rc, 1)
        self.assertIn("Gate Check reports 2 failing test(s)", out)

    def test_gap_with_pass_fails(self):
        rc, out = run_state(VALIDATION_EN.replace(SIGNAL_ROW, "| WHEN X THEN Y | 201 | - | ❌ GAP |"))
        self.assertEqual(rc, 1)
        self.assertIn("❌/GAP", out)

    def test_no_evidence_fails(self):
        bad = VALIDATION_EN.replace("tests/test_a.py:12 - assert r.status == 201", "-").replace("src/a.py:42", "(draft)")
        rc, out = run_state(bad)
        self.assertEqual(rc, 1)
        self.assertIn("cites no real file:line evidence", out)

    def test_evidence_paths_are_not_rewritten(self):
        # A directory named like a fixed value (low/, no/, killed/) must reach the checks untouched.
        text = al.canon("| WHEN X THEN Y | 1 | `low/test_a.py:12` - `assert x` | PASS |\n| a | b | no/x.py:3 - assert y | PASS |\n",
                        "validation", values=False)
        self.assertEqual(validate_state._evidence_paths(text), ["low/test_a.py", "no/x.py"])

    def test_signal_without_lesson_warns(self):
        hint = "validation.md has a signal but no lesson recorded for NN-1"
        for signal_row in ("| WHEN C THEN D | not precisely defined in the spec | - | Spec precision gap |",
                           "| WHEN C THEN D | not precisely defined in the spec | - | ⚠️ Spec precision gap |"):
            sig = VALIDATION_EN.replace(SIGNAL_ROW, SIGNAL_ROW + "\n" + signal_row)
            with tempfile.TemporaryDirectory() as tmp:
                fdir = feature(tmp, sig)
                rc, out = tv.run_capture(validate_state.main, [fdir, "--root", tmp])
                self.assertEqual(rc, 0, out)
                self.assertIn(hint, out)
                tv.write(os.path.join(tmp, "art", "lessons.json"), json.dumps({"lessons": [{"id": "L-001", "features": ["NN-1"]}]}))
                _, out = tv.run_capture(validate_state.main, [fdir, "--root", tmp])
                self.assertNotIn("no lesson recorded", out)

    def test_unchecked_task_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = feature(tmp, VALIDATION_EN, tasks="### T1: x\n\n- [ ] pending\n")
            rc, out = tv.run_capture(validate_state.main, [fdir, "--root", tmp])
        self.assertEqual(rc, 1)
        self.assertIn("unchecked '- [ ]' box(es)", out)


class TestValidateStateEnglishGit(tv.GitEnv):
    """English report against a real repository: evidence content, diff range ending at HEAD, task <-> commit."""

    def git_feature(self, validation=VALIDATION_EN, tasks="**Cycle**: tdd\n\n### T1: x\n\n**Tests**: unit\n**Hash**: {T1}\n\n- [x] ok\n",
                    red=True):
        repo = tv.git_repo(self.tmp.name)
        init = tv.git(repo, "rev-parse", "HEAD")
        tv.write(os.path.join(repo, "tests", "test_a.py"), tv.TEST_FILE_OK)
        tv.write(os.path.join(repo, "src", "a.py"), "\n".join(f"x{i} = {i}" for i in range(1, 50)) + "\n")
        sha = tv.commit_all(repo, "feat(a): part 1\n\nRefs: NN-1")
        fdir = os.path.join(self.tmp.name, "art", "Plan", "NN-1")
        tv.write(os.path.join(fdir, "tasks.md"), tasks.replace("{T1}", sha[:7]))
        tv.write(os.path.join(fdir, "validation.md"), validation.replace("abc123..def456", f"{init}..HEAD"))
        seen = tv.gate_rec(level="red", exit=1, tests_total=2, task="T1", result="PASS", red="tests") if red else ""
        self.tree = git_tree.head_tree(repo)  # the Build ran on the code of HEAD
        tv.write(os.path.join(fdir, "gate-log.jsonl"), seen + tv.gate_rec(level="build", exit=0, tests_total=10, content=self.tree))
        return repo, fdir

    def test_english_report_passes_with_git(self):
        repo, fdir = self.git_feature()
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ERROR", out)
        self.assertNotIn("WARN", out)

    def test_task_with_tests_and_no_red_run_fails(self):
        repo, fdir = self.git_feature(red=False)
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 1, out)
        self.assertIn("1 task(s) with tests and no red run in gate-log.jsonl (T1)", out)
        log = os.path.join(fdir, "gate-log.jsonl")
        # a red whose tests did not fail does not count; the reason given to the task's gate does
        tv.write(log, tv.gate_rec(level="red", exit=0, task="T1", result="FAIL") + tv.gate_rec(level="build", exit=0, content=self.tree))
        self.assertEqual(tv.run_capture(validate_state.main, [fdir, "--root", repo])[0], 1)
        tv.write(log, tv.gate_rec(level="quick", exit=0, task="T1", no_red="refactoring") + tv.gate_rec(level="build", exit=0, content=self.tree))
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 0, out)
        # the red is not a gate: last in the log, it neither closes nor fails the feature
        tv.write(log, tv.gate_rec(level="build", exit=0, content=self.tree) + tv.gate_rec(level="red", exit=1, task="T1", result="PASS"))
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual((rc, "WARN" in out), (0, False), out)

    def test_tasks_older_than_the_cycle_only_warn_and_tests_none_needs_no_red(self):
        repo, fdir = self.git_feature(tasks="### T1: x\n\n**Tests**: unit\n**Hash**: {T1}\n\n- [x] ok\n", red=False)
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 0, out)
        self.assertIn("tasks.md without '**Cycle**: tdd'", out)
        with open(os.path.join(fdir, "tasks.md"), encoding="utf-8") as f:
            md = f.read()
        tv.write(os.path.join(fdir, "tasks.md"), "**Ciclo**: tdd\n\n" + md.replace("**Tests**: unit", "**Tests**: none"))
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual((rc, "WARN" in out), (0, False), out)

    def test_task_without_hash_fails(self):
        repo, fdir = self.git_feature(tasks="### T1: x\n\n**Hash**: {T1}\n\n- [x] ok\n\n### T2: y\n\n- [x] ok\n")
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn("task T2 without the commit '**Hash**'", out)

    def test_range_not_ending_at_head_fails(self):
        repo, fdir = self.git_feature()
        tv.commit_all(repo, "chore: later\n")
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 0, out)  # HEAD is still HEAD: the range follows it
        head = tv.git(repo, "rev-parse", "HEAD~1")
        path = os.path.join(fdir, "validation.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        tv.write(path, text.replace("..HEAD", ".." + head))
        rc, out = tv.run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn("but the current HEAD is", out)


class TestLessonsRender(unittest.TestCase):
    DATA = {
        "schema": 1, "promote_threshold": 2, "window_days": 45, "quarantine_threshold": 2, "next_id": 2,
        "lessons": [{
            "id": "L-001", "key": "ac_gap::x", "text": "Check the exact persisted status", "signal": "ac_gap",
            "scope": "billing", "status": "confirmed", "features": ["NN-1", "NN-2"], "recurrence": 2, "harmful": 0,
            "evidence": ["a.py:1", "b.py:2"], "created": "2026-01-01T00:00:00Z", "last_seen": "2026-01-02T00:00:00Z",
        }],
    }

    def setUp(self):
        self._saved_lang = lessons._render_language[0]
        self._saved_env = {k: os.environ.get(k) for k in ("JARVIS_LANGUAGE", "JARVIS_COMPANY")}

    def tearDown(self):
        lessons._render_language[0] = self._saved_lang
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def render(self, language):
        with tempfile.TemporaryDirectory() as tmp:
            lessons._render(tmp, self.DATA, language)
            with open(os.path.join(tmp, "lessons.md"), encoding="utf-8") as f:
                return f.read()

    def test_english_by_default(self):
        lessons._render_language[0] = None
        for language in (None, "en", "es"):
            text = self.render(language)
            self.assertIn("# Lessons - maintained automatically by scripts/lessons.py", text)
            self.assertIn("> promote_threshold=2 distinct features · window_days=45 · quarantine_threshold=2", text)
            self.assertIn("## Confirmed (load these in Specify/Plan)", text)
            self.assertIn("- signal: `ac_gap` · recurrence: 2 feature(s) · scope: `billing` · harmful: 0", text)
            self.assertIn("- evidence: a.py:1 (+1 more)", text)
            self.assertIn("- last seen: 2026-01-02T00:00:00Z", text)
            self.assertEqual(lang_util.portuguese_residue(text), [])

    def test_portuguese_for_pt_br(self):
        text = self.render("pt-BR")
        self.assertIn("# Lições - mantido automaticamente por scripts/lessons.py", text)
        self.assertIn("> promote_threshold=2 features distintas · window_days=45 · quarantine_threshold=2", text)
        self.assertIn("## Confirmed (carregue estas em Specify/Plan)", text)
        self.assertIn("- sinal: `ac_gap` · recorrência: 2 feature(s) · escopo: `billing` · prejudicial: 0", text)
        self.assertIn("- evidência: a.py:1 (+1 outras)", text)
        self.assertIn("- visto por último: 2026-01-02T00:00:00Z", text)
        self.assertIn("## Quarantined (falharam ao serem aplicadas - ignore)", text)

    def test_both_languages_have_the_same_shape(self):
        en, pt = self.render("en").split("\n"), self.render("pt-BR").split("\n")
        self.assertEqual(len(en), len(pt))
        marks = lambda lines: [ln[:1] if ln[:1] in ("#", "-", ">", "_") else ("text" if ln else "") for ln in lines]  # noqa: E731
        self.assertEqual(marks(en), marks(pt))
        self.assertEqual(set(lessons.RENDER_TEXT["en"]), set(lessons.RENDER_TEXT["pt"]))

    def test_command_follows_the_configured_language(self):
        os.environ.pop("JARVIS_COMPANY", None)
        for language, title in (("pt-BR", "# Lições - mantido"), ("en", "# Lessons - maintained")):
            os.environ["JARVIS_LANGUAGE"] = language
            with tempfile.TemporaryDirectory() as tmp:
                rc, _ = tv.run_capture(lessons.main, ["--base", tmp, "--project", "proj", "--root", tmp, "add", "--feature", "NN-1",
                                                      "--signal", "ac_gap", "--source", "a.py:1",
                                                      "--text", "Check the exact persisted status"])
                self.assertEqual(rc, 0)
                found = [os.path.join(d, f) for d, _, fs in os.walk(tmp) for f in fs if f == "lessons.md"]
                self.assertEqual(len(found), 1)
                with open(found[0], encoding="utf-8") as f:
                    self.assertTrue(f.read().startswith(title))
                with open(os.path.join(os.path.dirname(found[0]), "lessons.json"), encoding="utf-8") as f:
                    self.assertEqual(sorted(json.load(f)["lessons"][0])[:3], ["created", "evidence", "features"])


if __name__ == "__main__":
    unittest.main()
