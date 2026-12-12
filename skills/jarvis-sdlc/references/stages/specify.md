## This stage: Specify

Follow `{{dev_references}}/specify.md`.

- Always write `spec.md` and `clarify.md` in files, whatever the size of the feature (no inline spec): the approver reads them.
- This is where people decide. Every product decision the card and the code do not answer is a `needs_input`, with your recommendation first. Do not turn a decision into an assumption to finish sooner.
- Leave the developer checkpoint of `clarify.md` **pending**: it is filled in after a named approver gives the OK, in the stage `approve`. Do not write `Approved`.
- In the `summary`, give the paths of `spec.md` and `clarify.md` and the sizing; say whether the feature needs the Plan stage.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_spec.py {{key}} --company {{company}} --root {{root}}` exits with 0 (without `--checkpoint`).
