# Acceptance tests (closing of the Validation, before the push)

**Goal**: before the feature's commits leave the machine, prove that the feature **works when the system is running**: the project and the projects it depends on are started with the company's test configuration, each scenario of `## Acceptance Scenarios` of the `tasks.md` is run against them, and what happened becomes evidence next to the delivery documents.

```
... → VALIDATION (gate green, guardrails, custom agent) → ACCEPTANCE TESTS → push → ENTREGA
                                                           ├── run_acceptance.py prepare   (does the stage apply? what runs?)
                                                           ├── run_acceptance.py up        (dependencies in order, then the project)
                                                           ├── acceptance-tester           (fresh subagent: runs the scenarios, saves the evidence)
                                                           ├── run_acceptance.py report    (results.json checked + report.html)
                                                           ├── run_acceptance.py down      (always, whatever happened)
                                                           ├── publish_acceptance.py       (comment + report on the Jira card - asked first)
                                                           └── a scenario failed → fix (Validation mechanism) → again, max. 3 rounds
```

**Difference from the previous checks.** The tests of each task and the Verifier prove the code in pieces, with whatever the unit and integration tests replace. Here nothing is replaced: the real processes, the real addresses, one scenario per behaviour that can be observed from outside. It is not a stage of its own in the statistics: it runs inside the closing of the Validation, as the push does.

**Who does what:** the orchestrator (you) runs the four commands of `run_acceptance.py`, dispatches the `acceptance-tester`, fixes the code when a scenario fails and asks the user what only a person decides. The tester never starts or stops a project, never reads an env file and never changes the feature. `push_feature.py` refuses to publish while `validate_acceptance.py` is red.

---

## When it runs

- **In the full flow**, right after step 7 of the [Validation](final-validation.md) (gate at 0, guardrails and custom agent done) and before step 8 (push).
- **In the compact flow** ([quick.md](quick.md)), only when the `tasks.md` carries the section: it is never required there.
- **It does not apply** - one line in the Validation summary and straight to the push - when `prepare` ends with `result=SKIP`: no tests file for the company, no entry for this repository, no section in the `tasks.md`, `N/A - <reason>` in it, or only `manual` scenarios.

The configuration comes from the company's tests file (`companies[].tests.file` of the usage configuration; `python3 <jarvis-root>/scripts/jarvis_company.py tests <id> --project <repo> --root <repository> --check` shows the resolved profile and what this machine lacks). Nothing of it is asked in the chat.

---

## Process

### 1. Prepare

```bash
python3 <jarvis-root>/scripts/run_acceptance.py prepare <ID_Task> --company <id> --root <repositório>
```

Read the last line and the exit code:

| `result` (exit) | What to do |
| ---------------- | ----------- |
| `READY` (0) | Proceed. Note the `run_dir`, the start order and the number of scenarios |
| `SKIP` (1) | The stage does not apply: say why in one line of the summary and go to the push |
| `INVALID` (3, 4) | The tests file is missing or wrong, or this machine lacks something it names (a repository, an env file, the variable of a secret). **Stop and ask**, showing the lines: fix it and run again · publish without the acceptance tests · stop here <!-- stop:acceptance-invalid --> |
| `BLOCKED` (5) | The project cannot run here: protected environment, or a target / suite not supported yet. Say so in one line of the summary and go to the push - the gate treats it as not applicable |

A secret is never asked for, typed or shown: the output names the **variable** that is missing (`JARVIS_TEST_<COMPANY>_<NAME>`); the person sets it outside the chat.

### 2. Start, run, stop

```bash
python3 <jarvis-root>/scripts/run_acceptance.py up <ID_Task> --company <id> --root <repositório>
```

- `result=UP`: dispatch **one fresh `acceptance-tester`** ([definition](../../../agents/tools/acceptance-tester.md)) with the `ID_Task`, the company id, the repository root, the path of `plan.json` (`<run_dir>/plan.json`), the round number and the path of the guardrails file, when the company has one. Nothing else: the plan carries the scenarios, the addresses and the data.
- `result=FAILED`: a project did not start (the output shows which one, why, and the end of its log, with the secrets masked); what had started was already stopped. A cause in the **feature** (it does not start with the change) is a defect: fix it through step 4. A cause in the environment or in the tests file: **stop and ask** (fix it and run again · publish without the acceptance tests · stop here). A project that already answers before `up` was not started with the test configuration: ask before running again with `--reuse`.

When the tester returns - **whatever it returned, and also when it failed or was interrupted** - stop what was started:

```bash
python3 <jarvis-root>/scripts/run_acceptance.py down <ID_Task> --company <id> --root <repositório>
```

`down` stops only what this run started. Never stop a process, a container or a port by hand.

### 3. Result

The tester runs `run_acceptance.py report` and returns its last line. Run nothing again to "confirm": read the tester's summary.

| `result` | What to do |
| -------- | ----------- |
| `PASS` | Proceed to the push. `manual` scenarios are listed in the summary: a person runs them |
| `FAIL` | Step 4 |
| `INCOMPLETE` | A scenario was not executed (a tool that could not be installed, an address that stopped answering, the time limit). If the cause can be removed, remove it and run the round again; otherwise **stop and ask**: run again · publish without the acceptance tests · stop here |
| `BLOCKED` (tester) | The system was not answering when it started: go back to step 2 |

### 4. A scenario failed (automatic, at most 3 rounds)

For each failed scenario, open its evidence only if the tester's line is not enough, and decide **what is wrong**:

- **The feature** does not do what the requirement says → fix it with the mechanism of the Validation, with no new question ([final-validation.md](final-validation.md) › steps 4, 6 and 7): test first, one gate for the round, one commit per fix, the hash in the `## Fixes` table of `final-validation.md` with source `Acceptance CT-NN`, the Verifier again (incremental) and `validate_validation.py` at 0. Then steps 2 and 3 again, with a **new** tester: every scenario runs again.
- **The scenario** is wrong (the expected result contradicts the spec, or it tests what the feature never promised) → never edit it to make it pass. **Stop and ask**: correct the scenario in a new version of the `tasks.md` · keep it and fix the feature · publish without the acceptance tests.
- **The environment or the data** (a dependency out of date, a recipe that no longer creates the record) → **stop and ask**, as in step 2.

After the **third** round still failing, stop and ask, even in automatic mode: another round · publish without the acceptance tests · stop here. <!-- stop:acceptance-rounds -->

### 5. Publishing without the acceptance tests (only by the user's decision)

Whenever the answer to one of the questions above is to publish anyway, record it - in the question log (`decisions_log.py add ... --kind flow`) and for the gate:

```bash
python3 <jarvis-root>/scripts/validate_acceptance.py <ID_Task> --company <id> --root <repositório> --waive "<who decided and why>"
```

The decision holds for the current HEAD only. It goes into the Validation summary and into the text of the PR (`Acceptance tests: not run - <reason>`). Never record it without the user's answer, in any advance mode.

### 6. Publish the result to the Jira card (asked first)

Only when the feature came from a Jira card, and after the last round (`PASS`, or the round the user decided to publish without fixing). Show the draft:

```bash
python3 <jarvis-root>/scripts/publish_acceptance.py <ID_Task> --company <id> --root <repositório> --dry-run
```

It prints the comment and the name of the attachment and calls nothing. `result=SKIP` (the company's tests file turns the publication off, or the feature has no card) = nothing to ask. Otherwise **ask, in every advance mode** - writing to the card is seen by the whole team: publish to `<KEY>` (recommended) · do not publish. <!-- stop:acceptance-publish --> With the yes, the same command without `--dry-run`:

| `result` (exit) | What to do |
| ---------------- | ----------- |
| `PUBLISHED` (0) | Note the card and the attachment for the summary. A later round rewrites the same comment and attaches the new report |
| `NO_CREDENTIALS` (2) | The company has no API credentials (only the MCP). Publish the text of `--dry-run` as a comment through the Atlassian MCP, after the check of `<jarvis-root>/documents/atlassian-access.md`, and tell the user the path of `report.html` to attach by hand: the MCP does not send attachments |
| `FAILED` (3) | Jira refused or did not answer: show the line and ask - try again · proceed without publishing. Never another site, never the credentials of another company |

What goes to the card is decided by the tests file, not here: with personal data in the environment (`personal_data.env_has_real` not answered or true, and `tracker_allows` not true) the report is **not** attached and the comment carries only the id, the title and the status of each scenario. The publication is not a gate: the push does not depend on it.

### 7. Gate and summary

`push_feature.py` chains `validate_acceptance.py` after the Validation gate: it is green with the last report at `PASS` **on the current HEAD**, with nothing of the run still up, or when the stage does not apply. `result=BLOCKED motivo=acceptance` = one of the steps above is still open; never use `--no-chain` to get past it.

Add one line to the Validation summary ([final-validation.md](final-validation.md) › step 8):

```markdown
- Acceptance tests: [N] passed · [N] manual · round [N] · `<run_dir>/report.html` · card `<KEY>`: published | not published - [reason] | not applicable - [reason] | not run - [reason], user decision
```

**In the PR text.** The Entrega carries the result to whoever reviews the PR: `delivery_prepare.py` writes the state of the acceptance tests on the current HEAD into the package (`## Acceptance tests`: the totals and one line per scenario, or why they did not run), the `pull-request-writer` reports it in `**Acceptance tests:**` of the tests section, and `validate_resume.py` fails a `pull-request.md` without that line when the scenarios ran or were waived. The text never cites a `CT-NN`, a path or the report file - the reviewer has only the repository and the card.

---

## Rules

- **The evidence stays in the artifacts**, in `<artefatos>/Resume/[ID_Task]/acceptance_vN/` - never inside the repository, never in a commit.
- **Never against production**, and never against an address that is not in the plan. An environment marked `protected` in the tests file is refused by `prepare`.
- **Secrets by name only.** No value of a secret in the chat, in a payload, in `plan.json`, in the evidence or in the report; `report` masks what slipped into a text evidence and says where.
- **An env file is a path.** Never read it, copy it or print it. A project whose `env_file` is the default `.env` is warned about by `jarvis_company.py tests`: the scenarios write data.
- **Faithful evidence.** A scenario passes only with a file that proves it; a failure is reported as a failure; an expected result is never adjusted to match what the system does.
- **Without subagents:** run the tester's role yourself, reading its definition in full, after `up` and before `down`. Announce the degradation in one line.
