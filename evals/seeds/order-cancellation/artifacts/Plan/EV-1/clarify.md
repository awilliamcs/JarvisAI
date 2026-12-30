# Clarify of order cancellation

**Spec:** `{artifacts}/orders-service/Plan/EV-1/spec.md`
**Scope:** Medium
**Run on:** 2026-01-01

Structured pass to remove ambiguity. Every answer is recorded in the spec.

**Status:** `Resolved` (became a criterion in the spec) · `Assumption` (default in the spec's Assumptions) · `N/A` (does not apply, with a justification)

---

## Edge Cases

| ID | Question / scenario | Answer | Recorded in the spec | Status |
| -- | ------------------- | ------ | -------------------- | ------ |
| CLR-01 | A cancellation with an empty or blank reason | Refused with `OrderError`: support must always say why | CAN-05 | Resolved |

## Empty States

N/A because the feature lists nothing.

## Error Handling

| ID | Question / scenario | Answer | Recorded in the spec | Status |
| -- | ------------------- | ------ | -------------------- | ------ |
| CLR-02 | Cancelling an order that was already shipped | Refused with `OrderError`, the status stays `shipped` | CAN-03 | Resolved |

## Development Decisions

| ID | Question / scenario | Answer | Recorded in the spec | Status |
| -- | ------------------- | ------ | -------------------- | ------ |
| CLR-03 | A paid order is cancelled: does this service refund it? | No: the refund stays with the payment service, which reads the cancelled status | Out of Scope | Assumption |

---

## Implicit Dimensions

| Dimension | Resolution |
| --------- | ---------- |
| Input validation and limits | CAN-05 |
| State-transition integrity | CAN-01, CAN-03 |
| Observability | One log line per cancellation, with the order id |

Remaining dimensions N/A for this scope.

---

## Developer Checkpoint

- **Status:** Approved
- **Verified by:** Evals
- **Date:** 2026-01-01
- **Notes:** none
