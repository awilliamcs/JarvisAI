# Constitution - Templates

English structure — used when the artifacts' language is not Portuguese (the default). Portuguese structure: [constitution-templates.pt-BR.md](constitution-templates.pt-BR.md). The gate accepts both; do not rename headings, labels or front matter keys (the pairs are in `scripts/labels/guidelines.json`, `business.json` and `architecture.json`).

Templates of the three Constitution documents, written to `<artefatos>/Constitution/`. The titles of the `##` and `###` sections are checked by `validate_constitution.py`. Do not rename those titles. You may add text after the title (e.g. `## Security rules (non-negotiable)`) and create extra subsections.

**Mandatory header in all the files** (YAML frontmatter on the first line):

- `created_at`: date of the first generation. It never changes.
- `updated_at`: date of the last generation or update (> 45 days = stale; up to 4 days = grace period, changed sources do not call for an update).
- `sources_hash`: hash of the source files **of this document** at the time of the last update, written by `validate_constitution.py --stamp <doc>.md` (which also records the hash of each file in `Constitution/.sources.json`). Sources changed since then and a document more than 4 days old = the plan says UPDATE, listing the files and the sections to review. Do not fill it in by hand: run `--stamp` when you finish each document - it keeps the key names the document already uses.

In the Portuguese structure the keys are `criado_em`, `atualizado_em` and `fontes_hash` (plus `documento` and `projeto`); the values (`document: guidelines`) are the same in both.

**Filling rules:**

- Write in the company's language (`language` of the configuration file, English when none is set; or in the language the user asked for in the prompt), keeping the section titles of these templates (for Portuguese, the ones of the pt-BR file), in a direct and decided voice: "The code must...", never "it would be nice to...".
- Each statement comes from evidence (code, configuration, docs) or from a user decision. Nothing is invented.
- Not applicable? Write `N/A - <reason>`. Never leave the section empty.
- Facts discovered in the code cite the origin in parentheses: `(package.json)`, `(.github/workflows/ci.yml:12)`.
- Be concise: tables and lists, ideally up to ~250 lines per document. The Constitution is read before every operation.

---

## guidelines.md

````markdown
---
document: guidelines
project: [project name]
created_at: [YYYY-MM-DD]
updated_at: [YYYY-MM-DD]
sources_hash: [written by validate_constitution.py --stamp]
---

# Guidelines - [project name]

> Rules that all generated code (by humans or AI) must follow. Part of the Constitution: immutable context during Specify, Plan, Tasks and Execute; it only changes through the Constitution stage.

## Engineering principles

- [e.g.: Simplicity first (KISS/YAGNI) - the simplest solution that meets the spec]
- [e.g.: SOLID in the domain and application layers]
- [e.g.: Test-first - the failing test comes before the code]

## Code standards

| Aspect | Rule | Tool / source |
| ------ | ---- | ------------- |
| Naming | [e.g.: camelCase for variables, PascalCase for types, kebab-case files] | [e.g.: .eslintrc] |
| Formatting | [e.g.: Prettier, 2 spaces, 120 columns] | [e.g.: .prettierrc] |
| Linters | [e.g.: ESLint strict; zero warnings in CI] | [e.g.: package.json scripts.lint] |
| Language | [e.g.: code and identifiers in English; user-facing messages in the product's language] | [user decision] |
| [e.g.: Design system] | [e.g.: only the components of the design system - one line; the detail stays in the instruction file] | [e.g.: CLAUDE.md › Design system] |

## Error handling and logs

- [e.g.: Domain errors as their own types; never swallow exceptions]
- [e.g.: API error envelope: `{ code, message, details }`]
- [e.g.: Structured JSON logs with a correlation id; levels ERROR/WARN/INFO/DEBUG]
- [e.g.: Never log secrets, tokens or personal data]

## Test strategy

| Type | Scope | Tool | Required when |
| ---- | ----- | ---- | ------------- |
| Unit | [domain rules] | [e.g.: Vitest] | [always] |
| Integration | [repositories, APIs] | [e.g.: Testcontainers] | [access to a database or external service] |
| E2E | [critical flows] | [e.g.: Cypress] | [P1 journeys] |

- **Minimum coverage:** [e.g.: 80% of lines in new code; 100% in the BR-* business rules]
- [e.g.: Tests derive from the spec's acceptance criteria; they never mirror the implementation]

## Security rules

Non-negotiable: no task is completed while violating one of them.

### Authentication and authorization
- [e.g.: Every route requires authentication, except those listed in architecture.md; authorization checked on the server by role]

### Input validation
- [e.g.: Every external input is validated by schema at the edge (OWASP ASVS V5); queries always parameterized]

### Secrets management
- [e.g.: Secrets only in environment variables / vault; never in the repository, in logs or in error messages]

### Sensitive data protection (LGPD)
- [e.g.: Personal data classified; masked in logs; encrypted at rest; retention as per business.md]

## API standards

- [e.g.: REST, plural resources, versioning in the path `/v1`]
- [e.g.: Cursor pagination; dates in ISO-8601 UTC; idempotency key on payment POSTs]
- [e.g.: The OpenAPI contract is the source of truth]

## Versioning

- **Branches:** [e.g.: trunk-based; `feat/<chave-jira>-<slug>`, `fix/...`]
- **Commits:** [e.g.: Conventional Commits, one atomic commit per task]
- **Pull Requests:** [e.g.: 1 approval, green CI, description with the Jira key]

## Definition of Done

- [ ] Acceptance criteria of the spec met and verified by the Verifier
- [ ] Tests passing and minimum coverage reached
- [ ] Lint and build without errors
- [ ] No security rule violated; no secret in the diff
- [ ] No dependency outside the allowed list in architecture.md
- [ ] [documentation / changelog updated, if applicable]

## AI operating rules

1. **Always read the Constitution before acting** (`guidelines.md`, `business.md`, `architecture.md`), in every phase and in every subagent.
2. **Do not add dependencies outside the approved ones** in `architecture.md` › Allowed and forbidden dependencies. Need a new one? Stop and ask.
3. **Ask when in doubt.** Ambiguity, conflict between the spec and the Constitution or missing information: ask the user. Never assume nor invent. The question ends the turn and the flow waits for the answer; never assume there is nobody to answer - every session of the flow has a user in the chat.
4. The Constitution is immutable during Specify, Plan, Tasks and Execute. Changes only through the Constitution stage, with the user's approval and an entry in "Change history".

## Change history

- [YYYY-MM-DD] - created
````

---

## business.md

````markdown
---
document: business
project: [project name]
created_at: [YYYY-MM-DD]
updated_at: [YYYY-MM-DD]
sources_hash: [written by validate_constitution.py --stamp]
---

# Business - [project name]

> Business context that guides the technical decisions. Part of the Constitution: immutable context during Specify, Plan, Tasks and Execute; it only changes through the Constitution stage.

## Product vision

- **Problem:** [concrete pain the product solves]
- **Audience:** [who feels the pain]
- **Value proposition:** [why this product solves it better]

## Goals and success metrics

| Goal | Metric | Target | Deadline |
| ---- | ------ | ------ | -------- |
| [e.g.: reduce the financial closing time] | [e.g.: hours per closing] | [e.g.: from 16h to 4h] | [e.g.: 2026-Q4] |

## User profiles and permissions

| Profile | Description | Can | Cannot |
| ------- | ----------- | --- | ------ |
| [e.g.: Operator] | [who they are] | [allowed actions] | [forbidden actions] |

## Scope

### In scope
- [capability the product covers]

### Out of scope
- [capability explicitly excluded - and why]

## Business rules

Numbered, testable and stable: the ID is never reused. Specs and tests reference the ID.

| ID | Rule | Source |
| -- | ---- | ------ |
| BR-001 | [e.g.: An order can only be cancelled while its status is "Awaiting payment"] | [e.g.: PO / card NN-12] |

## Domain glossary

Terms that must be used identically in the code, in the specs and in the tests.

| Term | Definition | Name in the code |
| ---- | ---------- | ---------------- |
| [e.g.: Order] | [definition] | [e.g.: `Order`] |

## Regulatory and compliance constraints

- [e.g.: LGPD - legal basis, data subject rights, 5-year retention for tax data]
- [e.g.: PCI-DSS - card data never travels through our backend]

## Stakeholders

| Role | Name / team | Responsible for |
| ---- | ----------- | --------------- |
| [e.g.: Product Owner] | [name] | [priorities and business rules] |

## Change history

- [YYYY-MM-DD] - created
````

---

## architecture.md

````markdown
---
document: architecture
project: [project name]
created_at: [YYYY-MM-DD]
updated_at: [YYYY-MM-DD]
sources_hash: [written by validate_constitution.py --stamp]
---

# Architecture - [project name]

> How the system is built. Part of the Constitution: immutable context during Specify, Plan, Tasks and Execute; it only changes through the Constitution stage.

## Tech stack

| Layer | Technology | Version | Source |
| ----- | ---------- | ------- | ------ |
| Language | [e.g.: TypeScript] | [e.g.: 5.6] | [e.g.: package.json] |
| Framework | [e.g.: NestJS] | [e.g.: 10.4] | [...] |
| Database | [e.g.: PostgreSQL] | [e.g.: 16] | [e.g.: docker-compose.yml] |
| Messaging | [e.g.: RabbitMQ or N/A - reason] | [...] | [...] |
| Infrastructure | [e.g.: AWS ECS Fargate] | [N/A if managed] | [e.g.: infra/terraform] |

## Architectural style and patterns

| Decision | Rationale |
| -------- | --------- |
| [e.g.: Modular monolith with Clean Architecture] | [e.g.: small team; module boundaries ready for future extraction] |
| [e.g.: Lightweight CQRS with MediatR] | [...] |

## Components and responsibilities

<!-- Basis: `code_graph.py structure --md` (folders with code, dependencies between them, routes). Cite the folders by their real path, in backticks. -->

```mermaid
flowchart LR
  Web[Web App] --> API[API]
  API --> DB[(PostgreSQL)]
```

| Component | Responsibility | Does not do |
| --------- | -------------- | ----------- |
| [e.g.: API] | [e.g.: business rules and authentication] | [e.g.: rendering] |

## Folder structure and layers

```
[summarized tree of the main folders]
```

- [dependency rule between layers, e.g.: domain does not import infrastructure]

**Off the map** (folders with code that are not a component): [e.g.: `scripts/` - build utilities; `docs/` - code generated from Swagger | N/A - every folder with code is in the components]

## External integrations and contracts

| System | Direction | Protocol / contract | Authentication | Failure handled as |
| ------ | --------- | ------------------- | -------------- | ------------------ |
| [e.g.: Payment gateway] | [outbound] | [REST - openapi/payments.yaml] | [OAuth2 client credentials] | [retry 3x + reprocessing queue] |

## Data architecture

- [e.g.: Database per service; versioned migrations with Flyway in db/migrations]
- [e.g.: Main entities and relationships; sensitive data flagged]
- [e.g.: Backup, retention and purge]

## Non-functional requirements

| Attribute | Target | How it is measured |
| --------- | ------ | ------------------ |
| Performance | [e.g.: p95 < 300 ms on the read routes] | [e.g.: APM] |
| Availability | [e.g.: 99.9% monthly] | [...] |
| Scalability | [e.g.: 2k req/s with horizontal autoscaling] | [...] |
| Observability | [e.g.: JSON logs, RED metrics, OpenTelemetry tracing] | [...] |

## Environments and CI/CD

| Environment | Purpose | Deploy |
| ----------- | ------- | ------ |
| [e.g.: dev / hml / prod] | [...] | [e.g.: GitHub Actions on merge to main; prod with manual approval] |

- **Pipeline:** [mandatory steps: lint → tests → build → security scan → deploy]

### Local execution

> How to bring the system up on the developer's machine to test by hand. It is the reference for filling in the company's acceptance tests file (start command, port and dependencies of each project). Test values only - never real secrets.

| Item | How | Source |
| ---- | --- | ------ |
| Dependencies (database, queue, cache) | [e.g.: `docker compose up -d postgres rabbitmq`] | [e.g.: docker-compose.yml] |
| Application | [e.g.: `npm run start:dev` or `dotnet run --project src/Api`] | [e.g.: package.json, launchSettings.json] |
| Port / base URL | [e.g.: http://localhost:3000] | [...] |
| Required variables | [e.g.: `DATABASE_URL=postgres://dev:dev@localhost:5432/app` (test value)] | [e.g.: .env.example] |
| Authentication for tests | [e.g.: `POST /auth/login` with the seed user; header `Authorization: Bearer <token>`] | [...] |
| Migrations and test data | [e.g.: `npm run migration:run && npm run seed`] | [...] |

## Architectural decisions (ADRs)

| ADR | Title | Status | Date |
| --- | ----- | ------ | ---- |
| [e.g.: ADR-0001] | [e.g.: Adopt PostgreSQL] | [Accepted] | [YYYY-MM-DD] |

- Full ADRs in [e.g.: docs/adr/]. New decisions: skill `adr`.

## Allowed and forbidden dependencies

### Allowed
| Dependency | Use | Version |
| ---------- | --- | ------- |
| [e.g.: zod] | [schema validation] | [^3] |

### Forbidden
| Dependency | Reason | Alternative |
| ---------- | ------ | ----------- |
| [e.g.: moment] | [maintenance ended; large bundle] | [date-fns] |

A new dependency, outside the two lists: requires the user's approval and enters here through the Constitution stage before being used.

## Change history

- [YYYY-MM-DD] - created
````
