# Discuss (Specify) - templates

Templates of the artifacts written by the Discuss (Specify) phase. Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. English structure — used when the artifacts' language is not Portuguese (the default). Portuguese structure: [discuss-template.pt-BR.md](discuss-template.pt-BR.md). The gate (`validate_spec.py`) accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`).

---

## Template: `<artefatos>/Plan/[ID_Task]/context.md`

```markdown
# Context of [Feature]

**Collected on:** [date]
**Spec:** `<artefatos>/Plan/[ID_Task]/spec.md`
**Status:** Ready for Plan

---

## Feature Boundary

[Clear statement of what this feature delivers - the scope anchor coming from spec.md]

---

## Implementation Decisions

### [Area 1 that was discussed]

- [Specific decision made]
- [Another decision, if applicable]

### [Area 2 that was discussed]

- [Specific decision made]

### [Area 3 that was discussed]

- [Specific decision made]

### Agent's Discretion

[Areas in which the user explicitly said "you decide" - the agent has flexibility here during the plan/implementation]

### Declined / Undiscussed Gray Areas → Assumptions

[Gray areas that the user declined to discuss or that were not covered. Each entry is written in the spec's Assumptions & Open Questions section with the default chosen by the agent and the rationale - not silently left unresolved.]

---

## Specific References

[Any "I want it like X" moments, product references, specific behaviors, interaction patterns mentioned during the discussion]

[If there are none: "No specific requirement - open to standard approaches"]

---

## Deferred Ideas

[Ideas that came up during the discussion, but belong to other features/phases. Recorded here so that they are not lost, but explicitly out of scope]

[If there are none: "None - the discussion stayed within the feature's scope"]
```
