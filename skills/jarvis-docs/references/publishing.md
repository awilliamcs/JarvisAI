# jarvis-docs - publication

The publication is a **repository** for the documentation, not part of it: the canonical documents stay in the documentation directory (`docs.dir`), the same files are copied (Local, repository copy) or converted (Confluence), and nothing in a document depends on where it is published. Only **approved** documents are published (`--allow-draft` only when the user asks for drafts explicitly).

## The destination question (always)

At the Publication stage, **always** ask - in confirmed and in automatic mode:

1. **Where:** `Local` (the documentation directory of the configuration file) · `Confluence` · `Both`. Recommendation: the destination used in the previous publication of this mode (`publish.json` in the mode folder), else Local.
2. **Confluence → the base path** under which the topic page (`<Project> - As-Is Documentation`) and its subpages are created. Accept any of:
   - the URL of a page: `https://<site>.atlassian.net/wiki/spaces/<KEY>/pages/<id>/<title>` - the topic goes under that page;
   - the URL of a space or just its key (`ENG`) - the topic goes under the space home page;
   - a path of titles: `ENG/Architecture/Legacy` - each title is looked up under the previous one; the missing ones are created only with `--create-path`, after asking.
   Suggest the base path of the previous publication when there is one. Optionally ask for a different title of the topic page (`--title`).

Record the answers (`decisions_log.py add docs-<m> --stage publication --kind flow ...`).

## Before

`validate_docs.py <m> --approved` = 0. Drafts are listed and left out (or the user approves them first).

## Local

`python3 <jarvis-root>/scripts/publish_docs.py local <m> --company <id> --root <repository>`

Writes `<mode folder>/published/`: the latest approved version of each package without the `_vN` suffix, the `assets/`, the services under `services/<service>/`, and an `index.md` (package, document, version, status, date). The folder is regenerated on each publication. Report the folder path.

## Confluence

Two channels publish the same pages and share the same record (`publish.json`): **the Atlassian MCP of the tool is the default, the REST API is the fallback.** Choose with the check of [atlassian-access.md](../../../documents/atlassian-access.md), once, when the user picks Confluence:

1. the session has a tool that creates and updates Confluence pages;
2. it answers signed in (list the sites it reaches);
3. one of those sites is the company's (`python3 <jarvis-root>/scripts/jarvis_company.py site <id>` prints the host). With no company configured: the site of the base path the user gave.

All three: **MCP**. Any "no": **API**, and say why in one line (`no Atlassian MCP in the session`, `MCP not signed in`, `MCP on another site: <host>`). The MCP is configured in the tool, never in Jarvis: do not ask the user to configure anything in the middle of the publication - use the API when the company has credentials, else offer Local.

Whatever the channel:

- Pages: the topic page (index table) → one subpage per package `<Project> - <As-Is|To-Be> - <package title>` → for To-Be services, one page per service with its specification and runbook as children. PNG diagrams and attached contracts are attachments of the page that shows them.
- **Idempotent:** `publish.json` remembers the page of each package per site and space, with the channel of the last publication (`via`). A republication updates the same pages (a new Confluence version) and skips the unchanged ones, even when the channel changes from one publication to the next.
- **The company's site only.** Never a page on another site, never another company's credentials, never a token in the chat or in a document.

### Through the MCP (default)

1. **Resolve the base path with the MCP** to the space key and the id of the page the topic goes under (a page URL already carries both; a space → its home page; a path of titles → look each title up under the previous one, and create the missing ones only after asking). Show what will be created when the base path is new.
2. **Plan:** `python3 <jarvis-root>/scripts/publish_docs.py confluence-plan <m> --space <KEY> --parent-id <page id> --parent "<base path as given>" [--title "<topic>"] --company <id> --root <repository>` (`--site <URL>` when no company is configured). It sends nothing: it prints one line per page (`create` / `update` / `unchanged`) and writes `plan.json`, with, for each page, the key, the title, the parent (`base` or the key of another page), the page id already published, the body (`markdown_file` and `storage_file`) and the attachments.
3. **Publish in the order of the plan** (parents first), skipping the `unchanged` pages: `create` under the parent's page id (the base page, or the id the MCP returned for the parent), `update` the `page_id`. Give the body in the Confluence storage format (`storage_file`) when the tool accepts it - it is the only form that shows the diagrams as attachments; otherwise the Markdown (`markdown_file`). Keep the titles exactly as in the plan.
4. **Attachments:** with an upload tool in the MCP, attach each file of `attachments` to its page. Without one: `python3 <jarvis-root>/scripts/publish_docs.py attach --page-id <id> --company <id> <file>...` (REST API, company credentials) when the company has a token; else tell the user which files to attach by hand to which page.
5. **Record:** write `{"<key>": {"id": "<page id>", "url": "<page URL>"}}` for every page created or updated to a file and run `python3 <jarvis-root>/scripts/publish_docs.py confluence-record <m> --results <file> --company <id> --root <repository>`. It refuses (and writes nothing) when a page of the plan has no id: publish what is missing and record again.

**The MCP fails in the middle** (a tool errors twice, the operation does not exist, 401/403): do not record a partial result (`confluence-record` refuses it). Finish through the API with the command below, when the company has a token: it finds the pages the MCP already created by their title in the space and updates them. Without a token, tell the user which pages were published and which were not.

### Through the REST API (fallback)

`python3 <jarvis-root>/scripts/publish_docs.py confluence <m> --parent "<base path>" [--title "<topic>"] [--create-path] --company <id> --root <repository>`

- Run first with `--dry-run` when the base path is new or `--create-path` is involved, show what would be created/updated, and proceed with the user's confirmation (it is the same Publication question when the path was already given).
- **Credentials:** the Atlassian e-mail and token of the **company of the first step** (`jira` block of that company in the configuration file - Jira and Confluence share the Atlassian site). On Server / Data Center, its personal access token (and `confluence_base_url` when Confluence has another host or context path).
- **API version:** detected per company - Confluence Cloud through the v2 (the v1 content endpoints answer 410 there), Server / Data Center through the v1 under its context path; base paths of both are accepted (`/wiki/spaces/...`, `/display/KEY/Title`, `viewpage.action?pageId=`). Reference: [confluence-api.md](../../../documents/confluence-api.md#api-calls-used-v2-on-cloud-v1-on-server--data-center).
- Errors: `401` → the company's token/e-mail was rejected (`python setups/setup.py --company <id>`); `403` → the account has no permission on the space/page; page or space not found → check the base path.

**Neither channel** (no MCP on the company's site and no token): offer Local.

## Repository copy (optional, configuration)

With `docs.repo_copy.enabled: true` in the configuration file, every publication (Local or Confluence) also copies the latest approved documents to `<repository>/<docs.repo_copy.path>/<mode>/` (default `docs/<mode>/`), without the `_vN` suffix. The copy is **never committed** by the flow - say so to the user, who commits it with their own change. One-off copy: `jarvis_docs.py copy-to-repo --mode <m> [--force]`.

## Jira (optional, after Confluence)

The documentation is not published to Jira. When a To-Be run produced service specifications with implementation tasks (`IT-NNN` in S1), offer - as an extra option of the closing question - to create the Jira issues for them through the `jira-story` agent (same channel rule: the MCP of the tool on the company's site, else the company's credentials; one issue per `IT`, with the acceptance criteria and a link to the Confluence page of the service when it was published). Never create issues without that explicit answer.
