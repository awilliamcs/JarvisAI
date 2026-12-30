# Lessons - Self-Improvement Layer

**Purpose**: turn verification failures into reusable, project-local guidance that actually changes future behavior - without the lessons file rotting into a dead log.

**The split that keeps it alive**: the agent (you) provides the *judgment* - reading the failure, wording the lesson, citing its grounding. The `scripts/lessons.py` script takes care of everything that is *mechanical* - IDs, counting recurrences across distinct features, candidate→confirmed promotion, pruning, demotion and rendering. Bookkeeping kept by hand is exactly what rots, so that is not your job; it is the script's job.

**What feeds it**: only the execution signals already produced by the Verifier in [validate.md](validate.md) and written to `<artefatos>/Plan/[ID_Task]/validation.md`. No signal → no lesson. This is the hard gate: a lesson with no grounding in a real verification result is an opinion, and the script refuses it.

**Scope discipline (critical)**: this layer captures *execution* lessons that are local to the project and grounded in a signal. It does **NOT** capture methodology opinions about the SDD process itself ("we should always discuss first"). Those are maintainer decisions that ship in a version bump - never written automatically. If a candidate lesson is actually about how to run the skill and not about this codebase, do not record it.

---

## Files

| File | Owner | Purpose |
| ------- | ---- | --------- |
| `<artefatos>/lessons.json` | script | Canonical machine state. Never edit by hand. |
| `<artefatos>/lessons.md` | script (rendered) | Playbook readable by humans/agents, rendered in the artifacts' language (the company's `language` via `--company`; English when none is set, Portuguese headings and labels when it is `pt*`). Read it; never write it by hand. |
| `<jarvis-root>/scripts/lessons.py` | package | The only way to change lessons. Invoke it through the skill directory - never `python3 scripts/lessons.py` from the project root. |

`confirmed` lessons are the playbook the agent loads. `candidate` lessons are tracked, but are NOT trusted until corroborated in `promote_threshold` distinct features (default 2). `quarantined` lessons failed when applied and are ignored.

**Invocation:** resolve `<skill-dir>` as the directory that contains this skill's `SKILL.md` and then run `python3 <jarvis-root>/scripts/lessons.py ...`. The storage is kept at the project root in `<artefatos>` (`$JARVIS_ARTIFACTS_DIR/<Projeto>/`); the project name is detected from the git root folder of the cwd (use `--root` or `--project` when the cwd is different).

---

## WRITE - distill lessons (the orchestrator, on receiving the Verifier's verdict)

This is **not a new phase** and it is **not the Verifier's**: it is the orchestrator's first action on receiving the verdict ([implement.md](implement.md) step 9), on PASS and on FAIL, before the fix loop or the Delivery (`Entrega`). The input is the **SIGNALS** list of the compact verdict (type, source, one sentence): the Verifier reports the facts; you word the lesson and run the script. `validate_state.py` warns when `validation.md` has a signal and no lesson of the feature exists.

### When to record

Go through the SIGNALS list of the verdict (and `validation.md`, if you need the context). For each **grounded** signal, record a lesson:

| Signal (SIGNALS of the verdict / validation.md) | `--signal` value |
| ---------------------- | ------------------- |
| An acceptance criterion failed or had no evidence | `ac_gap` |
| A mutant of the discrimination sensor survived (weak test) | `surviving_mutant` |
| A criterion was flagged with ⚠️ Spec precision gap (`Lacuna de precisão da spec` in a Portuguese report) | `spec_precision_gap` |
| A task recorded `**Spec deviation**` in `tasks.md` during the implement (SPEC_DEVIATION in `validation.md`) | `spec_deviation` |
| The build-level gate check failed | `gate_fail` |
| Validation stage: the `feature-code-reviewer` found a High or Medium finding | `review_finding` |
| Validation stage: the `business-validator` found a requested item ⚠️ Partial or ❌ Not met | `business_gap` |
| After the pull request: a person's review comment that the Validation should have caught (`pr_feedback.py record`, classified by the `pr-feedback-analyst`) | `human_review` |

The two Validation signals come from `final-validation.md`, not from the Verifier's verdict: record them when closing the stage ([final-validation.md](final-validation.md) step 7). The lesson is the rule that would have avoided the finding already in the Execute ("every listing handles the repository's empty return"), not the description of the case. `validate_validation.py` warns when the report has these signals and no lesson of the feature exists.

If `validation.md` is a clean PASS, with no surviving mutants, no spec-precision gaps and no deviations → **record nothing**. A clean run produces no lessons. That is correct, not a failure.

### How to record

For each signal, word the lesson as **one short, actionable sentence that is general to the codebase** - a rule that a future feature could apply, not a replay of this bug. Then call the script:

```bash
python3 <jarvis-root>/scripts/lessons.py add \
  --feature "[name of the feature folder]" \
  --signal  "[signal value from the table above]" \
  --source  "[file:line | acceptance criterion ID | mutant ID | SPEC_DEVIATION reference from validation.md]" \
  --text    "[the lesson in one sentence]" \
  --scope   "[optional: path/layer/tag, e.g. billing, routes, repo-layer]" \
  --dedup   # with the JEV enabled for the company (--company <id>): merges with an existing lesson that says the same
```

**`--dedup` (JEV enabled):** before creating a new lesson, the script asks the JEV which existing lesson (of the same signal) states the same rule. Confidence ≥ 0.80 = merges: the recurrence counts, the new wording is kept in `aliases` and the candidate→confirmed promotion happens even with different texts (`MERGED L-NNN by the JEV`). Between 0.50 and 0.80 = records it as new and suggests the possible duplicate for you to check. In shadow mode or unavailable = today's behavior. This solves the known limitation below without giving up the rule "no lesson without grounding".

**Wording rules** (they make recurrences actually merge - without the JEV, deduplication is exact after normalization, not semantic):

- Write the general rule, not the incident. ✅ `"Verify the exact value of the persisted status, not just that a status field exists"` ❌ `"The subscription test on line 88 was too weak"`.
- Be canonical and concise. Two lessons that mean the same thing need to be written the same way, or the script counts them as different and neither is promoted.
- One lesson per signal. Do not group.

`--source` is **mandatory**. The script exits with a non-zero code if it is empty - that is the grounding gate working, not an error to be worked around.

### Self-check (do not skip)

After distilling, if `validation.md` contained any FAIL, surviving mutant, spec-precision gap or SPEC_DEVIATION, but you recorded zero lessons, state it clearly in the chat: *"The validation had signal X, but no lesson was recorded - recording it now / here is why it is out of scope."* Skipping in silence is how the file dies.

### Demotion

If a `confirmed` lesson was loaded for this feature (see READ below) and the *same* failure happened again anyway, the guidance is not working:

```bash
python3 <jarvis-root>/scripts/lessons.py penalize --id L-NNN
```

Two penalties put it in quarantine. Use sparingly and only on real repetitions.

---

## READ - load lessons (runs in the Specify and in the Plan)

A lessons file that nobody reads is dead by definition. Loading is **mandatory**, not optional.

At the start of the **Specify** and again in the **Plan** (whenever the Plan runs - that is what SKILL.md and plan.md determine), load the confirmed lessons relevant to this feature. The **Tasks** also loads them when building the Test Coverage Matrix (the `surviving_mutant`, `ac_gap` and `gate_fail` signals guide the assertions - see tasks.md › Phase inputs):

```bash
# All confirmed lessons:
python3 <jarvis-root>/scripts/lessons.py list --status confirmed

# Or filter by the area this feature touches:
python3 <jarvis-root>/scripts/lessons.py list --status confirmed --scope billing
python3 <jarvis-root>/scripts/lessons.py list --status confirmed --query "idempotency"

# With the JEV enabled for the company: only the lessons relevant to this feature (the footer says how many were left out)
python3 <jarvis-root>/scripts/lessons.py list --status confirmed --for "export orders to CSV with a filter by status" --company <id>
```

Apply the returned lessons as guidance when writing the spec / the plan. Do **not** load `candidate` or `quarantined` lessons as guidance - they are not trusted. Keep the loaded set small; this runs within the <40k token budget.

---

## Fallback when code execution is not available

Some harnesses cannot run Python. Only in that case: maintain `<artefatos>/lessons.md` by hand, following exactly the same rules - only grounded entries, candidate→confirmed after 2 distinct features, pruning of stale candidates. **This path is degraded**: manual bookkeeping is the failure mode this layer exists to avoid, so prefer the script whenever a code tool is available. State once in the chat that you are in the scriptless fallback, so that the user knows the accounting is best-effort.

---

## Disable

This layer is additive and self-regulating (no signal → no write). To disable it in a project, delete `<artefatos>/lessons.json` and `<artefatos>/lessons.md` and skip the WRITE/READ steps. The main Specify→Plan→Tasks→Execute flow is not affected.

---

## Known limitation

Without the JEV, deduplication is exact after normalization (Unicode casefold, removal of diacritics, removal of punctuation, alphanumerics of any script preserved) - there are no embeddings (stdlib only, zero dependencies by design). Near-duplicate lessons worded differently do not merge and each stays as a separate candidate that is never promoted. Mitigation: `--dedup` with the JEV enabled ([jev.md](jev.md)); without it, follow the wording rules above.
