# Project memory skeletons

Reference for `project-memory-keeper`. Use these skeletons only when creating a file from scratch; when updating an existing file, preserve the structure that is already there.

## `.claude/memory/business.md`

```markdown
<!-- Last updated: YYYY-MM-DD -->
# Business Memory

> Owns: domain glossary, business rules, user segments, permissions, JTBD, scope.

## Product summary
One paragraph: what the product does and for whom.

## Domain glossary
| Term | Meaning |
|------|---------|

## User segments and permissions
| Segment | Capabilities | Restrictions |
|---------|--------------|--------------|

## Core business rules
- ...

## Scope
**In scope:** ...
**Out of scope:** ...

## Compliance / regulatory
- ...

## Decisions log (product/domain)
- ADR-NNNN — title — date
```

## `.claude/memory/architecture.md`

```markdown
<!-- Last updated: YYYY-MM-DD -->
# Architecture Memory

> Owns: stack, topology, NFRs, integrations, trust boundaries, threat models, security controls.

## Technical stack
| Layer | Choice | Reason |
|-------|--------|--------|

## Topology
High-level diagram or bullet list of the services/components and how they communicate.

## Non-functional requirements
| NFR | Target |
|-----|--------|
| p99 latency | |
| Throughput | |
| Availability | |
| RPO / RTO | |

## Data stores
- ...

## External integrations and trust boundaries
| Integration | Direction | Auth | Trust boundary | Threat model link |
|-------------|-----------|------|----------------|-------------------|

## Security controls
- Identity provider:
- AuthN / AuthZ model:
- Encryption at rest / in transit:
- Secrets management:
- Posture against the OWASP Top 10: ...

## Threat models
- ...

## Decisions log (architecture)
- ADR-NNNN — title — date
```

## `.claude/memory/guidelines.md`

```markdown
<!-- Last updated: YYYY-MM-DD -->
# Guidelines Memory

> Owns: code conventions, lessons learned, anti-patterns, tone of the agents.

## Conventions actually in use
| Topic | Convention | Where to see it |
|-------|------------|-----------------|
| Layers | | |
| Error handling | | |
| Mapping | | |
| Logging | | |
| Validation | | |
| Tests | | |

## Engineering fundamentals
- SoC / DRY / KISS / YAGNI / SOLID — applied as: ...

## Anti-patterns banned in this repository
- ...

## Vulnerability classes already fixed
| Class | When | Fix idiom | Anti-pattern to avoid |
|-------|------|-----------|-----------------------|

## Tone of the agents
Direct, technical, opinionated. Cite files and line numbers.
```

## ADR (`docs/adr/NNNN-titulo-kebab.md`)

```markdown
# ADR-NNNN: Title
Date: YYYY-MM-DD
Status: Proposed | Accepted | Deprecated | Superseded by ADR-NNNN

## Context
Which problem / constraint forced this decision?

## Decision
What was decided and why?

## Alternatives considered
What else was on the table and why was it rejected? Cost / complexity / risk.

## Consequences
Positive, negative, neutral. What this commits us to.
```

## `README.md` (root)

```markdown
<!-- Last updated: YYYY-MM-DD -->
# <Project name>

One paragraph: what the project does and for whom.

## Stack
| Layer | Choice |
|-------|--------|

## Setup
Numbered steps, from clone to first run.

## Development workflow
Branches, tests, build, deploy.

## How to contribute
Conventions, PRs, where the decisions live (docs/adr/).
```

## `<folder>/README.md`

```markdown
<!-- Last updated: YYYY-MM-DD -->
# <folder name>

Purpose of the folder in one or two sentences.

## Key files
| File | Role |
|------|------|

## Patterns and dependencies
- ...

## Related modules
- ...
```
