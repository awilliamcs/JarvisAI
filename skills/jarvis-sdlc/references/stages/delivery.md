## This stage: Delivery

Follow `{{dev_references}}/resume.md`.

- Generate the two documents without asking: `pull-request.md` and `decisions.md` (`delivery_prepare.py --docs {{delivery_docs}}` prepares the package the writers read).
- When the company has a pull request agent, the package carries its rules (`## Pull request rules of the company`): write `pull-request.md` by them, not by the template - the title, the sections, the order and the language they ask for. What they never override: no merge, no approval, the card cited with `Refs`.
- The commits are already published. Do not open the pull request and skip the `open_pr.py` steps of the reference (the check and step 6c): the orchestrator opens one pull request per target branch of the company's agent with the text of `pull-request.md`, in the next step of the pipeline. The merge is always a person's.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_resume.py {{key}} --docs {{delivery_docs}} --company {{company}} --root {{root}}` exits with 0.
