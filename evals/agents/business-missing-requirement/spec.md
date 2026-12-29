# Spec - order cancellation

## Problem Statement

Support cannot cancel an order. They need to cancel it while it has not been shipped and to see later why it was cancelled.

## Acceptance criteria

- **CAN-01** WHEN a `pending` or `paid` order is cancelled with a reason THE SYSTEM SHALL set its status to `cancelled`.
- **CAN-02** WHEN an order is cancelled THE SYSTEM SHALL record the reason in the order's notes.
- **CAN-03** IF the order is `shipped` THEN THE SYSTEM SHALL refuse the cancellation with an `OrderError` and keep the status.
- **CAN-04** IF the order does not exist THEN THE SYSTEM SHALL refuse the cancellation with an `OrderError`.

## Out of Scope

- Refund of a paid order (handled by the payment service).
