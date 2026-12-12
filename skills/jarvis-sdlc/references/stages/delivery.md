## This stage: Delivery

Follow `{{dev_references}}/resume.md`.

- Generate the three documents without asking: `pull-request.md`, `qa-tests.md` and `decisions.md`.
- The commits are already published. Do not open the pull request: the text of `pull-request.md` is what the next step of the pipeline uses to open it.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_resume.py {{key}} --docs {{delivery_docs}} --company {{company}} --root {{root}}` exits with 0.
