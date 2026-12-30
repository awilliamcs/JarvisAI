## This stage: Specify

Follow `{{dev_references}}/specify.md`.

- Always write `spec.md` and `clarify.md` in files, whatever the size of the feature (no inline spec): the approver reads them.
- This is where people decide. Every product decision the card and the code do not answer is a `needs_input`, with your recommendation first. Do not turn a decision into an assumption to finish sooner.
- **The Development Decisions of `clarify.md` are exhaustive here.** After the approval, the development does not stop to ask: whatever it would need to decide - the scope boundary, a new dependency, an existing test that asserts the behavior the card changes, a contract or API change, existing data, how to test an area without tests - is either settled now or decided by the development itself, out of a person's sight until the pull request. So read the code of the area and go through every topic of the category: a decision that belongs to a person is a question now (several at once, in `questions`); one the code and the card settle is an `Assumption`, which goes to the approver with the request for the OK and is what the development applies.
- Leave the developer checkpoint of `clarify.md` **pending**: it is filled in after a named approver gives the OK, in the stage `approve`. Do not write `Approved`.
- In the `summary`, give the paths of `spec.md` and `clarify.md` and the sizing; say whether the feature needs the Plan stage.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_spec.py {{key}} --company {{company}} --root {{root}}` exits with 0 (without `--checkpoint`).
