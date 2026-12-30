# Plan (Technical Blueprint)

**Goal**: Define HOW to build. Translate the intent of the spec into a viable technical approach: architecture decisions, components, data models, API contracts, dependencies and what to reuse.

**Checkpoint**: Architectural Review (the `## Architectural Review` section of `plan.md`) - the approach is sound and avoids known risks before it becomes tasks. See [step 8](#8-checkpoint-architectural-review).

**Optional phase - skipped only with confirmation.** When the change is straightforward (no architectural decisions, no new patterns, no interactions between components to plan), propose skipping the Plan: say why it is not needed and ask. Only skip with the user's "yes" (or in the automatic advance mode they requested, announcing the skip in one line). With the Plan skipped, the entry gate of the [Tasks](tasks.md) is `validate_spec.py --checkpoint`, and `tasks.md` records `**Plan**: N/A - Plan skipped with the user's confirmation: <reason>`.

**Structure names:** the section, field and status names cited here are the English structure of [plan-template.md](plan-template.md). When the artifacts' language is Portuguese, use the Portuguese names of [plan-template.pt-BR.md](plan-template.pt-BR.md) (`Revisão Arquitetural`, `Riscos e Preocupações`, `Revisado por`, `Aprovado`...); `validate_plan.py` accepts both.

## Process

### 1. Load the Context

**Constitution first:** read the phase digest - `python3 <jarvis-root>/scripts/validate_constitution.py --digest plan --company <id>` (the whole `architecture.md` + principles, code/API standards and versioning from `guidelines.md`; [constitution.md](constitution.md); add `--area <pasta>[,<pasta>]` with the folders of the files the spec and the card point to, and the component and folder sections of `architecture.md` keep only that area, the rest listed by name). The plan stays inside the tech stack, the architectural style, the NFRs and the list of allowed dependencies. If the best solution requires something outside the Constitution (a new dependency, another pattern, another technology), stop and propose an amendment to the user. Never plan against the Constitution in silence.

**Specify checkpoint:** before planning, `python3 <jarvis-root>/scripts/validate_spec.py <feature> --checkpoint` must pass (the developer approved `clarify.md`). If it fails, go back to the [Specify](specify.md) - do not plan on top of a spec with unverified ambiguity.

Read `<artefatos>/Plan/[ID_Task]/spec.md` before planning. If `<artefatos>/Plan/[ID_Task]/context.md` exists, load it too - it contains implementation decisions that constrain the plan (layout choices, behavior preferences, interaction patterns). The decisions marked as "Agent's Discretion" are up to you. If the feature came from a Jira card, open the **Code enrichment** section of the card - `python3 <jarvis-root>/scripts/validate_jira.py <CHAVE> --section "Code enrichment" --company <id> --root <repositório>` (only that section, not the file) - the files, patterns and risks already mapped there are the starting point of the reuse analysis and of the concerns (do not redo the scan from scratch).

**Mandatory: read the project's decisions now** (`python3 <jarvis-root>/scripts/state_memory.py decision list --company <id>`; the entries in full are in `<artefatos>/state.md` › `## Decisions`). This MUST happen before any architectural choice. Every `active` `AD-NNN` entry is a project-level constraint that this plan must conform to. If a decision from a previous feature conflicts with what is best for this feature, you have two options - both require an explicit choice:

1. **Conform** - Plan within the active constraint.
2. **Supersede** - Record a new decision with `state_memory.py decision add ... --supersedes AD-NNN` (it takes the next number and sets the old entry to `superseded by AD-NNN`) and document the reason. The new decision becomes the project standard from here on.

Silently ignoring an active decision is not an option - it creates invisible inconsistency between features.

**Also load the confirmed lessons** relevant to this feature: `python3 <jarvis-root>/scripts/lessons.py list --status confirmed --for "<resumo da feature>" --company <id>` (`--for` keeps only the relevant ones and is ignored without the JEV; `--scope`/`--query` narrow further). They are past verification failures distilled into guidance - apply them when planning. Load only `confirmed`. Skip silently if there is no store or no code execution tool. See [lessons.md](lessons.md).

**Sensitive surface:** the `spec` decision of the Specify already answered it (`detail.sensitive`; [SKILL.md › JEV-assisted decisions](../SKILL.md#jev-assisted-decisions)) - with any surface flagged, the `security-specialist` reviews the security section of this plan. Run `python3 <jarvis-root>/scripts/jev_decide.py sensitive --company <id> --file <plan.md>` again **only** when the plan adds an integration, a data store, a queue or a channel the spec did not mention; the surfaces in force go into the `**Security**` header of `tasks.md`.

### 1.5. Research (Optional, but Recommended)

If the feature involves unfamiliar technology, patterns or integrations, research before planning. Document the findings briefly in the plan or as inline notes. This prevents incorrect assumptions from propagating into the tasks.

Follow the **[Knowledge Verification Chain](knowledge-chain.md)** in strict order:

```
Constitution (plan digest, already loaded) + card + state.md → code of the area the feature touches → project docs → Context7 MCP → web search → mark as uncertain
```

The plan digest brings the whole `architecture.md`: stack and versions, components, folders and layers, integrations, data, NFRs, CI/CD and dependencies. Do not rediscover any of this in the code; open the code only for what is specific to the feature (the files and contracts it touches, local patterns, neighboring tests). If the code contradicts the digest, record the divergence in Risks and Concerns and propose the amendment.

**Specialists (optional, Large/Complex scope):** when a decision requires depth in an area - cross-system architecture, database modeling/performance, API contracts, messaging, infrastructure cost, UX, security - consult the corresponding specialist agent (index in `<skill-dir>/../../documents/agents-index.md`, column "Phase in jarvis-dev" = Plan; [specialists.md](specialists.md)). Pass the spec, the constraints and the specific question; incorporate its analysis into the plan and record the decision in `state.md` when it is project-level. Sensitive surfaces flagged in "Risks and Concerns" → `security-specialist` (with the JEV enabled, `jev_decide.py sensitive --company <id> --file <plan.md>` confirms auth, secrets, PII, upload and payment in the plan, including surfaces the spec did not have).

**CRITICAL: NEVER assume or invent information.** If you cannot find an answer through the chain, say explicitly "I don't know" or "I did not find documentation for this". Inventing an API, a pattern or a behavior that does not exist is far worse than admitting uncertainty. Wrong assumptions propagate through plan → tasks → implementation and cause cascading failures.

Good triggers for research: new libraries, unfamiliar APIs, performance-sensitive features, security-sensitive features, patterns you have not yet used in this codebase.

**Flagging concerns (MUST be done while reading the code):** As you go through the codebase via the Knowledge Verification Chain, flag any concerns you find in the areas this feature touches. Record each finding in the `## Risks and Concerns` section of `plan.md`:

- **Fragile code** - tight coupling, large functions, implicit state
- **Technical debt** - hacks, workarounds, deprecated APIs
- **Security risks** - unvalidated input, authentication gaps, exposed secrets
- **Performance bottlenecks** - N+1 queries, unbounded loops, missing indexes
- **Test coverage gaps** - untested paths the feature depends on

Every flagged concern MUST include a mitigation - how the plan (or a follow-up task) deals with it.

### 2. Define the Architecture and the Architectural Decisions

**Large/Complex only - exploration of approaches:** Before committing to a single architecture, present 2-3 viable approaches with trade-offs and a recommendation. Lead with the recommendation to avoid analysis paralysis. All the approaches must deliver the same scoped thing (no alternative scopes). Confirm the chosen approach with the user before detailing the components. Medium features: skip - plan inline.

Overview of how the components interact. Use mermaid diagrams when they help.

Record in `## Architectural Decisions` each non-obvious decision: what was decided, the choice, the discarded alternatives and the rationale. A decision without a real alternative does not go in (it is just the obvious). Project-level decisions also go to `<artefatos>/state.md` (see [memory.md](memory.md)).

### 3. Identify Code Reuse

**CRITICAL**: What existing code can we leverage? This saves tokens and reduces errors.

Start from what has already been mapped: the **Code enrichment** section of the card (when there is one) and the patterns cited in the Constitution. Scan the code only to confirm and for what those two do not cover. Flag any concerns found here, as per step 1.5, in `## Risks and Concerns`.

Use the code graph for what is missing: `python3 <jarvis-root>/scripts/code_graph.py impact <arquivos que a feature toca>` gives the dependents and the tests (they go into "Risks and Concerns" with `file:line` checked in the code); `outline` and `symbol <Nome>` show the interfaces to reuse without reading the whole file; `features <arquivo>` points to decisions of previous features in the same area. A file with many dependents in `structure` is a point of attention for the plan.

### 4. Define Components and Interfaces

Each component: Purpose, Location, Interfaces, Dependencies, What it reuses.

Then fill in `## Requirements Coverage`: every Requirement ID of the spec points to the component(s) and/or contract(s) that deliver it. A requirement without a destination = a gap in the plan; resolve it before the checkpoint.

### 5. Define Data Models

If the feature involves data, define the models before implementation: fields, types, constraints (required, unique, range), relationships and the impact on the existing schema (new migration, change, backfill). No new or changed data → `N/A because ...`.

### 6. Define API Contracts

Every boundary exposed or consumed by the feature (HTTP endpoint, GraphQL/gRPC operation, published or consumed event/message, public module interface) gets a contract: operation, input, output, errors and compatibility/versioning rules. Follow the API standard of `guidelines.md` (error format, versioning, pagination, authentication). An incompatible change to an existing contract is always a recorded architectural decision, with a migration strategy. No new or changed boundary → `N/A because ...`. For extensive contracts, generate the formal artifact (OpenAPI, AsyncAPI, proto) and reference it here.

### 7. Map Dependencies

List everything the feature depends on that is not its own new code: libraries, internal services, external APIs, infrastructure (queue, cache, bucket), prerequisite features/tasks. For each one: type, whether it is new or existing, and whether it is in the allowed list of `architecture.md`. A new dependency outside the Constitution requires an approved amendment **before** the checkpoint - mark `Amendment approved` only after the Constitution has been updated and the gate has run again. No dependencies beyond those already in use → `N/A because ...`.

### 8. Checkpoint: Architectural Review

Before the Tasks, review the plan for **soundness** and **risk prevention**. Go through the checklist of the `## Architectural Review` section of the template; each item is only marked `[x]` when the plan actually satisfies it: <!-- stop:transition-plan -->

- **Soundness:** every decision fits within the Constitution and the active `AD-NNN`; every requirement has a destination; contracts and models are consistent with each other (what a contract exposes exists in the model); the responsibilities of the components do not overlap; the NFRs of `architecture.md` that the feature touches (performance, availability, security, observability) have an answer in the plan.
- **Risk prevention:** every concern has a mitigation; single points of failure, incompatible changes and data migrations have a rollback/compatibility strategy; sensitive surfaces went through `security-specialist` when applicable; no dependency outside the Constitution.

**Large/Complex:** ask `system-architect` (or the specialist of the dominant area) for the review as an independent pair of eyes - you are the author of the plan, not the final reviewer. Its payload carries the code graph line of [delegation.md](delegation.md) › Code graph in the subagents' payload (locate before reading, do not reread). Incorporate the findings or record why they were declined.

Then present the plan to the user. With the approval, fill in the `## Architectural Review` section (`Status: Approved`, `Reviewed by`, `Date`), change the header `**Status**` to `Approved` and run:

```
python3 <jarvis-root>/scripts/validate_plan.py <feature> --checkpoint
```

The Plan phase only ends with that command clean; the Tasks does not start with the review pending. Before the approval question, with `validate_plan.py` green, run the check of the company's guardrails, when configured ([delegation.md › Guardrails of the company](delegation.md#guardrails-of-the-company) - its result goes into the summary and a FAIL into the question). The plan approval question is already the advance question - ask it with options ("Approve and advance to the Tasks" · "Adjust", written in the artifacts' language); with the checkpoint clean, proceed to the Tasks without a new question (in the automatic mode literally requested by the user, announce it; `Reviewed by` then carries `automatic advance authorized by the user ("<literal excerpt of the prompt>")`). The approval question ends the turn: the answer comes in the user's next message. Without `--checkpoint`, the script validates the structure during writing and treats the pending review as a warning.

---

## Templates

The `plan.md` template is in [plan-template.md](plan-template.md) (English structure) or in [plan-template.pt-BR.md](plan-template.pt-BR.md) when the artifacts' language is Portuguese. Read it in full when creating the files; when editing an existing artifact, read only the affected section. **Where to write:** in this run's version - `python3 <jarvis-root>/scripts/jarvis_paths.py --company <id> --task <ID_Task> `--doc plan` --write` prints the path (`<nome>_vN.md`, created as a copy of the latest version); never edit a previous version ([artifacts.md › Versions per run](artifacts.md#versions-per-run)).

---

## Tips

- **Load the context first** - If context.md exists, the decisions in it are locked
- **Research when in doubt** - 5 minutes of research avoid hours of rework
- **Reuse is king** - Every component should reference existing patterns
- **Interfaces and contracts first** - Define the contracts before the implementation
- **Keep it visual** - Diagrams are worth more than a thousand words
- **Small components** - If a component does 3+ things, split it
- **Flag concerns inline** - Risks found during research go in Risks and Concerns, with a mitigation
- **New dependency = amendment first** - Nothing outside the Constitution enters the plan without approval; a dependency the Specify's development decisions already settled (with the Constitution amended when it was outside the allowed list) is not asked again <!-- stop:new-dependency -->
- **Review before the Tasks** - The Architectural Review checkpoint is approved and `validate_plan.py --checkpoint` passes before breaking the plan into tasks
