## This stage: Execute (and the Verifier)

Follow `{{dev_references}}/implement.md`, and `{{dev_references}}/validate.md` for the Verifier.

- Start by reconciling with git: `python3 {{jarvis_root}}/scripts/validate_tasks.py {{key}} --commits --company {{company}} --root {{root}}`. Tasks already committed in a previous session are done; continue from the first one that is not.
- One task at a time, test first: tests from the spec, the red run (`run_gate.py --level red --task T[N] --tests "<new tests>"`: the tests are seen failing before any implementation), the minimal implementation, the task's gate through `run_gate.py` (it does not run for a task with tests and no red), the refactor with the tests green, `check_commit.py`, one commit per task. Commits stay local.
- After the last task, the Verifier runs with an author different from the one who wrote the code: when the tool has subagents, dispatch the verifier as the reference says; when it does not, do the verification yourself by following `{{dev_references}}/validate.md` from the files only, re-deriving every piece of evidence from the code and the test output, as if you had not written them.
- A Verifier FAIL goes through the fix and re-verify loop of the reference. Never edit a test to make it pass.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_state.py {{key}} --company {{company}} --root {{root}}` exits with 0.
