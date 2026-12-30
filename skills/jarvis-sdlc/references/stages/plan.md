## This stage: Plan (optional)

Follow `{{dev_references}}/plan.md`.

- The flow's own sizing rule decides whether the Plan runs. When it says the Plan is skipped for this feature, do nothing else and write the result file with `"status": "done", "skipped": true` and the reason in the `summary`.
- A new dependency or anything that changes the Constitution is a `needs_input` - asked here, together with the other open decisions of the stage in `questions`; one already settled in the Development Decisions of `clarify.md` or in an earlier answer is not asked again.
- Leave the Architectural Review **pending**: it is filled in after the approver's OK, in the stage `approve`.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_plan.py {{key}} --company {{company}} --root {{root}}` exits with 0 (without `--checkpoint`).
