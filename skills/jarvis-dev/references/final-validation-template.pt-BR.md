# Validation - template

Template of the Validation stage report. Portuguese structure — used when the artifacts' language is Portuguese (`pt`, `pt-BR`...). English structure (the default): [final-validation-template.md](final-validation-template.md). The gate accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`). Mandatory reading when CREATING the artifact; when updating, read only the section that is going to change. The section titles, the field labels (`**Veredito**`, `**Intervalo do diff**`, `**Apontamentos**`, `**Decisão do usuário**`), the `N-NN` and `RN-NN` IDs and the statuses are read by `validate_validation.py` - do not rename them (the content follows the language of the artifacts).

---

## Template: `<artefatos>/Plan/[ID_Task]/final-validation.md`

```markdown
---
criado_em: AAAA-MM-DD
atualizado_em: AAAA-MM-DD
---

# Validação final de [Feature Name]

<!-- **Veredito**: APROVADO only with the last round clean (zero Alto/Médio, business all ✅ or ➖) and the Verifier at PASS on HEAD. A single value. -->
**Veredito**: [APROVADO | REPROVADO]
**Intervalo do diff**: `[primeiro-commit]^..HEAD`
**Branch**: `[feature]` · **Base**: `[main]`
**Rodadas**: [N]/5
**Verifier reexecutado**: [sim - validation_vN PASS | não - nenhuma correção]
**Verifiers**: [sub-agentes independentes | orquestrador em modo degradado - sem sub-agentes]
<!-- Only when round 5 did not come out clean and the user decided (sixth round, manual adjustment or accepted risk). Otherwise, delete the line. -->
**Decisão do usuário**: [what was decided, by whom and when]

## Pedido e fontes

- **Pedido do usuário:** [what was requested, faithful to the prompt]
- **Card do Jira:** [`Constitution/jira/<chave>.md` | N/A porque a feature não veio de um card]
- **Spec:** `Plan/[ID_Task]/spec.md` · **Clarify:** [`clarify.md` | N/A] · **Decisões:** [AD-NNN | nenhuma]

## Validação de negócio

<!-- Table of the last round of the business-validator. Status: ✅ Atendido · ⚠️ Parcial · ❌ Não atendido · ➖ Fora do escopo acordado.
     ✅ requires a real file:line; ➖ requires where it was agreed (spec › Out of Scope, CLR-NN, AD-NNN). APROVADO does not coexist with ⚠️ or ❌. -->

| ID | Item pedido | Origem | Status | Implementação | Teste |
| -- | ----------- | ------ | ------ | ------------- | ----- |
| N-01 | [what was requested, in business language] | [card / pedido / spec AUTH-01 / BR-004] | ✅ Atendido | `[src/x.ts:42]` | `[tests/x.spec.ts:10]` - `[expect(r.status).toBe(201)]` |
| N-02 | [item excluded from the scope] | [card] | ➖ Fora do escopo acordado | [spec › Out of Scope] | - |

### Entregue sem ter sido pedido

[Nenhum. | `file:line` - what it is - mantido porque <sustenta o item N-NN> | removido no commit `abc1234`]

## Code review

<!-- One subsection per round of the feature-code-reviewer (maximum 5). Every finding has a resolution:
     Corrigido + commit, or Descartado - <motivo> (a discarded Alto only with "aprovado pelo usuário"). -->

### Rodada 1

**Apontamentos**: Alto [N] · Médio [N] · Baixo [N]

| ID | Nível | Local | Princípio | Resolução | Commit |
| -- | ----- | ----- | --------- | --------- | ------ |
| R1-01 | Alto | `[src/a.ts:12]` | [Bug - empty list not handled] | Corrigido | `[abc1234]` |
| R1-02 | Baixo | `[src/b.ts:8]` | [KISS] | Descartado - [the name follows the module's pattern] | - |

### Rodada 2

**Apontamentos**: Alto 0 · Médio 0 · Baixo 0

Nenhum apontamento.

## Correções

<!-- One commit per fix (findings resolved by the same change go together). This table is the record
     that makes validate_state.py recognize the commit - the approved tasks.md does not gain new tasks. -->

| Commit | Origem | O que mudou | Gate |
| ------ | ------ | ----------- | ---- |
| `[abc1234]` | [R1-01, N-03 | Verifier] | [handles the empty list in the export] | [quick exit 0, 42 testes] |

<!-- No fix: replace the table with "N/A porque nenhuma correção foi necessária." -->

## Resumo

[2-4 sentences: the verdict, what the business validation confirmed, what the code review found and fixed, and what was recorded as a lesson.]
```
