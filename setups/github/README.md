# jarvis-sdlc on GitHub Actions

<p align="center"><a href="../../README.md">← README</a> · <a href="../../documents/sdlc.md">How jarvis-sdlc works</a> · <a href="../../documents/sdlc-setup.md">Setup guide</a> · <b>English</b> · <a href="README.pt-BR.md">Português</a></p>

Four workflows take a card (a Jira card, or a GitHub issue for a company with `tracker: "github"`) through the flow on a runner. They are installed in the **code repository** of the company, one repository per company:

```bash
python setups/github/install.py --repo <path of the code repository>
```

| Workflow | Runs when | What it does |
| --- | --- | --- |
| `jarvis-sdlc.yml` | `repository_dispatch` of type `jarvis-sdlc`, or by hand | One command of the flow for one card: `plan`, `answer`, `approve`, `run`, `resume`, `review`, `close` |
| `jarvis-sdlc-retry.yml` | Twice an hour | Resumes the cards that stopped because no credential was left |
| `jarvis-sdlc-close.yml` | Called by the deploy pipeline, by hand, or on the merge of the card's pull request | Card to its final status and message in the thread |
| `jarvis-sdlc-test.yml` | Called or by hand | Holds the place of the automated tests of the card (jarvis-test, not available yet); runs nothing |

By default an `approve` goes on to `run`, and a `run` that finishes goes on to `review`, in the same job. The flow opens the pull request and never merges it.

**Contents**

<!-- toc -->

- [Starting a command](#starting-a-command)
- [Repository variables](#repository-variables)
- [Repository secrets](#repository-secrets)
- [What ends the job red](#what-ends-the-job-red)
- [With Copilot](#with-copilot)
- [With Antigravity](#with-antigravity)
- [With Codex](#with-codex)

<!-- /toc -->

## Starting a command

```bash
curl -X POST https://api.github.com/repos/<owner>/<repo>/dispatches \
  -H "Authorization: Bearer <token with access to the repository>" \
  -H "Accept: application/vnd.github+json" \
  -d '{"event_type": "jarvis-sdlc", "client_payload": {"command": "plan", "key": "NN-1234"}}'
```

| Command | Extra fields of `client_payload` |
| --- | --- |
| `plan`, `run`, `resume`, `review`, `close` | none |
| `answer` | `text` (the answer), `by` (who answered) |
| `approve` | `approver` (exactly as in `sdlc.approvers`), `reference` (link or id of the OK message) |

Optional in every command: `tool` (`claude`, `codex`, `copilot` or `antigravity`).

Whoever can send this request can record an approval: give the token only to the system that checks who the person is (the Slack bridge checks the Slack user), and list the approvers by an identifier that system controls.

## Repository variables

| Variable | Needed | Value |
| --- | --- | --- |
| `JARVIS_COMPANY` | Yes | Id of the company in the configuration |
| `JARVIS_REPO` | Yes | `owner/name` of the repository that holds Jarvis IA |
| `JARVIS_CONFIG_JSON` | Yes | The configuration file as text, **without secrets**. Every `artifacts.dir` is replaced by a directory of the runner |
| `JARVIS_REF` | No | Branch or tag of Jarvis IA (default `main`) |
| `JARVIS_TOOL` | No | `claude` (default), `codex`, `copilot` or `antigravity` |
| `JARVIS_TOOL_INSTALL` | No | Command that installs the LLM tool, replacing the default one |
| `JARVIS_RUNNER` | No | Runner label (default `ubuntu-latest`) |
| `JARVIS_CLOSE_ON_MERGE` | No | `true` = the merge of the card's pull request closes the card. Use only where the merge is the publication |
| `JARVIS_BRANCH_PREFIX` | No | Prefix of the cards' branches (default `feature/`) |

In `JARVIS_CONFIG_JSON`, the company needs at least: `jira.base_url`, `jira.email`, `sdlc.enabled`, `sdlc.approvers`, `sdlc.slack.channel`, `sdlc.jira_status` and `sdlc.artifacts_repo`. Without `artifacts_repo` each job starts with no artifacts, and a card planned in one job cannot be developed in the next.

A company whose cards are GitHub issues (`tracker: "github"`) needs `tracker` instead of `jira.*` and `sdlc.jira_status` (`sdlc.github_labels` is optional) and, when the issues are not in this repository, `github.repo`. The card key is then `GH-<number>`. See [documents/github-issues.md](../../documents/github-issues.md).

## Repository secrets

| Secret | Needed | Value |
| --- | --- | --- |
| `JARVIS_AGENT_CREDENTIALS` | One of the two | Subscription tokens of the LLM tool: a JSON list (`["...", "..."]`) or one per line. Used in order, switched when one is in use or reached its limit |
| `JARVIS_AGENT_API_KEY` | One of the two | API key of the LLM tool. Used last, only when every token is at its limit |
| `JARVIS_SLACK_TOKEN` | Yes | Bot token with `chat:write` (or `JARVIS_SLACK_WEBHOOK`, which cannot reply in a thread) |
| `JARVIS_JIRA_TOKEN` | Yes, for Jira cards | API token of the company's Jira service account (not used when the cards are GitHub issues) |
| `JARVIS_PR_TOKEN` | Recommended | Token (GitHub App or fine-grained) with `contents` and `pull requests` write on the code repository and write on the artifacts repository; with cards in GitHub Issues, also `issues` write on the repository of the issues |
| `JARVIS_DASHBOARD_TOKEN` | No | Token of the central dashboard, when `dashboard.url` is in the configuration (setups/dashboard/README.md) |
| `JARVIS_TEST_SECRETS` | Only with acceptance tests | A JSON object `{"<NAME>": "<value>"}` with the secrets the company's tests file names (`user_env`, `password_env`, `key_env`); each one reaches the scripts as `JARVIS_TEST_<ID>_<NAME>` |
| `JARVIS_REPO_TOKEN` | When Jarvis IA is private | Token that reads the Jarvis IA repository |

Without `JARVIS_PR_TOKEN` the job's own token opens the pull request, and GitHub does not start other workflows for it: the checks of the pull request would not run. The job's token also cannot reach another repository, so the artifacts repository needs this secret.

The workflows request `issues: write`, and `jarvis-sdlc-close.yml` passes `PR_TOKEN` (`JARVIS_PR_TOKEN`, else the job's token) so that it can close the card's issue. Without `JARVIS_PR_TOKEN`, the job's token labels, comments and closes issues of this repository only; issues in another repository need `JARVIS_PR_TOKEN` with `issues` write on it.

A secret is the company's because the repository is the company's: never reuse one repository's secrets for another company.

## What ends the job red

A question to a person, a card waiting for approval and a card with no credential left end the job **green**: they are states of the card, reported in Slack and in the job summary. The job ends red only when a stage failed or the configuration is wrong.

## With Copilot

Set `JARVIS_TOOL` to `copilot` and `JARVIS_AGENT_CREDENTIALS` to the token list (one per line): fine-grained personal access tokens with the **Copilot Requests** permission, of the company's development accounts - classic tokens are not accepted by the tool. There is no API key for Copilot, so `JARVIS_AGENT_API_KEY` is not used. The workflow installs `@github/copilot` (Node 22). The driver runs `copilot -s --no-ask-user --allow-all-tools` with the prompt on stdin; to narrow the permissions, set `agents.tools.copilot.args` in the configuration (e.g. `["--allow-tool=write, shell"]`). It was written from the tool's documentation and has not been exercised against the real tool yet; this mode reports no tokens or cost.

## With Antigravity

Set `JARVIS_TOOL` to `antigravity` and `JARVIS_AGENT_API_KEY` to a Gemini API key of the company. The workflow installs the
Antigravity CLI (`agy`) with its official script - there is no npm package - and writes `"modelProvider": "gemini"` to
`~/.gemini/antigravity-cli/settings.json` when the runner has no settings of its own, so `agy` reads the key from
`GEMINI_API_KEY`. The token list is not available: the subscription login of the tool lives in the system keyring, not in a
variable. The driver runs `agy --output-format json --mode accept-edits -p "<read the prompt file>"`: the prompt goes to a
temporary file, which `-p` asks the tool to read. An action the permission rules would ask about is denied in a headless
run and the run goes on - the driver counts those notices and the stage is not a success; allow what the stages need
(`git`, `python3`, the network of Jira and of the pull request) in the `permissions` of that settings file, or replace
the arguments in `agents.tools.antigravity.args`. Never add `--dangerously-skip-permissions` outside a disposable
container. The driver was written from the tool's documentation and has not been exercised against the real tool yet;
it reports tokens (input, output, thinking, cache) but no cost. Details: [antigravity.md](../../documents/antigravity.md).

## With Codex

Set `JARVIS_TOOL` to `codex` and `JARVIS_AGENT_API_KEY` to the key. The Codex driver was written from the tool's documentation and has not been exercised against the real tool yet; the token list is not available for it, because its subscription login is a file and not a variable.
