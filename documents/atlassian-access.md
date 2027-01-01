# Atlassian access: MCP first, REST API as the fallback

<p align="center"><a href="../README.md">← README</a> · <b>English</b> · <a href="pt-BR/atlassian-access.md">Português</a></p>

One rule for every agent and skill of Jarvis IA that reads or writes in Jira or Confluence: **when the tool of the session offers an Atlassian MCP connected to the company's site, use it. Otherwise use the REST API with the company's e-mail and token.** This document is the check that decides between the two.

**Contents**

<!-- toc -->

- [Where the MCP comes from](#where-the-mcp-comes-from)
- [The check](#the-check)
- [After the check](#after-the-check)
- [What each channel needs](#what-each-channel-needs)
- [Where the rule does not apply](#where-the-rule-does-not-apply)

<!-- /toc -->

## Where the MCP comes from

Jarvis IA does not install, configure or sign in to an MCP server. The MCP belongs to **the tool** that runs the skill (VS Code, Claude Code, GitHub Copilot, Codex): the user adds the Atlassian server there and signs in with their own Atlassian account. Nothing about it is written to `jarvis.config.json` and `setup.py` never asks for it.

Two consequences:

- **The name of the server and of its tools changes from one installation to another.** Never look for a fixed name: look for the capability (a tool that reads a Jira issue, a tool that creates a Confluence page).
- **The account is the user's, not the company's.** The same MCP serves every company the user works with, so being signed in says nothing about which site it reaches. The company's site has to be compared, every time.

## The check

Run it **once per run**, before the first access to Jira or Confluence. It is read-only and takes one or two tool calls.

| Step | Question | How | If not |
| ---- | -------- | --- | ------ |
| 1 | Does the session have an Atlassian MCP? | Look in the tools of the session for one that does what you need: read an issue, search, comment, create or update a page. Tools that are listed only by name (deferred) count: load them with the tool search of the session. | REST API |
| 2 | Does it answer? | Call its lightest read: the list of sites the connection reaches (in the Atlassian MCP, the accessible resources, which returns the name, the URL and the cloud id of each site) or the current user. An authentication error, a request to sign in or a timeout is a "no". Never ask the user for a code, a token or a callback URL to complete a sign-in. | REST API |
| 3 | Does it reach the company's site? | Get the company's site with `python3 <jarvis-root>/scripts/jarvis_company.py site <id>` (prints the host, e.g. `acme.atlassian.net`) and compare it with the hosts of the sites of step 2, ignoring case. Keep the id of the matching site (the cloud id) and pass it in every call. | REST API |

All three "yes": the channel of this run is the **MCP**, restricted to the matching site.

**Step 3 is not optional.** An MCP signed in to another site would read or write in the wrong company's Jira. When the site of the MCP cannot be determined (no tool lists it), the answer is "no".

**No company configured** (`jarvis_company.py list` exits with 2): there is no site to compare and no credentials to fall back on, so step 3 becomes: the MCP reaches a single site, or the request brings a URL whose host is one of its sites. Otherwise ask which site (an agent returns the question to the orchestrator, it does not ask the user itself).

## After the check

- **Keep the channel for the whole run.** Do not mix: a card read through the MCP is commented through the MCP.
- **An error in the middle of the run** (the tool fails, the operation does not exist in this MCP, 401/403 on the site): retry once with the input fixed; if it fails again, switch to the REST API for the rest of the run and say so. A `404` on a card or page is not a channel error: the item does not exist on the company's site, so do not try another site or another company.
- **The fallback is the REST API with the credentials of the same company**: `jira.ps1 -Company <id>` ([jira-api.md](jira-api.md)) or `publish_docs.py confluence ... --company <id>` ([confluence-api.md](confluence-api.md)). Never another company's token, never a token asked in the chat.
- **Neither works:** Jira → the content of the card pasted by the user; Confluence → the Local publication.
- **Record the channel** where the result is written: `Card source: Jira (MCP)` or `Jira (REST API)` in the card file, the channel in the summary an agent returns, `via` in `publish.json`. When the MCP was skipped, give the reason in one line (`no Atlassian MCP in the session`, `MCP not signed in`, `MCP on another site: <host>`).
- **The writing rules do not change with the channel.** Creating, editing, commenting or transitioning an issue and publishing a page still need the user's explicit authorization for that action.

## What each channel needs

| | MCP | REST API |
| --- | --- | --- |
| Configured in | The tool (VS Code, Claude Code, Copilot, Codex), by the user | `companies[].jira` of `jarvis.config.json`, by `python setups/setup.py --company <id>` |
| Account | The user's Atlassian account | The company's e-mail and API token (Cloud), or its personal access token (Server / Data Center) |
| Site | Checked against the company's on every run | The company's `base_url`; the deployment and API version are detected per company (Cloud v3 / v2 Confluence, Data Center v2 / v1 Confluence - [jira-api.md](jira-api.md#cloud-and-data-center)) |
| Jira | The MCP's tools | `setups/jira/jira.ps1 -Company <id>` |
| Confluence pages | The MCP's tools, following `publish_docs.py confluence-plan` | `publish_docs.py confluence` |
| Jira attachments (the report of the acceptance tests) | Not available: the MCP does not send attachments | `jira_client.py attach` (through `publish_acceptance.py`) |
| Confluence attachments (PNG diagrams) | The MCP's upload tool, when it has one | `publish_docs.py attach` |

A company with no token works with the MCP alone; a company with a token and no MCP works as before. Having both is the most robust setup: the MCP is used, and the API covers what the MCP cannot do (the attachments, when the MCP has no upload) and the runs without an MCP.

## Where the rule does not apply

- **`jarvis-sdlc`, the unattended flow.** Its orchestrator and gates are Python scripts on a runner (`sdlc_run.py`, `card_ready.py`, `jira_client.py`): a script cannot call the MCP of a tool, and a runner has no signed-in user. They use the REST API with the company's credentials. The stages the orchestrator hands to the LLM tool follow the check above and, with no MCP on the runner, end up on the API as well.
- **The setup** (`setup.py` testing the credentials of a company) tests the REST API, since that is what it configures.
- **Integrations that are not Atlassian** (Slack, GitHub, JEV) have their own references. A company whose cards are GitHub issues (`companies[].tracker = "github"`) does not reach Jira for its cards at all: its reading channels (GitHub MCP, `gh` CLI, REST API) are in [github-issues.md](github-issues.md).
