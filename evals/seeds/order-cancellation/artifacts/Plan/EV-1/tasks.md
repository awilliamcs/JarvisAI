# Order cancellation Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `jarvis-dev` skill: **activate it by name and follow its Execute flow and its Critical Rules.** Do not look for the skill's files by path in the file system.

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Spec**: `{artifacts}/orders-service/Plan/EV-1/spec.md`
**Plan**: `N/A - Plan skipped with the user's confirmation: one method in an existing service`
**Status**: Done
**Approved by**: Evals
**Date**: 2026-01-01
**Advance mode**: confirmed
**Language**: en
**Company**: evals
**Profile**: full
**Security**: none
**Execution**: inline

---

## Test Coverage Matrix

| Code Layer | Required Test Type | Test Location Pattern | Run Command |
| ---------- | ------------------ | --------------------- | ----------- |
| Service | unit | `tests/test_service.py` | `python -m unittest discover -s tests` |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Check | End of each phase and tasks without tests | `python -m compileall -q orders` |
| Quick | After tasks with unit tests only | `python -m unittest discover -s tests` |
| Full | After tasks with e2e/integration tests | `python -m unittest discover -s tests` |
| Build | Once, at the end of Execute (Verifier) | `python -m compileall -q orders && python -m unittest discover -s tests` |
| Sensor | Each mutation of the Verifier's sensor | `python -m unittest {tests}` |

## Pre-PR Coverage

| Step | Covered by |
| ---- | ---------- |
| Lint | n/a - the project has no linter |
| Typecheck | n/a - the project has no type checker |
| Build | `python -m compileall -q orders` |
| Tests | `python -m unittest discover -s tests` |

## Acceptance Scenarios

N/A - the service has no interface that can be called from outside; the unit tests cover every criterion.

---

## Execution Plan

### Phase 1: Core implementation

```
T1
```

---

## Task Breakdown

### T1: Cancel an order with a reason

**What**: `OrderService.cancel(order_id, reason)` cancels a pending or paid order and records the reason in its notes.
**Where**: `orders/service.py` (modify), `tests/test_service.py` (modify)
**Depends on**: None
**Reuses**: `OrderService._get`
**Requirement**: CAN-01, CAN-02, CAN-03, CAN-04, CAN-05

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] A pending or a paid order is cancelled and its notes carry `cancelled: <reason>`.
- [x] A shipped order, an unknown order and a blank reason are refused with `OrderError`.

**Tests**: unit
**Gate**: quick
**Hash**: {head}

**Commit**: `feat(orders): cancel an order`
