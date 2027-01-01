# Confluence publishing (MCP of the tool, or REST API with e-mail + token per company)

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/confluence-api.md">Português</a></p>

Reference of the Confluence publication of the `jarvis-docs` skill (`scripts/publish_docs.py`). The pages go through the Atlassian MCP of the tool when the session has one on the company's site, and through the REST API otherwise ([atlassian-access.md](atlassian-access.md) is the check); both write the same pages and the same record. The publication is only a repository for the documentation: the canonical documents stay in the documentation directory (`docs.dir`) and are converted and uploaded here; nothing in them depends on Confluence.

**Contents**

<!-- toc -->

- [Credentials](#credentials)
- [Base path (`--parent`)](#base-path---parent)
- [Pages](#pages)
- [Commands](#commands)
- [API calls used (v2 on Cloud, v1 on Server / Data Center)](#api-calls-used-v2-on-cloud-v1-on-server--data-center)
- [Conversion (Markdown → storage format)](#conversion-markdown--storage-format)

<!-- /toc -->

## Credentials

Confluence Cloud and Jira Cloud share the Atlassian site and the account, so the publication uses the **`jira` block of the company chosen in the first step** (`base_url`, `email` and the API token - file or environment variable `JIRA_API_TOKEN_<ID>`). On **Confluence Server / Data Center** the token is a personal access token (Bearer; the `email` may stay empty), and a Confluence on another host or context path than Jira goes in `confluence_base_url` of the same block ([jira-api.md](jira-api.md#a-company-on-jira-or-confluence-data-center)). Never another company's credentials; the token is never asked in the chat nor written to a document. Configure or test with `python setups/setup.py --company <id>`; check with `python scripts/jarvis_company.py resolve <id>`.

These credentials are the **fallback**. When the tool of the session offers an Atlassian MCP that is signed in and reaches the company's site, the skill publishes through it, with the user's own Atlassian account, and no token is needed: `publish_docs.py confluence-plan` says what to publish, the MCP's tools create and update the pages, `publish_docs.py confluence-record` writes the page ids to `publish.json`. The diagrams go through the MCP's upload tool or, when it has none, through `publish_docs.py attach` (REST API). With neither an MCP on the company's site nor a token, the skill offers Local.

## Base path (`--parent`)

| Form | Example | The topic page goes under |
| ---- | ------- | ------------------------- |
| Page URL | `https://acme.atlassian.net/wiki/spaces/ENG/pages/123456/Architecture` | page 123456 |
| Space URL | `https://acme.atlassian.net/wiki/spaces/ENG/overview` | the space home page (the key in the URL may be an alias: the API resolves it) |
| Server / Data Center page URL | `https://wiki.acme.com/confluence/display/ENG/Architecture`, `.../pages/viewpage.action?pageId=123456`, `.../spaces/ENG/pages/123456/Architecture` | that page (any context path) |
| Server / Data Center space URL | `https://wiki.acme.com/confluence/display/ENG`, `.../spaces/viewspace.action?key=ENG` | the space home page |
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

## API calls used (v2 on Cloud, v1 on Server / Data Center)

The version comes from `scripts/atlassian_compat.py` ([jira-api.md](jira-api.md#cloud-and-data-center)): **Confluence Cloud** uses the v2 (`<site>/wiki/api/v2`) - its v1 content endpoints were removed (HTTP 410) - and the v1 only to upload attachments; a Cloud site that still has no v2 falls back to the v1 (a v2 route that answers 404 or 410 makes the client detect again and retry once). **Confluence Server / Data Center** has only the v1, under the site's own context path (none, `/confluence`, ...), never a fixed `/wiki`. The answers of the v2 are turned into the v1 shape, so `publish_confluence` is the same on both.

| Purpose | Cloud (v2) | Server / Data Center (v1, `<base>` with the context path) |
| ------- | ---------- | --------------------------------------------------------- |
| Page by id | `GET /wiki/api/v2/pages/{id}` | `GET <base>/rest/api/content/{id}?expand=version,space,ancestors` |
| Page by title | `GET /wiki/api/v2/pages?space-id={id}&title={title}&status=current` | `GET <base>/rest/api/content?spaceKey={KEY}&title={title}&type=page` |
| Children | `GET /wiki/api/v2/pages/{id}/children?limit=250` | `GET <base>/rest/api/content/{id}/child/page?limit=250` |
| Space (id, key, home page) | `GET /wiki/api/v2/spaces?keys={KEY}` - the key in a URL may be an alias (`ENG` → `ENGINEERING`): the API resolves it | `GET <base>/rest/api/space/{KEY}?expand=homepage` |
| Create page | `POST /wiki/api/v2/pages` (`spaceId`, `parentId`, `body.representation: storage`) | `POST <base>/rest/api/content` (`type: page`, `space.key`, `ancestors[{id}]`, `body.storage`) |
| Update page | `PUT /wiki/api/v2/pages/{id}` (`version.number` + 1) | `PUT <base>/rest/api/content/{id}` (`version.number` + 1) |
| Existing attachment | `GET /wiki/api/v2/pages/{id}/attachments?filename={name}` | - |
| Attachment: create | `POST /wiki/rest/api/content/{id}/child/attachment` | `PUT <base>/rest/api/content/{id}/child/attachment` (creates or versions; `POST` when the site refuses the `PUT`) |
| Attachment: new version | `POST /wiki/rest/api/content/{id}/child/attachment/{attachmentId}/data` (the `PUT` was removed) | the same `PUT` |
| Detection | `GET /wiki/api/v2/spaces?limit=1` | `GET <base>/rest/api/space?limit=1`, trying the context paths none, `/confluence` and `/wiki` when `confluence_base_url` is not set |

Attachments go as multipart `file` with the header `X-Atlassian-Token: nocheck`. Authentication: HTTP Basic with `email:token` on Cloud; a personal access token (`Authorization: Bearer`) on Server / Data Center (`auth: basic` for user + password). Errors: `401` → the credentials of the company were rejected; `403` → no permission on the space or page; `404` on the base path → page or space not found (check the path or use `--create-path`).

## Conversion (Markdown → storage format)

Headings, paragraphs, bold/italic/strikethrough, inline code, links, lists (nested, ordered), block quotes, horizontal rules, tables (header row) and fenced code (the `code` macro, with the language). Local images (`![..](assets/x.png)`) become `<ac:image><ri:attachment/></ac:image>` and the file is uploaded as an attachment of the page; links to local files (`assets/openapi.yaml`) become attachment links; links to another package's file become plain text (the pages have other titles). HTML comments and the front matter are removed.
