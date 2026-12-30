# Specification of order cancellation

## Problem Statement

Support cannot cancel an order today. They need to cancel an order while it has not been shipped and, later, to see why it was cancelled.

## Goals

- [ ] Support cancels a pending or paid order in one call.
- [ ] Every cancelled order shows the reason it was cancelled.

## Out of Scope

| Feature | Reason |
| ------- | ------ |
| Refund of a paid order | Handled by the payment service |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --------------------- | -------------- | --------- | ---------- |
| A cancellation without a reason | Refused with `OrderError` | BR-004 requires the reason | y |
| The refund of a cancelled paid order (CLR-03) | Stays with the payment service, which reads the cancelled status | This service does not move money | y |

**Open questions:** none - all resolved or recorded above.

---

## User Stories

### P1: Cancel an order ⭐ MVP

**User Story**: As a support agent, I want to cancel an order that was not shipped so that the customer is not charged for it.

**Why P1**: it is the whole feature.

**Acceptance Criteria** (each line is an EARS pattern):

1. **CAN-01** WHEN a `pending` or `paid` order is cancelled with a reason THEN system SHALL set its status to `cancelled`.
2. **CAN-02** WHEN an order is cancelled THEN system SHALL record the reason in the order's notes as `cancelled: <reason>`.
3. **CAN-03** IF the order is `shipped` THEN system SHALL refuse the cancellation with an `OrderError` and keep the status.
4. **CAN-04** IF the order does not exist THEN system SHALL refuse the cancellation with an `OrderError`.
5. **CAN-05** IF the reason is empty or blank THEN system SHALL refuse the cancellation with an `OrderError`.

**Independent Test**: create an order, cancel it with a reason and read its status and notes.

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| CAN-01 | P1: Cancel an order | Tasks | In Tasks |
| CAN-02 | P1: Cancel an order | Tasks | In Tasks |
| CAN-03 | P1: Cancel an order | Tasks | In Tasks |
| CAN-04 | P1: Cancel an order | Tasks | In Tasks |
| CAN-05 | P1: Cancel an order | Tasks | In Tasks |

**Coverage:** 5 in total, 5 mapped to tasks, 0 not mapped

---

## Success Criteria

- [ ] Support cancels an unshipped order without asking engineering.
- [ ] Every cancelled order shows why it was cancelled.
