## This stage: Constitution

Follow `{{dev_references}}/constitution.md` (and `{{dev_references}}/jira.md` for the card `{{key}}`).

- Start with the plan of the stage: `python3 {{jarvis_root}}/scripts/validate_constitution.py --plan --jira {{key}} --company {{company}} --root {{root}}`, and generate or update only what it indicates.
- The card comes from the Jira of the company `{{company}}`. Write its consolidated history where the reference says. If the card cannot be read with this company's credentials, stop with `failed` (`card-other-company`).
- What the reference would confirm with the user about new content of the Constitution that is a decision (not a fact you can read in the code) is a `needs_input`.
- The sizing of the feature is announced in the `summary` of the result file, not asked.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_constitution.py --jira {{key}} --company {{company}} --root {{root}}` exits with 0.
