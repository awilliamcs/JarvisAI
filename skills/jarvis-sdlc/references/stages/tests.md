## This stage: acceptance tests

Follow `{{jarvis_root}}/agents/tools/acceptance-tester.md` as your own role in this stage: read it in full before anything else. The orchestrator has already prepared the run and started the project and the projects it depends on; it stops them when this stage ends.

- The plan of the run is the `plan.json` whose path is in the section "Acceptance tests: round N" of this prompt. Read it once, at the start.
- Run every scenario of the plan against the addresses it gives, save the evidence in its `evidence_dir`, write its `results` file and run `python3 {{jarvis_root}}/scripts/run_acceptance.py report {{key}} --company {{company}} --root {{root}}`.
- Nobody is at the keyboard: the browser runs headless, and a scenario that needs a person (an interactive login) is `not-run` with the reason.
- **Do not start, restart or stop anything**, do not read an env file and do not print a variable. A secret is read inside the suite from the variable the plan names.
- **Do not change the code of the feature**, a scenario or an expected result. A scenario that fails is the result of this stage: the orchestrator sends it to a fix and runs the scenarios again.
- Do not comment on the card and do not attach anything: the orchestrator publishes the result.

This stage is finished (`status: done`) when the report was written, **whatever its result** (`PASS`, `FAIL` or `INCOMPLETE`): put that word and the counts in the `summary`. Stop with `failed` only when the report could not be written at all (the system does not answer on the addresses of the plan: say which one).

**Exit gate:** `run_acceptance.py report` ended with `result=PASS`, `result=FAIL` or `result=INCOMPLETE` (not `INVALID`).
