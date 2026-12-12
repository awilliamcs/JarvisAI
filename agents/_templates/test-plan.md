# Test Plan: {Feature / Bug / Release}

- **Author:** {name} · **Date:** {YYYY-MM-DD} · **Status:** {Draft | Approved}
- **Related:** {issue / PR / one-pager / acceptance criteria}

## Scope

**In scope:**
- {flows / components covered}

**Out of scope (explicitly):**
- {what will not be tested here — and why}

## Strategy

{Distribution by level and justification. Where to concentrate the effort and why.}

| Level | Focus | Expected weight | Tool |
|---|---|:---:|---|
| Unit | Logic, rules, edge cases | most | {jest / go test / pytest} |
| Integration | Contracts, DB, queues, APIs | medium | {...} |
| E2E | Critical business flows | few | {cypress / playwright} |
| Non-functional | {perf / security / a11y} | according to risk | {...} |

## Test cases

### Unit

| # | Case (given → action → expected) | Priority |
|---|---|:---:|
| U1 | {Given ... When ... Then ...} | P0 |

### Integration

| # | Case | Priority |
|---|---|:---:|
| I1 | {...} | P0 |

### E2E

| # | Flow | Priority |
|---|---|:---:|
| E1 | {critical end-to-end flow} | P0 |

### Non-functional *(if applicable)*

| # | Type | Scenario / criterion | Priority |
|---|---|---|:---:|
| N1 | {perf / security / a11y} | {e.g. p95 < 200ms; OWASP ...; WCAG AA} | P1 |

## Risks & coverage gaps

| Risk area | What breaks if it fails | Mitigation / coverage |
|---|---|---|
| {...} | {impact on the user} | {cases that cover it / accepted gap} |

## Data & environment

- **Test data:** {fixtures, seeds, accounts}
- **Environment:** {local / staging / dependency mocks}
- **Preconditions:** {...}

## Definition of done (exit criteria)

- [ ] All P0 cases passing
- [ ] Target coverage: {e.g. ≥80% on the new business rules}
- [ ] Zero regression in the critical flows
- [ ] {other specific criteria}

## Handoff

- **Implement tests:** {cypress-qa-analyst / go-sdet-backend / dev}
