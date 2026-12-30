# Slack bridge of jarvis-sdlc

<p align="center"><a href="../../README.md">← README</a> · <a href="../../documents/sdlc.md">How jarvis-sdlc works</a> · <a href="../../documents/sdlc-setup.md">Setup guide</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <b>English</b> · <a href="README.pt-BR.md">Português</a></p>

**Where it fits.** One of the two places where people plan a card (the other is the comments of the card): the bridge turns mentions to the bot into `plan`, `answer` and `approve`, and accepts the OK only from the Slack users listed as approvers. **In the Wiki:** the Slack events and the bridge endpoints in [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations); who is authenticated and how in [Security](https://github.com/awilliamcs/JarvisAI/wiki/Security).

**Optional.** Slack is one of the places where people plan a card; a company without it answers in the comments of
the card, read by the intake ([sdlc.md](../../documents/sdlc.md#where-a-card-starts-and-where-people-answer)). With
the bridge the card goes on the moment somebody answers in the thread, at the price of a service that Slack must be
able to call (an HTTPS address, or a tunnel to the machine).

With it, the planning of a card happens in a Slack thread, with people. `bridge.py` is the small service that listens to
that thread and asks the `jarvis-sdlc` workflow to run. It uses only the Python standard library, runs no LLM and
holds no Jira credential.

| In Slack (always mentioning the bot) | What the bridge does |
| --- | --- |
| `@jarvis plan ABC-123` | starts the planning; the thread of that message becomes the card's thread |
| `@jarvis <text>` in the card's thread | sends the text as the answer to the question the planning asked |
| `@jarvis ok` in the card's thread | approval, **only from a user listed in `approvers`**; starts the development |
| `@jarvis help` | shows the commands |

Messages that do not mention the bot are ignored: people can discuss freely in the thread. The questions, the
"waiting for approval" notice and the start and end message of every execution are posted in the thread by the
workflow (`scripts/slack_notify.py`).

**Contents**

<!-- toc -->

- [Who is authenticated, and how](#who-is-authenticated-and-how)
- [Slack app](#slack-app)
- [GitHub token](#github-token)
- [Running](#running)
- [Known limits](#known-limits)

<!-- /toc -->

## Who is authenticated, and how

1. Every request is checked against Slack's signature (`SLACK_SIGNING_SECRET`) and must be less than five minutes old.
2. Only the configured `channel` is heard.
3. An OK counts only when the Slack **user id** of its author is in `approvers`. The name written there is what goes
   to the flow, and it must also be in `sdlc.approvers` of the Jarvis configuration - the flow checks it again.
4. The OK is forwarded with the permalink of its message; that is the reference written in the checkpoints
   (`sdlc (OK by <name>, <link>)`).

One bridge serves one company: its channel, its repository, its tokens. For another company run another process with
its own configuration file and its own secrets.

## Slack app

1. Create an app at api.slack.com/apps (from scratch) in the company's workspace.
2. **OAuth & Permissions** - bot scopes: `app_mentions:read`, `chat:write`. Install the app and copy the bot token (`xoxb-...`).
   The same token can be the `JARVIS_SLACK_TOKEN` secret of the workflow.
3. **Basic Information** - copy the signing secret.
4. **Event Subscriptions** - enable, set the request URL to `https://<your host>/slack/events` (the bridge must already
   be running: Slack verifies the URL) and subscribe to the bot event `app_mention`.
5. Invite the bot to the channel (`/invite @jarvis`).

## GitHub token

`GITHUB_DISPATCH_TOKEN` must be able to create a `repository_dispatch` on the repository where the workflow is
installed: a fine-grained token with **Contents: read and write** on that repository only (or a GitHub App
installation token). Use a service account of the company, not a personal one.

## Running

```
cp config.example.json bridge.json      # company, repository, channel id, approvers
export SLACK_SIGNING_SECRET=...  SLACK_BOT_TOKEN=xoxb-...  GITHUB_DISPATCH_TOKEN=...
python3 bridge.py --config bridge.json --check
python3 bridge.py --config bridge.json --host 127.0.0.1 --port 8790
```

The service speaks plain HTTP: publish it behind a reverse proxy with TLS (the same one of the central dashboard is
fine) that forwards `POST /slack/events`. `GET /healthz` answers `ok`. The thread → card map is kept in
`bridge-state.json` next to the configuration (`--state` to change it); keep that file on a persistent disk.

## Known limits

- An answer is accepted by the flow only while the card is waiting for one. A message sent while the card is
  `AWAITING_APPROVAL` ends that workflow run with a usage error and changes nothing; to ask for changes after the
  planning, run `plan --from <stage>` by hand (workflow_dispatch).
- The bridge does not know the state of the card; the central dashboard and the thread do.
- Socket Mode is not supported (it needs a WebSocket client, outside the standard library).
