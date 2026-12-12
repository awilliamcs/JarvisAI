#!/usr/bin/env python3
"""Documentos da Entrega (pull-request.md, qa-tests.md, decisions.md) com a estrutura em inglês ou em português:
os pares de nomes, os dois modelos, o gate validate_resume.py e as tabelas geradas pelo decisions_log.py.

Rode: python3 scripts/tests/test_lang_delivery.py
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import artifact_labels as al  # noqa: E402
import decisions_log  # noqa: E402
import lang_util  # noqa: E402
import validate_resume  # noqa: E402
from test_validators import git_repo, run_capture, write  # noqa: E402
from validate_resume import check_decisions, check_pr, check_tests  # noqa: E402

PR_EN = """---
created_at: 2026-11-29
updated_at: 2026-11-29
task: NN-1
---

# feat(orders): require manager approval above the limit

**Card:** NN-1
**Branch:** `feature/nn-1` → `main`
**Commits:** `abc1234^..def5678` (2 commits)

## What

Orders above R$ 5,000 now require the manager's approval before they go to invoicing.

## Why

High-value orders were invoiced without any check, which caused refunds.

## Business details

- **Business rules:** an order with a total above R$ 5,000 stays with the status `AGUARDANDO_APROVACAO` until the manager approves it.
- **Delivered behaviors:** the creation returns 201 with the order status; the approval by someone who is not a manager returns 403.
- **User impact:** the salesperson sees the order waiting for approval.
- **Out of scope:** e-mail notification.

## Technical details

- **Approach:** the rule lives in the order service.
- **Decisions:** the limit comes from the configuration, not from a table, because it changes once a year.
- **API contracts:** `POST /api/v1/pedidos` now returns `status`.
- **Data and migrations:** N/A because there is no schema change.
- **Configuration:** `PEDIDO_LIMITE_APROVACAO`.
- **Dependencies:** N/A because none was added.
- **Observability:** N/A because there is no new log.

## Changed files

| File | Status | What changed |
| ---- | ------ | ------------ |
| `src/a.py` | M | applies the approval limit |

## Tests

- **Automated:** 4 new service tests; suite `pytest` - 42 passed, 0 failed
- **What the tests cover:** order below, equal to and above the limit; approval by a profile without permission.
- **How to test manually:** bring the application up, send `POST /api/v1/pedidos` with total 6000 and check the status.

## Risks and rollback

- **Risks:** a badly configured limit holds every order.
- **Rollback:** reverting the merge is enough.

## Breaking changes

None
"""

QA_EN = """---
created_at: 2026-11-29
updated_at: 2026-11-29
task: NN-1
---

# QA tests - order approval

**Card:** NN-1
**Branch / commit:** `feature/nn-1` @ `def5678`
**Interface:** HTTP
**Base URL:** http://localhost:8080

## Business rules

The feature holds high-value orders until the manager approves them.

| Rule | Full description | Example | Scenarios |
| ---- | ---------------- | ------- | --------- |
| Approval limit | An order with a total above R$ 5,000 waits for the manager's approval | total 6000 → `AGUARDANDO_APROVACAO` | CT-01 |

## Changed endpoints

One changed endpoint.

### POST /api/v1/pedidos

- **Status:** Changed
- **What changed:** the response now brings `status`.

**Example request**

```json
{"total": 6000}
```

**Example response - success (`201 Created`)**

```json
{"id": "1", "status": "AGUARDANDO_APROVACAO"}
```

## What the change affected

| Area / flow | Impact type | Scenarios |
| ----------- | ----------- | --------- |
| order creation | Changed | CT-01 |

## Execution guide

1. Use curl.
2. Bring the environment up and check the health check.
3. Run CT-01 and record the result.

## Prerequisites

### Environment

1. `docker compose up -d`

### Authentication

Generate the token with the test user.

### Test data

A customer with id 10.

## Scenarios

### CT-01: order above the limit waits for approval

- **Expected behavior:** an order above the limit waits for approval
- **Business rule:** Approval limit
- **Priority:** Critical
- **Type:** Happy path

**Steps**

1. Send `POST /api/v1/pedidos`:

   ```json
   {"total": 6000}
   ```

**Expected result**

- Status `201 Created`

## Regression

An order below the limit still goes straight to invoicing (CT-01 with total 100).

## Cleanup

Delete the order created.

## Coverage

| Expected behavior | Business rule | Scenarios | Note |
| ----------------- | ------------- | --------- | ---- |
| an order above the limit waits for approval | Approval limit | CT-01 | - |
"""

DEC_EN = """---
created_at: 2026-11-29
updated_at: 2026-11-29
task: NN-1
---

# Decisions - order approval

**Card:** NN-1
**Summary:** 1 decision for lack of information in the story · 1 flow question

## Decisions for lack of information in the story

| # | Stage | Context | Question | Options | Recommendation | Decision taken |
| - | ----- | ------- | -------- | ------- | -------------- | -------------- |
| 1 | Specify | The story did not say from which amount the order requires approval | What is the limit? | R$ 1,000 · R$ 5,000 · configurable | configurable, because it changes every year | configurable, with a default of R$ 5,000 |

## Flow questions

| # | Stage | Context | Question | Options | Recommendation | Decision taken |
| - | ----- | ------- | -------- | ------- | -------------- | -------------- |
| 1 | Entrega | Validation approved and commits published | Which documents should be generated? | All · Select · None | All | All |
"""

KINDS = ("pull-request", "qa-tests", "decisions")


def errs_pr(text, spec_ids=("PED-01",)):
    return check_pr(text.splitlines(), root=".", rng="abc..def", spec_req_ids=spec_ids)[0]


def errs_qa(text, spec_ids=("PED-01",)):
    return check_tests(text.splitlines(), set(spec_ids))[0]


def errs_dec(text, logged=None, spec_ids=("PED-01",)):
    return check_decisions(text.splitlines(), logged if logged is not None else {"gap": 1, "flow": 1}, spec_ids)[0]


class TestParesDaEntrega(unittest.TestCase):
    def test_pares_sem_inconsistencia(self):
        self.assertEqual(al.problems(), [])
        for kind in KINDS:
            self.assertIn(kind, al.kinds())

    def test_tipo_pelo_nome_do_arquivo(self):
        self.assertEqual(al.kind_of("Resume/NN-1/pull-request_v2.md"), "pull-request")
        self.assertEqual(al.kind_of("Resume/NN-1/qa-tests_v1.md"), "qa-tests")
        self.assertEqual(al.kind_of("Resume/NN-1/decisions.md"), "decisions")
        # nomes antigos dos arquivos: o mesmo tipo
        self.assertEqual(al.kind_of("Resume/NN-1/testes-qa_v1.md"), "qa-tests")
        self.assertEqual(al.kind_of("Resume/NN-1/testes-manuais.md"), "qa-tests")
        self.assertEqual(al.kind_of("Resume/NN-1/decisoes.md"), "decisions")


class TestModelosDaEntrega(unittest.TestCase):
    """O modelo em inglês, lido pelo canon, tem a mesma estrutura do modelo em português."""

    @classmethod
    def setUpClass(cls):
        cls.en = lang_util.template_blocks(lang_util.reference("resume-template.md"))
        cls.pt = lang_util.template_blocks(lang_util.reference("resume-template.pt-BR.md"))

    def test_tres_modelos_em_cada_arquivo(self):
        self.assertEqual(len(self.en), 3)
        self.assertEqual(len(self.pt), 3)

    def test_mesma_estrutura_nos_dois_idiomas(self):
        for kind, en, pt in zip(KINDS, self.en, self.pt):
            self.assertEqual(lang_util.structure_diff(en, pt, kind), [], kind)
            self.assertEqual(len(en.split("\n")), len(pt.split("\n")), kind)  # mesmas linhas

    def test_modelo_em_ingles_sem_sobra_de_portugues(self):
        for kind, en in zip(KINDS, self.en):
            self.assertEqual(lang_util.portuguese_residue(en), [], kind)

    def test_gate_reconhece_as_secoes_do_modelo_em_ingles(self):
        # O modelo cru tem placeholders (seção "empty"), mas nenhuma seção, coluna ou rótulo "missing".
        pr, qa, dec = self.en
        for errors in (errs_pr(pr), errs_qa(qa), errs_dec(dec, {"gap": 0, "flow": 0})):
            self.assertFalse([e for e in errors if "mandatory section missing" in e or "table without the column" in e], errors)
        # O gate diz do modelo em inglês exatamente o que diz do modelo em português (mesmas linhas, mesmos erros).
        pt_pr, pt_qa, pt_dec = self.pt
        self.assertEqual(errs_pr(pr.replace("<type>(<scope>)", "<tipo>(<escopo>)")), errs_pr(pt_pr))  # o título é ecoado no erro
        self.assertEqual(errs_qa(qa), errs_qa(pt_qa))
        self.assertEqual(errs_dec(dec, {"gap": 0, "flow": 0}), errs_dec(pt_dec, {"gap": 0, "flow": 0}))


class TestPullRequestEmIngles(unittest.TestCase):
    def test_documento_em_ingles_passa(self):
        self.assertEqual(errs_pr(PR_EN), [])

    def test_secao_ausente_ou_vazia_reprova(self):
        errors = errs_pr(PR_EN.replace("## Business details", "## Something else"))
        self.assertTrue(any("mandatory section missing: ## Business details / Detalhes de negócio" in e for e in errors), errors)
        errors = errs_pr(PR_EN.replace("| `src/a.py` | M | applies the approval limit |", "| `path/to/file.ext` | M | [one line] |"))
        self.assertTrue(any("'Changed files / Arquivos alterados' empty" in e or "lists no real file" in e for e in errors), errors)
        errors = errs_pr(PR_EN.replace("| `src/a.py` | M | applies the approval limit |", "| `src/a.py` | M | |"))
        self.assertTrue(any("file 'src/a.py' without a description" in e for e in errors), errors)

    def test_frontmatter_em_ingles_e_exigido(self):
        errors = errs_pr(PR_EN.replace("updated_at: 2026-11-29\n", ""))
        self.assertTrue(any("'updated_at / atualizado_em' missing" in e for e in errors), errors)

    def test_secoes_removidas_reprovam_nos_dois_idiomas(self):
        errors = errs_pr(PR_EN + "\n## How to review\n\n1. Start with the service.\n\n## Checklist\n\n- [ ] Tests passing\n")
        self.assertTrue(any("'## How to review / Como revisar' is no longer part of the template" in e for e in errors), errors)
        self.assertTrue(any("'## Checklist' is no longer part of the template" in e for e in errors), errors)

    def test_breaking_change_no_titulo_com_none_reprova(self):
        errors = errs_pr(PR_EN.replace("# feat(orders): require", "# feat(orders)!: require"))
        self.assertTrue(any("'Breaking changes' says None (Nenhuma)" in e for e in errors), errors)

    def test_referencias_ao_fluxo_continuam_reprovando(self):
        for trecho, tipo in (("as per spec.md", "a flow document"), ("the Verifier returned PASS", "a flow tool"),
                             ("discrimination sensor: 5/5", "a flow tool"), ("allowed by the Constitution", "a flow tool"),
                             ("meets BR-012", "an internal ID"), ("criterion PED-01", "an internal ID")):
            errors = errs_pr(PR_EN.replace("High-value orders were", f"({trecho}) High-value orders were"))
            self.assertTrue(any(tipo in e for e in errors), (trecho, errors))
        # A tabela de arquivos alterados continua fora da checagem, com o título em inglês.
        ok = PR_EN.replace("| `src/a.py` | M | applies the approval limit |",
                           "| `src/a.py` | M | applies the approval limit |\n| `docs/architecture.md` | M | describes the service |")
        self.assertEqual(errs_pr(ok), [])

    def test_documento_misto_passa(self):
        misto = (PR_EN.replace("## Business details", "## Detalhes de negócio").replace("- **Risks:**", "- **Riscos:**")
                 .replace("| File | Status | What changed |", "| Arquivo | Status | O que mudou |")
                 .replace("created_at:", "criado_em:").replace("N/A because none was added", "N/A porque nenhuma foi adicionada"))
        self.assertEqual(errs_pr(misto), [])


class TestTestesQaEmIngles(unittest.TestCase):
    def test_documento_em_ingles_passa(self):
        self.assertEqual(errs_qa(QA_EN), [])

    def test_secao_ausente_reprova(self):
        for en, pt in (("Business rules", "Regras de negócio"), ("Changed endpoints", "Endpoints alterados"),
                       ("Execution guide", "Roteiro de execução"), ("Coverage", "Cobertura"),
                       ("Prerequisites", "Pré-requisitos"), ("Scenarios", "Cenários"), ("Cleanup", "Limpeza")):
            errors = errs_qa(QA_EN.replace(f"## {en}\n", "## Something else\n"))
            self.assertTrue(any(f"mandatory section missing: ## {en} / {pt}" in e for e in errors), (en, errors))

    def test_cenario_sem_rotulo_reprova(self):
        errors = errs_qa(QA_EN.replace("- **Expected behavior:** an order", "- **Other:** an order"))
        self.assertTrue(any("without **Expected behavior / Comportamento esperado:**" in e for e in errors), errors)
        errors = errs_qa(QA_EN.replace("**Expected result**", "**Outcome**"))
        self.assertTrue(any("CT-01: without **Expected result / Resultado esperado**" in e for e in errors), errors)

    def test_endpoint_sem_exemplo_reprova(self):
        errors = errs_qa(QA_EN.replace("**Example response - success (`201 Created`)**", "**Output**"))
        self.assertTrue(any("endpoint POST /api/v1/pedidos: without **Example response / Response de exemplo**" in e for e in errors), errors)
        errors = errs_qa(QA_EN.replace("**Example request**", "**Input**"))
        self.assertTrue(any("endpoint POST /api/v1/pedidos: without **Example request / Request de exemplo**" in e for e in errors), errors)

    def test_http_sem_endpoint_reprova_e_na_justificado_passa(self):
        sem = QA_EN.replace("### POST /api/v1/pedidos\n", "**POST /api/v1/pedidos**\n")
        self.assertTrue(any("has no endpoint '### <METHOD> <route>'" in e for e in errs_qa(sem)), errs_qa(sem))
        na = sem.replace("One changed endpoint.", "N/A because the change is only in a scheduled job.")
        self.assertFalse(any("has no endpoint '### <METHOD> <route>'" in e for e in errs_qa(na)), errs_qa(na))

    def test_cobertura_e_referencias(self):
        errors = errs_qa(QA_EN, ("PED-01", "PED-02"))
        self.assertTrue(any("Coverage / Cobertura has 1 row(s) and the feature has 2" in e for e in errors), errors)
        for trecho, tipo in (("as per the spec", "a flow document"), ("rule BR-012", "an internal ID"), ("see the team ADR", "a flow document"),
                             ("approved by the Verifier", "a flow tool"), ("details in the clarify", "a flow document")):
            errors = errs_qa(QA_EN.replace("Delete the order created.", f"Delete the order created ({trecho})."))
            self.assertTrue(any(tipo in e for e in errors), (trecho, errors))

    def test_documento_misto_passa(self):
        misto = (QA_EN.replace("## Business rules", "## Regras de negócio").replace("## Coverage", "## Cobertura")
                 .replace("- **Expected behavior:**", "- **Comportamento esperado:**").replace("**Steps**", "**Passos**")
                 .replace("**Example request**", "**Request de exemplo**").replace("### Test data", "### Massa de dados")
                 .replace("| Expected behavior | Business rule |", "| Comportamento esperado | Regra de negócio |")
                 .replace("updated_at:", "atualizado_em:"))
        self.assertEqual(errs_qa(misto), [])


class TestDecisoesEmIngles(unittest.TestCase):
    def test_documento_em_ingles_passa(self):
        self.assertEqual(errs_dec(DEC_EN), [])

    def test_secao_coluna_ou_celula_ausente_reprova(self):
        errors = errs_dec(DEC_EN.replace("## Flow questions", "## Others"))
        self.assertTrue(any("mandatory section missing: ## Flow questions / Perguntas do fluxo" in e for e in errors), errors)
        errors = errs_dec(DEC_EN.replace("| Options | Recommendation |", "| Alternatives | Recommendation |"))
        self.assertTrue(any("table without the column 'Options / Opções'" in e for e in errors), errors)
        errors = errs_dec(DEC_EN.replace("| configurable, because it changes every year |", "|  |"))
        self.assertTrue(any("column 'Recommendation / Recomendação' empty" in e for e in errors), errors)

    def test_perguntas_registradas_e_na_justificado(self):
        errors = errs_dec(DEC_EN, {"gap": 3, "flow": 1})
        self.assertTrue(any("has 1 row(s) and there are 3 recorded question(s)" in e for e in errors), errors)
        na = DEC_EN.split("## Flow questions")[0] + "## Flow questions\n\nN/A because the flow ran in automatic advance.\n"
        self.assertEqual(errs_dec(na, {"gap": 1, "flow": 0}), [])
        self.assertTrue(any("without a table, but there are 2" in e for e in errs_dec(na, {"gap": 1, "flow": 2})))

    def test_referencias_reprovam(self):
        for trecho in ("see the spec", "CLR-03", "AD-002", "PED-01", "in clarify.md"):
            errors = errs_dec(DEC_EN.replace("What is the limit?", f"What is the limit ({trecho})?"))
            self.assertTrue(any("reference to" in e for e in errors), (trecho, errors))

    def test_documento_misto_passa(self):
        misto = (DEC_EN.replace("## Flow questions", "## Perguntas do fluxo").replace("| Stage | Context |", "| Etapa | Contexto |", 1)
                 .replace("| Decision taken |", "| Decisão tomada |", 1).replace("created_at:", "criado_em:"))
        self.assertEqual(errs_dec(misto), [])


class TestTabelasGeradasNoIdioma(unittest.TestCase):
    """decisions_log.py list --md: a estrutura segue o idioma dos artefatos; o registro não muda."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.plan = os.path.join(self._tmp.name, "Plan", "NN-1")
        os.makedirs(self.plan)
        add = lambda *argv: run_capture(decisions_log.main, ["add", self.plan, *argv])  # noqa: E731
        add("--stage", "Specify", "--kind", "lacuna", "--context", "The story did not say the limit",
            "--question", "What is the limit?", "--decision", "R$ 5,000", "--by", "premissa")
        add("--stage", "Entrega", "--kind", "fluxo", "--context", "Validation approved",
            "--question", "Which documents?", "--options", "All | Select | None", "--recommended", "All",
            "--decision", "All", "--by", "automatico")

    def tearDown(self):
        self._tmp.cleanup()

    def md(self, *argv):
        return run_capture(decisions_log.main, ["list", self.plan, "--md", *argv])[1]

    def doc(self, md, keys=("created_at", "updated_at")):
        return f"---\n{keys[0]}: 2026-11-29\n{keys[1]}: 2026-11-29\ntask: NN-1\n---\n\n# Decisions - x\n\n" + md

    def test_estrutura_em_ingles(self):
        for lang in ("en", "es"):  # idioma que não é português: estrutura em inglês
            md = self.md("--language", lang)
            self.assertIn("## Decisions for lack of information in the story", md)
            self.assertIn("## Flow questions", md)
            self.assertIn("| # | Stage | Context | Question | Options | Recommendation | Decision taken |", md)
            self.assertIn("| open question |", md)
            self.assertIn("R$ 5,000 *(assumption made, no question asked)*", md)
            self.assertIn("All *(automatic advance)*", md)
            self.assertNotIn("Decisões", md)
            self.assertEqual(check_decisions(self.doc(md).splitlines(), {"gap": 1, "flow": 1})[0], [])

    def test_estrutura_em_portugues(self):
        md = self.md("--language", "pt-BR")
        self.assertIn("## Decisões por falta de informação na história", md)
        self.assertIn("| # | Etapa | Contexto | Pergunta | Opções | Recomendação | Decisão tomada |", md)
        self.assertIn("| pergunta aberta |", md)
        self.assertIn("R$ 5,000 *(premissa assumida, sem pergunta)*", md)
        self.assertIn("All *(avanço automático)*", md)
        self.assertEqual(check_decisions(self.doc(md, ("criado_em", "atualizado_em")).splitlines(), {"gap": 1, "flow": 1})[0], [])

    def test_secao_sem_pergunta_no_idioma(self):
        self.assertIn("N/A because no question of this kind was recorded.", decisions_log.render_md([], "en"))
        self.assertIn("N/A porque nenhuma pergunta deste tipo foi registrada.", decisions_log.render_md([], "pt"))
        self.assertIn("## Flow questions", decisions_log.render_md([]))  # sem idioma: inglês
        doc = self.doc(decisions_log.render_md([], "en"))
        self.assertEqual(check_decisions(doc.splitlines(), {"gap": 0, "flow": 0})[0], [])

    def test_registro_nao_muda_com_o_idioma(self):
        self.md("--idioma", "en")  # alias de --language
        entries = decisions_log.read_log(self.plan)
        self.assertEqual([(e["id"], e["kind"], e["by"]) for e in entries], [("D-01", "gap", "assumption"), ("D-02", "flow", "automatic")])
        self.assertEqual(sorted(entries[0]), ["by", "context", "decision", "id", "kind", "options", "question", "recommended", "stage", "ts"])


class TestGateComArquivosEmIngles(unittest.TestCase):
    def test_validate_resume_le_os_tres_documentos(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = git_repo(tmp)
            resume = os.path.join(tmp, "art", "repo", "Resume", "NN-1")
            write(os.path.join(resume, "pull-request_v1.md"),
                  PR_EN.replace("| `src/a.py` | M | applies the approval limit |", "N/A because the test range is empty."))
            write(os.path.join(resume, "qa-tests_v1.md"), QA_EN)
            write(os.path.join(resume, "decisions_v1.md"), DEC_EN)
            rc, out = run_capture(validate_resume.main, [resume, "--root", repo, "--no-chain", "--range", "HEAD..HEAD"])
            self.assertEqual(rc, 0, out)
            self.assertIn("validate_resume: 0 error(s)", out)
            write(os.path.join(resume, "decisions_v1.md"), DEC_EN.replace("## Flow questions", "## Others"))
            rc, out = run_capture(validate_resume.main, [resume, "--root", repo, "--no-chain", "--range", "HEAD..HEAD", "--docs", "decisions"])
            self.assertEqual(rc, 1, out)
            self.assertIn("mandatory section missing: ## Flow questions / Perguntas do fluxo", out)


if __name__ == "__main__":
    unittest.main()
