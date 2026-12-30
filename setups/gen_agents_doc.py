#!/usr/bin/env python3
"""
gen_agents_doc.py - regenerates the agent index (documents/agents.md and documents/agents-index.md)
from the frontmatter of the agents.

The index (table Agent | Category | Model | Tools | In one sentence | Phase) used to be kept by hand
and drifted from the files (e.g. outdated Model column). This script rebuilds it by reading
`agents/<categoria>/<nome>.md` and:

1. replaces, in documents/agents.md, the part between the markers:

    <!-- BEGIN INDICE GERADO (python setups/gen_agents_doc.py) -->
    ...
    <!-- END INDICE GERADO -->

2. generates the whole documents/agents-index.md: only the index (the same table, with the links of
   the Agent column pointing to agents.md#<nome>), for those who need the catalog without the
   details - the file is 100% generated, do not edit it by hand.

3. replaces, in skills/jarvis/SKILL.md, the routing catalog (tables Agent | When to use
   per category; internal jarvis-dev agents marked as not routable) between:

    <!-- BEGIN CATALOGO GERADO (python setups/gen_agents_doc.py) -->
    ...
    <!-- END CATALOGO GERADO -->

   and checks that every agent name cited in the Aliases and Combinations tables of the router
   exists in agents/ (a renamed or removed agent fails).

The prose sections of agents.md (does / use when / delivers / not for / works with)
are still curated by hand, below the index. Run this script whenever a frontmatter changes.

Usage: python setups/gen_agents_doc.py [--check]
  --check  does not write; exits with 1 if agents.md or agents-index.md is outdated (for CI).

Exit codes: 0 up to date (or regenerated), 1 outdated with --check or unknown agent name
in the router, 2 markers missing.
"""

import argparse
import os
import re
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENTS_DIR = os.path.join(ROOT, "agents")
DOC = os.path.join(ROOT, "documents", "agents.md")
INDEX_DOC = os.path.join(ROOT, "documents", "agents-index.md")
BEGIN = "<!-- BEGIN INDICE GERADO (python setups/gen_agents_doc.py) -->"
END = "<!-- END INDICE GERADO -->"
ROUTER = os.path.join(ROOT, "skills", "jarvis", "SKILL.md")
CAT_BEGIN = "<!-- BEGIN CATALOGO GERADO (python setups/gen_agents_doc.py) -->"
CAT_END = "<!-- END CATALOGO GERADO -->"
CATALOG_MAX = 110  # maximum size of the router's "When to use" column (shorter than the index)
CATEGORIES = [("development", "Development"), ("infrastructure", "Infrastructure"), ("database", "Database"),
              ("business", "Business"), ("design", "Design"), ("tools", "Tools")]
# Internal agents (FASES with "*Internal*"): the catalog row says whose they are and where to redirect.
INTERNAL_HINTS = {
    "github-pr": "to `code-reviewer` (PR mode)",
    "jira-history": "to `jarvis-dev` (Constitution stage); to document a story in Jira use `jira-story`",
    "phase-batch-worker": "to `jarvis-dev` (Execute batches)",
    "code-reviewer-precommit": "to `jarvis-dev`, optional and outside the standard cycle; to review the stage or local changes use `code-reviewer`",
    "verifier": "to `jarvis-dev` (feature validation)",
    "business-validator": "to `jarvis-dev` (Validation stage - business validation)",
    "feature-code-reviewer": "to `jarvis-dev` (Validation stage - code review of the feature); to review code or a PR use `code-reviewer`",
    "pull-request-writer": "to `jarvis-dev` (Entrega stage)",
    "decisions-writer": "to `jarvis-dev` (Entrega stage)",
    "acceptance-tester": "to `jarvis-dev` (acceptance tests stage); for an assisted E2E against a test environment use `e2e-qa`",
    "docs-verifier": "to `jarvis-docs` (Verification stage); to document a system use the `jarvis-docs` skill",
    "eval-writer": "to the maintenance of Jarvis itself (`/jarvis evals add <candidate>`)",
    "pr-feedback-analyst": "to the review feedback of Jarvis itself (`/jarvis feedback <ID_Task>`, the scheduled sweep of jarvis-sdlc)",
}
# Curated text of the "When to use" column of the router's catalog (a single place, like FASES).
# An agent without an entry here uses the first sentence of the description (the generator says which are missing).
CATALOG_HINTS = {
    'api-contract': 'OpenAPI 3 contract generated from the code, contract compatibility between two services (COMPATIBLE / WARNING / BREAKING) or a Postman Collection',
    'codebase-cartographer': 'Map an existing codebase with `path:line` evidence: modules, entry points, routes, tables, jobs, dependencies, tests, technical debt',
    'domain-analyst': 'Business domain recovered from the code: capabilities, bounded contexts, context map, domain model, business rules catalog, glossary',
    'functional-analyst': 'Functional behavior from the code: feature catalog, use cases, functional specs, user journeys, workflows, sequences and states',
    'data-cartographer': 'Data documentation from schema and code: ER, data dictionary, database dependencies, data access map (who reads/writes each table)',
    'migration-strategist': 'Migration plan to a target architecture: waves, strangler fig, data migration, compatibility, rollback, cutover',
    'runbook-writer': 'Operational runbook of a service: dependencies, deploy/rollback, health checks, alerts, recovery playbooks, escalation',
    'db-audit': 'Static audit of schema, migrations and queries (PostgreSQL / SQL Server) for production readiness: findings by severity with the fix SQL',
    'release-notes': 'Release notes in Markdown (PDF optional) from the version, commits and PRs: breaking changes, security, features, fixes, deprecations',
    'adr': 'Record an architectural decision as a numbered ADR in `docs/adr/` (context, options, trade-offs, decision, consequences)',
    'architecture-diagram': 'Architecture diagram as PNG (components, layers, pipeline) from a description or from `ARCHITECTURE.md`',
    'aws-devops-engineer': 'AWS infra, CI/CD, containers, Kubernetes/EKS, Terraform/CloudFormation, monitoring',
    'azure-cloud-engineer': 'Azure infra: landing zones, VNet/Private Endpoints, App Service, AKS, Container Apps, Functions, Entra ID/RBAC, Bicep/Terraform, Azure DevOps Pipelines, Azure Monitor',
    'cache-search-engineer': 'Cache (Redis/Memcached/ElastiCache) and search (Elasticsearch/OpenSearch): invalidation, stampede, relevance',
    'code-reviewer': 'Review code: without a PR link, the local changes before opening the PR; with a link, the GitHub Pull Request (inline comments)',
    'cypress-qa-analyst': 'E2E tests with Cypress, test strategy, CI flakiness, accessibility (axe)',
    'data-generator': 'Test/seed data from the schema: Python script with Faker pt_BR, SQL/CSV/JSON output respecting FKs',
    'deployment-diagram': 'Infra topology as PNG: region, VPC, subnets, AZ, resources (ELB, ECS/EKS, RDS, S3...) and connections',
    'design-feasibility': 'Feasibility of the design (Figma) of a Jira task or GitHub issue before refinement: states, errors, async flows, API data; comment with the frontend impact',
    'e2e-qa': 'Assisted E2E validation on the real test environment (Playwright, visible browser) with an evidence package (PDF, report, ticket text)',
    'git-expert': 'Git: conflicts, history rewriting, commit recovery, branching strategy, bisect; before a destructive operation',
    'pre-refinement-dev': 'Dev pre-refinement of a Jira task or GitHub issue: rule gaps, impact on services, contracts, database, queues and integrations; comment on the task',
    'pre-refinement-qa': 'QA pre-refinement of a Jira task or GitHub issue: testability of the criteria, scenarios, edge cases, regression, test data and environment; comment on the task',
    'dotnet-backend-architect': '.NET backend: C#, ASP.NET Core, EF Core, microservices, DDD, CQRS',
    'er-diagram': 'ER diagram as PNG from `schema.sql`, a migration, `pg_dump` or Prisma',
    'go-sdet-backend': 'Go backend tests: unit, integration, mocks, fuzz, coverage, race conditions',
    'go-senior-engineer': 'Go code: write, review, debug, refactor; concurrency, APIs, microservices',
    'infra-cost-estimator': 'Cost estimate, TCO, scenario comparison, FinOps - **before** building',
    'integration-architect': 'Integrations, events, messaging (SQS, SNS, Kafka, RabbitMQ), CDC, pipelines, orchestration',
    'jira-story': 'Document or refine a story in Jira or as a GitHub issue, with technical refinement and test scenarios',
    'memory-query': 'Answer questions about the project from `.claude/memory/`, quoting it literally',
    'nodejs-backend-architect': 'Node.js/TypeScript backend: Express, Fastify, NestJS, Hono; REST/GraphQL/tRPC, Prisma/Drizzle',
    'postgres-dba': 'PostgreSQL: query tuning, EXPLAIN, indexes, partitioning, replication, HA, backup',
    'project-memory-keeper': 'Create/update the project memory, READMEs, CONTEXT.md and ADRs after changes',
    'python-engineer': 'Python: FastAPI, Django, Flask, data (pandas/polars), async, packaging, pytest',
    'security-specialist': 'AppSec/DevSecOps: threat modeling, OWASP/CWE, secrets, CVEs, IAM, release gate',
    'senior-product-designer': 'UX strategy: discovery, research, information architecture, journey, heuristics',
    'senior-product-owner': 'User stories, acceptance criteria, prioritization (RICE/MoSCoW), roadmap, OKRs, metrics',
    'senior-react-developer': 'React: components, state, performance, tests, frontend architecture',
    'sequence-diagram': 'Sequence diagram as PNG: request flow, checkout, webhook, saga, retry and errors',
    'sqlserver-dba': 'SQL Server / Azure SQL / Managed Instance: execution plans, Query Store, indexes, blocking and deadlocks, tempdb, Always On AG, backup/restore, migration',
    'state-machine-diagram': 'State machine as PNG: lifecycle of an order, subscription, ticket, job',
    'system-architect': 'Architecture decisions, system design, trade-offs, architecture reviews, ADRs, C4 diagrams',
    'technical-writer': 'End-user documentation: guides, tutorials, README, API reference, migration',
    'test-plan': 'Test plan in `docs/test-plans/`: scope, strategy per level, P0/P1/P2 cases, risks, coverage',
    'ux-designer-mobile': 'Mobile UX/UI: iOS/Android/React Native/Flutter, gestures, navigation, HIG/Material, offline',
    'ux-designer-web': 'Web UX/UI: responsive layouts, dashboards, forms, design system, WCAG',
}
# Hyphenated tokens between backticks in the router that are not agents.
ROUTER_NON_AGENT_TOKENS = {"jarvis-dev", "jarvis-docs", "agents-index", "pre-commit", "pré-commit"}
INDEX_TITLE = "# Jarvis IA agent index"
INDEX_INTRO = (
    "File generated by `python setups/gen_agents_doc.py` from the frontmatter of "
    "`agents/<category>/<name>.md` - do not edit it by hand. The details of each agent "
    "(does, use when, delivers, not for, works with) are in [agents.md](agents.md)."
)

# jarvis-dev phase(s) in which each agent usually helps (curated here, in a single place).
FASES = {
    "system-architect": "Plan",
    "dotnet-backend-architect": "Plan, Execute",
    "go-senior-engineer": "Execute",
    "nodejs-backend-architect": "Plan, Execute",
    "python-engineer": "Execute",
    "senior-react-developer": "Execute",
    "go-sdet-backend": "Tasks, Execute",
    "cypress-qa-analyst": "Tasks, Execute",
    "code-reviewer": "post-Execute",
    "code-reviewer-precommit": "*Internal* - optional, outside the standard cycle",
    "aws-devops-engineer": "Plan, Execute",
    "azure-cloud-engineer": "Plan, Execute",
    "infra-cost-estimator": "Plan",
    "integration-architect": "Plan, Execute",
    "security-specialist": "Specify, Plan, Validate",
    "postgres-dba": "Plan, Execute",
    "sqlserver-dba": "Plan, Execute",
    "cache-search-engineer": "Plan, Execute",
    "senior-product-owner": "Specify",
    "senior-product-designer": "Specify, Plan",
    "ux-designer-web": "Plan",
    "ux-designer-mobile": "Plan",
    "jira-story": "Specify",
    "github-pr": "*Internal* - post-Execute",
    "jira-history": "*Internal* - Constitution",
    "memory-query": "Specify, Plan",
    "project-memory-keeper": "post-Execute",
    "technical-writer": "Execute (docs)",
    "phase-batch-worker": "*Internal* - Execute",
    "verifier": "*Internal* - Validate",
    "business-validator": "*Internal* - Validation",
    "feature-code-reviewer": "*Internal* - Validation",
    "pull-request-writer": "*Internal* - Resume",
    "decisions-writer": "*Internal* - Resume",
    "acceptance-tester": "*Internal* - Acceptance tests",
    "adr": "Plan",
    "architecture-diagram": "Plan",
    "sequence-diagram": "Plan",
    "state-machine-diagram": "Plan",
    "test-plan": "Tasks",
    "er-diagram": "Plan",
    "data-generator": "Execute",
    "deployment-diagram": "Plan",
    "design-feasibility": "pre-Specify (refinement)",
    "pre-refinement-dev": "pre-Specify (refinement)",
    "pre-refinement-qa": "pre-Specify (refinement)",
    "e2e-qa": "post-Execute",
    "git-expert": "-",
    "db-audit": "Plan, Validation",
    "api-contract": "Plan, Execute",
    "release-notes": "post-Execute",
    "codebase-cartographer": "jarvis-docs (Generation)",
    "domain-analyst": "jarvis-docs (Generation)",
    "functional-analyst": "jarvis-docs (Generation)",
    "data-cartographer": "jarvis-docs (Generation)",
    "migration-strategist": "jarvis-docs (Generation)",
    "runbook-writer": "jarvis-docs (Generation)",
    "docs-verifier": "*Internal* - jarvis-docs Verification",
    "eval-writer": "*Internal* - maintenance of Jarvis (evals)",
    "pr-feedback-analyst": "*Internal* - after the pull request review (feedback)",
}


def frontmatter(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}
    data = {}
    for ln in text[4:end].split("\n"):
        m = re.match(r"^([\w-]+)\s*:\s*(.*)$", ln)
        if m:
            data[m.group(1)] = m.group(2).strip().strip('"')
    return data


def first_sentence(description, max_len=140):
    # The description is 1 YAML line; the 1st sentence summarizes the agent.
    text = description.replace("\\n", " ").strip()
    m = re.match(r"^(.{20,%d}?[.!?])\s" % max_len, text + " ")
    if m:
        return m.group(1).rstrip(".")
    if len(text) <= max_len:
        return text.rstrip(".")
    cut = text[:max_len]
    cut = cut[: cut.rfind(" ")] if " " in cut else cut
    return cut.rstrip(" ,;:") + "…"


def collect():
    rows = []
    for category in sorted(os.listdir(AGENTS_DIR)):
        cat_dir = os.path.join(AGENTS_DIR, category)
        if not os.path.isdir(cat_dir) or category == "_templates":
            continue  # agents/_templates/ holds the agents' templates, not agents
        for fname in sorted(os.listdir(cat_dir)):
            if not fname.endswith(".md"):
                continue
            fm = frontmatter(os.path.join(cat_dir, fname))
            name = fm.get("name", fname[:-3])
            rows.append({
                "name": name,
                "category": category,
                "model": fm.get("model", "-"),
                "tools": fm.get("tools", "all"),
                "sentence": first_sentence(fm.get("description", "")),
                "catalog": first_sentence(fm.get("description", ""), CATALOG_MAX),
                "fase": FASES.get(name, "-"),
                "internal": FASES.get(name, "").startswith("*Internal*"),
            })
    return rows


def render_table(rows, link_prefix=""):
    """Rows of the index table. link_prefix: file before the '#anchor' (empty in agents.md)."""
    out = ["| Agent | Category | Model | Tools | In one sentence | Phase in jarvis-dev |",
           "| ----- | -------- | ----- | ----- | --------------- | -------------------- |"]
    for r in rows:
        anchor = r["name"].lower()
        out.append(f"| [{r['name']}]({link_prefix}#{anchor}) | {r['category']} | {r['model']} | {r['tools']} | {r['sentence']} | {r['fase']} |")
    return out


def render(rows):
    """Generated block of agents.md (between the markers)."""
    return "\n".join([BEGIN, ""] + render_table(rows) + ["", END])


def render_catalog(rows):
    """Generated block of the router (skills/jarvis/SKILL.md): tables per category, internal agents marked as not routable."""
    out = [CAT_BEGIN]
    known = [k for k, _ in CATEGORIES]
    order = list(CATEGORIES) + [(c, c.capitalize()) for c in sorted({r["category"] for r in rows}) if c not in known]
    for key, label in order:
        group = [r for r in rows if r["category"] == key]
        if not group:
            continue
        out += ["", f"### {label} (`agents/{key}/`)", "", "| Agent | When to use |", "| ----- | ----------- |"]
        for r in group:
            if r["internal"]:
                out.append(f"| `{r['name']}` | *Internal {INTERNAL_HINTS.get(r['name'], 'to `jarvis-dev`')} - not routable* |")
            else:
                out.append(f"| `{r['name']}` | {CATALOG_HINTS.get(r['name']) or r['catalog']} |")
    out += ["", CAT_END]
    return "\n".join(out)


def unknown_router_names(text, names):
    """Hyphenated names between backticks, cited from '## Aliases' ('## Apelidos') onwards, that are not agents."""
    start = next((text.find(h) for h in ("## Aliases", "## Apelidos") if h in text), 0)
    tail = text[start:]
    cited = set(re.findall(r"`([a-z][a-z0-9]*(?:-[a-z0-9]+)+)`", tail))
    return sorted(cited - set(names) - ROUTER_NON_AGENT_TOKENS)


def render_index(rows):
    """Whole content of agents-index.md: title, explanatory line and the same table pointing to agents.md."""
    return "\n".join([INDEX_TITLE, "", INDEX_INTRO, ""] + render_table(rows, "agents.md")) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="Regenerates the agent index (documents/agents.md and documents/agents-index.md) from the frontmatter of the agents.")
    p.add_argument("--check", action="store_true", help="does not write; exits with 1 if agents.md or agents-index.md is outdated")
    args = p.parse_args(argv)

    rows = collect()
    table = render(rows)
    index = render_index(rows)
    catalog = render_catalog(rows)

    with open(DOC, encoding="utf-8") as f:
        doc = f.read()
    if BEGIN not in doc or END not in doc:
        print(f"gen_agents_doc: markers not found in {DOC} - add:\n{BEGIN}\n{END}", file=sys.stderr)
        return 2
    pattern = re.escape(BEGIN) + r"[\s\S]*?" + re.escape(END)
    new_doc = re.sub(pattern, lambda _: table, doc)

    current_index = None
    if os.path.isfile(INDEX_DOC):
        with open(INDEX_DOC, encoding="utf-8") as f:
            current_index = f.read()

    with open(ROUTER, encoding="utf-8") as f:
        router = f.read()
    if CAT_BEGIN not in router or CAT_END not in router:
        print(f"gen_agents_doc: markers not found in {ROUTER} - add:\n{CAT_BEGIN}\n{CAT_END}", file=sys.stderr)
        return 2
    new_router = re.sub(re.escape(CAT_BEGIN) + r"[\s\S]*?" + re.escape(CAT_END), lambda _: catalog, router)
    unknown = unknown_router_names(new_router, [r["name"] for r in rows])
    without_hint = [r["name"] for r in rows if not r["internal"] and r["name"] not in CATALOG_HINTS]
    if without_hint:
        print(f"gen_agents_doc: agent(s) without curated text in CATALOG_HINTS (using the 1st sentence of the description): {', '.join(without_hint)}")

    stale = [label for label, changed in (("documents/agents.md", new_doc != doc), ("documents/agents-index.md", current_index != index),
                                          ("skills/jarvis/SKILL.md", new_router != router)) if changed]
    if not stale:
        if unknown:
            print(f"gen_agents_doc: unknown agent name(s) in Aliases/Combinations of skills/jarvis/SKILL.md: {', '.join(unknown)}", file=sys.stderr)
            return 1
        print(f"gen_agents_doc: index and catalog already up to date ({len(rows)} agents in agents.md, agents-index.md and skills/jarvis/SKILL.md).")
        return 0
    if args.check:
        print(f"gen_agents_doc: index OUTDATED ({', '.join(stale)}) - run python setups/gen_agents_doc.py", file=sys.stderr)
        return 1
    if new_doc != doc:
        with open(DOC, "w", encoding="utf-8", newline="") as f:
            f.write(new_doc)
    if current_index != index:
        with open(INDEX_DOC, "w", encoding="utf-8", newline="") as f:
            f.write(index)
    if new_router != router:
        with open(ROUTER, "w", encoding="utf-8", newline="") as f:
            f.write(new_router)
    print(f"gen_agents_doc: index regenerated with {len(rows)} agents in {', '.join(stale)}.")
    if unknown:
        print(f"gen_agents_doc: unknown agent name(s) in Aliases/Combinations of skills/jarvis/SKILL.md: {', '.join(unknown)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
