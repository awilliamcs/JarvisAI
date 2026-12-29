# Constitution

**Goal**: establish the project's persistent principles (tech stack, code standards, security rules, business context) that serve as **immutable context** for all of the AI's operations. Nothing is specified, designed or implemented unless the Constitution exists, is valid and has been read.

**Mandatory phase.** It runs at the start of every new feature, in any scope (Small to Complex). When the documents are up to date, the cost is low: validate and load.

---

## Artifacts

| File | Content | Mandatory |
| ------- | -------- | ----------- |
| `<artefatos>/Constitution/guidelines.md` | Rules that all generated code follows: engineering principles, code standards, errors and logs, tests and minimum coverage, security (auth, OWASP, secrets, LGPD), API standards, versioning, Definition of Done and the AI's operating rules | yes |
| `<artefatos>/Constitution/business.md` | Product vision, goals and metrics, profiles and permissions, scope, numbered business rules (BR-001), domain glossary, compliance and stakeholders | yes |
| `<artefatos>/Constitution/architecture.md` | Tech stack with versions, architectural style, components (with diagram), folders and layers, integrations, data, non-functional requirements, environments and CI/CD, ADRs and allowed/forbidden dependencies | yes |
| `<artefatos>/Constitution/jira/<chave>.md` (e.g. `nn-1234.md`) | History of the Jira card, enriched by the code and by the prompt | only when the request names a card ([jira.md](jira.md)) |

All the files carry in the header (frontmatter) `created_at` and `updated_at` in the format `YYYY-MM-DD`; the three documents also carry `sources_hash` (hash of the source files **of that document**, written by `--stamp`, which also records the hash of each file in `Constitution/.sources.json` - never edit that file by hand). File names always in lowercase. Content in the artifacts' language: the company's `language` from the configuration file, English when none is set, unless another language is requested in the prompt.

**Structure follows the language.** Section titles, table columns, labels and front matter keys are in English by default (any language other than Portuguese); when the artifacts' language is Portuguese they are the Portuguese names (`criado_em`, `atualizado_em`, `fontes_hash`, `## Regras de negócio`...). The titles of the chosen template do not change, because the gate depends on them; the gate accepts both structures (the pairs are in `scripts/labels/guidelines.json`, `business.json`, `architecture.json` and `jira.json`), and `--stamp` keeps the key names the document already uses. This file cites the English names. Templates: [constitution-templates.md](constitution-templates.md) (English structure) or [constitution-templates.pt-BR.md](constitution-templates.pt-BR.md) when the artifacts' language is Portuguese.

## Process

### 1. Plan: generate, update or keep

```
python3 <jarvis-root>/scripts/validate_constitution.py --plan [--jira <CHAVE>] --root <raiz-do-projeto> --company <id>
```

`--company <id>` is the company chosen in the [first step](../SKILL.md#company-first-step) of the flow (it is its `artifacts.dir` and `group` that locate `<artefatos>`); omit it only when no company is configured.

The script decides, deterministically, the action for each document from the header: the `sources_hash` and the `updated_at`. The hash is **per document** - each one covers only the files that feed it (`business.md` does not change because a `package.json` changed): manifests, Dockerfile/compose, CI, linters, test configs, `Makefile`/`.env.example`, README/CONTRIBUTING/CLAUDE.md/AGENTS.md/GEMINI.md, `.claude/memory/` and ADRs, according to the sources table in step 3. Lockfiles are left out: they change on every transitive update without changing anything in the Constitution.

**4-day grace period.** Changed sources only call for an update when the document was updated **more than 4 days ago**. Within the grace period the plan says KEEP, reports the date on which the review is released and **nothing is looked up in the code** to update the document - projects with several features per week review the Constitution at most once a week, and an idle project is not regenerated every fortnight:

| Situation | Action |
| -------- | ---- |
| File does not exist | **GENERATE** |
| Header missing or invalid, or `updated_at` older than 45 days | **UPDATE** (the plan prints the reason) |
| `sources_hash` missing or different from the document's current hash **and** `updated_at` older than 4 days | **UPDATE**, incremental: the plan lists the changed/new/removed files and the sections they feed |
| `sources_hash` different, but `updated_at` up to 4 days old | **KEEP** (grace period): only read the file; the review is left for the next feature after the printed date |
| `sources_hash` equal to the current one and `updated_at` up to 45 days old | **KEEP**: skip the generation and only read the file |

Follow the action indicated for each file. Do not regenerate a document marked as KEEP - not even to "check" the sources during the grace period -, unless the user asks for it or the current request contradicts what is written. In that case, ask first (it is an amendment, which is valid at any time). `--min-age <dias>` changes the grace period; `--min-age 0` goes back to asking for an update on every source change.

Documents stamped before the per-document hash carry the old global hash: if the sources have not changed since then, `--plan` migrates the header by itself (without changing the date) and warns; if they have changed, the file list for the first update comes from git (commits since `updated_at` and pending changes) - without git, that first update is a full one.

**Code structure as a source (`grafo:estrutura`).** Besides the files, `architecture.md` has a source computed by the code graph: the fingerprint of the folders with code (up to 3 levels), of the dependencies between them and of the routes. A new module, a renamed layer, a new dependency between folders or a new route change the `sources_hash` of `architecture.md` and, once the grace period has passed, the plan asks to **UPDATE** only "Components and responsibilities", "Folder structure and layers" and "External integrations and contracts" (line `code structure changed`). A new file in a folder that already exists changes nothing. A document stamped before this source is migrated by `--plan` without changing the date. Without indexable code, or with `--no-graph`, the source does not exist.

### 2. Jira card (optional)

If the request names a card (key `NN-1234`, Jira URL or `jira <CHAVE>`), follow [jira.md](jira.md): dispatch the `jira-history` agent with the key, the **id of the company** chosen in the first step (it is from it that the Jira credentials come) and the full prompt, which writes `<artefatos>/Constitution/jira/<chave>.md`. Do this **before** the three documents: the enrichment of the card by the code feeds whatever is generated or updated. With no card in the request, this step does not apply; say so in one line in the plan summary.

### 3. Generate or update the documents

For each document marked as GENERATE or UPDATE, read the corresponding template in [constitution-templates.md](constitution-templates.md) (English structure) or in [constitution-templates.pt-BR.md](constitution-templates.pt-BR.md) when the artifacts' language is Portuguese, in full, and fill it in.

**Facts you research; decisions you ask.** Gather everything that is discoverable before asking anything ([Knowledge Verification Chain](knowledge-chain.md), Steps 1-3: the current document when it exists, then the project's code and documentation), citing the origin. This is the stage that reads the code on behalf of the following phases - when the action is UPDATE, only the sources the plan listed:

| Source | Feeds |
| ----- | -------- |
| Manifests and lockfiles (`package.json`, `go.mod`, `*.csproj`, `pyproject.toml`, `pom.xml`, `Gemfile`...) | architecture › Tech stack (real versions), Allowed dependencies; guidelines › Code standards and Test strategy when the manifest carries lint/test config. Lockfile: only a targeted search for the real version (`rg '"express"' package-lock.json`), never reading the file |
| `Dockerfile`, `docker-compose*`, `k8s/`, `terraform/`, `bicep/`, `cdk/` | architecture › Tech stack, Environments, Data |
| `README` (how to run), `docker-compose*`, `Makefile`, manifest scripts, `launchSettings.json`, `.env.example`, `appsettings*.json`/`application*.yml`, seeds | architecture › Environments and CI/CD › Local execution (commands, ports, variables with test values, authentication for tests, migrations and test data) |
| `.github/workflows/`, `azure-pipelines.yml`, `.gitlab-ci.yml` | architecture › Environments and CI/CD; guidelines › Versioning, Definition of Done |
| `.editorconfig`, linter/formatter configs (`.eslintrc*`, `ruff.toml`, `.golangci.yml`, `.prettierrc`...) | guidelines › Code standards |
| Test configs and folders, coverage thresholds | guidelines › Test strategy |
| Folder structure, modules, contracts (`openapi*`, `*.proto`, `schema.graphql`) - **through the code graph**: `python3 <jarvis-root>/scripts/code_graph.py structure --md --root <repositório> --company <id>` returns the table of folders with code, the dependencies between them (with the mermaid diagram) and the routes | architecture › Components, Folders and layers, Integrations; guidelines › API standards |
| Migrations and schemas | architecture › Data architecture; business › Glossary |
| `README*`, `CONTRIBUTING*`, `docs/`, `docs/adr/`, `CLAUDE.md`, `.github/copilot-instructions.md` | all |
| `.claude/memory/{business,architecture,guidelines}.md` (the `project-memory-keeper` trio) | the document of the same name: import the content instead of rediscovering it |
| `<artefatos>/state.md` (AD-NNN decisions) and confirmed lessons (`lessons.py list --status confirmed`) | architecture › ADRs; guidelines |
| `<artefatos>/Constitution/jira/<chave>.md` and the user's prompt | business › Business rules, Scope, Glossary |

**Components and folders come from the code, not from memory.** Paste the output of `structure --md` as the basis of "Components and responsibilities" and of "Folder structure and layers" and write on top of it only what the code does not say (the responsibility of each component, what it does not do, the dependency rule between layers). Cite the folders by their real path, in backticks. A folder with code that does not deserve a component (scripts, examples, generated code) goes into an **"Off the map"** list (`Fora do mapa` in the Portuguese structure), with the reason, in "Folder structure and layers" - the gate checks that every folder with code (2 levels, 3 or more files) appears in the document. To check before the gate: `python3 <jarvis-root>/scripts/code_graph.py check <artefatos>/Constitution/architecture.md --root <repositório> --company <id>`.

**A rule that already lives in an instruction file is cited, not copied.** `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` and `.github/copilot-instructions.md` are loaded by the tool into every session; a rule transcribed from them into `guidelines.md` is read twice. Write it as one row (or one item) with the short statement of the rule and the origin naming the file and the section (`CLAUDE.md › Design system`), without the detail that is there. Only what those files do not say, or what the Constitution decides beyond them, is written out in full. It is by that origin that the digest knows what to leave out (step 6).

Then, **ask the user only what is a decision or knowledge that is not in the repository**:

- vision, goals and metrics, stakeholders;
- business rules the code does not reveal;
- minimum coverage and dependency policy, when not configured;
- security and compliance rules that are not evident.

Group the questions by document, in a single round, and offer a recommendation for each question. When the user accepts a recommendation, record it as their decision.

**New project (empty repository):** architecture and guidelines come from the user's decisions. Recommend consulting `system-architect`.

**Specialists (optional, proportional to the project):**

- `security-specialist` for the security and LGPD rules;
- `system-architect` for style, NFRs and ADRs;
- `senior-product-owner` for business rules and metrics.

They contribute the analysis; the document is still written by you.

**When the action is GENERATE:** `created_at` = today; when the document is finished, run `python3 <jarvis-root>/scripts/validate_constitution.py --stamp <doc>.md --company <id>` (writes `updated_at` = today and the current `sources_hash`); the "Change history" records `created`.

**When the action is UPDATE (incremental):**

- The plan lists the source files that changed since the last `--stamp` and the sections they feed. **Read only those files and review only those sections** - no redoing the step 3 scan from scratch. To see what changed in a large file, prefer the diff (`git log -p --since=<updated_at> -- <arquivo>`) to reading the whole file. With no list (the plan said "full review this time"), review the whole document.
- When the update comes only from age (> 45 days, sources up to date), check the sections that depend on decisions (support versions, NFRs, stakeholders), not the sources.
- Read the current document and work on top of the difference.
- Preserve what is still true and the human edits.
- Fix what the evidence shows has changed (versions, dependencies, pipeline, folders).
- Keep `created_at`; when finished, run `--stamp <doc>.md` (replaces `updated_at` with today and writes the current `sources_hash`) and record in the "Change history" what changed. If nothing changed, record `reviewed without changes`.
- Never renumber nor reuse `BR-NNN` IDs. A rule that no longer applies stays marked as `(revoked on YYYY-MM-DD)` (`(revogada em AAAA-MM-DD)` in a Portuguese document).

### 4. Confirm with the user

On generation or on any content change, present a short summary:

- stack and versions;
- non-negotiable security rules;
- business rules (IDs);
- forbidden dependencies;
- what was decided by recommendation.

Ask for confirmation before proceeding. The Constitution becomes immutable context, so errors here propagate to all phases. Documents in KEEP do not need confirmation of the content, but the result of the plan (what was kept, generated or updated) is always shown.

### 5. Deterministic gate

```
python3 <jarvis-root>/scripts/validate_constitution.py [--jira <CHAVE>] --root <raiz-do-projeto> --company <id> [--language <código>]
```

(The older Portuguese spellings `--idioma`, `--retomada`, `--strict-fidelidade` and `--digest testes` are still accepted as aliases; the per-file record `Constitution/.fontes.json` of an older Constitution keeps being read and updated.)

The script checks:

- **The three documents:** they exist, have a header with `created_at`, `updated_at` (≤ 45 days) and `sources_hash` equal to the current hash of the document's sources (sources changed = fails: run `--plan` and update; within the 4-day grace period, or with `--resuming`, it becomes a warning), have all the mandatory sections (English or Portuguese titles) filled in or with `N/A - reason`, have no template placeholders, and the content matches the artifacts' language: a warning for English text when the language is Portuguese and for Portuguese text when it is English (other languages have no content check; `--language <código>` states the language when the user asked for one different from the company's).
- **guidelines:** the four security fronts, the minimum coverage in %, the Definition of Done as a checklist and the three AI operating rules.
- **business:** well-formed and unique `BR-NNN` rules, glossary filled in, scope in and out.
- **architecture:** version on each row of the tech stack, lists of allowed and forbidden dependencies, component diagram and the four NFR attributes.
- **architecture, fidelity to the repository (code graph; warning, error with `--strict-fidelity`):** a path cited in backticks that does not exist; a folder with code (2 levels, 3+ files) that the document does not cite. Fix the document - never silence the warning by citing a path that does not check out.
- **Card (with `--jira`):** the checks of `validate_jira.py`, plus the date header.

Non-zero exit = STOP and fix before Specify. With the gate green, run the check of the company's guardrails, when configured ([delegation.md › Guardrails of the company](delegation.md#guardrails-of-the-company) - its result goes into the summary and a FAIL into the question), announce the estimated scope and the expected path of the feature and ask whether you may advance to [Specify](specify.md) and **end the turn** - the answer comes in the user's next message (only in the automatic mode literally requested in the prompt, announce and proceed). <!-- stop:transition-constitution -->

**With JEV enabled for the company** ([SKILL.md › JEV-assisted decisions](../SKILL.md#jev-assisted-decisions)): before announcing the scope, count the files the request reaches - `python3 <jarvis-root>/scripts/code_graph.py search <termos do pedido> --root <repositório> --company <id>` (the number of files in the answer; the card's "Enriquecimento pelo código" section counts too) - and run `python3 <jarvis-root>/scripts/jev_decide.py scope --company <id> --request "<resumo do pedido>" [--card-file <artefatos>/Constitution/jira/<chave>.md] --files-touched <N>`. The count is what keeps the answer honest: the JEV reads text and, without it, leans towards Large. `act` = announce JEV's scope and the confidence; `hint` = use it as a hint and say which one you chose (then `--llm-answer "<escopo>" --why "<motivo>"` on the same command when you chose differently); `defer`, `shadow` or unavailable = estimate it yourself. In any case, record it with `stats.py scope` and confirm with the user in the same question as always; if the user changes the scope in the answer, record the confirmed one with `stats.py scope` again - the statistics compare it with the JEV's answer.

### 6. Load and proceed

With the gate green, the Constitution is **immutable context** for the rest of the feature:

| Phase | Reads (`validate_constitution.py --digest <fase>` prints exactly this) | For |
| ---- | -- | ---- |
| Specify (and `jira-history`) | `--digest specify [--area ...]`: vision, scope, BR-NNN rules, glossary, compliance + components and folder structure from `architecture.md` (+ Jira card) | Using the glossary, referencing `BR-NNN` in the acceptance criteria, respecting scope and compliance; the map of components and folders takes the light scan straight to the feature's area |
| Plan | `--digest plan [--area ...]`: the whole `architecture.md` + code/API/versioning standards from `guidelines.md` | Staying within the adopted stack and style, respecting dependencies and NFRs; a new decision that goes against the Constitution = stop and ask |
| Tasks | `--digest tasks`: test strategy, Definition of Done, Environments and CI/CD | Test strategy and Definition of Done in each task; gate commands derived from the CI |
| Execute (includes workers) | `--digest execute`: code standards, errors and logs, tests, security, DoD, AI rules + dependencies | Code standards, errors and logs, security; no dependency outside the allowed ones |
| Verifier | `--digest verifier`: security rules, DoD + dependencies | Checking Definition of Done, security rules and dependencies in the diff |
| Resume | `--digest resume`: BR-NNN rules, glossary, API standards, versioning, DoD, stack | Business and technical details of the PR text |
| Acceptance tests (`acceptance-tester`) | `--digest tests`: Environments and CI/CD (with Local execution), integrations, data architecture, security rules | How the system authenticates and which integrations and data a scenario depends on, without rediscovering it in the code |

Use the digest instead of opening the three documents: it is the same content, without the sections the phase does not use. A subagent receives the **command** in its payload and runs it once, at the start ([delegation.md](delegation.md)); the orchestrator runs it once per phase. Three cuts make it smaller - each one lists by name what it left out, and `--all` prints everything:

| Cut | Flag | What leaves the digest | Phases |
| --- | ---- | ---------------------- | ------ |
| Area of the feature | `--area <pasta>[,<pasta>]` | In "Components and responsibilities" and "Folder structure and layers" of `architecture.md`, the items that cite only paths outside the area (an item that cites no path stays; diagrams and folder trees stay whole; no item of the section in the area = the section whole). Deterministic. | specify, plan |
| Relevance to the feature | `--for "<resumo>"` | BR rules and glossary terms the JEV judges irrelevant | specify, resume (JEV enabled) |
| Instruction file already loaded | automatic | The `guidelines.md` rules whose origin names an instruction file that the tool of the session loads by itself: `CLAUDE.md` in Claude Code (and `AGENTS.md` when `CLAUDE.md` imports it with `@AGENTS.md`); `AGENTS.md` in Codex; `AGENTS.md` and `GEMINI.md` in Google Antigravity (`JARVIS_TOOL=antigravity`). Never in "Security rules", "Definition of Done" and "AI operating rules", which always come out whole. Tool not recognized = nothing is omitted | every phase with `guidelines.md` |

The area comes from what is already known when the phase starts: the card's "Related files and components", the files named in the request, `code_graph.py search <termos>`. Area unknown or uncertain = no `--area`; an omitted item that turns out to matter is one `--all` away.

**Reuse is the reason the Constitution is the first stage - and it is measured.** The dashboard shows, per feature, the reads of a source file of the Constitution (manifest, CI, lint and test config, README, instruction file) made after the digest was loaded, per stage and per agent ("Constitution sources re-read"). In the 61 sessions measured before that counter existed, those re-reads cost about as much as the digest itself, so the rule below is a rule to check, not a result to assume. A fact that is in the digest (stack, versions, components, folders, integrations, CI and local-execution commands, standards) is not looked up again in the code in any phase: the code comes in only for what the digest does not answer ([knowledge-chain.md](knowledge-chain.md)). If the code contradicts the digest, record the divergence as an amendment proposal (or, within the grace period, as a note for the next update) - never fix it silently nor ignore it.

**Immutability.** During Specify, Plan, Tasks and Execute, no agent edits the files in `<artefatos>/Constitution/`. If the work reveals that the Constitution is wrong or incomplete (e.g.: a new dependency is needed, a business rule changed), stop, explain the conflict and propose an **amendment**. With the user's approval, come back to this stage, update the document (new `updated_at` and an entry in the history) and run the gate again. Only then continue. <!-- stop:constitution-amendment -->

**Frozen per feature.** The update rule (hash of the sources with a 4-day grace period, and 45 days) applies **at the start of a feature** (the plan decides GENERATE/UPDATE/KEEP). With a feature **in progress** (resumed in the middle of Specify→Execute), the Constitution stays frozen until it closes: run the gate with `--resuming`, which downgrades "outdated" and "sources changed" to a warning - updating in the middle of the feature would change the context that the spec and the plan already used. The update happens in the Constitution stage of the next feature (the exception remains the amendment approved by the user).

**Resuming work.** When resuming a feature in progress, run the gate with `--resuming`: a document that is out of date or has changed sources becomes a warning and the Constitution stays frozen until the feature closes.
