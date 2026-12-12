# jarvis-docs - stages

What each stage of the flow does, in order. `<m>` = `as-is` or `to-be`; every script takes `--company <id> --root <repository>`.

## Packages

The catalog (`<jarvis-root>/scripts/docs_catalog.json`) is the single source of the packages, their sections, the agents that write them and what the gate requires. `python3 <jarvis-root>/scripts/jarvis_docs.py catalog --mode <m> --company <id>` prints it in the configured language.

**As-Is** - what exists, reverse-engineered from the code (evidence required):

| ID | Package | Writer(s) | Groups (from the original list) |
| -- | ------- | --------- | ------------------------------- |
| D1 | Architecture | `system-architect` (+ `architecture-diagram`, `deployment-diagram`) | system overview, C4 context/containers/components, stack, deployment |
| D2 | Codebase and dependencies | `codebase-cartographer` | codebase inventory, dependency map, technical debt (`TD`) |
| D3 | Domain | `domain-analyst` | domain overview, capabilities (`BC`), bounded contexts (`CTX`), domain model, context map, glossary |
| D4 | Business rules catalog | `domain-analyst` | business rules (`BR`) |
| D5 | Functional catalog | `functional-analyst` | feature catalog (`FT`), use cases (`UC`), functional specifications |
| D6 | Flows and states | `functional-analyst` (+ `sequence-diagram`, `state-machine-diagram`) | user journeys, business workflows, sequence diagrams, state machines |
| D7 | Data | `data-cartographer` (+ `er-diagram`) | schema, ER, data dictionary, database dependencies, data access map, data flow |
| D8 | APIs and integrations | `api-contract`, `integration-architect`, `codebase-cartographer` | API inventory, contracts (OpenAPI in assets/), integration map, events (`EV`), message contracts, background jobs (`JOB`) |
| D9 | Security | `security-specialist` (document mode) | authentication, authorization, sensitive data |
| D10 | Non-functional assessment | `codebase-cartographer` | performance baseline, observability, resilience |
| D11 | As-Is quality | `codebase-cartographer`, `test-plan` (regression mode) | testing inventory, regression scenarios (`RS`) |
| D12 | Business rules guide | `domain-analyst` (plain-language mode) | for non-technical readers: how to read it, the business end to end, every rule of D4 explained (`#### BR-NNN` - what, why, when, what happens when not met, example, status), calculations explained step by step, divergences and points of attention. No code: it traces to D4 by the `BR` ID |

**To-Be** - the target and its delivery (design; cites the As-Is IDs):

| ID | Package | Writer(s) | Groups |
| -- | ------- | --------- | ------ |
| T1 | Target architecture | `system-architect` (+ `architecture-diagram`) | target architecture, C4, service decomposition, boundaries (`SVC`), service dependency map |
| T2 | Target domain | `domain-analyst`, `data-cartographer` | updated domain model, updated context map, data ownership matrix |
| T3 | Architecture decisions | `adr` | decision log (`ADR`) + the ADRs, inside the package (never `docs/adr/` of the repository) |
| T4 | Contracts and events | `integration-architect`, `api-contract` (design-first) | event-driven architecture, event schemas (`EV`, AsyncAPI in assets/), integration contracts, API catalog (OpenAPI in assets/) |
| T5 | Migration plan | `migration-strategist` | roadmap in waves (`MW`), strangler fig, data migration, compatibility, rollback, cutover |
| T6 | To-Be quality | `test-plan` (equivalence mode), `system-architect` | testing strategy, regression suite, definition of done, architecture compliance |
| T7 | Operations | `deployment-diagram`, `aws-devops-engineer` / `azure-cloud-engineer` | deployment architecture, CI/CD, observability standards, SLO/SLA |
| T8 | Traceability and status | script: `jarvis_docs.py trace` | migration status per service, traceability matrix As-Is ID → To-Be |
| S1 | Service specification (per service) | `senior-product-owner`, `system-architect`, `domain-analyst`, `api-contract`, `data-cartographer`, `integration-architect`, `security-specialist`, `test-plan` | product requirements, architecture, domain, API, data, integrations, security, testing, implementation tasks (`IT`) |
| S2 | Runbook (per service) | `runbook-writer` | identification, dependencies, deploy/rollback, health checks, alerts, playbooks, escalation |

The per-service packages live in `to-be/services/<service>/`; their front matter carries `service_status` (`planned` → `in-progress` → `delivered`) and `wave` (the `MW` of T5), which feed T8.

## Mode

- **as-is** - the normal first run on an undocumented system.
- **to-be** - needs the As-Is for traceability. Without any As-Is document (`jarvis_docs.py status --mode as-is` exits 1), warn and ask: run the As-Is first (recommended) · continue without traceability (T8 will show 0%). Ask also which part: the target packages (T1-T8), the services (S1/S2 for named services) or both.
- **sync** - [sync.md](sync.md).
- **publish** - Publication stage only, over the approved documents ([publishing.md](publishing.md)).
- **status** - `jarvis_docs.py status --mode <m>` (+ `trace` for to-be); no run, no question.

Record the mode: `decisions_log.py add docs-<m> --stage scope --kind flow ...`.

## Scope

1. `stats.py mark scope`, then `jarvis_docs.py status --mode <m>` - what already exists, its version and staleness. **When it prints `WARNING: the checkout ... does not contain the documented commit`** (the repository is on a branch that diverged from the documented code, or on an older one), ask **one question** before opening the run: *pin the run to the documented commit* (recommended when the request is to complete or explain the existing documentation - e.g. D12 over an approved D4) · *update the documentation to the current branch* (sync of the affected packages first) · *cancel* (the user checks out the right branch). Record the answer.
2. `jarvis_docs.py start --mode <m> [--commit <documented commit>]` (prints the run N, the language and, with `--commit`, `PINNED`) and `stats.py bind docs-<m> --company <id> --root <repository>`. A pinned run reads the code at that commit: `stamp` records it as `source_commit` and hashes the cited files there, the gate checks the evidence there, and every writer's payload carries the `Code version` line - nobody reads the checkout nor checks anything out.
3. **One question**: all the packages (recommended in the first run) · a selection (multi-select by package) · (to-be) which services. Existing approved packages that are not stale are offered as "keep" by default. A selection without D2 (As-Is) re-uses the existing D2 as the inventory - when there is none, or it is stale, D2 goes into the selection. Likewise D12 needs D4: a selection with D12 and without D4 re-uses the existing D4 (approved or not) - when there is none, or it is stale (`status` shows STALE), D4 goes into the selection. Record the answer.
4. A jarvis-dev Constitution of the project, when it exists (`validate_constitution.py --digest plan --company <id>` exits 0), is added to the payloads as one more source.

## Tasks

`stats.py mark tasks`. The documents of the run are its tasks - registered in a file the dashboard follows, never only listed in the chat.

1. `jarvis_docs.py tasks --mode <m> --packages <selected IDs, or all> [--service <s>]...` (one `--service` per service of S1/S2, To-Be) writes `tasks_vN.md` (N = the run) in the company's artifacts, `<artifacts>/<Project>/Plan/docs-<m>/` - next to the run's statistics, not in the documentation directory (it is not a document). One task per document, the ID being the package (`D2`, `T3`, `S1-orders`), grouped in the waves below (the `Phase N` of the file), each with the writer agents, the output path, the sections and two boxes:
   - `[ ]` document opened for writing - checked by `jarvis_docs.py path <ID> --write` (dashboard: **Running**);
   - `[ ]` document written and stamped - checked by `jarvis_docs.py stamp <ID>` (dashboard: **Completed**).
   Never check the boxes by hand: the scripts check them. A package whose document of this run already exists starts with the first box checked; already stamped in this run, with both.
2. Present the list in a short table (task, document, agent(s), wave) and ask **one question**: generate (recommended) · change the selection (back to Scope, then `tasks` again - it keeps the boxes already checked) · adjust. Record the answer (`decisions_log.py add docs-<m> --stage tasks ...`).

**Waves** (the phases of `tasks_vN.md`; independent packages in parallel, one subagent each; in a harness without subagents, sequentially):

| Mode | Wave 1 | Wave 2 | Wave 3 |
| ---- | ------ | ------ | ------ |
| As-Is | D2 (Discovery) | D1, D3, D7, D8, D9, D10, D11 | D4, D5, D6 (need D3's contexts and D7's entities) |
| To-Be | T1, T2 | T3, T4, T5, T6, T7, then S1/S2 per service | T8 (`jarvis_docs.py trace`) |

As-Is has a **wave 4: D12** (Business rules guide) - it explains the rules of D4 and uses the journeys and use cases of D5 and D6, so it runs after them.

## Generation

`stats.py mark generation`. Run the tasks of `tasks_vN.md` wave by wave. For each task: `jarvis_docs.py path <ID> --mode <m> [--service <s>] --write` **before** dispatching the writer → the document path of this run (the skeleton, with the headings in the configured language and a `<!-- fill: ... -->` marker per section, or a copy of the latest version to update) - and the task shows as running on the dashboard.

**Discovery (As-Is, wave 1).** Dispatch `codebase-cartographer` first, alone, for D2. Its output - modules, entry points, routes, tables, jobs, integrations, with `path:line` - is the inventory pasted into every other writer's payload. When D2 is not in the tasks (an approved, not stale D2 is re-used), read it instead. In To-Be, the "discovery" is reading the approved As-Is documents (the IDs and the D2 inventory).

**Payload of each writer** (paste, do not point to files to discover):

```
DOCUMENTATION MODE (jarvis-docs) - package <ID> <title> (<mode>), project <Project>, language <language>
Write ONLY: <absolute path of the document>  (+ PNG/attachments in <its assets/ folder>)
Never write to the repository; never commit. Repository (read-only): <root>
Contract: <skill-dir>/references/writing.md (read it in full)
Sections to fill (keep the headings exactly): <list from the catalog, with evidence/diagram/ids flags>
Inventory (D2): <the D2 inventory or its path>
Other sources: <approved As-Is documents for To-Be; Constitution digest when it exists>
Service: <name> (S1/S2 only) · As-Is IDs to cover: <list> (To-Be)
Code version: <commit> - pinned: read the code with `git -C <root> show <commit>:<path>`, never the working tree; never checkout (only when the run is pinned)
Return: the path written, the IDs defined, open questions, and the diagrams generated.
```

**Payload of D12 (Business rules guide)** - the same, plus: `PLAIN LANGUAGE - readers are not technical`; the **paths** of the latest D3 (glossary), D4 (every `BR` - the rules to explain, with their evidence), D5 (use cases) and D6 (journeys and workflows), which the writer reads in full instead of the code; and the list of the live `BR` IDs of D4 (the gate requires one block per ID). The writer opens the code only to understand a rule or a calculation that D4 states too briefly - never to cite it. In S1 (To-Be), the "Product requirements" writer also receives the path of D12, when it exists.

Writers whose tools are read-only (`system-architect`, `integration-architect`, `security-specialist`, `senior-product-owner`) return the complete document content in the response; the orchestrator writes it to the path - never paraphrasing it. When a package has several writers (D8, S1), one is the **owner** (the first in the catalog) and writes the file; the others return their sections in the response and the owner (or the orchestrator) merges them - never two agents writing the same file at the same time. Diagram agents (`architecture-diagram`, `sequence-diagram`, `state-machine-diagram`, `er-diagram`, `deployment-diagram`) receive the structured description from the writer and the output path `<assets>/<name>.png`, and return only the path.

After each document: `jarvis_docs.py stamp <ID> --mode <m> [--service <s>]` - the task is finished on the dashboard. The Generation ends when every task of `tasks_vN.md` is finished. T8: write the output of `jarvis_docs.py trace` into the T8 document (both sections) and stamp it.

## Verification

`stats.py mark verification`.

1. `validate_docs.py <m> [--package <the generated ones>] --coverage` (As-Is) - red = fix the documents (the writer of the package, or the orchestrator for small fixes) and run again; never remove a section, a citation or an ID to make the gate pass. Coverage warnings (a route, table or job of the code that no document mentions) are fixed or justified in the package that should own them.
2. Dispatch **`docs-verifier`** (internal, read-only) with: the mode, the paths of the generated documents, the repository root, the language. It checks a sample of the claims of each document against the code (and, in To-Be, the As-Is IDs the documents claim to cover) and returns findings High / Medium / Low with `path:line`.
3. Fix every High and Medium finding (or record why not, with the user's approval for a High one), stamp again, re-run the gate. At most **3 rounds**; after that, escalate to the user.

## Approval

`stats.py mark approval`. Present, per package: version (`_vN`), sections, IDs defined, open questions, coverage warnings, verifier result. **One question**: approve all (recommended when the gate is green and no High finding is left) · approve a selection · adjust (what). With the answer: `jarvis_docs.py approve <IDs|all> --mode <m> --by "<user name or 'user'>"` and record the decision. Adjust → back to Generation for those packages (same run: the `--write` path is the same `_vN` file).

## Publication

`stats.py mark publication`. [publishing.md](publishing.md). Then close: `jarvis_docs.py finish --mode <m>` and `stats.py mark end`. Final message: the document folder, the published location (pages or folder), the repository copy (when configured) and the open questions that remain.

## Resuming

A new invocation in the same mode resumes the open run (`jarvis_docs.py start` says `Resumed run N`): read `jarvis_docs.py status --mode <m>` and the `questions.jsonl` of `docs-<m>`, propose the next step and wait for the confirmation.
