#!/usr/bin/env python3
"""
pr_settings.py - the settings of the pull request of one company, in one place.

The pull request is opened at the end of jarvis-dev (full and compact flows) and of jarvis-sdlc. Its settings come from,
in order of precedence (the first that says something wins):

  1. the company's pull request agent (`companies[].custom_agents.pull_request`) - its frontmatter (L4);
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


def _company(cfg, company_id):
    import card_ready
    for entry in (cfg.get("companies") or []) if isinstance(cfg, dict) else []:
        if isinstance(entry, dict) and card_ready.fold(entry.get("id")) == card_ready.fold(company_id):
            return entry
    return {}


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


def effective_block(cfg, company_id):
    """The company's `sdlc` block (a copy) with `pr` = merged_pr."""
    entry = _company(cfg, company_id)
    block = copy.deepcopy(entry.get("sdlc")) if isinstance(entry.get("sdlc"), dict) else {}
    block["pr"] = merged_pr(cfg, company_id)
    return block
