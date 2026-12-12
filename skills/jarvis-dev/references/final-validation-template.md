# Validation - template

Template of the Validation stage report. English structure — used when the artifacts' language is not Portuguese (the default). Portuguese structure: [final-validation-template.pt-BR.md](final-validation-template.pt-BR.md). The gate accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`). Mandatory reading when CREATING the artifact; when updating, read only the section that is going to change. The section titles, the field labels (`**Verdict**`, `**Diff range**`, `**Findings**`, `**User decision**`), the `N-NN` and `RN-NN` IDs and the statuses are read by `validate_validation.py` - do not rename them (the content follows the language of the artifacts).

---

## Template: `<artefatos>/Plan/[ID_Task]/final-validation.md`

```markdown
---
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
---

# Final validation of [Feature Name]

<!-- **Verdict**: APPROVED only with the last round clean (zero High/Medium, business all ✅ or ➖) and the Verifier at PASS on HEAD. A single value. -->
**Verdict**: [APPROVED | REJECTED]
**Diff range**: `[first-commit]^..HEAD`
**Branch**: `[feature]` · **Base**: `[main]`
**Rounds**: [N]/5
**Verifier re-run**: [yes - validation_vN PASS | no - no fix]
**Verifiers**: [independent subagents | orchestrator in degraded mode - no subagents]
<!-- Only when round 5 did not come out clean and the user decided (sixth round, manual adjustment or accepted risk). Otherwise, delete the line. -->
**User decision**: [what was decided, by whom and when]

## Request and sources

- **User request:** [what was requested, faithful to the prompt]
- **Jira card:** [`Constitution/jira/<chave>.md` | N/A because the feature did not come from a card]
- **Spec:** `Plan/[ID_Task]/spec.md` · **Clarify:** [`clarify.md` | N/A] · **Decisions:** [AD-NNN | none]

## Business validation

<!-- Table of the last round of the business-validator. Status: ✅ Met · ⚠️ Partial · ❌ Not met · ➖ Out of the agreed scope.
     ✅ requires a real file:line; ➖ requires where it was agreed (spec › Out of Scope, CLR-NN, AD-NNN). APPROVED does not coexist with ⚠️ or ❌. -->

| ID | Requested item | Source | Status | Implementation | Test |
| -- | -------------- | ------ | ------ | -------------- | ---- |
| N-01 | [what was requested, in business language] | [card / request / spec AUTH-01 / BR-004] | ✅ Met | `[src/x.ts:42]` | `[tests/x.spec.ts:10]` - `[expect(r.status).toBe(201)]` |
| N-02 | [item excluded from the scope] | [card] | ➖ Out of the agreed scope | [spec › Out of Scope] | - |

### Delivered without being requested

[None. | `file:line` - what it is - kept because <it supports item N-NN> | removed in commit `abc1234`]

## Code review

<!-- One subsection per round of the feature-code-reviewer (maximum 5). Every finding has a resolution:
     Fixed + commit, or Discarded - <reason> (a discarded High only with "approved by the user"). -->

### Round 1

**Findings**: High [N] · Medium [N] · Low [N]

| ID | Level | Location | Principle | Resolution | Commit |
| -- | ----- | -------- | --------- | ---------- | ------ |
| R1-01 | High | `[src/a.ts:12]` | [Bug - empty list not handled] | Fixed | `[abc1234]` |
| R1-02 | Low | `[src/b.ts:8]` | [KISS] | Discarded - [the name follows the module's pattern] | - |

### Round 2

**Findings**: High 0 · Medium 0 · Low 0

No findings.

## Fixes

<!-- One commit per fix (findings resolved by the same change go together). This table is the record
     that makes validate_state.py recognize the commit - the approved tasks.md does not gain new tasks. -->

| Commit | Source | What changed | Gate |
| ------ | ------ | ------------ | ---- |
| `[abc1234]` | [R1-01, N-03 | Verifier] | [handles the empty list in the export] | [quick exit 0, 42 tests] |

<!-- No fix: replace the table with "N/A because no fix was needed." -->

## Summary

[2-4 sentences: the verdict, what the business validation confirmed, what the code review found and fixed, and what was recorded as a lesson.]
```
