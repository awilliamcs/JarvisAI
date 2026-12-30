#!/usr/bin/env python3
"""
pr_agent.py - the company's pull request agent (`companies[].custom_agents.pull_request`).

Each company has its own rules for a pull request: the branch name, the target branches (QA, HML, PRD...), the labels
and reviewers of each target, which targets stay as drafts, the title and the text. When the company points to a pull
request agent, its rules WIN over the configuration (`pr`, `sdlc.pr`, `worktree.branch`, `sdlc.branch`) - pr_settings.py.
It never wins over the rules of Jarvis (git_guard.py): never merge, approve or turn on auto-merge, never commit, merge or
push into main/master.

The agent is a Markdown file. Its frontmatter carries what the scripts apply (a small YAML subset, standard library only):

  ---
  name: acme-pr
  branch: "feature/{key}"             # optional: the feature's branch, with {key}; never main/master
  targets:                            # optional: one pull request per target, all from the same branch
    - base: qa                        #   target branch (required)
      labels: [qa]                    #   labels of this pull request
    - { base: hml, labels: [hml], reviewers: [ana, acme/hml-team] }   # org/team = a team reviewer
    - base: main
      draft: true                     #   true = always a draft; false = ready at once; absent = a draft while the CI is not green
      title: "[PRD] {title}"          #   title template: {title} (heading of pull-request.md), {key}, {base}
  ---
  (the body: the rules of the text of the pull request - template, sections, language... -, which the writer follows
   instead of Jarvis's template, and which the agent itself checks after the text is written)

A single target can also be written at the top level (`base:`, `labels:`, `reviewers:`, `draft:`, `title:`).

Usage:
  python3 <jarvis-root>/scripts/pr_agent.py show <file.md> [--json]   # what the scripts read from the file (exit 4 = invalid)
"""

import json
import os
import re
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TARGET_KEYS = ("base", "labels", "reviewers", "draft", "title")
FRONT_RE = re.compile(r"\A\s*---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)


class AgentError(Exception):
    pass


# --------------------------------------------------------------------------- a small YAML subset

def _split_top(text, sep=","):
    """Splits on `sep` outside quotes, brackets and braces."""
    parts, depth, quote, cur = [], 0, None, ""
    for ch in text:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == sep and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def _strip_comment(line):
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def scalar(text):
    """A YAML scalar, flow list or flow mapping."""
    t = text.strip()
    if not t:
        return None
    if t[0] == "[" and t[-1] == "]":
        return [scalar(p) for p in _split_top(t[1:-1])]
    if t[0] == "{" and t[-1] == "}":
        out = {}
        for part in _split_top(t[1:-1]):
            key, sep, value = part.partition(":")
            if not sep:
                raise AgentError(f"'{part.strip()}' in a flow mapping has no ':'")
            out[key.strip().strip("\"'")] = scalar(value)
        return out
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        return t[1:-1]
    low = t.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", t):
        return int(t)
    return t


def _lines(text):
    out = []
    for raw in text.splitlines():
        line = _strip_comment(raw.replace("\t", "  "))
        if line.strip():
            out.append((len(line) - len(line.lstrip(" ")), line.strip()))
    return out


def _block(lines, i, indent):
    """Parses the block that starts at lines[i] with this indent: a mapping or a list. Returns (value, next i)."""
    if i < len(lines) and lines[i][1].startswith("- ") or (i < len(lines) and lines[i][1] == "-"):
        items = []
        while i < len(lines) and lines[i][0] == indent and (lines[i][1].startswith("- ") or lines[i][1] == "-"):
            rest = lines[i][1][1:].strip()
            i += 1
            if not rest:
                if i < len(lines) and lines[i][0] > indent:
                    value, i = _block(lines, i, lines[i][0])
                else:
                    value = None
                items.append(value)
                continue
            key, sep, value = rest.partition(":")
            if sep and not rest.startswith(("{", "[", "\"", "'")) and re.fullmatch(r"[\w.-]+", key.strip()):
                # "- key: value" starts a mapping; the next lines with a deeper indent continue it
                item = {}
                sub = indent + 2 + (len(rest) - len(rest.lstrip()))
                first = [(sub, rest)]
                j = i
                while j < len(lines) and lines[j][0] > indent:
                    first.append(lines[j])
                    j += 1
                value, used = _mapping(first, 0, first[0][0])
                if used < len(first):
                    raise AgentError(f"bad indentation at '{first[used][1]}'")
                item.update(value)
                items.append(item)
                i = j
            else:
                items.append(scalar(rest))
        return items, i
    return _mapping(lines, i, indent)


def _mapping(lines, i, indent):
    out = {}
    while i < len(lines) and lines[i][0] == indent:
        text = lines[i][1]
        if text.startswith("- "):
            raise AgentError(f"unexpected list item: '{text}'")
        key, sep, value = text.partition(":")
        if not sep:
            raise AgentError(f"'{text}' has no ':'")
        key = key.strip().strip("\"'")
        i += 1
        if value.strip():
            out[key] = scalar(value)
        elif i < len(lines) and lines[i][0] > indent:
            out[key], i = _block(lines, i, lines[i][0])
        elif i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
            out[key], i = _block(lines, i, indent)
        else:
            out[key] = None
    if i < len(lines) and lines[i][0] > indent:
        raise AgentError(f"bad indentation at '{lines[i][1]}'")
    return out, i


def parse_yaml(text):
    lines = _lines(text)
    if not lines:
        return {}
    value, i = _block(lines, 0, lines[0][0])
    if i < len(lines):
        raise AgentError(f"could not read from '{lines[i][1]}' on")
    if not isinstance(value, dict):
        raise AgentError("the frontmatter is not a mapping")
    return value


# --------------------------------------------------------------------------- the agent

def split(text):
    """(frontmatter text, body) of an agent file."""
    m = FRONT_RE.match(text or "")
    if not m:
        return "", (text or "").strip()
    return m.group(1), text[m.end():].strip()


def _str_list(value, what, errors):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or any(not isinstance(v, (str, int)) for v in value):
        errors.append(f"{what} must be a list of names")
        return []
    return [str(v).strip() for v in value if str(v).strip()]


def _target(raw, n, errors):
    if not isinstance(raw, dict):
        errors.append(f"target {n} is not a mapping (base, labels, reviewers, draft, title)")
        return None
    unknown = sorted(k for k in raw if k not in TARGET_KEYS)
    if unknown:
        errors.append(f"target {n}: unknown key(s) {', '.join(unknown)} (only {', '.join(TARGET_KEYS)})")
    base = str(raw.get("base") or "").strip()
    if not base:
        errors.append(f"target {n} has no base (the target branch)")
    people = _str_list(raw.get("reviewers"), f"target {n}: reviewers", errors)
    draft = raw.get("draft")
    if draft is not None and not isinstance(draft, bool):
        errors.append(f"target {n}: draft must be true or false")
        draft = None
    title = raw.get("title")
    if title is not None and not isinstance(title, str):
        errors.append(f"target {n}: title must be text")
        title = None
    return {"base": base, "labels": _str_list(raw.get("labels"), f"target {n}: labels", errors),
            "reviewers": [p for p in people if "/" not in p],
            "team_reviewers": [p.split("/", 1)[1] for p in people if "/" in p],
            "draft": draft, "title": (title or "").strip() or None}


def parse(text):
    """{"name", "branch", "targets", "rules", "errors"} of an agent's text."""
    front, body = split(text)
    errors = []
    try:
        data = parse_yaml(front)
    except AgentError as e:
        data, errors = {}, [f"frontmatter: {e}"]
    branch = str(data.get("branch") or "").strip() or None
    if branch:
        import git_guard
        if "{key}" not in branch:
            errors.append(f"branch '{branch}' has no {{key}}: every feature needs its own branch")
        elif git_guard.is_forbidden(branch.replace("{key}", "")) or git_guard.is_forbidden(branch):
            errors.append(f"branch '{branch}' is main/master: Jarvis never works on them")
    raw_targets = data.get("targets")
    if raw_targets is None and any(k in data for k in TARGET_KEYS):
        raw_targets = [{k: data.get(k) for k in TARGET_KEYS if k in data}]
    if raw_targets is not None and not isinstance(raw_targets, list):
        errors.append("targets must be a list")
        raw_targets = []
    targets = [t for t in (_target(r, n, errors) for n, r in enumerate(raw_targets or [], 1)) if t]
    bases = [t["base"] for t in targets if t["base"]]
    if len(set(bases)) != len(bases):
        errors.append("two targets with the same base: one pull request per target branch")
    if branch and any(b == branch for b in bases):
        errors.append("a target's base is the feature's own branch")
    return {"name": str(data.get("name") or "").strip() or None, "branch": branch, "targets": targets,
            "rules": body, "errors": errors}


def load(path):
    """parse() of the file at `path`, plus `path`. AgentError when it cannot be read."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    except OSError as e:
        raise AgentError(f"could not read the pull request agent {path}: {e}")
    agent = parse(text)
    agent["path"] = path
    if not agent["name"]:
        base = os.path.basename(path)
        agent["name"] = base[:-9] if base.lower().endswith(".agent.md") else os.path.splitext(base)[0]
    return agent


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog="pr_agent.py", description="The company's pull request agent.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("show", help="what the scripts read from an agent file")
    sp.add_argument("file")
    sp.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        agent = load(os.path.abspath(args.file))
    except AgentError as e:
        print(f"pr_agent: {e}", file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps({k: v for k, v in agent.items() if k != "rules"}, ensure_ascii=False, indent=2))
    else:
        print(f"agent   {agent['name']}  ({agent['path']})")
        print(f"branch  {agent['branch'] or '- (the configuration)'}")
        for t in agent["targets"] or []:
            print(f"target  {t['base']}  labels={','.join(t['labels']) or '-'}  reviewers="
                  f"{','.join(t['reviewers'] + ['team:' + x for x in t['team_reviewers']]) or '-'}  "
                  f"draft={'-' if t['draft'] is None else str(t['draft']).lower()}  title={t['title'] or '-'}")
        if not agent["targets"]:
            print("target  - (the configuration: pr.base)")
        for e in agent["errors"]:
            print(f"ERROR   {e}")
    return 4 if agent["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
