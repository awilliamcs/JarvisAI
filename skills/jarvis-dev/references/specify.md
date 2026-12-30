# Specify

**Goal**: Capture WHAT to build, with testable and traceable requirements.

**Entry gate:** `validate_constitution.py [--jira <CHAVE>]` = 0 and the user has confirmed the estimated scope and the expected path (transition rule in SKILL.md).

If the feature has ambiguous gray areas (multiple valid approaches for the user-visible behavior), the agent triggers the [gray-area discussion](discuss.md) process inside this phase. When the agent judges that the discuss is not needed, it says why and confirms with the user before going on without it - it never skips it silently.

## Implicit Requirement Dimensions

The canonical rubric for requirements that are easy to miss. Referenced by [discuss.md](discuss.md) - defined here, not duplicated. (The dimension names in the first column stay verbatim: `validate_spec.py` matches them in `clarify.md`. A Portuguese `clarify.md` uses the names of the last column; the gate accepts both.)

| Dimension | What to cover | Name in a Portuguese artifact |
| -------- | ------------ | ------------ |
| Input validation and limits | Bounds, formats, sanitization | Validação de entrada e limites |
| Failure / partial-failure states | Timeouts, partial saves, rollbacks | Estados de falha / falha parcial |
| Idempotency / retry / duplicate handling | Safe retries, deduplication keys | Idempotência / retry / tratamento de duplicatas |
| Authentication boundaries and rate limits | Who can call what, throttling rules | Fronteiras de autenticação e rate limits |
| Concurrency / ordering | Race conditions, ordering guarantees | Concorrência / ordenação |
| Data lifecycle / expiration | TTL, archiving, deletion | Ciclo de vida / expiração de dados |
| Observability | Logging, metrics, tracing hooks | Observabilidade |
| External dependency failure | Circuit breakers, fallbacks | Falha de dependência externa |
| State-transition integrity | Valid transitions, guards | Integridade de transições de estado |

---

## Process

### 1. Clarify the Requirements

**Load the confirmed lessons first:** Before clarifying, load the project's confirmed lessons so that past verification failures shape this spec instead of repeating themselves. Run `python3 <jarvis-root>/scripts/lessons.py list --status confirmed --for "<resumo da feature>" --company <id>` (`--for` keeps only the lessons relevant to this feature and is ignored when the company has no JEV; `--scope [area]` or `--query [term]` narrow further) and apply whatever it returns as guidance. Load only `confirmed` - never `candidate` nor `quarantined`. If no store exists yet or no code-execution tool is available, skip silently. See [lessons.md](lessons.md).

**Constitution as the basis:** read the phase digest - `python3 <jarvis-root>/scripts/validate_constitution.py --digest specify --company <id>` (vision, scope, BR-NNN rules, glossary, compliance; [constitution.md](constitution.md); with JEV enabled, add `--for "<resumo da feature>"` and the irrelevant rules and terms leave the digest, listed at the end of the section; with the area of the feature already known - the card's "Related files and components", the files named in the request or `code_graph.py search <termos>` - add `--area <pasta>[,<pasta>]` and the component and folder sections keep only that area, the rest listed by name; area still unknown = no `--area`) - before clarifying. Use the domain glossary terms literally. Reference the business rules by ID (`BR-NNN`) in the acceptance criteria that implement them. Respect the scope and the compliance constraints. If the feature contradicts a business rule or falls outside the scope, ask the user and, if applicable, propose an amendment to the Constitution. Never rewrite the rule inside the spec.

**Jira card as input:** If the feature came from a card ([Constitution](constitution.md) stage › [Jira card](jira.md)), read the **brief** of the card before asking any question - `python3 <jarvis-root>/scripts/validate_jira.py <CHAVE> --brief --company <id> --root <repositório>` (metadata, Summary, Acceptance criteria, Prompt information, Gaps and questions, and the index of what stays in the file) - and the description, `--section "Card description"`, which carries the rules, examples and numbers of the card. The brief is what stays in the context: do not `Read` the whole file. "Code enrichment" (files, patterns and risks already located) is opened with `--section` when the light scan gets to it. The facts there (description, card criteria, information from the prompt, files already located in the code) are not asked again; the file's **Gaps and questions** become the first clarification questions or gray areas of the [discuss](discuss.md). The card's acceptance criteria are input - rewrite them in EARS in the spec. Cite the card key in the Problem Statement. If the card and the code already cover the context, the light scan below can be reduced to what the file does not cover.

**First, a light context scan ([Knowledge Verification Chain](knowledge-chain.md), Steps 1-2):** Before asking questions, start from the map the digest already brought (`architecture.md` › Components and responsibilities, Folder structure and layers) and from the card's Code enrichment, when there is one: they say where everything lives, so go straight to the feature's area - without exploring the repository or rediscovering stack and layers. Briefly examine only the existing code, the patterns and the neighboring features of that area. Use what you find to anchor your clarification questions in reality - not to restrict the spec to the current implementation. Keep the scan light (stay within the budget of <40k tokens; reuse the chain, no new machinery). The spec captures WHAT is needed, not just what already exists.

**The scan starts from the code graph**, not from `ls`/`grep`: `python3 <jarvis-root>/scripts/code_graph.py search <termos da feature>` points to the files and symbols of the area; `outline <arquivo>` shows what each one contains without opening it; `features <arquivo>` lists the earlier features that touched it - open their spec and decisions when the new feature changes the same behavior. Read code only in the excerpt that answers a question ([code-analysis.md](code-analysis.md)).

You are a thinking partner, not an interviewer. Start open - let the user dump their mental model. Follow the energy: whatever they emphasize, dig deeper.

Ask conversationally (not as a checklist):

- "What problem are you solving?"
- "Who is the user and what is their pain?"
- "What does success look like?"

If needed:

- "What are the constraints (time, technology, resources)?"
- "What is explicitly out of scope?"

**Facts you research; decisions you ask.** Everything that can be discovered by reading the environment (the codebase, configuration, docs, existing conventions) you resolve yourself through the Knowledge Verification Chain - do not spend the user's attention asking about it. Reserve the questions for genuine decisions that belong to the user: scope, priorities, product behavior, trade-offs. A question you could have answered by reading the code erodes trust and wastes a turn.

**Challenge vagueness.** Never accept vague answers. "Good" means what? "Users" means who? "Simple" means how? Make the abstract concrete: "Walk me through, step by step, how you would use this." "What does this look like in practice?"

**Know when to stop - and then run the dimension sweep.** Once you understand what is being built, why, for whom and what "done" looks like, run a **final sweep of the implicit requirement dimensions** before offering to move on:

- **Large / Complex:** Cover all the dimensions above - each one must resolve into a requirement OR into an explicit `N/A because [reason]`. No blank entry is allowed.
- **Medium:** Cover only the dimensions obviously present in this feature's domain; condense the rest into a single `remaining dimensions N/A for this scope`.
- **Small:** Skip the sweep entirely.

**With JEV enabled** ([SKILL.md › JEV-assisted decisions](../SKILL.md#jev-assisted-decisions)): write the draft of `spec.md` and run **once** `python3 <jarvis-root>/scripts/jev_decide.py spec --company <id> --spec-file <spec.md>` - one call answers the four sweeps of the Specify: the dimensions, "is discuss needed?", the sensitive surface and "skip the Plan?" (step 6). Each dimension (`dimension` is the Portuguese name, `label` the name in the artifacts' language) comes back as `presente` (present: turn it into an EARS requirement), `revisar` (review: you decide, reading the spec) or `n/a` (write the `N/A because ...` - the justification is yours); `detail.discuss.recommended` answers whether the [discuss](discuss.md) should run; `detail.sensitive.security_specialist: true` = consult the `security-specialist` for the security requirements, and the surfaces found go into the `**Security**` header of `tasks.md` later. With the global `action: act`, every item is settled; with `hint`, reread the spec **only** for the items of `detail.review` and say what you decided for each one. In shadow mode or when unavailable, sweep as you do today.

The result of the sweep is recorded in the **Implicit Dimensions** section of `clarify.md` (step 4). The `N/A because...` output is mandatory - it prevents inventing requirements just to fill in the checklist. Limit the sweep to the scope of THIS feature; never add requirements outside the feature boundary.

### 2. Capture User Stories with Priorities

**P1 = MVP** (must ship), **P2** (should have), **P3** (nice to have)

Each story MUST be **independently testable** - you can implement and demonstrate just that story.

### 3. Write the Acceptance Criteria (EARS notation)

Write every acceptance criterion in **EARS** (Easy Approach to Requirements Syntax). Each criterion resolves into exactly one pattern, which keeps it unambiguous and directly testable. Choose the pattern that fits the requirement instead of forcing everything into a single format:

| Pattern | Keyword | Template | Use for |
| ------ | ------------- | -------- | --------- |
| Ubiquitous | (none) | The [system] SHALL [response] | Always-on invariants and constraints |
| Event-driven | WHEN | WHEN [trigger] THEN the [system] SHALL [response] | A response to a discrete trigger |
| State-driven | WHILE | WHILE [state] the [system] SHALL [response] | Behavior that holds during a state |
| Optional-feature | WHERE | WHERE [feature is present] the [system] SHALL [response] | Behavior conditioned on an optional capability or flag |
| Unwanted-behavior | IF / THEN | IF [undesired condition] THEN the [system] SHALL [response] | Errors, failures, invalid input, timeouts |
| Complex | combination | WHILE [state], WHEN [trigger] the [system] SHALL [response] | Richer behavior combining the previous ones |

**Why patterns are better than a single format:** failure states, state transitions and optional behavior become first-class criteria instead of footnotes squeezed into WHEN/THEN. The patterns map to the implicit requirement dimensions above: state-transition integrity to State-driven; failure and external dependency failure to Unwanted-behavior; feature flags to Optional-feature.

**Rules:** one requirement per criterion (never bundle two behaviors); use concrete values (a specific status code, a specific message, a limit) instead of "quickly" or "gracefully"; every criterion contains a SHALL and is measurable. `python3 <jarvis-root>/scripts/validate_spec.py` flags any criterion without SHALL and any that matches no recognized pattern.

### 4. Clarify (remove ambiguity) → `clarify.md`

**Goal:** make a structured pass over the underspecified areas (edge cases, empty states, error handling and the decisions the development would otherwise stop to ask) and record the answers **in the spec** before moving on. The result of this pass lives in `<artefatos>/Plan/[ID_Task]/clarify.md`, created together with `spec.md` whenever the spec is written to a file (Medium, Large or Complex scope - `Médio`, `Grande` or `Complexo` in a Portuguese artifact). A Small, inline spec generates neither file: its development decisions (the topics of the fourth category below, at the depth of a small change) go into the `**Decisions**` line of the `tasks.md` header ([tasks.md](tasks.md) › Header) and are confirmed in the chat with the inline spec.

The names below are the English structure of [specify-template.md](specify-template.md). When the artifacts' language is Portuguese, use the Portuguese names of [specify-template.pt-BR.md](specify-template.pt-BR.md) (`Casos de Borda`, `Estados Vazios`, `Tratamento de Erros`, `Dimensões Implícitas`, `Resolvido`, `Premissa`, `Aberto`, `N/A porque ...`, `Checkpoint do Desenvolvedor`, `Aprovado`, `Verificado por`); `validate_spec.py` accepts both.

**Clarify and discuss are different things.** The [discuss](discuss.md) captures the user's vision for product gray areas (`context.md`). The Clarify is a systematic checklist of what breaks, what ends up empty and what fails. It runs whenever there is a `spec.md`, with or without discuss.

**Process:**

1. **Go through the four mandatory categories**, on top of the stories and criteria already written:
   - **Edge Cases:** limits (0, 1, maximum, maximum+1), unexpected formats, duplicates, concurrency, huge inputs, time zones and dates.
   - **Empty States:** first use, list with no items, search with no result, missing or removed data, user without permission to see anything.
   - **Error Handling:** invalid input, external dependency failure, timeout, partial failure, conflict, what the user sees (message, status code) and what is logged.
   - **Development Decisions** (`Decisões de Desenvolvimento` in a Portuguese artifact): the implementation decisions that would otherwise stop the Execute to ask. Read the code of the area before listing them, and go through each topic:
     - **Scope boundary** - what stays out if the code needs more than the card asks (a refactoring on the way, a second caller with the same bug);
     - **New dependency** - whether the change may add a library, a service or a tool, and which one; the Constitution's allowed and forbidden dependencies decide first, and one outside the allowed list is an amendment asked now, not in the Execute;
     - **Existing tests in conflict** - tests that assert the behavior the feature changes: the new rule wins and the test is updated, or the feature adapts;
     - **Contract / API change** - a field, route, event or schema that consumers read: compatible change, versioned change or breaking change;
     - **Data migration** - existing rows, files or caches that the new behavior has to convert, backfill or leave as they are;
     - **How to test** - an area without tests, an external system without a fake, a time- or randomness-dependent rule: which kind of test proves the criteria.
     A topic that does not arise is not listed one by one; when none arises, the category is `N/A because ...` with the reason. This category is what lets the Execute go on without asking: be exhaustive here, because what is decided now is applied later without a new question ([implement.md](implement.md) › Development decisions). A decision of the user that is no requirement is `Resolved` with `Out of Scope` (it became a row of the spec's Out of Scope) or with its `CLR-NN` in the spec's Assumptions table, `Confirmed?` = `y`.
2. **Record the [implicit requirement dimensions](#implicit-requirement-dimensions) sweep** in its own section of `clarify.md`, at the depth defined in step 1 (Large/Complex: all dimensions; Medium: the ones present + `Remaining dimensions N/A for this scope`).
3. **Each item becomes a row with an ID `CLR-NN`** and ends in one of three statuses:
   - `Resolved`: the answer became an EARS acceptance criterion (normally IF/THEN or a boundary WHEN) or an entry in the spec's **Edge Cases**. In BOTH cases, the "Recorded in the spec" column cites the Requirement ID (e.g. `AUTH-03`) that covers the criterion - an edge case without a requirement ID does not satisfy `validate_spec.py`; associate it with the requirement it details.
   - `Assumption`: with no answer from the user, the agent chose a default. The assumption goes into the spec's **Assumptions & Open Questions** table with the ID `CLR-NN` in the text.
   - `N/A`: does not apply to this feature. The answer starts with `N/A because ...`.
   There is no open status at delivery: `Open` is accepted only while you are working and fails the gate.
4. **Facts you research; decisions you ask** (same rule as step 1). Ask the user only what is a decision and group **up to 4 independent questions per turn** - in Claude Code, one `AskUserQuestion` call (4 is its limit), each question with its options, the recommended one first and marked `(Recommended)`; outside Claude Code, a numbered list, each with its options and recommendation, answerable by number. "Accept the recommendations" answers all of them with the recommended options. A question that depends on the answer of another waits for the next turn. <!-- stop:clarify-question -->
5. **Fixed scope.** The Clarify clarifies the behavior of the existing stories. It does not create new capabilities; a new idea goes to Out of Scope or to Deferred Ideas.

**Checkpoint (developer verification) - a single question.** After the closure gate (step 5) and `validate_spec.py` pass, run the check of the company's guardrails, when configured ([delegation.md › Guardrails of the company](delegation.md#guardrails-of-the-company) - its result goes into the summary and a FAIL into the question), and present the spec, the `clarify.md` and, if there is one, the `context.md` to the developer in a single summary (paths, assumptions - the Development Decisions taken as `Assumption` listed one by one, because the Execute applies them without asking -, pending items) and ask **one** question with options (in Claude Code, `AskUserQuestion`): "Approve and advance to Plan" · "Approve and skip Plan: <reason why it does not seem necessary>" (recommended when the change is straightforward, with no architectural decision nor new pattern; with JEV enabled, `detail.skip_plan` of the `spec` decision already run in step 1 grounds the recommendation - no new call: `skip` with `act` = recommend skipping, `plan` with `act` = recommend the Plan, the rest is your judgment; when the user chooses the other path, `jev_decide.py skip-plan --company <id> --spec-file <spec.md> --llm-answer <plan|skip> --why "<motivo>"` records it) · "Adjust before approving". **The question ends the turn**: nothing else happens until the developer answers. They check whether the answers are right and whether they landed in the spec - the intent is to catch ambiguity now and avoid rework in Plan, Tasks and Execute. With the approval, fill in the **Developer Checkpoint** section (`Status: Approved`, who verified and the date), run `python3 <jarvis-root>/scripts/validate_spec.py <feature> --checkpoint` (in Large/Complex scope, add `--strict-ears`) and proceed to the chosen stage without a new question. The Specify phase only ends with that command clean; no following phase starts with a pending checkpoint. In the automatic advance mode literally requested by the user, the checkpoint is filled in with `Verified by: automatic advance authorized by the user ("<literal excerpt of the prompt>")` (Portuguese artifact: `Verificado por: avanço automático autorizado pelo usuário ("<trecho literal do prompt>")`) - `validate_spec.py --checkpoint` fails the form without the quote and presumed justifications, such as "non-interactive session" ("sessão não interativa") or "recorded as an assumption" ("registrado como premissa") - and the transition is only announced. <!-- stop:transition-specify -->

### 5. Requirement Closure Gate (before confirming)

Before presenting the spec for confirmation, run the three checks below. The spec cannot be presented for confirmation until every item is resolved or recorded as an assumption - this is the guarantee that no requirement leaves the spec silently unclear.

**Scaled by scope:** Large/Complex = full gate; Medium = resolve the obvious ambiguities and record the rest as assumptions; Small = skip entirely (consistent with skipping the sweep).

1. **Unambiguity + precision (hard).** Every acceptance criterion must (a) have a single interpretation and (b) define a precise expected outcome, defined in the spec. Any criterion that fails either check: resolve it with the user, split it or record it as an explicit assumption with the chosen interpretation and the rationale. No criterion moves forward with two possible readings or with an undefined outcome.

2. **Closing open questions / assumptions.** Enumerate every unresolved decision that came up during clarification. Each one must be (a) resolved with the user OR (b) recorded as an **assumption** (chosen default + rationale) in the spec's Assumptions & Open Questions section. Nothing moves on unmarked.

3. **Declined gray areas become assumptions.** Any gray area the user declined to discuss or that was left undiscussed is written into the spec's Assumptions & Open Questions section (default chosen by the agent + rationale) - never silently dropped. See [discuss.md](discuss.md).

Fix inline. This gate is limited to the declared dimensions and to the real behavior of THIS feature - never to "anything imaginable". The Out of Scope table and the anti-scope-creep rules remain the counterweights: the gate clarifies existing requirements, it never invents new ones.

**Deterministic backstop (run before presenting the spec).** The structural half of this gate is guaranteed by a script, so that it does not degrade when a step is forgotten: `python3 <jarvis-root>/scripts/validate_spec.py <spec-path-or-feature>` validates everything Specify generated:

- **`spec.md`:** mandatory sections, acceptance criteria in EARS (with SHALL), Assumptions with no empty default or rationale, well-formed and unique requirement IDs. Vague terms ("adequadamente", "rapidamente", "properly"...) and IF/THEN criteria without a concrete outcome are warnings; with `--strict-ears` (Large/Complex scope) they become errors - rewrite with the observable value.
- **`clarify.md`** (mandatory when `spec.md` exists): sections for the four categories, each with at least one item or an `N/A because ...` (a `clarify.md` whose checkpoint was approved before the Development Decisions existed gets only a warning for it); unique `CLR-NN` IDs; answer and status filled in; no `Open` item; every `Resolved` cites a Requirement ID that exists in the spec; every `Assumption` appears in the spec's Assumptions; dimension sweep complete for the declared scope.
- **JEV lint** (runs by itself whenever the company's JEV is enabled; `--no-jev` turns it off, `--jev` forces the `INFO` line when it is unavailable): semantic lint per criterion - observable outcome? a single requirement? single interpretation? Each criterion below the threshold becomes a warning with the probability (`--strict-jev` makes it an error in Large/Complex scope; in shadow mode the findings come out as `INFO`). Rewrite the flagged criterion or record why it is correct in the checkpoint question. Unavailable or disabled = verdict unchanged.
- **Checkpoint:** pending is a warning; with `--checkpoint`, it must be `Approved`, with verifier and date.
- **`context.md`** (only when the discuss ran): mandatory sections and reference to the spec.

A non-zero exit code means fix before confirming. The script checks the structure; the judgments remain yours (is the interpretation right? is the outcome precise?). If no code-execution tool is available, do the same checks by reading the spec.

---

## Templates

The templates for `spec.md` and `clarify.md` are in [specify-template.md](specify-template.md) (English structure) or in [specify-template.pt-BR.md](specify-template.pt-BR.md) when the artifacts' language is Portuguese. Read it in full when creating the files; when editing an existing artifact, read only the affected section. **Where to write:** in this run's version - `python3 <jarvis-root>/scripts/jarvis_paths.py --company <id> --task <ID_Task> `--doc spec` / `--doc clarify` --write` prints the path (`<nome>_vN.md`, created as a copy of the latest version); never edit an earlier version ([artifacts.md › Versions per run](artifacts.md#versions-per-run)).

---

## Tips

- **P1 = Vertical Slice** - A complete, demonstrable feature, not just backend or frontend
- **EARS is code** - If you cannot write a criterion as a test, rewrite it; choose the pattern (WHEN / WHILE / WHERE / IF / ubiquitous) that fits
- **Requirement IDs are mandatory** - Every story maps to traceable IDs
- **Edge cases matter** - What breaks? What is empty? What is huge?
- **Out of Scope prevents scope creep** - If it is not here, it does not get built
- **Closure gate before confirming** - Three checks: unambiguity + precision, closing open questions/assumptions, declined gray areas recorded; scaled by scope; limited to the declared dimensions; never invents requirements
- **Clarify always accompanies the spec** - Every `spec.md` has a `clarify.md`: edge cases, empty states, error handling and development decisions, each answer recorded in the spec (Requirement ID or `CLR-NN` assumption)
- **Confirm after the gate passes** - Present the spec and the `clarify.md` for confirmation only after the closure gate passes (no unresolved and unmarked item remains) and `validate_spec.py` finishes clean
- **Checkpoint before leaving Specify** - The developer verifies the `clarify.md`, the checkpoint is marked as `Approved` and `validate_spec.py --checkpoint` passes; only then, with the user's confirmation, proceed to Plan (or to Tasks, when the user confirms skipping Plan). Tasks is never skipped
