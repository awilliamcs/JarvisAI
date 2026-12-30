#!/usr/bin/env python3
"""
pr_settings.py - the settings of the pull request of one company, in one place.

The pull request is opened at the end of jarvis-dev (full and compact flows) and of jarvis-sdlc. Its settings come from,
in order of precedence (the first that says something wins):

  1. the company's pull request agent (`companies[].custom_agents.pull_request`) - its frontmatter (pr_agent.py): branch
     and targets (base, labels, reviewers, draft, title of each pull request);
  2. the company's `pr` block;
  3. the `sdlc.pr` block (the former place; still read, so no configuration stops working).

`effective_block(cfg, company_id)` returns the company's `sdlc` block with `pr` replaced by the merged one: the scripts
that already read `block["pr"]` (open_pr.py, ci_status.py, push_feature.py, sdlc_run.py) read the merged settings.

Account guardrails (git_guard.py keeps the merge rules; these keep the account):
  pr.account  the GitHub login the token must belong to - another login stops the flow (`result=WRONG_ACCOUNT`);
  pr.owners   the owners (organizations or users) of the company's repositories - a remote of another owner stops the
              push and the pull request (`result=WRONG_ACCOUNT`);
  the token is ONLY the company's (`pr.token`, the company's `github.token`, `JARVIS_GITHUB_TOKEN_<ID>`); the generic
  GITHUB_TOKEN / GH_TOKEN only on a CI runner (the token the runner gives to the repository it builds), and never the
  GitHub CLI's login.

Standard library only.
"""

import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

PR_KEYS = ("enabled", "base", "draft", "token", "account", "owners")
AGENT_KEY = "pull_request"   # companies[].custom_agents.pull_request


def _company(cfg, company_id):
    import card_ready
    for entry in (cfg.get("companies") or []) if isinstance(cfg, dict) else []:
        if isinstance(entry, dict) and card_ready.fold(entry.get("id")) == card_ready.fold(company_id):
            return entry
    return {}


def _base_dir(base_dir):
    if base_dir:
        return base_dir
    try:
        import jarvis_company
        path = jarvis_company.find_config(None)
        return os.path.dirname(path) if path else os.getcwd()
    except Exception:  # noqa: BLE001
        return os.getcwd()


def agent_path(cfg, company_id, base_dir=None):
    """Absolute path of the company's pull request agent, or None (same path rules of the other custom agents)."""
    entry = _company(cfg, company_id)
    agents = entry.get("custom_agents") if isinstance(entry.get("custom_agents"), dict) else {}
    raw = agents.get(AGENT_KEY)
    raw = raw.strip().strip('"') if isinstance(raw, str) else ""
    if not raw:
        return None
    path = os.path.expanduser(raw)
    if not os.path.isabs(path):
        path = os.path.join(_base_dir(base_dir), path)
    return os.path.normpath(os.path.abspath(path))


def agent(cfg, company_id, base_dir=None):
    """The company's pull request agent: None when there is none; else pr_agent.load() of it, with `errors` (a missing
    file is an error too - the agent's rules win over the configuration, so the flow never falls back to it in silence)."""
    path = agent_path(cfg, company_id, base_dir)
    if not path:
        return None
    import pr_agent
    if not os.path.isfile(path):
        return {"name": os.path.splitext(os.path.basename(path))[0], "path": path, "branch": None, "targets": [],
                "rules": "", "errors": [f"the pull request agent {path} does not exist"]}
    try:
        return pr_agent.load(path)
    except pr_agent.AgentError as e:
        return {"name": os.path.basename(path), "path": path, "branch": None, "targets": [], "rules": "", "errors": [str(e)]}


def agent_errors(block):
    """Errors of the pull request agent carried by an effective block ([] without an agent or when it is valid)."""
    pr = block.get("pr") if isinstance(block.get("pr"), dict) else {}
    a = pr.get("agent") if isinstance(pr.get("agent"), dict) else {}
    return list(a.get("errors") or [])


def owners_list(value):
    """`pr.owners` as a list of lowercase names (a string is one owner)."""
    if isinstance(value, str):
        value = [value]
    return [str(v).strip().lower() for v in (value or []) if str(v).strip()] if isinstance(value, (list, tuple)) else []


def merged_pr(cfg, company_id):
    """The merged `pr` settings of the company: `sdlc.pr` < the company's `pr` (a null value does not override)."""
    entry = _company(cfg, company_id)
    sdlc = entry.get("sdlc") if isinstance(entry.get("sdlc"), dict) else {}
    legacy = sdlc.get("pr") if isinstance(sdlc.get("pr"), dict) else {}
    own = entry.get("pr") if isinstance(entry.get("pr"), dict) else {}
    pr = {k: v for k, v in legacy.items()}
    for key, value in own.items():
        if value is not None and value != "":
            pr[key] = value
    if not str(pr.get("token") or "").strip():
        gh = entry.get("github") if isinstance(entry.get("github"), dict) else {}
        if str(gh.get("token") or "").strip():
            pr["token"] = str(gh["token"]).strip()
    pr["owners"] = owners_list(pr.get("owners"))
    pr["account"] = str(pr.get("account") or "").strip() or None
    return pr


def default_targets(pr):
    """The targets of the configuration: one, to `pr.base` (None = the remote's default branch), with `pr.draft`."""
    draft = pr.get("draft")
    return [{"base": str(pr.get("base") or "").strip() or None, "labels": [], "reviewers": [], "team_reviewers": [],
             "draft": True if draft is True else None, "title": None}]


def effective_block(cfg, company_id, base_dir=None):
    """The company's `sdlc` block (a copy) with `pr` = merged_pr and, above both, the pull request agent: its `branch`
    replaces `sdlc.branch`, its `targets` the configuration's. pr["targets"] is always the list of targets (one per pull
    request); pr["base"] / pr["draft"] mirror the first one, for the callers that know a single base. pr["agent"] =
    {name, path, errors} when the company has an agent."""
    entry = _company(cfg, company_id)
    block = copy.deepcopy(entry.get("sdlc")) if isinstance(entry.get("sdlc"), dict) else {}
    pr = merged_pr(cfg, company_id)
    found = agent(cfg, company_id, base_dir)
    targets = default_targets(pr)
    if found:
        pr["agent"] = {"name": found["name"], "path": found["path"], "errors": found["errors"]}
        if not found["errors"]:
            if found["branch"]:
                block["branch"] = found["branch"]
            if found["targets"]:
                targets = found["targets"]
    pr["targets"] = targets
    pr["base"] = targets[0]["base"]
    pr["draft"] = targets[0]["draft"]
    block["pr"] = pr
    return block


def branch_pattern(cfg, company_id, fallback=None, base_dir=None):
    """The feature's branch pattern: the agent's `branch`, else `fallback` (the caller's own setting)."""
    found = agent(cfg, company_id, base_dir)
    if found and not found["errors"] and found["branch"]:
        return found["branch"]
    return fallback
