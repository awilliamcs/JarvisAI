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

`python3 <jarvis-root>/scripts/publish_docs.py confluence <m> --parent "<base path>" [--title "<topic>"] [--create-path] --company <id> --root <repository>`

- Run first with `--dry-run` when the base path is new or `--create-path` is involved, show what would be created/updated, and proceed with the user's confirmation (it is the same Publication question when the path was already given).
- Pages: the topic page (index table) → one subpage per package `<Project> - <As-Is|To-Be> - <package title>` → for To-Be services, one page per service with its specification and runbook as children. PNG diagrams and attached contracts are uploaded as attachments of the page that shows them.
- **Idempotent:** `publish.json` remembers the page of each package per site and space. A republication updates the same pages (a new Confluence version) and skips the unchanged ones; a page renamed or moved by hand is still found by id.
- **Credentials:** the Atlassian e-mail and token of the **company of the first step** (`jira` block of that company in the configuration file - Jira and Confluence share the Atlassian site). Never another company's credentials, never a token in the chat or in a document.
- Errors: `401` → the company's token/e-mail was rejected (`python setups/setup.py --company <id>`); `403` → the account has no permission on the space/page; page or space not found → check the base path.

**Without API credentials** (no token, no company): publish through the **Atlassian MCP** when it is available - convert each document with `publish_docs.py convert <file>` (Confluence storage format; the attachments it lists must be uploaded separately), create/update the pages under the base path with the MCP's Confluence tools, and tell the user that the diagrams must be attached by hand if the MCP cannot upload files. Otherwise, offer Local.

## Repository copy (optional, configuration)

With `docs.repo_copy.enabled: true` in the configuration file, every publication (Local or Confluence) also copies the latest approved documents to `<repository>/<docs.repo_copy.path>/<mode>/` (default `docs/<mode>/`), without the `_vN` suffix. The copy is **never committed** by the flow - say so to the user, who commits it with their own change. One-off copy: `jarvis_docs.py copy-to-repo --mode <m> [--force]`.

## Jira (optional, after Confluence)

The documentation is not published to Jira. When a To-Be run produced service specifications with implementation tasks (`IT-NNN` in S1), offer - as an extra option of the closing question - to create the Jira issues for them through the `jira-story` agent (company credentials; one issue per `IT`, with the acceptance criteria and a link to the Confluence page of the service when it was published). Never create issues without that explicit answer.
