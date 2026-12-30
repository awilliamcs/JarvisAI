#!/usr/bin/env python3
"""
Generates scripts/stats_dashboard.mock.html: the dashboard page (scripts/stats_dashboard.html) with sample data
embedded, to see the layout without running a skill.

The example is never edited by hand. It is the page itself plus two things the page does not have:
  - the sample data (scripts/tests/fixtures/dashboard_mock.json), in `window.JARVIS_MOCK`;
  - the simulation (scripts/tests/fixtures/dashboard_mock_sim.js): the "Simulate" button that steps through the
    sample data (`?sim=1` starts it with the page).

Usage:
    python setups/gen_dashboard_mock.py            # writes the example page
    python setups/gen_dashboard_mock.py --check    # exit 1 when the example on disk is not what the page generates

Standard library only.
"""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
PAGE = os.path.join(SCRIPTS, "stats_dashboard.html")
MOCK_PAGE = os.path.join(SCRIPTS, "stats_dashboard.mock.html")
DATA = os.path.join(SCRIPTS, "tests", "fixtures", "dashboard_mock.json")
SIMULATION = os.path.join(SCRIPTS, "tests", "fixtures", "dashboard_mock_sim.js")

DATA_SLOT = "<!-- JARVIS_MOCK -->"
TITLE = ("<title>Jarvis IA · Dashboard</title>", "<title>Jarvis IA · Dashboard (example)</title>")
SIMULATION_SLOT = "\n  setInterval(() => { if (!paused) render(); }, 1000);"
SIMULATION_MARKS = ("SIM_TEXT", "simTick", 'PARAMS.get("sim")')  # what only the example page may carry


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def _once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"gen_dashboard_mock: expected exactly one {old.strip()[:60]!r} in the page, found {text.count(old)}")
    return text.replace(old, new)


def generate():
    """The example page as text (LF line endings)."""
    page = _read(PAGE)
    data = json.dumps(json.loads(_read(DATA)), ensure_ascii=False).replace("</", "<\\/")
    page = _once(page, DATA_SLOT, f"<script>\nwindow.JARVIS_MOCK = {data};\n</script>")
    page = _once(page, TITLE[0], TITLE[1])
    return _once(page, SIMULATION_SLOT, _read(SIMULATION).rstrip("\n") + SIMULATION_SLOT)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true", help="do not write: exit 1 when the example on disk is out of date")
    args = p.parse_args(argv)
    text = generate()
    if args.check:
        if not os.path.exists(MOCK_PAGE) or _read(MOCK_PAGE) != text:
            print("gen_dashboard_mock: scripts/stats_dashboard.mock.html is out of date - run python setups/gen_dashboard_mock.py",
                  file=sys.stderr)
            return 1
        print("gen_dashboard_mock: the example page is up to date")
        return 0
    with open(MOCK_PAGE, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"gen_dashboard_mock: wrote {os.path.relpath(MOCK_PAGE, ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
