# Resume - templates

Templates for the artifacts written by the Entrega (Resume) stage. English structure — used when the artifacts' language is not Portuguese (the default). Portuguese structure: [resume-template.pt-BR.md](resume-template.pt-BR.md). The gate accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`). Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. The section headings, field labels and structural keywords are checked by `validate_resume.py` - do not rename them (the content follows the artifacts' language).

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

Need a rule, a decision or a criterion? **Write the content** ("an order above R$ 5,000 requires the manager's approval"), instead of pointing to where it is. The only external reference allowed is the card (key and link). `validate_resume.py` fails any of the citations above outside the changed-files table.

```markdown
---
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
task: [ID_Task]
---

# <type>(<scope>): <description in the imperative, lowercase, no trailing period>

**Card:** [KEY with link | N/A because ... when the feature did not come from a card]
**Branch:** `<feature>` → `<base>`
**Commits:** `<first>^..<last>` ([N] commits - use `<first>^..` to INCLUDE the changes of the first commit; `<first>..<last>` would exclude them)

## What

[2 to 5 sentences: what this PR delivers, from the point of view of whoever uses the system. Start with the result.]

## Why

[The problem or the opportunity that motivated the change, the impact of not doing it and where the request came from (card, incident, business rule). Without repeating the What.]

## Business details

- **Business rules:** [each rule created or changed, written out in full: condition, result and exceptions - one line per rule, no ID]
- **Delivered behaviors:** [each behavior the PR now guarantees, described by the observable result - one line per behavior, no ID]
- **User impact:** [who notices the change and how]
- **Out of scope:** [what was left out on purpose]

## Technical details

- **Approach:** [how it was solved, in a few lines]
- **Decisions:** [each relevant technical decision: the choice, the discarded alternative and the reason - written out in full, no ID]
- **API contracts:** [new/changed endpoints: method, route, change in the request/response, status codes | N/A because ...]
- **Data and migrations:** [tables/columns/indexes, is the migration reversible? | N/A because ...]
- **Configuration:** [new environment variables, feature flags, secrets | N/A because ...]
- **Dependencies:** [added/updated, with the version and the reason | N/A because ...]
- **Observability:** [new logs, metrics, alerts | N/A because ...]

## Changed files

| File | Status | What changed |
| ---- | ------ | ------------ |
| `caminho/do/arquivo.ext` | A / M / D / R | [one line] |

## Tests

- **Automated:** [N new / changed tests, per layer]; suite `[command]` - [X passed, 0 failed]
- **What the tests cover:** [the behaviors and error cases verified, written out in full - one line each]
- **How to test manually:** [2 to 5 steps the reviewer can repeat with the repository alone: how to bring it up, the call or the screen and the expected result | N/A because ...]

## Risks and rollback

- **Risks:** [what can go wrong in production and how to notice it]
- **Rollback:** [is reverting the merge enough? does a migration need to be undone or a flag turned off?]

## Breaking changes

[None | what breaks, for whom and what the consumer needs to do]
```

The template does **not** have the sections "How to review" nor "Checklist" ("Como revisar" in a Portuguese document): the gate fails the file that brings them.

## Template: `qa-tests.md`

**Self-contained and shareable.** The file leaves the machine of whoever ran the flow and has to be **sufficient to test what was developed**: whoever tests reads the business rules, sees the contract of each changed endpoint with examples and follows the scenarios step by step, without opening the code and without any other document. Never cite:

- documents of the flow: the spec, the clarify, the plan, the tasks, the validation reports, the `state.md`, the Constitution (`business.md`, `guidelines.md`, `architecture.md`), ADRs, nor `<artefatos>` paths;
- tools of the flow: Verifier, discrimination sensor, validators and gates, jarvis-dev;
- internal IDs: `BR-NN`, `AD-NN`, `ADR-NN`, `CLR-NN` and the spec's requirement IDs. The `CT-NN` belong to this file and stay.

Need a rule, an acceptance criterion, a decision or a piece of environment data that is in one of those places? **Copy the content here**, written out in full. "As per the spec", "see BR-012" or "details in the plan" are of no use to whoever receives the file. The gate fails those citations.

````markdown
---
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
task: [ID_Task]
---

# QA tests - [feature name]

**Card:** [KEY | N/A because ...]
**Branch / commit:** `<feature>` @ `<short hash>`
**Interface:** [HTTP | UI | Messaging | CLI | Job | Library - one or more, comma-separated]
**Base URL:** [http://localhost:8080 | N/A because the interface is not HTTP]

> The automated tests have already passed. This guide covers what can only be confirmed with the system running: the end-to-end flow, the real integration with database, queues and services, and the regression of the neighboring flows.

## Business rules

[One paragraph: what the feature does and for whom.]

| Rule | Full description | Example | Scenarios |
| ---- | ---------------- | ------- | --------- |
| [short name of the rule] | [the rule written out in full: when it applies, what the system does, limits and values, exceptions and what happens when it is violated (message and status)] | [a concrete case with values: input → result] | CT-01, CT-03 |

**Existing rules that still apply** (they did not change, but the changed code goes through them): [list written out in full | N/A because ...]

## Changed endpoints

[One summary line: how many new endpoints and how many changed ones. Interface other than HTTP: `N/A because the interface is <which>` and describe in "What the change affected" the screen, the message, the command or the job.]

### POST /api/v1/recurso

- **Status:** New | Changed | Removed
- **What changed:** [new/removed field, new validation, new status, change of behavior - the before and the after when it is Changed]
- **Authentication / permission:** [scheme and required profile]
- **Rules applied:** [names of the rules from the table above]

**Request fields**

| Field | Type | Required | Rule / accepted values |
| ----- | ---- | -------- | ---------------------- |
| `campo` | string | Yes | [size, format, enum, rule] |

**Example request**

```json
{
  "campo": "valor"
}
```

**Example response - success (`201 Created`)**

```json
{
  "id": "<uuid>",
  "campo": "valor"
}
```

**Example response - error (`422 Unprocessable Entity`)**

```json
{
  "codigo": "CAMPO_INVALIDO",
  "mensagem": "..."
}
```

| Status | When it happens |
| ------ | --------------- |
| `201` | [condition] |
| `401` / `403` | [condition] |
| `422` | [condition] |

## What the change affected

| Area / flow | Impact type | Scenarios |
| ----------- | ----------- | --------- |
| [e.g.: order creation] | New / Changed / Regression | CT-01, CT-02 |

## Execution guide

How to conduct the manual test, from beginning to end:

1. **Tools:** [what to use - Postman/Insomnia or `curl`, browser, database client, queue viewer, where to read the logs]
2. **Prepare the environment** following "Prerequisites", in this order: Environment → Authentication → Test data. [How to confirm the system came up: health check, home screen or expected log.]
3. **Scenario order:** [the recommended sequence and why - which ones depend on the state left by another, which are independent]
4. **In each scenario:** check the precondition, run the steps in order, compare the status and the body with the "Expected result" and then check the indicated side effects (database, queue, log).
5. **Record the result** in the scenario's "Actual result" field. On a failure, note: the request sent, the status and the body received, the time and the log excerpt.
6. **Between scenarios:** [what to restore or recreate so the next one starts in the right state]
7. **Approval criterion:** all the Critical and High scenarios passing; [what to do with a failure in Medium/Low].
8. **When finished:** run the "Cleanup".

Estimated time: [N minutes]

## Prerequisites

### Environment

1. [How to bring up the dependencies - e.g.: `docker compose up -d postgres redis`]
2. [Migrations / seed - exact command]
3. [How to bring up the application - exact command, port]
4. [Required environment variables and feature flags, with test values]

### Authentication

[How to obtain a test credential: user, profile, request to generate the token, header to use | N/A because ...]

### Test data

[Data that must exist before the scenarios, with the IDs used in the tests. SQL, JSON or API call ready to copy.]

```sql
INSERT INTO ... VALUES (...);
```

## Scenarios

### CT-01: [title - behavior verified]

- **Expected behavior:** [the criterion written out in full: what the system must do in this situation - no ID]
- **Business rule:** [name of the rule from the "Business rules" table]
- **Priority:** Critical | High | Medium | Low
- **Type:** Happy path | Edge | Error | Regression
- **Precondition:** [required state, test data used]

**Steps**

1. [Scenario-specific preparation, if any - e.g.: confirm that the record `<id>` has status `PENDENTE`.]
2. Send the request:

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

**Expected result**

- Status `201 Created`
- Body:

  ```json
  {
    "id": "<uuid>",
    "campo": "valor"
  }
  ```

- Side effects: [record in the database, published event, e-mail, log - and the exact value expected in each check]

**Actual result:** [ ] Passed  [ ] Failed - notes:

### CT-02: ...

## Regression

[Existing flows that touch the changed code and must keep working, each one as a CT-NN scenario above or as a reference to a CT.]

## Cleanup

[How to undo the test data and the state created by the tests.]

## Coverage

| Expected behavior | Business rule | Scenarios | Note |
| ----------------- | ------------- | --------- | ---- |
| [the criterion written out in full, one per row - no ID] | [name of the rule from the "Business rules" table] | CT-01, CT-03 | [or "N/A because it is covered only by an automated test: <reason>"] |
````

**Coverage:** one row for **each** expected behavior of the feature (each acceptance criterion), written out in full; the gate checks that the table has at least as many rows as the feature has requirements, and that every `CT-NN` cited exists.

**Endpoints:** one `### <METHOD> <route>` block for each new, changed or removed endpoint, each with Example request and Example response in ```` ```json ```` (endpoint with no input body: write the route and query parameters under "Example request" and use ```` ```json ```` only in the response). The examples come from the real handler and DTOs, never from guesswork.

**Interface other than HTTP:** `## Changed endpoints` takes `N/A because ...`, and the scenario's steps become the concrete equivalent - screen steps with the values typed (UI), the published message with the JSON and the queue/topic (Messaging), the command and the arguments (CLI), how to trigger the job and with which data (Job). The expected result still needs to be observable and specific.

## Template: `decisions.md`

It lists, in a table, **all the questions asked during the flow** and, highlighted, the **decisions taken for lack of information in the Jira story**. The one who writes it is the orchestrator, from the question log (`python3 <jarvis-root>/scripts/decisions_log.py list <ID_Task> --md --company <id>` prints the two tables in the artifacts' language; [resume.md](resume.md) step 5b). The document is shared with people who do not have the artifacts of the flow: the context is written out in full, with no citing of the spec, clarify, ADRs, plan, reports, Constitution nor internal IDs (`CLR-NN`, `AD-NN`, `BR-NN`, requirement IDs) - the card key is allowed.

```markdown
---
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
task: [ID_Task]
---

# Decisions - [feature name]

**Card:** [KEY with link | N/A because ... when the feature did not come from a card]
**Summary:** [N] decisions for lack of information in the story ([n] answered by the user · [n] assumptions made) · [N] flow questions

## Decisions for lack of information in the story

What the story did not say and had to be asked - or assumed - for the feature to be specified and implemented.

| # | Stage | Context | Question | Options | Recommendation | Decision taken |
| - | ----- | ------- | -------- | ------- | -------------- | -------------- |
| 1 | [Specify] | [what the story said or failed to say, and why the doubt changed the implementation] | [the question, as it was asked] | [all the options presented, separated by " · " - or "open question"] | [the recommended option and the reason] | [what was decided - and, when it was not the user who answered, *(assumption made, no question asked)* or *(automatic advance)*] |

## Flow questions

The other questions asked during the run: company, sizing, approval of each stage, skipping an optional stage, execution mode, push, selection of the documents.

| # | Stage | Context | Question | Options | Recommendation | Decision taken |
| - | ----- | ------- | -------- | ------- | -------------- | -------------- |
| 1 | [Constitution] | [at which point of the flow the question came up] | [the question] | [the options] | [the recommended one] | [the answer] |
```

Section with no question at all: `N/A because <reason>` in place of the table. The columns **Context**, **Question**, **Options**, **Recommendation** and **Decision taken** are mandatory on every row, and the gate checks that each table has at least as many rows as there are recorded questions of that kind. A question that carried several embedded decisions becomes one row per decision.
