"""Specify nos dois idiomas de estrutura: spec.md, clarify.md e context.md em inglês, em português e misturados
passam pelo validate_spec.py; os templates em inglês e em português têm a mesma estrutura; o jev_decide acha as
seções de um artefato em inglês."""
import argparse
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lang_util  # noqa: E402
from lang_util import al  # noqa: E402

import jev_decide  # noqa: E402
import validate_spec  # noqa: E402

SPEC_PT = """# Especificação de Login

## Problem Statement

Usuários não conseguem entrar no portal.

## Objetivos

- [ ] Login em menos de 2 segundos

## Out of Scope

| Feature | Motivo |
| ------- | ------ |
| SSO | próxima fase |

## Assumptions & Open Questions

| Premissa / decisão | Chosen default | Rationale | Confirmado? |
| ------------------ | -------------- | --------- | ----------- |
| Lista vazia mostra CTA (CLR-02) | mensagem + botão | padrão do portal | s |

**Open questions:** none

## User Stories

### P1: Login

**História de Usuário**: Como cliente, eu quero entrar no portal para que eu veja meus pedidos.

**Por que P1**: sem login não há portal.

**Acceptance Criteria**:

1. WHEN o usuário envia credenciais válidas THEN the system SHALL retornar 200 com o token
2. IF o token expirou THEN the system SHALL retornar 401 com a mensagem "token expirado"

**Teste Independente**: entrar com um usuário válido e ver o token.

## Casos de Borda

- IF a senha tem 257 caracteres THEN the system SHALL retornar 422

## Requirement Traceability

| Requirement ID | História | Fase | Status |
| -------------- | -------- | ---- | ------ |
| AUTH-01 | P1: Login | Plan | Pending |
| AUTH-02 | P1: Login | Plan | Pending |

## Critérios de Sucesso

- [ ] Zero erros no cenário de login
"""

SPEC_EN = """# Specification of Login

## Problem Statement

Users cannot sign in to the portal.

## Goals

- [ ] Sign in under 2 seconds

## Out of Scope

| Feature | Reason |
| ------- | ------ |
| SSO | next phase |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --------------------- | -------------- | --------- | ---------- |
| Empty list shows a CTA (CLR-02) | message + button | portal standard | y |

**Open questions:** none

## User Stories

### P1: Login

**User Story**: As a customer, I want to sign in to the portal so that I see my orders.

**Why P1**: without login there is no portal.

**Acceptance Criteria**:

1. WHEN the user sends valid credentials THEN the system SHALL return 200 with the token
2. IF the token has expired THEN the system SHALL return 401 with the message "token expired"

**Independent Test**: sign in with a valid user and see the token.

## Edge Cases

- IF the password has 257 characters THEN the system SHALL return 422

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| AUTH-01 | P1: Login | Plan | Pending |
| AUTH-02 | P1: Login | Plan | Pending |

## Success Criteria

- [ ] Zero errors in the login scenario
"""

CLARIFY_PT = """# Clarify de Login

**Spec:** `<artefatos>/Plan/NN-1/spec.md`
**Escopo:** Grande
**Executado em:** 2026-01-10

**Status:** `Resolvido` (virou critério na spec) · `Premissa` (default em Assumptions da spec) · `N/A` (não se aplica)

---

## Casos de Borda

| ID     | Pergunta / cenário | Resposta | Registrado na spec | Status |
| ------ | ------------------ | -------- | ------------------ | ------ |
| CLR-01 | senha com 257 caracteres | rejeita com 422 | AUTH-02 | Resolvido |

## Estados Vazios

| ID     | Pergunta / cenário | Resposta | Registrado na spec | Status |
| ------ | ------------------ | -------- | ------------------ | ------ |
| CLR-02 | lista sem pedidos | mensagem + CTA | Assumptions | Premissa |

## Tratamento de Erros

N/A porque o login não chama dependência externa.

## Decisões de Desenvolvimento

| ID     | Pergunta / cenário | Resposta | Registrado na spec | Status |
| ------ | ------------------ | -------- | ------------------ | ------ |
| CLR-03 | migrar as sessões antigas? | não: as sessões antigas expiram sozinhas | Fora do Escopo | Resolvido |

---

## Dimensões Implícitas

| Dimensão | Resolução |
| -------- | --------- |
| Validação de entrada e limites | AUTH-02 |
| Estados de falha / falha parcial | N/A porque a operação é atômica |
| Idempotência / retry / tratamento de duplicatas | N/A porque o login não grava nada |
| Fronteiras de autenticação e rate limits | AUTH-01 |
| Concorrência / ordenação | N/A porque não há estado compartilhado |
| Ciclo de vida / expiração de dados | AUTH-02 |
| Observabilidade | CLR-01 |
| Falha de dependência externa | N/A porque não há dependência externa |
| Integridade de transições de estado | N/A porque não há máquina de estados |

---

## Checkpoint do Desenvolvedor

- **Status:** Aprovado
- **Verificado por:** Ana
- **Data:** 2026-01-10
- **Observações:** nenhuma
"""

CLARIFY_EN = """# Clarify of Login

**Spec:** `<artefatos>/Plan/NN-1/spec.md`
**Scope:** Large
**Run on:** 2026-01-10

**Status:** `Resolved` (became a criterion in the spec) · `Assumption` (default in the spec's Assumptions) · `N/A` (does not apply)

---

## Edge Cases

| ID     | Question / scenario | Answer | Recorded in the spec | Status |
| ------ | ------------------- | ------ | -------------------- | ------ |
| CLR-01 | password with 257 characters | rejects with 422 | AUTH-02 | Resolved |

## Empty States

| ID     | Question / scenario | Answer | Recorded in the spec | Status |
| ------ | ------------------- | ------ | -------------------- | ------ |
| CLR-02 | list with no orders | message + CTA | Assumptions | Assumption |

## Error Handling

N/A because the login calls no external dependency.

## Development Decisions

| ID     | Question / scenario | Answer | Recorded in the spec | Status |
| ------ | ------------------- | ------ | -------------------- | ------ |
| CLR-03 | migrate the old sessions? | no: the old sessions expire by themselves | Out of Scope | Resolved |

---

## Implicit Dimensions

| Dimension | Resolution |
| --------- | ---------- |
| Input validation and limits | AUTH-02 |
| Failure / partial-failure states | N/A because the operation is atomic |
| Idempotency / retry / duplicate handling | N/A because the login writes nothing |
| Authentication boundaries and rate limits | AUTH-01 |
| Concurrency / ordering | N/A because there is no shared state |
| Data lifecycle / expiration | AUTH-02 |
| Observability | CLR-01 |
| External dependency failure | N/A because there is no external dependency |
| State-transition integrity | N/A because there is no state machine |

---

## Developer Checkpoint

- **Status:** Approved
- **Verified by:** Ana
- **Date:** 2026-01-10
- **Notes:** none
"""

CONTEXT_PT = """# Contexto de Login

**Coletado em:** 2026-01-10
**Spec:** `<artefatos>/Plan/NN-1/spec.md`
**Status:** Pronto para o Plan

## Fronteira da Feature

Login por e-mail e senha.

## Decisões de Implementação

### Mensagens de erro

- Mensagem única para credenciais inválidas

## Referências Específicas

Nenhum requisito específico - aberto a abordagens padrão

## Ideias Adiadas

Nenhuma - a discussão ficou dentro do escopo da feature
"""

CONTEXT_EN = """# Context of Login

**Collected on:** 2026-01-10
**Spec:** `<artefatos>/Plan/NN-1/spec.md`
**Status:** Ready for Plan

## Feature Boundary

Login by e-mail and password.

## Implementation Decisions

### Error messages

- A single message for invalid credentials

## Specific References

No specific requirement - open to standard approaches

## Deferred Ideas

None - the discussion stayed within the feature's scope
"""


def spec_check(text, **kw):
    return validate_spec.check_spec(al.canon(text, "spec", values=False).splitlines(), **kw)


def clarify_check(text, spec_text=SPEC_EN, checkpoint=True):
    _, _, info = spec_check(spec_text)
    return validate_spec.check_clarify(al.canon(text, "clarify").splitlines(), info, checkpoint)


def context_check(text):
    return validate_spec.check_context(al.canon(text, "context").splitlines())


def run_gate(files, *flags):
    """Roda o validate_spec.py pela linha de comando sobre uma feature temporária. Retorna (rc, saída)."""
    with tempfile.TemporaryDirectory() as tmp:
        feature = os.path.join(tmp, "NN-1")
        os.makedirs(feature)
        for name, content in files.items():
            with open(os.path.join(feature, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = validate_spec.main([os.path.join(feature, "spec.md"), "--root", tmp, *flags])
        return rc, out.getvalue()


class TestPairs(unittest.TestCase):
    def test_arquivos_de_pares_sem_problemas(self):
        self.assertEqual(al.problems(), [])

    def test_status_do_requisito_continua_pending(self):
        row = "| AUTH-01 | P1: Login | Plan | Pending |"
        self.assertIn("| Pending |", al.canon("| Requirement ID | Story | Phase | Status |\n| --- | --- | --- | --- |\n" + row, "spec"))
        # no clarify o status do checkpoint é Pendente/Aprovado
        self.assertIn("Pendente", al.canon("- **Status:** Pending", "clarify"))
        self.assertIn("Aprovado", al.canon("- **Status:** Approved", "clarify"))

    def test_valores_fixos_do_clarify(self):
        for en, pt in (("Resolved", "Resolvido"), ("Assumption", "Premissa"), ("Open", "Aberto"),
                       ("Medium", "Médio"), ("Large", "Grande"), ("Complex", "Complexo")):
            self.assertEqual(al.value(en, "clarify"), pt)
        for pt in validate_spec.IMPLICIT_DIMENSIONS:
            en = al.name(pt, "clarify", "en")
            self.assertNotEqual(en, pt, pt)
            self.assertEqual(al.value(en, "clarify"), pt)

    def test_criterio_da_spec_nao_e_reescrito(self):
        line = "1. WHEN the order is approved by the user THEN the system SHALL return 200"
        self.assertEqual(al.canon(line, "spec", values=False), line)


class TestTemplates(unittest.TestCase):
    def blocks(self, name):
        return lang_util.template_blocks(lang_util.reference(name))

    def test_specify_template_mesma_estrutura(self):
        en, pt = self.blocks("specify-template.md"), self.blocks("specify-template.pt-BR.md")
        self.assertEqual((len(en), len(pt)), (2, 2))
        self.assertEqual(lang_util.structure_diff(en[0], pt[0], "spec"), [])
        self.assertEqual(lang_util.structure_diff(en[1], pt[1], "clarify"), [])
        self.assertEqual([len(b.split("\n")) for b in en], [len(b.split("\n")) for b in pt])

    def test_discuss_template_mesma_estrutura(self):
        en, pt = self.blocks("discuss-template.md"), self.blocks("discuss-template.pt-BR.md")
        self.assertEqual((len(en), len(pt)), (1, 1))
        self.assertEqual(lang_util.structure_diff(en[0], pt[0], "context"), [])
        self.assertEqual(len(en[0].split("\n")), len(pt[0].split("\n")))

    def test_templates_em_ingles_sem_portugues(self):
        for name in ("specify-template.md", "discuss-template.md"):
            for block in self.blocks(name):
                self.assertEqual(lang_util.portuguese_residue(block), [], name)

    def test_template_em_ingles_convertido_tem_as_dimensoes_e_secoes_do_gate(self):
        clarify = al.canon(self.blocks("specify-template.md")[1], "clarify")
        for name in validate_spec.CLARIFY_CATEGORIES + [validate_spec.CLARIFY_DIMENSIONS_SECTION,
                                                        validate_spec.CLARIFY_CHECKPOINT_SECTION]:
            self.assertIsNotNone(validate_spec.section_bounds(clarify.splitlines(), name), name)
        for dim in validate_spec.IMPLICIT_DIMENSIONS:
            self.assertIn("| " + dim, clarify)
        context = al.canon(self.blocks("discuss-template.md")[0], "context")
        for name in validate_spec.CONTEXT_SECTIONS:
            self.assertIsNotNone(validate_spec.section_bounds(context.splitlines(), name), name)


class TestSpec(unittest.TestCase):
    def test_spec_em_ingles_passa(self):
        errors, warnings, info = spec_check(SPEC_EN, require_checkpoint=True, strict_ears=True)
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(info["req_ids"], {"AUTH-01", "AUTH-02"})
        self.assertIn("CLR-02", info["assumptions_text"])

    def test_spec_em_portugues_passa(self):
        errors, warnings, _ = spec_check(SPEC_PT, require_checkpoint=True, strict_ears=True)
        self.assertEqual((errors, warnings), ([], []))

    def test_spec_em_ingles_sem_secao_obrigatoria_reprova(self):
        errors, _, _ = spec_check(SPEC_EN.replace("## Out of Scope", "## Excluded"))
        self.assertTrue(any("missing required section: ## Out of Scope" in e for e in errors), errors)

    def test_lints_dos_criterios_continuam_valendo_em_ingles(self):
        ok = "1. WHEN the user sends valid credentials THEN the system SHALL return 200 with the token"
        errors, _, _ = spec_check(SPEC_EN.replace(ok, "1. WHEN the user sends valid credentials the token comes back"))
        self.assertTrue(any("has no SHALL" in e for e in errors), errors)
        errors, _, _ = spec_check(SPEC_EN.replace(ok, "1. WHEN the user signs in THEN the system SHALL answer quickly"), strict_ears=True)
        self.assertTrue(any("vague term 'quickly'" in e for e in errors), errors)
        errors, _, _ = spec_check(SPEC_EN.replace("| message + button |", "| |"))
        self.assertTrue(any("empty 'Chosen default'" in e for e in errors), errors)
        errors, _, _ = spec_check(SPEC_EN.replace("**Open questions:** none", "**Open questions:** token lifetime"), require_checkpoint=True)
        self.assertTrue(any("does not close with open questions" in e for e in errors), errors)


class TestClarify(unittest.TestCase):
    def test_clarify_em_ingles_passa(self):
        self.assertEqual(clarify_check(CLARIFY_EN), ([], []))

    def test_clarify_em_portugues_passa(self):
        self.assertEqual(clarify_check(CLARIFY_PT, SPEC_PT), ([], []))

    def test_clarify_misturado_passa(self):
        mixed = (CLARIFY_EN.replace("## Edge Cases", "## Casos de Borda")
                 .replace("**Scope:** Large", "**Escopo:** Grande")
                 .replace("| AUTH-02 | Resolved |", "| AUTH-02 | Resolvido |")
                 .replace("| Observability |", "| Observabilidade |")
                 .replace("| Dimension | Resolution |", "| Dimensão | Resolução |")
                 .replace("N/A because the operation is atomic", "N/A porque a operação é atômica")
                 .replace("- **Verified by:** Ana", "- **Verificado por:** Ana")
                 .replace("- **Status:** Approved", "- **Status:** Aprovado"))
        self.assertNotEqual(mixed, CLARIFY_EN)
        self.assertEqual(clarify_check(mixed), ([], []))
        self.assertEqual(clarify_check(mixed, SPEC_PT), ([], []))

    def test_secao_removida_reprova(self):
        for heading, name in (("## Edge Cases", "Casos de Borda"), ("## Empty States", "Estados Vazios"),
                              ("## Error Handling", "Tratamento de Erros"), ("## Implicit Dimensions", "Dimensões Implícitas"),
                              ("## Developer Checkpoint", "Checkpoint do Desenvolvedor")):
            errors, _ = clarify_check(CLARIFY_EN.replace(heading, "## Something Else"))
            self.assertTrue(any(f"missing required section: ## {heading[3:]} / {name}" in e for e in errors), (heading, errors))

    def test_decisoes_de_desenvolvimento(self):
        section = ("## Development Decisions\n\n| ID     | Question / scenario | Answer | Recorded in the spec | Status |\n"
                   "| ------ | ------------------- | ------ | -------------------- | ------ |\n"
                   "| CLR-03 | migrate the old sessions? | no: the old sessions expire by themselves | Out of Scope | Resolved |\n\n")
        self.assertIn(section, CLARIFY_EN)
        without = CLARIFY_EN.replace(section, "")
        # approved before the section existed: a warning, never an error (a feature in progress resumes as it is)
        errors, warnings = clarify_check(without)
        self.assertEqual(errors, [])
        self.assertTrue(any("no '## Development Decisions / Decisões de Desenvolvimento' section" in w for w in warnings), warnings)
        # a new feature (checkpoint still pending) needs it
        pending = without.replace("- **Status:** Approved", "- **Status:** Pending")
        errors, _ = clarify_check(pending, checkpoint=False)
        self.assertTrue(any("missing required section: ## Development Decisions / Decisões de Desenvolvimento" in e
                            for e in errors), errors)
        # N/A with the reason is enough
        na = CLARIFY_EN.replace(section, "## Development Decisions\n\nN/A because the change touches one validator only.\n\n")
        self.assertEqual(clarify_check(na), ([], []))
        errors, _ = clarify_check(CLARIFY_EN.replace(section, "## Development Decisions\n\nNothing.\n\n"))
        self.assertTrue(any("'Development Decisions / Decisões de Desenvolvimento' has no item" in e for e in errors), errors)
        # Resolved: a Requirement ID, the spec's Out of Scope or its CLR-NN in the Assumptions; nothing else
        self.assertEqual(clarify_check(CLARIFY_EN.replace("| Out of Scope | Resolved |", "| AUTH-01 | Resolved |")), ([], []))
        self.assertEqual(clarify_check(CLARIFY_EN.replace("| Out of Scope | Resolved |", "| Fora do Escopo | Resolved |")), ([], []))
        errors, _ = clarify_check(CLARIFY_EN.replace("| Out of Scope | Resolved |", "| the team | Resolved |"))
        self.assertTrue(any("CLR-03: Resolved / Resolvido without a Requirement ID, 'Out of Scope'" in e for e in errors), errors)
        confirmed = SPEC_EN.replace("## Assumptions & Open Questions", "## Assumptions & Open Questions\n\nOld sessions expire (CLR-03).", 1)
        self.assertEqual(clarify_check(CLARIFY_EN.replace("| Out of Scope | Resolved |", "| Assumptions | Resolved |"),
                                       confirmed), ([], []))
        # in the other categories, Out of Scope does not replace the Requirement ID
        errors, _ = clarify_check(CLARIFY_EN.replace("| AUTH-02 | Resolved |", "| Out of Scope | Resolved |"))
        self.assertTrue(any("CLR-01: Resolved / Resolvido without a Requirement ID in" in e for e in errors), errors)

    def test_escopo_ausente_ou_invalido_reprova(self):
        errors, _ = clarify_check(CLARIFY_EN.replace("**Scope:** Large\n", ""))
        self.assertTrue(any("'**Scope / Escopo:**' missing" in e for e in errors), errors)
        errors, _ = clarify_check(CLARIFY_EN.replace("**Scope:** Large", "**Scope:** Huge"))
        self.assertTrue(any("invalid scope 'Huge'" in e for e in errors), errors)
        for scope in ("Medium", "Large", "Complex"):
            self.assertEqual(clarify_check(CLARIFY_EN.replace("**Scope:** Large", f"**Scope:** {scope}")), ([], []), scope)

    def test_status_dos_itens(self):
        errors, _ = clarify_check(CLARIFY_EN.replace("| AUTH-02 | Resolved |", "| AUTH-02 | Open |"))
        self.assertTrue(any("CLR-01: open item" in e for e in errors), errors)
        errors, _ = clarify_check(CLARIFY_EN.replace("| AUTH-02 | Resolved |", "| AUTH-02 | Done |"))
        self.assertTrue(any("invalid status 'Done'" in e for e in errors), errors)
        errors, _ = clarify_check(CLARIFY_EN.replace("| AUTH-02 | Resolved |", "| the spec | Resolved |"))
        self.assertTrue(any("Resolved / Resolvido without a Requirement ID" in e for e in errors), errors)
        errors, _ = clarify_check(CLARIFY_EN.replace("| AUTH-02 | Resolved |", "| AUTH-09 | Resolved |"))
        self.assertTrue(any("AUTH-09 do not exist" in e for e in errors), errors)
        # Assumption cujo CLR-NN não está nas Assumptions da spec
        errors, _ = clarify_check(CLARIFY_EN, SPEC_EN.replace(" (CLR-02)", ""))
        self.assertTrue(any("CLR-02: Assumption / Premissa not recorded" in e for e in errors), errors)
        # N/A com e sem justificativa
        na = CLARIFY_EN.replace("| message + CTA | Assumptions | Assumption |", "| N/A because there is no list | - | N/A |")
        self.assertEqual(clarify_check(na), ([], []))
        errors, _ = clarify_check(na.replace("N/A because there is no list", "N/A"))
        self.assertTrue(any("N/A without justification" in e for e in errors), errors)

    def test_categoria_sem_item_precisa_do_na(self):
        errors, _ = clarify_check(CLARIFY_EN.replace("N/A because the login calls no external dependency.", "Nothing here."))
        self.assertTrue(any("'Error Handling / Tratamento de Erros' has no item" in e for e in errors), errors)

    def test_dimensoes_por_escopo(self):
        missing = CLARIFY_EN.replace("| Observability | CLR-01 |\n", "")
        errors, _ = clarify_check(missing)
        self.assertTrue(any("requires every implicit dimension; missing: Observability / Observabilidade" in e for e in errors), errors)
        medium = missing.replace("**Scope:** Large", "**Scope:** Medium")
        errors, _ = clarify_check(medium)
        self.assertTrue(any("scope Medium / Médio" in e for e in errors), errors)
        self.assertEqual(clarify_check(medium.replace("## Developer Checkpoint",
                                                      "Remaining dimensions N/A for this scope.\n\n---\n\n## Developer Checkpoint")), ([], []))
        errors, _ = clarify_check(CLARIFY_EN.replace("| Observability | CLR-01 |", "| Observability | N/A |"))
        self.assertTrue(any("'Observabilidade' marked N/A without justification" in e for e in errors), errors)
        errors, _ = clarify_check(CLARIFY_EN.replace("| Observability | CLR-01 |", "| Observability | CLR-07 |"))
        self.assertTrue(any("cites 'CLR-07'" in e for e in errors), errors)
        _, warnings = clarify_check(CLARIFY_EN.replace("| Observability | CLR-01 |", "| Observability | CLR-01 |\n| Telemetry | CLR-01 |"))
        self.assertTrue(any("unknown dimension 'Telemetry'" in w for w in warnings), warnings)

    def test_checkpoint(self):
        pending = CLARIFY_EN.replace("- **Status:** Approved", "- **Status:** Pending")
        errors, warnings = clarify_check(pending, checkpoint=False)
        self.assertEqual(errors, [])
        self.assertTrue(any("developer checkpoint pending" in w for w in warnings), warnings)
        errors, _ = clarify_check(pending)
        self.assertTrue(any("status 'Pendente' (expected Approved / Aprovado)" in e for e in errors), errors)
        errors, _ = clarify_check(CLARIFY_EN.replace("- **Verified by:** Ana\n", ""))
        self.assertTrue(any("'Verified by / Verificado por' is empty" in e for e in errors), errors)
        errors, _ = clarify_check(CLARIFY_EN.replace("- **Date:** 2026-01-10", "- **Date:** today"))
        self.assertTrue(any("invalid 'Date / Data'" in e for e in errors), errors)
        auto = '- **Verified by:** automatic advance authorized by the user ("go straight to the end")'
        self.assertEqual(clarify_check(CLARIFY_EN.replace("- **Verified by:** Ana", auto)), ([], []))
        errors, _ = clarify_check(CLARIFY_EN.replace("- **Verified by:** Ana", "- **Verified by:** automatic advance"))
        self.assertTrue(any("automatic advance without the user's request quoted" in e for e in errors), errors)
        errors, _ = clarify_check(CLARIFY_EN.replace("- **Verified by:** Ana", "- **Verified by:** non-interactive session"))
        self.assertTrue(any("never presumed" in e for e in errors), errors)

    def test_template_em_ingles_ainda_nao_preenchido_reprova(self):
        block = lang_util.template_blocks(lang_util.reference("specify-template.md"))[1]
        errors, warnings = clarify_check(block)
        self.assertTrue(any("invalid scope" in e for e in errors), errors)
        self.assertTrue(any("without resolution" in e for e in errors), errors)
        self.assertTrue(any("placeholder" in w for w in warnings), warnings)


class TestContext(unittest.TestCase):
    def test_context_em_ingles_e_em_portugues_passam(self):
        self.assertEqual(context_check(CONTEXT_EN), ([], []))
        self.assertEqual(context_check(CONTEXT_PT), ([], []))

    def test_context_misturado_passa(self):
        mixed = CONTEXT_EN.replace("## Feature Boundary", "## Fronteira da Feature").replace("**Collected on:**", "**Coletado em:**")
        self.assertEqual(context_check(mixed), ([], []))

    def test_context_sem_secao_ou_sem_spec_reprova(self):
        for heading, name in (("## Feature Boundary", "Fronteira da Feature"),
                              ("## Implementation Decisions", "Decisões de Implementação"),
                              ("## Deferred Ideas", "Ideias Adiadas")):
            errors, _ = context_check(CONTEXT_EN.replace(heading, "## Other"))
            self.assertTrue(any(f"missing required section: ## {heading[3:]} / {name}" in e for e in errors), (heading, errors))
        errors, _ = context_check(CONTEXT_EN.replace("**Spec:** `<artefatos>/Plan/NN-1/spec.md`\n", ""))
        self.assertTrue(any("'**Spec:**' missing" in e for e in errors), errors)


class TestGate(unittest.TestCase):
    """validate_spec.py pela linha de comando: lê os três artefatos do disco nos dois idiomas."""

    def test_feature_em_ingles_passa_com_checkpoint(self):
        rc, out = run_gate({"spec.md": SPEC_EN, "clarify.md": CLARIFY_EN, "context.md": CONTEXT_EN}, "--checkpoint", "--strict", "--strict-ears")
        self.assertEqual(rc, 0, out)
        self.assertIn("0 error(s), 0 warning(s)", out)

    def test_feature_em_portugues_passa_com_checkpoint(self):
        rc, out = run_gate({"spec.md": SPEC_PT, "clarify.md": CLARIFY_PT, "context.md": CONTEXT_PT}, "--checkpoint", "--strict", "--strict-ears")
        self.assertEqual(rc, 0, out)

    def test_feature_misturada_passa(self):
        rc, out = run_gate({"spec.md": SPEC_EN, "clarify.md": CLARIFY_PT, "context.md": CONTEXT_EN}, "--checkpoint", "--strict")
        self.assertEqual(rc, 0, out)
        rc, out = run_gate({"spec.md": SPEC_PT, "clarify_v2.md": CLARIFY_EN, "context.md": CONTEXT_PT}, "--checkpoint", "--strict")
        self.assertEqual(rc, 0, out)

    def test_checkpoint_pendente_em_ingles_reprova_so_com_checkpoint(self):
        files = {"spec.md": SPEC_EN, "clarify.md": CLARIFY_EN.replace("- **Status:** Approved", "- **Status:** Pending")}
        rc, out = run_gate(files)
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  clarify: developer checkpoint pending", out)
        rc, out = run_gate(files, "--checkpoint")
        self.assertEqual(rc, 1, out)

    def test_arquivo_no_disco_nao_e_alterado(self):
        with tempfile.TemporaryDirectory() as tmp:
            feature = os.path.join(tmp, "NN-1")
            os.makedirs(feature)
            contents = {"spec.md": SPEC_EN, "clarify.md": CLARIFY_EN}
            for name, content in contents.items():
                with open(os.path.join(feature, name), "w", encoding="utf-8", newline="\n") as f:
                    f.write(content)
            with redirect_stdout(io.StringIO()):
                validate_spec.main([os.path.join(feature, "spec.md"), "--root", tmp, "--checkpoint"])
            for name, content in contents.items():
                with open(os.path.join(feature, name), encoding="utf-8", newline="") as f:
                    self.assertEqual(f.read(), content, name)


class TestJevDecide(unittest.TestCase):
    """As partes do jev_decide.py que leem artefatos ou citam nomes de artefatos."""

    def test_spec_essentials_com_spec_em_ingles_e_em_portugues(self):
        en = jev_decide.spec_essentials(SPEC_EN)
        self.assertEqual(sorted(en), ["edge_cases", "out_of_scope", "problem_statement"])
        self.assertIn("257 characters", en["edge_cases"])
        pt = jev_decide.spec_essentials(SPEC_PT)
        self.assertEqual(sorted(pt), ["casos_de_borda", "out_of_scope", "problem_statement"])

    def test_md_section_acha_a_secao_pelo_nome_nos_dois_idiomas(self):
        self.assertIn("257 characters", jev_decide.md_section(SPEC_EN, "Casos de Borda", "spec"))
        self.assertIn("257 caracteres", jev_decide.md_section(SPEC_PT, "Casos de Borda", "spec"))
        self.assertEqual(jev_decide.md_section(SPEC_EN, "Casos de Borda"), "")
        # o corpo volta como está no arquivo (nada é convertido)
        body = jev_decide.md_section(CLARIFY_EN, "Estados Vazios", "clarify")
        self.assertIn("| Assumptions | Assumption |", body)
        self.assertIn("Question / scenario", body)

    def test_card_do_jira_nos_dois_idiomas(self):
        sections = ("Resumo", "Descrição do card", "Critérios de aceite", "Enriquecimento pelo código")

        def card(language):
            return "# NN-1\n\n" + "\n\n".join(f"## {al.name(s, 'jira', language)}\n\ntexto de {s}" for s in sections) + "\n"

        for language in ("pt-BR", "en"):
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "nn-1.md")
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(card(language))
                args = argparse.Namespace(request="exportar pedidos", card_file=path, files_touched=None)
                state, _ = jev_decide.build_scope(args)
            self.assertEqual(state["card_summary"], "texto de Resumo", language)
            self.assertEqual(state["card_acceptance_criteria"], "texto de Critérios de aceite", language)
            self.assertEqual(state["card_code_enrichment"], "texto de Enriquecimento pelo código", language)

    def test_escopo_e_dimensoes_trazem_o_nome_no_idioma_dos_artefatos(self):
        original = jev_decide.artifact_language
        try:
            for language, scope, dimension in (("en", "Large", "Observability"), ("es", "Large", "Observability"),
                                               ("pt-BR", "Grande", "Observabilidade")):
                jev_decide.artifact_language = lambda _args, lang=language: lang
                answer, _, detail = jev_decide.interpret_scope({"scope": {"score": 2.2}}, argparse.Namespace())
                self.assertEqual((answer, detail["label"]), ("Grande", scope), language)
                self.assertEqual(detail["levels"], ["Pequeno", "Médio", "Grande", "Complexo"])
                _, _, detail = jev_decide.interpret_dimensions({}, argparse.Namespace())
                rows = {r["key"]: r for r in detail["dimensions"]}
                self.assertEqual((rows["observability"]["dimension"], rows["observability"]["label"]),
                                 ("Observabilidade", dimension), language)
                self.assertEqual([r["dimension"] for r in detail["dimensions"]], validate_spec.IMPLICIT_DIMENSIONS)
        finally:
            jev_decide.artifact_language = original


if __name__ == "__main__":
    unittest.main()
