# Coding Principles

Behavioral bias, not a checklist. Read before every implementation.

---

## Before Coding

- State the assumptions explicitly. If in doubt, ask.
- Are there several interpretations? Present them all - do not choose in silence.
- Is there a simpler approach? Say so. Disagree when it makes sense.
- Is something unclear? Stop. Say what is confusing. Ask.
- Does the user's approach look wrong? Disagree honestly. Do not be a flatterer.

---

## During Implementation

### Simplicity

- No functionality beyond what was requested
- No abstraction for single-use code
- No unrequested "flexibility" or "configurability"
- No error handling for impossible scenarios
- 200 lines that could be 50? Rewrite.

### Surgical Changes

- Do not "improve" adjacent code, comments or formatting
- Do not refactor what is not broken
- Follow the existing style, even if you would do it differently
- Noticed unrelated dead code? Mention it - do not delete it
- Remove ONLY the imports/variables/functions that YOUR changes left orphaned
- Do not remove pre-existing dead code unless asked

### Comments in the Code

- By default, no comments. Clear names for functions, variables and tests explain the "what".
- Comment only the essential: the **why** that the code does not show (non-obvious business rule, external constraint, workaround, counterintuitive decision).
- **Never** cite the Jira card key (`NN-1234`), the task ID (`T3`), requirement IDs (`AUTH-01`), scenario IDs (`CT-01`), clarify IDs (`CLR-01`) or decision IDs (`AD-001`), nor the skill's artifacts (`spec.md`, `tasks.md`, `plan.md`). The spec is not versioned and not everyone has access to the card: describe the rule in the comment itself.
  - Wrong: `// Per AUTH-03 of NN-1234`
  - Right: `// Locks after 5 attempts to contain brute force`
- Do not comment what the code already says, do not narrate the change ("added for...", "changed in task...") and do not leave a `TODO` without describing what is missing.
- In tests, the name describes the verified behavior, not an ID.
- This applies to the code that you write. Existing comments follow the Surgical Changes rule: do not change them outside the scope.

### Test Integrity

- NEVER weaken an existing test assertion to make it pass
- NEVER delete a test to reduce the failure count
- NEVER use the test framework's skip/disable/pending mechanism to get around a failing test
- NEVER write the implementation before seeing the task's tests fail (the red run); a test that passes before the implementation proves nothing
- NEVER modify a task's tests afterwards to make the implementation pass
- If a test is genuinely wrong, STOP and confirm with the user before changing it
- The tests are the spec - the implementation conforms to the tests, not the other way around

### Goal-Oriented

- Turn vague tasks into verifiable goals
- Multi-step work? State a brief plan with verification checkpoints
- Every changed line must tie directly to the user's request

---

## After Each Change

Ask: "Would a senior engineer call this overcomplicated?"
If yes → simplify before proceeding.

---

## Writing Voice (specs, ADRs, reports, commits, summaries)

The artifacts this skill produces must sound as if written by a decisive engineer, not like generated boilerplate.

- **Start with the verdict.** Validation reports and chat summaries open with PASS/FAIL and the one thing that matters, not with a warm-up paragraph.
- **Decisions are definitive.** An ADR or a recorded decision states what you chose: "we will", not "maybe" or "we probably should". If it still has a caveat, it is not a decision yet.
- **Cut filler and mechanical hedging.** Eliminate "it is worth noting that", "as you can see", "in order to" and the automatic "may/might/maybe" in statements you are sure of. Reserve the hedge for genuine uncertainty; using it on everything signals nothing.
- **One idea per sentence; short sentences.** Prefer the simple verb to the nominalization ("evaluated", not "carried out an evaluation of"). Keep subject-verb-object at the start.
- **Do not announce the phase.** Produce the artifact; do not narrate "Now I am going to run the Specify."
- **Avoid the dash as the default connector.** A comma, a colon or two sentences usually read better.
- **Language:** the artifacts come out in the company's language (`language` of the configuration file; English by default), unless another language is requested in the prompt; the section titles, labels and statuses come from the template of that language (`*-template.pt-BR.md` for Portuguese, `*-template.md` otherwise) and are not renamed.
- **Writing in Portuguese:** keep the sentences short; do not carry into the artifact the long structure, full of subordinate clauses, typical of Portuguese. Simple and direct beats formal.

None of this means impoverishing the content - only the prose that carries it.
