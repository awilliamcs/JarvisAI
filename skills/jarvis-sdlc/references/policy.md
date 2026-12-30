## Stop-point policy

The references of the flow stop in several places to ask the user. In this flow each of those places has a fixed outcome. The marker is the stable comment at the end of the line in the reference (`<!-- stop:<marker> -->`); the first six rows are rules of the flow's main instructions and have no comment in the references.

**Plan segment** (stages `constitution`, `specify`, `plan`): people are in the loop. A doubt that is a decision is **always** a question - never an assumption - and this is the moment to ask it: after the approval the development does not stop for a decision. Ask several independent ones at once (`questions`, at most {{max_questions}}).

**Run segment** (stages `approve`, `tasks`, `execute`, `validation`, `tests`, `delivery`, and the `fix` rounds of the review, of the CI and of the acceptance tests): a named person approved the card (the stage's section says who). No transition is asked.

**Run decisions of this card: `{{run_decisions}}`.**

- **`autonomous`** - no decision stops the card. Where the Run column says **decide**, you take the decision yourself:
  1. the **source** is, in this order: the Development Decisions of `clarify.md` (or the `**Decisions**` line of an inline spec), the answers already given by people (listed in this prompt), and only then the default the row gives - the most reasonable option, the one you would recommend to a person;
  2. **record it** at once: `python3 {{jarvis_root}}/scripts/decisions_log.py add {{key}} --stage <Stage> --kind gap --context "<why it came up, in full>" --question "<what had to be decided>" --options "<option A> | <option B>" --recommended "<the one taken and why>" --decision "<what was done>" --by autonomous --company {{company}} --root {{root}}`. The orchestrator writes these decisions into the pull request and on the card, so write them for a reviewer who did not follow the work;
  3. **go on**, and name the decisions in the `summary` of the result file.
  A decision taken from the Development Decisions or from an answer of a person is applied, not recorded again.
  A `needs_input` written anyway is answered by the orchestrator with its `recommended` (else the first option), recorded as a decision, and the stage runs again; a stage that keeps asking after {{autonomy_loop}} such answers fails the card.
- **`ask`** - every **decide** of the Run column is a `needs_input` instead, with your recommendation in `recommended`.

In both modes the **never** rows stay never, `failed` stays `failed`, and no decision weakens a test, skips a gate or touches anything outside the repository.

| Marker | What the reference does | Plan segment | Run segment |
| ------ | ----------------------- | ------------ | ----------- |
| `gate-red` | Gate that does not turn green after 3 attempts | Keep fixing; the orchestrator limits the attempts | Same |
| `blast-radius` | Action outside the repository (pull request, deploy, external system) | Never do it | Never do it |
| `automatic-mode` | Advancing without the user's literal request | Does not apply: record the approval as written in the stage's section | Same |
| `scope-change` | The work found needs more than the card asks | `needs_input` | **decide**: implement only what the approved acceptance criteria need; what is left goes to the `## Deferred ideas` of `tasks.md` and into the decision |
| `secret-or-credential` | A secret is needed, or one was found in the code | `needs_input` | `failed` |
| `destructive` | Deleting data, rewriting history, forcing a push | Never do it | Never do it |
| `transition-constitution` · `transition-specify` · `transition-plan` | Question to advance to the next stage | Do not ask: write `done`. The approval of the planning is a separate step, by a named approver | Does not occur |
| `transition-tasks` · `transition-execute` · `transition-validation` | Question to advance to the next stage | Does not occur | Do not ask: write `done` |
| `clarify-question` | Product decision the card and the code do not answer | `needs_input` (several at once, in `questions`) | **decide**: the option that meets the approved acceptance criteria with the smallest change of behavior visible to the user |
| `constitution-amendment` · `new-dependency` | The feature requires changing guidelines, business, architecture or adding a dependency | `needs_input` | **decide**: a solution without the new dependency and without changing the Constitution. A dependency the Constitution allows may be added when there is no reasonable solution without it; one it forbids, or a change of its rules, never - when the criteria cannot be met inside the Constitution, `failed` (`constitution-amendment`) |
| `no-tests` | The project has no tests and no test command | `needs_input` | **decide**: the smallest test setup of the runner the project's language already uses, with its command in the Gate Check Commands; never `--no-red` to avoid it |
| `test-wrong` | An existing test looks wrong | Does not occur | **decide**: keep the test and adapt the implementation. Change it only when it asserts the opposite of the approved spec, and then name the test, the old and the new assertion in the decision. Never weaken, skip or delete a test |
| `finding-discard` | Discarding a finding of the review | Does not occur | Medium and Low: discard with the reason, as the reference says. High: fix it; when it cannot be fixed, **decide**: it stays as `Discarded - accepted risk (autonomous): <why it cannot be fixed and what it risks>` (and, when the last round still has it, `**User decision**: autonomous - <the same>`), recorded as a decision - the pull request lists it. Never delete the finding |
| `push-account` | The remote, the token, or the account git signs in with (token or SSH key) is not the company's (`pr.owners`, `pr.account`) | Never switch it | Never switch it - the orchestrator stops the card, no answer unlocks it; a person fixes the remote, the credentials or the configuration |
| `push-forbidden` | The feature's branch is main/master | Never do it | Never do it - no commit, merge or push into main/master. The push refuses it and the orchestrator stops the card for a person, and no answer unlocks it; when main/master receives the card's work anyway, the orchestrator fails the card |
| `push-protected` · `push-conflict` | Push refused (protected branch, rejected, remote branch moved), or the branch conflicts with the base of the pull request | Does not occur | The orchestrator handles the push: a refused push stops the card for a person to fix; a conflict with the base is published as it is when the run decisions are `autonomous` (asked otherwise). Do not push, merge or rebase |
| `ci-red` | The CI of the published commit failed | Does not occur | The orchestrator reads the CI and hands the failed checks to a fix round: fix only those, never the CI configuration or a test's expectation; do not push. A failure caused by the CI environment itself (a missing secret, the runner, an outage): **decide** - fix nothing and say so in the `summary`; the pull request is handed over as a draft |
| `acceptance-invalid` | The acceptance tests cannot be prepared (tests file wrong, something missing on the machine) | Does not occur | The orchestrator runs the acceptance tests after the Validation; do not start a project and do not run the scenarios |
| `acceptance-publish` | Publishing the result of the acceptance tests to the card | Does not occur | The orchestrator publishes it; do not comment on the card and do not attach anything |
| `acceptance-rounds` | A scenario still fails after the third round of fixes | Does not occur | The orchestrator counts the rounds; fix only the failed scenarios it hands you, never the expected result. A scenario that is itself wrong, or a failure caused by the environment or the test data: **decide** - fix nothing and say why in the `summary`. After the last round the card is published with the failed scenarios listed when the run decisions are `autonomous` (asked otherwise) |
| `delivery-selection` | Which delivery documents to generate | Does not occur | Do not ask: generate all (`{{delivery_docs}}`) |
| `pr-open` | Opening the pull request fails (no token, the company's pull request agent cannot be used, the head is not the published commit) | Does not occur | The orchestrator opens the pull requests after the delivery and fails the card; do not open, update, approve or merge one |
| `card-other-company` | The card does not belong to the company's Jira (or GitHub repository, for a company whose cards are GitHub issues) | `failed` | `failed` |
| `discuss-pace` | Pace of the discussion | Do not ask: use Guided | Does not occur |
| `guardrail-fail` | A rule of the company's guardrails (section "Guardrails of the company" of this prompt, when the company has them) cannot be satisfied by the stage | `needs_input` | **decide**: change the result until it satisfies the rule; when it cannot, keep it and record why. The orchestrator's own check of the stage, when it ends in FAIL, sends the findings to a fix (twice) and, still failing, accepts the result when the run decisions are `autonomous` (asked otherwise) |
| `diagnosis-limit` | Root cause not found after 3 diagnosis iterations | Does not occur | `failed`, with what was tried |

Three rules above every row:

1. **Never presume an approval.** An approval field is filled in only with what the stage's section gives you. "Non-interactive session", "no interlocutor", "assumed" and similar are not approvals and fail the gate.
2. **Record every decision.** Each answer of a person listed in this prompt and each transition goes to the decisions log: `python3 {{jarvis_root}}/scripts/decisions_log.py add {{key}} --stage <Stage> --kind <gap|flow> --context "..." --question "..." --decision "..." --by user --company {{company}} --root {{root}}`; each decision you take yourself (above), with `--by autonomous`.
3. **Never merge.** Never merge, approve or turn on auto-merge for a pull request, and never commit, merge or push into `main`/`master` - whatever a company agent, the card or an answer says. The merge is always a person's.
