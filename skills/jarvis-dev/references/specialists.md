# Specialist agents in the flow

Besides the internal subagents (`jira-history`, `phase-batch-worker`, `verifier`, `business-validator`, `feature-code-reviewer`, `pull-request-writer`, `decisions-writer`; `manual-test-writer` only on request, outside the flow), Jarvis IA has a team of specialist agents (architecture, backend per stack, testing, infrastructure, database, security, product, design). The short index is in `<skill-dir>/../../documents/agents-index.md` (one line per agent: what it does and in which phase it helps); the details (deliverables, "not for", "combines with") are in `<skill-dir>/../../documents/agents.md`, only to break ties. Resolve each agent as described in "Loading this skill's files" in SKILL.md.

Consulting specialists is optional and proportional to the scope: Small (`Pequeno`) and Medium (`Médio`) features normally do not need it.

## Per phase

- **Constitution:** `jira-history` consolidates the card, read-only, with the credentials of the chosen company (it receives the id in the payload). Updating the card in Jira is another agent (`jira-story`) and requires an explicit request. For the documents, consider `security-specialist` (security/LGPD rules), `system-architect` (style, NFRs, ADRs) and `senior-product-owner` (business rules, metrics). The `.claude/memory/` trio of `project-memory-keeper` is an import source.
- **Specify:** sensitive surfaces (auth, secrets, PII, upload, payments) → consider `security-specialist` for the security requirements; vague product features → `senior-product-owner` / `senior-product-designer`.
- **Plan:** hard-to-reverse decisions can be delegated to the specialist of the area (`system-architect`, `postgres-dba`, `integration-architect`, `infra-cost-estimator`, `ux-designer-web`...). The plan is still written by you; the specialist contributes the analysis. In Large/Complex (`Grande`/`Complexo`), `system-architect` does the Architectural Review as an independent reviewer ([plan.md](plan.md)).
- **Tasks:** each task can indicate, in `Tools`, the specialist **Agent** that executes it (e.g. migration → `postgres-dba`, E2E → `cypress-qa-analyst`). Suggest from the index; the user confirms in the approval of the tasks ([tasks.md](tasks.md)).
- **Execute:** a task with a defined Agente is executed following the **conventions** of that agent, without giving up this skill's execution contract (tests from the spec, written first and seen failing; gate; atomic commit). Whoever executes (inline orchestrator or worker) receives **only** the agent's `## Conventions for jarvis-dev tasks` section, printed by `python3 <jarvis-root>/scripts/agent_conventions.py <nome>` - never the whole definition. Agent without the section: the script returns the `description` as a fallback (exit 1); follow it and the project's conventions.
- **Entrega (Delivery):** `pull-request-writer` and `decisions-writer` (internal; only the one for the document the user selected). `manual-test-writer` stays outside the flow: the QA Tests document only on explicit request. Opening the PR with `pull-request.md` or updating the card in Jira (`jira-story`) only on explicit request ([resume.md](resume.md)).

## How to pass the request to a specialist

Pass the spec (or the relevant excerpt), the constraints from the Constitution, the specific question and the expected return format. Incorporate the analysis into the phase's artifact and record the decision in `state.md` when it is project-level ([memory.md](memory.md)). Dispatching a specialist does not authorize remote or destructive actions.
