#!/usr/bin/env python3
"""
bump_version.py - controls the Jarvis IA version.

The VERSION file (repository root) is the single source. This script writes the version to every place that cites it:
  - VERSION                              1.5
  - .claude-plugin/plugin.json           "version": "1.5.0" (the plugin manifest uses MAJOR.MINOR.PATCH)
  - skills/*/SKILL.md                    `metadata.version` in the frontmatter and the "**Versão:** 1.5" line of the body
  - README.md, README.pt-BR.md           the "**Version:** 1.5" / "**Versão:** 1.5" line at the top
  - CHANGELOG.md, CHANGELOG.pt-BR.md     creates the "## [<version>] - <date>" section if it does not exist yet, with a
                                         placeholder in the language of each file

Usage:
  python setups/bump_version.py               # shows the current version and checks that every place matches
  python setups/bump_version.py 1.6           # writes 1.6 to every place
  python setups/bump_version.py --check       # does not write; exits with 1 if any place differs from VERSION (for CI)
  python setups/bump_version.py 1.6 --skip-evals "<reason>"   # writes 1.6 without the evals gate

A new version is refused while a regression eval has no valid pass (scripts/evals_run.py gate): a change in a prompt
is released measured. Run the cases the change reached with `python scripts/evals_run.py run --stale`, then bump.
`--skip-evals "<reason>"` writes the version anyway and prints the reason; put it in the CHANGELOG.

After changing the version, reinstall: python setups/setup.py --non-interactive
Exit codes: 0 ok, 1 mismatch (with --check), 2 invalid version, 3 a regression eval has no valid pass.
"""

import argparse
import datetime
import json
import os
import re
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_FILE = os.path.join(ROOT, "VERSION")
PLUGIN_JSON = os.path.join(ROOT, ".claude-plugin", "plugin.json")
CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")
README = os.path.join(ROOT, "README.md")
READMES = (README, os.path.join(ROOT, "README.pt-BR.md"))
# Each CHANGELOG with the placeholder of the section that a new version opens, in the language of the file.
CHANGELOGS = (
    (CHANGELOG, "- (describe the changes of this version)"),
    (os.path.join(ROOT, "CHANGELOG.pt-BR.md"), "- (descreva as mudanças desta versão)"),
)
SKILLS_DIR = os.path.join(ROOT, "skills")
VERSION_RE = re.compile(r"^\d+\.\d+(\.\d+)?$")
META_RE = re.compile(r"(^metadata:\s*\n(?:[ \t]+.*\n)*?[ \t]+version:\s*)[\"']?[0-9][0-9A-Za-z.\-]*[\"']?", re.M)
BODY_RE = re.compile(r"(\*\*(?:Versão|Version):\*\* )[0-9][0-9A-Za-z.\-]*")


def semver(v):
    """1.5 -> 1.5.0 (plugin.json uses three parts)."""
    return v if v.count(".") == 2 else v + ".0"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def skill_files():
    for name in sorted(os.listdir(SKILLS_DIR)):
        path = os.path.join(SKILLS_DIR, name, "SKILL.md")
        if os.path.isfile(path):
            yield path


def current():
    try:
        return read(VERSION_FILE).strip()
    except OSError:
        return None


def check(v):
    """List of the mismatches against version v."""
    issues = []
    try:
        pv = json.loads(read(PLUGIN_JSON)).get("version")
        if pv != semver(v):
            issues.append(f".claude-plugin/plugin.json: version = {pv!r}, expected {semver(v)!r}")
    except (OSError, ValueError) as e:
        issues.append(f".claude-plugin/plugin.json: unreadable ({e})")
    for path in skill_files():
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        text = read(path)
        fm = text.split("\n---", 1)[0] + "\n"
        m = META_RE.search(fm)
        got = re.search(r"[0-9][0-9A-Za-z.\-]*", fm[m.end(1):]).group(0) if m else None
        if got != v:
            issues.append(f"{rel}: metadata.version = {got!r}, expected {v!r}")
        b = BODY_RE.search(text)
        if not b or not text[b.end(1):].startswith(v + "\n") and not text[b.end(1):].startswith(v + " "):
            issues.append(f"{rel}: line '**Version:** {v}' (or '**Versão:**') missing or different")
    for readme in READMES:
        if os.path.isfile(readme):
            b = BODY_RE.search(read(readme))
            if not b or not read(readme)[b.end(1):].startswith(v + " "):
                issues.append(f"{os.path.basename(readme)}: line '**Version:** {v}' (or '**Versão:**') missing or different")
    for changelog, _ in CHANGELOGS:
        if os.path.isfile(changelog) and f"## [{v}]" not in read(changelog):
            issues.append(f"{os.path.basename(changelog)}: no ## [{v}] section")
    return issues


def apply(v):
    write(VERSION_FILE, v + "\n")
    manifest = json.loads(read(PLUGIN_JSON))
    manifest["version"] = semver(v)
    write(PLUGIN_JSON, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    for path in skill_files():
        text = read(path)
        head, sep, rest = text.partition("\n---")
        if META_RE.search(head + "\n"):
            head = META_RE.sub(lambda m: m.group(1) + f'"{v}"', head + "\n", count=1)[:-1]
        rest = BODY_RE.sub(lambda m: m.group(1) + v, rest, count=1)
        write(path, head + sep + rest)
    for readme in READMES:
        if os.path.isfile(readme):
            write(readme, BODY_RE.sub(lambda m: m.group(1) + v, read(readme), count=1))
    for changelog, placeholder in CHANGELOGS:
        if not os.path.isfile(changelog):
            continue
        text = read(changelog)
        if f"## [{v}]" not in text:
            entry = f"## [{v}] - {datetime.date.today().isoformat()}\n\n{placeholder}\n\n"
            i = text.find("\n## [")
            text = text[:i + 1] + entry + text[i + 1:] if i >= 0 else text.rstrip("\n") + "\n\n" + entry
            write(changelog, text)


def evals_pending(root=ROOT):
    """Regression evals without a valid pass: ["<id> (<state>)"]. Empty when the repository has no evals/ folder."""
    if not os.path.isdir(os.path.join(root, "evals")):
        return []
    scripts = os.path.join(ROOT, "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import evals_run
    return [f"{case['id']} ({state})" for case, state in evals_run.gate_problems(evals_run.Layout(root))]


def main(argv=None):
    p = argparse.ArgumentParser(prog="bump_version.py", description="Jarvis IA version (single source: VERSION).")
    p.add_argument("version", nargs="?", help="new version (e.g. 1.6 or 1.6.1)")
    p.add_argument("--check", action="store_true", help="does not write; exits with 1 if any place differs from VERSION")
    p.add_argument("--skip-evals", metavar="REASON", default=None,
                   help="writes the version even with a regression eval without a valid pass; the reason is printed")
    args = p.parse_args(argv)
    if args.version:
        if not VERSION_RE.match(args.version):
            print(f"bump_version: invalid version: {args.version} (use MAJOR.MINOR or MAJOR.MINOR.PATCH)", file=sys.stderr)
            return 2
        if args.check:
            p.error("--check does not take a version")
        pending = evals_pending()
        if pending and not (args.skip_evals or "").strip():
            print(f"bump_version: {len(pending)} regression eval(s) without a valid pass: {', '.join(pending)}", file=sys.stderr)
            print("Run them: python scripts/evals_run.py run --stale   (or --skip-evals \"<reason>\")", file=sys.stderr)
            return 3
        if pending:
            print(f"evals gate skipped ({len(pending)} pending): {args.skip_evals.strip()}")
        apply(args.version)
        print(f"Jarvis IA {args.version}: written to VERSION, plugin.json ({semver(args.version)}), SKILL.md, the READMEs and the CHANGELOGs")
    v = current()
    if not v:
        print("bump_version: VERSION is missing", file=sys.stderr)
        return 1
    issues = check(v)
    if not args.version:
        print(f"Jarvis IA {v}")
    for i in issues:
        print(f"  mismatch: {i}")
    if issues:
        print("Fix with: python setups/bump_version.py " + v)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
