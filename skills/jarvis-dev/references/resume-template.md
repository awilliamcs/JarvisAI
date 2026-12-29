# Resume - templates

Templates for the artifacts written by the Entrega (Resume) stage. English structure — used when the artifacts' language is not Portuguese (the default). Portuguese structure: [resume-template.pt-BR.md](resume-template.pt-BR.md). The gate accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`). Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. The section headings, field labels and structural keywords are checked by `validate_resume.py` - do not rename them (the content follows the artifacts' language).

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

Need a rule, a decision or a criterion? **Write the content** ("an order above R$ 5,000 requires the manager's approval"), instead of pointing to where it is. The only external reference allowed is the card (key and link). `validate_resume.py` fails any of the citations above outside the changed-files table.

```markdown
---
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
task: [ID_Task]
---

# <type>(<scope>): <description in the imperative, lowercase, no trailing period>

**Card:** [KEY with link - a GitHub issue as `Refs GH-123` with its link, never `Closes #123` | N/A because ... when the feature did not come from a card]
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
- **Acceptance tests:** [N scenarios run against the running project: X passed, 0 failed - one line per scenario, the behavior written out in full | Not run - reason (the stage does not apply, or who waived it and why)]
- **How to test manually:** [2 to 5 steps the reviewer can repeat with the repository alone: how to bring it up, the call or the screen and the expected result | N/A because ...]

## Risks and rollback

- **Risks:** [what can go wrong in production and how to notice it]
- **Rollback:** [is reverting the merge enough? does a migration need to be undone or a flag turned off?]

## Breaking changes

[None | what breaks, for whom and what the consumer needs to do]
```

The template does **not** have the sections "How to review" nor "Checklist" ("Como revisar" in a Portuguese document): the gate fails the file that brings them.

## Template: `decisions.md`

It lists, in a table, **all the questions asked during the flow** and, highlighted, the **decisions taken for lack of information in the Jira story**. The one who writes it is the orchestrator, from the question log (`python3 <jarvis-root>/scripts/decisions_log.py list <ID_Task> --md --company <id>` prints the two tables in the artifacts' language; [resume.md](resume.md) step 5b). The document is shared with people who do not have the artifacts of the flow: the context is written out in full, with no citing of the spec, clarify, ADRs, plan, reports, Constitution nor internal IDs (`CLR-NN`, `AD-NN`, `BR-NN`, requirement IDs) - the card key is allowed.

```markdown
---
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
task: [ID_Task]
---

# Decisions - [feature name]

**Card:** [KEY with link - a GitHub issue as `Refs GH-123` with its link, never `Closes #123` | N/A because ... when the feature did not come from a card]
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
