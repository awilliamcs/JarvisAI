#!/usr/bin/env python3
"""
jarvis_version.py - version of Jarvis IA.

The single source is the VERSION file at the root of Jarvis (repository or installed copy: <base>/VERSION, one
level above this script's folder). Without it, the `metadata.version` of the front matter of skills/jarvis-dev/SKILL.md applies,
which setups/bump_version.py keeps equal to VERSION.

Usage:
  jarvis_version.py            # Jarvis IA 1.5
  jarvis_version.py --short    # 1.5
  jarvis_version.py --json     # {"version": "1.5", "source": "<file>"}

Exit code: 0 whenever the version was found; 1 when it was not (prints "unknown").
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))  # realpath: in the installation by junctions (~/.claude) it reaches the real base
BASE_DIR = os.path.dirname(HERE)  # <jarvis-root>/scripts -> <jarvis-root>
VERSION_FILE = os.path.join(BASE_DIR, "VERSION")
SKILL_MD = os.path.join(BASE_DIR, "skills", "jarvis-dev", "SKILL.md")
_META_RE = re.compile(r"^metadata:\s*\n(?:[ \t]+.*\n)*?[ \t]+version:\s*[\"']?([0-9][0-9A-Za-z.\-]*)", re.M)


def _from_version_file():
    try:
        with open(VERSION_FILE, encoding="utf-8") as f:
            value = f.read().strip()
        return (value, VERSION_FILE) if value else (None, None)
    except OSError:
        return None, None


def _from_skill_md():
    try:
        with open(SKILL_MD, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None, None
    m = _META_RE.search(text.split("\n---", 1)[0] + "\n")
    return (m.group(1), SKILL_MD) if m else (None, None)


def version_info():
    """(version, source file); (None, None) when no source answers."""
    value, source = _from_version_file()
    if not value:
        value, source = _from_skill_md()
    return value, source


def version():
    """The version (e.g. "1.5") or None."""
    return version_info()[0]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    value, source = version_info()
    if "--json" in argv:
        print(json.dumps({"version": value, "source": source}, ensure_ascii=False))
    elif "--short" in argv:
        print(value or "unknown")
    else:
        print(f"Jarvis IA {value or 'unknown'}")
    return 0 if value else 1


if __name__ == "__main__":
    sys.exit(main())
