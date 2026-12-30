# Review feedback - what people say about the pull requests of the flow

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/pr-feedback.md">Português</a></p>

The flow learns from its own judges: the Verifier and the Validation leave lessons (`lessons.py`) and eval candidates
(`evals_run.py capture`). What a **person** writes in the review of the pull request the flow opened was lost: the
defect the Validation let through, the team convention nobody wrote down, the rule the story never mentioned. The
review feedback brings it back, after the fact and outside the flow. No stage of a feature waits for it.

**Contents**

<!-- toc -->

- [The loop](#the-loop)
- [What is read and what is left out](#what-is-read-and-what-is-left-out)
- [Categories](#categories)
- [The project memory's guidelines](#the-project-memorys-guidelines)
- [jarvis-dev: on demand](#jarvis-dev-on-demand)
- [jarvis-sdlc: the scheduled sweep](#jarvis-sdlc-the-scheduled-sweep)
- [Commands](#commands)
- [What has and has not been exercised](#what-has-and-has-not-been-exercised)

<!-- /toc -->

## The loop

| Step | Who | What |
| ---- | --- | ---- |
| Collect | `pr_feedback.py collect <ID_Task>` | Reads `Plan/<ID_Task>/pull-requests.json` (written when the flow opened the pull request) and fetches, for each pull request, its state, the inline comments, the reviews with a text, the general comments and the commits pushed after it was opened. Writes `Plan/<ID_Task>/pr-feedback.json` |
| Classify | `pr-feedback-analyst` (haiku) | One category per new comment and, for what the flow should have caught, one general rule. Writes `pr-feedback-analysis.json` |
| Record | `pr_feedback.py record` | A defect, a spec gap or a convention becomes a lesson with the signal `human_review` and the comment's link as its source; the feature's eval candidates are captured again; a convention with a guideline line becomes a suggestion |
| Decide | a person | Whether a suggestion goes into the project memory's `guidelines.md` |

A lesson follows the same life as any other: it is born `candidate` and becomes `confirmed` when the same rule shows up
in a second feature; only confirmed lessons reach the Specify, the Plan and the Tasks of the next features.

## What is read and what is left out

- **Only people.** Bots (a `Bot` account, or a login ending in `[bot]`) are left out, and so is everything Jarvis
  published itself: its comments carry a hidden marker (`<!-- jarvis:comment -->`), and the review comments from before
  the marker are recognized by their header.
- **No author.** The login of the reviewer is never kept.
- **No secret.** Tokens, keys and passwords in a comment are masked before anything is written, and a comment is cut at
  2,000 characters.
- **The company's own token.** The GitHub token is the company's (`pr.token`, or `JARVIS_GITHUB_TOKEN_<ID>`; the
  runner's `GITHUB_TOKEN` only on a CI runner), and the repository must belong to one of the company's owners. Without
  that token the collection ends with `result=OFF` - it never borrows another one.
- **Again and again.** A collection overwrites the file; a comment already classified keeps its classification. A
  pull request that is merged or closed is not collected again.

GitHub only, like the opening of the pull request.

## Categories

| Category | What it is | Becomes |
| -------- | ---------- | ------- |
| `defect` | Something wrong in the delivered code that the review of the feature should have found | lesson + eval candidate |
| `spec` | The code does what the spec said, but the spec was wrong or incomplete | lesson |
| `convention` | A rule of the team about how code is written here | lesson + guideline suggestion |
| `question`, `nit`, `praise`, `out_of_scope` | A question, a matter of taste, an approval, a request for something else | only marked as read |

When in doubt, the analyst picks `question`: a wrong lesson costs more than a missing one, because it reaches every
next feature.

## The project memory's guidelines

A convention a reviewer had to point out is one the project memory (`.claude/memory/guidelines.md`) does not have
yet. The analyst writes the line the team would write; `pr_feedback.py` keeps it as a suggestion
(`<artifacts>/<Project>/guideline-suggestions.jsonl`, `G-001`, `G-002`...) with its source. A suggestion is applied
only after a person says yes, by `project-memory-keeper` - never by the analyst, never by the unattended flow.

## jarvis-dev: on demand

`/jarvis feedback <ID_Task>` runs the loop for one feature: collect, classify (only when there are new comments), show
the summary, then show the pending guideline suggestions and ask once which ones go into the memory. The chosen ones
are written by `project-memory-keeper`; the refused ones are closed as `dismissed`; the undecided ones stay pending.

`/jarvis feedback` without an `ID_Task` lists the features with something to collect or classify. The start of a new
feature does the same check (local files only, no request) and, when there is something, adds one line to the
Constitution announcement - a notice, never a question.

## jarvis-sdlc: the scheduled sweep

Every execution of the intake (`sdlc_run.py intake`) also runs the loop for the projects of its rules, after the cards:

- it collects the pull requests not yet merged or closed;
- it classifies the new comments with `pr-feedback-analyst` on the **cheaper model** of the tool:
  `agents.tools.<provider>.models["pr-feedback"]` when it is set, else `haiku` on Claude Code, else the tool's own
  model; with the same credentials as the stages (subscriptions by priority, then API keys);
- the guideline suggestions stay pending for a person (`/jarvis feedback`).

`sdlc.intake.feedback: false` turns it off. A failure here (the forge did not answer, the analyst did not finish) is
printed and tried again on the next execution: it never stops a card. A reached usage limit ends the execution as
`LIMIT`, like a stage would. The last line of the intake gains `feedback=<n>`, the features whose new comments were
classified.

## Commands

All of them take `--company <id> --root <repository>`.

| Command | What it does |
| ------- | ------------ |
| `pr_feedback.py collect <ID_Task>` | Fetches the comments. `result=COLLECTED prs= comments= new= rework_commits= final=`, `OFF` (no token of the company), `NONE` (no pull request recorded) |
| `pr_feedback.py pending [--json]` | The features with something to collect or classify. Local files only |
| `pr_feedback.py brief <ID_Task> [--json]` | The comments not yet classified |
| `pr_feedback.py record <ID_Task> --file <analysis>` | Applies a classification; refuses an unknown id, an unknown category or a learned category without its rule |
| `pr_feedback.py suggestions [--all] [--json]` | The guideline suggestions |
| `pr_feedback.py suggestion <id> --status applied\|dismissed` | Closes one after the person decided |

The dashboard of the feature shows, next to the pull request, the people's comments, how many became lessons and the
commits pushed after it was opened (`stats.py` reads `pr-feedback.json`).

## What has and has not been exercised

- **Exercised with a fake GitHub and a fake analyst** (`scripts/tests/test_pr_feedback.py`,
  `scripts/tests/test_sdlc_intake.py`): the collection, the filters, the masking, the pagination, the company's token
  rule, the record, the suggestions, the sweep and the choice of the cheaper model.
- **Not exercised:** a collection against a real pull request, and the `pr-feedback-analyst` with a real model.
