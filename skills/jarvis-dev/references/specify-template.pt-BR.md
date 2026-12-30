# Specify - templates

Templates for the artifacts written by the Specify phase. Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. Portuguese structure — used when the artifacts' language is Portuguese (`pt`, `pt-BR`...). English structure (the default): [specify-template.md](specify-template.md). The gate (`validate_spec.py`) accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`).

---

## Template: `<artefatos>/Plan/[ID_Task]/spec.md`

```markdown
# Especificação de [Feature Name]

## Problem Statement

[Describe the problem in 2-3 sentences. What pain are we solving? Why now?]

## Objetivos

- [ ] [Primary goal with a measurable outcome]
- [ ] [Secondary goal with a measurable outcome]

## Out of Scope

Explicitamente excluído. Documentado para evitar scope creep.

| Feature     | Motivo              |
| ----------- | ------------------- |
| [Feature X] | [Why excluded]      |
| [Feature Y] | [Why excluded]      |

---

## Assumptions & Open Questions

Toda ambiguidade é resolvida ou registrada aqui - nada fica silenciosamente obscuro. Premissas vindas do Clarify levam o ID `CLR-NN` no texto (ex.: `Lista vazia mostra CTA (CLR-02)`).

| Premissa / decisão | Chosen default   | Rationale      | Confirmado? |
| ------------------ | ---------------- | -------------- | ----------- |
| [ambiguity]        | [what we will do] | [why]         | [s/n]       |

**Open questions:** none - todas resolvidas ou registradas acima (obrigatório antes de a spec ser confirmada).

---

## User Stories

### P1: [Story Title] ⭐ MVP

**História de Usuário**: Como [role], eu quero [capability] para que [benefit].

**Por que P1**: [Why this is critical for the MVP]

**Acceptance Criteria** (cada linha é um padrão EARS):

1. WHEN [user action/event] THEN system SHALL [expected behavior]  <!-- event-driven -->
2. IF [invalid input / failure] THEN system SHALL [proper handling]  <!-- unwanted-behavior -->
3. WHILE [current state] system SHALL [behavior during that state]  <!-- state-driven -->
4. The system SHALL [always-on invariant]  <!-- ubiquitous -->

**Teste Independente**: [How to verify that this story works on its own - e.g.: "Can be demonstrated by doing X and seeing Y"]

---

### P2: [Story Title]

**História de Usuário**: Como [role], eu quero [capability] para que [benefit].

**Por que P2**: [Why this is not MVP but is important]

**Acceptance Criteria**:

1. WHEN [event] THEN system SHALL [behavior]
2. WHEN [event] THEN system SHALL [behavior]

**Teste Independente**: [How to verify]

---

### P3: [Story Title]

**História de Usuário**: Como [role], eu quero [capability] para que [benefit].

**Por que P3**: [Why this is nice to have]

**Acceptance Criteria**:

1. WHEN [event] THEN system SHALL [behavior]

---

## Casos de Borda

Casos de borda geralmente são critérios de comportamento indesejado (IF/THEN) ou de limite (WHEN):

- IF [error scenario] THEN system SHALL [proper handling]
- IF [unexpected input] THEN system SHALL [validation response]
- WHEN [boundary condition] THEN system SHALL [behavior]

---

## Requirement Traceability

Cada requisito recebe um ID único para rastreamento ao longo de plano, tarefas e validação.

| Requirement ID | História    | Fase   | Status  |
| -------------- | ----------- | ------ | ------- |
| [FEAT]-01      | P1: [Story] | Plan   | Pending |
| [FEAT]-02      | P1: [Story] | Plan   | Pending |
| [FEAT]-03      | P2: [Story] | -      | Pending |

**Formato do ID:** `[CATEGORY]-[NUMBER]` (ex.: `AUTH-01`, `CART-03`, `NOTIF-02`)

**Valores de status:** Pending → In Plan → In Tasks → Implementing → Verified

**Cobertura:** X no total, Y mapeados para tarefas, Z não mapeados ⚠️

---

## Critérios de Sucesso

Como saberemos que a feature é bem-sucedida:

- [ ] [Measurable outcome - e.g.: "The user can complete X in < 2 minutes"]
- [ ] [Measurable outcome - e.g.: "Zero errors in scenario Y"]
```

---

## Template: `<artefatos>/Plan/[ID_Task]/clarify.md`

```markdown
# Clarify de [Feature Name]

**Spec:** `<artefatos>/Plan/[ID_Task]/spec.md`
**Escopo:** [Médio | Grande | Complexo]
**Executado em:** [AAAA-MM-DD]

Passada estruturada para remover ambiguidade. Cada resposta está registrada na spec.

**Status:** `Resolvido` (virou critério na spec) · `Premissa` (default em Assumptions da spec) · `N/A` (não se aplica, com justificativa)

---

## Casos de Borda

| ID     | Pergunta / cenário        | Resposta                    | Registrado na spec | Status    |
| ------ | ------------------------- | --------------------------- | ------------------ | --------- |
| CLR-01 | [e.g.: name with 256 chars] | [e.g.: rejects with 422]  | [e.g.: USER-04]    | Resolvido |

## Estados Vazios

| ID     | Pergunta / cenário           | Resposta                              | Registrado na spec | Status   |
| ------ | ---------------------------- | ------------------------------------- | ------------------ | -------- |
| CLR-02 | [e.g.: list with no orders]  | [e.g.: "Nenhum pedido" message + CTA] | [e.g.: Assumptions] | Premissa |

## Tratamento de Erros

| ID     | Pergunta / cenário              | Resposta                           | Registrado na spec | Status    |
| ------ | ------------------------------- | ---------------------------------- | ------------------ | --------- |
| CLR-03 | [e.g.: gateway down]            | [e.g.: 503 + retry in 30s]         | [e.g.: PAY-05]     | Resolvido |

## Decisões de Desenvolvimento

As decisões de implementação que o desenvolvimento pararia para perguntar: fronteira de escopo, dependência nova, testes existentes em conflito com o novo comportamento, mudança de contrato / API, migração de dados, como testar. O Execute aplica o que está aqui em vez de perguntar.

| ID     | Pergunta / cenário                                          | Resposta                                          | Registrado na spec  | Status    |
| ------ | ----------------------------------------------------------- | ------------------------------------------------- | ------------------- | --------- |
| CLR-04 | [ex.: a exportação precisa gerar CSV: biblioteca nova?]     | [ex.: biblioteca padrão, sem dependência nova]    | [ex.: Assumptions]  | Premissa  |
| CLR-05 | [ex.: `test_total_rounds` espera o arredondamento antigo]   | [ex.: vale a regra nova; esse teste é atualizado] | [ex.: ORD-03]       | Resolvido |

<!-- Category with no items: replace the table with "N/A porque [reason]". -->

---

## Dimensões Implícitas

| Dimensão                                     | Resolução                               |
| -------------------------------------------- | --------------------------------------- |
| Validação de entrada e limites               | [Requirement ID / CLR-NN / N/A porque ...] |
| Estados de falha / falha parcial             | [...]                                   |
| Idempotência / retry / tratamento de duplicatas | [...]                                |
| Fronteiras de autenticação e rate limits     | [...]                                   |
| Concorrência / ordenação                     | [...]                                   |
| Ciclo de vida / expiração de dados           | [...]                                   |
| Observabilidade                              | [...]                                   |
| Falha de dependência externa                 | [...]                                   |
| Integridade de transições de estado          | [...]                                   |

<!-- Médio (Medium) scope: list only the ones present and add the line "Demais dimensões N/A para este escopo." -->

---

## Checkpoint do Desenvolvedor

- **Status:** Pendente
- **Verificado por:** [name | avanço automático autorizado pelo usuário ("<trecho literal do prompt>")]
- **Data:** [AAAA-MM-DD]
- **Observações:** [adjustments requested in the review, or "nenhuma"]
```
