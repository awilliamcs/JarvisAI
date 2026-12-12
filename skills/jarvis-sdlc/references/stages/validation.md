## This stage: Validation

Follow `{{dev_references}}/final-validation.md`.

- Business validation and code review of the whole feature, with the fixes of each round committed locally. When the tool has subagents, dispatch the two verifiers as the reference says; when it does not, run the two reviews yourself, one after the other, each one from the files and the diff of the feature's range only.
- **Do not push.** The reference closes this stage with `push_feature.py`; in this flow the orchestrator runs the push as the next stage.
- The company's custom agent of the stage, when configured, runs as the reference says. The check of the company's guardrails does **not** run here: the orchestrator runs it after this stage (section "Guardrails of the company" of this prompt, when the company has them).

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_validation.py {{key}} --company {{company}} --root {{root}}` exits with 0.
