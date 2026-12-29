# Memory Layer

**File:** `<artefatos>/state.md` (lowercase name; a legacy `STATE.md` is renamed to `state.md` the first time the flow touches it)

A single file with two parts delimited by section. Each section has its own lifecycle; writes are always targeted - they never overwrite the whole file.

---

## Sections

### `## Decisions` - append-only log

Records only **project-level** decisions: cross-cutting conventions, patterns, constraints or technology choices that future features must follow or supersede.

**Not project-level → it stays in the Architectural Decisions table of the feature's `plan.md`.**  
Heuristic: would another feature need to know this? If yes → project-level. If no → local to the feature.

**Record sparingly - the log only stays useful if it stays small.** Even a project-level decision only deserves an `AD-NNN` entry when all three conditions hold:

1. **Hard to reverse** - changing course later has a real cost.
2. **Surprising without context** - a future reader will look at the result and wonder "why did they do it this way?"
3. **The result of a real trade-off** - there were genuine alternatives and you chose one for specific reasons.

If any of them is missing, skip it: an easy-to-reverse choice you simply reverse; an unsurprising choice nobody questions; a choice with no alternative records nothing beyond "we did the obvious". What normally qualifies: architectural shape, integration patterns between areas, technology choices that bring lock-in, boundary and ownership decisions, and deliberate deviations from the obvious path. A choice that meets the three conditions but is only local to the feature stays in `plan.md`.

**Format** (one entry per decision):

```markdown
## Decisions

### AD-001
- **Decision**: [what was decided - one sentence]
- **Reason**: [why this option was chosen]
- **Trade-off**: [what was given up]
- **Scope**: [which features / packages / layers this governs]
- **Date**: YYYY-MM-DD
- **Status**: active | superseded by AD-NNN
```

**Supersession rule:** When a new decision replaces an old one, append a new `AD-NNN` entry and update the `status` field of the old entry to `superseded by AD-NNN`. Never delete old entries - the history is the audit trail.

---

### `## Handoff` - pause snapshot (~500 tokens, overwritten on every pause)

Captures the mid-task / in-progress state so that the work can be resumed without rereading the whole task history. It complements `tasks.md` and the git evidence: on resume, the Handoff is an initial hypothesis that must be reconciled with the real branch, commits and working tree (see Resume below).

**Format:**

```markdown
## Handoff

- **Feature**: [ID_Task / path in <artefatos>/Plan/]
- **Company**: [company id from the configuration file (first step of the flow) | none]
- **Stage**: [Constitution | Specify | Plan | Tasks | Execute | Validation (round N/5) | Resume] - [completed, awaiting confirmation to advance | in progress]
- **Phase / Task**: [e.g. Phase 2 / T4 - implement the repository layer]
- **Completed**: [comma-separated task IDs or "none"]
- **In-progress** (file:line): [e.g. `src/billing/subscription.service.ts:88` - in the middle of writing]
- **Next step**: [one sentence - exactly what to do next]
- **Blockers**: [none | description]
- **Uncommitted files**: [list or "none"]
- **Branch**: [git branch name]
- **Advance mode**: [confirmed | automatic ("<literal excerpt of the prompt>")]
- **Language**: [the artifacts' language (the company's `language`; `en` when none is set) | language requested by the user]
```

English structure - used when the artifacts' language is not Portuguese (the default). When it is Portuguese, four labels and their fixed values take the Portuguese names (the pairs are in `scripts/labels/state.json`); the other names are the same in both:

| English | Portuguese |
| ------- | ---------- |
| `**Company**` · `none` | `**Empresa**` · `nenhuma` |
| `**Stage**` · `completed, awaiting confirmation to advance` · `in progress` · `round N/5` | `**Etapa**` · `concluída, aguardando confirmação para avançar` · `em andamento` · `rodada N/5` |
| `**Advance mode**` · `confirmed` · `automatic` | `**Modo de avanço**` · `confirmado` · `automático` |
| `**Language**` | `**Idioma**` |
| `no document` (in `**Entrega**`) | `nenhum documento` |

---

## File format

```markdown
# state

## Decisions

[AD-NNN entries…]

## Handoff

[most recent snapshot…]
```

If the file does not exist yet, create it with the two section headings and empty bodies.

---

## Read / write triggers

| Trigger | Section | Operation |
| ------- | ------- | --------- |
| Plan phase, Step 1 (Load context) | `## Decisions` | **Read** - follow the active decisions or supersede them |
| Plan phase, step 2 (Architectural Decisions) | `## Decisions` | **Append** - only for project-level decisions |
| Pause work / end of session | `## Handoff` | **Replace** - overwrite only the Handoff section |
| Resume work / start of session | `## Handoff` | **Read** - load the snapshot and then reconcile with git before acting |
| Resume work / start of session | `## Decisions` | **Read** - reconfirm the active constraints before designing |
| Closing of the Delivery (`Entrega`) stage (Resume) | `## Handoff` | **Replace** - feature completed + the push (`**Push**`) + the Delivery selection (`**Entrega**`: documents generated between `pull-request.md` and `decisions.md`, or `no document`) with the paths |
| User postpones the advance to the next stage | `## Handoff` | **Replace** - stage completed and the next one pending confirmation |
| User accepts the offer of a fresh context (entry of the Execute or of the Entrega) | `## Handoff` | **Replace** - stage approved, `Next step` (the first task of the Execute, or `delivery_prepare.py --docs <seleção>`) and what was answered in the question; after `/compact` or in the new session, the Handoff is the source |

---

## Section-scoped write rule (critical)

One file contains two lifecycles. Writes MUST target only their own section:

- **Plan appends** to `## Decisions`. It MUST NOT touch `## Handoff`.
- **The pause replaces** `## Handoff`. It MUST NOT rewrite, reorder or drop any entry in `## Decisions`.

The correct technique: locate the heading of the target section and replace only the content between it and the next `##` heading (or the end of the file). Never overwrite the whole file.

Violating this rule causes one of two failures:
1. A pause write destroys the decision log → decisions are silently lost.
2. A Plan append touches the handoff snapshot → the mid-task state is corrupted.

Both are silent data loss. The section-scoped write rule is the single correctness invariant of this memory layer.

---

## Pause / resume procedure

### Pause

1. Locate the `## Handoff` section in `<artefatos>/state.md`.
2. Replace its body (everything between `## Handoff` and the next `##` or EOF) with the current snapshot.
3. DO NOT modify anything above or before `## Handoff`.
4. Leave the working tree as it is and record the pending files in **Uncommitted files**. DO NOT commit work that has not closed the cycle (gate + test adequacy) and DO NOT use `git stash` - the atomic commit only exists through the normal Execute cycle, and the resume reconciles the partial work through the tree (see Resume below).

### Resume

1. Choose the company (first step of SKILL.md - it is its artifacts directory that contains `state.md`) and read `<artefatos>/state.md` - both sections. `**Company**` in the Handoff different from the chosen one → ask which one applies before proceeding.
2. Reconfirm the active decisions in `## Decisions` - has nothing been superseded since the last session?
3. Read `## Handoff` - treat it as a **hypothesis** for feature, phase/task, next step, blockers, uncommitted files, branch - not as absolute truth by itself.
4. **Reconcile with git before editing anything:**
   - Current branch vs the Handoff's `Branch`
   - `git status --porcelain` (uncommitted / unexpected paths)
   - Recent commits on the branch (messages and files touched)
   - `python3 <jarvis-root>/scripts/validate_tasks.py <feature> --commits --company <id>`: task ↔ commit table by each task's `**Hash**`, plus the unrecorded commits that touch a task's `Where`, with the probable task (exit 1 = there is a divergence to reconcile) and, when present, `Plan/[ID_Task]/gate-log.jsonl` (last recorded gate)
5. **Resolve conflicts with evidence, not with narrative:**
   - A task with a green gate and an atomic commit already on the branch → do **not** redo it; write the `**Hash**` and mark it as completed in `tasks.md` if the file still shows it as open (the commit comes before the marking in the Execute cycle, so this is the expected case of an interrupted session; `--commits` points to the probable task by the files in `Where`, confirm through the diff) and continue from the next incomplete task
   - Task marked as completed in `tasks.md` **without** `**Hash**`, or with a hash outside HEAD, and with no commit that explains it → the marking is wrong: unmark it, preserve whatever is in the tree and redo the task's cycle (gate + review + commit)
   - Unverified partial work in the working tree → preserve it, run the relevant gate again and then complete the status+commit cycle
   - Handoff outdated or missing → rebuild the next step from git + `tasks.md` and propose it to the user
   - No `tasks.md` (or with `validate_tasks.py --checkpoint` failing) → the next step is [Tasks](tasks.md), never the Execute
   - All tasks completed and `validate_state.py` at 0, but `validate_validation.py` fails → the next step is the [Validation](final-validation.md) stage: resume from the round recorded in `final-validation.md` (fixes already recorded in the Fixes table are not redone; a fix commit with no record shows up in `--commits` as having no recorded task - record it)
   - `validate_validation.py` at 0 and no `**Entrega**` line in the Handoff → the next step is to publish the commits (`push_feature.py`, which exits with `UP_TO_DATE` if they are already on the remote) and the selection question of the [Entrega](resume.md) stage; with `**Entrega**` recorded, `validate_resume.py <ID_Task> --docs <seleção>` tells whether any selected document is missing
   - Unexplained local changes that you cannot associate with the current task → STOP and ask; do not discard them
6. Propose the reconciled next step to the user and wait for confirmation before writing any code (with `Advance mode: automatic` in the Handoff, announce it and proceed). Resume in the same recorded language and in the same company (`--company <id>` in every script).

---

## AD-NNN numbering

- The numbers are sequential, project-scoped and permanent - never reused.
- The counter starts at `AD-001`. Check the existing entries before assigning the next number.
- If `<artefatos>/state.md` does not exist, the first decision is `AD-001`.
