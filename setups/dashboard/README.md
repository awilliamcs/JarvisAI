# Central dashboard

<p align="center"><a href="../../README.md">← README</a> · <a href="../../documents/sdlc.md">How jarvis-sdlc works</a> · <a href="../../documents/sdlc-setup.md">Setup guide</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <b>English</b> · <a href="README.pt-BR.md">Português</a></p>

**Where it fits.** One page with every card of `jarvis-sdlc` and its stage, fed by what the runs send; `dashboard.public_url` is the address of the links when the page is reached through a tunnel. **In the Wiki:** the endpoints and their OpenAPI contract in [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations); the tokens, the sign-in and the lock of an address that guesses in [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security).

Optional. Without it nothing changes: each machine keeps its local dashboard (`stats_dashboard.py`, 127.0.0.1 only).
With it, the runs **send** their snapshots to one address, so the cards executed by short-lived runners stay visible.

| Page | What it shows |
| --- | --- |
| `/` | the cards of jarvis-sdlc: status, stage, the question waiting for an answer, approval, stages, last events |
| `/flow` | the flow page of the local dashboard (time, tokens, cost, stages), fed by what the runs sent |

It is one file plus two pages (`scripts/sdlc_dashboard.py`, `sdlc_dashboard.html`, `stats_dashboard.html`), standard
library only, and stores JSON files in a directory.

**Contents**

<!-- toc -->

- [1. Run the server](#1-run-the-server)
- [2. Point the runs to it](#2-point-the-runs-to-it)
- [What goes to the server](#what-goes-to-the-server)

<!-- /toc -->

## 1. Run the server

```
export JARVIS_DASHBOARD_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
export JARVIS_DASHBOARD_READ_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"   # optional
python3 scripts/sdlc_dashboard.py --data /var/lib/jarvis-dashboard --host 127.0.0.1 --port 8780
```

or with the container:

```
docker build -f setups/dashboard/Dockerfile -t jarvis-dashboard .
docker run -d --name jarvis-dashboard -p 127.0.0.1:8780:8780 -v jarvis-dashboard:/data \
  -e JARVIS_DASHBOARD_TOKEN -e JARVIS_DASHBOARD_READ_TOKEN jarvis-dashboard
```

In the container every visitor arrives from the address of Docker's network, so behind the proxy add
`-e JARVIS_DASHBOARD_TRUST_PROXY=1` to the command above.

- The server **does not start without a token** (16 characters or more).
- `JARVIS_DASHBOARD_TOKEN` sends and reads; `JARVIS_DASHBOARD_READ_TOKEN`, when set, only reads - that is the one to
  give to people. The browser signs in once on the page.
- It speaks plain HTTP. Outside a single machine, put it behind a reverse proxy with TLS that forwards everything to
  the port and sets `X-Forwarded-Proto: https` (the session cookie is then marked `Secure`). `/events` is a
  server-sent events stream: disable response buffering for it.
- A wrong token costs time, and an address that presents 10 wrong tokens within 15 minutes is refused (`429`) for
  15 minutes, whatever it presents. The lock counts only an address known to be one visitor. Calls from the machine
  itself and from a private network (10.x, 172.16-31.x, 192.168.x) are never locked on their own: behind a reverse
  proxy, a tunnel or the network of a container every visitor arrives from one of them, so there the lock is off until
  the server is started with `--trust-proxy` (or `JARVIS_DASHBOARD_TRUST_PROXY=1`), which counts the last address of
  `X-Forwarded-For`, the one the proxy wrote. Use it only behind a proxy - a client that reaches the port directly
  could write that header itself. People who share one public address (an office behind one exit) are locked together.
- When it can be reached from outside the machine and there is no read token, or it listens outside the machine
  without `--trust-proxy` (the lock is then off for whoever arrives through a proxy), the server says so when it starts.
- Flows not updated for `--keep-days` (default 30) are removed; cards are kept. Back up the data directory if the
  history matters.

## 2. Point the runs to it

In the Jarvis configuration file (root level):

```json
"dashboard": { "url": "https://jarvis.example.com", "token": null }
```

**On the machine that runs the cards, opened through a tunnel.** The runs send to one address and people open
another: give both, and the links of the messages (Slack, and the notices on the card) use the public one.

```json
"dashboard": { "url": "http://127.0.0.1:8780", "public_url": "https://<address of the tunnel>", "token": null }
```

```
ngrok http 8780        # or any tunnel / reverse proxy with TLS; a fixed domain keeps the links valid
```

`public_url` (or `JARVIS_DASHBOARD_PUBLIC_URL`) is never used to send. Whoever has the address still needs the read
token to see anything; with a tunnel, set `JARVIS_DASHBOARD_READ_TOKEN`, give people that one, and start the server
with `--trust-proxy`. A company that does not open a port leaves `public_url` empty: the dashboard works on the
machine only, and nothing here changes for it.

Give the token to each place that runs Jarvis, as the `JARVIS_DASHBOARD_TOKEN` environment variable (in GitHub
Actions: the `JARVIS_DASHBOARD_TOKEN` secret, already read by the workflows). `dashboard.token` in the file also
works, but a secret is better kept out of files. Check with:

```
python3 scripts/dashboard_client.py check
```

From then on:

- `sdlc_run.py` sends the card at each stage start, stage end, stop and approval;
- the local dashboard process keeps running and forwards each flow that changes; the link the skills print
  (`stats.py url`) is the central one (`/flow?sid=...`);
- at the end of an execution `stats_dashboard.py --push-once --task <KEY>` sends the final statistics.

Sending never holds a run: four-second timeout, errors ignored, and the orchestrator stops trying after two refusals
in a row. Remove `dashboard.url` and everything is local again.

## What goes to the server

The card's `result.json`, the last 200 lines of its `events.jsonl` and the consolidated statistics of the flow (the
same data the local page shows, including local paths of the artifacts). No source code, no artifact file, no
credential. The links to artifact files of the flow page work only on the local dashboard.

One server can receive several companies (each snapshot carries its company id and the cards page filters by it), but
everyone with a token sees all of them. Companies that must not see each other need one server each.
