## This stage: Delivery

Follow `{{dev_references}}/resume.md`.

- Generate the two documents without asking: `pull-request.md` and `decisions.md` (`delivery_prepare.py --docs {{delivery_docs}}` prepares the package the writers read). The QA Tests document is not part of the stage.
- The commits are already published. Do not open the pull request: the text of `pull-request.md` is what the next step of the pipeline uses to open it.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_resume.py {{key}} --docs {{delivery_docs}} --company {{company}} --root {{root}}` exits with 0.
