# jarvis-docs - writing contract

Every agent that writes a jarvis-docs document follows this contract (it is the "documentation mode" of the agents). The gate (`validate_docs.py`) checks the mechanical part; the `docs-verifier` checks the truth.

## Where

- Write **only** the document path you received (`<docs.dir>/.../<mode>/<slug>_vN.md`, or `services/<service>/...` for S1/S2) and files inside its `assets/` folder. Never the repository: no `docs/`, no `README`, no ADR folder, no OpenAPI file in the repo, no commit. The repository is read-only.
- Diagrams: PNG in `assets/`, referenced with a path relative to the document: `![C4 - Containers](assets/c4-containers.png)`. Attached contracts (OpenAPI, AsyncAPI, JSON Schema) also go to `assets/` and are linked: `[openapi.yaml](assets/openapi.yaml)`.

## Structure

- The file already has the front matter and the headings, in the configured language. **Keep the front matter** (only the scripts change it; S1/S2 writers may set `service_status` and `wave`) and **keep every `## ` heading exactly** - you may add a suffix (`## C4 - Containers (level 2)`) and `### ` subsections.
- Replace every `<!-- fill: ... -->` marker with the content; none may remain.
- A section that does not apply: one line `N/A because <reason>` (Portuguese structure: `N/A porque <motivo>`). Never leave a section empty.
- Language: everything in the configured language (headings, tables, text). Code identifiers, paths and IDs stay as they are.

## Evidence (As-Is)

- **Pinned run** (the payload has `Code version: <commit>`): read the code only with `git -C <root> show <commit>:<path>` - the checkout is another branch; the `path:line` citations refer to that commit (the gate checks them there). Never checkout.
- Every fact comes from the code and cites it: `` `src/Orders/OrderService.cs:142` `` or a range `` `src/Orders/OrderService.cs:142-180` ``, the path **relative to the repository root**, with `/`. The gate opens each cited file and checks the line.
- Each section marked with evidence in the catalog needs at least one citation (or `N/A because ...`).
- **Never invent.** What you inferred (a name, an intention, a rule spread over several places) is written as an inference: "Inferred from `a.cs:10` and `b.cs:42`: ...". What you could not find is an open question in a final `## Open questions` section (`## Perguntas em aberto`), never a guess.
- Configuration, secrets and personal data: describe them (the name of the setting, the kind of data), **never copy a value** (connection strings, keys, tokens, real customer data).
- **Exception: plain-language packages (D12).** They cite no code: each fact traces to the ID of the technical package it explains (`BR-012` of D4), which carries the evidence. "Never invent" still holds - see [Plain language (D12)](#plain-language-d12).

## IDs

- Tables that define items have the ID in the **first column**: `| BR-001 | ... |`. Format `PREFIX-NNN` (3 digits or more), the prefix of the section in the catalog (`TD`, `BC`, `CTX`, `BR`, `FT`, `UC`, `EV`, `JOB`, `RS`, `SVC`, `ADR`, `MW`, `IT`).
- Unique within the mode. When updating a document, **keep the existing IDs** - append new ones after the highest number; an item that disappeared keeps its row, marked removed (and why). Never renumber.
- To-Be documents **cite** the As-Is IDs they cover (`covers BR-004, UC-012`) - this is what the traceability matrix (T8) counts. Every relevant As-Is rule, use case, event and job should be covered by some To-Be document or explicitly marked as dropped (with the reason) in T5.

## Writing

- Start each section with the answer (one or two sentences), then the table or list. Tables over prose for inventories.
- Plain and decisive; no filler, no marketing, no "this document describes".
- Each document stands alone: whoever opens it in Confluence or in a folder has no access to the flow - no references to the run, the agents, the dashboard, the publication or the tools.
- Cross-references between packages by title and ID ("see Business rules catalog, BR-004"), not by file name.

## Plain language (D12)

D12 (Business rules guide) is read by business, product, QA and operations people who never open the code nor D4. It is the same rules as D4, explained - not a copy of the table.

- **No technical content** - the gate refuses it: no code nor inline code, no file paths or `path:line`, no field, class or table names (`interest_rate`, `CreditSimulation`), no routes (`POST /...`), no HTTP status codes, no names of queues, libraries or settings. Say what they mean: "the interest rate", "the simulation is refused", "the partner system", "the price service". The IDs (`BR-012`, `UC-004`) are the only codes allowed, written without backticks.
- **Every rule of D4, one block each**, under a business theme: `### <theme>` then `#### BR-NNN - <name in business language>`, with the labels in bold, in the configured language (Portuguese structure: **O que diz a regra**, **Por que existe**, **Quando se aplica**, **O que acontece quando não é atendida**, **Exemplo**, **Situação**; English: **What the rule says**, **Why it exists**, **When it applies**, **What happens when it is not met**, **Example**, **Status**), plus **Exceções** / **Exceptions** and **Regras relacionadas** / **Related rules** when there are. The gate checks that no live `BR` of D4 is missing, that there is none D4 does not define, and that every block has the six required labels.
  - *What the rule says*: the rule in full sentences, with its limits and values in business units ("at least 1 instalment", "the grace period must be longer than the payout period to the distributor") - every condition D4 lists, not a summary.
  - *Why it exists*: the business purpose. When no source says it (code comment, business document, Constitution), write it as an inference ("Inferred: ...") or ask it under "Open questions" - never present a guess as a fact.
  - *When it applies*: the moment of the process (registering a condition, simulating, validating a simulation) and who triggers it.
  - *What happens when it is not met*: in business terms - refused (and what the user is told), adjusted, warned, blocked, or the process continues with a default.
  - *Example*: one case that passes and one that does not, with illustrative numbers that obey the rule exactly as the code does (boundaries included); marked as illustrative, never real customer data.
  - *Status*: in force · revoked in the business documents but still active in the system · not implemented · implemented differently from the business documents (and how).
- **Calculations**: each one step by step in words, with a worked example from the input to the result (rounding included), in the order the system computes it.
- **Divergences**: what the reader must know before deciding - with the rules involved and the risk of each.
- Short sentences, active voice, the business words of the glossary (D3); define a term the first time it appears. Tables only for summaries (the terms, the rules per theme), never instead of the explanations.

## Section guide per package

The `hint` of each section (the text of its fill marker; `jarvis_docs.py catalog --json`) says what goes in it. Additionally:

- **D1 C4 sections**: the writer (`system-architect`) produces the C4 as a structured list (elements, relationships, technology) and `architecture-diagram` draws the PNG from it (C4 mode); the list stays in the section under the image.
- **D7**: tables and columns from DDL/migrations/ORM mappings with `path:line`; the data dictionary explains the business meaning of each column that is not obvious; the data access map says which module reads/writes which table.
- **D8**: one row per endpoint (method, route, handler `path:line`, auth); the OpenAPI goes to `assets/openapi.yaml` (generated by `api-contract` from the code); events and jobs with producer/consumer/schedule.
- **D9**: describe the mechanisms and where they are; findings of risk go to D2 Technical debt (`TD`) with severity - this is documentation, not an audit report.
- **T3**: one ADR per decision inside the package (`### ADR-001 - <title>` with context, options, decision, consequences) and the log table at the top.
- **T5**: waves (`MW-NNN`) with the services, the As-Is IDs moved, entry/exit criteria; strangler routing; data migration per table; rollback and cutover per wave.
- **D12**: see [Plain language (D12)](#plain-language-d12).
- **S1**: "Product requirements" is the PRD of the service: besides the requirements, it explains in business language every rule (`BR-NNN`) the service enforces - what it says, when it applies, what happens when it is not met, an example and what changes from the As-Is - taking D12 as the base when it exists (not just the list of IDs). One file per service; "Implementation tasks" (`IT-NNN`) are the units a developer (or jarvis-dev, or a Jira issue) picks up - each with the As-Is IDs it covers and its acceptance criteria.
- **S2**: from the `runbook` structure: owner, dependencies, deploy and rollback, health checks and dashboards, alerts and what they mean, recovery playbooks, escalation.
