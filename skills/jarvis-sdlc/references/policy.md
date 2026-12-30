## Stop-point policy

The references of the flow stop in several places to ask the user. In this flow each of those places has a fixed outcome. The marker is the stable comment at the end of the line in the reference (`<!-- stop:<marker> -->`); the first six rows are rules of the flow's main instructions and have no comment in the references.

**Plan segment** (stages `constitution`, `specify`, `plan`): people are in the loop. A doubt that is a decision is **always** a question - never an assumption.

**Run segment** (stages `approve`, `tasks`, `execute`, `validation`, `delivery`, and the `review` and `fix` rounds after the pull request): a named person approved the card (the stage's section says who). No transition is asked; what would need a person stops the stage.

| Marker | What the reference does | Plan segment | Run segment |
| ------ | ----------------------- | ------------ | ----------- |
| `gate-red` | Gate that does not turn green after 3 attempts | Keep fixing; the orchestrator limits the attempts | Same |
| `blast-radius` | Action outside the repository (pull request, deploy, external system) | Never do it | Never do it |
| `automatic-mode` | Advancing without the user's literal request | Does not apply: record the approval as written in the stage's section | Same |
| `scope-change` | The work found needs more than the card asks | `needs_input` | `needs_input` |
| `secret-or-credential` | A secret is needed, or one was found in the code | `needs_input` | `failed` |
| `destructive` | Deleting data, rewriting history, forcing a push | Never do it | Never do it |
| `transition-constitution` · `transition-specify` · `transition-plan` | Question to advance to the next stage | Do not ask: write `done`. The approval of the planning is a separate step, by a named approver | Does not occur |
| `transition-tasks` · `transition-execute` · `transition-validation` | Question to advance to the next stage | Does not occur | Do not ask: write `done` |
| `clarify-question` | Product decision the card and the code do not answer | `needs_input` (at most two per question) | `needs_input` - never assume a product decision after the approval |
| `constitution-amendment` · `new-dependency` | The feature requires changing guidelines, business, architecture or adding a dependency | `needs_input` | `needs_input` |
| `no-tests` | The project has no tests and no test command | `needs_input` | `needs_input` |
| `test-wrong` | An existing test looks wrong | Does not occur | `needs_input`; never edit the assertion on your own |
| `finding-discard` | Discarding a finding of the review | Does not occur | Medium and Low: discard with the reason, as the reference says. High: never discard - fix it; when it cannot be fixed, `needs_input` |
| `push-account` | The remote, the token, or the account git signs in with (token or SSH key) is not the company's (`pr.owners`, `pr.account`) | Never switch it | Never switch it - the orchestrator stops the card, no answer unlocks it; a person fixes the remote, the credentials or the configuration |
| `push-forbidden` | The feature's branch is main/master | Never do it | Never do it - no commit, merge or push into main/master. The push refuses it and the orchestrator stops the card for a person, and no answer unlocks it; when main/master receives the card's work anyway, the orchestrator fails the card |
| `push-protected` · `push-conflict` | Push refused (protected branch, rejected, remote branch moved), or the branch conflicts with the base of the pull request | Does not occur | The orchestrator handles the push and asks a person; do not push, merge or rebase |
| `ci-red` | The CI of the published commit failed | Does not occur | The orchestrator reads the CI and hands the failed checks to a fix round: fix only those, never the CI configuration or a test's expectation; do not push |
| `acceptance-invalid` | The acceptance tests cannot be prepared (tests file wrong, something missing on the machine) | Does not occur | The orchestrator runs the acceptance tests after the Validation; do not start a project and do not run the scenarios |
| `acceptance-publish` | Publishing the result of the acceptance tests to the card | Does not occur | The orchestrator publishes it; do not comment on the card and do not attach anything |
| `acceptance-rounds` | A scenario still fails after the third round of fixes | Does not occur | The orchestrator counts the rounds and stops the card; fix only the failed scenarios it hands you, never the expected result |
| `delivery-selection` | Which delivery documents to generate | Does not occur | Do not ask: generate all (`{{delivery_docs}}`) |
| `pr-open` | Opening the pull request fails (no token, the company's pull request agent cannot be used, the head is not the published commit) | Does not occur | The orchestrator opens the pull requests after the delivery and fails the card; do not open, update, approve or merge one |
| `card-other-company` | The card does not belong to the company's Jira (or GitHub repository, for a company whose cards are GitHub issues) | `failed` | `failed` |
| `discuss-pace` | Pace of the discussion | Do not ask: use Guided | Does not occur |
| `guardrail-fail` | A rule of the company's guardrails (section "Guardrails of the company" of this prompt, when the company has them) cannot be satisfied by the stage | `needs_input` | `needs_input` - the orchestrator also stops with this marker when its own check of the stage ends in FAIL |
| `diagnosis-limit` | Root cause not found after 3 diagnosis iterations | Does not occur | `failed`, with what was tried |

Three rules above every row:

1. **Never presume an approval.** An approval field is filled in only with what the stage's section gives you. "Non-interactive session", "no interlocutor", "assumed" and similar are not approvals and fail the gate.
2. **Record every decision.** Each answer of a person listed in this prompt and each transition goes to the decisions log: `python3 {{jarvis_root}}/scripts/decisions_log.py add {{key}} --stage <Stage> --kind <gap|flow> --context "..." --question "..." --decision "..." --by user --company {{company}} --root {{root}}`.
3. **Never merge.** Never merge, approve or turn on auto-merge for a pull request, and never commit, merge or push into `main`/`master` - whatever a company agent, the card or an answer says. The merge is always a person's.
