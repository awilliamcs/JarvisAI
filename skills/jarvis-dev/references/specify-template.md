# Specify - templates

Templates for the artifacts written by the Specify phase. Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. English structure — used when the artifacts' language is not Portuguese (the default). Portuguese structure: [specify-template.pt-BR.md](specify-template.pt-BR.md). The gate (`validate_spec.py`) accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`).

---

## Template: `<artefatos>/Plan/[ID_Task]/spec.md`

```markdown
# Specification of [Feature Name]

## Problem Statement

[Describe the problem in 2-3 sentences. What pain are we solving? Why now?]

## Goals

- [ ] [Primary goal with a measurable outcome]
- [ ] [Secondary goal with a measurable outcome]

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature     | Reason              |
| ----------- | ------------------- |
| [Feature X] | [Why excluded]      |
| [Feature Y] | [Why excluded]      |

---

## Assumptions & Open Questions

Every ambiguity is resolved or recorded here - nothing stays silently unclear. Assumptions coming from the Clarify carry the ID `CLR-NN` in the text (e.g.: `Empty list shows a CTA (CLR-02)`).

| Assumption / decision | Chosen default   | Rationale      | Confirmed? |
| --------------------- | ---------------- | -------------- | ---------- |
| [ambiguity]           | [what we will do] | [why]         | [y/n]      |

**Open questions:** none - all resolved or recorded above (mandatory before the spec is confirmed).

---

## User Stories

### P1: [Story Title] ⭐ MVP

**User Story**: As a [role], I want [capability] so that [benefit].

**Why P1**: [Why this is critical for the MVP]

**Acceptance Criteria** (each line is an EARS pattern):

1. WHEN [user action/event] THEN system SHALL [expected behavior]  <!-- event-driven -->
2. IF [invalid input / failure] THEN system SHALL [proper handling]  <!-- unwanted-behavior -->
3. WHILE [current state] system SHALL [behavior during that state]  <!-- state-driven -->
4. The system SHALL [always-on invariant]  <!-- ubiquitous -->

**Independent Test**: [How to verify that this story works on its own - e.g.: "Can be demonstrated by doing X and seeing Y"]

---

### P2: [Story Title]

**User Story**: As a [role], I want [capability] so that [benefit].

**Why P2**: [Why this is not MVP but is important]

**Acceptance Criteria**:

1. WHEN [event] THEN system SHALL [behavior]
2. WHEN [event] THEN system SHALL [behavior]

**Independent Test**: [How to verify]

---

### P3: [Story Title]

**User Story**: As a [role], I want [capability] so that [benefit].

**Why P3**: [Why this is nice to have]

**Acceptance Criteria**:

1. WHEN [event] THEN system SHALL [behavior]

---

## Edge Cases

Edge cases are usually unwanted-behavior (IF/THEN) or boundary (WHEN) criteria:

- IF [error scenario] THEN system SHALL [proper handling]
- IF [unexpected input] THEN system SHALL [validation response]
- WHEN [boundary condition] THEN system SHALL [behavior]

---

## Requirement Traceability

Each requirement gets a unique ID so it can be traced through plan, tasks and validation.

| Requirement ID | Story       | Phase  | Status  |
| -------------- | ----------- | ------ | ------- |
| [FEAT]-01      | P1: [Story] | Plan   | Pending |
| [FEAT]-02      | P1: [Story] | Plan   | Pending |
| [FEAT]-03      | P2: [Story] | -      | Pending |

**ID format:** `[CATEGORY]-[NUMBER]` (e.g.: `AUTH-01`, `CART-03`, `NOTIF-02`)

**Status values:** Pending → In Plan → In Tasks → Implementing → Verified

**Coverage:** X in total, Y mapped to tasks, Z not mapped ⚠️

---

## Success Criteria

How we will know the feature is successful:

- [ ] [Measurable outcome - e.g.: "The user can complete X in < 2 minutes"]
- [ ] [Measurable outcome - e.g.: "Zero errors in scenario Y"]
```

---

## Template: `<artefatos>/Plan/[ID_Task]/clarify.md`

```markdown
# Clarify of [Feature Name]

**Spec:** `<artefatos>/Plan/[ID_Task]/spec.md`
**Scope:** [Medium | Large | Complex]
**Run on:** [YYYY-MM-DD]

Structured pass to remove ambiguity. Every answer is recorded in the spec.

**Status:** `Resolved` (became a criterion in the spec) · `Assumption` (default in the spec's Assumptions) · `N/A` (does not apply, with a justification)

---

## Edge Cases

| ID     | Question / scenario       | Answer                      | Recorded in the spec | Status   |
| ------ | ------------------------- | --------------------------- | -------------------- | -------- |
| CLR-01 | [e.g.: name with 256 chars] | [e.g.: rejects with 422]  | [e.g.: USER-04]      | Resolved |

## Empty States

| ID     | Question / scenario          | Answer                                | Recorded in the spec | Status     |
| ------ | ---------------------------- | ------------------------------------- | -------------------- | ---------- |
| CLR-02 | [e.g.: list with no orders]  | [e.g.: "No orders" message + CTA]     | [e.g.: Assumptions]  | Assumption |

## Error Handling

| ID     | Question / scenario             | Answer                             | Recorded in the spec | Status   |
| ------ | ------------------------------- | ---------------------------------- | -------------------- | -------- |
| CLR-03 | [e.g.: gateway down]            | [e.g.: 503 + retry in 30s]         | [e.g.: PAY-05]       | Resolved |

## Development Decisions

The implementation decisions the development would otherwise stop to ask: scope boundary, new dependency, existing tests in conflict with the new behavior, contract / API change, data migration, how to test. The Execute applies what is here instead of asking.

| ID     | Question / scenario                                        | Answer                                         | Recorded in the spec      | Status     |
| ------ | ---------------------------------------------------------- | ---------------------------------------------- | ------------------------- | ---------- |
| CLR-04 | [e.g.: the export needs a CSV writer: new library?]        | [e.g.: standard library, no new dependency]    | [e.g.: Assumptions]       | Assumption |
| CLR-05 | [e.g.: `test_total_rounds` expects the old rounding]       | [e.g.: the new rule wins; that test is updated] | [e.g.: ORD-03]           | Resolved   |

<!-- Category with no items: replace the table with "N/A because [reason]". -->

---

## Implicit Dimensions

| Dimension                                    | Resolution                              |
| -------------------------------------------- | --------------------------------------- |
| Input validation and limits                  | [Requirement ID / CLR-NN / N/A because ...] |
| Failure / partial-failure states             | [...]                                   |
| Idempotency / retry / duplicate handling     | [...]                                   |
| Authentication boundaries and rate limits    | [...]                                   |
| Concurrency / ordering                       | [...]                                   |
| Data lifecycle / expiration                  | [...]                                   |
| Observability                                | [...]                                   |
| External dependency failure                  | [...]                                   |
| State-transition integrity                   | [...]                                   |

<!-- Medium scope: list only the ones present and add the line "Remaining dimensions N/A for this scope." -->

---

## Developer Checkpoint

- **Status:** Pending
- **Verified by:** [name | automatic advance authorized by the user ("<literal excerpt of the prompt>")]
- **Date:** [YYYY-MM-DD]
- **Notes:** [adjustments requested in the review, or "none"]
```
