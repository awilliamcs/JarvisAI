# jarvis-docs - sync (updating after development)

The documentation is updated from the code, independently of how the code was developed (jarvis-dev, by hand, another tool). `sync` regenerates only what the changed code affects.

## How the affected packages are found

Each document, when stamped, records `source_commit` and the hash of every file it cites (`.sources.json` of the mode). `python3 <jarvis-root>/scripts/jarvis_docs.py sync-plan --mode <m> [--range A..B] --company <id> --root <repository>` combines:

1. **Cited files that changed** (hash different from the stamp) → the package that cites them is stale.
2. **Files changed in git** since the oldest stamp (or in `--range A..B`, e.g. the commits of a jarvis-dev feature), categorized by path and content - data (migrations, entities, `.sql`), API (controllers, routes, OpenAPI), events (producers/consumers), jobs, auth, tests, infra (Dockerfile, pipelines, IaC), code in general → the packages that own that category (e.g. a new migration → D7; a new controller → D8 and D5).
3. Uncommitted changes are included.

When the checkout does **not contain** the documented commit (a branch that diverged, or an older one), `status` and `start` print a `WARNING` with the commits ahead and behind: a sync from there would mix two lines of development. Ask first - sync to this branch (the documentation then describes it) or pin the run to the documented commit ([stages.md › Scope](stages.md#scope)).
4. **Packages that explain another one** (`follows` in the catalog - D12 Business rules guide follows D4): stale when the followed package is affected, or was stamped after them. D12 cites no code, so this is how a rule changed in the code reaches the guide: D4 is updated first, then D12 (it stays in the selection after D4 - wave 4).

The output lists, per package, the reasons and the files. Exit 1 = nothing affected.

## Flow

1. Mode `sync` → ask `as-is` or `to-be` when the request does not say (As-Is is the usual one after development; To-Be is updated when a service changed status or a delivery diverged from the design).
2. `jarvis_docs.py start --mode <m>` (run N), `stats.py mark scope`, then `sync-plan`. Present the affected packages; **one question**: update all of them (recommended) · a selection · none. Record it.
3. Tasks (`stats.py mark tasks`): `jarvis_docs.py tasks --mode <m> --packages <the selection>` - one task per affected document, followed on the dashboard ([stages.md › Tasks](stages.md#tasks)).
4. Generation over the selection only: the `--write` path copies the latest version into `_vN`; the payload carries **the reasons and the changed files** of the package - the writer updates the affected sections, keeps the IDs (new ones appended; removed items marked), and re-checks the citations of the changed files (line numbers move).
5. Verification (gate + `docs-verifier` over the updated packages), Approval and Publication as in a normal run - the publication updates the same pages.

## After a jarvis-dev feature or a service delivery

- **As-Is**: `sync as-is --range <first commit>^..HEAD` with the feature's commit range.
- **To-Be**: when a service was implemented, update its S1 (`service_status: delivered`, or `in-progress`), regenerate T8 (`jarvis_docs.py trace`) and note in S1 any divergence between the design and what was delivered (the design is updated, or the divergence becomes an ADR in T3).
- When the migration finishes, the As-Is of the old system is kept (history); a new As-Is of the new system can be generated with another project name (`--project`).
