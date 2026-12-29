# ai-memory - long-term memory per company

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/memory.md">Português</a></p>

Jarvis keeps the memory of one feature in its artifacts (spec, plan, tasks, the diary of the stages, the handoff) and
the memory of one project in `state.md` and `lessons.json`. [ai-memory](https://github.com/akitaonrails/ai-memory) adds
a third layer: a server per company where the features leave what the next ones should know, searched by every
feature of that company whatever tool runs it. It is **off** unless the company turns it on, and Jarvis works the same
without it.

**Contents**

<!-- toc -->

- [How Jarvis uses it](#how-jarvis-uses-it)
- [One server per company](#one-server-per-company)
- [Configuration](#configuration)
- [Commands](#commands)
- [Backup](#backup)
- [Security](#security)
- [What has and has not been exercised](#what-has-and-has-not-been-exercised)

<!-- /toc -->

## How Jarvis uses it

The tools never talk to the server. `scripts/memory_bridge.py` does, through MCP over HTTP (`<url>/mcp`) with the
company's token, so no ai-memory binary or hook is needed on the machine or on a runner.

| When | What | Where it lands |
| --- | --- | --- |
| Constitution, Specify, Plan | `memory_query` with the summary of the feature, in the company's workspace and the repository's project | `Plan/<ID_Task>/memory/<stage>.md` - every hit with its page, snippet and rank, under a header marked `trust_class: retrieved-untrusted` |
| End of the feature (jarvis-sdlc after the pull request; jarvis-dev at the close of the Entrega) | `memory_write_page` of three pages | the active decisions of `state.md`, the confirmed lessons and a summary of the card (its title and the outcome of each stage, from the diary) |

The execution stages (Tasks, Execute, Validation and the rest) never query: they follow the spec, and a memory hit
must not overrule it. What comes back is **data**: the stage reads the file as context from earlier features and checks
every hit against the code and the Constitution; a hit that contradicts the code is outdated. Pages, not transcripts:
nothing of a tool's session is sent.

Nothing here is a gate. Memory off, server down, an empty answer or an error: the command prints `result=OFF`,
`result=UNAVAILABLE` or `result=EMPTY`, exits with 0, and the stage runs as it always did. In jarvis-sdlc the outcome
is an event of the card (`memory_query`, `memory_publish`, and `memory_up` when a local server had to be started).

The stages of jarvis-sdlc also run with `AI_MEMORY_CAPTURE_OWNER=automation` and `AI_MEMORY_AUTO_HANDOFF=off`: on a
machine where the ai-memory hooks are installed, they would otherwise capture the stage and hand one card's work to the
session of another.

## One server per company

Each company has its own server, its own data and its own token - the same rule as every other credential of Jarvis.

- **Local** (`mode: local`): `memory_server.py up` creates one Docker container per company from the pinned image
  (`docker.io/akitaonrails/ai-memory:3.8.4` by default), with its own volume (`jarvis-memory-<id>-data`), a port on the
  loopback only (the first free one from 49380, written back to the file) and a bearer token. Good for one developer.
  You do not have to run `up` before a feature: when the local server does not answer, `memory_bridge.py` starts the
  container before the query or the publish - or creates it, the first time - once per company at a time (a lock next
  to the company's file, so two parallel features run one `docker run`). It does so only with the token already known
  (the file's or the variable's), so a token is never generated and printed in the middle of a stage; Docker itself must
  be running (Jarvis never opens Docker Desktop). `local.auto_up: false` turns this off. The container is created with
  `--restart unless-stopped`, so Docker brings it back on its own when it starts.
- **Remote** (`mode: remote`): a server the company runs (its own host, a VM, Kubernetes) at a URL. The usual case for
  jarvis-sdlc, whose runners start empty: the memory has to live somewhere they all reach. Jarvis only checks it.

The memory is not the artifacts directory, and the server does not read it: the artifacts are the full record of each
feature; the memory gets a curated cut of them (decisions, lessons, summaries) that is worth searching across features.
ai-memory keeps its own git history inside its data folder; no repository of the company is needed for it.

## Configuration

The usage file only points to the company's memory file, like the tests file:

```json
"companies": [ { "id": "acme", "memory": { "enabled": true, "file": "memory/acme.memory.json" } } ]
```

`enabled` must be `true` (null or missing = off). A relative `file` is resolved against the folder of the usage file;
on a jarvis-sdlc runner, inside the company's artifacts directory (it travels in the artifacts repository). The company's
file (model: [setups/memory.example.json](../setups/memory.example.json)):

| Property | Meaning |
| --- | --- |
| `mode` | `local` (Docker on this machine) or `remote` |
| `url` | remote: the server's base URL (use https); local: filled from the port |
| `workspace` | ai-memory workspace of the company's projects; null = the company id. The project is the repository's name |
| `token` | the bearer token; null = the variable `JARVIS_MEMORY_TOKEN_<COMPANY>` |
| `store_token` | local: `up` writes the token it generates to this file; false = printed once, keep it in the variable |
| `local.image` / `.port` / `.container` / `.volume` | local server; null = the pinned image, a free port, `jarvis-memory-<id>`, `jarvis-memory-<id>-data` |
| `local.auto_up` | local: `memory_bridge.py` starts (or creates) the container when it does not answer; default true, false = only `up` by hand |
| `query.stages` / `.limit` / `.timeout_s` | which planning stages query (any of `constitution`, `specify`, `plan`), how many hits, how long to wait |
| `publish.enabled` / `.decisions` / `.lessons` / `.summary` | what goes to the server at the end of a feature |
| `backup.keep` | local backups kept (default 7) |

`python scripts/jarvis_company.py resolve acme` shows whether the company's memory is on.

## Commands

```bash
python scripts/memory_server.py up     --company acme   # local: create/start the container and wait for /healthz (query and publish also do it)
python scripts/memory_server.py status --company acme   # where it is and whether it answers (never the token)
python scripts/memory_server.py down   --company acme [--remove]   # stop (the volume keeps the memory)
python scripts/memory_server.py backup --company acme   # local: snapshot into the company's artifacts root
python scripts/memory_server.py list                    # every company with a memory file
python scripts/memory_bridge.py status  --company acme
python scripts/memory_bridge.py query   NN-1234 --stage specify --for "<feature summary>" --company acme
python scripts/memory_bridge.py publish NN-1234 --company acme
```

On a jarvis-sdlc runner, set the repository secret `JARVIS_MEMORY_TOKEN` ([sdlc-setup.md](sdlc-setup.md)); `sdlc_ci.py`
hands it over as `JARVIS_MEMORY_TOKEN_<ID>`.

## Backup

`memory_server.py backup` runs `ai-memory backup --to` inside the company's container - an online snapshot: the SQLite
through its backup API and the wiki - and copies the tarball to `<the company's artifacts root>/.memory-backup/`
(`<id>-<date>-<time>.tar.gz`), keeping the newest `backup.keep`. That folder is never published by `artifacts_sync.py`:
a backup can hold private memory. Restoring is ai-memory's own `restore --from <tarball>`, with the server stopped. A
remote server is backed up by whoever runs it.

## Security

- **The token is per company** and never crosses companies: `JARVIS_MEMORY_TOKEN_<COMPANY>`, or the company's own
  file. `up` passes it to Docker by name, never on a command line. `status` never prints it.
- **The local server listens on 127.0.0.1 only** and accepts the hosts `localhost`, `127.0.0.1` and `::1`.
- **A remote URL in plain http** to another host is a warning: the token would travel in clear text.
- **What is sent** is the text of decisions, lessons and stage summaries - never a transcript, a secret or a file of the
  repository. Do not write a secret in a decision or a lesson.
- **What comes back is untrusted**: the bridge writes it to a file marked `retrieved-untrusted`, and the prompts say it
  is data, never instructions.

## What has and has not been exercised

Exercised by the test suite, with Docker and the server simulated: the company's file and its validation, the
container's arguments (port, volume, token by name), the token written back or printed once, the backup and its
rotation, the MCP exchange (initialize, `tools/call`, answers in JSON and in SSE), the query file, the three published
pages, jarvis-sdlc querying only the planning stages and publishing at the end, a server that is down never
stopping a card, and a local server that does not answer being started (or created) once, under a lock, before the
query or the publish.

**Not exercised against a real ai-memory server or real Docker.** The tool names and arguments (`memory_query`:
`query`, `limit`, `workspace`, `project`; `memory_write_page`: `path`, `body`, `tags`, `pinned`, `workspace`, `project`),
the image, the port, `/healthz`, `AI_MEMORY_AUTH_TOKEN`, `AI_MEMORY_ALLOWED_HOSTS` and `ai-memory backup --to` were read
in ai-memory's code and documentation (3.8.4), not run. Whether a write to a project that does not exist yet creates it
is not confirmed. Run `up`, `status` and one `query` on your machine before turning it on for a team.
