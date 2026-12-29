## This stage: fix the findings of the review

Follow the fix procedure of `{{dev_references}}/final-validation.md` (the part that handles the findings of a round).

- Fix every finding listed in this prompt, and only them. A finding you can show to be wrong is recorded as discarded with the reason only when its level is Medium or Low; a High finding is fixed - when it cannot be, stop with `needs_input` (`finding-discard`).
- A fix that changes behavior starts with its test, seen failing before the fix (`run_gate.py {{key}} --level red --stage validation --tests "<new test>"`). One commit per fix, through `check_commit.py`, with the tests that prove it. Commits stay local: the orchestrator pushes.
- Record the round in `final-validation.md` as the reference says (findings, resolution of each, commits of the fixes), so that the report stays true to the code.
- Never weaken or delete a test to make a finding go away.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_validation.py {{key}} --company {{company}} --root {{root}}` exits with 0.
