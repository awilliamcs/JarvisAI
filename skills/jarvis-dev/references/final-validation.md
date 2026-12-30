# Validation (final validation of the feature)

**Goal**: before the Delivery (`Entrega`), prove that **everything that was requested was delivered** and that the **code of the whole feature passes the code review**, the same one the developer would do when opening the PR. The findings are fixed automatically, without listing them or asking, in at most 5 rounds. It is a mandatory stage, between the Execute and the Entrega.

```
... → EXECUTE (tasks + Verifier PASS) → VALIDATION → ENTREGA
                                           ├── business-validator     ┐ in parallel, read-only,
                                           ├── feature-code-reviewer  ┘ fresh reviewers every round
                                           ├── fixes (one gate per round, one commit per fix)
                                           ├── new round until it is clean (max. 5)
                                           ├── Verifier again, if there was a fix
                                           ├── company's custom agent of `validation` (if configured), after the green gate
                                           ├── acceptance tests (if the company has a tests file for the repository)
                                           └── git push of the commits (push_feature.py)
```

**Difference from the previous validations.** Each task has already gone through the gate and the test adequacy review, and the Verifier proved that the spec's acceptance criteria have tests that discriminate. There is no code review per task: this is the **only** code review of the flow, and it looks at the whole:

- the **business**, comparing the request, the card and the spec with the delivery;
- the **code**, as the PR diff: bugs, security and principles in each file, plus what can only be seen in the whole (duplication between tasks, debug leftovers, inconsistent contracts).

The output is `<artefatos>/Plan/[ID_Task]/final-validation.md` (template in [final-validation-template.md](final-validation-template.md) - English structure - or [final-validation-template.pt-BR.md](final-validation-template.pt-BR.md) when the artifacts' language is Portuguese). The report is written in the artifacts' language: the company's `language` from the configuration file, English when none is set. This file cites the English names of the headings, labels and statuses; a Portuguese report uses the Portuguese names of the pt-BR template (`**Veredito**: APROVADO`, `### Rodada N`, `**Apontamentos**: Alto N · Médio N · Baixo N`, `Corrigido`, `Descartado - <motivo>`, `## Correções`...). The gate accepts both (pairs in `scripts/labels/final-validation.json`).

**Who does what:** the orchestrator (you) dispatches the two verifiers, fixes, writes the report and runs the gates. The verifiers are read-only. With the stage approved, the orchestrator publishes the commits (`push_feature.py`, step 8) before the Entrega. The PR is **not** opened in this stage: the Entrega opens it at its end ([resume.md](resume.md) step 6c); publishing comments on GitHub remains manual (blast radius).

---

## When it runs

- **At the end of the Execute**, with `validate_state.py <ID_Task>` = 0 (Verifier PASS) and, if applicable, the UAT completed. The closing of the Execute asks whether it may advance to the Validation; with the answer (or in automatic mode), the stage runs in full with no new questions.
- **On demand** with the `validation` trigger (aliases `validação final`, `validacao`, `code review da feature`) for a feature with Verifier PASS - for example, after manual adjustments. It generates a new version of the report (`final-validation_vN.md`).
- **Never before the Verifier PASS.** With `validate_state.py` ≠ 0, go back to the Execute loop.

---

## Process

### 1. Entry gate and paths

```bash
python3 <jarvis-root>/scripts/validate_state.py <ID_Task> --company <id> --root <repositório>
python3 <jarvis-root>/scripts/jarvis_paths.py --company <id> --task <ID_Task> --doc final-validation --write
```

The second command prints the path of this run's report (`final-validation_vN.md`). Write only to it.

### 2. Git surface (once per round)

Compute it and pass it as text to the two verifiers (they run in parallel; without this, each one redoes the same commands):

- the **range** of the feature: from the start of the `**Diff range**` (`**Intervalo do diff**` in a Portuguese artifact) of `validation.md` to the current HEAD, in the format `<primeiro>^..HEAD`;
- the feature branch and the base;
- `git log --oneline <intervalo>`, `git diff --name-status <intervalo>` and `git diff --stat <intervalo>`.

**Callers of the changed symbols (once per round, together with the git surface).** `python3 <jarvis-root>/scripts/code_graph.py callers --range <primeiro>^..HEAD --root <repositório> --company <id>` (in round 2+, the range of the fixes' delta) lists the exported symbols that the diff changed and who uses them **outside** the diff, as well as a removed symbol that is still used. Paste the output into the payload of the `feature-code-reviewer`: this is where the broken contracts between layers show up. The list is `by name`: the reviewer opens each caller before raising a finding.

**You do not read the feature's diff.** Reading it whole is the reviewers' job, in their own context; in yours it would be paid once more and carried for the rest of the stage. The surface above (`--stat`, `--name-status`, `log`) is all you need for the payloads and the report. To fix a finding, open the cited `arquivo:linha` with `Read` and `offset`/`limit`; if you need to see what the feature changed in that file, `git diff <intervalo> -- <arquivo>` of that file only.

### 3. Round N (1 to 5)

Dispatch **in parallel**, always **fresh** subagents (never reuse the context of the previous round):

| Verifier | Definition | Payload |
| -------- | --------- | ------- |
| `business-validator` | [business-validator.md](../../../agents/tools/business-validator.md) | the user's request (their text in the conversation; in a resumed session, with the request not in view, the Problem Statement of the spec and the card), the path of the card and the command of its brief (`validate_jira.py <CHAVE> --brief`; a section in full with `--section`), paths of `spec.md`, `clarify.md`, `context.md`, `tasks.md`, `state.md` › Decisions, summary of `validation.md`, the command `validate_constitution.py --digest resume` (the agent runs it once), git surface, language and, from round 2 onwards, the previous table |
| `feature-code-reviewer` | [feature-code-reviewer.md](../../../agents/tools/feature-code-reviewer.md) | the command `validate_constitution.py --digest execute` (the agent runs it once), acceptance criteria of the spec, git surface, round number, language and, from round 2 onwards, the previous findings with the resolution of each one |

From round 2 onwards, the `business-validator` only runs again if the previous round ended with `DOES_NOT_MEET`. The `feature-code-reviewer` runs in every round, over the new HEAD - and, from round 2 onwards, it also receives the **delta of the fixes** (`<HEAD da rodada anterior>..HEAD`, with its `git diff --stat`): round 1 already reviewed the whole feature, so the following ones review what the fixes changed and what they may have affected, without rereading from scratch what did not change. The full range stays in the payload, for context.

**Clean round** = reviewer `APPROVED` (zero High and zero Medium) **and** business `MEETS` (every item ✅ or ➖ with the citation of the agreement).

### 4. Automatic fixing (without listing, without asking)

Fix **all** the findings of the round, including the Low ones, and all the ⚠️/❌ business items. Do not present the list to the user or ask for a decision: the stage exists to deliver the feature already reviewed.

The fixes of the round are **all applied before the gate**, which runs **once per round** - not once per fix (the median is 3 fixes per round; one gate for each of them tripled the time without verifying anything more):

1. **For each finding, in the working tree, without committing yet:**
   - **test first** when the fix changes behavior (bug, business item): the test derives from the spec or from the requested outcome and must fail before the fix - see it fail through the script, which records the red of the fix in the gate-log: `run_gate.py <ID_Task> --level red --stage validation --tests "<the new test>" --company <id> --root <repositório>` (`result=PASS` = it failed, as it must; `result=FAIL` = the test passes without the fix and proves nothing: strengthen it);
   - **minimal code** that resolves the finding, with no "while I'm here".
2. **One gate for the round:** `run_gate.py <ID_Task> --level <quick|full> --stage validation --company <id>` (without `--task`), with the highest level that any fix requires. It normalizes the line endings of the changed files and, with the Quick sliced, runs the tests related to everything the round touched. Did it fail? Fix and run it again; if it is not obvious which fix broke it, run the failing test directly in the runner and read the `git diff` of the files it exercises (never `git stash`).
3. **Separate commits, one per fix,** with the gate green: for each fix, `git add <arquivos dela>`, `check_commit.py --message "<msg>" [--jira <CHAVE>]` and the commit. Use the Conventional Commits type that describes the fix (`fix`, `refactor`, `test`...) and the `Refs: <CHAVE>` footer when the feature came from a card. The message does not cite a finding, round, task or spec.
4. **Record the hash** in the `## Fixes` table of the report and in the finding's row (Commit column). It is this record that makes `validate_state.py` recognize the commit; the approved `tasks.md` does not gain new tasks.

The full Build does not run here: it runs once, in the Verifier of step 6, over the final HEAD.

**One commit per fix.** Findings that are resolved by the same change - or that touch the same lines of a file and cannot be separated in the stage - go in the same commit, and the table row cites all the origins (`R1-01, N-03`). Never mix unrelated fixes.

**Discarding instead of fixing** is only valid when the finding is false or contradicts the spec or the Constitution. Record it as `Discarded - <reason>`.

- Medium and Low: discard with a reason, without asking. <!-- stop:finding-discard -->
- **High: only with the user's approval.** It is the only question of the stage and it applies even in automatic mode: stop, explain the case and record `Discarded - <reason>, approved by the user`.

**Delivered without having been requested:**

- **Keep** it when the item supports a requested item (helper, necessary migration, internal contract adjustment) and record the reason.
- **Remove** it with a fix commit when it is extra scope.

### 5. Next round or closing

- **Round not clean** (N < 5): after the fixes, go back to step 2 with N + 1.
- **Clean round:** fix the Low findings it brings, without opening another round, and go on to step 6.
- **Round 5 not clean:** fix what it brought and **escalate to the user**, even in automatic mode. Explain what keeps showing up and offer three paths: an authorized sixth round, manual adjustment, or accepting the risk on record. Write the answer in the report header (`**User decision**: <what was decided and the date>`). Without that line, the gate fails more than 5 rounds and a last round with High or Medium; with it, both become a warning.

### 6. Verifier again (if there was a fix)

With any fix commit, `validation.md` no longer ends at HEAD. Dispatch a fresh `verifier`, **once, after the last round** (never between rounds), with the Execute payload ([delegation.md](delegation.md) › Verifier), the range up to the new HEAD and - for the incremental re-verification - the path of the previous `validation.md` and the HEAD it verified. It reuses the evidence of what the fixes did not touch, re-derives the rest, runs the full Build and aims the sensor at the code of the fixes ([validate.md](validate.md) › Re-verification), in a new version of `validation.md`. Distill its SIGNALS into lessons.

If the Verifier returns FAIL, fix through the same cycle of step 4, record it in the `## Fixes` table with source `Verifier` and dispatch it again, at most 3 times, as in the Execute. With no fix at all, the Verifier does not run again.

### 7. Report, lessons and gate

1. Write `final-validation.md` following the [template](final-validation-template.md) (English structure; [final-validation-template.pt-BR.md](final-validation-template.pt-BR.md) when the artifacts' language is Portuguese):
   - `**Verdict**: APPROVED` only with the last round clean and the Verifier at PASS on HEAD;
   - `**Diff range**` ending at HEAD;
   - the business table of the last round of the `business-validator`;
   - each round of the code review with the findings and the resolution of each one;
   - the fixes with the hash.
2. **Lessons:** each High/Medium finding becomes `lessons.py add --signal review_finding`, and each ⚠️/❌ business item becomes `--signal business_gap` (`--feature <ID_Task> --source "<R1-01 | N-02>" --text "<regra geral em uma frase>" --company <id>`, with `--dedup` when the JEV is enabled). Phrase the rule that prevents the problem in the next feature, not the description of the case ([lessons.md](lessons.md)).
3. `python3 <jarvis-root>/scripts/validate_validation.py <ID_Task> --company <id> --root <repositório>`. It chains `validate_state.py`. During the rounds, use `--no-chain` to check the partial report; the exit gate runs **chained**. Code ≠ 0 = fix the report or go back to the corresponding step.
4. **Guardrails of the company**, when configured - with the gate at 0 and **before the push**, the check of the stage ([delegation.md › Guardrails of the company](delegation.md#guardrails-of-the-company); FAIL → the same question and the same fix as the custom agent's). Then the **custom agent of the company** (`validation`), when configured - with the gate at 0 and **before the push** ([delegation.md › Custom agents of the company](delegation.md#custom-agents-of-the-company)). FAIL → the findings go into a question (fix · proceed anyway · adjust; automatic mode stops and asks); fixing = a new round of step 3-4 (counted in the limit of 5), the gate of item 3 again and the custom agent once more.

### 7.5. Acceptance tests (when the company has them for the repository)

With the gate of step 7 at 0 and before the push, run [acceptance.md](acceptance.md): `python3 <jarvis-root>/scripts/run_acceptance.py prepare <ID_Task> --company <id> --root <repositório>` tells whether the stage applies (`result=SKIP` = it does not: one line in the summary and go to step 8). When it does: `up` → a fresh `acceptance-tester` → `report` → `down`. A scenario that fails because of the feature is fixed through steps 4, 6 and 7 of this file (source `Acceptance CT-NN` in the `## Fixes` table) and every scenario runs again, at most 3 rounds; anything else that stops the scenarios from passing is a question to the user. The push of step 8 refuses while the scenarios do not pass on HEAD.

### 8. Publish the commits (push) and close

With the gate of step 7 at 0 and the acceptance tests of step 7.5 passed (or not applicable), **publish the feature's commits before entering the Entrega** - without asking, in both advance modes (the user has authorized this push permanently; it is the only one in the flow):

```bash
python3 <jarvis-root>/scripts/push_feature.py <ID_Task> --company <id> --root <repositório>
```

The script chains `validate_validation.py` and `validate_acceptance.py`, requires a clean tree, checks that the branch merges with the base of the pull request (`git merge-tree`, without touching any tree; with `companies[].ci.merged_build: true` and a base that moved, it also runs the Build on the merge - `run_gate.py --level merged`, in a throwaway worktree) and publishes the current branch to the branch of the same name on the remote (`git push -u` when there is no upstream yet). It then confirms on the remote that the branch is at the validated HEAD and records that commit in `Plan/<ID_Task>/push.json`, the commit the CI is read for and the pull request is opened from. Never use `git push` directly, never `--force`. Read the last line (`result=...`) and the exit code:

| `result` (exit) | What to do |
| ---------------- | ----------- |
| `PUSHED` (0) | Proceed. Note the branch, remote and number of commits for the summary |
| `UP_TO_DATE` (0) | Nothing to publish (it was already on the remote). Proceed |
| `NO_REMOTE` (0) | The repository has no remote: warn in one line and proceed |
| `WRONG_ACCOUNT` (6) | The remote's owner is not one of the company's (`pr.owners` in the configuration file), or git would sign in with an account that is not the company's (the company's token of another login than `pr.account`, an SSH key greeted as another login, or `pr.account` set with no way to prove it): a wrong remote, a wrong credential, or the feature belongs to another company. **Stop and tell the user**, even in automatic mode - never switch the remote, the account or the company on your own; the configuration or the remote is fixed by a person, then run again <!-- stop:push-account --> |
| `FORBIDDEN` (3) | The feature's branch is `main` or `master`. Jarvis **never** commits, merges nor pushes straight into them - a rule above any company agent, configuration or answer: `--allow-protected` does not apply. **Stop and tell the user**: move the commits to a branch of the feature (`feature/<ID_Task>`) and publish that one; main/master only receive the work through a pull request a person merges <!-- stop:push-forbidden --> |
| `PROTECTED` (3) | The branch is protected (`develop`, `development`, `release/*`, `hotfix/*` or the remote's default branch when it is not main/master). **Stop and ask**, even in automatic mode: publish to it anyway (run again with `--allow-protected`) · proceed to the Entrega without a push · stop here <!-- stop:push-protected --> |
| `REJECTED` (4) | The push failed (remote ahead, no credentials, no network, timeout). **Stop and ask**, even in automatic mode, showing the error: try again · proceed to the Entrega without a push · stop here. Never `--force`, `pull` or `rebase` on your own |
| `REMOTE_MOVED` (4) | The branch on the remote is not at the validated HEAD (someone else pushed to it). **Stop and ask**, the same options as `REJECTED`: what is on the remote was not validated |
| `CONFLICT` (5) | The branch conflicts with the base of the pull request (`base=` and the files): the pull request could not be merged and its CI would not run on it. **Stop and ask**, even in automatic mode: bring the base into the branch (merge or rebase - the user's decision), then a new gate and Validation of the result · publish it as it is (run again with `--allow-conflict`) · stop here. Never merge or rebase on your own <!-- stop:push-conflict --> |
| `BLOCKED` (1 or 2) | Precondition not met (Validation red, dirty tree, detached HEAD, ambiguous remote): fix the cause and run again. `motivo=acceptance`: the acceptance scenarios did not pass on HEAD, or the projects of the run are still up - go back to step 7.5; never `--no-chain`. `motivo=merged-build`: the Build fails on the merge with the base - the pull request's CI would fail: tell the user and ask (bring the base in and fix · publish anyway with `--no-chain` is not an option: stop here). `motivo=folder-in-use`: another feature holds the folder's lock - work in this feature's worktree (`worktree.py ensure`) |

The Entrega only starts with the push done (`PUSHED` / `UP_TO_DATE` / `NO_REMOTE`) or with the user's decision to proceed without it - record that decision in the feature's Handoff (`handoff.md`; `**Push**: not published - <reason>, user decision on <date>`).

### 8.5. The CI of the published commit

With the push done and a GitHub remote, read the CI of the commit that was published - without asking:

```bash
python3 <jarvis-root>/scripts/ci_status.py wait <ID_Task> --company <id> --root <repositório>
```

It reads the checks (GitHub Actions and any app) and the commit statuses of the commit of `push.json` until they finish (`companies[].ci`: `timeout_s` 1800, `appear_s` 180 for the first check to show up), writes `Plan/<ID_Task>/ci-status.json` and prints one line per failed check, with the file:line of its annotations:

| `result` (exit) | What to do |
| ---------------- | ----------- |
| `GREEN` (0) | Proceed. One line in the summary |
| `NONE` (5) | No CI for that commit (the repository has none, or it only runs on pull requests). Say so in the summary and proceed; the Entrega opens the pull request as a draft and reads its CI again there ([resume.md](resume.md) step 6c) |
| `PENDING` (4) | Still running after the timeout. Say so in the summary and proceed; `ci_status.py status <ID_Task>` reads it again later |
| `RED` (1) | **Stop and ask**, even in automatic mode, showing the failed checks: fix them · proceed to the Entrega with the red CI · stop here. Fixing follows steps 4, 6 and 7 of this file (source `CI <check>` in the `## Fixes` table), a new push and a new read; never change the CI configuration or a test's expectation to turn it green <!-- stop:ci-red --> |
| `NO_TOKEN` / `UNSUPPORTED` / `FAILED` (3) | The CI cannot be read (no GitHub token for the company, another forge, an API error). One line in the summary and proceed |

Then show only this in the chat (in the user's language - the wording below is the English sample) and ask the **[Entrega](resume.md) question** - the selection of the documents to generate (`All` · `Only pull-request.md` · `Only decisions.md` · `None`, which ends the flow), which is the advance question of this transition and ends the turn. In automatic mode, announce it and proceed with All:

```markdown
## Validation: [ID_Task] - approved

- Business: [N] items (✅ [n] · ➖ [n])
- Code review: [N] round(s) · High [n] · Medium [n] · Low [n] found · [n] discarded
- Fixes: [N] commit(s) · Verifier again: [PASS | not needed]
- Acceptance tests: [N] passed · [N] manual · round [N] · `<run_dir>/report.html` | not applicable - [reason] | not run - [reason], user decision
- Push: `<branch>` → `<remote>/<branch>` ([N] commits) | already published | no remote | not published - [reason]
- CI of `<sha>`: green ([N] checks) | red - [checks], [decision] | still running | no CI for the commit | not read - [reason]
- Guardrails: `<agent>` PASS | WARN - [n] points | FAIL - [decision] · `<report>`   (only when the company has them)
- Custom agent: `<agent>` PASS | WARN - [n] points | FAIL - [decision] · `<report>`   (only when the company has one)
- Report: `<artefatos>/Plan/[ID_Task]/final-validation.md`
```

Do not list the findings: they are in the report.

---

## Rules

- **Only the feature's diff.** Code that the feature did not touch stays out, in both verifiers and in the fixes.
- **Never weaken tests** to close a round. A test that looks wrong = stop and ask, as in the Execute.
- **An amendment to the Constitution** still belongs to the Constitution stage: a finding that requires changing guidelines, business or architecture stops the stage and follows the amendment flow.
- **Clean tree** at the end of each fix and at the gate (`validate_state.py` fails a dirty tree).
- **Blast radius:** the only `git push` is the one of step 8, through `push_feature.py`, after the green gate - never during the rounds, never with `--force`. Opening the PR (the Entrega's) and commenting on GitHub remain outside this stage; merging never happens.
- **Without subagents:** run the two roles yourself, in sequence, reading each definition in full and rereading the diff from scratch. Announce the degradation in one line and record it in the report (`**Verifiers**: orchestrator in degraded mode - no subagents`).
