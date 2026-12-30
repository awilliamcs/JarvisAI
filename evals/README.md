# Evals of Jarvis IA

<p align="center"><a href="../README.md">← README</a> · <a href="../documents/evals.md">Evals guide</a> · <a href="../CONTRIBUTING.md">Contributing</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki/As-Is-quality">Wiki: quality</a></p>

Cases that run the real prompts of Jarvis (agents, stages, skill descriptions) against a small fixed repository and grade what comes out. The guide - why, when to run, how a case is born - is in [documents/evals.md](../documents/evals.md). This file is the reference of the format.

```
evals/
  agents/<case>/        agent cases: case.json + overlay/ (+ inputs the payload cites)
  stages/<case>/        stage cases: case.json (start from a baked state of a fixture)
  trigger/<case>/       trigger cases, in the format of `claude plugin eval`: prompt.md + graders/*.md
  fixtures/<name>/      repo/ (the base commit), digest.md, artifacts/ (optional seed), baked/<stage>/ (frozen states)
  seeds/<name>/         a feature shared by several agent cases: overlay/ (its code) and artifacts/ (its spec, tasks...)
```

The first folder under `evals/` is the **suite**; the folder of the case is its **id** (unique in the whole tree). `fixtures/`, `seeds/` and `results/` are never read as cases.

```bash
python scripts/evals_run.py check                      # structure of every case; calls no model (CI)
python scripts/evals_run.py list                       # cases, set and state in the ledger (PASS / FAIL / STALE / NEW)
python scripts/evals_run.py run --stale                # runs what has no valid pass
python scripts/evals_run.py run --suite agents --case "reviewer-*" --trials 1 --max-cost-usd 5
python scripts/evals_run.py gate                       # exit 0 when every regression case has a valid pass
python scripts/evals_run.py compare --role verifier --models sonnet,opus --max-cost-usd 20   # which model, with numbers
```

## case.json

| Field | Meaning |
| ----- | ------- |
| `kind` | `agent` or `stage` |
| `target` | `agent`: the `name` of an agent of `agents/`. `stage`: a stage of the unattended flow (`constitution`, `specify`, `plan`, `approve`, `tasks`, `execute`, `validation`, `delivery`, `review`, `fix`) |
| `fixture` | Folder of `evals/fixtures/` |
| `baked` | `stage` cases: the frozen state to start from, `evals/fixtures/<fixture>/baked/<stage>/` (made by `evals_run.py bake`) |
| `set` | `capability` (default: new, may fail) or `regression` (must pass in every trial; holds the version gate) |
| `trials` | Trials per run (default 3). A run with fewer (`--trials 1`) is a smoke run: its pass is not written to the ledger |
| `min_pass_rate` | Share of passing trials the case needs (default `1.0`) |
| `payload` | `agent`: what the orchestrator would send to the agent. Placeholders below |
| `context` | `stage`: text added to the stage's prompt (for example the card, when there is no Jira) |
| `commit` / `branch` / `delete` | The message and the branch of the commit under review; paths the commit removes |
| `seed` | `agent`: one name or a list of `evals/seeds/<name>/`. Each seed's `overlay/` goes into the commit under review before the case's own `overlay/`; its `artifacts/` (and the case's own `artifacts/`) are copied to the project's artifacts after the commit, with the placeholders of the `.md`, `.json`, `.jsonl` and `.txt` files rendered - a seeded `tasks.md` names the commit as `**Hash**: {head}` |
| `company` | `agent`: `true` runs the agent with the sandbox's configuration (company `evals`, its artifacts folder writable), so it can run the flow's scripts with `--company evals` |
| `key` / `language` / `attempts` | `stage`: the card key (default `EV-1`), the language of the artifacts (`en`), the attempts of the stage |
| `watch` | Globs, from the root of Jarvis, of prompt files the case depends on besides its target |
| `graders` | List of graders; a trial passes when all pass |
| `description` | One line for whoever reads the case |

**Placeholders** in `payload`, `context` and the `args` of a `gate` grader: `{root}` (the sandbox repository), `{range}`, `{base}`, `{head}`, `{key}`, `{company}`, `{language}`, `{digest}` (the text of the fixture's `digest.md`), `{case_dir}`, `{fixture_dir}`, `{artifacts}`, `{jarvis_root}`, `{content}` (the git tree of the sandbox's code, as `run_gate.py` records it: a seeded `gate-log.jsonl` uses it, because it changes with the line endings of the checkout).

**What a case watches by itself:** an agent case, its agent file; a stage case, `contract.md`, `policy.md` and `stages/<stage>.md` of `skills/jarvis-sdlc/references/`; a trigger case, the `name` and `description` of every `skills/*/SKILL.md`. A stage follows a reference of `jarvis-dev` too: name it in `watch` (`skills/jarvis-dev/references/specify.md`). The version lines a bump rewrites are ignored.

## How a trial runs

**Agent case.** The fixture's `repo/` becomes a git repository with one base commit; the case's `overlay/` is copied over it and committed on `feature/change` - that commit is "the feature". The prompt is the body of the agent file, a line saying the session has no terminal, and the rendered `payload`. The tool runs in the sandbox repository through `agent_driver.py`; with Claude Code, the agent's own `model` is used unless the configuration names one for that role. The agent's final message is what the graders read.

**Stage case.** A sandbox with its own configuration file (one company, `evals`, offline, its own artifacts directory) and the baked state of the fixture. The stage runs through `sdlc_run.Orchestrator.run_stage`: the same prompt as a card, the same gate scripts, the same retries with the gate's output.

**Trigger case.** `claude plugin eval <jarvis-root> --no-publish` runs them all; this script reads its scores. A file `set` with the word `regression` in the case folder puts it in the regression set (the tool's format has no such field).

## Graders

| `type` | Options | Passes when |
| ------ | ------- | ----------- |
| `regex` | `pattern`, `flags` (`i`, `m`, `s`), `match` (`contains` \| `not_contains` \| `count:N`), `target` (`output` \| `file:<path in the repository>` \| `doc:<document of the feature>` \| `artifact:<glob from the project's artifacts folder, {key} allowed>` - the last match, the newest version) | The pattern is found (or absent, or found N times) in the target |
| `finding` | `file`, `lines` `[from, to]`, `levels`, `pattern`, `slack` (default 2) | The report has a finding (`### <file>:<line>`) at that file, within the lines (± slack), of one of the levels, whose text matches the pattern |
| `max_findings` | `levels` (default High and Medium), `max` | The report has at most `max` findings of those levels - what the agent invents |
| `stage_status` | `expect` (`done` \| `needs_input` \| `failed` \| `skipped`), `stop` | The stage ended that way (and, for a question, with that stop marker) |
| `max_attempts` | `max` | The stage passed its gate within that many attempts |
| `gate` | `script`, `args`, `exit` (default 0) | The script of `scripts/` exits with that code (`--company` and `--root` of the sandbox are added). In an agent case, with `company: true` |
| `file_exists` | `path` (glob), `exists` | A file of the sandbox repository matches (or none does) |
| `llm` | `rubric`, `target` | A model, given the rubric and the target, ends with `VERDICT: PASS`. For what code cannot tell |

Every grader takes a `name`, shown in the report. Grade what was produced, not the path taken; match the fact (file, line range, level, key term), never the wording.

## Fixtures

`repo/` is the base commit: small, with its own green test suite. `digest.md` is the Constitution digest the payload gives the agent (`{digest}`), so that a case does not depend on a generated Constitution. `artifacts/` is an optional hand-made seed copied to the sandbox's artifacts. `baked/<stage>/` holds `repo.bundle` (the repository with its commits) and `artifacts/` after the flow ran up to that stage:

```bash
python scripts/evals_run.py bake orders-service --through specify --context-file <file with the card>
```

`bake` runs the real stages, one after the other, and costs what they cost. A stage that needs a person stops it and keeps the sandbox.

## Writing a case

1. One case measures one thing. Plant exactly one defect; the overlay must leave the fixture's test suite green.
2. For every case that expects a finding, write the twin that expects none - the same change, done right.
3. Start as `capability`. Run it (`run --case <id>`); read the kept sandbox of a failed trial (`output.txt`) before blaming the prompt - a grader that refuses a correct answer is the more common defect.
4. When it passes in every trial, make it `regression`.
5. Nothing of a real project goes into a case: rewrite the situation in the fixture's domain. The `eval-writer` agent does this from a candidate (`/jarvis evals add <candidate>`).
