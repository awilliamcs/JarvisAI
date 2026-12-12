---
name: acme-guardrails
description: Example of a company's guardrails for jarvis-dev and jarvis-sdlc. Copy it outside the repository, replace the rules with the company's own and point `companies[].guardrails` to the copy.
---

Rules of Acme that hold in every stage of the flow: in the documents (spec, plan, tasks, delivery) and in the code. Each rule says what breaks it.

## Data and privacy

- **G1. No personal data in logs.** Name, document number, e-mail, phone and address are never written to a log, a metric label or an error message. Broken by: a log call that receives one of these fields or the whole object that carries them.
- **G2. New personal data is declared.** A new field with personal data appears in the spec with its purpose and who can read it. Broken by: a migration or a model with such a field that the spec does not name.

## Security

- **G3. No secret in files.** No key, token, password or connection string in the code, tests, configuration or artifacts. Broken by: a literal credential, even a test one that works somewhere.
- **G4. Every route is protected.** A new route requires authentication and checks the permission of the action. Broken by: a route without both, unless the spec says it is public.

## Multi-tenant

- **G5. Every query is scoped by tenant.** Reads and writes on tenant tables filter by the tenant of the request. Broken by: a query on such a table without the tenant filter.

## Architecture and database

- **G6. The domain does not know the infrastructure.** Code under `src/domain` does not import from `src/infrastructure` or from a framework. Broken by: such an import.
- **G7. No new dependency without a decision.** A new package is recorded in the plan with its reason. Broken by: a dependency added to the manifest that the plan does not name.
- **G8. Migrations are backward compatible.** The previous version of the application keeps working after the migration runs. Broken by: dropping or renaming a column or table in the same release that stops using it.

## Quality and scope

- **G9. No disabled test.** No test is skipped, commented out or weakened to make the change pass. Broken by: a skip marker or a removed assertion in the change.
- **G10. Money is never a floating-point number.** Amounts use the decimal type of the language. Broken by: a float or double holding an amount.
- **G11. The change stays in the card's scope.** Files outside the modules the spec names are not changed. Broken by: such a change without a recorded decision.

## How to judge

- A rule that does not apply to what the stage produced is not a finding (G5 does not apply to a spec that touches no data).
- In a document, a rule is broken when the document plans to break it (a plan that says "log the whole customer object" breaks G1).
- `FAIL` when a rule is broken; `WARN` for a point of attention that does not break one.
