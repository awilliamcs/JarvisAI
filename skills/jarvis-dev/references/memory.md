# Memory Layer

**Files:**

| File | Belongs to | Holds | Written by |
| ---- | ---------- | ----- | ---------- |
| `<artefatos>/state.md` | the project | `## Decisions` - the AD-NNN log | `state_memory.py decision add` (never by hand) |
| `<artefatos>/Plan/[ID_Task]/handoff.md` | one feature | the pause snapshot (`## Handoff`) | you, the whole file, on every pause |

Several features of the same project can be under way at the same time - other terminals, other worktrees, the unattended jarvis-sdlc with each stage on a different tool. That is why the snapshot lives in the feature's own folder (a pause of one feature never touches another's) and why the AD numbers come from the script, which takes the next number under a lock: two features never take the same AD-NNN. (Lowercase names; a legacy `STATE.md` is renamed to `state.md` the first time the flow touches it.)

**Diary of the feature** (`Plan/[ID_Task]/diary.jsonl`): one line per stage attempt - stage, tool, model, outcome, summary. jarvis-sdlc writes it on its own after every stage; in this skill it is optional - `task_memory.py note <ID_Task> --stage <stage> --summary "<what happened>" --company <id>` at a pause adds context that the Handoff does not keep (what was tried and failed). On resume, `task_memory.py brief <ID_Task> --company <id>` shows it, when there is one.

**Former layout:** older projects keep a single `## Handoff` section at the end of `state.md`, shared by every feature. It is still read - `state_memory.py handoff show <ID_Task>` falls back to it when the feature has no `handoff.md` and that section names the feature - but never written again: the next pause writes the feature's `handoff.md`, and the old section stays as it is.

```
python3 <jarvis-root>/scripts/state_memory.py decision add --decision "<one sentence>" --reason "<why>" --trade-off "<what was given up>" --scope "<what it governs>" [--supersedes AD-NNN] --company <id>
python3 <jarvis-root>/scripts/state_memory.py decision list [--active] --company <id>
python3 <jarvis-root>/scripts/state_memory.py handoff path <ID_Task> --company <id>    # where to write the snapshot
python3 <jarvis-root>/scripts/state_memory.py handoff show <ID_Task> --company <id>    # the snapshot (or the former one)
python3 <jarvis-root>/scripts/state_memory.py handoff list --company <id>              # features with a snapshot
```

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

**Format** (one entry per decision - `decision add` writes it; shown here so that you can read the log):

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

**Supersession rule:** When a new decision replaces an old one, run `decision add ... --supersedes AD-NNN`: it appends the new entry and sets the `status` of the old one to `superseded by AD-NNN`. Never delete old entries - the history is the audit trail.

---

### `## Handoff` - pause snapshot of the feature (`Plan/[ID_Task]/handoff.md`, ~500 tokens, overwritten on every pause)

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
- **Worktree**: [the folder printed by `worktree.py ensure` | the repository itself (`MAIN` / `DISABLED`)]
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
```

`decision add` creates `state.md` when it does not exist. The feature's `handoff.md` is the `## Handoff` heading followed by the snapshot above - written whole, with `handoff path` telling where.

---

## Read / write triggers

| Trigger | Section | Operation |
| ------- | ------- | --------- |
| Plan phase, Step 1 (Load context) | `## Decisions` | **Read** - follow the active decisions or supersede them |
| Plan phase, step 2 (Architectural Decisions) | `## Decisions` | **Append** - `decision add`, only for project-level decisions |
| Pause work / end of session | `handoff.md` | **Replace** - write the feature's whole file |
| Resume work / start of session | `handoff.md` | **Read** - `handoff show`, then reconcile with git before acting |
| Resume work / start of session | `## Decisions` | **Read** - reconfirm the active constraints before designing |
| Closing of the Delivery (`Entrega`) stage (Resume) | `handoff.md` | **Replace** - feature completed + the push (`**Push**`) + the Delivery selection (`**Entrega**`: documents generated between `pull-request.md` and `decisions.md`, or `no document`) with the paths |
| User postpones the advance to the next stage | `handoff.md` | **Replace** - stage completed and the next one pending confirmation |
| User accepts the offer of a fresh context (entry of the Execute or of the Entrega) | `handoff.md` | **Replace** - stage approved, `Next step` (the first task of the Execute, or `delivery_prepare.py --docs <seleção>`) and what was answered in the question; after `/compact` or in the new session, the Handoff is the source |

---

## Write rule (critical)

Each lifecycle has its own file and its own writer:

- **Decisions** go into `state.md` only through `state_memory.py decision add`. Never edit `state.md` by hand: a hand edit races with another feature appending at the same moment, and picks its AD number without the lock.
- **The pause** writes the feature's `handoff.md`, whole. It never writes `state.md` - not even the former `## Handoff` section of an older project.

Breaking the rule is silent data loss: a decision of another feature erased, two decisions with the same number, or the snapshot of one feature overwritten by another's.

---

## Pause / resume procedure

### Pause

1. `state_memory.py handoff path <ID_Task>` - the path of the feature's `handoff.md`.
2. Write the whole file: the `## Handoff` heading and the current snapshot.
3. DO NOT touch `state.md`.
4. Leave the working tree as it is and record the pending files in **Uncommitted files**. DO NOT commit work that has not closed the cycle (gate + test adequacy) and DO NOT use `git stash` - the atomic commit only exists through the normal Execute cycle, and the resume reconciles the partial work through the tree (see Resume below).

### Resume

1. Choose the company (first step of SKILL.md - it is its artifacts directory that contains `state.md` and `Plan/`) and run `state_memory.py handoff show <ID_Task>` (`result=LEGACY` = the snapshot came from the former section of `state.md`). `**Company**` in the Handoff different from the chosen one → ask which one applies before proceeding.
2. Reconfirm the active decisions (`state_memory.py decision list --active`) - has nothing been superseded since the last session?
3. Read the Handoff - treat it as a **hypothesis** for feature, phase/task, next step, blockers, uncommitted files, branch - not as absolute truth by itself.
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
- `state_memory.py decision add` assigns them (the next after the highest, under the lock of `state.md`); the first decision of a project is `AD-001`. Never pick a number yourself.
- Runners that sync the artifacts through git (jarvis-sdlc, `artifacts_repo`) can still take the same number on two machines at once: the merge driver of `state.md` keeps both decisions and renumbers the incoming one, with a `**Note**` line saying so.
