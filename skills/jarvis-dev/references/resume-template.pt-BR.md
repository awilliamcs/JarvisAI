# Resume - templates

Templates for the artifacts written by the Entrega (Resume) stage. Portuguese structure — used when the artifacts' language is Portuguese (`pt`, `pt-BR`...). English structure (the default, for every other language): [resume-template.md](resume-template.md). The gate accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`). Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. The section headings, field labels and structural keywords are checked by `validate_resume.py` - do not rename them (the content follows the artifacts' language).

The three documents have different readers, and **none of them has access to the artifacts of the flow**. That is why all three are self-contained: no pointing to the spec, ADRs, plan, tasks, reports, Constitution or internal IDs - the necessary information is **copied into the document, written out in full**. `validate_resume.py` fails the reference.

| Document | Who reads it | What the reader does **not** have |
| --------- | ------- | -------------------------- |
| `pull-request.md` | Whoever reviews the PR, on GitHub | No artifact of the flow (spec, plan, tasks, reports, Constitution, the `qa-tests.md`) nor its tools |
| `qa-tests.md` | QA or whoever is going to test - the file is **shared** outside the machine of whoever ran the flow | Everything from the flow: it has to be enough, on its own, to test what was developed |
| `decisions.md` | PO, business analyst and the team - to complete the story and review what was decided | Everything from the flow: each row carries the context written out in full |

---

## Template: `pull-request.md`

**Self-contained.** The text goes to GitHub and is read by someone who only has the repository. Never cite:

- documents of the flow: `spec.md`, `clarify.md`, `context.md`, `plan.md`, `tasks.md`, `validation.md`, `final-validation.md`, `qa-tests.md`, `state.md`, `business.md`, `guidelines.md`, `architecture.md`, nor `<artefatos>` paths;
- tools of the flow: Verifier, discrimination sensor, validators and gates (`validate_*.py`, `run_gate.py`), Constitution, jarvis-dev;
- internal IDs: `BR-NN`, `AD-NN`, `CT-NN`, `CLR-NN` and the spec's requirement IDs.

Need a rule, a decision or a criterion? **Write the content** ("pedido acima de R$ 5.000 exige aprovação do gestor" - an order above R$ 5,000 requires the manager's approval), instead of pointing to where it is. The only external reference allowed is the card (key and link). `validate_resume.py` fails any of the citations above outside the changed-files table.

```markdown
---
criado_em: AAAA-MM-DD
atualizado_em: AAAA-MM-DD
task: [ID_Task]
---

# <tipo>(<escopo>): <description in the imperative, lowercase, no trailing period>

**Card:** [KEY with link | N/A porque ... when the feature did not come from a card]
**Branch:** `<feature>` → `<base>`
**Commits:** `<primeiro>^..<último>` ([N] commits - use `<primeiro>^..` to INCLUDE the changes of the first commit; `<primeiro>..<último>` would exclude them)

## What

[2 to 5 sentences: what this PR delivers, from the point of view of whoever uses the system. Start with the result.]

## Why

[The problem or the opportunity that motivated the change, the impact of not doing it and where the request came from (card, incident, business rule). Without repeating the What.]

## Detalhes de negócio

- **Regras de negócio:** [each rule created or changed, written out in full: condition, result and exceptions - one line per rule, no ID]
- **Comportamentos entregues:** [each behavior the PR now guarantees, described by the observable result - one line per behavior, no ID]
- **Impacto para o usuário:** [who notices the change and how]
- **Fora de escopo:** [what was left out on purpose]

## Detalhes técnicos

- **Abordagem:** [how it was solved, in a few lines]
- **Decisões:** [each relevant technical decision: the choice, the discarded alternative and the reason - written out in full, no ID]
- **Contratos de API:** [new/changed endpoints: method, route, change in the request/response, status codes | N/A porque ...]
- **Dados e migrações:** [tables/columns/indexes, is the migration reversible? | N/A porque ...]
- **Configuração:** [new environment variables, feature flags, secrets | N/A porque ...]
- **Dependências:** [added/updated, with the version and the reason | N/A porque ...]
- **Observabilidade:** [new logs, metrics, alerts | N/A porque ...]

## Arquivos alterados

| Arquivo | Status | O que mudou |
| ------- | ------ | ----------- |
| `caminho/do/arquivo.ext` | A / M / D / R | [one line] |

## Testes

- **Automatizados:** [N new / changed tests, per layer]; suíte `[command]` - [X passed, 0 failed]
- **O que os testes cobrem:** [the behaviors and error cases verified, written out in full - one line each]
- **Como testar manualmente:** [2 to 5 steps the reviewer can repeat with the repository alone: how to bring it up, the call or the screen and the expected result | N/A porque ...]

## Riscos e rollback

- **Riscos:** [what can go wrong in production and how to notice it]
- **Rollback:** [is reverting the merge enough? does a migration need to be undone or a flag turned off?]

## Breaking changes

[Nenhuma | what breaks, for whom and what the consumer needs to do]
```

The template does **not** have the sections "Como revisar" nor "Checklist": the gate fails the file that brings them.

## Template: `qa-tests.md`

**Self-contained and shareable.** The file leaves the machine of whoever ran the flow and has to be **sufficient to test what was developed**: whoever tests reads the business rules, sees the contract of each changed endpoint with examples and follows the scenarios step by step, without opening the code and without any other document. Never cite:

- documents of the flow: the spec, the clarify, the plan, the tasks, the validation reports, the `state.md`, the Constitution (`business.md`, `guidelines.md`, `architecture.md`), ADRs, nor `<artefatos>` paths;
- tools of the flow: Verifier, discrimination sensor, validators and gates, jarvis-dev;
- internal IDs: `BR-NN`, `AD-NN`, `ADR-NN`, `CLR-NN` and the spec's requirement IDs. The `CT-NN` belong to this file and stay.

Need a rule, an acceptance criterion, a decision or a piece of environment data that is in one of those places? **Copy the content here**, written out in full. "Conforme a spec" (as per the spec), "ver a BR-012" (see BR-012) or "detalhes no plano" (details in the plan) are of no use to whoever receives the file. The gate fails those citations.

````markdown
---
criado_em: AAAA-MM-DD
atualizado_em: AAAA-MM-DD
task: [ID_Task]
---

# Testes QA - [feature name]

**Card:** [KEY | N/A porque ...]
**Branch / commit:** `<feature>` @ `<hash curto>`
**Interface:** [HTTP | UI | Mensageria | CLI | Job | Biblioteca - one or more, comma-separated]
**Base URL:** [http://localhost:8080 | N/A porque a interface não é HTTP]

> Os testes automatizados já passaram. Este roteiro cobre o que só se confirma com o sistema rodando: o fluxo ponta a ponta, a integração real com banco, filas e serviços, e a regressão dos fluxos vizinhos.

## Regras de negócio

[One paragraph: what the feature does and for whom.]

| Regra | Descrição completa | Exemplo | Cenários |
| ----- | ------------------ | ------- | -------- |
| [short name of the rule] | [the rule written out in full: when it applies, what the system does, limits and values, exceptions and what happens when it is violated (message and status)] | [a concrete case with values: input → result] | CT-01, CT-03 |

**Regras existentes que continuam valendo** (não mudaram, mas o código alterado passa por elas): [list written out in full | N/A porque ...]

## Endpoints alterados

[One summary line: how many new endpoints and how many changed ones. Interface other than HTTP: `N/A porque a interface é <qual>` and describe in "O que a alteração afetou" the screen, the message, the command or the job.]

### POST /api/v1/recurso

- **Situação:** Novo | Alterado | Removido
- **O que mudou:** [new/removed field, new validation, new status, change of behavior - the before and the after when it is Alterado]
- **Autenticação / permissão:** [scheme and required profile]
- **Regras aplicadas:** [names of the rules from the table above]

**Campos do request**

| Campo | Tipo | Obrigatório | Regra / valores aceitos |
| ----- | ---- | ----------- | ----------------------- |
| `campo` | string | Sim | [size, format, enum, rule] |

**Request de exemplo**

```json
{
  "campo": "valor"
}
```

**Response de exemplo - sucesso (`201 Created`)**

```json
{
  "id": "<uuid>",
  "campo": "valor"
}
```

**Response de exemplo - erro (`422 Unprocessable Entity`)**

```json
{
  "codigo": "CAMPO_INVALIDO",
  "mensagem": "..."
}
```

| Status | Quando acontece |
| ------ | --------------- |
| `201` | [condition] |
| `401` / `403` | [condition] |
| `422` | [condition] |

## O que a alteração afetou

| Área / fluxo | Tipo de impacto | Cenários |
| ------------ | --------------- | -------- |
| [e.g.: order creation] | Novo / Alterado / Regressão | CT-01, CT-02 |

## Roteiro de execução

Como conduzir o teste manual, do começo ao fim:

1. **Ferramentas:** [what to use - Postman/Insomnia or `curl`, browser, database client, queue viewer, where to read the logs]
2. **Prepare o ambiente** seguindo "Pré-requisitos", nesta ordem: Ambiente → Autenticação → Massa de dados. [How to confirm the system came up: health check, home screen or expected log.]
3. **Ordem dos cenários:** [the recommended sequence and why - which ones depend on the state left by another, which are independent]
4. **Em cada cenário:** confira a pré-condição, execute os passos na ordem, compare o status e o corpo com o "Resultado esperado" e depois confira os efeitos colaterais indicados (banco, fila, log).
5. **Registre o resultado** no campo "Resultado obtido" do cenário. Em caso de falha, anote: o request enviado, o status e o corpo recebidos, o horário e o trecho do log.
6. **Entre cenários:** [what to restore or recreate so the next one starts in the right state]
7. **Critério de aprovação:** todos os cenários Crítico e Alto passando; [what to do with a failure in Médio/Baixo].
8. **Ao terminar:** execute a "Limpeza".

Tempo estimado: [N minutes]

## Pré-requisitos

### Ambiente

1. [How to bring up the dependencies - e.g.: `docker compose up -d postgres redis`]
2. [Migrations / seed - exact command]
3. [How to bring up the application - exact command, port]
4. [Required environment variables and feature flags, with test values]

### Autenticação

[How to obtain a test credential: user, profile, request to generate the token, header to use | N/A porque ...]

### Massa de dados

[Data that must exist before the scenarios, with the IDs used in the tests. SQL, JSON or API call ready to copy.]

```sql
INSERT INTO ... VALUES (...);
```

## Cenários

### CT-01: [title - behavior verified]

- **Comportamento esperado:** [the criterion written out in full: what the system must do in this situation - no ID]
- **Regra de negócio:** [name of the rule from the "Regras de negócio" table]
- **Prioridade:** Crítico | Alto | Médio | Baixo
- **Tipo:** Caminho feliz | Borda | Erro | Regressão
- **Pré-condição:** [required state, test data used]

**Passos**

1. [Scenario-specific preparation, if any - e.g.: confirm that the record `<id>` has status `PENDENTE`.]
2. Envie a requisição:

   `POST {{baseUrl}}/api/v1/recurso`

   Headers: `Authorization: Bearer <token>`, `Content-Type: application/json`

   ```json
   {
     "campo": "valor"
   }
   ```

   ```bash
   curl -X POST "http://localhost:8080/api/v1/recurso" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"campo":"valor"}'
   ```

3. [What to observe in the response and keep for the next step - e.g.: copy the returned `id`.]
4. [Check of the side effect - e.g.: run `SELECT status FROM recurso WHERE id = '<id>'`.]

**Resultado esperado**

- Status `201 Created`
- Corpo:

  ```json
  {
    "id": "<uuid>",
    "campo": "valor"
  }
  ```

- Efeitos colaterais: [record in the database, published event, e-mail, log - and the exact value expected in each check]

**Resultado obtido:** [ ] Passou  [ ] Falhou - observações:

### CT-02: ...

## Regressão

[Existing flows that touch the changed code and must keep working, each one as a CT-NN scenario above or as a reference to a CT.]

## Limpeza

[How to undo the test data and the state created by the tests.]

## Cobertura

| Comportamento esperado | Regra de negócio | Cenários | Observação |
| ---------------------- | ---------------- | -------- | ---------- |
| [the criterion written out in full, one per row - no ID] | [name of the rule from the "Regras de negócio" table] | CT-01, CT-03 | [or "N/A porque é coberto só por teste automatizado: <motivo>"] |
````

**Cobertura (coverage):** one row for **each** expected behavior of the feature (each acceptance criterion), written out in full; the gate checks that the table has at least as many rows as the feature has requirements, and that every `CT-NN` cited exists.

**Endpoints:** one `### <MÉTODO> <rota>` block for each new, changed or removed endpoint, each with Request de exemplo and Response de exemplo in ```` ```json ```` (endpoint with no input body: write the route and query parameters under "Request de exemplo" and use ```` ```json ```` only in the response). The examples come from the real handler and DTOs, never from guesswork.

**Interface other than HTTP:** `## Endpoints alterados` takes `N/A porque ...`, and the scenario's steps become the concrete equivalent - screen steps with the values typed (UI), the published message with the JSON and the queue/topic (Mensageria), the command and the arguments (CLI), how to trigger the job and with which data (Job). The expected result still needs to be observable and specific.

## Template: `decisions.md`

It lists, in a table, **all the questions asked during the flow** and, highlighted, the **decisions taken for lack of information in the Jira story**. The one who writes it is the orchestrator, from the question log (`python3 <jarvis-root>/scripts/decisions_log.py list <ID_Task> --md` prints the two tables; [resume.md](resume.md) step 5b). The document is shared with people who do not have the artifacts of the flow: the context is written out in full, with no citing of the spec, clarify, ADRs, plan, reports, Constitution nor internal IDs (`CLR-NN`, `AD-NN`, `BR-NN`, requirement IDs) - the card key is allowed.

```markdown
---
criado_em: AAAA-MM-DD
atualizado_em: AAAA-MM-DD
task: [ID_Task]
---

# Decisões - [feature name]

**Card:** [KEY with link | N/A porque ... when the feature did not come from a card]
**Resumo:** [N] decisões por falta de informação na história ([n] respondidas pelo usuário · [n] premissas assumidas) · [N] perguntas do fluxo

## Decisões por falta de informação na história

O que a história não dizia e precisou ser perguntado - ou assumido - para a feature ser especificada e implementada.

| # | Etapa | Contexto | Pergunta | Opções | Recomendação | Decisão tomada |
| - | ----- | -------- | -------- | ------ | ------------ | -------------- |
| 1 | [Specify] | [what the story said or failed to say, and why the doubt changed the implementation] | [the question, as it was asked] | [all the options presented, separated by " · " - or "pergunta aberta"] | [the recommended option and the reason] | [what was decided - and, when it was not the user who answered, *(premissa assumida, sem pergunta)* or *(avanço automático)*] |

## Perguntas do fluxo

As demais perguntas feitas durante a execução: empresa, dimensionamento, aprovação de cada etapa, pular etapa opcional, modo de execução, push, seleção dos documentos.

| # | Etapa | Contexto | Pergunta | Opções | Recomendação | Decisão tomada |
| - | ----- | -------- | -------- | ------ | ------------ | -------------- |
| 1 | [Constitution] | [at which point of the flow the question came up] | [the question] | [the options] | [the recommended one] | [the answer] |
```

Section with no question at all: `N/A porque <motivo>` in place of the table. The columns **Contexto**, **Pergunta**, **Opções**, **Recomendação** and **Decisão tomada** are mandatory on every row, and the gate checks that each table has at least as many rows as there are recorded questions of that kind. A question that carried several embedded decisions becomes one row per decision.
