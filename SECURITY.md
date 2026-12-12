# Security policy

> **Versão em português:** [SECURITY.pt-BR.md](SECURITY.pt-BR.md)

## How to report a vulnerability

Do not open a public issue. Use GitHub's private reporting: the **Security** tab of the repository, **Report a vulnerability** button.

Include whatever you can:

- the Jarvis IA version (`/jarvis version` or the `VERSION` file);
- the operating system and the harness (Claude Code, GitHub Copilot);
- the steps to reproduce and the impact;
- a suggested fix, if you have one.

Never paste tokens, keys or the content of your `jarvis.config.json` into the report.

## Covered versions

Only the most recent version receives security fixes.

## What Jarvis IA stores on your machine

- **Usage configuration file** (`jarvis.config.json`): it lives outside the repository and may contain the Jira token and the JEV key in plain text (`store_token` / `store_key` set to `true`). With `false`, they live in your user's environment variables. Protect the file like any credential and revoke the token if it leaks.
- **Artifacts and statistics**: specs, plans, reports and the dashboard live in the artifacts directory, outside your project's repository. They may contain business rules and code snippets.

## Where your data goes

- **Jira:** the agents read from and write to the Jira of the chosen company, with its credentials.
- **JEV (optional, disabled by default):** when enabled, it sends spec and card text to the TypeSafe API.
- **RTK (optional, disabled by default):** it runs on your machine; nothing is sent out.
- **Statistics dashboard:** a local server on `127.0.0.1`; it does not accept connections from another machine.
