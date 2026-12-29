# Resume - templates

Templates for the artifacts written by the Entrega (Resume) stage. Portuguese structure — used when the artifacts' language is Portuguese (`pt`, `pt-BR`...). English structure (the default, for every other language): [resume-template.md](resume-template.md). The gate accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`). Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. The section headings, field labels and structural keywords are checked by `validate_resume.py` - do not rename them (the content follows the artifacts' language).

The two documents have different readers, and **none of them has access to the artifacts of the flow**. That is why both are self-contained: no pointing to the spec, ADRs, plan, tasks, reports, Constitution or internal IDs - the necessary information is **copied into the document, written out in full**. `validate_resume.py` fails the reference.

| Document | Who reads it | What the reader does **not** have |
| --------- | ------- | -------------------------- |
| `pull-request.md` | Whoever reviews the PR, on GitHub | No artifact of the flow (spec, plan, tasks, reports, Constitution) nor its tools |
| `decisions.md` | PO, business analyst and the team - to complete the story and review what was decided | Everything from the flow: each row carries the context written out in full |

---

## Template: `pull-request.md`

**Self-contained.** The text goes to GitHub and is read by someone who only has the repository. Never cite:

- documents of the flow: `spec.md`, `clarify.md`, `context.md`, `plan.md`, `tasks.md`, `validation.md`, `final-validation.md`, `state.md`, `business.md`, `guidelines.md`, `architecture.md`, nor `<artefatos>` paths;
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

**Card:** [KEY with link - a GitHub issue as `Refs GH-123` with its link, never `Closes #123` | N/A porque ... when the feature did not come from a card]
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
- **Testes de aceitação:** [N scenarios run against the running project: X passed, 0 failed - one line per scenario, the behavior written out in full | Não executados - reason (the stage does not apply, or who waived it and why)]
- **Como testar manualmente:** [2 to 5 steps the reviewer can repeat with the repository alone: how to bring it up, the call or the screen and the expected result | N/A porque ...]

## Riscos e rollback

- **Riscos:** [what can go wrong in production and how to notice it]
- **Rollback:** [is reverting the merge enough? does a migration need to be undone or a flag turned off?]

## Breaking changes

[Nenhuma | what breaks, for whom and what the consumer needs to do]
```

The template does **not** have the sections "Como revisar" nor "Checklist": the gate fails the file that brings them.

## Template: `decisions.md`

It lists, in a table, **all the questions asked during the flow** and, highlighted, the **decisions taken for lack of information in the Jira story**. The one who writes it is the orchestrator, from the question log (`python3 <jarvis-root>/scripts/decisions_log.py list <ID_Task> --md` prints the two tables; [resume.md](resume.md) step 5b). The document is shared with people who do not have the artifacts of the flow: the context is written out in full, with no citing of the spec, clarify, ADRs, plan, reports, Constitution nor internal IDs (`CLR-NN`, `AD-NN`, `BR-NN`, requirement IDs) - the card key is allowed.

```markdown
---
criado_em: AAAA-MM-DD
atualizado_em: AAAA-MM-DD
task: [ID_Task]
---

# Decisões - [feature name]

**Card:** [KEY with link - a GitHub issue as `Refs GH-123` with its link, never `Closes #123` | N/A porque ... when the feature did not come from a card]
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
