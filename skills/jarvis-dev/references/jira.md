# Constitution › Jira card (optional)

Optional step of the [Constitution](constitution.md) stage. It runs before the three documents, so that the enrichment of the card from the code feeds whatever is generated or updated.

**Goal**: When the request starts from a Jira card, consolidate in a single local file - in the language of the artifacts (the company's `language` from the configuration file; English when none is set) - everything that is known about it (card + source code + prompt), so that the Specify starts from facts and not from memory.

**Optional step.** It only runs when the user provides a card. Without a card, the Constitution stage goes straight to the three documents.

**Depends on the company.** Jira is per company: the URL, the e-mail and the token come from the `companies[].jira` block of the Jarvis IA configuration file, for the company chosen in the [first step](../SKILL.md#company-first-step) of the flow. This step never runs without that id decided (with a single company configured, the id is that company's; with none, API access is unavailable and item 2 below applies).

---

## When to trigger

Trigger it when the request contains:

- an issue key in the `PROJ-123` format (regex `[A-Z][A-Z0-9]+-\d+`), or
- a Jira URL (`.../browse/PROJ-123`, `...selectedIssue=PROJ-123`), or
- the explicit trigger `jira <CHAVE>`.

**Company whose cards are GitHub issues** (`companies[].tracker = "github"`; `card_source.py --company <id>` prints `github`): the card is an issue - its URL, `owner/repo#123`, `GH-123` or a bare `#123` - with the key `GH-<number>`. Follow this file with the differences of [github-issues.md](github-issues.md) (reading channels, card source, security, commit footer).

Do not trigger it when the key appears only as a side reference ("parecido com o NN-10" / "similar to NN-10") and the request itself is something else - when in doubt, ask once.

The file is `<artefatos>/Constitution/jira/<chave>.md`, with the name in lowercase (e.g. `nn-1234.md`); the key stays in uppercase inside the content. A legacy file with the name in uppercase is renamed to lowercase. Remember that `<artefatos>` is the artifacts directory of the chosen company (`jarvis_paths.py --company <id>`).

**Does `<artefatos>/Constitution/jira/<chave>.md` already exist?** Read it and ask whether it should be updated with the current state of the card. With no request to update, reuse it as it is (running the validator).

## Process

### 1. Dispatch the `jira-history` agent

Resolve the `jira-history` agent as described in "Loading this skill's files" in [SKILL.md](../SKILL.md) and send:

- the key (or URL) of the card;
- the **id of the company** chosen in the first step (e.g. `acme`) - the agent uses it to check that the Atlassian MCP of the session reaches that company's site (`jarvis_company.py site <id>`), in `jira.ps1 -Company <id>` when it does not, and in `jarvis_paths.py --company <id>`;
- **the user's complete prompt**, without summarizing - every piece of information there (constraints, decisions, examples) needs to go into the file;
- the project root and whether there is source code accessible in the workspace;
- **when the Constitution already exists** (the `--plan` did not say GENERATE for `architecture.md` and `business.md`), the command `validate_constitution.py --digest specify --company <id> --root <repositório>` in the payload, for the agent to run once before the scan: glossary, BR rules, components and folder structure take the sweep of the card straight to the right area, without rediscovering the project;
- with the code graph, the card's area is found without sweeping: `python3 <jarvis-root>/scripts/code_graph.py search <termos do card> --root <repositório> --company <id>` lists the files and symbols whose name matches, and `features <arquivo>` shows the previous features that touched them. The "Code enrichment" section cites only `arquivo:linha` that the agent opened and checked (`search` is by name: it locates, it does not prove);
- the language of the artifacts (the company's `language`, unless another language is requested in the prompt).

The agent fetches the card (read-only), enriches it with the code when there is access, incorporates the prompt and writes the card to the path you pass in the payload: this run's version, `jarvis_paths.py --company <id> --task <CHAVE> --doc jira --write` (e.g. `<artefatos>/Constitution/jira/nn-1234_v2.md`). See the full format in [jira-history.md](../../../agents/tools/jira-history.md).

**Fallback without subagents:** follow the instructions of `jira-history.md` yourself, reading it in full.

### 2. Handle Jira unavailability

**The MCP is the default, the API is the fallback.** The agent uses the Atlassian MCP of the tool when the session has one, it is signed in and it reaches the site of the chosen company (the check of [atlassian-access.md](../../../documents/atlassian-access.md) - the MCP is configured in the tool, never in Jarvis, and its account is the user's, so the site is compared on every run). Otherwise, or when the MCP fails in the middle of the run, the REST API with the e-mail + token **of the company** (`companies[].jira` block of the configuration file - the usage file pointed to by `JARVIS_CONFIG` (in the default installation, `<install.project_dir>/jarvis.config.json`) or `~/.jarvis/config.json` - filled in by `python setups/setup.py`; token in the file or in the `JIRA_API_TOKEN_<ID>` variable; see [jira-api.md](../../../documents/jira-api.md)). The card file says which one was used (`Card source: Jira (MCP)` / `Jira (REST API)`). If neither works, it returns `STATUS: AWAITING_CONTENT` with the reason - the agent does not talk to the user; the one who asks is you, the orchestrator: report the reason (e.g. company with no token → `python setups/setup.py --company <id>` and restart the editor; company not provided → go back to the first step and redispatch with the id; no company configured → fill in `companies` and run the setup), ask the user to paste the content of the card and **redispatch `jira-history` with the content in the payload** (the file comes out with `Card source: pasted by the user`). Without content, the agent returns `STATUS: JIRA_UNAVAILABLE` and does not create an empty file: report that the card step could not run and ask for confirmation to proceed without it (in automatic advance mode, announce it). With the confirmation, continue the Constitution stage (three documents and gate, without `--jira`) and the Specify starts from whatever the prompt brings.

Never ask for a URL, e-mail or token in the chat, never display a token and never use another company's credentials "to test".

### 3. Deterministic gate

```
python3 <jarvis-root>/scripts/validate_jira.py <CHAVE> --root <raiz-do-projeto> --company <id> [--language <código>]
```

The stage's gate (`validate_constitution.py --jira <CHAVE> --company <id>`) repeats this check together with the three documents. It checks the header with `created_at`/`updated_at`, file name = key, title, mandatory sections filled in, consistency of the key in the Metadata, enrichment from the code (cited paths **or** `No access to the source code: <reason>`), leftover placeholders and language (a warning for English text when the artifacts' language is Portuguese and for Portuguese text when it is English; other languages have no content check; `--language <código>` states the language when the user asked for one different from the company's). The structure is English by default; when the artifacts' language is Portuguese the file uses the Portuguese names (`criado_em`, `## Metadados`, `Sem acesso ao código-fonte: <motivo>`... - the table is in [jira-history.md](../../../agents/tools/jira-history.md), the pairs in `scripts/labels/jira.json`) and the gate accepts both. The file name must be in lowercase. Non-zero exit = STOP and fix it before the Specify.

### 4. Hand over

Present to the user, in a few lines: file path, company, origin of the card, whether the code was analyzed and the main **Gaps and questions**. Then continue the [Constitution](constitution.md) stage (three documents and gate) and proceed to the Specify, which:

- loads the **brief** of the card as the primary input - `python3 <jarvis-root>/scripts/validate_jira.py <CHAVE> --brief --company <id> --root <repositório>` - plus the description (`--section "Card description"`); facts already collected are not asked again;
- turns the **Gaps and questions** into clarification questions / gray areas;
- uses the card's key as the ID_Task (e.g. `<artefatos>/Plan/NN-1234/`) and cites the key in the spec's Problem Statement.

## The card in two layers

The file keeps everything (it is the record of the collection); the context receives the brief. In the measured features the card was the heaviest item of the Constitution in the orchestrator's context: 16 KB at the median, 13 of 51 above 30 KB, up to 90 KB - most of it description and code enrichment that only one phase uses.

| Layer | Command | Content | Who loads it |
| ----- | ------- | ------- | ------------ |
| Brief | `validate_jira.py <CHAVE> --brief` | Metadata in one line, Summary and Acceptance criteria in full, Prompt information and Gaps and questions up to the limit (`--max-chars`, default 8000), the index of the other sections with their size | Specify, compact flow, `business-validator`, the Delivery writers |
| Section | `validate_jira.py <CHAVE> --section "<nome>"` | One section in full (Portuguese or English name; a `###` of Code enrichment is accepted) | Specify: Card description. Plan: Code enrichment. Anyone, when the brief does not answer |
| File | `Read` of `Constitution/jira/<chave>.md` | Everything | Only `jira-history`, which writes it, and the gate |

Summary and Acceptance criteria are never cut: a card whose criteria alone exceed the limit has a brief above it. Neither command is a gate; both exit with 0.

## Rules

- **Read-only in Jira.** This phase never changes the card. To document/update the story in Jira, use the `jira-story` agent - and only on explicit request (it is an externally visible action; see the blast radius in the execution contract). `jira-story` receives the same company id.
- **The card file does not replace the spec.** It records what the card and the code say; the testable requirements (EARS) are still written in `spec.md`.
- **Card × prompt conflict:** the prompt prevails, but the conflict is recorded in "Gaps and questions" and is confirmed with the user in the Specify.
- **Card from another company:** if the card clearly does not belong to the Jira of the chosen company (404 in the right company, or the URL points to another host), do not try another company's credentials on your own - go back to the first step and ask the user. <!-- stop:card-other-company -->
