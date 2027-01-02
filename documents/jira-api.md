# Jira access (REST API per company: Cloud and Data Center)

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/jira-api.md">Português</a></p>

A reference shared by the `jira-history` (read-only) and `jira-story` (read and write) agents. It describes the **fallback** channel: how to connect to Jira - Cloud or Server / Data Center - through the REST API, with the credentials **of the company** chosen in the first step of the flow. The default channel is the Atlassian MCP of the tool, when the session has one on the company's site - the check that decides between the two is in [atlassian-access.md](atlassian-access.md).

**Contents**

<!-- toc -->

- [Why "per company"](#why-per-company)
- [Cloud and Data Center](#cloud-and-data-center)
- [Configuration (once per machine)](#configuration-once-per-machine)
- [Access order for the agents](#access-order-for-the-agents)
- [The `jira.ps1` client](#the-jiraps1-client)
- [Without PowerShell: `curl`](#without-powershell-curl)
- [Writing rules](#writing-rules)

<!-- /toc -->

## Why "per company"

Jarvis IA is used in projects of different companies, and each one has its own Jira (URL, account and token). That is why the credentials live in the `companies[]` block of the configuration file, one entry per company, and every access states which company to use. The `jarvis-dev` skill asks which company in the first step of each session (`scripts/jarvis_company.py list`) and passes the id to the agents.

## Cloud and Data Center

Each company may be on Jira Cloud or on Jira Server / Data Center, and the API differs. Jarvis detects which one applies per company (`scripts/atlassian_compat.py`) and the clients - `jira.ps1`, `jira_client.py`, `publish_docs.py` and the credential test of the setup - build their paths, texts and authentication from it. A configuration written before this layer keeps working unchanged.

| | Jira Cloud | Jira Server / Data Center (8.x, 9.x, 10.x) |
| --- | --- | --- |
| REST API | `/rest/api/3` (the `/rest/api/2` also exists) | `/rest/api/2` only, under the site's context path (`https://jira.acme.com/jira/rest/api/2`) |
| Description and comments | Atlassian Document Format (ADF, JSON) | A string in wiki markup (`h1.`, `*`, `{code}`) |
| Search | `POST /rest/api/3/search/jql`, paginated by `nextPageToken`; a site that answers 404 falls back to `/rest/api/3/search` with `startAt` | `POST /rest/api/2/search` with `startAt` |
| Epic of a card | The `parent` field; when Jira refuses it (older company-managed projects), the "Epic Link" custom field, found in `/rest/api/*/field` | The "Epic Link" custom field |
| Authentication | Basic: e-mail + API token | Bearer: personal access token (PAT); Basic with user + password as the alternative |
| People | `accountId` | the user name (`name`) |
| Agile, attachments, `myself`, transitions | `/rest/agile/1.0`; `/rest/api/3/issue/{key}/attachments` (`X-Atlassian-Token: no-check`) | The same routes on `/rest/api/2` |

**How the deployment is decided**, first that answers:

1. the override of the company, in its `jira` block (below);
2. the host: `*.atlassian.net` (and `*.jira.com`) is Cloud, with no network call;
3. the cache, `~/.jarvis/cache/atlassian.json` (the `JARVIS_ATLASSIAN_CACHE` variable points elsewhere), valid for 24 hours. It holds only what was detected (deployment, version, the search route, the kind of authentication): never a token, a password, an e-mail or a user name;
4. `GET /rest/api/2/serverInfo`, which answers on Cloud and on Data Center with `deploymentType` and `versionNumbers` (anonymous first, with the credentials when the site asks).

A route that answers **410**, or **404** with something that is not a "not found" of the API (an HTML page, `null for uri`), makes the client detect the site again and retry the operation once. A 404 of a resource ("Issue does not exist") stays an error. On a self-hosted site, a Bearer token refused with 401, when the company has a user in `email`, is retried once with Basic (user + password).

**See what is in use:** `python3 <jarvis-root>/scripts/jira_client.py --company <id> caps` (or `jira.ps1 caps -Company <id>`; `--refresh` / `-Refresh` detects again), and `python3 <jarvis-root>/scripts/atlassian_compat.py caps --company <id>` for Jira and Confluence together.

### A company on Jira (or Confluence) Data Center

Every field is optional; `null` or `"auto"` is the automatic detection.

```json
"jira": {
  "base_url": "https://jira.acme.com/jira",
  "email": "",
  "token": "",
  "store_token": false,
  "deployment": "server",
  "jira_api": "2",
  "confluence_api": "v1",
  "confluence_base_url": "https://wiki.acme.com/confluence",
  "auth": "bearer"
}
```

| Field | Values | What it does |
| --- | --- | --- |
| `deployment` | `auto` · `cloud` · `server` | Skips the detection (`server` = Server or Data Center) |
| `jira_api` | `auto` · `3` · `2` | The REST version of Jira |
| `confluence_api` | `auto` · `v2` · `v1` | The API of Confluence ([confluence-api.md](confluence-api.md)) |
| `confluence_base_url` | URL | Confluence on another host or context path; without it, `<base_url>/wiki` on Cloud, and the context paths none, `/confluence` and `/wiki` of the Jira host are tried on a self-hosted site |
| `auth` | `auto` · `basic` · `bearer` | `bearer` = personal access token (the `email` may stay empty); `basic` = e-mail or user + API token or password |

- `base_url` keeps the context path of a self-hosted site (`https://jira.acme.com/jira`); the setup no longer cuts it to the host.
- The personal access token is created in the profile of the Data Center user (**Profile > Personal Access Tokens**). It goes in `token` or in the `JIRA_API_TOKEN_<ID>` variable, as on Cloud.
- `python setups/setup.py --company acme --jira-base-url https://jira.acme.com/jira` detects the site, asks for the personal access token (no e-mail when the site is not Cloud) and tests it on `myself` of the detected version.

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
- The token is created at <https://id.atlassian.com/manage-profile/security/api-tokens> (Cloud; on Data Center, a personal access token - see [Cloud and Data Center](#cloud-and-data-center)). The setup detects the deployment and tests the credentials against `myself` of the detected version (`/rest/api/3/myself` on Cloud, `/rest/api/2/myself` on Data Center) before saving.
- Optional fields of the `jira` block - `deployment`, `jira_api`, `confluence_api`, `confluence_base_url`, `auth` - override the detection; a company without them works as before.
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

Every command accepts `-Company <id>` (or the `JARVIS_COMPANY` variable). Without it, the client uses the only configured company; with several, it exits with code 2 asking for `-Company`. The output is JSON in UTF-8. Descriptions and comments (Atlassian Document Format on Cloud, wiki markup on Data Center) become text on read, and the text sent is converted on write - to ADF on REST v3, to wiki markup on REST v2 (`#` headings, `-`/`1.` lists, code blocks). Use `pwsh` when it exists; otherwise, `powershell -ExecutionPolicy Bypass`.

| Command | Use | Type |
| ------- | --- | ---- |
| `config` | Company, URL, email and source of the token that would be used (token masked); does not access the network | read |
| `caps [-Refresh]` | Deployment, REST version, search route and authentication in use ([Cloud and Data Center](#cloud-and-data-center)) | read |
| `myself` | Tests the connection and shows the authenticated user and the company | read |
| `get <KEY>` | Normalized card: summary, type, status, priority, assignee, parent, labels, description, acceptance criteria, subtasks, links, attachments, comments and filled-in custom fields. Accepts the card's URL in place of the key. `-Raw` returns the raw JSON of the API | read |
| `comments <KEY>` | All the comments (paginated) | read |
| `search -Jql "<jql>" [-Max 50]` | Searches issues | read |
| `transitions <KEY>` | Available status transitions | read |
| `comment <KEY> -Body "<text>"` or `-BodyFile <file>` | Adds a comment | **write** |
| `transition <KEY> -To "<transition, status or id>"` | Changes the status | **write** |
| `create -Project <P> -Type Story -Summary "<title>" [-Description/-DescriptionFile] [-Labels a,b] [-Parent <KEY>] [-Epic <KEY>]` | Creates an issue (`-Epic`: `parent` on Cloud, "Epic Link" on Data Center) | **write** |
| `update <KEY> [-Summary] [-Description/-DescriptionFile] [-Labels a,b] [-Parent] [-Epic] [-FieldsJson '{...}']` | Updates fields | **write** |

```bash
pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" get NN-1234 -Company acme
pwsh -NoProfile -File "<jarvis-root>/setups/jira/jira.ps1" comment NN-1234 -BodyFile /tmp/comentario.md -Company acme
```

Exit codes: `0` ok, `1` API error (the message carries the HTTP status and the reason: 401 credential, 403 permission, 404 nonexistent card or no access), `2` usage error, company not provided/not found or incomplete Jira for the company.

**Long texts** (description, comment): write them to a temporary file and pass `-BodyFile` / `-DescriptionFile`, instead of building the string on the command line.

**Attachments and one comment kept up to date:** `jira.ps1` does not send files. `python3 <jarvis-root>/scripts/jira_client.py --company <id> attach <KEY> --file <path> [--name <file name>]` attaches a file (a name the card already has is not sent again) and `... comment <KEY> --file <path> --marker <token>` rewrites the comment that carries the token instead of adding another one. Same credentials, same rule: only the ones of the company given. The acceptance tests of `jarvis-dev` and `jarvis-sdlc` publish through them (`scripts/publish_acceptance.py`).

**The board, the people and the history of a card:** `jira_client.py --company <id> board <board URL or number>` prints the columns of a board with the statuses mapped to each; with `--column "<name>"` (and `--assignee <e-mail | account id | me>`) it lists the cards in that column. `... user <e-mail | account id | me>` prints the Atlassian account id of a person, and `... changelog <KEY>` the history of a card (who changed what, and when). They are what the intake of `jarvis-sdlc` uses to pick the cards of a company and to check who approved ([sdlc.md](sdlc.md#where-a-card-starts-and-where-people-answer)); `--json` on `board` and `changelog`.

**Creating and changing cards, searching and linking** (a backlog of epics, tasks, labels and "Blocks" links), in the REST version of the company:

| Command | What it does |
| --- | --- |
| `jira_client.py --company <id> create --project NN --type Task --summary "..." [--description-file <md>] [--labels a,b] [--epic NN-10] [--parent NN-3] [--fields-json '{...}']` | Creates a card (`result=CREATED key=...`); the description is Markdown, sent as ADF (v3) or wiki markup (v2) |
| `... update <KEY> [--summary] [--description-file] [--labels a,b] [--add-label x] [--remove-label y] [--epic NN-10] [--fields-json]` | Changes a card; `--labels` replaces, `--add-label` / `--remove-label` keep the others |
| `... search --jql "project = NN" [--max 50] [--fields a,b] [--count] [--json]` | Searches (`/search/jql` on Cloud, `/search` on Data Center, with the fallback); `--count` prints only the number |
| `... link NN-1 NN-2 [--type Blocks]` | "NN-1 blocks NN-2" as Jira shows it on NN-1. The link is read back after it is created: one that came out reversed is removed and created the other way (`result=CORRECTED`); an existing one is not created again (`result=ALREADY`) |
| `... caps [--refresh] [--json]` | Deployment, REST version, search route and authentication in use |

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

On Server / Data Center the calls go to `/rest/api/2`, under the context path of the site, with the personal access token as a Bearer token: `curl -sS -H "Authorization: Bearer $JIRA_API_TOKEN" "$JIRA_BASE_URL/rest/api/2/issue/NN-1234"`, and the texts are strings in wiki markup.

In PowerShell without the client: `python3 <jarvis-root>/scripts/jarvis_company.py env acme --shell ps | Invoke-Expression`.

| Operation | Cloud (API v3) | Server / Data Center (API v2) |
| --------- | -------------- | ----------------------------- |
| Deployment and version | `GET /rest/api/2/serverInfo` | `GET /rest/api/2/serverInfo` |
| Authenticated user | `GET /rest/api/3/myself` | `GET /rest/api/2/myself` |
| Card | `GET /rest/api/3/issue/{key}?expand=names&fields=*all` | `GET /rest/api/2/issue/{key}?expand=names&fields=*all` |
| Comments | `GET /rest/api/3/issue/{key}/comment` · `POST` with `{"body": <ADF>}` | `.../rest/api/2/...` · `POST` with `{"body": "<wiki markup>"}` |
| Search | `POST /rest/api/3/search/jql` with `{"jql": "...", "maxResults": 50, "fields": [...]}` (404 → `/rest/api/3/search`) | `POST /rest/api/2/search` with `{"jql": "...", "startAt": 0, ...}` |
| Transitions | `GET` / `POST /rest/api/3/issue/{key}/transitions` with `{"transition": {"id": "21"}}` | the same on `/rest/api/2` |
| Create / update | `POST /rest/api/3/issue` · `PUT /rest/api/3/issue/{key}` with `{"fields": {...}}` | the same on `/rest/api/2` |
| Link | `POST /rest/api/3/issueLink` with `{"type": {"name": "Blocks"}, "inwardIssue": {...}, "outwardIssue": {...}}` | the same on `/rest/api/2` |
| Fields (Epic Link) | `GET /rest/api/3/field` | `GET /rest/api/2/field` |

In API v3, description and comments use Atlassian Document Format (JSON), not plain text; in API v2 they are strings in wiki markup. The acceptance criteria usually live in a custom field (`customfield_NNNNN`). With `expand=names`, the response carries the readable name of each field.

## Writing rules

- Writing to Jira (commenting, creating, updating, changing status) is an action visible to the team. Only do it on an explicit request from the user for that action and show the content before sending.
- `jira-history` never writes to Jira.
- Always write to the Jira of the chosen company; a card that does not exist in it (404) is not a reason to try another company - ask the user.
