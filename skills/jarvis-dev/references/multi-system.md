# Several systems in parallel (multi-system mode)

**Goal**: execute the same ID_Task (e.g. a Jira epic) in several repositories **at the same time**, one subagent per system per stage, without mixing the statistics: each system has its own flow, its own dashboard and its own `statistics_vN.md`, and the main thread (the orchestrator) has the general dashboard.

**When it applies:** the request mentions 2 or more repositories **and** the user asks to parallelize ("pode paralelizar", "em paralelo", "ao mesmo tempo" - "you can parallelize", "in parallel", "at the same time") or accepts the offer. Without that request, nothing changes: one flow per repository, **in sequence**, as in [SKILL.md › Workflow](../SKILL.md#workflow). A single system never uses this mode.

Offer (when the request mentions several repositories and does not say how to execute): along with the company question or the sizing, offer `In parallel (one subagent per system, one dashboard per system)` · `In sequence (one system at a time)` (written in the user's language). The answer is a recorded decision (`decisions_log.py add`).

---

## Turning the mode on

After `stats.py start` and the company, **before** the first per-system subagent:

```bash
python3 <jarvis-root>/scripts/stats.py lanes --company <id> --task <ID_Task> --roots "<repo-1>,<repo-2>,<repo-3>"
```

- It creates one **lane** per repository in this run: its own run N in the `Plan/<ID_Task>/executions.json` of each system (the same N as the `_vN` suffix of its documents), an entry in the feature's index and the initial RTK reading of each repository.
- It prints the **general dashboard** (`📊 General dashboard: <url>?sid=<sessão>`) and the **dashboard of each system** (`📊 <Projeto> (vN): <url>?flow=<Projeto>/<ID_Task>#vN`). Show all of them to the user in the same message; from then on, the link at the top of the messages is that of the general dashboard.
- It needs at least 2 valid repositories; with fewer, it writes nothing (code 2) and the flow carries on in sequence.
- It ends by itself when the skill is called again (new run). While it is in effect, `stats.py bind` does not apply (it warns and exits with 0) and no command switches the session's feature.

## Orchestrator rules

1. **One subagent per system per stage**, dispatched together (in the same turn). The **description** of each one starts with the project name in square brackets - `[front-web] Plan`, `[api-pedidos] Execute lote 2` - that is what takes the subagent, its tokens and its commits to the right dashboard. A subagent that serves all the systems (cross-review of the plans, security, `jira-history`) uses `[comum]` and stays in the orchestration.
2. **Every script with `--root <repositório do sistema>`** (validators, `run_gate.py`, `check_commit.py`, `jarvis_paths.py`, `stats.py scope/prompt/mark`), in the main thread and in the subagents. Commit with `cd <repositório> && git commit ...` or `git -C <repositório> commit ...`. That is how each gate and each commit land in the right lane. **One command per system:** the same gate for all of them in a loop (`for r in ...; do ... --root "$r"; done`) has no system - it goes to the orchestration and the stage does not close in the dashboard of any of them. Run the N gates as N commands (they can go in the same message, in parallel).
3. **Named agents, not forks.** For the per-system stages, dispatch the agent of the role (`phase-batch-worker`, `verifier`, `business-validator`, `feature-code-reviewer`, the Delivery (`Entrega`) writers) or an ordinary subagent with a **lean payload**: the command of the digest of the system's Constitution (`validate_constitution.py --digest <fase> --company <id> --root <repo>`, which the agent runs once), the spec/plan excerpt and the paths of the artifacts of **that** system - as in [delegation.md](delegation.md). A fork inherits the orchestrator's entire context (all the systems): in NN-388 (5 systems), a Plan by fork cost from 13M to 31M tokens and the first batch of the Execute of front-web 82M (adding the cache read).
4. **Shared document** between the systems (common decisions, contract between them, Execute payload): write it in the artifacts folder of the system that owns the contract and cite the path in the payload of the others. A subagent of one system reads at most that shared folder besides its own.
5. **One question per stage for all the systems** (confirmed mode): when the stage closes in the N systems, run the N exit gates, show a summary per system and ask **one** question with the options of the transition, valid for all of them; a system with a red gate is fixed first, without asking. Automatic mode: announce and carry on.
6. **Each system keeps its own flow:** stages, gates, `tasks.md`, Verifier, Validation (up to 5 rounds), push and Delivery are per system, with the same ID_Task. A system can advance before the others; the Delivery only closes its lane (`validate_resume.py <ID_Task> --root <repo>`).
7. **Batches:** within a system, the batches of the Execute remain in sequence ([delegation.md](delegation.md)); the parallelism is **between** systems.

## What the dashboard shows

| Dashboard | Address | Content |
| ------ | -------- | -------- |
| General (orchestration) | `?sid=<sessão>` | One card per system (stage, %, tasks x/y, tokens, active time, agents, alert when it is waiting for you) with a link to its dashboard; the tokens, the common agents and the JEV of the main thread; the sum orchestration + systems |
| Of one system | `?flow=<Projeto>/<ID_Task>#vN` | The usual dashboard, only with what belongs to that system: stages, tasks, subagents, gates, commits, tokens and artifacts; links to the general dashboard and to the other systems |

Initial prompt, end of turn, questions and permissions apply to all the dashboards (the user answers for the systems together). The active time of each system runs in parallel: the sum of the systems exceeds the session time; the **tokens** are never counted twice. Details of how each thing is attributed: [statistics.md › Several systems in parallel](statistics.md#several-systems-in-parallel-multi-system-mode).
