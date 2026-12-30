# Jira access (REST API with email + token, per company)

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/jira-api.md">Português</a></p>

A reference shared by the `jira-history` (read-only) and `jira-story` (read and write) agents. It describes the **fallback** channel: how to connect to Jira Cloud through the REST API, with the credentials **of the company** chosen in the first step of the flow. The default channel is the Atlassian MCP of the tool, when the session has one on the company's site - the check that decides between the two is in [atlassian-access.md](atlassian-access.md).

**Contents**

<!-- toc -->

- [Why "per company"](#why-per-company)
- [Configuration (once per machine)](#configuration-once-per-machine)
- [Access order for the agents](#access-order-for-the-agents)
- [The `jira.ps1` client](#the-jiraps1-client)
- [Without PowerShell: `curl`](#without-powershell-curl)
- [Writing rules](#writing-rules)

<!-- /toc -->

## Why "per company"

Jarvis IA is used in projects of different companies, and each one has its own Jira (URL, account and token). That is why the credentials live in the `companies[]` block of the configuration file, one entry per company, and every access states which company to use. The `jarvis-dev` skill asks which company in the first step of each session (`scripts/jarvis_company.py list`) and passes the id to the agents.

## Configuration (once per machine)

The recommended path is the unified setup, `python setups/setup.py`: it completes and tests the Jira of each company listed in the usage file (`<install.project_dir>/jarvis.config.json` (e.g. `C:\Users\you\source\IA\jarvis.config.json`); see [setup.md](setup.md)) (or of a single one, with `--company <id>`), and writes the `JARVIS_CONFIG` variable pointing to the file used.

| Command | What it does |
| --- | --- |
| `python setups/setup.py` | Completes all the companies of the file |
| `python setups/setup.py --company acme --jira-base-url acme --jira-email you@acme.com` | One company (created if it does not exist); token typed without echo |
| `python setups/setup.py --company acme --company-name "Grupo Acme" --company-group Acme` | Name and subdirectory of the artifacts |
| `python setups/setup.py --show` | Companies and source of each token (masked) |
| `python setups/setup.py --enable jira --company globex` | re-enables the Jira of one company (without --company: all) |
| `python setups/setup.py --remove jira [--company <id>]` | Deletes tokens and credentials (of all, or of one) |

Format of each company in the file:

```json
{
  "id": "acme",
  "name": "Grupo Acme",
  "group": "Acme",
  "jira": {
    "base_url": "https://acme.atlassian.net",
    "email": "you@acme.com",
    "token": "",
    "store_token": true
  }
}
```

- `id`: a short identifier, in lowercase (it is the `--company <id>` of the scripts and the `-Company <id>` of `jira.ps1`).
- `group` (optional): subdirectory of the company's artifacts in the default directory (`artifacts.dir`) (`<base>/Acme/<Project>`).
- `store_token: true` keeps the token in the file (plain text); `false` keeps it only in the `JIRA_API_TOKEN_<ID>` environment variable (`<ID>` = the id in uppercase, with anything that is not a letter or a digit replaced by `_`; e.g. `JIRA_API_TOKEN_ACME`).
- The token is created at <https://id.atlassian.com/manage-profile/security/api-tokens>. The setup tests the credentials against `/rest/api/3/myself` before saving.
- **Restart the terminal and the editor** (VS Code / Claude Code) after the setup. Processes that are already open do not see new variables.

Where the scripts look for the file, in this order: `--config`/`-Config`, the `JARVIS_CONFIG` variable (the usage file), `~/.jarvis/config.json`.

## Access order for the agents

1. **Atlassian MCP of the tool**, when it passes the check of [atlassian-access.md](atlassian-access.md): present in the session, signed in and connected to the company's site (`jarvis_company.py site <id>`). It is the default whenever it is available.
2. **REST API with the company's credentials**, when the check fails or the MCP fails in the middle of the run: through the client `jira.ps1 -Company <id>` (preferred) or through `curl`.
3. **Content pasted by the user**, when neither of the two works.

**Check the company and the credentials, without exposing the token:**

| Command | What it does |
| --- | --- |
| `python3 <jarvis-root>/scripts/jarvis_company.py list` | Companies, source of the token, suggestion |
| `python3 <jarvis-root>/scripts/jarvis_company.py resolve acme` | Confirms a company (id, name or number) |
| `python3 <jarvis-root>/scripts/jarvis_company.py site acme` | Host of the company's Atlassian site, to compare with the site of the MCP |
| `pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" config -Company acme` | What the client would use (token masked) |

`<skill-dir>` is the directory of the `jarvis-dev` skill. A company without a token → the user has not yet run the setup for it or has not restarted the editor: say so and point to `python setups/setup.py --company <id>`. **Never print, log or write the value of the token** (neither in the Jarvis artifacts in `$JARVIS_ARTIFACTS_DIR`, nor in commands shown to the user), and never use the credentials of another company.

## The `jira.ps1` client

Location: `<jarvis-root>/setups/jira/jira.ps1`, where `<jarvis-root>` is the folder that contains `agents/`, `documents/` and `setups/`:

- in the Jarvis IA repository: the root of the repository;
- installed in the project: `<project>/.claude/` or `<project>/.github/`;
- installed for the user: `~/.claude/` or `~/.copilot/`.

Every command accepts `-Company <id>` (or the `JARVIS_COMPANY` variable). Without it, the client uses the only configured company; with several, it exits with code 2 asking for `-Company`. The output is JSON in UTF-8. Descriptions and comments (Atlassian Document Format) become text on read, and the text sent is converted to ADF on write (`#` headings, `-`/`1.` lists, code blocks). Use `pwsh` when it exists; otherwise, `powershell -ExecutionPolicy Bypass`.

| Command | Use | Type |
| ------- | --- | ---- |
| `config` | Company, URL, email and source of the token that would be used (token masked); does not access the network | read |
| `myself` | Tests the connection and shows the authenticated user and the company | read |
| `get <KEY>` | Normalized card: summary, type, status, priority, assignee, parent, labels, description, acceptance criteria, subtasks, links, attachments, comments and filled-in custom fields. Accepts the card's URL in place of the key. `-Raw` returns the raw JSON of the API | read |
| `comments <KEY>` | All the comments (paginated) | read |
| `search -Jql "<jql>" [-Max 50]` | Searches issues | read |
| `transitions <KEY>` | Available status transitions | read |
| `comment <KEY> -Body "<text>"` or `-BodyFile <file>` | Adds a comment | **write** |
| `transition <KEY> -To "<transition, status or id>"` | Changes the status | **write** |
| `create -Project <P> -Type Story -Summary "<title>" [-Description/-DescriptionFile] [-Labels a,b] [-Parent <KEY>]` | Creates an issue | **write** |
| `update <KEY> [-Summary] [-Description/-DescriptionFile] [-Labels a,b] [-Parent] [-FieldsJson '{...}']` | Updates fields | **write** |

```bash
pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" get NN-1234 -Company acme
pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" comment NN-1234 -BodyFile /tmp/comentario.md -Company acme
```

Exit codes: `0` ok, `1` API error (the message carries the HTTP status and the reason: 401 credential, 403 permission, 404 nonexistent card or no access), `2` usage error, company not provided/not found or incomplete Jira for the company.

**Long texts** (description, comment): write them to a temporary file and pass `-BodyFile` / `-DescriptionFile`, instead of building the string on the command line.

**Attachments and one comment kept up to date:** `jira.ps1` does not send files. `python3 <jarvis-root>/scripts/jira_client.py --company <id> attach <KEY> --file <path> [--name <file name>]` attaches a file (a name the card already has is not sent again) and `... comment <KEY> --file <path> --marker <token>` rewrites the comment that carries the token instead of adding another one. Same credentials, same rule: only the ones of the company given. The acceptance tests of `jarvis-dev` and `jarvis-sdlc` publish through them (`scripts/publish_acceptance.py`).

**The board, the people and the history of a card:** `jira_client.py --company <id> board <board URL or number>` prints the columns of a board with the statuses mapped to each; with `--column "<name>"` (and `--assignee <e-mail | account id | me>`) it lists the cards in that column. `... user <e-mail | account id | me>` prints the Atlassian account id of a person, and `... changelog <KEY>` the history of a card (who changed what, and when). They are what the intake of `jarvis-sdlc` uses to pick the cards of a company and to check who approved ([sdlc.md](sdlc.md#where-a-card-starts-and-where-people-answer)); `--json` on `board` and `changelog`.

## Without PowerShell: `curl`

Load the company's variables into the shell session (the command prints the token: use it only inside the `eval`, never display the output) and call the API:

```bash
eval "$(python3 <jarvis-root>/scripts/jarvis_company.py env acme)"        # JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN of the company

curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -H "Accept: application/json" \
  "$JIRA_BASE_URL/rest/api/3/issue/NN-1234?expand=names&fields=*all"

curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -H "Content-Type: application/json" -X POST \
  "$JIRA_BASE_URL/rest/api/3/issue/NN-1234/comment" \
  -d '{"body":{"type":"doc","version":1,"content":[{"type":"paragraph","content":[{"type":"text","text":"Comment"}]}]}}'
```

In PowerShell without the client: `python3 <jarvis-root>/scripts/jarvis_company.py env acme --shell ps | Invoke-Expression`.

| Operation | Endpoint (API v3) |
| --------- | ----------------- |
| Authenticated user | `GET /rest/api/3/myself` |
| Card | `GET /rest/api/3/issue/{key}?expand=names&fields=*all` |
| Comments | `GET /rest/api/3/issue/{key}/comment` · `POST` with `{"body": <ADF>}` |
| Search | `POST /rest/api/3/search/jql` with `{"jql": "...", "maxResults": 50, "fields": [...]}` |
| Transitions | `GET` / `POST /rest/api/3/issue/{key}/transitions` with `{"transition": {"id": "21"}}` |
| Create / update | `POST /rest/api/3/issue` · `PUT /rest/api/3/issue/{key}` with `{"fields": {...}}` |

In API v3, description and comments use Atlassian Document Format (JSON), not plain text. The acceptance criteria usually live in a custom field (`customfield_NNNNN`). With `expand=names`, the response carries the readable name of each field.

## Writing rules

- Writing to Jira (commenting, creating, updating, changing status) is an action visible to the team. Only do it on an explicit request from the user for that action and show the content before sending.
- `jira-history` never writes to Jira.
- Always write to the Jira of the chosen company; a card that does not exist in it (404) is not a reason to try another company - ask the user.
