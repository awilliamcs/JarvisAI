# Execute - per-task cycle (worker version)

Operational checklist of the `phase-batch-worker`: the complete per-task cycle, without the orchestration, delegation and Verifier sections of [implement.md](implement.md) (which apply to the orchestrator). When in doubt about a rule, `implement.md` is the complete source - but to execute a batch, this file is enough.

## Before the first task of the batch

1. Confirm the branch (`git branch --show-current`) against the one given in the payload. Different = stop and report.
2. Run the Constitution digest command of the payload **once**, before the first task, and do not run it again in this batch (`--digest execute`: code standards, errors and logs, tests, security, Definition of Done, AI rules, allowed and forbidden dependencies). Its rules beat general preferences. Dependency outside the list = stop and report.
3. Read the development decisions of the payload (the `## Development Decisions` of `clarify.md`, or the `**Decisions**` line of an inline spec): a doubt they settle - an existing test in conflict, a dependency, the scope boundary, a contract, existing data, how to test - is applied, not reported as a blocker. They never override the Constitution.
4. Read [coding-principles.md](coding-principles.md) and, for each task with `Agent` (`Agente` in a Portuguese `tasks.md`) in `Tools`, that agent's conventions section that came in the payload.

**Code: locate before reading.** The payload carries the code graph slice for the batch's tasks (outline of the `Where` files, who uses them, neighboring tests). For whatever is missing: `python3 <jarvis-root>/scripts/code_graph.py outline <arquivo>`, `symbol <Nome>` (body only), `usages <Nome>`, always with `--root <repositório> --company <id>`. No `cat` of the whole file and no blind `sed -n`. The graph locates; before editing an excerpt, read it from the real file, and a `by name`, `stale` or empty answer is confirmed in the code.

**Do not reread.** An excerpt you have read is still in your context: do not open it again. After an `Edit`/`Write`, do not reread the file to confirm (the tool fails when the change does not apply; the gate proves the code). To go back to a point, `grep -n` and `Read` with `offset`/`limit`. Before the commit, `git diff --staged --stat` is the check of the stage - do not print the full diff of what you have just written.

## Per-task cycle (repeat for each task, in order)

### 1. Declare

```
Task: T[N] - [title]
Files: [ONLY the ones in Where]
Approach: [1 sentence]
Success: [how to verify]
```

### 2. Tests first, seen failing (derived from the spec, never from the implementation)

- Write the tests from the task's "Done when" criteria and from the ACs in the spec excerpt. Each criterion → at least one assertion whose value matches the **outcome defined by the spec**.
- Spec without a precise outcome → record a **spec-precision gap** (`Lacuna de precisão da spec`) in the summary; do not write a vague assertion.
- NEVER weaken, delete, skip or disable tests. Genuinely wrong test = stop and report - unless the development decisions of the payload already settle it (e.g. "the new rule wins; that test is updated"): then apply them and name the test and the decision in the summary.
- Task without tests (`Tests: none`) → skip to step 3.
- **Red, before touching any implementation file:**

  ```
  python3 <jarvis-root>/scripts/run_gate.py <ID_Task> --level red --task T[N] --tests "<test files or filter>" --company <id> --root <repositório>
  ```

  It runs the runner only on the new tests (the `Sensor` row; a `Red` row wins) with the verdict inverted: `result=PASS` = the tests failed, recorded as `level: red`. Without that record the gate of step 4 does not run for a task with tests.
  - `result=PASS`: the red counts when each failure is an assertion on the spec's outcome or a symbol this task creates (in a compiled language, the compilation error that names it - no stub just to get an assertion failure). Syntax, import or fixture error = not a red: fix the test and run again.
  - `result=FAIL` or `WARN N test(s) already pass`: the test passes without the implementation. Shallow assertion → strengthen it and run the red again; behavior that already exists → note it in the `Red` field of the summary.
  - No red possible (a refactoring that changes no behavior; a test added for behavior that already exists): skip it and pass `--no-red "<reason>"` to the gate of step 4, and report it in the `Red` field of the summary. Never to get around a test that does not fail.

### 3. Implement (towards the green)

Minimal code to make the tests of step 2 pass and satisfy the criteria. Only the `Where` files. No "while I'm here". Out-of-scope improvements → note them for the "Deferred ideas" field of the summary. Only essential comments, without citing the card, the task or the spec ([coding-principles.md](coding-principles.md) › Comments in the code). Unavoidable deviation from the spec/plan → nothing in the code or in the commit: record it in the `SPEC_DEVIATION` field of the summary (the orchestrator writes `**Spec deviation**` - `**Desvio da spec**` in a Portuguese `tasks.md` - in the task).

### 4. Gate (deterministic)

```
python3 <jarvis-root>/scripts/run_gate.py <ID_Task> --level <check|quick|full> --task T[N] --company <id> --root <repositório>
```

The level is the task's `Gate` field; **the last task of each phase runs, after it, the `check`** (the project compiles and passes lint, without tests). **You never run the `build`**: the whole suite runs once, in the Verifier, after the feature's last commit. The script executes the command from the Gate Check Commands, records `gate-log.jsonl` and fails if the test count dropped, if the skipped tests rose or if a test that existed at the base of the branch is gone or skipped (`GONE` / `SKIP <file>::<test>` in the output: restore the test - you never pass `--allow-decrease` or `--base-ref`; a test that looks wrong goes back to the orchestrator). Exit ≠ 0 = fix it and run again; do not proceed without green. Without a code execution tool, run the command by hand and write the numbers down.

The script takes care of three things by itself - do not redo them: it normalizes the **line endings** (LF/CRLF) of the changed files before running (`EOL ...` in the output); it answers `(cache)` without running when the same code has already passed; it kills the command at the level's **timeout** (`--timeout <s>` if the project needs more).

**No pipe:** never pipe the gate (`| tail`, `| head`, `| grep`) - the exit code becomes that of the last command in the pipe and a failure passes as green. The script's output is already short and ends with the line `run_gate: ... result=PASS|FAIL`. A long Build can run in the background: wait for the completion notice and read the `result=`.

### 5. Post-gate: test adequacy (hard gate, compact output)

Do the four checks; report only the result and the exceptions (the Verifier writes the full table later):

- **Check A (sufficient):** every Done-when criterion/AC in the excerpt covered with `arquivo:linha` (file:line) evidence + assertion expression, targeting the spec's outcome. No located evidence = NOT covered.
- **Check B (not shallow):** no tautologies, no "did not throw an error" as the only assertion, no mock count in place of state. Payload fields verified by value.
- **Check C (necessary):** every test maps back to an AC/edge case/Done-when. Test without an owner = remove it.
- **Check D (guidelines):** the project's testing conventions (Test Coverage Matrix, Constitution) followed.

**Refactor (with the tests green):** clean what the minimal implementation left (duplication, unclear name, needless branch) - only the `Where` files, never the tests, no change of behavior - and run the gate again; nothing to clean = proceed.

Format of the record in your task log: `Adequacy: A [n/n criteria with evidence] · B ok · C ok · D [file | strong patterns]` + one line per ❌/⚠️ (criterion, reason). Some check failed → fix it, run the gate again, redo this review.

### 6. Atomic commit

Code review does not happen per task: it runs once, over the diff of the whole feature, in the Validation stage (`feature-code-reviewer`).

1. Stage only the task's files (`git add <arquivos>` - never `-A`). Check with `git diff --staged --stat`.
2. Validate the message: `python3 <jarvis-root>/scripts/check_commit.py --message "<msg>" --task T[N] [--jira <CHAVE>]` (`--jira` only when the payload carries the card key; the `--task` goes only to the dashboard). Exit ≠ 0 = fix it before anything else. Error `line ending: ...` = `python3 <jarvis-root>/scripts/check_eol.py --staged --fix --root <repositório>`, `git add` the files again and validate once more.
3. Commit exactly that stage. Conventional Commits format:

   ```
   <type>(<scope>): <description in the imperative, lowercase, no period>

   Refs: <CHAVE>        (only when the feature came from a Jira card)
   ```

   The message never cites the task (`T[N]`), spec IDs (requirement, scenario, clarify, decision) or artifacts (`spec.md`, `tasks.md`): they are not versioned. Describe what changed.

4. One commit per task. The skill's artifacts (`tasks.md`, `spec.md`, everything in `<artefatos>`) NEVER go into the commit - they live outside the repository. You do not edit the `tasks.md` (owner: the orchestrator); the task + hash pair in the summary is your record, and the orchestrator writes the `**Hash**` in the task.

### 7. Next task

Failure at any step = stop the batch and report (format in [phase-batch-worker.md](../../../agents/tools/phase-batch-worker.md)). Success = next task of the phase; phase done = next phase of the batch; batch done = report the compact summary.

## Inviolable rules (summary)

- Tests derive from the spec; the implementation adapts to them.
- Red before green: the tests are seen failing (`run_gate.py --level red`) before the first line of implementation.
- The test runner decides, not self-assessment.
- Blast radius: no `git push`, deploy, remote migration - only local commits.
- Never create subagents; never work around a blocker outside the task's scope.
