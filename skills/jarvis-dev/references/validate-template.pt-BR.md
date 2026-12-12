# Verifier (Execute) - templates

Templates of the artifacts written by the Verifier (Execute) phase. Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. Portuguese structure — used when the artifacts' language is Portuguese (`pt`, `pt-BR`...). English structure (the default, for every other language): [validate-template.md](validate-template.md). The gate (`validate_state.py`) accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/validation.json`). The content follows the language of the artifacts.

---

## Validation report template (`<artefatos>/Plan/[ID_Task]/validation.md`)

```markdown
# [Feature] Validation

**Data**: [YYYY-MM-DD]
**Spec**: `<artefatos>/Plan/[ID_Task]/spec.md`
**Intervalo do diff**: [a..b - the right-hand side MUST be the verified HEAD, e.g.: abc123^..HEAD]
**Verifier**: sub-agente independente (autor ≠ verifier)
**Verificação**: [completa | incremental desde <HEAD verificado> - N critérios reaproveitados, M rederivados]
**Veredito**: [PASS | FAIL]
<!-- The **Veredito** line is the canonical line that validate_state.py reads. Fill it in with ONE single value.
     A PASS is only accepted if the report is consistent: zero ❌/GAP, >= 1 killed mutation and zero
     survivors in the sensor, zero failures in the gate, real file:line evidence and a diff range
     ending at the current HEAD. -->

---

## Conclusão das tarefas

| Tarefa | Status     | Notas   |
| ---- | ---------- | ------- |
| T1   | ✅ Concluída | -       |
| T2   | ✅ Concluída | -       |
| T3   | ⚠️ Parcial | [Problem] |

---

## Critérios de aceite ancorados na spec

| Critério (WHEN X THEN Y) | Resultado definido na spec | `file:line` + asserção | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| WHEN X THEN Y             | [precise value/state from the spec] | `path/to/test.ts:42` - `expect(result.field).toBe(expected)` | ✅ PASS |
| WHEN A THEN B             | [expected value]     | `path/to/test.ts:88` - `expect(res.status).toBe(400)` | ✅ PASS |
| WHEN C THEN D             | não definido com precisão na spec | - | ⚠️ Lacuna de precisão da spec |

**Status**: ✅ Todos os critérios de aceite cobertos / ❌ Lacunas presentes / ⚠️ Lacunas de precisão da spec sinalizadas

---

## Discrimination Sensor

| Mutação | File:line | Descrição | Morto? |
| -------- | --------- | ----------- | ------- |
| 1        | `src/service.ts:42` | Condição invertida `x > 0` → `x >= 0` | ✅ Morto |
| 2        | `src/service.ts:88` | Valor de retorno alterado `status: 'active'` → `status: 'inactive'` | ✅ Morto |
| 3        | `src/handler.ts:15` | Removida a chamada de efeito colateral a `notify()` | ❌ Sobreviveu → tarefa de correção criada |
| 4        | `src/price.ts:30` | Arredondamento trocado `ceil` → `floor` (herdada de `abc1234`: código e teste não mudaram) | ✅ Morto |

**Profundidade do sensor**: [lightweight / P0-full]
**Result**: [N/N mortos] - [PASS ✅ | FAIL ❌]

---

## Resultados do UAT interativo (se realizado)

| #   | Teste       | Result   | Detalhes                                        |
| --- | ----------- | -------- | ----------------------------------------------- |
| 1   | [Test name] | ✅ Pass  | -                                               |
| 2   | [Test name] | ❌ Problema | [The user's literal answer] - Severidade: [inferred] |
| 3   | [Test name] | ⏭️ Skip  | [Reason]                                        |

---

## Qualidade de código

| Princípio        | Status |
| ---------------- | ------ |
| Código mínimo    | ✅     |
| Mudanças cirúrgicas | ✅     |
| Sem aumento de escopo | ✅     |
| Segue os padrões | ✅     |
| Verificação de resultado ancorada na spec (valores verificados correspondem à spec) | ✅ |
| Expectativa de cobertura por camada atendida (domínio 1:1 com critérios de aceite; rotas feliz+borda+erro) | ✅ |
| Todo teste mapeia para um requisito da spec - nenhum teste sem dono | ✅ |
| Diretrizes documentadas seguidas: [file(s) or "none - strong defaults applied"] | ✅ |

---

## Casos de borda

- [x] Caso de borda 1: Tratado corretamente
- [ ] Caso de borda 2: NÃO tratado - precisa de correção

---

## Gate Check

- **Comando de gate**: [Build gate command from the Gate Check Commands section of tasks.md]
- **Result**: [X] passaram, [Y] falharam, [Z] pulados
- **Contagem de testes antes da feature**: [N]
- **Contagem de testes depois da feature**: [M]
- **Delta**: [+(M - N) new tests]
- **Testes pulados**: [list with a justification for each one]
- **Falhas**: [list with details]

---

## Planos de correção (se problemas forem encontrados)

### Correção 1: [Description of the problem]

- **Causa raiz**: [What is actually wrong]
- **Tarefa de correção**: [Task definition]
- **Prioridade**: [Blocker/Major/Minor/Cosmetic]

---

## Requirement Traceability Update

Update the requirement statuses in spec.md:

| Requisito   | Status anterior | Novo status  |
| ----------- | --------------- | ------------ |
| [FEAT]-01   | Implementing    | ✅ Verified  |
| [FEAT]-02   | Implementing    | ❌ Needs Fix |

---

## Resumo

**Geral**: ✅ Pronto | ⚠️ Problemas | ❌ Não pronto

**Verificação ancorada na spec**: [N/N critérios de aceite corresponderam ao resultado da spec | M lacunas de precisão da spec]
**Sensor**: [N/N mutações mortas]
**Gate**: [X passaram]

**O que funciona**: [List]

**Problemas encontrados**: [Problem 1: How to fix it]

**Próximos passos**: [Action]
```
