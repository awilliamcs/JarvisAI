# Execute: Validate & Verify (Verifier checklist)

**Goal**: prove, with evidence, that the implementation meets the spec and the Constitution. It is not a phase: it is the closing step of the Execute, performed by a **fresh Verifier subagent** ([verifier.md](../../../agents/tools/verifier.md)) after the last commit of the feature. This file is its operational checklist; the report template is in [validate-template.md](validate-template.md) (English structure) or [validate-template.pt-BR.md](validate-template.pt-BR.md) when the artifacts' language is Portuguese.

**Three layers of verification** (the first two belong to the author, inside each task - [implement.md](implement.md) steps 5-6; only the third is yours):

1. Deterministic gate per task (the test runner decides).
2. Test adequacy review per task (the author's self-check).
3. **Feature validation** - you: author ≠ verifier, evidence-or-zero, discrimination sensor, persisted report, compact verdict.

**Interactive UAT** (user-facing features with complex behavior) is not yours: the orchestrator conducts it after your PASS, following [uat.md](uat.md).

**Inviolable rules:** you read and execute; you never fix code or tests. The only permanent write is `<artefatos>/Plan/[ID_Task]/validation.md`. Sensor mutations are reverted through git before you finish. Coverage surface = the feature's git diff, not the whole repository.

---

## What you receive

`ID_Task` and `<artefatos>`; `spec.md`; path of `tasks.md` (Gate Check Commands, Test Coverage Matrix); commit range ending at HEAD; test files in scope; the command `validate_constitution.py --digest verifier`, run once at the start (security rules, Definition of Done, allowed and forbidden dependencies); the language of the artifacts; on re-verification, the iteration number, the gaps of the previous report, the path of the previous report and the **HEAD it verified** (the end of its `**Diff range**`).

## Re-verification: only what changed (iteration 2+ and Verifier after the Validation)

On the first verification of the feature, everything below is done from scratch. On a re-verification, the code between the already verified HEAD and the current HEAD is small (the fixes), and redoing everything was the biggest rework of the flow: ~11 min per run, 3.7 runs per feature. Do it like this:

0. **Read the previous report through the digest**, not whole: `python3 <jarvis-root>/scripts/validate_state.py --reuse-digest <relatório anterior>` prints its header (verdict, diff range, verification), the acceptance criteria table, the sensor, the edge cases, the gate numbers and the fix plans - the lines as they are in the file. Task completion, UAT, code quality, traceability and summary are re-derived in this run and are left out. Open the full report only for a line the digest does not show.
1. `git diff --name-only <HEAD verificado>..HEAD` = the **files touched** since the previous report.
2. **Reuse** a criterion's row from the previous report when it was ✅ **and** neither the test file cited in the evidence nor the code that test exercises is among the touched files. Copy the row and check that the `file:line` still points to the same assertion (`validate_state.py` reopens all of them and fails evidence that does not exist).
3. **Re-derive from scratch**, without looking at the previous conclusion: every criterion that was ❌/⚠️ or in the list of gaps; every criterion whose test or code was touched; every new criterion of the spec. When in doubt whether a criterion was affected, re-derive it.
4. **Edge cases and Constitution (step 3):** only over the diff `<HEAD verificado>..HEAD`.
5. **Build gate (step 4):** always runs - the code changed. If nothing changed since a green Build, `run_gate.py` itself answers `(cache)`.
6. **Sensor (step 5):** mutations only in the code touched by the fixes (1-3, or the P0 ones it reaches). The mutations of the previous report in files that were **not** touched go into the table as `inherited from <HEAD verificado>` - they remain killed, because neither the code nor the test changed. A mutation that had **survived** is always redone.
7. In the report, the line `**Verification**: incremental since <HEAD verificado> - [N] criteria reused, [M] re-derived` says what was done. Without the previous report in the payload, or if it belonged to another feature/range, verify everything from scratch.

Author ≠ verifier still holds: you are a fresh subagent; what is reused is evidence already checked by another Verifier over code that did not change, not the author's opinion.

**Code graph (to locate, never to prove).** Use `python3 <jarvis-root>/scripts/code_graph.py outline`/`symbol` to reach the test and the production snippet of each criterion without reading whole files, and `tests-for <arquivo>` to find out which test covers a file. On re-verification, `impact --range <HEAD verificado>..HEAD` tells you what the fixes reach by import: a criterion whose evidence is in a reached file is re-derived, even if the evidence file itself did not change. **Evidence-or-zero does not change:** `file:line` in the report always refers to a snippet that you opened and read in the real file; an answer from the graph, alone, is worth zero.

## Process

### 1. Completed tasks

Go through `tasks.md`: does every task have all its `Done when` boxes checked? Is any partial or blocked? Check that each `### T[N]` has the `**Hash**` of a commit in the range (`git log --format=%h <intervalo>`); `validate_state.py` also cross-checks this and warns when a commit message cites a task or the spec. Note the `**Spec deviation**` entries of the tasks: they become a `spec_deviation` signal in the report.

**Test first (red → green).** `validate_state.py` already fails a task with tests that has no red run in the gate-log (`tasks.md` with `**Cycle**: tdd`); what is yours is the judgment the script cannot make. List the exceptions - `grep -n '"no_red": "' <artefatos>/Plan/[ID_Task]/gate-log.jsonl` - and read the reason of each one: it is only valid for a refactoring that changes no behavior or for a test added for behavior that already existed. A `--no-red` on a task that created or changed behavior is a ranked gap (the tests of that task were never seen failing) and an `ac_gap` signal; the sensor of step 5 then targets the code of that task first.

### 2. Spec-anchored coverage (evidence-or-zero)

For **each** acceptance criterion of `spec.md` and each listed edge case, find the assertion that proves it and record `file:line` + the assertion expression. Rules:

- A criterion without a `file:line` citation counts as **NOT covered** (❌ GAP). Never accept "tested elsewhere" without the citation.
- Where the spec defines a precise outcome (status code, field value, message, state), the assertion MUST target exactly that value. An assertion that exists but targets something else = ❌ GAP.
- Where the spec does **not** define a precise outcome, mark ⚠️ **Spec precision gap** - never approve a vague assertion in silence.
- **Payload/conjunction rule:** a field named in an event, return value or persisted record is only covered if the assertion checks the **value or state** of the field. `emit()`/`save()` being called, or a mock call count, does not prove the field.
- A test is shallow if it would still pass with a plausible wrong implementation. Tautologies, "did not throw" as the only assertion, and happy-path-only when edge cases are listed = ❌.
- The same check applies to `validate_state.py`: it opens each cited `file:line` and requires an assertion there. Invented evidence fails.

### 3. Edge cases and Constitution in the diff

Mark each edge case of the spec as handled or not. Read the diff in blocks - `python3 <jarvis-root>/scripts/diff_blocks.py <intervalo> --root <repositório>` prints the plan and `--show N` each block (whole files, below ~24k characters); never `git diff <intervalo>` whole when the plan has more than one block (a larger output is saved to a file and reread in pieces). Over the diff, check the Verifier's digest: Definition of Done met, non-negotiable security rules respected, no new dependency outside the allowed ones and none from the forbidden list. Violation = FAIL with `file:line`.

### 4. Build-level gate (mandatory)

```
python3 <jarvis-root>/scripts/run_gate.py <ID_Task> --level build --stage verifier --company <id> --root <repositório>
```

It reads the Build command from the Gate Check Commands, executes it, records it in `Plan/[ID_Task]/gate-log.jsonl` (total, passed, failed, skipped) and fails if the test count dropped or the skipped tests rose relative to the previous records, or if a test that existed at the base of the branch is gone or skipped. It is the **only execution of the whole suite** in the flow (the Execute runs slices per task and the Check at the end of a phase), so this is where a regression between phases shows up: treat a failure as a first-order gap. If a green Build has already been recorded for exactly this code, the script answers `(cache)` with the same numbers - it counts as the gate; do not force it with `--no-cache`. Exit ≠ 0 = STOP: the verdict is FAIL and the reason goes into the gaps. Without a code execution tool, run the command by hand and note the numbers.

**No pipe:** never pipe the gate (`| tail`, `| head`, `| grep`) - the exit code becomes that of the last command in the pipe and a failure passes as green. The script's output is already short and ends with the line `run_gate: ... result=PASS|FAIL`. A long Build can run in the background: wait for the completion notice and read the `result=`.

Record in the report: total, passed, failed (list), skipped (each one with a justification) and the delta relative to the first record of the gate-log (count before the feature). A lower count without justification = FAIL.

### 5. Discrimination sensor (mandatory, after the green gate)

Empirical proof that the tests detect a regression. It runs **on the real tree, with reversion through git** - the feature is already fully committed, so the tree is clean by construction:

1. **Baseline:** `git status --porcelain` must be empty. It is not? STOP: verdict FAIL with the reason "dirty tree before the sensor" (a previous mutation not reverted, an artifact written inside the repository or uncommitted work). Never clean the tree yourself.
2. **Mutation:** apply ONE behavior fault to the feature's new code, proportional to the risk: invert a condition (`>` → `>=`, `if (x)` → `if (!x)`), change a return value (status code, field, zero in place of the calculation), off-by-one, remove a side effect that the spec requires. Note the `file:line` and the change.
3. **Run only the tests that cover the snippet** - the test file (or the filter by name) that the evidence of step 2 cites for that behavior, never the whole Quick/Full (on the frontend, that is minutes per mutation):

   ```
   python3 <jarvis-root>/scripts/run_gate.py <ID_Task> --level sensor --tests "<arquivo(s) ou filtro de teste>" --company <id> --root <repositório>
   ```

   The script runs the **Sensor** line of the Gate Check Commands with `{tests}` substituted, records the execution in the gate-log as `sensor` (it does not count as a gate and does not enter the test count) and returns the **exit code of the command**: ≠ 0 = the tests failed. `tasks.md` without the Sensor line: run the runner directly on the test file (`npx vitest run <arquivo>`, `go test -run <Teste> ./pacote`...).
4. **Killed?** The mutant counts as killed only if the output shows an **assertion failure** in the test that covers that behavior (test name + assertion). A compilation, import or syntax error does NOT count: revert and choose another mutation. Did it pass the targeted test? Before declaring it a survivor, confirm that you chose the right test (the criterion's `file:line` evidence); no test of the evidence catches it = survivor.
5. **Revert:** `git restore -- <arquivo>` (or `git checkout -- <arquivo>`). `git stash` is forbidden: it does not revert a mutation applied afterwards and, on a clean tree, it creates no entry.
6. **Isolation:** `git status --porcelain` empty again. Different = STOP, restore and treat the sensor execution as invalid.
7. Repeat for **1-3 mutations** (default) or **≥ 5 / the language's mutation tool** (Stryker, mutmut, cargo-mutants, pitest) on P0 paths (payment, authentication, data integrity). Survivor = the tests do not discriminate that behavior → a ranked gap in the verdict; the feature does not close with a survivor.

**Test of each mutation:** `python3 <jarvis-root>/scripts/code_graph.py tests-for <arquivo mutado> --root <repositório> --company <id>` lists the tests that reach the file - that is the `--tests` of `run_gate.py --level sensor`. Check in the code that the chosen test exercises the mutated snippet (the answer is by import, not by line); a mutant that survives with the wrong test is not a survivor.

### 6. Report and deterministic gate

1. Write `validation.md` at the path received in the payload (this run's version, resolved by the orchestrator with `jarvis_paths.py --task <ID_Task> --doc validation --write`; without a payload, run the command yourself) following [validate-template.md](validate-template.md) (English structure; [validate-template.pt-BR.md](validate-template.pt-BR.md) when the artifacts' language is Portuguese): canonical line `**Verdict**: PASS|FAIL` (a single value), `**Diff range**` ending at the verified HEAD, evidence per criterion, sensor result per mutation, gate numbers, edge cases, quality and Constitution, traceability. Start with the verdict; direct voice ([coding-principles.md](coding-principles.md)). The names cited in this checklist are the English ones; a Portuguese report uses the Portuguese names of the pt-BR template (`**Veredito**`, `**Intervalo do diff**`, `Morto`/`Sobreviveu`, `Lacuna de precisão da spec`...) - `validate_state.py` accepts both.
2. Run `python3 <jarvis-root>/scripts/validate_state.py <ID_Task> --company <id> --root <repositório>` (write the report once; to fix it, `Edit` the line the script points to - do not reread the whole report you have just written). It fails: a missing, placeholder or FAIL report; ❌/GAP with a PASS verdict; a sensor without a killed mutation or with a survivor; a gate with failures; `file:line` evidence that does not exist or has no assertion; a range that does not end at HEAD; an unchecked box in `tasks.md`; a task without `**Hash**` or with a hash outside the range; a last gate-log record with a failure, a lower test count, more skipped tests or a test of the base of the branch gone or skipped; a **dirty tree**. Exit ≠ 0 with a PASS verdict = YOUR report is wrong or the tree was left dirty: fix it before reporting. `--allow-dirty` only downgrades the dirty tree to a warning when the user has local changes unrelated to the feature and told you to proceed - never use it on your own. Exit ≠ 0 with FAIL is expected: the feature is not complete.

### 7. Compact verdict in the chat

Return exactly this to the orchestrator (no raw logs):

```markdown
## Validation: [feature] - [PASS | FAIL] (iteration [N]/3)

**Spec-anchored verification**: [N/N criteria match the spec | M precision gaps]
**Gate**: [X passed, 0 failed, delta +N] (run_gate exit [0|N])
**Sensor**: [N injected, N killed, N survived]
**Report**: `<artefatos>/Plan/[ID_Task]/validation.md`
**validate_state.py**: exit [0 | N]

**SIGNALS** (the orchestrator distills them into lessons - [lessons.md](lessons.md); `none` on a clean PASS):
- [ac_gap | surviving_mutant | spec_precision_gap | spec_deviation | gate_fail] - [source: file:line | AC ID | mutation N] - [one sentence: what the signal shows]

**Ranked gaps** (if FAIL):
1. [gap] - [criterion/AC] - [file:line or "no evidence"]
```

**Signals** are every fact grounded in the report: an AC without evidence or with the wrong assertion (`ac_gap`), a surviving mutant (`surviving_mutant`), a ⚠️ precision gap (`spec_precision_gap`), a `**Spec deviation**` recorded in a task of `tasks.md`, cited in the report as SPEC_DEVIATION (`spec_deviation`), a failed gate (`gate_fail`). List them on a FAIL too: the orchestrator distills them before the fix loop. You do **not** run `lessons.py`.

**Fix loop:** the orchestrator turns the gaps into fix tasks and re-dispatches you with the iteration number; at most 3 iterations before escalating to the user ([delegation.md](delegation.md)).

---

## Tips

- **The validation is never asked about** - it always runs after the last task.
- **Anchored in the spec, not merely covered** - the assertion targets the outcome the spec defines.
- **Sensor with reversion through git, never `git stash`** - clean tree before and after; a build error is not a killed mutant.
- **A survivor is a gap** - the feature does not close with tests that do not discriminate.
- **Evidence or zero** - `validate_state.py` opens each `file:line`; do not invent.
- **Signals, not lessons** - you report the facts; the one that records lessons is the orchestrator.
- **PASS opens the Validation** - with `validate_state.py` at 0, the orchestrator proceeds to [final-validation.md](final-validation.md) (business validation + code review of the feature) and only then to the Entrega (Delivery); a FAIL never gets there.
- **You may run again in the Validation** - if the Validation makes fix commits, a fresh Verifier is dispatched with the range up to the new HEAD and the previous report: follow the **Re-verification** section (only what changed). The fix commits are recorded in the Fixes table of `final-validation.md` (not in `tasks.md`) and count as recorded.
- **Targeted sensor** - each mutation runs only the test that covers it (`run_gate.py --level sensor --tests ...`), not the whole Quick.
