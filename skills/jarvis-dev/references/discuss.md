# Specify: Discuss Gray Areas

**Goal:** Capture HOW the user imagines the feature when the spec has ambiguous areas. This is NOT a separate phase - it is triggered inside the Specify when the agent detects gray areas that need the user's opinion.

**Trigger:** Automatically when gray areas are detected during the creation of the spec, or explicitly via "discuss feature", "how should this work?", "capture context"

**When to trigger (auto-detection):** The spec contains user-visible behavior that can go several ways AND the user has not expressed a preference. If the spec is clear and unambiguous, tell the user so in one line and confirm before proceeding without the discuss (in automatic advance mode, just announce it) - never skip it in silence. With the JEV enabled, the `detail.discuss` field of `jev_decide.py spec` (run once in the Specify; `dimensions` carries the same field) grounds the decision: `recommended: true` = trigger it; `status: not needed` = say why not and confirm; `to be confirmed` (`action: hint`) = use your own judgment ([SKILL.md › JEV-assisted decisions](../SKILL.md#jev-assisted-decisions)).

**Discuss ≠ Clarify.** The discuss captures the user's vision for product gray areas (`context.md`). The [Clarify](specify.md#4-clarify-remove-ambiguity--clarifymd) is the systematic pass over edge cases, empty states and error handling (`clarify.md`) and runs whenever `spec.md` exists. A decision made here that answers a Clarify item is cited there with the same outcome.

**When NOT to trigger:** Genuinely trivial features - a purely read-only endpoint, a configuration tweak, features with none of the [implicit requirement dimensions](specify.md#implicit-requirement-dimensions) present (no persistence/state, external calls, authentication, payments, concurrency or state transitions). When any dimension is present, trigger the discuss.

## Why This Phase Exists

Specifications capture WHAT to build. The Plan captures the architecture. But neither of them captures the user's vision for the ambiguous areas - layout preferences, interaction patterns, error-handling style, content tone. Without it, the agent guesses. With it, the agent builds what the user actually imagined.

The output - `context.md` - feeds the Plan and the Tasks directly:

- **The Plan reads it** to know which decisions are locked and which are flexible
- **The Tasks reads it** to include specific behaviors in the task definitions

## Process

### 1. Analyze the Feature

Read `<artefatos>/Plan/[ID_Task]/spec.md` and identify the domain:

| Domain                         | Gray areas to explore                                         |
| ------------------------------ | ------------------------------------------------------------- |
| Something users **SEE**        | Layout, density, interactions, empty states, visual hierarchy |
| Something users **CALL** (API) | Response format, errors, authentication, versioning, rate limiting |
| Something users **RUN** (CLI)  | Output format, flags, modes, error handling, verbosity |
| Something users **READ**       | Structure, tone, depth, flow, navigation                      |
| Something being **ORGANIZED**  | Grouping criteria, naming, duplicates, exceptions             |
| Something with **backend / state / contract** | Failure and partial-failure states, idempotency/retry/deduplication, authentication boundaries and rate limits, data lifecycle/expiration, concurrency/ordering - see [implicit requirement dimensions](specify.md#implicit-requirement-dimensions) |

Generate 3-4 **feature-specific** gray areas. Not generic categories, but concrete decisions for THIS feature.

### 2. Present the Gray Areas

Present to the user the feature boundary (from spec.md) and the gray areas. Let them choose which ones to discuss. DO NOT include a "skip all" option - the user invoked this phase to discuss.

Any gray area that the user **declines** to discuss, or that is left undiscussed, is written in the spec's **Assumptions & Open Questions** section (default chosen by the agent + rationale) - never silently dropped. This ensures that the spec's closure gate can pass: every gray area is resolved via discussion or recorded as an approved assumption.

### 3. Choose the pace of the discussion (once)

Before going deeper, ask **one** question about the pace. Recommend **Guided** as the default. If the user skips it, says "tanto faz" ("whatever") or "você escolhe" ("you choose"), use Guided. <!-- stop:discuss-pace -->

| Pace         | When it fits                                      | Cadence                                                                 |
| ------------ | ------------------------------------------------- | ----------------------------------------------------------------------- |
| **Quick**    | The user wants speed; trusts the defaults         | Propose defaults per area (with rationale); the user accepts / overrides |
| **Guided**   | Default - balances depth and number of turns      | Adaptive elicitation (see below)                                        |
| **Detailed** | High ambiguity; the user wants Socratic control   | Exactly one decision per turn, in dependency order                      |

Honor mid-discussion switches immediately ("vai mais rápido" / "go faster", "vai mais devagar" / "go slower", "decide você" / "you decide") - change the pace without starting over or asking again about decisions already made.

### 4. Go Deeper into Each Area

Rules common to all paces:

1. The options must be concrete ("Card layout" or "Table layout" - not "Option A" or "how should it look?").
2. Start with the answer you recommend and one line of reasoning. You have read the codebase; the user should be able to accept or override with one word.
3. Offer "You decide" when it makes sense - this explicitly records the agent's discretion.
4. Resolve by yourself everything that can be discovered from the code (Knowledge Verification Chain); take to the user only genuine product decisions.
5. When an area is resolved: "More about [area] or shall we move on?" After all the areas: "Ready to create the context?"

**Quick:** For each selected gray area, present the recommended decisions of that area in a single turn (defaults + short rationale). Wait for accept / override. Do not drip-feed questions, unless the user challenges a default and opens a real fork.

**Guided:** Adaptive elicitation - the questions are a decision tree to be pruned, not a checklist to be completed.

1. Classify the next decisions as **independent** or **dependent**.
2. Low risk / safe to assume a default → state the assumption and invite correction (no blocking question).
3. Independent product decisions → ask **up to 4** in the same turn (in Claude Code, one `AskUserQuestion` call - 4 is its limit), each with options + a recommended default first; "accept the recommendations" answers all of them.
4. Dependent decisions → ask **exactly one**, wait and then continue (the previous answer must prune the following questions).
5. Never dump 5+ questions in one turn. Never ask what the code already answers.
6. Close the area as soon as enough has been decided.

**Detailed:** Go through the selected gray areas as a strict decision tree - one concrete question per turn, in dependency order, waiting for each answer before the next. Use it when the user wants maximum control or the feature is highly ambiguous.

### 5. Scope Protection (CRITICAL)

The feature boundary defined in spec.md is **fixed**. The discussion clarifies HOW to implement, never WHETHER we should add new capabilities.

**Allowed:** "How should the posts be displayed?" (clarifying ambiguity)
**Not allowed:** "Should we add comments too?" (new capability)

When the user suggests scope creep: "That looks like a separate feature. I will note it in Deferred Ideas. Back to [current area]." (The section is `Ideias Adiadas` in a Portuguese artifact.)

### 6. Write context.md

---

## Templates

The `context.md` template is in [discuss-template.md](discuss-template.md) (English structure) or in [discuss-template.pt-BR.md](discuss-template.pt-BR.md) when the artifacts' language is Portuguese (the gate accepts both structures). Read it in full when creating the files; when editing an existing artifact, read only the affected section. **Where to write:** in this run's version - `python3 <jarvis-root>/scripts/jarvis_paths.py --company <id> --task <ID_Task> `--doc context` --write` prints the path (`<nome>_vN.md`, created as a copy of the latest version); never edit a previous version ([artifacts.md › Versions per run](artifacts.md#versions-per-run)).

---

## Tips

- **The pace is the user's choice; Guided is the default** - Quick for speed, Guided for balance, Detailed for Socratic depth; honor mid-discussion switches
- **Guided ≠ interrogation and ≠ form dump** - Assume first when it is safe, ≤4 independent questions per turn, one at a time only when the answers depend on each other
- **Research, don't ask** - Resolve by yourself everything that can be discovered from the code; ask only genuine product decisions
- **Decisions, not vision** - "Card-based layout with subtle shadows" is a decision. "It should look modern" is not.
- **Scope is sacred** - Deferred Ideas captures the scope creep without losing ideas
- **User = visionary, Agent = builder** - Ask how they imagine it, not about technical implementation
- **Do not ask about:** Technical architecture, performance, implementation details - that is the Plan's job
- **Confirm together with the spec** - `context.md` is approved in the same question as the Specify checkpoint, not in a separate round
