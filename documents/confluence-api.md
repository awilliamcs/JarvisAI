# Confluence publishing (MCP of the tool, or REST API with e-mail + token per company)

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/confluence-api.md">Português</a></p>

Reference of the Confluence publication of the `jarvis-docs` skill (`scripts/publish_docs.py`). The pages go through the Atlassian MCP of the tool when the session has one on the company's site, and through the REST API otherwise ([atlassian-access.md](atlassian-access.md) is the check); both write the same pages and the same record. The publication is only a repository for the documentation: the canonical documents stay in the documentation directory (`docs.dir`) and are converted and uploaded here; nothing in them depends on Confluence.

**Contents**

<!-- toc -->

- [Credentials](#credentials)
- [Base path (`--parent`)](#base-path---parent)
- [Pages](#pages)
- [Commands](#commands)
- [API calls used (REST v1)](#api-calls-used-rest-v1)
- [Conversion (Markdown → storage format)](#conversion-markdown--storage-format)

<!-- /toc -->

## Credentials

Confluence Cloud and Jira Cloud share the Atlassian site and the account, so the publication uses the **`jira` block of the company chosen in the first step** (`base_url`, `email` and the API token - file or environment variable `JIRA_API_TOKEN_<ID>`). Never another company's credentials; the token is never asked in the chat nor written to a document. Configure or test with `python setups/setup.py --company <id>`; check with `python scripts/jarvis_company.py resolve <id>`.

These credentials are the **fallback**. When the tool of the session offers an Atlassian MCP that is signed in and reaches the company's site, the skill publishes through it, with the user's own Atlassian account, and no token is needed: `publish_docs.py confluence-plan` says what to publish, the MCP's tools create and update the pages, `publish_docs.py confluence-record` writes the page ids to `publish.json`. The diagrams go through the MCP's upload tool or, when it has none, through `publish_docs.py attach` (REST API). With neither an MCP on the company's site nor a token, the skill offers Local.

## Base path (`--parent`)

| Form | Example | The topic page goes under |
| ---- | ------- | ------------------------- |
| Page URL | `https://acme.atlassian.net/wiki/spaces/ENG/pages/123456/Architecture` | page 123456 |
| Space URL | `https://acme.atlassian.net/wiki/spaces/ENG/overview` | the space home page |
| Space key | `ENG` | the space home page |
| Path of titles | `ENG/Architecture/Legacy` | the page `Legacy`, child of `Architecture`, under the home page; missing titles are created only with `--create-path` |

## Pages

```
<base path>
└── <Project> - As-Is Documentation
    ├── <Project> - As-Is - Architecture
    ├── <Project> - As-Is - Business rules catalog
    └── ...
```

| Page | What it is |
| --- | --- |
| `<Project> - As-Is Documentation` | Topic: index table of the packages |
| `<Project> - As-Is - Architecture` | One subpage per package; PNG diagrams and attachments of the page |

To-Be: the same, plus one page per service (`<Project> - To-Be - <service>`) with its specification and runbook as children. The titles follow the configured language (`Documentação As-Is`, `Catálogo de regras de negócio` in Portuguese).

`publish.json` (in the mode folder) remembers, per site and space, the page id and the content hash of each package: a republication updates the same pages (a new Confluence version) and skips the unchanged ones; a page renamed or moved by hand is still found by its id.

## Commands

```bash
python scripts/publish_docs.py confluence as-is --parent "ENG/Architecture" --create-path --dry-run --company acme --root <repo>
python scripts/publish_docs.py confluence as-is --parent "https://acme.atlassian.net/wiki/spaces/ENG/pages/123456" --company acme --root <repo>
python scripts/publish_docs.py confluence to-be --parent ENG --title "Orders - Target architecture" --company acme --root <repo>
python scripts/publish_docs.py convert <document.md>      # storage format of one document (inspection)

# through the MCP of the tool: plan -> the MCP's tools -> record
python scripts/publish_docs.py confluence-plan as-is --space ENG --parent-id 123456 --parent "ENG/Architecture" --company acme --root .
python scripts/publish_docs.py confluence-record as-is --results results.json --company acme --root .
python scripts/publish_docs.py attach --page-id 123457 --company acme flows.png    # attachments, when the MCP cannot upload
```

Only approved documents are published (`jarvis_docs.py approve`); `--allow-draft` only when drafts are explicitly wanted.

## API calls used (REST v1)

| Purpose | Call |
| ------- | ---- |
| Page by id | `GET /wiki/rest/api/content/{id}?expand=version,space,ancestors` |
| Page by title | `GET /wiki/rest/api/content?spaceKey={KEY}&title={title}&type=page&expand=version,ancestors` |
| Children | `GET /wiki/rest/api/content/{id}/child/page?limit=250` |
| Space home page | `GET /wiki/rest/api/space/{KEY}?expand=homepage` |
| Create page | `POST /wiki/rest/api/content` (`type: page`, `space.key`, `ancestors[{id}]`, `body.storage`) |
| Update page | `PUT /wiki/rest/api/content/{id}` (`version.number` + 1) |
| Attachment (create or new version) | `PUT /wiki/rest/api/content/{id}/child/attachment` (multipart `file`, header `X-Atlassian-Token: nocheck`) |

Authentication: HTTP Basic with `email:token` (base64). Errors: `401` → the e-mail/token of the company was rejected; `403` → no permission on the space or page; `404` on the base path → page or space not found (check the path or use `--create-path`).

## Conversion (Markdown → storage format)

Headings, paragraphs, bold/italic/strikethrough, inline code, links, lists (nested, ordered), block quotes, horizontal rules, tables (header row) and fenced code (the `code` macro, with the language). Local images (`![..](assets/x.png)`) become `<ac:image><ri:attachment/></ac:image>` and the file is uploaded as an attachment of the page; links to local files (`assets/openapi.yaml`) become attachment links; links to another package's file become plain text (the pages have other titles). HTML comments and the front matter are removed.
