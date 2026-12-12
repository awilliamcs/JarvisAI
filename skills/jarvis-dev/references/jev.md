# JEV-assisted decisions (TypeSafe "System One")

**Goal**: take the small classification decisions of the flow away from the LLM (scope, agent per task, implicit dimensions, sensitive surface, criteria lint, lesson dedup, rule relevance) and hand them to a decision model that is cheap, fast and has calibrated confidence. The LLM remains the owner of all writing and of every product decision; the JEV only answers "which", "how much" and "yes or no".

**What the JEV is and is not.** The JEV is TypeSafe's model of the *System One* class: it receives a `state` (text or JSON) and typed questions and returns structured answers with probabilities. Three primitives: **Choice** (one option among several, with `confidence`), **Score** (a level on a described scale, with `confidence`) and **Noul** (probability 0..1 of "yes"). It **does not generate text**, does not write code and does not converse. It answers in about 100 ms (p50 of 331 ms end to end, with the network) and charges only input tokens (US$ 0.042 per million; output is free). English is the primary language; Portuguese is accepted with less precision, which is why the questions are kept in English in the code and the thresholds start conservative. Documentation: <https://docs.typesafe.ai/introduction>.

**Where the cost really is.** In 57 real features the JEV cost US$ 0.22 in total. What costs is the LLM turn around each call: that is why the catalog groups the questions (`spec` = four sweeps in one call; `agent --tasks-file` = every task in one call), the gates call the JEV by themselves and the output is compact by default (`--json` prints everything).

---

## Configuration (per company; router apart)

The JEV is configured in the same file as the companies (the usage file: `<install.project_dir>/jarvis.config.json`, pointed to by `JARVIS_CONFIG`, or `~/.jarvis/config.json`), in two **separate** places:

| Block | Who uses it | Key | How to enable |
| ----- | -------- | ----- | ---------- |
| `companies[].jev` | this skill (`jarvis-dev`), with `--company <id>` | `api_key` in the file (`store_key: true`) or the `TYPESAFE_API_KEY_<ID>` variable | `python setups/setup.py --enable jev --company <id>` |
| `jev` at the root | only the `jarvis` skill (router), which runs before a company exists | `api_key` or the `TYPESAFE_API_KEY` variable | `python setups/setup.py --enable jev --jev-global` |

```json
"jev": { "enabled": false, "api_key": "", "store_key": true, "model": "jev-latest", "shadow": false }
```

- `enabled` starts as `false` in every block. Enabling it is an explicit decision: the text of the spec, of the card and of the tasks starts going to an external API.
- `model`: `jev-latest` (default) or a pinned version (`jev-1.13.0`) to freeze the behavior. The versioned model that answered is recorded in every statistics event.
- `shadow`: shadow mode. The JEV answers and everything is recorded, but the skill decides as it does today. Use it for a **new decision** or a new company; the day-to-day calibration no longer depends on it (see [Calibration](#calibration-shadow-mode-and-outcomes)).
- Optional: `base_url` (e.g. a LiteLLM proxy), `timeout_s` (10), `thresholds` (`{"agent": {"act": 0.8}}` overrides thresholds per decision).
- A company's key is never used in another company's flow. With no company configured, an explicit decision (`jev_decide.py ...`, `--jev`) uses the root block; the implicit check of the gates runs only with `--company` and never falls back to the root block.
- Session variables: `JARVIS_JEV=0` turns everything off; `JARVIS_JEV_SHADOW=1` forces shadow mode; `JARVIS_JEV_CACHE=0` turns the cache off.

To check: `python3 <jarvis-root>/scripts/jev.py status --company <id>` (exit 0 available, 3 unavailable; it never prints the key) and `jev.py test --company <id>` (one minimal question to the API). `jarvis_company.py resolve <id>` shows the `jev` line that the skill announces in the first step.

---

## Single rule: `action`

Every decision comes out of `python3 <jarvis-root>/scripts/jev_decide.py <decisão> --company <id> ...` as a JSON with `answer`, `confidence`, `action`, `detail` and `summary` (compact; `--json` adds thresholds, usage, latency and the raw probabilities). What you do depends only on `action`:

| `action` | Meaning | What you do |
| -------- | ----------- | -------------- |
| `act` | confidence ≥ the decision's `act` threshold (in a per-item decision: no item in the doubt band) | Follow the answer without deliberating. Announce it in the `JEV:` line of the transition summary: "JEV: `<resposta>` (confidence 0.8x)". |
| `hint` | confidence between `hint` and `act` (per-item: at least one item in the doubt band) | Use it as a hint. The decision is yours; reread **only** the items in `detail.review` and say in one line whether you followed it. When you decide differently, run the same command again with `--llm-answer "<resposta final>" --why "<uma linha>"` (cached: free) so the disagreement is recorded. |
| `defer` | confidence below `hint` | Decide as you do today, without mentioning the JEV. |
| `shadow` | block in shadow mode | Decide as you do today. Then run the same decision again with `--llm-answer "<sua resposta>"`: this records the agreement for calibration (the cache avoids a second charge). |
| `unavailable` (exit 3) | disabled, no key, no network, API error | Decide as you do today. Do not retry in the same stage. |

Inviolable rules:

1. **It is never a gate.** No script fails because the JEV failed. In the gates, the JEV runs by itself when the company's block is enabled and produces warnings (ERROR only with `--strict-jev`, and never in shadow mode); unavailable is silent (`--jev` makes it an `INFO` line; `--no-jev` turns the check off).
2. **Only text from the artifacts and from the request** goes into the `state`: spec, clarify, tasks, card, summary of the request. Never source code, diffs, secrets, tokens, connection strings. `route --root` and `scope --files-touched` read only file **names** and counts.
3. **One call per decision per stage.** Questions about the same text go together in the same call (the JEV evaluates them in parallel): `spec` instead of `dimensions` + `sensitive` + `skip-plan`; `agent --tasks-file` instead of one `agent` per task. Never ask the question again hoping for a different answer.
4. **The JEV never writes.** `N/A because ...`, lessons, rewritten criteria, justifications: all of that remains yours.
5. **Record what it decided** in the `JEV:` line of the transition summary (`JEV: off` when the company has no JEV); the dashboard and `statistics.md` add up the JEV's tokens and cost separately.
6. **Record your overrides.** An `act` or `hint` you did not follow, or that the user changed at the confirmation, is run again with `--llm-answer --why`. The statistics also reconcile the answers with the outcomes by themselves (below).

---

## Catalog

Default thresholds (confidence 0..1). `python3 <jarvis-root>/scripts/jev_decide.py catalog` prints the list in effect.

| Decision | Moment | Primitive | `act` / `hint` | Input | Output |
| ------- | ------- | --------- | -------------- | ------- | ----- |
| `scope` | Constitution, before announcing the scope | Score, 4 levels | 0.60 / 0.35 | `--request "<resumo>"`, `--card-file`, `--files-touched N` (files from `code_graph.py search`; **always** pass it: without a count the model leans towards Large) | `Pequeno` … `Complexo` (Small … Complex) + probabilities; `answer` keeps the Portuguese canonical value and `detail.label` carries the name in the artifacts' language |
| `spec` | Closing of the Specify, **one call** | 17 Nouls | per item (below) | `--spec-file`, `--request` | `detail.dimensions[]`, `detail.discuss`, `detail.sensitive`, `detail.skip_plan`, each with its own `action`; `detail.review` = the items to reread; global `action` = `act` only when nothing is in doubt |
| `dimensions` | Specify (part of `spec`; stands alone for a rerun) | 9 Nouls + 1 | 0.60 `presente` · 0.35 `revisar` | `--spec-file` | per dimension: `presente` (present) / `revisar` (review) / `n/a` + `action`; `discuss.recommended`; `detail.dimensions[].dimension` keeps the Portuguese canonical name and `detail.dimensions[].label` carries the name in the artifacts' language |
| `sensitive` | Specify (part of `spec`); Plan only when a new integration, store or channel appears; compact flow (inline spec) | 5 Nouls | 0.60 / 0.35 | `--file` or `--text` | `flags` per surface with `action`; `security_specialist: true/false`; `review` = surfaces in doubt. Carried in the `**Security**` header of `tasks.md` |
| `skip-plan` | Closing of the Specify (part of `spec`) | 2 Nouls | 0.60 / 0.30 | `--spec-file` | `skip` or `plan` |
| `agent` | Tasks, `Agent` field of **all** the tasks | per task: Choice (agents + `NONE`) + Noul (atomic?) + Choice (code layer) | 0.70 / 0.40 | `--tasks-file <tasks.md>` (one call, chunks of 12 tasks); `--title/--where/--text` for a single task | `detail.tasks[]`: `agent`, `confidence`, `action`, `top`, `atomic_warning`, `layer`, `gate_hint` (`check`/`quick`/`full` by layer); `detail.review` = tasks to decide yourself |
| `uat` | Execute, after the Verifier's PASS | 2 Nouls | 0.60 / 0.30 | `--spec-file` | `uat` or `skip` |
| `route` | `/jarvis` router (root block), **first action** of every request with no agent indicated | Choice (agents + `jarvis-dev` + `none`; with `--category`, only the agents of the category) + 5 Nouls | 0.70 / 0.45 | `--request`, `--root <repositório>` (the script collects the stack signals: manifests, frameworks, IaC, CI - names only), `--signals` for what the repository does not show, `--category` | agent or `jarvis-dev`; `detail.add_security_specialist`; `detail.second_agent_hint` (2nd agent with p ≥ 0.30, a hint only). Its own record in `<stats>/router/router.jsonl`, dashboard in **LLM / JEV Router** (`stats.py url --router`) |

Common flags: `--llm-answer "<resposta>" --why "<uma linha>"` (records your final answer and the agreement), `--json` (full output), `--no-cache`.

Decisions embedded in the scripts (no CLI of their own):

| Where | When | What the JEV answers | Effect |
| ---- | ---- | -------------------- | ------ |
| `validate_spec.py` | by itself with the company's JEV enabled (`--no-jev` off, `--strict-jev` error, `--jev` = `INFO` when unavailable) | per acceptance criterion: observable? a single requirement? unambiguous? (3 Nouls; threshold 0.50) | WARN per criterion below the threshold; ERROR with `--strict-jev` |
| `validate_tasks.py` | the same | per task: single deliverable? (Noul, threshold 0.40) and code layer (Choice) | granularity WARN; WARN when `Tests: none` in a domain/route/repository layer |
| `lessons.py add` | `--dedup` | which existing lesson says the same? (Choice; merges with ≥ 0.80, suggests between 0.50 and 0.80) | recurrence counts even with different wordings; the merged lesson keeps the new wording in `aliases` |
| `lessons.py list` | `--for "<resumo>"` (the canonical form of the command in the Specify, Plan, Tasks and compact flow) | does this lesson change how the feature is specified, planned or tested? (Noul per lesson; keeps ≥ 0.35) | shorter list; the footer says how many were omitted |
| `validate_constitution.py --digest specify\|resume` | `--for "<resumo>"` | is this BR rule / this glossary term relevant to the feature? (Noul per item; keeps ≥ 0.20) | smaller digest; the omissions are listed at the end of the section (the other sections come out whole) |

The questions and criteria are in `scripts/jev_decide.py`, in English, versioned with the skill. Changing a threshold is configuration (`jev.thresholds`); changing a question is a change to the skill.

---

## Calibration: shadow mode and outcomes

The measurement loop closes in two ways, and both feed the same card of the dashboard ("concordância LLM×JEV (sombra ou desfecho)" - LLM×JEV agreement, shadow or outcome):

1. **Outcomes, by themselves.** When the statistics consolidate a feature they compare each `jev` event with what actually happened: `scope` with the last `stats.py scope` (the one confirmed by the user), `agent` with the `Agent` lines of the approved `tasks.md`, `skip-plan` / `spec` with the existence of `plan.md`, and `route` with the first subagent dispatched in the following 15 minutes of the same session. Nothing to do in the prompt besides what the flow already does (record the confirmed scope again when the user changes it; approve the `tasks.md`).
2. **Overrides and shadow mode.** `--llm-answer --why` records the cases the outcome cannot see (a `hint` you did not follow, a surface you added). Shadow mode (`shadow: true`) is for a **new decision** or a new company, where you want the record before letting it act.

How to read the data (`statistics.md › JEV` and the dashboard card, `by_decision[]`):

- high agreement (≥ 0.85) with `act` = keep it; the `hint` band may shrink (lower `act` in `jev.thresholds`);
- frequent disagreement in one decision = raise its `act` or keep only `hint`; a disagreement concentrated in one answer = a bias to correct in the input (see below), not in the threshold;
- `hint` above 50% of the events of a decision = the threshold is too high for the quality of the input, or the input is too thin (a scope without `--files-touched`, a spec without criteria).

Known biases, from the first 57 features (correct the input before touching the threshold):

| Decision | What the data showed | What to do |
| -------- | -------------------- | ---------- |
| `scope` | `Grande` (Large) in 55% of the answers; the model reads text and leans towards the bigger size | always pass `--files-touched` from the code graph; compare with the confirmed scope on the dashboard before changing the threshold |
| `skip-plan` | `plan` in 91% of the answers | expected: the Plan is the safe answer; the override (`--llm-answer skip`) is what tells when the model is too conservative |
| `dimensions` | 90% `hint` (the global confidence is the minimum of the 9 Nouls) | fixed in 1.17: the action is per item; reread only `detail.review` |
| `route` | 43% `hint`/`defer` without `--signals` | fixed in 1.17: `--root` collects the signals by itself |

Thresholds scale with the risk: a wrong agent choice costs little (the Execute fixes it); a wrong scope costs a whole feature. That is why `agent` acts at 0.70 and `scope` only recommends (the user's confirmation already exists).

---

## Cost, limits and known weaknesses

| Item | Value |
| ---- | ----- |
| Input price | US$ 0.042 per 1M tokens (output is free) |
| Typical latency | ~100 ms per call in the API; p50 of 331 ms measured end to end |
| Context / `state` | 64k / 32k tokens (the client truncates the `state` at ~80k characters) |
| Rate limits | dynamic; 429/529 get up to 3 attempts with a wait |
| A typical feature | 5 to 10 calls (`scope`, `spec`, `agent --tasks-file`, the two gates, `uat`, lessons and digest), a fraction of a cent in total; 57 features cost US$ 0.22 |

Published weaknesses of `jev-1.13`: literal reading of the question; counting, numbers and dates are unreliable (which is why counts go in ranges, such as `--files-touched`); double negation and indirection; a large, irrelevant `state` distracts (which is why the decisions receive excerpts, not whole files, and `agent --tasks-file` sends chunks of 12 tasks); adversarial content is treated as neutral (the artifacts are internal). Full jaggedness: <https://docs.typesafe.ai/model-jaggedness/jev-1.13.md>.

---

## Privacy and security

- The `state` leaves the machine for `api.typesafe.ai` (or for the configured `base_url`). Enable it only in the companies that accepted this; the default is off.
- The key is kept in plain text in the file (`store_key: true`) or in the user's environment variable (`store_key: false`). Do not version the filled-in file.
- `jarvis_company.py list|resolve`, `setup.py --show` and the statistics events never write the key; only its origin (file or variable).
- The response cache is kept in `<stats>/jev-cache/` (the single statistics directory: `JARVIS_STATS_DIR`, `stats.dir` of the configuration file or `<JARVIS_ARTIFACTS_DIR>/.stats`) (outside the repositories) and stores the `state` that was sent: delete it if a sensitive artifact went by mistake.

---

## Escape

`python3 <jarvis-root>/scripts/jev.py ask --company <id> --state-file <json|txt> --questions-file <json>` makes a generic call for a case outside the catalog. Use it sparingly and only for classification decisions; if the question repeats, it deserves to enter the catalog.
