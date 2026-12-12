## This stage: Tasks

Follow `{{dev_references}}/tasks.md`.

- The approval of the card covers the tasks derived from the approved spec and plan. In the header of `tasks.md`: `Status` = `Approved`; approved by = `{{approval_mark}}`; advance mode = `{{approval_mark}}`; date = today.
- Execution is inline in the next stage: do not propose batches and do not ask about them.
- A task that the approved spec does not cover is a scope change: `needs_input`.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_tasks.py {{key}} --checkpoint --company {{company}} --root {{root}}` exits with 0.
