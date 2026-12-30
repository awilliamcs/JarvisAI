# Execute

**Goal**: Implement ONE task at a time, test first. Surgical changes. Verify. Commit. Repeat.

This is where the code gets written. Every task follows the same cycle, which is TDD at the size of a task: plan → tests → **red** (the tests are seen failing) → implement → **green** (the gate) → **refactor** → commit. Verification is part of each task, not a separate phase.

---

## MANDATORY: Before Starting Any Implementation

**Entry gate:** `python3 <jarvis-root>/scripts/validate_tasks.py <feature> --checkpoint` must exit with 0 - the `tasks.md` exists, is structurally valid and was approved by the user. Without a `tasks.md`, or with the checkpoint failing, STOP and go back to [Tasks](tasks.md): the phase is mandatory in every scope and Execute never replaces it with an inline list.

**The feature's own working folder** - `python3 <jarvis-root>/scripts/worktree.py ensure <ID_Task> --company <id> --root <repositório>`, once, before the first change to the code (SKILL.md rule 15). It prints `result=CREATED|EXISTING|MAIN|DISABLED path=<pasta>`: from then on every edit, every git command and every script of the feature runs in `<pasta>` (`--root <pasta>`), and the folder goes into the Handoff (`**Worktree**`). A worker receives the folder in its payload and never runs `ensure` itself. `folder in use by feature X` from a gate or from `check_commit.py` means you are in another feature's folder: stop and use this feature's worktree; never unlock another feature's folder.

**Read the Constitution digest** - `python3 <jarvis-root>/scripts/validate_constitution.py --digest execute --company <id>` (code standards, errors and logs, tests, security, Definition of Done, AI rules, allowed and forbidden dependencies; see [constitution.md](constitution.md)). The rules there take precedence over the general preferences in [coding-principles.md](coding-principles.md). Need a dependency outside the allowed list? Stop and ask. Run it once per execution of the stage. A worker runs the same command itself, once, at the start of its batch - the payload carries the command, never the text (the Verifier runs `--digest verifier`).

**Development decisions - read them before the first task.** The implementation decisions were taken in the Specify, so that the Execute does not stop for them: the `## Development Decisions` section of `clarify.md` (`## Decisões de Desenvolvimento` in a Portuguese one) or, with an inline spec, the `**Decisions**` line of the `tasks.md` header (`**Decisões**`). When a doubt comes up during a task - an existing test that asserts the old behavior, a dependency, the scope boundary, a contract, existing data, how to test - look there first: a doubt the decisions settle is **applied, not asked**, and you say in the task's report which decision you applied. Only what they do not settle is asked, as the stop points below say. The decisions never override the Constitution: a dependency outside its allowed list is still an amendment.

**Read [coding-principles.md](coding-principles.md) and state:**

1. **Assumptions** - What am I assuming? Is there any uncertainty?
2. **Files to change** - List ONLY the files this task requires
3. **Success criteria** - How will I verify that this works?

⚠️ **Do not proceed without stating this explicitly.**

---

## Process

**Batch worker context:** when the task runs inside a `phase-batch-worker`, the worker follows the lean cycle in [implement-worker.md](implement-worker.md) and receives the payload described in [delegation.md](delegation.md) (execute digest, the batch's spec/plan excerpt, conventions of the tasks' agents). It executes ALL the tasks of the batch in order, reports a compact summary with STATUS and does NOT edit the `tasks.md` (owner: the orchestrator).

### Before implementing: execution mode (inline or batches)

The decision was already made when the `tasks.md` was approved: the header records `**Execution**: inline | batches (N workers)` (`**Execução**: inline | lotes (...)` in a Portuguese `tasks.md`) ([tasks.md](tasks.md) steps 6-7, [delegation.md](delegation.md)). With `batches`, pack the phases into batches of ~7 tasks and dispatch one `phase-batch-worker` per batch, in sequence; with `inline` (up to 3 tasks or the user declined), execute it yourself. If the header does not record the decision and the feature has 4 tasks or more, make the offer now, once, and record the answer in the header. Skip this check if you are already a worker executing a delegated batch.

### 0. There is no Execute without `tasks.md`

Execute always starts from the approved `tasks.md`. If, during implementation, a step comes up that is not in any task, do not do it on the side: stop, explain it to the user and propose updating the `tasks.md` (a new task or an adjustment), run `validate_tasks.py` and get approval before going on.

### 1. Pick the Task

From the `tasks.md`. The user specifies it ("implement T3") or you suggest the next available one.

### 2. Check the Dependencies

Check the task's dependencies in the `tasks.md`.

❌ If blocked: "T3 depends on T2, which is not done. Should I do T2 first?"

**Task agent:** if the task defines `Agent` (`Agente` in a Portuguese `tasks.md`) in `Tools` (other than NONE), load **only** that agent's conventions section - `python3 <jarvis-root>/scripts/agent_conventions.py <nome>` (exit 1 = agent without the section: the script prints the `description` as a fallback) - and follow it in this task. Never load the agent's whole definition. This does not replace anything in this cycle: spec-derived tests seen failing first (the red), gate, post-gate review and atomic commit remain mandatory; in a conflict, the execution contract wins.

### 3. State the Implementation Plan

Before writing code:

```
Files: [list]
Approach: [short description]
Tests: [the test list - one line per "Done when" criterion / AC / edge case: criterion → test name]
Success: [how to verify]
```

The test list comes before any code: it is what step 4 writes and what step 4a sees failing. A task with `Tests: none` has no list.

**Locate before reading.** Before opening the task's files, `python3 <jarvis-root>/scripts/code_graph.py slice <feature> --task T[N] --root <repositório> --company <id>` returns the outline of each file in `Where` (symbols with line numbers), who uses them and the neighboring tests; for a new file, the neighbors that show the pattern to follow. From there, `symbol <Nome>` brings only the function body and `usages <Nome>` the callers. Read the excerpt, not the file. Before **editing**, the excerpt to change is always read from the real file ([code-analysis.md › Doubt rule](code-analysis.md#doubt-rule-trust-the-graph-or-consult-the-code)).

### 4. Write the Tests first (derived from the spec, not from the implementation)

If the task includes tests (per the Tests field and the **Test Coverage Matrix** in tasks.md):

1. Write the test file(s) covering the task's acceptance criteria.
2. The tests MUST be derived from the task's "Done when" criteria and from the ACs in `spec.md` - **not** from the implementation. Each test encodes what the spec requires; never write tests by reading the code and asserting what it currently does.
3. Each acceptance criterion in "Done when" maps to at least one test assertion whose asserted value matches the **outcome defined by the spec**. When the spec does not define a precise outcome, record it as a **spec precision gap** (`Spec precision gap`) instead of writing a vague assertion and passing silently.
4. The edge cases in spec.md that apply to this task also get test cases.

**HARD CONSTRAINTS (test integrity - never violate):**

- Do NOT weaken assertions (making them less specific so they pass more easily)
- Do NOT delete or skip test cases
- Do NOT use the test framework's skip/disable/pending mechanism to get around failing tests

If a test is genuinely wrong (it tests the wrong behavior according to the spec), first check the development decisions: when they already settle it (e.g. "the new rule wins; that test is updated"), apply them and name the test and the decision in the task's report. Otherwise STOP and ask the user <!-- stop:test-wrong -->
before modifying it. Never change a test silently.

If the task does NOT include tests (e.g. entities only, configuration only), skip to Step 4b.

### 4a. Red (see the tests fail before any implementation - MANDATORY)

The tests exist and the implementation does not. Run them now, through the script, and see them fail:

```
python3 <jarvis-root>/scripts/run_gate.py <ID_Task> --level red --task T[N] --tests "<test files or filter>" --company <id> --root <repositório>
```

The script runs the `Sensor` row of the Gate Check Commands (the runner only on `{tests}`; a `Red` row, when the table has one, wins) with the **verdict inverted**: the tests failing is `result=PASS`, and the run goes to the gate-log as `level: red`. That record is the proof that the tests came first: in a `tasks.md` with `**Cycle**: tdd`, the gate of step 5 does not run for a task with tests that has no red, and `validate_state.py` fails the feature.

1. **`result=PASS`: read why it failed.** A red counts when each failure is an **assertion** on the outcome the spec defines, or a **symbol the task creates** and that does not exist yet (in a compiled language the red is usually the compilation error that names that symbol - do not write a stub only to turn it into an assertion failure). A syntax error in the test, a wrong import, a broken fixture or a failure in a test that is not yours is not a red: fix the test and run it again.
2. **`result=FAIL`: the tests pass without the implementation.** They prove nothing about the task. Either the assertion is shallow (strengthen it - Check B of step 6 - and run the red again) or the behavior already exists (say so; that test is not what proves this task).
3. **`WARN N test(s) already pass`** next to a red: ask the question of item 2 about each of them.
4. **Task that cannot have a red:** a refactoring that changes no behavior (the existing tests stay green before and after) and a test added for behavior that already exists (a coverage gap ranked by the Verifier). Skip this step and give the reason to the gate of step 5: `--no-red "<reason>"`. The Verifier reads every `--no-red` of the feature; never use it to get around a test that does not fail.

Do not touch the implementation files before the red is recorded. From the red on, the tests of the task are frozen: the HARD CONSTRAINTS of step 4 apply.

### 4b. Implement (towards the green)

Write the minimal implementation needed to satisfy the task's success criteria: make the tests of step 4a pass (when there are any) and meet the defined checks/gates when there are no direct tests.

**HARD CONSTRAINTS:**

- The test integrity rules from step 4 still apply: do NOT weaken, delete or skip/disable tests. The tests are the spec - the implementation adapts to them, not the other way around.
- Modify a test only to fix a genuinely wrong assertion, and ask the user first - unless the development decisions already settle it (step 4).
- Minimal code to pass - the cleanup comes after the green (step 6, Refactor); a larger restructuring is a refactoring task

Follow [coding-principles.md](coding-principles.md):

- The simplest code that works
- Change ONLY the listed files
- No scope creep
- Comments only when essential, without citing the card, the task or the spec (section "Comments in the code")

### 5. Gate Check (VERIFY - the green)

Run the task's gate through the script, not by hand. This is MANDATORY - not "if applicable". It is the green of the cycle: with `**Cycle**: tdd` in the header of the `tasks.md`, the gate of a task whose `Tests` is not `none` fails before running (`... result=FAIL (no red)`) when the gate-log has no red of that task (step 4a). Run the red, or pass `--no-red "<reason>"` in one of the two cases of step 4a item 4.

```
python3 <jarvis-root>/scripts/run_gate.py <ID_Task> --level <check|quick|full> --task T[N] --company <id> --root <repositório>
```

1. The level is the task's `Gate` field; the **last task of each phase** runs, after it, the `check` (the project compiles and passes lint, without repeating the suite). The **full Build does not run per task or per phase**: it runs once, in the Verifier (step 9). The script reads the command from the **Gate Check Commands** section of tasks.md, executes it, records `Plan/[ID_Task]/gate-log.jsonl` (exit, total, passed, failed, skipped) and **fails if the test count dropped** compared with the previous records - silent deletion of tests becomes a deterministic error, not a memory check (the Quick with a `{changed...}` slice is left out of this count: each task runs different tests). The count alone does not see a test that stopped running while the total stays the same, so the script also **fails when the skipped tests rose** and **when a test that existed at the base of the branch is gone or gained a skip marker**: the names are compared statically with the merge-base of the branch (slice or not, and even when the command had nothing to run), and the output lists them as `GONE` / `SKIP <file>::<test>`. Old `tasks.md`, without the Check row: the script falls back to the Build and warns.

   **What the script already does for you (do not repeat it by hand):**
   - **Line endings:** before running, it normalizes LF/CRLF of the changed files (`EOL ...` in the output) - the CRLF error that used to break lint and force the gate to be redone. Do not run `check_eol.py` on your own.
   - **Same tree, same result:** if this gate (or a Build) has already passed for exactly this code, it answers `(cache)` and does not run again. Do not try to work around it; `--no-cache` is only for a flaky test or an external dependency.
   - **Timeout:** a hung command is killed at the level's limit and the gate fails (`--timeout <s>` for a project whose build takes longer than the default).
2. A non-zero exit code = STOP. Fix the failure. Run it again. Do not proceed until it passes. An intentionally lower count, more skipped tests or a test of the base that the task really removes, renames or disables (genuinely wrong test, confirmed with the user as the test integrity constraints above require) needs `--allow-decrease "<motivo>"`: the names accepted go to the gate-log and are not pointed out again. Never pass it on your own to get a green gate - restore the test - and never use `--base-ref` to move the base of the comparison.
   **No pipe:** never pipe the gate (`| tail`, `| head`, `| grep`) - the exit code becomes that of the last command in the pipe and a failure passes as green. The script's output is already short and ends with the line `run_gate: ... result=PASS|FAIL`. A long Build can run in the background: wait for the completion notice and read the `result=`.
3. Without a code execution tool, run the command from the Gate Check Commands by hand and write the numbers down in the task log.

**Tiered gates (from the Gate Check Commands section of tasks.md):**

| The task includes                      | Gate level           | What runs                                                    |
| -------------------------------------- | -------------------- | ------------------------------------------------------------ |
| Unit tests only                        | Quick                | Lint/typecheck of the changed files + related tests          |
| E2E or integration tests               | Full                 | Unit tests + E2E of the feature's areas                      |
| No tests (config, entities etc.)       | Check                | Project compilation/typecheck + lint, without tests          |
| Tests written, before implementing     | Red                  | The runner only on the new tests - expected to fail (step 4a) |
| Last task of a phase                   | its own + Check      | Closes the phase with the project compiling and lint-clean   |
| End of Execute (Verifier, step 9)      | Build                | Build + lint + all the tests - once, at the final HEAD       |

Why the Build left the end of the phase: measured over 51 features, it was 64% of the gate time and 20% of that time was green Builds repeated over code that had not changed. The whole suite remains mandatory before the PASS; what changed is how many times it runs.

The gate check is deterministic. The test runner decides whether the code is correct,
not the agent's self-assessment.

### 6. Post-Gate Review

After the gate check passes:

1. Check the test count: are there at least as many test cases as before, with none of them skipped? (prevents silent deletion; the gate compares the names with the base of the branch)
2. Check whether the implementation diverged from the spec/plan (SPEC_DEVIATION). The deviation does **not** go into the code or into the commit message: record it in the task's block in the `tasks.md`, together with the hash in step 7:

```
**Spec deviation**: [what diverged] - [why the deviation was necessary]
```

   (`**Desvio da spec**` in a Portuguese `tasks.md`.)

   If the code needs to explain the choice to whoever reads it, the comment describes the rule or the constraint itself, without citing the spec.

3. **Refactor (with the tests green).** The implementation was the minimum to pass; now clean what it left: duplication, a name that does not say what it does, a branch that can go. "Would a senior engineer flag this as too complicated?"
   - Yes → Simplify - only the task's `Where` files, never the tests, no change of behavior - and run the gate again
   - No → Proceed (an unchanged tree needs no new gate)

4. **Test Adequacy Review (MANDATORY - hard gate).**

   A task cannot be committed or marked as done until the four checks below pass. The tests must be **necessary** (every test traces back to a requirement) and **sufficient** (every requirement is covered). The scope limit is the feature's spec - do not test beyond it.

   **Check A - Sufficient coverage (depth per layer).** Build this table for your own verification (only the ❌/⚠️ rows go to the chat):

   | Done-when criterion / spec AC / listed edge case | `file:line` + assertion expression | Outcome defined by the spec | Covered? |
   | ------------------------------------------------ | ---------------------------------- | --------------------------- | -------- |
   | [criterion from the task or the spec] | `path/to/test.ts:42` - `expect(result.field).toBe(expected)` | [expected value from the spec] | ✅ Yes / ❌ No / ⚠️ Spec precision gap |

   **Evidence-or-zero rule:** Each covered cell MUST cite the exact `file:line` where the assertion lives AND reproduce the assertion expression (not just the `describe`/`it` name). A criterion without located `file:line` evidence counts as **NOT covered**; the task cannot be marked as done. Do not declare a criterion missing without first searching the test files - show the search before concluding that it is missing (mirror: evidence or zero, never a guess).

   **Spec-anchored outcome check:** For each covered criterion, derive the expected outcome from `spec.md` (or from the task's "Done when" field) and confirm that the value asserted by the test matches it - not merely that an assertion exists. When the spec defines a precise outcome (e.g. a specific status code, the specific value of a field, a specific error message), the test assertion MUST target exactly that outcome. When the spec does not define a precise outcome, mark the cell as **⚠️ Spec precision gap** and add a note; do NOT silently pass a vague assertion as if it were covered.

   Every "Done when" criterion, every acceptance criterion in spec.md and every listed edge case that applies to this task must map to at least one concrete test assertion. Apply the layer's Coverage Expectation per the Test Coverage Matrix:

   - Domain / service layer: assertions map 1:1 to the spec's ACs; every listed edge case has a dedicated test.
   - Route / controller / e2e layer: every route the task adds or modifies must have a happy-path test, a test for each listed edge case and a test for each documented error/failure path.

   No criterion is left unverified.

   **Check B - Non-shallowness test.** Reject each of the following shallow patterns:
   - Tests without an assertion or tautologies in the style of `expect(true)` / `expect(1).toBe(1)`
   - "No error thrown" as the only assertion - unless not throwing an error IS the specified behavior
   - Asserting only mock call counts when what the criterion requires is the real output/state
   - Happy path only when the task's "Done when" or spec.md lists edge cases

   **Payload/conjunction rule.** For each field named in an emitted event, returned object or persisted record, apply a separate check:
   1. Open the object built at its `file:line` and confirm that the field is present in the assertion.
   2. Confirm that the assertion targets the field's **value or state**, not just the call that produced it.
   3. The presence of an `emit(...)` / `return ...` / `save(...)` call does NOT prove the field - only an assertion on the result does.
   4. Asserting that a method was called (spy/mock) != asserting the resulting state. Both may be needed; neither replaces the other.

   Apply this check to every criterion that carries a payload before marking it as covered.

   **Stack-agnostic test:** An assertion is shallow if it would still pass under a plausible *wrong* implementation. If that is the case, strengthen it before committing.

   **Check C - Necessary (no tests beyond the spec).** Map each test back to a spec AC, a listed edge case or a "Done when" criterion. Build this table for your own verification:

   | `file:line` + assertion expression | Maps to (AC / edge case / Done-when criterion) | Keep? |
   | ---------------------------------- | ---------------------------------------------- | ----- |
   | `path/to/test.ts:42` - `expect(result.field).toBe(expected)` | [requirement ID or criterion text] | ✅ Keep / ❌ Remove |

   Any test that maps to nothing → remove it. A test without a requirement is scope creep - it proves nothing about the feature and expands the scope beyond the spec. Do not write speculative "what if" tests, do not test framework or library behavior and do not duplicate an assertion that is already covered in another layer for the same scenario.

   **Check D - Compliance with the guidelines.** If project quality/testing guidelines were found in step 0 of step 1.5 of tasks.md, check that this task's tests comply with them (naming conventions, file location, coverage thresholds etc.). Record which guidelines file was followed.

   **Limit:** The tests prove the work; they do not expand it. Thoroughness is bounded by the feature + spec. The repository's depth is the floor (never less thorough than the existing tests for the same layer); the spec is the ceiling. Do not invent requirements or tests without an anchor in the spec.

   **Anti-patterns - known verification cheats (treat any of them as an automatic Check failure):**

   | Anti-pattern | Why it fails |
   | ------------ | ------------ |
   | Committing before the gate check passes | Skips the deterministic verifier - the gate is not optional |
   | Asserting call count / spy invocation instead of the resulting state | Proves the method ran, not that it did the right thing |
   | Marking a criterion as covered without a `file:line` citation | Violates evidence-or-zero; suspected coverage is not coverage |
   | Weakening an assertion (making it less specific) to force it to pass | Moves the goalposts instead of fixing the code |
   | Deleting or skipping a test to make the suite pass | Destroys coverage permanently; a failing test is a signal, not noise |
   | Deferring with "tested elsewhere" without citing where | Coverage gaps hide behind vague claims; cite the file:line or it does not count |
   | Speculative "what if" tests without an anchor in the spec | Expands the scope beyond the ceiling; remove them in Check C |
   | Testing framework or library behavior | Tests a dependency, not the feature; remove them in Check C |

   **On any failure** → rewrite or remove the affected test(s), run the gate again and then redo this review.

   *Honest caveat:* This is an inspection-based review (model judgment), complementary to - not a replacement for - the deterministic gate. The gate confirms that the test suite runs; the discrimination sensor at the feature level (step 9) confirms that the tests can detect regressions. This review confirms that the suite is meaningful and bounded.

   **Compact output (the Verifier writes the full evidence table later):** record in the Post-Gate section of the Execution Template a line `Adequacy: A [n/n criteria with evidence] · B ok · C ok · D [file | strong defaults]` and one line per ❌/⚠️ (criterion, `file:line` or reason). The tables of Checks A and C are built for your own verification; do not transcribe them into the chat when every row is ✅ - output tokens are the most expensive ones in the cycle.

### 7. Status + Atomic Commit

Once the gate is green and the post-gate review (step 6) passes, **commit first and mark afterwards**. Code review does not happen per task: it runs once, over the diff of the whole feature, in the Validation stage (`feature-code-reviewer`, step 10). The task and the spec are not versioned and not everyone has access to them: the commit message does **not cite** the task (`T[N]`), spec IDs or artifacts; the only reference allowed is the Jira card key. The task → commit link lives in the `tasks.md`, in the task's `**Hash**` field, which is the evidence the resume uses ([memory.md](memory.md)). A task marked without a commit is the worst failure mode, because the resume would consider it done and skip lost work. The `tasks.md` and the `spec.md` live in `<artefatos>/Plan/[ID_Task]/`, outside the repository, and do not go into the commit.

1. **Prepare the stage.** Add only the task's files (`git add <arquivos listados>` - never `git add -A`) and check with `git diff --staged --stat` that nothing outside the task got in.
2. Create **one** atomic commit that includes the implementation and its tests - exactly that stage.
3. Immediately afterwards, write `**Hash**: <short hash>` in the task's block in the `tasks.md` (and the `**Spec deviation**`, if any) and mark the task as done (all the `Done when` boxes). Update the requirement traceability in `spec.md` if requirement IDs are used. If the session drops between the commit and the annotation, `validate_tasks.py <feature> --commits` finds the unrecorded commit through the `Where` files on resume; `validate_state.py` fails a task without `**Hash**` or with a hash outside the feature's range.

Each task gets its own commit immediately after verification. Never group several tasks into a single commit.

**Format ([Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)):**

```
<type>(<scope>): <description>

[optional body]

[optional footer(s)]
```

**Types:**

| Type       | When to use                                                    |
| ---------- | -------------------------------------------------------------- |
| `feat`     | New feature or capability                                      |
| `fix`      | Bug fix                                                        |
| `refactor` | Code change that neither fixes a bug nor adds a feature        |
| `docs`     | Documentation only                                             |
| `test`     | Adding or fixing tests                                         |
| `style`    | Formatting, missing semicolons etc. (no code change)           |
| `perf`     | Performance improvement                                        |
| `build`    | Build system or external dependencies                          |
| `ci`       | CI configuration files and scripts                             |
| `chore`    | Maintenance tasks that do not modify src or test files         |

**Scope:** Name of the feature or module area, in lowercase, e.g. `auth`, `cart`, `api`

**Description rules:**

- Imperative mood ("add", not "added" or "adds")
- First letter lowercase
- No trailing period
- Complete the sentence: "If applied, this commit will _[your description]_"

**Breaking changes:** Add `!` after type/scope AND add the `BREAKING CHANGE:` footer:

```
feat(api)!: change authentication endpoint response format

BREAKING CHANGE: login endpoint now returns JWT in body instead of cookie
```

**Examples:**

```
feat(auth): add email validation to login form
```

```
fix(cart): prevent negative quantity on item decrement
```

```
refactor(api): extract token refresh logic into service

Move token refresh from inline handler to dedicated AuthTokenService
for reuse across multiple endpoints.

Refs: NN-1234
```

**Card reference:** a feature that came from a Jira card (the `ID_Task` is the card key) carries the footer `Refs: <CHAVE>` in every commit. Without a card, the commit has no reference. Never use `Task:`, `Spec:` or `Requirement:` in the footer, and never cite `T[N]`, requirement IDs (`AUTH-01`), scenario IDs (`CT-01`), clarify IDs (`CLR-01`), decision IDs (`AD-001`) or artifact names (`spec.md`, `tasks.md`) in the header or in the body: describe the rule instead of citing the ID.

**Rules:**

- One task = one commit
- The description refers to what was DONE, not to what was planned
- Include only the code and test files listed in the task. The skill's artifacts (`tasks.md`, `spec.md`, everything in `<artefatos>`) live **outside the repository** and NEVER go into the commit - if `git status` shows an artifact inside the repository, something is wrong (check `JARVIS_ARTIFACTS_DIR`)
- Footer `Refs: <CHAVE>` when the feature came from a Jira card; no other reference (task, spec, requirement or artifact)
- Never include "while I'm here" changes
- If the tests are part of the task, include them in the same commit

**Deterministic check.** Validate the message before committing: `python3 <jarvis-root>/scripts/check_commit.py --message "<your message>" --task T[N] [--jira <CHAVE>]`. The script fails a message that cites the task, the spec or artifacts; `--jira` (only when there is a card) requires the footer `Refs: <CHAVE>`. It also checks the **line endings of the staged files** (only those): if any of them was rewritten with swapped CRLF/LF after the gate, the error carries the command (`check_eol.py --staged --fix`, then `git add` again). The `--task` does not go into the message: it only tells the dashboard which task is being committed. A non-zero exit code means you must fix the format before the `git commit`.

**Optional protection at the git level (git only, no agent dependency).** In a git repository, the same check can run on every commit by configuring it as a `commit-msg` hook, so that a malformed message is rejected regardless of who or what drives the commit:

```bash
# from the repository root, only once (resolve <skill-dir> to the directory that contains this skill's SKILL.md):
ln -sf <jarvis-root>/scripts/check_commit.py .git/hooks/commit-msg && chmod +x .git/hooks/commit-msg
```

This is an ordinary git hook, not tied to any editor or assistant. Skip it if the project manages hooks its own way (for example, a pre-commit framework); the manual check above still applies.

### 8. Scope Protection

During implementation, you will notice things that could be improved, refactored or added. **Do not act on them.** Instead:

- If it is a bug: tell the user (or record it as a separate task)
- If it is an improvement: add it to the `## Deferred ideas` section of the `tasks.md` (`## Ideias adiadas` in a Portuguese one; create the section if it does not exist); if the `context.md` exists (Discuss ran), use the "Deferred Ideas" section there
- If it is related to the current task: include it only if it is in the "Done when" criteria

**The heuristic:** "Is this in my task's definition?" If not, do not touch it.

**Blast radius (approval ≠ remote authority):** Approving a spec or tasks authorizes only local implementation and local commits. Before `git push`, force-push, deploy, a database migration in production or any other remote / externally visible / destructive operation, STOP and get an explicit green light for that action - even if Execute has already been approved. **Only exception:** the push of the feature's commits at the close of Validation, through `push_feature.py` ([final-validation.md](final-validation.md) step 8), which the user has authorized permanently; during Execute, never.

### 9. Feature-Level Validation (after the LAST task - MANDATORY, always runs)

When the task you have just finished is the **last task of the feature** (or of a priority group delivered on its own, e.g. all the P1 tasks), you MUST run the feature-level validation before reporting the work as done. **This is not optional and is never asked - it runs automatically.** Do not stop at the last task's commit.

**Author ≠ verifier.** An author verifying their own work reapplies the mental model that may have produced the gaps. The Verifier is a fresh subagent that re-derives coverage from the spec independently - that separation is the quality gate, not a style preference.

**Layers:**
- Per-task adequacy self-check (steps 5-6): cheap, always runs, done by the author, confirms each task in isolation.
- Feature-level validation (step 9): an independent and trustworthy gate at completion, always on, done by the Verifier subagent.

**How to delegate:** dispatch a fresh subagent with the role in [verifier.md](../../../agents/tools/verifier.md) and the payload described in [delegation.md](delegation.md) › Verifier (it includes the command `validate_constitution.py --digest verifier`, which the Verifier runs once). What it does is in [validate.md](validate.md); it fixes nothing and returns a compact verdict with **SIGNALS** and ranked gaps.

**On receiving the verdict (PASS or FAIL), the orchestrator:**

1. **Distills the lessons** - for each item in SIGNALS, one `python3 <jarvis-root>/scripts/lessons.py add --feature <ID_Task> --signal <tipo> --source "<source>" --text "<regra geral em uma frase>" --company <id>` ([lessons.md](lessons.md)); with JEV enabled, add `--dedup` so that a lesson that says the same as another one, even with different wording, is merged and counts as a recurrence. `SIGNALS: none` → nothing to record. This is yours, not the Verifier's; `validate_state.py` warns when there is a signal without a lesson.
2. **FAIL:** turns the ranked gaps into fix tasks (format in [uat.md](uat.md) › Fix plans; in confirmed mode, show them to the user; in automatic mode, announce them), executes them through the normal cycle (steps 3-7, red included: a fix that changes behavior has its failing test first; a fix that only adds a missing test for behavior that already exists runs with `--no-red "<reason>"`) and re-dispatches the Verifier with the iteration number and the previous list. At most **3 iterations**; after that, escalate to the user.
3. **PASS** (`validate_state.py` = 0): interactive UAT if the feature is user-facing with complex behavior ([uat.md](uat.md)); with JEV enabled, `python3 <jarvis-root>/scripts/jev_decide.py uat --company <id> --spec-file <spec.md>` decides for you when it answers with `act` (`uat` = conduct it; `skip` = skip it and say why), and is only a hint in the other cases. Then the company's custom agent of `execute`, when configured ([delegation.md › Custom agents of the company](delegation.md#custom-agents-of-the-company)), and step 10 (Validation).

If you are not sure whether there are still tasks left, check the `tasks.md`: all done = trigger the Verifier now.

### 10. Validation (after the Verifier PASS - MANDATORY, always runs)

With `python3 <jarvis-root>/scripts/validate_state.py <feature>` exiting with 0, present the Verifier's verdict (and the results of the check of the company's guardrails - [delegation.md › Guardrails of the company](delegation.md#guardrails-of-the-company) - and of the company's custom agent of `execute`, when there are any - a FAIL goes into this same question) and ask whether you may advance to the [Validation](final-validation.md) stage and end the turn (only in the automatic advance mode literally requested by the user, just announce it). The stage is mandatory: if the user postpones it, record in the `## Handoff` of the `state.md` that Validation is pending and do not report the feature as done. Once the advance is given, the stage runs in full with no further questions: <!-- stop:transition-execute -->

- dispatch `business-validator` and `feature-code-reviewer` in parallel;
- fix all the findings, without listing them or asking;
- run again, with fresh reviewers, until the round comes out clean (at most 5 rounds);
- if there was a fix, run the Verifier again;
- close with `python3 <jarvis-root>/scripts/validate_validation.py <feature>` = 0;
- run the acceptance tests when the company has a tests file for the repository ([acceptance.md](acceptance.md));
- publish the commits: `python3 <jarvis-root>/scripts/push_feature.py <feature>` (without asking; protected branch, rejected push, remote branch moved or a conflict with the base of the pull request = stop and ask);
- read the CI of the published commit: `python3 <jarvis-root>/scripts/ci_status.py wait <feature>` ([final-validation.md](final-validation.md) step 8.5; red = stop and ask).

### 11. Entrega (after Validation is approved - MANDATORY, always runs)

With `validate_validation.py <feature>` at 0 and the commits published (`push_feature.py`), present the Validation summary and run `open_pr.py check <feature>` and ask the question of the [Delivery (`Entrega`)](resume.md) stage: **which documents to generate** - with `ON`, `With decisions.md` · `Only pull-request.md` (the pull request text is mandatory); with `OFF`, `All` · `Only pull-request.md` · `Only decisions.md` · `None` (ends the flow) - and end the turn (in automatic mode, announce it and generate all of them). With the answer, dispatch only the writers of the selected documents (`pull-request-writer` and/or `decisions-writer`, in parallel when it is both) with the path of the package written by `delivery_prepare.py <feature> --docs <seleção>`; they write to `<artefatos>/Resume/[ID_Task]/`. Then run `python3 <jarvis-root>/scripts/validate_resume.py <feature> --docs <seleção>` (`--docs none` when the user wanted no document). The feature is only reported as done with that gate at 0 and, with `ON`, the pull request opened (`open_pr.py open <feature>`, [resume.md](resume.md) step 6c) - never merged. <!-- stop:transition-validation -->

---

## Execution Template

Written in the artifacts' language: the headings and labels below are the English form; with Portuguese artifacts, write them in Portuguese.

```markdown
## Implementing T[X]: [Task Title]

**Reading**: task definition in tasks.md
**Dependencies**: [All done? ✅ | Blocked by: TY]
**Tests**: [unit/e2e/integration/none]
**Gate**: [check/quick/full]

### Pre-Implementation (MANDATORY)

- **Assumptions**: [state them explicitly]
- **Files to change**: [list ONLY these]
- **Success criteria**: [how to verify]

### Tests: Write tests derived from the spec's ACs

- Test file(s): [paths]
- Test count: [N test cases]
- Derived from the spec: the asserted value of each test maps to the outcome defined by the spec (or a flagged gap)

### RED: the tests fail before the implementation

- `run_gate.py --level red`: result=PASS, [N failed] - [assertion | missing symbol the task creates] (or `no red: <reason>`, given to the gate with `--no-red`)

### Implement

[Write the minimal code to pass the tests]

- Tests modified: None
- Tests skipped/deleted: None

### VERIFY: Gate Check

- `run_gate.py`: level [check/quick/full], exit 0, [X passed, 0 failed], total [N] (delta vs. previous record: +[n]) [· phase check: PASS]

### Post-Gate

- [x] No SPEC_DEVIATION (or `**Spec deviation**` recorded in the `tasks.md`)
- [x] Only essential comments, without citing the card, the task or the spec
- [x] No unnecessary change made
- [x] Follows the existing patterns
- [x] Refactor: [nothing to clean | what was simplified, gate green again]

**Test adequacy** (compact output - the tables of Checks A and C are for your own verification; only exceptions go here):

- Adequacy: A [n/n criteria with `file:line` evidence] · B ok · C ok · D [guidelines file | strong defaults]
- Exceptions: [none | ❌/⚠️ criterion - `file:line` or reason, one per line]
- **Verdict**: [Adequate] / [Rewritten: what was fixed]

**Status**: ✅ Done | ❌ Blocked | ⚠️ Partial
```

**After the LAST task:** trigger the Verifier subagent (see step 9 and [verifier.md](../../../agents/tools/verifier.md)) for the independent feature-level validation, including the spec-anchored check and the discrimination sensor. Validation always runs automatically - it is never asked. Execute is not done until the Verifier reports PASS and the validation report is written, which is confirmed deterministically by `python3 <jarvis-root>/scripts/validate_state.py <feature>` (non-zero exit code = not done); see [validate.md](validate.md). After the PASS and the user's confirmation (or in automatic mode) comes the [Validation](final-validation.md) stage, with the business validation and the code review of the whole feature (step 10), the push of the commits and then the [Entrega](resume.md), which generates the documents the user selects between `pull-request.md` and `decisions.md` (step 11).

---

## Tips

- **One task at a time** - Focus prevents mistakes
- **Tools matter** - Wrong MCP = wrong approach
- **Reuse saves tokens** - Copy patterns, do not reinvent
- **Commit, then status** - Commit the code and then mark the `tasks.md` (in `<artefatos>/Plan/[ID_Task]/`, outside the repository); the `**Hash**` written in the task is the evidence
- **Be surgical** - Change only what is needed
- **Commit per task** - A clean git history allows bisect and rollback
- **Never "while I'm here"** - Scope creep during implementation is the #1 enemy of quality
- **Approval is local** - Push, deploy and other remote/destructive operations need an explicit green light; the only push in the flow is the one at the close of Validation (`push_feature.py`)
- **Learn from mistakes** - If something goes wrong, tell the user so that it guides the next task
- **Do not stop at the last commit** - Feature-level validation (step 9) is the final step of Execute, it is not optional; after the PASS come Validation (step 10) and Entrega (step 11)
- **Plain language in prose** - Commit bodies and the validation summary follow the writing rules in [coding-principles.md](coding-principles.md): start with what changed, no padding
- **Code review in Validation** - There is no per-task code review; the `feature-code-reviewer` reviews the whole feature after the Verifier PASS (step 10)
- **Validate the commit message** - `python3 <jarvis-root>/scripts/check_commit.py --message "..." --task T[N] [--jira <CHAVE>]` before committing
- **Gate through the script** - `run_gate.py` records the gate-log and catches a lower test count, more skipped tests and a test of the base that is gone or skipped; do not run the test command by hand when there is an execution tool
- **Red before green** - the tests of the task are written first and seen failing through `run_gate.py --level red`; the green gate does not run without it, and a test that passes before the implementation proves nothing
- **Build only at the end** - per task, its own gate; at the end of the phase, plus the `check`; the whole suite runs once, in the Verifier
- **Line endings belong to the script** - `run_gate.py` normalizes LF/CRLF of the changed files and `check_commit.py` checks the stage; do not spend a gate on that
- **Do not reread** - an excerpt already read is still in context; after `Edit`/`Write`, do not reopen the file to confirm (the tool fails when the change does not apply; the gate proves the code); to go back to a point, `grep -n` + `Read` with `offset`/`limit`; before the commit, `git diff --staged --stat` is the check - not the full diff of what you have just written

---

## Pause / End of Session

When the work is interrupted, paused or a session ends before the feature is complete:

1. `python3 <jarvis-root>/scripts/state_memory.py handoff path <ID_Task> --company <id>` - the feature's `Plan/[ID_Task]/handoff.md`.
2. **Write the whole file** with the `## Handoff` heading and the current snapshot (feature, phase/task, done, in progress `file:line`, next step, blockers, uncommitted files, branch). See [memory.md](memory.md) for the exact format.
3. Do NOT touch `state.md` - its decisions are written only during Plan, through `state_memory.py decision add`.

**One file per feature (critical):** other features of the same project may be paused or running at the same time; each has its own `handoff.md`, so a pause never overwrites another feature's snapshot. Never write a Handoff into `state.md`.
