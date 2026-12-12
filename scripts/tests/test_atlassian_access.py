#!/usr/bin/env python3
"""
Atlassian access: the MCP of the tool first, the REST API as the fallback (documents/atlassian-access.md).

Covers what is deterministic in the rule: `jarvis_company.py site` (the host an MCP is compared with) and the text of
the agents and skills that reach Jira or Confluence - each one points to the check, and none of them is cut off from
the MCP tools by a `tools` list.

Run: python3 scripts/tests/test_atlassian_access.py -v   (standard library only)
"""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(SCRIPTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)
import jarvis_company as jc  # noqa: E402

CHECK_DOC = "atlassian-access.md"
JIRA_AGENTS = ("agents/tools/jira-history.md", "agents/tools/jira-story.md", "agents/development/pre-refinement-dev.md",
               "agents/development/pre-refinement-qa.md", "agents/development/e2e-qa.md", "agents/design/design-feasibility.md")
SKILL_FILES = ("skills/jarvis/SKILL.md", "skills/jarvis-dev/SKILL.md", "skills/jarvis-dev/references/jira.md",
               "skills/jarvis-docs/SKILL.md", "skills/jarvis-docs/references/publishing.md")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class SiteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-site-")
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"companies": [{"id": "acme", "jira": {"base_url": "https://Acme.atlassian.net/wiki/"}},
                                     {"id": "beta"}]}, f)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = jc.main(["--config", self.cfg, *argv])
        return rc, out.getvalue(), err.getvalue()

    def test_host_forms(self):
        self.assertEqual(jc.site_host("https://Acme.atlassian.net/"), "acme.atlassian.net")
        self.assertEqual(jc.site_host("acme.atlassian.net/wiki"), "acme.atlassian.net")
        self.assertEqual(jc.site_host("https://jira.acme.com:8443/jira"), "jira.acme.com")
        self.assertEqual(jc.site_host(None), "")

    def test_site_prints_only_the_host(self):
        rc, out, _ = self.run_cli("site", "acme")
        self.assertEqual((rc, out), (0, "acme.atlassian.net\n"))

    def test_company_without_a_site_has_nothing_to_compare(self):
        rc, out, err = self.run_cli("site", "beta")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("nothing to compare", err)

    def test_resolve_shows_the_site(self):
        rc, out, _ = self.run_cli("resolve", "acme")
        self.assertEqual(rc, 0)
        self.assertRegex(out, r"(?m)^site\s+acme\.atlassian\.net ")


class RuleTextTest(unittest.TestCase):
    def test_every_jira_agent_points_to_the_check_and_can_see_the_mcp(self):
        for rel in JIRA_AGENTS:
            text = read(rel)
            front = text.split("---", 2)[1]
            self.assertIn(CHECK_DOC, text, rel)
            self.assertIn("jarvis_company.py site <id>", text, rel)
            # A `tools` list hides the MCP tools of the session from the agent: the rule would never apply.
            self.assertIsNone(re.search(r"(?m)^tools:", front), rel)

    def test_skills_point_to_the_check(self):
        for rel in SKILL_FILES:
            self.assertIn(CHECK_DOC, read(rel), rel)

    def test_the_check_is_documented_in_both_languages(self):
        for rel in ("documents/atlassian-access.md", "documents/pt-BR/atlassian-access.md"):
            text = read(rel)
            self.assertIn("jarvis_company.py site <id>", text, rel)
            self.assertIn("jarvis-sdlc", text, rel)


if __name__ == "__main__":
    unittest.main()
