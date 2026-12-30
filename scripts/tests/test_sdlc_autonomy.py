"""jarvis-sdlc: the questions are asked in the planning, and the development does not stop for a decision.

Planning: several independent questions in one stop (`questions`, at most 4), joined into one numbered message;
"accept the recommendations" written out as the recommended options; the Development Decisions taken as assumptions
sent with the request for the OK. No test calls an LLM, Jira, Slack or git."""

import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import card_notify  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
import slack_notify  # noqa: E402
import validate_spec  # noqa: E402

CLARIFY = """# Clarify of Export

**Spec:** `spec.md`
**Scope:** Medium

## Development Decisions

| ID     | Question / scenario | Answer | Recorded in the spec | Status |
| ------ | ------------------- | ------ | -------------------- | ------ |
| CLR-04 | the export needs a CSV writer: new library? | standard library, no new dependency | Assumptions | Assumption |
| CLR-05 | `test_total` expects the old rounding | the new rule wins; that test is updated | EXP-02 | Resolved |

## Developer Checkpoint

- **Status:** Pending
"""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class BatchedQuestionsTest(unittest.TestCase):
    ITEMS = [{"text": "Which date format?", "options": ["ISO", "local"], "recommended": "ISO"},
             {"text": "Empty export?", "options": ["header only", "error"], "recommended": "header only"}]

    def test_varias_perguntas_numa_parada(self):
        data = {"status": "needs_input", "summary": "two decisions", "questions": self.ITEMS}
        self.assertEqual(sr.check_stage(data), [])
        question = sr.join_questions(data)
        self.assertTrue(question["text"].startswith("1. Which date format? Options: ISO | local. Recommended: ISO."))
        self.assertIn("2. Empty export? Options: header only | error. Recommended: header only.", question["text"])
        self.assertIn("accept the recommendations", question["text"])
        self.assertEqual(question["stop"], "clarify-question")
        self.assertEqual([q["recommended"] for q in question["items"]], ["ISO", "header only"])

    def test_limite_de_quatro_por_parada(self):
        five = {"status": "needs_input", "summary": "x", "questions": [dict(self.ITEMS[0], text=f"Q{i}?") for i in range(5)]}
        self.assertTrue(any("at most 4 in one stop" in p for p in sr.check_stage(five)))
        self.assertTrue(any("at most 2" in p for p in sr.check_stage(dict(five, questions=five["questions"][:3]), 2)))
        self.assertTrue(sr.check_stage({"status": "needs_input", "summary": "x", "questions": []}))
        self.assertTrue(sr.check_stage({"status": "needs_input", "summary": "x", "questions": [{"options": ["a"]}]}))
        self.assertTrue(sr.check_stage({"status": "needs_input", "summary": "x",
                                        "question": {"text": "A?", "recommended": ["a"]}}))

    def test_read_stage_junta_as_perguntas(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "stage.json")
            sr._write_json(path, {"status": "needs_input", "summary": "x", "questions": self.ITEMS})
            data, problems = sr.read_stage(path)
            self.assertEqual(problems, [])
            self.assertIn("1. Which date format?", data["question"]["text"])
            sr._write_json(path, {"status": "needs_input", "summary": "x", "questions": self.ITEMS[:1]})
            data, _ = sr.read_stage(path)   # one item: the question itself, not a numbered list
            self.assertEqual(data["question"]["text"], "Which date format?")
            self.assertEqual(data["question"]["recommended"], "ISO")

    def test_limite_da_empresa(self):
        self.assertEqual(sdlc_run.max_questions({}), 4)
        self.assertEqual(sdlc_run.max_questions({"plan": {"max_questions": 2}}), 2)
        self.assertEqual(sdlc_run.max_questions({"plan": {"max_questions": 9}}), 4)   # never above the AskUserQuestion limit
        self.assertEqual(sdlc_run.max_questions({"plan": {"max_questions": "x"}}), 4)

    def test_aceito_as_recomendacoes(self):
        question = sr.join_questions({"questions": self.ITEMS})
        for text in ("accept the recommendations", "Aceito as recomendações", "aceito todas as recomendações", "recomendado"):
            self.assertEqual(sdlc_run.expand_recommendations(text, question), f"{text} -> 1: ISO; 2: header only", text)
        self.assertEqual(sdlc_run.expand_recommendations("1: local; 2: error", question), "1: local; 2: error")
        self.assertEqual(sdlc_run.expand_recommendations("accept the recommendations", {"text": "A?"}),
                         "accept the recommendations")   # nothing recommended: kept as written
        single = {"text": "A?", "recommended": "yes"}
        self.assertEqual(sdlc_run.expand_recommendations("aceito a recomendação", single), "aceito a recomendação -> 1: yes")

    def test_answer_grava_a_resposta_expandida(self):
        with tempfile.TemporaryDirectory() as d:
            result = sr.new("NN-1", "acme", "claude")
            result.update(status=sr.NEEDS_INPUT, stage="specify", question=sr.join_questions({"questions": self.ITEMS}))
            sr.save(d, result)
            ctx = types.SimpleNamespace(sdlc_dir=d, key="NN-1")
            orch = sdlc_run.Orchestrator.__new__(sdlc_run.Orchestrator)
            orch.ctx = ctx
            orch.answer("Aceito as recomendações", by="Maria")
            answers = sr.read_jsonl(d, sr.ANSWERS_FILE)
            self.assertEqual(answers[-1]["text"], "Aceito as recomendações -> 1: ISO; 2: header only")
            self.assertEqual(answers[-1]["by"], "Maria")


class DevelopmentDefaultsTest(unittest.TestCase):
    def test_premissas_das_decisoes_de_desenvolvimento(self):
        with tempfile.TemporaryDirectory() as d:
            write(os.path.join(d, "clarify.md"), CLARIFY)
            rows = validate_spec.development_decisions(os.path.join(d, "clarify.md"))
            self.assertEqual([(r["id"], r["status"]) for r in rows], [("CLR-04", "premissa"), ("CLR-05", "resolvido")])
            defaults = sdlc_run.dev_defaults(types.SimpleNamespace(task_dir=d))
            self.assertEqual(defaults, [{"id": "CLR-04", "question": "the export needs a CSV writer: new library?",
                                         "answer": "standard library, no new dependency"}])
        with tempfile.TemporaryDirectory() as d:   # no clarify.md (inline spec): nothing to list
            self.assertEqual(sdlc_run.dev_defaults(types.SimpleNamespace(task_dir=d)), [])

    def test_aviso_de_aprovacao_lista_as_premissas(self):
        result = {"key": "NN-1", "status": "AWAITING_APPROVAL", "stages": [],
                  "dev_defaults": [{"id": "CLR-04", "question": "new library?", "answer": "standard library"}]}
        text = slack_notify.end_text(result, "pt-BR")
        self.assertIn("Decisões de desenvolvimento tomadas como premissa", text)
        self.assertIn("• CLR-04: new library? → standard library", text)
        note = card_notify.text(result, "en", "acme", {"prefix": "@jarvis", "approval": "comment"})
        self.assertIn("Development decisions taken as assumptions", note)
        self.assertIn("- CLR-04: new library? → standard library", note)
        self.assertIn("@jarvis ok", note)
        plain = slack_notify.end_text(dict(result, dev_defaults=[]), "en")
        self.assertNotIn("Development decisions", plain)


if __name__ == "__main__":
    unittest.main()
