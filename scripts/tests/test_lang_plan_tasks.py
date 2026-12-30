#!/usr/bin/env python3
"""Testes das duas estruturas (inglês e português) do plan.md e do tasks.md.

Cobrem os pares de `labels/plan.json` e `labels/tasks.json`, os dois templates de cada artefato e os gates
`validate_plan.py` / `validate_tasks.py` lendo um artefato em inglês, em português e misto.

Rode: python3 -B -m unittest tests.test_lang_plan_tasks   (a partir de scripts/)
"""

import io
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lang_util  # noqa: E402
import artifact_labels as al  # noqa: E402
import run_gate  # noqa: E402
import validate_plan  # noqa: E402
import validate_tasks  # noqa: E402


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def quiet(fn, argv):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        rc = fn(argv)
    return rc, out.getvalue()


PLAN_PT = """# Plan de Exportar pedidos

**Spec**: `spec.md`
**Status**: Aprovado

---

## Visão Geral da Arquitetura

Um endpoint novo no serviço de pedidos gera o CSV em streaming.

## Decisões Arquiteturais

| Decisão | Escolha | Alternativas descartadas | Justificativa |
| ------- | ------- | ------------------------ | ------------- |
| Formato da exportação | CSV em streaming | Arquivo em memória | Pedidos grandes não cabem em memória |

## Análise de Reúso de Código

### Componentes Existentes a Aproveitar

| Componente | Localização | Como Usar |
| ---------- | ----------- | --------- |
| OrderRepository | `src/orders/repository.ts` | Importar |

### Pontos de Integração

| Sistema | Método de Integração |
| ------- | -------------------- |
| API de pedidos | Rota nova no mesmo módulo |

## Componentes

### OrderExporter

- **Propósito**: Gera o CSV dos pedidos
- **Localização**: `src/orders/exporter.ts`
- **Interfaces**:
  - `export(filter: Filter): Stream`
- **Dependências**: OrderRepository
- **Reutiliza**: `src/orders/repository.ts`

## Cobertura de Requisitos

| Requisito | Componente(s) / Contrato(s) |
| --------- | --------------------------- |
| FEAT-01 | OrderExporter, `GET /orders/export` |

## Modelos de Dados

N/A porque a feature só lê os pedidos existentes.

## Contratos de API

| Operação | Tipo | Entrada | Saída | Erros | Compatibilidade |
| -------- | ---- | ------- | ----- | ----- | --------------- |
| `GET /orders/export` | HTTP | filtro de datas | 200 + CSV | 400 filtro inválido | Nova |

## Dependências

| Dependência | Tipo | Nova/Existente | Permitida no Constitution | Observação |
| ----------- | ---- | -------------- | ------------------------- | ---------- |
| csv-stringify@6 | Biblioteca | Existente | Sim | já usada no relatório |

## Estratégia de Tratamento de Erros

| Cenário de Erro | Tratamento | Impacto no Usuário |
| --------------- | ---------- | ------------------ |
| Filtro inválido | 400 com a mensagem | Vê o erro no formulário |

## Riscos e Preocupações

| Preocupação | Localização (file:line) | Impacto | Mitigação |
| ----------- | ----------------------- | ------- | --------- |
| Consulta sem índice | `src/orders/repository.ts:42` | Exportação lenta | Índice por data na mesma feature |

## Revisão Arquitetural

**Solidez**
- [x] Decisões dentro do Constitution e das `AD-NNN` ativas
- [x] Todo Requirement ID da spec tem destino em Cobertura de Requisitos

**Prevenção de riscos**
- [x] Toda preocupação tem mitigação

**Achados da revisão**: Nenhum

**Status**: Aprovado
**Revisado por**: usuario
**Data**: 2026-09-27
"""

PLAN_EN = """# Plan for Export orders

**Spec**: `spec.md`
**Status**: Approved

---

## Architecture Overview

A new endpoint in the orders service generates the CSV as a stream.

## Architectural Decisions

| Decision | Choice | Discarded alternatives | Rationale |
| -------- | ------ | ---------------------- | --------- |
| Export format | Streamed CSV | In-memory file | Large orders do not fit in memory |

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| OrderRepository | `src/orders/repository.ts` | Import |

### Integration Points

| System | Integration Method |
| ------ | ------------------ |
| Orders API | New route in the same module |

## Components

### OrderExporter

- **Purpose**: Generates the orders CSV
- **Location**: `src/orders/exporter.ts`
- **Interfaces**:
  - `export(filter: Filter): Stream`
- **Dependencies**: OrderRepository
- **Reuses**: `src/orders/repository.ts`

## Requirements Coverage

| Requirement | Component(s) / Contract(s) |
| ----------- | -------------------------- |
| FEAT-01 | OrderExporter, `GET /orders/export` |

## Data Models

N/A because the feature only reads the existing orders.

## API Contracts

| Operation | Type | Input | Output | Errors | Compatibility |
| --------- | ---- | ----- | ------ | ------ | ------------- |
| `GET /orders/export` | HTTP | date filter | 200 + CSV | 400 invalid filter | New |

## Dependencies

| Dependency | Type | New/Existing | Allowed by the Constitution | Note |
| ---------- | ---- | ------------ | --------------------------- | ---- |
| csv-stringify@6 | Library | Existing | Yes | already used by the report |

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| Invalid filter | 400 with the message | Sees the error in the form |

## Risks and Concerns

| Concern | Location (file:line) | Impact | Mitigation |
| ------- | -------------------- | ------ | ---------- |
| Query without an index | `src/orders/repository.ts:42` | Slow export | Index by date in the same feature |

## Architectural Review

**Soundness**
- [x] Decisions within the Constitution and the active `AD-NNN`
- [x] Every Requirement ID of the spec has a destination in Requirements Coverage

**Risk prevention**
- [x] Every concern has a mitigation

**Review findings**: None

**Status**: Approved
**Reviewed by**: user
**Date**: 2026-09-27
"""

TASKS_EN = """# Feature Tasks

## Execution Protocol (MANDATORY -- do not skip)

Use the jarvis-dev skill.

---

**Spec**: inline - export orders as CSV
**Plan**: N/A - Plan skipped with the user's confirmation: small scope
**Status**: Approved
**Approved by**: user
**Date**: 2026-09-27
**Advance mode**: confirmed
**Language**: en
**Company**: none
**Execution**: inline

## Test Coverage Matrix

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Service | unit | all branches | src/**/*.spec.ts | yarn test |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | unit | yarn test |
| Full | e2e | yarn test:all |
| Build | phase | yes \\| yarn build && yarn test:all |

## Execution Plan

### Phase 1: Foundation

```
T1 → T2
```

### Phase 2: Integration

```
T3
```

## Task Breakdown

### T1: Create the interface

**What**: interface
**Where**: `src/a.ts`
**Depends on**: None
**Requirement**: inline

**Tools**:

- MCP: NONE
- Skill: NONE
- Agent: NONE

**Done when**:

- [x] done

**Tests**: unit
**Gate**: quick

### T2: Create the service

**What**: service
**Where**: `src/b.ts` (modify)
**Depends on**: T1
**Requirement**: inline

**Done when**:

- [x] done

**Tests**: unit
**Gate**: quick

### T3: Integrate

**What**: integrates
**Where**: `src/c.ts`
**Depends on**: T2
**Requirement**: inline

**Done when**:

- [x] done

**Tests**: unit
**Gate**: full
"""

FINAL_EN = """# Final validation

## Fixes

| Round | Finding | Commit | Status |
| ----- | ------- | ------ | ------ |
| 1 | N-01 | `abc1234` | Fixed |
| 1 | N-02 | `DEF5678a` | Fixed |

## Summary

| Item | Commit |
| ---- | ------ |
| x | `9999999` |
"""


def phases_without_names(text):
    """Os nomes das fases do template são exemplos de conteúdo (não estrutura): compara só `### Phase N`."""
    return re.sub(r"^(#{2,4}\s+Phase\s+\d+):.*$", r"\1", text, flags=re.M)


class TestPairs(unittest.TestCase):
    def test_pares_sem_problemas(self):
        self.assertEqual(al.problems(), [])

    def test_kinds_existem(self):
        self.assertIn("plan", al.kinds())
        self.assertIn("tasks", al.kinds())

    def test_valores_e_nomes(self):
        self.assertEqual(al.value("Amendment approved", "plan"), "Emenda aprovada")
        self.assertEqual(al.value("Yes", "plan"), "Sim")
        self.assertEqual(al.name("Revisão Arquitetural", "plan", "en"), "Architectural Review")
        self.assertEqual(al.name("Aprovado por", "tasks", "es"), "Approved by")
        self.assertEqual(al.name("Aprovado por", "tasks", "pt-BR"), "Aprovado por")
        # No tasks.md o Status é inglês nas duas estruturas: o par comum não se aplica.
        self.assertEqual(al.value("Approved", "tasks"), "Approved")


class TestTemplates(unittest.TestCase):
    def blocks(self, name):
        en = lang_util.template_blocks(lang_util.reference(name + "-template.md"))
        pt = lang_util.template_blocks(lang_util.reference(name + "-template.pt-BR.md"))
        self.assertEqual(len(en), 1)
        self.assertEqual(len(pt), 1)
        return en[0], pt[0]

    def test_plan_template_mesma_estrutura(self):
        en, pt = self.blocks("plan")
        self.assertEqual(lang_util.structure_diff(en, pt, "plan"), [])
        self.assertEqual(len(en.split("\n")), len(pt.split("\n")))
        self.assertEqual(lang_util.portuguese_residue(en), [])

    def test_tasks_template_mesma_estrutura(self):
        en, pt = self.blocks("tasks")
        self.assertEqual(lang_util.structure_diff(phases_without_names(en), phases_without_names(pt), "tasks"), [])
        self.assertEqual(len(en.split("\n")), len(pt.split("\n")))
        self.assertEqual(lang_util.portuguese_residue(en), [])

    def test_templates_em_ingles_tem_as_secoes_que_o_gate_exige(self):
        en, _ = self.blocks("plan")
        lines = al.canon(en, "plan").splitlines()
        for name in validate_plan.REQUIRED_SECTIONS:
            self.assertIsNotNone(validate_plan.section_bounds(lines, name), name)
        en, _ = self.blocks("tasks")
        lines = al.canon(en, "tasks", values=False).splitlines()
        for name in validate_tasks.REQUIRED_SECTIONS:
            self.assertTrue(validate_tasks.section_present(lines, name), name)
        for name in ("Aprovado por", "Data", "Modo de avanço"):
            self.assertIsNotNone(validate_tasks.header_field(lines, name), name)


class TestValidatePlanLanguages(unittest.TestCase):
    def check(self, content, checkpoint=True, ids=("FEAT-01",)):
        return validate_plan.check_plan(al.canon(content, "plan").splitlines(), set(ids), checkpoint)

    def run_main(self, content, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "plan.md")
            write(path, content)
            return quiet(validate_plan.main, [path, *extra])

    def test_portugues_passa(self):
        errors, warnings = self.check(PLAN_PT)
        self.assertEqual((errors, warnings), ([], []))

    def test_ingles_passa(self):
        errors, warnings = self.check(PLAN_EN)
        self.assertEqual((errors, warnings), ([], []))

    def test_ingles_passa_pelo_main_com_checkpoint(self):
        rc, out = self.run_main(PLAN_EN, "--checkpoint")
        self.assertEqual(rc, 0, out)
        self.assertIn("0 error(s)", out)
        rc, out = self.run_main(PLAN_PT, "--checkpoint")
        self.assertEqual(rc, 0, out)

    def test_o_arquivo_nao_e_alterado(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "plan_v2.md")
            write(path, PLAN_EN)
            quiet(validate_plan.main, [path, "--checkpoint"])
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), PLAN_EN)

    def test_misto_passa(self):
        mixed = PLAN_EN.replace("## Architectural Review", "## Revisão Arquitetural")
        mixed = mixed.replace("**Reviewed by**: user", "**Revisado por**: usuario")
        mixed = mixed.replace("## Data Models", "## Modelos de Dados")
        mixed = mixed.replace("| Existing | Yes |", "| Existing | Sim |")
        errors, warnings = self.check(mixed)
        self.assertEqual((errors, warnings), ([], []))
        mixed_pt = PLAN_PT.replace("## Dependências", "## Dependencies").replace("**Status**: Aprovado", "**Status**: Approved")
        errors, warnings = self.check(mixed_pt)
        self.assertEqual((errors, warnings), ([], []))

    def test_secao_obrigatoria_ausente_reprova_nas_duas(self):
        for doc, heading in ((PLAN_EN, "## Risks and Concerns"), (PLAN_PT, "## Riscos e Preocupações")):
            errors, _ = self.check(doc.replace(heading, "## Other"))
            self.assertTrue(any("missing required section: ## Risks and Concerns / Riscos e Preocupações" in e for e in errors), errors)

    def test_dependencia_nao_permitida_reprova(self):
        errors, _ = self.check(PLAN_EN.replace("| Existing | Yes |", "| New | No |"))
        self.assertTrue(any("Permitida no Constitution" in e for e in errors), errors)
        errors, _ = self.check(PLAN_EN.replace("| Existing | Yes |", "| New | Amendment approved |"))
        self.assertEqual(errors, [])

    def test_contrato_e_mitigacao_vazios_reprovam(self):
        errors, _ = self.check(PLAN_EN.replace("| 400 invalid filter |", "| |"))
        self.assertTrue(any("has no Errors / Erros" in e for e in errors), errors)
        errors, _ = self.check(PLAN_EN.replace("| Index by date in the same feature |", "| |"))
        self.assertTrue(any("has no Mitigation / Mitigação" in e for e in errors), errors)

    def test_na_sem_justificativa_reprova(self):
        errors, _ = self.check(PLAN_EN.replace("N/A because the feature only reads the existing orders.", ""))
        self.assertTrue(any("Modelos de Dados" in e for e in errors), errors)

    def test_revisao_pendente_reprova_so_com_checkpoint(self):
        pending = PLAN_EN.replace("**Status**: Approved\n**Reviewed by**", "**Status**: Pending\n**Reviewed by**")
        errors, _ = self.check(pending)
        self.assertTrue(any("architectural review pending" in e and "status" in e for e in errors), errors)
        errors, warnings = self.check(pending, checkpoint=False)
        self.assertEqual(errors, [])
        self.assertTrue(any("architectural review pending" in w for w in warnings), warnings)

    def test_rotulo_ou_caixa_faltando_reprova(self):
        errors, _ = self.check(PLAN_EN.replace("**Reviewed by**: user\n", ""))
        self.assertTrue(any("'Reviewed by / Revisado por' is empty" in e for e in errors), errors)
        errors, _ = self.check(PLAN_EN.replace("**Date**: 2026-09-27", "**Date**: [YYYY-MM-DD]"))
        self.assertTrue(any("invalid 'Date / Data'" in e for e in errors), errors)
        errors, _ = self.check(PLAN_EN.replace("- [x] Every concern has a mitigation", "- [ ] Every concern has a mitigation"))
        self.assertTrue(any("unchecked checklist item" in e for e in errors), errors)
        errors, _ = self.check(PLAN_EN.replace("**Status**: Approved\n\n---", "**Status**: Draft\n\n---"))
        self.assertTrue(any("header '**Status**'" in e for e in errors), errors)

    def test_avanco_automatico_em_ingles(self):
        ok = PLAN_EN.replace("**Reviewed by**: user",
                             '**Reviewed by**: automatic advance authorized by the user ("go on without asking")')
        self.assertEqual(self.check(ok)[0], [])
        bad = PLAN_EN.replace("**Reviewed by**: user", "**Reviewed by**: automatic advance, non-interactive session")
        errors, _ = self.check(bad)
        self.assertTrue(any("Revisado por" in e for e in errors), errors)

    def test_cobertura_cruzada_com_a_spec(self):
        errors, _ = self.check(PLAN_EN, ids=("FEAT-01", "FEAT-02"))
        self.assertTrue(any("FEAT-02" in e for e in errors), errors)


class TestValidateTasksLanguages(unittest.TestCase):
    def run_check(self, content, name="tasks.md"):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", name)
            write(path, content)
            return validate_tasks.check(path)

    def test_decisoes_da_spec_inline(self):
        draft = TASKS_EN.replace("**Status**: Approved", "**Status**: Draft")
        # an inline spec has no clarify.md: its development decisions live in the header
        errors, _ = self.run_check(draft)
        self.assertTrue(any("header `**Decisions**:` missing" in e for e in errors), errors)
        decided = draft.replace("**Execution**: inline", "**Decisions**: new dependency: none, the standard csv module\n**Execution**: inline")
        errors, warnings = self.run_check(decided)
        self.assertFalse(any("Decisions" in m for m in errors + warnings), errors + warnings)
        pt = draft.replace("**Execution**: inline", "**Decisões**: nenhuma - a mudança não tem decisão de implementação\n**Execution**: inline")
        errors, warnings = self.run_check(pt)
        self.assertFalse(any("Decisions" in m for m in errors + warnings), errors + warnings)
        errors, _ = self.run_check(draft.replace("**Execution**: inline", "**Decisions**: <topic: decision>\n**Execution**: inline"))
        self.assertTrue(any("`Decisions` = '<topic: decision>' is a placeholder" in e for e in errors), errors)
        # approved before the field existed: a warning
        errors, warnings = self.run_check(TASKS_EN)
        self.assertFalse(any("Decisions" in e for e in errors), errors)
        self.assertTrue(any("header `**Decisions**:` missing" in w for w in warnings), warnings)
        # with a spec.md the decisions are in its clarify.md: the header is not asked for
        spec = "# Spec\n\n## Requirement Traceability\n\n| ID | Requirement |\n| -- | ----------- |\n| FEAT-01 | y |\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, draft.replace("**Spec**: inline - export orders as CSV", "**Spec**: spec.md")
                  .replace("**Requirement**: inline", "**Requirement**: FEAT-01"))
            write(os.path.join(tmp, "NN-1", "spec.md"), spec)
            errors, warnings = validate_tasks.check(path)
        self.assertFalse(any("Decisions" in m for m in errors + warnings), errors + warnings)

    def run_main(self, content, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, content)
            return quiet(validate_tasks.main, [path, *extra])

    def test_ingles_passa(self):
        errors, _ = self.run_check(TASKS_EN)
        self.assertEqual(errors, [])
        errors, _ = self.run_check(TASKS_EN, "tasks_v3.md")
        self.assertEqual(errors, [])

    def test_ingles_passa_no_checkpoint(self):
        rc, out = self.run_main(TASKS_EN, "--checkpoint", "--no-chain")
        self.assertEqual(rc, 0, out)

    def test_cabecalho_em_ingles_e_lido(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, TASKS_EN)
            lines = validate_tasks.read_tasks(path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), TASKS_EN)  # só em memória
        self.assertEqual(validate_tasks.header_field(lines, "Aprovado por"), "user")
        self.assertEqual(validate_tasks.header_field(lines, "Data"), "2026-09-27")
        self.assertEqual(validate_tasks.header_field(lines, "Modo de avanço"), "confirmed")
        self.assertEqual(validate_tasks.header_field(lines, "Status"), "Approved")
        self.assertEqual(len(lines), len(TASKS_EN.splitlines()))
        tasks = validate_tasks.parse_tasks(lines)
        self.assertEqual(sorted(tasks), ["T1", "T2", "T3"])
        self.assertEqual(tasks["T1"]["deps"], set())
        self.assertEqual(tasks["T3"]["gate"], "full")
        self.assertTrue(validate_tasks.EXISTING_MARK_RE.search(tasks["T2"]["where"]))

    def test_checkpoint_sem_aprovacao_reprova(self):
        for label in ("**Approved by**: user\n", "**Date**: 2026-09-27\n"):
            rc, out = self.run_main(TASKS_EN.replace(label, ""), "--checkpoint", "--no-chain")
            self.assertEqual(rc, 1, out)
            self.assertIn("missing or not filled in", out)
        rc, out = self.run_main(TASKS_EN.replace("**Status**: Approved", "**Status**: Draft"), "--checkpoint", "--no-chain")
        self.assertEqual(rc, 1, out)
        self.assertIn("'Draft'", out)
        rc, out = self.run_main(TASKS_EN.replace("**Approved by**: user", "**Approved by**: [name]"), "--checkpoint", "--no-chain")
        self.assertEqual(rc, 1, out)

    def test_avanco_automatico_em_ingles(self):
        ok = TASKS_EN.replace("**Approved by**: user", '**Approved by**: automatic advance authorized by the user ("run it all")')
        ok = ok.replace("**Advance mode**: confirmed", '**Advance mode**: automatic ("run it all")')
        rc, out = self.run_main(ok, "--checkpoint", "--no-chain")
        self.assertEqual(rc, 0, out)
        bad = TASKS_EN.replace("**Advance mode**: confirmed", "**Advance mode**: automatic")
        rc, out = self.run_main(bad, "--checkpoint", "--no-chain")
        self.assertEqual(rc, 1, out)
        self.assertIn("Modo de avanço", out)
        bad = TASKS_EN.replace("**Approved by**: user", "**Approved by**: assumption, non-interactive session")
        rc, out = self.run_main(bad, "--checkpoint", "--no-chain")
        self.assertEqual(rc, 1, out)
        self.assertIn("Aprovado por", out)

    def test_misto_passa(self):
        mixed = TASKS_EN.replace("**Approved by**: user", "**Aprovado por**: usuario")
        mixed = mixed.replace("## Execution Protocol (MANDATORY -- do not skip)", "## Protocolo de Execução (OBRIGATÓRIO -- não pule)")
        mixed = mixed.replace("**Language**: en", "**Idioma**: es")
        self.assertEqual(self.run_check(mixed)[0], [])
        rc, out = self.run_main(mixed, "--checkpoint", "--no-chain")
        self.assertEqual(rc, 0, out)

    def test_estrutura_quebrada_reprova_como_no_portugues(self):
        errors, _ = self.run_check(TASKS_EN.replace("## Gate Check Commands", "## Commands"))
        self.assertTrue(any("required section missing: ## Gate Check Commands" in e for e in errors), errors)
        errors, _ = self.run_check(TASKS_EN.replace("**Tests**: unit\n**Gate**: full", "**Gate**: full"))
        self.assertTrue(any("T3: field `Tests` missing" in e for e in errors), errors)
        errors, _ = self.run_check(TASKS_EN.replace("**Depends on**: None", "**Depends on**: T3"))
        self.assertTrue(any("phase" in e and "T3" in e for e in errors), errors)

    def test_comandos_do_gate_nao_sao_reescritos(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, TASKS_EN)
            self.assertEqual(run_gate.gate_command(path, "build"), ("yes | yarn build && yarn test:all", "build"))
            self.assertEqual(run_gate.gate_command(path, "quick"), ("yarn test", "quick"))
            row = next(ln for ln in validate_tasks.read_tasks(path) if ln.startswith("| Build"))
        self.assertIn("yes \\| yarn build", row)

    def test_rastreabilidade_com_spec_ao_lado(self):
        spec = """# Spec

## Problem Statement

x

## Out of Scope

x

## Assumptions & Open Questions

Open questions: none

## User Stories

**Acceptance Criteria**:

1. WHEN x THEN system SHALL y

## Requirement Traceability

| ID | Requirement |
| -- | ----------- |
| FEAT-01 | y |
| FEAT-02 | z |
"""
        content = TASKS_EN.replace("**Spec**: inline - export orders as CSV", "**Spec**: spec.md")
        content = content.replace("**Requirement**: inline", "**Requirement**: FEAT-01")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, content)
            write(os.path.join(tmp, "NN-1", "spec.md"), spec)
            errors, _ = validate_tasks.check(path)
        self.assertTrue(any("FEAT-02" in e for e in errors), errors)
        self.assertFalse(any("FEAT-01" in e for e in errors), errors)

    def test_correcoes_da_validacao_final_nas_duas_estruturas(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "final-validation.md"), FINAL_EN)
            self.assertEqual(validate_tasks.correction_hashes(tmp), ["abc1234", "def5678a"])
        with tempfile.TemporaryDirectory() as tmp:  # nome antigo do relatório: ainda lido
            write(os.path.join(tmp, "validacao-final.md"),
                  FINAL_EN.replace("## Fixes", "## Correções").replace("## Summary", "## Resumo"))
            self.assertEqual(validate_tasks.correction_hashes(tmp), ["abc1234", "def5678a"])


if __name__ == "__main__":
    unittest.main()
