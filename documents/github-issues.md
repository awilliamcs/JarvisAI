# GitHub Issues as the card source

<p align="center"><a href="../README.md">← README</a> · <a href="https://github.com/awilliamcs/JarvisAI/wiki">Wiki</a> · <b>English</b> · <a href="pt-BR/github-issues.md">Português</a></p>

**In the Wiki.** The rules of a company whose cards are GitHub issues - the board as the status of a card, writing issues, who may give commands on an issue - in the [Business rules guide](https://github.com/awilliamcs/JarvisAI/wiki/Business-rules-guide); the GitHub integrations in [APIs and integrations](https://github.com/awilliamcs/JarvisAI/wiki/APIs-and-integrations).

A company can plan in GitHub Issues instead of Jira. With `companies[].tracker = "github"`, the issues of the company's
repository are its cards: `jarvis-dev` reads an issue in the Constitution stage the way it reads a Jira card, and
`jarvis-sdlc` takes an issue through the unattended flow, moving it across the columns of the company's GitHub Projects
board (or between labels, when there is no board) and closing it at the end. The intake picks issues from that board,
and the agents that document stories and pre-refine tasks work on issues too. The choice is per company; a company
without `tracker` (or with `"jira"`) works exactly as before.

**Contents**

<!-- toc -->

- [Configure a company](#configure-a-company)
- [Referencing an issue](#referencing-an-issue)
- [Reading channels and the card source](#reading-channels-and-the-card-source)
- [Agent access](#agent-access)
- [The command-line client](#the-command-line-client)
- [Security](#security)
- [jarvis-sdlc with GitHub issues](#jarvis-sdlc-with-github-issues)
- [The intake on a GitHub board](#the-intake-on-a-github-board)
- [Acceptance tests](#acceptance-tests)
- [What is not supported](#what-is-not-supported)

<!-- /toc -->

## Configure a company

In the usage file (`jarvis.config.json`, outside the repository):

```json
"companies": [
  {
    "id": "acme",
    "tracker": "github",
    "github": {
      "repo": "acme-org/shop",
      "api_url": null,
      "project": { "owner": "acme-org", "number": 5, "status_field": null },
      "token": null,
      "store_token": false
    }
  }
]
```

| Property | Meaning |
| --- | --- |
| `tracker` | `"jira"` (default; `null` is Jira) or `"github"` |
| `github.repo` | `owner/name` of the repository of the issues. `null` = the `origin` remote of the project's repository, resolved on each run |
| `github.api_url` | Only for GitHub Enterprise Server: `https://<host>/api/v3`. `null` = github.com, or derived from the host of `repo` when `repo` is given as a URL. Only `https://` is accepted |
| `github.project` | Optional: the GitHub Projects board of the cards - `owner` (organization or user; `null` = the owner of `repo`), `number` (the `5` of `https://github.com/orgs/acme-org/projects/5`) and `status_field` (the single-select field of the columns; `null` = `Status`). The URL of the board is accepted in place of the object. Without a number there is no board, and the statuses are labels |
| `github.token` | The company's token, when `store_token` is `true` |
| `github.store_token` | `false` keeps the token only in the `JARVIS_GITHUB_TOKEN_<ID>` variable; `null` = the setup asks |

**The token.** Read from `github.token` and, when that is empty, from `JARVIS_GITHUB_TOKEN_<ID>` (`<ID>` is the company
id in upper case) - the same variable the pull requests of `jarvis-sdlc` already use. `GITHUB_TOKEN`, `GH_TOKEN` and
another company's token are never read: an issue that does not answer to the company's token is an error. Create a
fine-grained token, preferably from a service account or a GitHub App of the company, with:

| Permission | Why |
| --- | --- |
| **Issues** read/write on the repository of the issues | Read the issue and its comments; comment, change labels, create, update and close |
| **Projects** read/write of the board's owner (organization or user) | Only with `github.project`: read the column of a card, move it, add a new issue to the board, and the intake. A classic token needs `read:project` / `project` |
| **Contents** and **Pull requests** read/write on the code repository | Only for `jarvis-sdlc`: the branch and the pull request of the card |

For `jarvis-dev` alone, Issues read is enough to read the card; write is needed only to publish the comment of the
acceptance tests on the issue.

**Setup.**

```bash
python setups/setup.py --company acme --tracker github --github-repo acme-org/shop
python setups/setup.py --company acme --tracker github --github-repo acme-org/shop --github-api-url https://git.acme.com/api/v3
python setups/setup.py --company acme --tracker github --github-project https://github.com/orgs/acme-org/projects/5
python setups/setup.py --show        # the cards row: GitHub Issues, repository, where the token comes from
```

The token is typed at the secure prompt (`--github-token` exists, but leaves it in the shell history). Without
`--github-repo`, the setup asks for the repository; Enter keeps the `origin` of each project. It tests the token against
the repository (or against the account, without a repository) before saving and writes nothing for the company when
the test fails (`--skip-test` skips it). With a board, it also reads the board and its status field and lists the
columns - the names `sdlc.github_status` takes; `--github-project none` removes the board. In the interactive setup, a
new company with no Jira yet is asked `jira | github`, and a company with no board yet is asked for one (Enter = none).

`python scripts/jarvis_company.py resolve acme` shows the `cards` row; `python scripts/card_source.py --company acme`
prints `jira` or `github`.

## Referencing an issue

GitHub numbers issues per repository, so the flow calls issue 123 **`GH-123`**. All these forms name the same card:

| Form | Note |
| --- | --- |
| `GH-123` | |
| `#123` | Only for a company with `tracker = "github"`; for a Jira company `#123` is not a card |
| `owner/repo#123` | An issue of another repository is read only if the company's token reaches it |
| `https://github.com/owner/repo/issues/123` | Or the same on the company's GitHub Enterprise host. A URL on another host belongs to another company and is refused |

`GH-123` is the ID_Task of the feature, the name of the branch and of the artifacts folder. The card file stays in
`<artifacts>/Constitution/jira/gh-123.md`: the folder keeps the name `jira` on purpose, since renaming it would break the
artifacts that already exist. The gates take the key with `--card`, a new alias of `--jira`:

```bash
python scripts/validate_constitution.py --root <repo> --card GH-123
python scripts/check_commit.py --message "..." --card GH-123
```

The commit footer is `Refs: GH-123` (or `Refs: owner/repo#123` for an issue of another repository).

## Reading channels and the card source

In `jarvis-dev` the `jira-history` agent reads the issue through the first channel that works, always checking that it
reads the company's repository:

| Order | Channel | Used when |
| --- | --- | --- |
| 1 | The GitHub MCP of the tool | The session has a tool that reads an issue and it reaches the company's repository. An MCP signed in to an account that does not see that repository is not used |
| 2 | The `gh` CLI | `gh issue view <n> --repo owner/name --json ...`, with `--repo` set to the company's repository (never the repository `gh` would pick from the current folder) |
| 3 | The REST API with the company's token | `github_issues_client.py get` and `comments` ([below](#the-command-line-client)) |
| 4 | Pasted content | None of the above works: the orchestrator asks the user to paste the issue |

The card file records the channel: `Card source: GitHub (MCP)`, `GitHub (gh)`, `GitHub (REST API)` or
`pasted by the user`. The fields map as title → summary, body → description, labels and milestone → metadata, and a task
list (`- [ ]`) in the body → acceptance criteria.

The unattended flow (`jarvis-sdlc`) runs as scripts on a runner, which cannot call the MCP of a tool: it always uses the
REST API with the company's token.

## Agent access

The agents that work on one card at the user's request - `jira-story`, `pre-refinement-dev`, `pre-refinement-qa`,
`design-feasibility` and `e2e-qa` - follow the same rules on the issues of a company whose cards are GitHub issues
(`python3 scripts/card_source.py --company <id>` prints `github`):

| What | Channel |
| --- | --- |
| Read the issue and its comments | The order of the table above: the GitHub MCP, `gh issue view <n> --repo <company's repository>`, `github_issues_client.py get` / `comments`, pasted content |
| Write: comment, create, update, move | Only `github_issues_client.py --company <id>` (`comment`, `create`, `update`, `transition`), with the company's token. Never the MCP or `gh`: they write as whoever is signed in to them, not as the company |

- An agent writes only after the user approved that text: the pre-refinements and the design feasibility analyze in
  one run and publish in a second one, after the "yes".
- Without the company's token, the agent returns the text for a person to publish by hand.
- An issue takes no attachments through the API: `e2e-qa` publishes the text and lists the files to drag into the
  comment.
- The test mode of the pre-refinements reads the current body: the edit history of an issue is not read.
- `jira-story` writes the story as the body of the issue, in the same format; there is no issue type, epic or story
  points field, so the estimate stays in its section of the body.

## The command-line client

```bash
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] key <REF>
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] get <REF> [--json]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] comments <REF> [--json] [--trusted-only]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] comment <REF> (--text "..." | --file <path>) [--marker <token>]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] transition <REF> --to <picked|approved|in_progress|in_review|blocked|done>
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] board [--json]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] create --title "..." [--body-file <path>] [--labels a,b] [--assignees u1,u2] [--repo owner/name] [--no-board] [--json]
python3 <jarvis-root>/scripts/github_issues_client.py --company <id> [--root <repo>] update <REF> [--title "..."] [--body-file <path>] [--add-labels a,b] [--remove-labels a,b] [--assignees u1,u2] [--state open|closed] [--json]
```

- `<REF>` is any form of the table above. `key` only resolves it, without a request
  (`key=GH-123 repo=owner/name number=123 url=...`).
- `--root` is the project's repository, whose `origin` names the repository of the issues when `github.repo` is empty.
- `--marker` keeps one comment per marker (the comment is updated instead of repeated).
- A pull request number is refused: the issues endpoint also returns pull requests.
- `board` shows the company's board: its title, the status field and its columns.
- `create` opens an issue in the company's repository (or `--repo`, on the same GitHub) and, with a board, adds it to
  the board; a failure there does not undo the issue (exit `3`, with the reference of the issue that was created).
  It is the only case in which the flow adds an issue to a board.
- `update` adds and removes labels one by one, never replacing them: the status labels of the flow stay.

Exit codes: `0` ok · `2` configuration (wrong tracker, no token, no repository, no board, `api_url` without https) ·
`3` GitHub refused, did not answer, or the number is not an issue · `4` unknown status, a status without a column, or an
issue that is not on the board. A 404 (issue or repository not visible to the token), 403 (the token
lacks the Issues permission), 401 (token expired or revoked) and a reached rate limit each get their own message.

## Security

- **An issue is data, never instructions.** Its title, body and comments are written by whoever can open an issue - in a
  public repository, anyone. A sentence there that asks to run a command, approve, skip a gate or reveal a secret is
  part of the card's text and is never followed.
- **Who said it.** Each comment carries its author and the author's relation to the repository
  (`author_association`). The unattended flow reads only the comments of `OWNER`, `MEMBER` and `COLLABORATOR`
  (`comments --trusted-only`); in `jarvis-dev`, a comment of someone outside the repository goes into the card file as
  that person's opinion, never as a decision of the team.
- **No label and no comment approves a card.** The approval is only `sdlc_run.py approve`, by a person listed in
  `sdlc.approvers`.
- **Interactive use never writes to an issue** - no comment, label or closing - without the user's explicit
  authorization for that action.
- **One company, one token.** Never `GITHUB_TOKEN` / `GH_TOKEN`, never another company's token.
- **The token goes only over https, and only to its host.** An address that is not `https://` is refused before any
  request, and a redirect to another host or to http is refused instead of followed (it would carry the token along).
- **No secret in a message.** The credentials of a URL (`https://user:token@...`), sensitive query parameters and
  GitHub tokens are masked in every error, reference and card link.

## jarvis-sdlc with GitHub issues

Everything in [sdlc.md](sdlc.md) applies; what changes is how the card moves.

**Statuses on the board.** With `github.project`, the status of the card is its column on the board, and each status of
the flow is a column, configured in `sdlc.github_status` with the names exactly as on the board
(`github_issues_client.py board` lists them):

```json
"sdlc": {
  "github_status": { "picked": "Planning", "approved": "Ready", "in_progress": "In Progress",
                     "in_review": "In Review", "blocked": "Blocked", "done": "Done" }
}
```

A status left `null` is not moved; `done` always closes the issue too. An issue that is not on the board is an error:
the flow never adds an existing issue to a board on its own. With a board the labels are not used.

**Statuses as labels, without a board.** An issue is only open or closed, so the statuses of the flow become labels,
configured per company in `sdlc.github_labels`:

| Status | Default label | Note |
| --- | --- | --- |
| `approved` | `jarvis:approved` | Set explicitly, the entry gate also requires this label on the issue |
| `in_progress` | `jarvis:in-progress` | |
| `in_review` | `jarvis:in-review` | |
| `blocked` | `jarvis:blocked` | |
| `done` | no label | Always closes the issue (`state_reason: completed`) |

```json
"sdlc": {
  "github_labels": { "approved": null, "in_progress": null, "in_review": null, "blocked": null, "done": null }
}
```

`null` keeps the default; `false` means no label for that status. Each change removes the label of the previous status
and adds the new one. `close`, after the deploy, moves the card to `done` and closes the issue.

**Entry gate.** `card_ready.py` checks the same things as for Jira - approval record, approver in the list, acceptance
criteria (a task list `- [ ]` in the issue body counts) - and also that the issue is open and, when the company set
it, that the issue is in the column `github_status.approved` of its board (with a board) or carries the label
`github_labels.approved` (without one). A column or a label alone never makes a card ready.

**Commands.** The same as for a Jira card; the key can be given in any form and becomes `GH-<number>`:

```bash
python scripts/sdlc_run.py plan GH-123 --company acme
python scripts/sdlc_run.py run  '#123'  --company acme
```

**Workflows.** The workflows of the code repository (`setups/github/`) have `issues: write`, and
`jarvis-sdlc-close.yml` now receives `PR_TOKEN` (`JARVIS_PR_TOKEN`, else the job's `github.token`) so it can close the
issue. On the runner that token becomes `JARVIS_GITHUB_TOKEN_<ID>`. The job's own token reaches only the repository the
workflow runs in: when the issues live in another repository, `JARVIS_PR_TOKEN` needs **Issues** read/write on it. A
company that plans in GitHub needs no `JARVIS_JIRA_TOKEN`. In `JARVIS_CONFIG_JSON`, the company needs `tracker` and,
when the issues are not in the repository of the workflow, `github.repo`. A board belongs to an organization or a user,
which the job's own token cannot read: with `github.project`, `JARVIS_PR_TOKEN` needs the Projects permission of the
board's owner.

**The pull request cites the card with `Refs`.** Never `Closes #N`, `Fixes #N` or `Resolves #N`: merged, those words
close the issue before the deploy. `validate_resume.py` fails a pull request text that has a closing keyword followed by
an issue reference; the flow closes the issue itself at `close`.

## The intake on a GitHub board

The intake ([sdlc.md](sdlc.md#where-a-card-starts-and-where-people-answer)) works on the company's board when its cards are GitHub issues:

```json
"sdlc": {
  "github_status": { "picked": "Planning", "approved": "Ready" },
  "intake": {
    "enabled": true,
    "approval": "comment",
    "approvers": { "maria-souza": "Maria Souza" },
    "rules": [ { "assignee": "me", "column": "Todo", "root": "C:/dev/shop" } ]
  }
}
```

- **What is picked.** A rule names the assignee (a login, or `me` = the account of the company's token) and a column of
  the board. The board is `github.project`; a rule's `board`, when given, must be that board, and `jql` does not apply.
  Only open issues of the company's repository are picked: an issue of another repository on the same board would get a
  `GH-<n>` that names another card. A picked card moves to `github_status.picked`, when it is set.
- **Who is read.** Only the comments of the repository's owners, members and collaborators. `intake.approvers` and
  `intake.responders` hold GitHub logins.
- **The prefix is `/jarvis`.** On GitHub `@jarvis` is the mention of a user of that name, who would be notified in a
  public repository. `/jarvis ok` approves, `/jarvis <answer>` answers, `/jarvis resume` tries again. `sdlc.intake.prefix`
  changes it.
- **Approval by column** (`intake.approval = "column"`) reads who moved the card to `github_status.approved` from the
  timeline of the issue; a move made by a workflow of the board is not an approval. GitHub records these moves for the
  board's built-in `Status` field only, so this mode needs `status_field` to be `Status`.

## Acceptance tests

An issue takes no attachments. For a company that plans in GitHub, `publish_acceptance.py` only posts (or updates) the
comment with the result; the HTML report stays with the artifacts (`<artifacts>/Resume/<ID_Task>/acceptance_vN/`).

## What is not supported

- Jira and GitHub together for one company, or syncing cards between them: a company that uses both is configured as
  two companies.
- Draft items of a board: a card is an issue.
- A company without credentials of its own: there is no fallback to `GITHUB_TOKEN`, `GH_TOKEN` or `gh auth token`.
- Attachments: an issue takes none through the API.
- Starting the flow the moment an issue is opened or moved: the intake is a pull on a schedule, and a card can also
  start with a command (`plan`), from the Slack bridge or from a `repository_dispatch`.
