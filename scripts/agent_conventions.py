#!/usr/bin/env python3
"""
agent_conventions.py - extracts from an agent the conventions section for the jarvis-dev worker.

Execute (orchestrator and phase-batch-worker) does not need the whole definition of a specialist
agent in the payload of a task: only its '## Conventions for jarvis-dev tasks' section. This script
finds agents/**/<name>.md and prints only that section, preceded by the line
'# <name> - conventions for the worker', ready to go into the payload. Standard library only,
UTF-8 output. It works only on the markdown files of the agents.

Output (stdout):
  # <name> - conventions for the worker
  ## Conventions for jarvis-dev tasks
  ... (from the heading up to the next '## ' or the end of the file)

Without the section, it prints the 'description' of the front matter as a fallback (same title
line) and warns on stderr that the section is missing.

Usage:
  python3 <jarvis-root>/scripts/agent_conventions.py <agent-name> [--agents-dir DIR]

  Invoke it from the directory of the skill that ships this script (not from the project root).
  agent-name    The 'name' of the front matter (= file name without .md), e.g. postgres-dba.
  --agents-dir  Agents directory (default: <jarvis-root>/agents, the agents/ folder of the
                Jarvis IA plugin; agents/_templates/ is ignored).

Exit codes: 0 section printed, 1 agent without the section (fallback printed), 2 agent not
found or usage error.
"""

import argparse
import glob
import os
import re
import sys
import unicodedata

# Forces UTF-8 output (the Windows console defaults to cp1252 and corrupts accents).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

JARVIS_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # <jarvis-root>/scripts -> <jarvis-root>
DEFAULT_AGENTS_DIR = os.path.join(JARVIS_ROOT, "agents")
SECTION = "Conventions for jarvis-dev tasks"
SECTION_ALIASES = (SECTION,)  # English title only (the Portuguese title is no longer accepted since 1.24)
TEMPLATES_DIR = "_templates"


def normalize(text):
    """Lowercase, no accents, collapsed spaces - to compare titles."""
    nfkd = unicodedata.normalize("NFKD", text)
    no_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", no_accents).strip().lower()


def find_agent(name, agents_dir):
    """Path of <agents_dir>/**/<name>.md (ignores _templates/); None when it does not exist."""
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    matches = []
    for path in sorted(glob.glob(os.path.join(agents_dir, "**", name + ".md"), recursive=True)):
        rel_parts = os.path.relpath(path, agents_dir).split(os.sep)
        if os.path.isfile(path) and TEMPLATES_DIR not in rel_parts[:-1]:
            matches.append(path)
    return matches[0] if matches else None


def parse_frontmatter(lines):
    """(dict of the simple YAML front matter, index of the first line of the body). No front matter -> ({}, 0)."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    meta = {}
    for i in range(1, len(lines)):
        s = lines[i].strip()
        if s == "---":
            return meta, i + 1
        key, sep, value = s.partition(":")
        if sep and re.match(r"^[\w-]+$", key.strip()):
            meta[key.strip().lower()] = value.strip().strip("'\"")
    return {}, 0


def section(lines, name):
    """Lines of the '## name' section (from the heading up to the next '## ' / '# ' outside a code block, or EOF); None if missing."""
    target = normalize(name)
    start = None
    in_fence = False
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        m = re.match(r"^##\s+(.+?)\s*$", s)
        if not in_fence and m and normalize(m.group(1)) == target:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    in_fence = False
    for j in range(start + 1, len(lines)):
        s = lines[j].strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and re.match(r"^#{1,2}\s+\S", s):
            end = j
            break
    return lines[start:end]


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent_conventions.py", description=f"Prints the '## {SECTION}' section of an agent (agents/**/<name>.md) for the worker payload.")
    p.add_argument("name", help="agent name ('name' of the front matter = file without .md), e.g. postgres-dba")
    p.add_argument("--agents-dir", default=DEFAULT_AGENTS_DIR, help=f"agents directory (default: {DEFAULT_AGENTS_DIR})")
    args = p.parse_args(argv)

    name = args.name.strip()
    if name.lower().endswith(".md"):
        name = name[:-3]
    agents_dir = os.path.abspath(args.agents_dir)
    if not os.path.isdir(agents_dir):
        print(f"agent_conventions: agents directory not found: {agents_dir}", file=sys.stderr)
        return 2
    path = find_agent(name, agents_dir)
    if not path:
        print(f"agent_conventions: agent '{name}' not found in {agents_dir} (searched in **/{name}.md)", file=sys.stderr)
        return 2

    with open(path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    print(f"# {name} - conventions for the worker")
    body = next((b for b in (section(lines, s) for s in SECTION_ALIASES) if b is not None), None)
    if body is not None:
        print("\n".join(body).rstrip())
        return 0

    meta, _ = parse_frontmatter(lines)
    description = meta.get("description", "").replace("\\n", "\n").strip()
    print(description or f"(the front matter of {os.path.basename(path)} has no 'description')")
    print(
        f"agent_conventions: the agent '{name}' does not have the '## {SECTION}' section - "
        f"printing the description of the front matter as a fallback ({path})",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
