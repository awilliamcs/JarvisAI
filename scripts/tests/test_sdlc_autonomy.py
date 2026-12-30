"""jarvis-sdlc: the questions are asked in the planning, and the development does not stop for a decision.

Planning: several independent questions in one stop (`questions`, at most 4), joined into one numbered message;
"accept the recommendations" written out as the recommended options; the Development Decisions taken as assumptions
sent with the request for the OK. Development (sdlc.run_decisions = autonomous, the default): a question a stage asks
anyway takes its recommended answer, and every stop of the orchestrator has a default - each one recorded as an
autonomous decision, with what it left open keeping the pull request a draft. No test calls an LLM, Jira, Slack or git."""

import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import autonomous_decisions  # noqa: E402
import card_notify  # noqa: E402
import decisions_log  # noqa: E402
import jarvis_company as jc  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
import slack_notify  # noqa: E402
import validate_spec  # noqa: E402
from test_ci_status import CiGates  # noqa: E402
from test_company_guardrails import FINDING, RULES, check  # noqa: E402
from test_sdlc import CARD, FakeGates, FakeTool, config  # noqa: E402
from test_sdlc_acceptance import Scripts  # noqa: E402
from test_sdlc_review import HIGH, review  # noqa: E402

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


ASK_FORMAT = {"status": "needs_input", "summary": "a decision", "question": {
    "text": "Dates in the export: ISO or local?", "options": ["ISO", "local"], "recommended": "ISO", "stop": "clarify-question"}}


class AutonomousRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.task_dir = os.path.dirname(self.dir)

    def make(self, script=None, gates=None, cfg=None, acceptance=False, ci=False):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg or config(), tool="claude")
        self.tool, self.gates = FakeTool(script), gates or FakeGates()
        self.comments = []
        return sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.gates, out=lambda *_: None, jira=lambda *a, **k: None,
                                     acceptance=lambda c: acceptance, ci=lambda c: ci, comment=self.comments.append)

    def developed(self, orch, guardrails=None):
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        if guardrails:
            orch.ctx.guardrails = guardrails
        return orch.run(CARD)

    def decisions(self):
        return sr.load(self.dir).get("autonomous_decisions") or []

    def pr_gate(self):
        return next(g for g in self.gates.calls if g[0] == "open_pr.py")

    def prompt_of(self, stage, n):
        return self.tool.prompts[[i for i, c in enumerate(self.tool.calls) if c == stage][n]]

    # -- a question of a stage -------------------------------------------------- #

    def test_padrao_e_autonomo(self):
        self.assertEqual(sdlc_run.run_decisions({}), "autonomous")
        self.assertEqual(sdlc_run.run_decisions({"run_decisions": "ask"}), "ask")
        self.assertEqual(sdlc_run.run_decisions({"run_decisions": "whatever"}), "autonomous")

    def test_resposta_recomendada(self):
        pick = sdlc_run.recommended_answer
        self.assertEqual(pick(ASK_FORMAT["question"]), "ISO")
        self.assertEqual(pick({"options": ["a", "b"]}), "a")
        self.assertEqual(pick({"items": [{"recommended": "x"}, {"options": ["y", "z"]}]}), "1: x; 2: y")
        self.assertIsNone(pick({"items": [{"text": "open"}]}))
        self.assertIsNone(pick({"text": "open question"}))

    def test_pergunta_no_execute_vira_decisao_autonoma(self):
        orch = self.make({"execute": [dict(ASK_FORMAT)]})
        self.assertEqual(self.developed(orch), 0)
        self.assertEqual(self.tool.calls.count("execute"), 2)
        answers = sr.read_jsonl(self.dir, sr.ANSWERS_FILE)
        self.assertEqual([(a["stage"], a["text"], a["by"]) for a in answers], [("execute", "ISO", sdlc_run.AUTONOMOUS_BY)])
        self.assertIn("ISO", self.prompt_of("execute", 1))   # the answer goes to the stage that runs again
        made = self.decisions()
        self.assertEqual([(d["stage"], d["stop"], d["decision"]) for d in made], [("execute", "clarify-question", "ISO")])
        self.assertNotIn("open", made[0])
        log = decisions_log.read_log(self.task_dir)
        self.assertEqual([(e["stage"], e["kind"], e["by"], e["decision"]) for e in log
                          if e["by"] == "autonomous"], [("Execute", "gap", "autonomous", "ISO")])
        self.assertNotIn("--draft", self.pr_gate())   # nothing left open

    def test_pergunta_no_planejamento_continua_com_as_pessoas(self):
        orch = self.make({"specify": [dict(ASK_FORMAT)]})
        self.assertEqual(orch.plan(), 10)
        self.assertEqual(sr.load(self.dir)["stop"], "clarify-question")
        self.assertEqual(self.decisions(), [])

    def test_modo_ask_mantem_a_parada(self):
        orch = self.make({"execute": [dict(ASK_FORMAT)]}, cfg=config(run_decisions="ask"))
        self.assertEqual(self.developed(orch), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["stage"], result["stop"]), ("execute", "clarify-question"))

    def test_pergunta_sem_recomendacao_volta_com_a_instrucao(self):
        ask = {"status": "needs_input", "summary": "x", "question": {"text": "What now?", "stop": "clarify-question"}}
        orch = self.make({"execute": [ask]})
        self.assertEqual(self.developed(orch), 0)
        self.assertIn("run decisions of this card are autonomous", self.prompt_of("execute", 1))
        self.assertEqual(self.decisions(), [])

    def test_estagio_que_insiste_em_perguntar_falha_o_card(self):
        orch = self.make({"execute": [dict(ASK_FORMAT) for _ in range(5)]})
        self.assertEqual(self.developed(orch), 1)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"]), (sr.FAILED, "autonomy-loop"))
        self.assertEqual(len(self.decisions()), sdlc_run.AUTONOMY_LOOP)

    # -- the stops of the orchestrator ------------------------------------------- #

    def test_guardrail_corrige_duas_vezes_e_aceita(self):
        path = os.path.join(self.tmp.name, "guard.md")
        write(path, RULES)
        orch = self.make({"guardrail": [check("PASS")] + [check("FAIL", FINDING)] * 3 + [check("PASS")] * 6})
        self.assertEqual(self.developed(orch, jc.normalize_guardrails(path)), 0)
        self.assertEqual(self.tool.calls.count("execute"), 3)
        execute = sr.stage_entry(sr.load(self.dir), "execute")
        self.assertEqual(execute["guardrail"]["accepted_by"], sdlc_run.AUTONOMOUS_BY)
        self.assertEqual([d["decision"].split(":")[0] for d in self.decisions()], ["fix", "fix", "proceed"])
        self.assertIn("guardrails check", sr.load(self.dir)["open_items"][0])
        self.assertIn("--draft", self.pr_gate())

    def test_testes_de_aceitacao_falhando_publica_como_rascunho(self):
        scripts = Scripts(verdicts=("FAIL",))
        orch = self.make(gates=scripts, acceptance=True)
        self.assertEqual(self.developed(orch), 0)
        waive = next(c for c in scripts.calls if "--waive" in c)
        self.assertIn("unattended run", waive[waive.index("--waive") + 1])
        made = self.decisions()
        self.assertEqual([d["stop"] for d in made], ["acceptance-rounds"])
        self.assertIn("CT-02 failed", made[0]["decision"])
        self.assertIn("--draft", next(c for c in scripts.calls if c[0] == "open_pr.py"))

    def test_testes_de_aceitacao_sem_preparo_seguem_sem_eles(self):
        scripts = Scripts(prepare="INVALID")
        orch = self.make(gates=scripts, acceptance=True)
        self.assertEqual(self.developed(orch), 0)
        self.assertNotIn("tests", self.tool.calls)
        self.assertEqual([d["stop"] for d in self.decisions()], ["acceptance-invalid"])
        self.assertTrue(any("--waive" in c for c in scripts.calls))

    def test_ci_vermelha_depois_das_rodadas_entrega_como_rascunho(self):
        cfg = config()
        cfg["companies"][0]["ci"] = {"max_rounds": 1}
        orch = self.make(gates=CiGates(["RED", "RED"]), cfg=cfg, ci=True)
        self.assertEqual(self.developed(orch), 0)
        ci = sr.stage_entry(sr.load(self.dir), "ci")
        self.assertEqual(ci["accepted_by"], sdlc_run.AUTONOMOUS_BY)
        self.assertIn("kept as a draft", ci["summary"])
        self.assertNotIn("ready", [c[1] for c in self.gates.calls if c[0] == "ci_status.py"])
        self.assertEqual([d["stop"] for d in self.decisions()], ["ci-red"])

    def test_ci_ainda_rodando_entrega_como_rascunho(self):
        orch = self.make(gates=CiGates(["PENDING"]), ci=True)
        self.assertEqual(self.developed(orch), 0)
        self.assertNotIn("ready", [c[1] for c in self.gates.calls if c[0] == "ci_status.py"])
        self.assertEqual([d["stop"] for d in self.decisions()], ["ci-pending"])

    def test_ci_verde_sem_nada_em_aberto_marca_pronto(self):
        orch = self.make({"execute": [dict(ASK_FORMAT)]}, gates=CiGates(["GREEN"]), ci=True)
        self.assertEqual(self.developed(orch), 0)
        self.assertIn("ready", [c[1] for c in self.gates.calls if c[0] == "ci_status.py"])

    def test_sem_ci_exigida_continua_perguntando(self):
        cfg = config()
        cfg["companies"][0]["ci"] = {"required": True}
        orch = self.make(gates=CiGates(["NONE"]), cfg=cfg, ci=True)
        self.assertEqual(self.developed(orch), 10)
        self.assertEqual(sr.load(self.dir)["stop"], "ci-none")

    def test_conflito_com_a_base_publica_como_esta(self):
        class ConflictGates(FakeGates):
            def __call__(self, argv, ctx):
                if argv[0] == "push_feature.py" and "--allow-conflict" not in argv:
                    self.calls.append(argv)
                    return 5, "result=CONFLICT base=origin/main files=1"
                return super().__call__(argv, ctx)
        orch = self.make(gates=ConflictGates())
        self.assertEqual(self.developed(orch), 0)
        pushes = [g for g in self.gates.calls if g[0] == "push_feature.py"]
        self.assertEqual(["--allow-conflict" in g for g in pushes], [False, True])
        self.assertEqual(sr.stage_entry(sr.load(self.dir), "push")["conflict_accepted_by"], sdlc_run.AUTONOMOUS_BY)
        self.assertIn("--draft", self.pr_gate())

    def test_revisao_sem_rodadas_encerra_com_os_achados_abertos(self):
        orch = self.make({"review": [review(HIGH)]}, cfg=config(review={"max_rounds": 1, "blocking": None}))
        self.assertEqual(self.developed(orch), 0)
        self.assertEqual(orch.review(), 0)
        rounds = sr.load(self.dir)["review"]["rounds"]
        self.assertEqual(rounds[-1]["accepted_by"], sdlc_run.AUTONOMOUS_BY)
        self.assertEqual([d["stop"] for d in self.decisions()], ["review-rounds"])
        self.assertTrue(any("accepted by jarvis (autonomous)" in c for c in self.comments))


class DecisionsLogAutonomousTest(unittest.TestCase):
    def test_autor_autonomo_e_filtro(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as plan:
            decisions_log.record(plan, "Execute", "gap", "c", "q1", "d1", by="autônomo")
            decisions_log.record(plan, "Specify", "gap", "c", "q2", "d2")
            self.assertEqual([e["by"] for e in decisions_log.read_log(plan)], ["autonomous", "user"])
            self.assertIn("decisão autônoma, sem pergunta", decisions_log.render_md(decisions_log.read_log(plan), "pt-BR"))
            self.assertIn("autonomous decision, no question asked", decisions_log.render_md(decisions_log.read_log(plan), "en"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                decisions_log.main(["list", plan, "--by", "autonomo"])
            self.assertIn("q1", out.getvalue())
            self.assertNotIn("q2", out.getvalue())


class PublishedDecisionsTest(unittest.TestCase):
    ENTRIES = [{"stage": "Execute", "question": "Dates: ISO | local?", "decision": "ISO", "by": "autonomous", "ts": "t1"},
               {"stage": "CI", "question": "CI still red", "decision": "proceed: handed over", "by": "autonomous", "ts": "t2"}]

    def test_secao_do_pull_request(self):
        text = "# Export\n\nWhat it does.\n"
        out = autonomous_decisions.with_section(text, self.ENTRIES, "pt-BR")
        self.assertTrue(out.startswith("# Export\n\nWhat it does.\n\n<!-- jarvis:autonomous-decisions -->"))
        self.assertIn("## Decisões autônomas", out)
        self.assertIn("| Execute | Dates: ISO \\| local? | ISO |", out)
        again = autonomous_decisions.with_section(out, self.ENTRIES[:1], "en")   # replaced, never repeated
        self.assertEqual(again.count(autonomous_decisions.START), 1)
        self.assertIn("## Autonomous decisions", again)
        self.assertNotIn("handed over", again)
        self.assertEqual(autonomous_decisions.with_section(out, [], "en"), text)   # none left: taken out

    def test_comentario_do_card(self):
        text = autonomous_decisions.card_text(self.ENTRIES, "en", ["https://gh/pull/8"])
        self.assertEqual(text.splitlines()[0], "[jarvis-sdlc] Autonomous decisions")
        self.assertIn("- Execute: Dates: ISO \\| local? → ISO", text)
        self.assertIn("Pull request: https://gh/pull/8", text)


class PublishedDecisionsRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.posted = []

    def make(self, script=None, gates=None, cfg=None, ci=False):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg or config(), tool="claude")
        self.tool, self.gates = FakeTool(script), gates or FakeGates()
        self.sent = []
        return sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.gates, out=lambda *_: None, jira=lambda *a, **k: None,
                                     acceptance=lambda c: False, ci=lambda c: ci, decisions_comment=self.posted.append,
                                     notify=self.sent.append)

    def pr_gates(self, ci_outcomes=()):
        class PrGates(CiGates):
            def __call__(self, argv, ctx):
                if argv[0] == "open_pr.py":
                    self.calls.append(argv)
                    return 0, "result=OPENED url=https://gh/pull/8 number=8"
                return super().__call__(argv, ctx)
        return PrGates(list(ci_outcomes))

    def opened(self):
        return [g[0] for g in self.gates.calls].count("open_pr.py")

    def logged(self, question="Which date format?", decision="ISO"):
        decisions_log.record(os.path.dirname(self.dir), "Execute", "gap", "c", question, decision, by="autonomous")

    def developed(self, orch):
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        return orch.run(CARD)

    def test_card_recebe_um_comentario_com_as_decisoes(self):
        orch = self.make({"execute": [dict(ASK_FORMAT)]})
        self.assertEqual(self.developed(orch), 0)
        self.assertEqual(len(self.posted), 1)
        self.assertTrue(self.posted[0].startswith("[jarvis-sdlc] Autonomous decisions"))
        self.assertIn("Dates in the export: ISO or local? → ISO", self.posted[0])
        self.assertEqual([g[0] for g in self.gates.calls].count("open_pr.py"), 1)   # opened with them: no refresh

    def test_sem_decisao_nada_e_publicado(self):
        orch = self.make()
        self.assertEqual(self.developed(orch), 0)
        self.assertEqual(self.posted, [])

    def test_decisao_depois_do_pull_request_reescreve_a_descricao(self):
        cfg = config()
        cfg["companies"][0]["ci"] = {"max_rounds": 1}
        class PrGates(CiGates):
            def __call__(self, argv, ctx):
                if argv[0] == "open_pr.py":
                    self.calls.append(argv)
                    return 0, "result=OPENED url=https://gh/pull/8 number=8"
                return super().__call__(argv, ctx)
        orch = self.make(gates=PrGates(["RED", "RED"]), cfg=cfg, ci=True)
        self.assertEqual(self.developed(orch), 0)
        self.assertEqual([g[0] for g in self.gates.calls].count("open_pr.py"), 2)   # opened, then refreshed
        self.assertIn("Pull request: https://gh/pull/8", self.posted[0])
        self.assertIn("CI", self.posted[0])
        self.assertIn("--draft", [g for g in self.gates.calls if g[0] == "open_pr.py"][-1])

    # -- a card that stops or fails after taking decisions ------------------------ #

    def test_card_que_falha_por_insistir_publica_as_decisoes(self):
        orch = self.make({"execute": [dict(ASK_FORMAT) for _ in range(5)]})
        self.assertEqual(self.developed(orch), 1)
        self.assertEqual(sr.load(self.dir)["stop"], "autonomy-loop")
        self.assertEqual(len(self.posted), 1)   # told on the card although the card failed
        self.assertIn("Dates in the export: ISO or local? → ISO", self.posted[0])
        self.assertEqual(self.opened(), 0)   # no pull request yet: nothing to rewrite
        self.assertIn("Autonomous decisions of the development: 3 - listed on the card", self.sent[-1])

    def test_card_parado_com_pull_request_publica_no_card(self):
        cfg = config()
        cfg["companies"][0]["ci"] = {"required": True}
        orch = self.make({"execute": [dict(ASK_FORMAT)]}, gates=self.pr_gates(["NONE"]), cfg=cfg, ci=True)
        self.assertEqual(self.developed(orch), 10)
        self.assertEqual(sr.load(self.dir)["stop"], "ci-none")
        self.assertEqual(len(self.posted), 1)
        self.assertIn("Pull request: https://gh/pull/8", self.posted[0])
        self.assertEqual(self.opened(), 1)   # the pull request was opened with the decision: no refresh

    def test_decisao_nova_numa_parada_reescreve_a_descricao(self):
        orch = self.make()
        result = dict(sr.load(self.dir) or sr.new("NN-1", "acme", "claude"), status=sr.NEEDS_INPUT, stop="ci-none",
                      pr_url="https://gh/pull/8", pr_decisions="0:")
        self.logged()
        orch._publish_decisions(result)
        self.assertEqual(self.opened(), 1)
        self.assertEqual(len(self.posted), 1)

    def test_pull_request_mergeado_ou_main_movida_ficam_intocados(self):
        for stop in (sdlc_run.PR_MERGED_STOP, sdlc_run.MAIN_MOVED_STOP):
            with self.subTest(stop=stop):
                self.posted.clear()
                orch = self.make()
                result = dict(sr.new("NN-1", "acme", "claude"), status=sr.FAILED, stop=stop, pr_url="https://gh/pull/8")
                if not decisions_log.read_log(os.path.dirname(self.dir)):
                    self.logged()
                orch._publish_decisions(result)
                self.assertEqual(self.opened(), 0)   # the description of that pull request is not rewritten
                self.assertEqual(len(self.posted), 1)   # the card still hears of the decisions

    def test_retomada_nao_repete_a_publicacao(self):
        orch = self.make({"execute": [dict(ASK_FORMAT)]})
        self.assertEqual(self.developed(orch), 0)
        self.assertEqual(len(self.posted), 1)
        orch._session("run", lambda: 0)
        self.assertEqual(len(self.posted), 1)   # same decisions: the comment is not written again

    def test_quebra_do_orquestrador_ainda_publica(self):
        orch = self.make()
        self.logged()

        def broken():
            raise RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            orch._session("run", broken)
        self.assertEqual(sr.load(self.dir)["stop"], "orchestrator")
        self.assertEqual(len(self.posted), 1)

    def test_decisao_gravada_pela_etapa_entra_na_contagem(self):
        orch = self.make()
        self.logged("Keep the old endpoint?", "yes, until the next release")
        self.assertEqual(self.developed(orch), 0)
        made = sr.load(self.dir)["autonomous_decisions"]
        self.assertEqual([(d["question"], d["recorded_by"]) for d in made], [("Keep the old endpoint?", "stage")])
        self.assertIn("Autonomous decisions of the development: 1", self.sent[-1])
        self.assertNotIn("open_items", sr.load(self.dir))   # a stage's decision leaves nothing open
        orch._session("run", lambda: 0)
        self.assertEqual(len(sr.load(self.dir)["autonomous_decisions"]), 1)   # matched by id: never counted twice


class AutonomousNoticesTest(unittest.TestCase):
    RESULT = {"key": "NN-1", "status": sr.DONE, "stages": [], "pr_url": "https://gh/pull/8",
              "autonomous_decisions": [{"stage": "ci", "stop": "ci-red", "decision": "proceed"}],
              "open_items": ["the CI is still red after 2 fix round(s)"]}

    def test_mensagem_final_conta_as_decisoes(self):
        text = slack_notify.end_text(self.RESULT, "pt-BR")
        self.assertIn("Decisões autônomas do desenvolvimento: 1", text)
        self.assertIn("Em aberto, o pull request segue como rascunho:* the CI is still red", text)
        self.assertNotIn("autônomas", slack_notify.end_text(dict(self.RESULT, autonomous_decisions=[], open_items=[]), "pt-BR"))
        no_pr = slack_notify.end_text(dict(self.RESULT, status=sr.FAILED, pr_url=None), "pt-BR")
        self.assertIn("Decisões autônomas do desenvolvimento: 1 - listadas no card", no_pr)

    def test_aviso_de_parada_aponta_o_comentario_das_decisoes(self):
        stopped = dict(self.RESULT, status=sr.FAILED, stage="execute", stop="autonomy-loop", error="asked again")
        self.assertIn('Autonomous decisions taken so far: 1 - listed in the comment "[jarvis-sdlc] Autonomous decisions"',
                      card_notify.text(stopped, "en"))
        self.assertIn('Decisões autônomas tomadas até aqui: 1 - listadas no comentário "[jarvis-sdlc] Decisões autônomas"',
                      card_notify.text(dict(stopped, status=sr.NEEDS_INPUT, question={"text": "?"}), "pt-BR"))
        self.assertNotIn("Autonomous decisions", card_notify.text(dict(stopped, autonomous_decisions=[]), "en"))
        self.assertNotIn("Autonomous decisions", card_notify.text(dict(stopped, status=sr.AWAITING_APPROVAL), "en"))

    def test_painel_conta_as_decisoes(self):
        import sdlc_dashboard
        with tempfile.TemporaryDirectory() as data:
            store = sdlc_dashboard.Store(data)
            self.assertEqual(store.ingest({"kind": "sdlc", "company": "acme", "key": "NN-1", "result": self.RESULT})[0], 200)
            card = store.card_list()["cards"][0]
            self.assertEqual((card["autonomous"], card["open_items"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
