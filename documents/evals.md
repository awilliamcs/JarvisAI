# Evals - measuring the prompts of Jarvis itself

<p align="center"><a href="../README.md">← README</a> · <a href="../evals/README.md">Case format</a> · <b>English</b> · <a href="pt-BR/evals.md">Português</a></p>

The unit tests of `scripts/tests/` prove the scripts: the gates, the orchestrator, the dashboard. Nothing proved the
prompts. A change in `specify.md`, in the stage contract of `jarvis-sdlc` or in the `feature-code-reviewer` agent
shipped without anyone knowing whether the flow got better or worse. An **eval** runs the real prompt against a small
fixed repository, several times, and grades what comes out.

Evals are part of the development of Jarvis, not of the features it develops: no stage of `jarvis-dev` or
`jarvis-sdlc` runs one, and they are never installed. They live in [`evals/`](../evals/README.md) of this repository
and run on a maintainer's machine.

**Contents**

<!-- toc -->

- [What is measured](#what-is-measured)
- [Graders: code first](#graders-code-first)
- [Two sets, one ledger](#two-sets-one-ledger)
- [When they run](#when-they-run)
- [LLM tools](#llm-tools)
- [From a real failure to a case](#from-a-real-failure-to-a-case)
- [Stage cases need a baked state](#stage-cases-need-a-baked-state)
- [What has and has not been exercised](#what-has-and-has-not-been-exercised)

<!-- /toc -->

## What is measured

| Suite | Kind | What a case does | What it answers |
| ----- | ---- | ---------------- | --------------- |
| `evals/agents/` | agent | Runs one agent over a fixture repository plus a commit with a planted defect - or with none | Does the reviewer find what is there? Does it invent what is not? |
| `evals/stages/` | stage | Runs one stage of the unattended flow, from a frozen state, through the same code path as a card: same prompt, same gate scripts, same retries | Does the stage still pass its gate at the first attempt? Does it still ask a person what only a person can decide? |
| `evals/trigger/` | trigger | Sends a request and checks which skill fires | Does a feature go to `jarvis-dev`, a card to `jarvis-sdlc`, a system to `jarvis-docs` - and a general question to none? |

The verifiers (`feature-code-reviewer`, `business-validator`) come first because they are the judges of the flow: every
feature trusts what they find, and nothing measured them. Each case with a planted defect has a twin without it, so
that a reviewer that flags everything does not score well.

The vocabulary is the one in general use for agent evals: a **case** is a task with its inputs and its success
criteria; a **trial** is one attempt; a **grader** scores a trial; a **suite** groups cases. A case passes when every
trial passes - the consistency of an unattended flow matters more than its best attempt.

## Graders: code first

A grader reads **what was produced**, never the path the model took: the status line of a report, a finding at a file
and line range with its level, a count of invented findings, a pattern in a generated document, the outcome of a
stage, the exit code of a gate script. The gate scripts of the flow (`validate_spec.py`, `validate_tasks.py`,
`validate_state.py`...) are the graders of a stage case: they already say whether a stage did its job.

A model grades (`llm`, with a rubric) only what code cannot tell, and its rubric names the evidence a PASS needs.

## Two sets, one ledger

| Set | Meaning | Effect |
| --- | ------- | ------ |
| `capability` | New. May fail: it is the hill to climb | Reported; never blocks |
| `regression` | Passes in every trial and must keep passing | Holds the version gate |

A case is born `capability` and becomes `regression` by a person's decision, after it passes in every trial.

The **ledger** (`.stats/evals/ledger.json`, not versioned) keeps the last result of each case together with a hash of
everything the case depends on: the case itself, its fixture and the prompt files it watches (its agent; its stage's
prompts; the skill descriptions). A result is valid only while that hash is the same. So:

- `python scripts/evals_run.py list` shows, after a change, which cases became `STALE`;
- `python scripts/evals_run.py run --stale` runs only those;
- a version bump does not make anything stale: the version lines of a `SKILL.md` are left out of the hash.

A run with fewer trials than the case asks for (`--trials 1`) is a smoke run: a failure is recorded, a pass is not.

## When they run

| Moment | Command | Calls a model |
| ------ | ------- | ------------- |
| Pull request and push to `main` (CI) | `python scripts/evals_run.py check` - the structure of every case | No |
| After changing a prompt | `python scripts/evals_run.py run --stale` (or `--changed main`) | Yes |
| Before a version | `python setups/bump_version.py <new>` calls the gate: it refuses the version while a regression case has no valid pass | No (it reads the ledger) |
| While improving a prompt | `python scripts/evals_run.py run --case "<glob>" --trials 1` | Yes |

Nothing that calls a model runs in the CI: a run costs what the tool costs and uses the login of whoever runs it.
`--max-cost-usd` stops a run when the cost the tool reports reaches the ceiling (exit 2, partial). The version gate
can be skipped with a reason - `python setups/bump_version.py <new> --skip-evals "<reason>"` - which is printed and
belongs in the CHANGELOG.

`run` prints one line per case (trials, pass rate, the rate before, cost) and, for a failed trial, the grader that
failed and the folder where its sandbox was kept, with the model's output in `output.txt`. Read it before changing the
prompt: a grader that refuses a correct answer is the more common defect. Exit codes: `0` every regression case
selected passed, `1` one failed, `2` partial (a trial could not run), `3` usage.

## LLM tools

Agent and stage cases run through `scripts/agent_driver.py`, the same adapter of `jarvis-sdlc`: `--tool claude`,
`--tool codex` or `--tool copilot` (default: `agents.default` of the configuration file, else Claude Code). The tools
and the models are the ones of the `agents` block of the usage file; with Claude Code and no model configured for a
role, an agent case uses the `model` of the agent's own frontmatter. The ledger records which tool produced each
result.

The trigger suite is the exception: it is written in the format of the tool's own runner, `claude plugin eval`, which
`evals_run.py` starts (always with `--no-publish`: the report stays on the machine) and reads. With another tool the
suite is reported as not run.

## From a real failure to a case

The best cases come from what really went wrong. The flow already records it, so the capture costs nothing:

1. **Capture, by script.** When a feature's commits are pushed (`push_feature.py`) and when a card of the unattended
   flow ends (`DONE` or `FAILED`), the signals of that feature are appended to
   `<artifacts>/<Project>/evals/candidates.jsonl`: the lessons distilled from the Verifier and the Validation (an
   acceptance criterion without evidence, a surviving mutant, a finding of the reviewer, a business gap), a stage that
   failed, a stage that needed more than one attempt to pass its gate, a review of the pull request that still found a
   blocking problem. Each candidate names the prompts a case would exercise. No model is called and nothing is read
   from the code.
2. **The candidates stay with the company.** They are written to the artifacts directory, outside this repository,
   and never leave it by themselves.
3. **Curation, by a person.** `python scripts/evals_run.py candidates --company <id> --root <repository>` lists them.
4. **Writing, by an independent agent.** `/jarvis evals add <candidate>` dispatches `eval-writer`: it reduces the
   failure to the smallest reproduction on a fixture, with nothing of the project it came from, plants one defect,
   writes the clean twin and the graders, and leaves a proposal in `<artifacts>/<Project>/evals/proposals/<id>/`. It
   never writes into this repository and never runs a case.
5. **Review, by a person**, who moves the case into `evals/` as `capability`.

The agent is separate for the same reason the Verifier is: whoever wrote a prompt is the worst judge of its test. It
is not part of any stage of the flow - a feature never pays for it.

## Stage cases need a baked state

A stage starts from what the previous stages left. `python scripts/evals_run.py bake <fixture> --through <stage>` runs
the real flow on the fixture up to a stage, once, and freezes the result (the repository with its commits and the
artifacts) in `evals/fixtures/<fixture>/baked/<stage>/`; a stage case names it in `baked`. Baking costs what those
stages cost, and a stage that needs a person stops it.

## What has and has not been exercised

- **Exercised with the real tool (Claude Code), one trial each:** the five agent cases of `evals/agents/`; the five
  passed, and the outputs were read to confirm that each grader matched for the right reason. One trial is a smoke
  run: none of them has run the three trials a `regression` case needs, so all of them are `capability`.
- **Exercised only with a fake tool, in `scripts/tests/test_evals.py`:** stage cases, `bake`, the `llm` grader, the
  reading of the trigger suite's result, Codex and Copilot as the tool.
- **Written and not run:** the five trigger cases. They follow the documented format of `claude plugin eval`, but the
  command answered "currently in early access" on the installation they were written on (Claude Code 2.1.232), so no
  case of the suite has run; `evals_run.py` reports them as not run, which is not a failure.
- **Not exercised:** a real `bake`. There is no stage case and no baked fixture yet, and no verifier case (the
  Verifier needs the artifacts of an executed feature, that is, a baked `execute`).
