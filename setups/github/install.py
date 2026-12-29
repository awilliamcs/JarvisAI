#!/usr/bin/env python3
"""
install.py - installs the jarvis-sdlc workflows in a code repository hosted on GitHub.

Copies setups/github/workflows/*.yml to <repository>/.github/workflows/. A workflow that already exists there with
other content is NOT overwritten (the repository may have adapted it): the difference is reported and --force is
needed. Nothing is committed: the files stay for you to review and commit.

Usage:
  python setups/github/install.py --repo <path of the code repository> [--dry-run] [--force]

After installing, the repository needs the variables and secrets listed in setups/github/README.md.
Exit code: 0 ok · 1 a workflow differs and was not overwritten · 2 usage.
"""

import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "workflows")

VARIABLES = (
    ("JARVIS_COMPANY", "required", "id of the company in the configuration"),
    ("JARVIS_REPO", "required", "owner/name of the repository that holds Jarvis IA"),
    ("JARVIS_CONFIG_JSON", "required", "the configuration file as text, without secrets"),
    ("JARVIS_REF", "optional", "branch or tag of Jarvis IA (default: main)"),
    ("JARVIS_TOOL", "optional", "LLM provider used first: claude, codex, copilot, antigravity or one of agents.tools "
                                "(default: agents.default, else the first of agents.order, else claude)"),
    ("JARVIS_TOOL_INSTALL", "optional", "command that installs the LLM tool, replacing the default one"),
    ("JARVIS_RUNNER", "optional", "runner label (default: ubuntu-latest)"),
    ("JARVIS_CLOSE_ON_MERGE", "optional", "'true' = the merge of the card's pull request closes the card"),
    ("JARVIS_BRANCH_PREFIX", "optional", "prefix of the cards' branches (default: feature/)"),
)
SECRETS = (
    ("JARVIS_AGENT_KEYS", "required", "LLM credentials as JSON {\"<provider>\": {\"subscription\": \"...\", \"api_key\": "
                                      "\"...\"}}: one of each per provider; the subscriptions by priority first, then the API keys"),
    ("JARVIS_SLACK_TOKEN", "required", "bot token of Slack (or JARVIS_SLACK_WEBHOOK)"),
    ("JARVIS_JIRA_TOKEN", "required", "API token of the company's Jira service account"),
    ("JARVIS_PR_TOKEN", "recommended", "token that opens the pull request and reads the artifacts repository; with the "
                                       "default token of the job, the checks of the pull request do not start"),
    ("JARVIS_REPO_TOKEN", "when private", "token that reads the Jarvis IA repository"),
    ("JARVIS_MEMORY_TOKEN", "with ai-memory", "token of the company's ai-memory server, in remote mode (documents/memory.md)"),
)


def workflows():
    return sorted(n for n in os.listdir(SOURCE) if n.endswith((".yml", ".yaml")))


def _read(path):
    with open(path, "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


def install(repo, force=False, dry_run=False):
    """Returns [(name, outcome)] with outcome in installed | updated | unchanged | differs."""
    target = os.path.join(repo, ".github", "workflows")
    out = []
    for name in workflows():
        src, dst = os.path.join(SOURCE, name), os.path.join(target, name)
        if not os.path.isfile(dst):
            outcome = "installed"
        elif _read(src) == _read(dst):
            outcome = "unchanged"
        else:
            outcome = "updated" if force else "differs"
        if outcome in ("installed", "updated") and not dry_run:
            os.makedirs(target, exist_ok=True)
            shutil.copyfile(src, dst)
        out.append((name, outcome))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="install.py", description="Installs the jarvis-sdlc workflows in a GitHub repository.")
    p.add_argument("--repo", required=True, help="path of the code repository")
    p.add_argument("--force", action="store_true", help="overwrites a workflow that exists with other content")
    p.add_argument("--dry-run", action="store_true", help="shows what would be written, without writing")
    args = p.parse_args(argv)
    repo = os.path.abspath(args.repo)
    if not os.path.isdir(os.path.join(repo, ".git")) and not os.path.isfile(os.path.join(repo, ".git")):
        print(f"install: {repo} is not the root of a git repository", file=sys.stderr)
        return 2
    results = install(repo, args.force, args.dry_run)
    for name, outcome in results:
        print(f"{outcome:<10} .github/workflows/{name}" + (" (dry run)" if args.dry_run and outcome in ("installed", "updated") else ""))
    if any(o == "differs" for _, o in results):
        print("\nA workflow differs from the one of this version and was kept: compare it, then use --force to replace it.", file=sys.stderr)
    print("\nRepository variables (Settings > Secrets and variables > Actions > Variables):")
    for name, need, text in VARIABLES:
        print(f"  {name:<24} {need:<9} {text}")
    print("\nRepository secrets:")
    for name, need, text in SECRETS:
        print(f"  {name:<24} {need:<14} {text}")
    print("\nDetails and the order to configure everything: setups/github/README.md")
    return 1 if any(o == "differs" for _, o in results) else 0


if __name__ == "__main__":
    sys.exit(main())
