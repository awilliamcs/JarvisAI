# Verifier (Execute) - templates

Templates of the artifacts written by the Verifier (Execute) phase. Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. English structure — used when the artifacts' language is not Portuguese (the default). Portuguese structure: [validate-template.pt-BR.md](validate-template.pt-BR.md). The gate (`validate_state.py`) accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/validation.json`). The content follows the language of the artifacts.

---

## Validation report template (`<artefatos>/Plan/[ID_Task]/validation.md`)

```markdown
# [Feature] Validation

**Date**: [YYYY-MM-DD]
**Spec**: `<artefatos>/Plan/[ID_Task]/spec.md`
**Diff range**: [a..b - the right-hand side MUST be the verified HEAD, e.g.: abc123^..HEAD]
**Verifier**: independent subagent (author ≠ verifier)
**Verification**: [full | incremental since <HEAD verificado> - N criteria reused, M re-derived]
**Verdict**: [PASS | FAIL]
<!-- The **Verdict** line is the canonical line that validate_state.py reads. Fill it in with ONE single value.
     A PASS is only accepted if the report is consistent: zero ❌/GAP, >= 1 killed mutation and zero
     survivors in the sensor, zero failures in the gate, real file:line evidence and a diff range
     ending at the current HEAD. -->

---

## Task completion

| Task | Status     | Notes   |
| ---- | ---------- | ------- |
| T1   | ✅ Completed | -       |
| T2   | ✅ Completed | -       |
| T3   | ⚠️ Partial | [Problem] |

---

## Spec-anchored acceptance criteria

| Criterion (WHEN X THEN Y) | Outcome defined in the spec | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| WHEN X THEN Y             | [precise value/state from the spec] | `path/to/test.ts:42` - `expect(result.field).toBe(expected)` | ✅ PASS |
| WHEN A THEN B             | [expected value]     | `path/to/test.ts:88` - `expect(res.status).toBe(400)` | ✅ PASS |
| WHEN C THEN D             | not precisely defined in the spec | - | ⚠️ Spec precision gap |

**Status**: ✅ All acceptance criteria covered / ❌ Gaps present / ⚠️ Spec precision gaps flagged

---

## Discrimination Sensor

| Mutation | File:line | Description | Killed? |
| -------- | --------- | ----------- | ------- |
| 1        | `src/service.ts:42` | Inverted condition `x > 0` → `x >= 0` | ✅ Killed |
| 2        | `src/service.ts:88` | Changed return value `status: 'active'` → `status: 'inactive'` | ✅ Killed |
| 3        | `src/handler.ts:15` | Removed the side-effect call to `notify()` | ❌ Survived → fix task created |
| 4        | `src/price.ts:30` | Rounding swapped `ceil` → `floor` (inherited from `abc1234`: code and test did not change) | ✅ Killed |

**Sensor depth**: [lightweight / P0-full]
**Result**: [N/N killed] - [PASS ✅ | FAIL ❌]

---

## Interactive UAT results (if performed)

| #   | Test        | Result   | Details                                         |
| --- | ----------- | -------- | ----------------------------------------------- |
| 1   | [Test name] | ✅ Pass  | -                                               |
| 2   | [Test name] | ❌ Issue | [The user's literal answer] - Severity: [inferred] |
| 3   | [Test name] | ⏭️ Skip  | [Reason]                                        |

---

## Code quality

| Principle        | Status |
| ---------------- | ------ |
| Minimal code     | ✅     |
| Surgical changes | ✅     |
| No scope creep   | ✅     |
| Follows the patterns | ✅     |
| Spec-anchored outcome check (the verified values match the spec) | ✅ |
| Per-layer coverage expectation met (domain 1:1 with the acceptance criteria; routes happy+edge+error) | ✅ |
| Every test maps to a spec requirement - no orphan test | ✅ |
| Documented guidelines followed: [file(s) or "none - strong defaults applied"] | ✅ |

---

## Edge cases

- [x] Edge case 1: Handled correctly
- [ ] Edge case 2: NOT handled - needs a fix

---

## Gate Check

- **Gate command**: [Build gate command from the Gate Check Commands section of tasks.md]
- **Result**: [X] passed, [Y] failed, [Z] skipped
- **Test count before the feature**: [N]
- **Test count after the feature**: [M]
- **Delta**: [+(M - N) new tests]
- **Skipped tests**: [list with a justification for each one]
- **Failures**: [list with details]

---

## Fix plans (if issues are found)

### Fix 1: [Description of the problem]

- **Root cause**: [What is actually wrong]
- **Fix task**: [Task definition]
- **Priority**: [Blocker/Major/Minor/Cosmetic]

---

## Requirement Traceability Update

Update the requirement statuses in spec.md:

| Requirement | Previous status | New status   |
| ----------- | --------------- | ------------ |
| [FEAT]-01   | Implementing    | ✅ Verified  |
| [FEAT]-02   | Implementing    | ❌ Needs Fix |

---

## Summary

**Overall**: ✅ Ready | ⚠️ Issues | ❌ Not ready

**Spec-anchored verification**: [N/N acceptance criteria matched the outcome of the spec | M spec precision gaps]
**Sensor**: [N/N mutations killed]
**Gate**: [X passed]

**What works**: [List]

**Issues found**: [Problem 1: How to fix it]

**Next steps**: [Action]
```
