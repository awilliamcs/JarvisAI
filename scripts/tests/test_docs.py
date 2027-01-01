"""jarvis-docs: catalog, skeleton per language, gate, sync-plan, traceability, publication (Local and Confluence with a
fake HTTP server) and the `docs` profile of the statistics. Standard library only; nothing touches the network."""

import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import zlib
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.join(ROOT, "setups"))

import config_template as ct  # noqa: E402
import jarvis_docs as jd  # noqa: E402
import publish_docs as pd  # noqa: E402
import stats  # noqa: E402
import validate_docs as vd  # noqa: E402

_CACHE = {}


def setUpModule():
    # the capabilities the Confluence client learns (the fallback to the v1) go to a cache of this run, never ~/.jarvis
    _CACHE["dir"] = tempfile.mkdtemp()
    _CACHE["old"] = os.environ.get("JARVIS_ATLASSIAN_CACHE")
    os.environ["JARVIS_ATLASSIAN_CACHE"] = os.path.join(_CACHE["dir"], "atlassian.json")


def tearDownModule():
    if _CACHE.get("old") is None:
        os.environ.pop("JARVIS_ATLASSIAN_CACHE", None)
    else:
        os.environ["JARVIS_ATLASSIAN_CACHE"] = _CACHE["old"]
    shutil.rmtree(_CACHE["dir"], ignore_errors=True)


ENV_CLEAR =("JARVIS_DOCS_DIR", "JARVIS_COMPANY", "JARVIS_PROJECT", "JARVIS_PROJECTS_ROOT")


def run_main(fn, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = fn(argv)
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue(), err.getvalue()


def png(path):
    def ch(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                + ch(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + ch(b"IEND", b""))


def git(root, *args):
    subprocess.run(["git", "-C", root, *args], check=True, capture_output=True)


class DocsEnv(unittest.TestCase):
    """Temporary configuration (docs.dir = default), repository with git and one source file."""
    language = "en"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jdocs-")
        self.cfg = os.path.join(self.tmp, "jarvis.config.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"language": self.language, "docs": {"dir": None, "repo_copy": {"enabled": None, "path": None}},
                       "companies": []}, f)
        env = {k: "" for k in ENV_CLEAR}
        env["JARVIS_CONFIG"] = self.cfg
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        for k in ENV_CLEAR:
            os.environ.pop(k, None)
        self.repo = os.path.join(self.tmp, "shop")
        os.makedirs(os.path.join(self.repo, "src"))
        with open(os.path.join(self.repo, "src", "orders.py"), "w", encoding="utf-8") as f:
            f.write("def total(order):\n    if order.amount > 100:\n        return order.amount * 0.9\n    return order.amount\n")
        git(self.repo, "init", "-q")
        git(self.repo, "-c", "user.email=t@t", "-c", "user.name=t", "add", ".")
        git(self.repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "init")
        self.dp = jd.resolve(self.repo)

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fill(self, pkg_id, mode="as-is", service=None, ids_rows=None, extra=""):
        """Writes this run's version of a package with every section filled (evidence, a PNG, IDs)."""
        jd.start_run(self.dp, mode)
        pkg = jd.package(pkg_id, mode)
        path = jd.write_path(self.dp, pkg, service)
        text = jd.read(path)
        for s in pkg["sections"]:
            body = "Applies to the order total `src/orders.py:2-3`." if mode == "as-is" else "Design of the target."
            if s.get("diagram"):
                name = re.sub(r"[^a-z0-9]+", "-", s["name"][1].lower()).strip("-")
                png(os.path.join(os.path.dirname(path), "assets", name + ".png"))
                body += f"\n\n![{s['name'][1]}](assets/{name}.png)"
            if s.get("ids"):
                rows = (ids_rows or {}).get(s["ids"]) or [f"{s['ids']}-001"]
                body += "\n\n| ID | Item | Source |\n| --- | --- | --- |\n" + "\n".join(
                    f"| {i} | item {extra} | `src/orders.py:1` |" for i in rows)
            text = re.sub(r"<!-- fill: .*?-->", lambda m: body, text, count=1)
        jd.write_text(path, text)
        return path


class CatalogTest(unittest.TestCase):
    def test_catalog_is_consistent(self):
        cat = jd.catalog()
        ids = [p["id"] for p in cat["packages"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len({p["slug"] for p in cat["packages"]}), len(ids))
        self.assertEqual(len(jd.packages("as-is")), 12)
        self.assertEqual(len(jd.packages("to-be")), 10)
        agents = {os.path.splitext(f)[0] for _, _, fs in os.walk(os.path.join(ROOT, "agents")) for f in fs if f.endswith(".md")}
        for p in cat["packages"]:
            self.assertIn(p["mode"], jd.MODES)
            self.assertEqual(len(p["title"]), 2)
            for a in p["agents"]:
                self.assertIn(a, agents, f"{p['id']}: agent {a} does not exist")
            if p.get("follows"):
                self.assertTrue(p.get("plain"), f"{p['id']}: follows without plain")
                self.assertIn(p["follows"], ids)
            for s in p["sections"]:
                self.assertEqual(len(s["name"]), 2, f"{p['id']}: section without pt/en names")
                for f in s.get("fields") or []:
                    self.assertEqual(len(f), 2, f"{p['id']}: field without pt/en labels")
                self.assertTrue(s.get("hint"), f"{p['id']}: section {s['name'][1]} without hint")
                if s.get("ids"):
                    self.assertRegex(s["ids"], r"^[A-Z]{2,4}$")
        self.assertTrue(all(p.get("service") for p in cat["packages"] if p["id"].startswith("S")))

    def test_skill_and_agents_cite_existing_packages(self):
        with open(os.path.join(ROOT, "skills", "jarvis-docs", "references", "stages.md"), encoding="utf-8") as f:
            text = f.read()
        for p in jd.catalog()["packages"]:
            self.assertIn(f"| {p['id']} |", text, f"stages.md does not list {p['id']}")


class SkeletonLanguageTest(DocsEnv):
    def test_english_by_default_and_portuguese_structure_for_pt(self):
        en = jd.skeleton(jd.package("D4"), "en", "shop")
        self.assertIn("## Business rules", en)
        self.assertIn("language: en", en)
        pt = jd.skeleton(jd.package("D4"), "pt-BR", "shop")
        self.assertIn("## Regras de negócio", pt)
        self.assertIn("# Catálogo de regras de negócio - shop", pt)
        self.assertEqual(self.dp.language, "en")

    def test_paths_versions_and_docs_dir_default(self):
        self.assertEqual(jd.docs_settings()["dir"], os.path.join(self.tmp, "docs"))
        run = jd.start_run(self.dp, "as-is")
        self.assertEqual(run["n"], 1)
        p = jd.write_path(self.dp, jd.package("D1"))
        self.assertTrue(p.endswith(os.path.join("shop", "as-is", "architecture_v1.md")), p)
        self.assertTrue(os.path.isdir(os.path.join(os.path.dirname(p), "assets")))
        jd.finish_run(self.dp, "as-is")
        jd.start_run(self.dp, "as-is")
        p2 = jd.write_path(self.dp, jd.package("D1"))
        self.assertTrue(p2.endswith("architecture_v2.md"))
        self.assertEqual(jd.read(p), jd.read(p2))  # the new version starts as a copy of the latest one
        self.assertFalse(os.path.exists(os.path.join(self.repo, "docs")))  # nothing in the repository


class GateTest(DocsEnv):
    def gate(self, *extra):
        return run_main(vd.main, ["as-is", "--root", self.repo, *extra])

    def test_skeleton_fails_and_filled_document_passes(self):
        jd.start_run(self.dp, "as-is")
        jd.write_path(self.dp, jd.package("D4"))
        rc, out, _ = self.gate("--package", "D4")
        self.assertEqual(rc, 1)
        self.assertIn("marker", out)
        self.fill("D4", ids_rows={"BR": ["BR-001", "BR-002"]})
        rc, out, _ = self.gate("--package", "D4")
        self.assertEqual(rc, 0, out)
        rc, out, _ = self.gate("--package", "D4", "--approved")
        self.assertEqual(rc, 1)
        rc, out, _ = run_main(jd.main, ["approve", "D4", "--mode", "as-is", "--by", "tester", "--root", self.repo])
        self.assertEqual(rc, 0, out)
        rc, out, _ = self.gate("--package", "D4", "--approved")
        self.assertEqual(rc, 0, out)

    def test_evidence_that_does_not_exist_and_duplicated_ids_fail(self):
        path = self.fill("D4", ids_rows={"BR": ["BR-001", "BR-001"]})
        rc, out, _ = self.gate("--package", "D4")
        self.assertEqual(rc, 1)
        self.assertIn("duplicated IDs", out)
        self.fill("D4")
        jd.write_text(path, jd.read(path).replace("`src/orders.py:2-3`", "`src/orders.py:40`", 1))
        rc, out, _ = self.gate("--package", "D4")
        self.assertEqual(rc, 1)
        self.assertIn("the file has 4 line(s)", out)

    def test_missing_diagram_and_na_because(self):
        path = self.fill("D6")
        text = re.sub(r"\n\n!\[[^\]]*\]\(assets/state-machines\.png\)", "", jd.read(path))
        jd.write_text(path, text)
        rc, out, _ = self.gate("--package", "D6")
        self.assertEqual(rc, 1)
        self.assertIn("without a diagram", out)
        secs = text.split("## State machines", 1)
        jd.write_text(path, secs[0] + "## State machines\n\nN/A because no entity has a status.\n")
        rc, out, _ = self.gate("--package", "D6")
        self.assertEqual(rc, 0, out)

    def test_coverage_finds_undocumented_routes(self):
        with open(os.path.join(self.repo, "src", "api.py"), "w", encoding="utf-8") as f:
            f.write("from flask import Flask\napp = Flask(__name__)\n\n@app.route('/orders/export')\ndef export():\n    return ''\n")
        self.fill("D4")
        rc, out, _ = self.gate("--coverage")
        self.assertEqual(rc, 0, out)
        self.assertIn("/orders/export", out)
        rc, out, _ = self.gate("--coverage", "--strict-coverage")
        self.assertEqual(rc, 1)


class SyncAndTraceTest(DocsEnv):
    def test_sync_plan_detects_cited_and_categorized_changes(self):
        self.fill("D4")
        self.fill("D7")
        jd.stamp(self.dp, jd.package("D4"))
        jd.stamp(self.dp, jd.package("D7"))
        plan, _ = jd.sync_plan(self.dp, "as-is")
        self.assertEqual(plan, {})
        with open(os.path.join(self.repo, "src", "orders.py"), "a", encoding="utf-8") as f:
            f.write("# changed\n")
        os.makedirs(os.path.join(self.repo, "migrations"))
        with open(os.path.join(self.repo, "migrations", "002_add_status.sql"), "w", encoding="utf-8") as f:
            f.write("ALTER TABLE orders ADD status int;\n")
        plan, _ = jd.sync_plan(self.dp, "as-is")
        self.assertIn("cited file changed", plan["business-rules"]["reasons"])
        self.assertIn("migrations/002_add_status.sql", plan["data"]["files"])

    def test_trace_counts_as_is_ids_cited_in_to_be(self):
        self.fill("D4", ids_rows={"BR": ["BR-001", "BR-002"]})
        path = self.fill("T2", mode="to-be")
        jd.write_text(path, jd.read(path) + "\nCovers BR-001.\n")
        data = jd.trace(self.dp)
        cov = {m["id"]: m["covered_by"] for m in data["matrix"]}
        self.assertEqual(cov["BR-001"], ["T2"])
        self.assertEqual(cov["BR-002"], [])
        md = jd.trace_md(data, "en")
        self.assertIn("Coverage: 1/", md)
        self.assertIn("Cobertura", jd.trace_md(data, "pt-BR"))


RULE_EN = """#### {rid} - Discount on large orders

**What the rule says:** an order above 100 gets 10% off its total.
**Why it exists:** Inferred: to reward large purchases.
**When it applies:** when the order total is calculated.
**What happens when it is not met:** the order keeps its full price.
**Example:** an order of 150 pays 135; an order of 80 pays 80 (illustrative values).
**Status:** in force.
"""

RULE_PT = """#### {rid} - Desconto em pedidos grandes

**O que diz a regra:** um pedido acima de 100 tem 10% de desconto no total.
**Por que existe:** Inferência: premiar compras grandes.
**Quando se aplica:** no cálculo do total do pedido.
**O que acontece quando não é atendida:** o pedido fica com o preço cheio.
**Exemplo:** um pedido de 150 paga 135; um de 80 paga 80 (valores ilustrativos).
**Situação:** vigente.
"""


class PlainGuideTest(DocsEnv):
    """D12 - Business rules guide: plain business language, every live BR of D4 explained, the labels of each block."""

    def guide(self, rules, block=RULE_EN, extra=""):
        jd.start_run(self.dp, "as-is")
        pkg = jd.package("D12")
        path = jd.write_path(self.dp, pkg)
        bodies = ["For business readers.\n\n| Term | Meaning |\n| --- | --- |\n| Order | A purchase |",
                  "A customer places an order; BR-001 applies to its total." + extra,
                  "### Orders\n\n" + "\n".join(block.format(rid=r) for r in rules),
                  "N/A because the guide has no calculation besides the discount.",
                  "None found."]
        text = jd.skeleton(pkg, self.dp.language, self.dp.project)  # rewritten from the skeleton on every call
        for b in bodies:
            text = re.sub(r"<!-- fill: .*?-->", lambda m: b, text, count=1)
        jd.write_text(path, text)
        return path

    def gate(self, *extra):
        return run_main(vd.main, ["as-is", "--root", self.repo, "--package", "D12", *extra])

    def test_skeleton_says_plain_language(self):
        sk = jd.skeleton(jd.package("D12"), "pt-BR", "shop")
        self.assertIn("# Guia de regras de negócio - shop", sk)
        self.assertIn("## Regras explicadas", sk)
        self.assertIn("plain business language", sk)
        self.assertNotIn("path:line` evidence", sk)

    def test_every_live_rule_explained_and_nothing_invented(self):
        d4 = self.fill("D4", ids_rows={"BR": ["BR-001", "BR-002", "BR-003"]})
        jd.write_text(d4, jd.read(d4).replace("| BR-003 | item  |", "| BR-003 | item removed (merged into BR-001) |"))
        self.guide(["BR-001", "BR-002"])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 0, out)  # BR-003 is marked removed in D4
        self.guide(["BR-001"])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertIn("1 BR of D4 not explained", out)
        self.assertIn("BR-002", out)
        self.guide(["BR-001", "BR-002", "BR-009"])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertIn("explains BR-009, not defined in D4", out)

    def test_labels_of_each_block(self):
        self.fill("D4", ids_rows={"BR": ["BR-001"]})
        self.guide(["BR-001"], block=RULE_EN.replace("**Example:**", "For instance:"))
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertIn("BR-001 without **Example**", out)

    def test_technical_content_is_refused(self):
        self.fill("D4", ids_rows={"BR": ["BR-001"]})
        for bad, kind in (("See `src/orders.py:2`.", "inline code"), ("The field order_total is checked.", "identifier"),
                          ("Called by POST /orders.", "route"), ("It answers HTTP 400.", "HTTP status code"),
                          ("Implemented in src/orders.py.", "file path"), ("\n\n```\nx = 1\n```", "code block")):
            self.guide(["BR-001"], extra=" " + bad)
            rc, out, _ = self.gate()
            self.assertEqual(rc, 1, bad)
            self.assertIn(f"{kind} in a plain-language document", out)

    def test_portuguese_structure_and_missing_d4_is_a_warning(self):
        with open(self.cfg, encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["language"] = "pt-BR"
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        self.dp = jd.resolve(self.repo)
        self.guide(["BR-001"], block=RULE_PT)
        rc, out, _ = self.gate()
        self.assertEqual(rc, 0, out)
        self.assertIn("D4 (Catálogo de regras de negócio) does not exist", out)
        self.fill("D4", ids_rows={"BR": ["BR-001"]})
        rc, out, _ = self.gate()
        self.assertEqual(rc, 0, out)

    def test_trace_and_unique_ids_ignore_the_guide(self):
        self.fill("D4", ids_rows={"BR": ["BR-001"]})
        self.guide(["BR-001"], extra="\n\n| BR-001 | Discount on large orders |\n| --- | --- |")
        rc, out, _ = run_main(vd.main, ["as-is", "--root", self.repo])
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ID BR-001 defined in", out)
        self.assertEqual({m["id"]: m["defined_in"] for m in jd.trace(self.dp)["matrix"]}["BR-001"], "D4")

    def test_guide_is_stale_when_d4_changes_or_is_restamped(self):
        self.fill("D4", ids_rows={"BR": ["BR-001"]})
        self.guide(["BR-001"])
        jd.stamp(self.dp, jd.package("D4"))
        jd.stamp(self.dp, jd.package("D12"))
        self.assertEqual(jd.sync_plan(self.dp, "as-is")[0], {})
        with open(os.path.join(self.repo, "src", "orders.py"), "a", encoding="utf-8") as f:
            f.write("# changed\n")
        plan, _ = jd.sync_plan(self.dp, "as-is")
        self.assertIn("D4 (business-rules) affected", plan["business-rules-guide"]["reasons"])
        git(self.repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "change")
        src = os.path.join(self.dp.mode_dir("as-is"), jd.SOURCES_FILE)
        with open(src, encoding="utf-8") as f:
            data = json.load(f)
        data["business-rules-guide"]["stamped_at"] = "2000-01-01T00:00:00+00:00"
        with open(src, "w", encoding="utf-8") as f:
            json.dump(data, f)
        jd.stamp(self.dp, jd.package("D4"))
        plan, _ = jd.sync_plan(self.dp, "as-is")
        self.assertIn("D4 (business-rules) updated after this document", plan["business-rules-guide"]["reasons"])


class PinnedCommitTest(DocsEnv):
    """A checkout that does not contain the documented commit: detected (status/start), and a run pinned to that commit
    stamps it, hashes the cited files there and the gate checks the evidence there."""

    def diverge(self):
        """Documents D4 at the first commit, then checks out an unrelated branch where src/orders.py has 1 line."""
        self.fill("D4")
        jd.stamp(self.dp, jd.package("D4"))
        jd.finish_run(self.dp, "as-is")
        self.documented = jd.git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "checkout", "-q", "--orphan", "side")
        git(self.repo, "rm", "-rqf", ".")
        os.makedirs(os.path.join(self.repo, "src"), exist_ok=True)
        with open(os.path.join(self.repo, "src", "orders.py"), "w", encoding="utf-8") as f:
            f.write("total = 0\n")
        git(self.repo, "add", ".")
        git(self.repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "side")

    def test_divergence_is_reported(self):
        self.diverge()
        d = jd.divergence(self.dp, "as-is")
        self.assertEqual(d["documented"], self.documented)
        self.assertEqual((d["branch"], d["ahead"], d["behind"]), ("side", 1, 1))
        rc, out, _ = run_main(jd.main, ["status", "--mode", "as-is", "--root", self.repo])
        self.assertIn("does not contain the documented commit", out)
        rc, out, _ = run_main(jd.main, ["start", "--mode", "as-is", "--root", self.repo])
        self.assertIn("WARNING: the checkout (side", out)

    def test_pinned_run_stamps_hashes_and_checks_the_documented_commit(self):
        self.diverge()
        rc, out, _ = run_main(vd.main, ["as-is", "--root", self.repo, "--package", "D4"])
        self.assertEqual(rc, 1)  # the checkout has 1 line: the evidence of the documented code fails there
        self.assertIn("the file has 1 line(s)", out)
        rc, out, err = run_main(jd.main, ["start", "--mode", "as-is", "--commit", self.documented[:9], "--root", self.repo])
        self.assertEqual(rc, 0, err)
        self.assertIn("PINNED", out)
        self.assertEqual(jd.pinned_commit(self.dp, "as-is"), self.documented)
        rc, out, _ = run_main(vd.main, ["as-is", "--root", self.repo, "--package", "D4"])
        self.assertEqual(rc, 0, out)
        self.assertIn("evidence checked at the pinned commit", out)
        jd.write_path(self.dp, jd.package("D4"))
        jd.stamp(self.dp, jd.package("D4"))
        fm = jd.front_matter(jd.read(jd.latest_path(self.dp, jd.package("D4"))))
        self.assertEqual(fm["source_commit"], self.documented)  # not the HEAD of the checkout
        rec = json.load(open(os.path.join(self.dp.mode_dir("as-is"), jd.SOURCES_FILE), encoding="utf-8"))["business-rules"]
        blob = jd.git_blob(self.repo, self.documented, "src/orders.py")
        self.assertEqual(rec["files"]["src/orders.py"], jd.sha1_bytes(blob, norm=True))
        self.assertTrue(rec["pinned"])
        with self.assertRaises(jd.DocsError):
            jd.start_run(self.dp, "as-is", jd.git(self.repo, "rev-parse", "HEAD"))  # pinned to another commit
        with self.assertRaises(jd.DocsError):
            jd.resolve_commit(self.repo, "nope")

    def test_hashes_ignore_line_endings(self):
        self.assertEqual(jd.sha1_bytes(b"a\r\nb\r\n", norm=True), jd.sha1_bytes(b"a\nb\n", norm=True))
        self.assertNotEqual(jd.sha1_bytes(b"a\r\nb", norm=False), jd.sha1_bytes(b"a\nb", norm=False))


class ConverterTest(unittest.TestCase):
    def test_storage_format(self):
        md = ("---\npackage: D4\n---\n# Title\n\n<!-- note -->\nText **bold** and `code <x>` [site](https://x.io).\n\n"
              "| ID | Rule |\n| --- | --- |\n| BR-001 | a \\| b |\n\n```cs\nvar a = 1 < 2;\n```\n\n- one\n  - nested\n1. first\n\n"
              "![C4](assets/c4.png)\n\n[contract](assets/openapi.yaml)\n")
        xml, att = pd.to_storage(md, "/tmp/doc")
        self.assertNotIn("package: D4", xml)
        self.assertNotIn("note", xml)
        self.assertIn("<h1>Title</h1>", xml)
        self.assertIn("<strong>bold</strong>", xml)
        self.assertIn("<code>code &lt;x&gt;</code>", xml)
        self.assertIn('<a href="https://x.io">site</a>', xml)
        self.assertIn("<td>a | b</td>", xml)
        self.assertIn('<ac:parameter ac:name="language">csharp</ac:parameter>', xml)
        self.assertIn("<![CDATA[var a = 1 < 2;]]>", xml)
        self.assertIn("<ul><li>one<ul><li>nested</li></ul></li></ul>", xml)
        self.assertIn('<ri:attachment ri:filename="c4.png" />', xml)
        self.assertIn('<ri:attachment ri:filename="openapi.yaml" />', xml)
        self.assertEqual([os.path.basename(a) for a in att], ["c4.png", "openapi.yaml"])

    def test_parent_forms(self):
        self.assertEqual(pd.parse_parent("https://a.atlassian.net/wiki/spaces/ENG/pages/42/T"), ("ENG", "42", []))
        self.assertEqual(pd.parse_parent("https://a.atlassian.net/wiki/spaces/ENG/overview"), ("ENG", None, []))
        self.assertEqual(pd.parse_parent("ENG/Arch/Legacy"), ("ENG", None, ["Arch", "Legacy"]))
        with self.assertRaises(pd.PublishError):
            pd.parse_parent("")


class FakeConfluence:
    """Minimal in-memory Confluence REST v1 (the calls publish_docs makes): a Cloud site still without the v2, whose
    v2 routes answer 404 with an HTML page - the client falls back to the v1."""

    def __init__(self):
        self.pages = {"100": {"id": "100", "title": "Home", "version": {"number": 1}, "space": {"key": "ENG"}}}
        self.calls = []
        self.attachments = []

    def __call__(self, req, timeout=None):
        u = urllib.parse.urlparse(req.full_url)
        m = req.get_method()
        if "/wiki/api/v2" in u.path:
            self.calls.append((m, "v2:" + u.path.split("/wiki/api/v2")[1]))
            raise urllib.error.HTTPError(req.full_url, 404, "not found", {}, io.BytesIO(b"<html>Not Found</html>"))
        path = u.path.split("/wiki/rest/api")[1]
        q = dict(urllib.parse.parse_qsl(u.query))
        self.calls.append((m, path))
        if m == "GET" and path == "/space":
            out = {"results": [{"key": "ENG"}]}
        elif m == "GET" and path.endswith("/child/attachment"):
            out = {"results": []}
        elif m == "GET" and path.startswith("/space/"):
            out = {"key": "ENG", "homepage": {"id": "100"}}
        elif m == "GET" and path == "/content":
            out = {"results": [p for p in self.pages.values() if p["title"] == q["title"]]}
        elif m == "GET" and path.endswith("/child/page"):
            pid = path.split("/")[2]
            out = {"results": [p for p in self.pages.values() if p.get("parent") == pid]}
        elif m == "GET":
            out = self.pages.get(path.split("/")[2])
            if out is None:
                raise urllib.error.HTTPError(req.full_url, 404, "not found", {}, io.BytesIO(b""))
        elif path.endswith("/child/attachment"):
            if req.headers.get("X-atlassian-token") != "nocheck":
                raise urllib.error.HTTPError(req.full_url, 403, "xsrf", {}, io.BytesIO(b""))
            self.attachments.append(path)
            out = {"results": [{}]}
        elif m == "POST":
            b = json.loads(req.data)
            pid = str(200 + len(self.pages))
            self.pages[pid] = {"id": pid, "title": b["title"], "version": {"number": 1},
                               "parent": (b.get("ancestors") or [{}])[0].get("id"), "body": b["body"]["storage"]["value"],
                               "_links": {"webui": f"/spaces/ENG/pages/{pid}"}}
            out = self.pages[pid]
        else:
            b = json.loads(req.data)
            p = self.pages[b["id"]]
            p.update(title=b["title"], body=b["body"]["storage"]["value"])
            p["version"]["number"] = b["version"]["number"]
            out = p
        return _Resp(json.dumps(out).encode())


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class PublishTest(DocsEnv):
    def test_only_approved_local_and_repo_copy(self):
        self.fill("D4")
        with self.assertRaises(pd.PublishError):
            pd.publish_local(self.dp, "as-is")
        run_main(jd.main, ["approve", "all", "--mode", "as-is", "--by", "t", "--root", self.repo])
        dest, docs, drafts = pd.publish_local(self.dp, "as-is")
        self.assertTrue(os.path.isfile(os.path.join(dest, "business-rules.md")))
        self.assertIn("| D4 |", jd.read(os.path.join(dest, "index.md")))
        self.assertEqual(drafts, [])
        out, n = jd.copy_to_repo(self.dp, "as-is", "docs")
        self.assertEqual(n, 1)
        self.assertTrue(os.path.isfile(os.path.join(self.repo, "docs", "as-is", "business-rules.md")))

    def test_confluence_creates_then_skips_unchanged_then_updates(self):
        self.fill("D6")
        run_main(jd.main, ["approve", "all", "--mode", "as-is", "--by", "t", "--root", self.repo])
        fake = FakeConfluence()
        cf = pd.Confluence("https://acme.atlassian.net/wiki", "e@acme", "tok", opener=fake)
        log = []
        tp, res, _ = pd.publish_confluence(self.dp, "as-is", "ENG/Architecture", create_path=True, client=cf, log=log.append)
        titles = {p["title"] for p in fake.pages.values()}
        self.assertIn("Architecture", titles)
        self.assertIn("shop - As-Is Documentation", titles)
        self.assertIn("shop - As-Is - Flows and states", titles)
        self.assertEqual(len(fake.attachments), 2)  # the two PNG diagrams of D6
        page = fake.pages[res[0][2]["id"]]
        self.assertEqual(page["parent"], tp["id"])
        self.assertIn("<ri:attachment", page["body"])
        fake.calls.clear()
        pd.publish_confluence(self.dp, "as-is", "ENG/Architecture", client=cf, log=log.append)
        self.assertFalse([c for c in fake.calls if c[0] in ("POST", "PUT")], fake.calls)  # idempotent
        path = jd.latest_path(self.dp, jd.package("D6"))
        jd.write_text(path, jd.read(path) + "\nOne more line.\n")
        pd.publish_confluence(self.dp, "as-is", "ENG/Architecture", client=cf, log=log.append)
        self.assertEqual(page["version"]["number"], 3)  # created (1), filled after the attachments (2), updated (3)

    def test_confluence_dry_run_only_reads(self):
        self.fill("D4")
        run_main(jd.main, ["approve", "all", "--mode", "as-is", "--by", "t", "--root", self.repo])
        fake = FakeConfluence()
        cf = pd.Confluence("https://acme.atlassian.net", "e@acme", "tok", opener=fake)
        log = []
        pd.publish_confluence(self.dp, "as-is", "ENG/Architecture", create_path=True, dry_run=True, client=cf, log=log.append)
        self.assertFalse([c for c in fake.calls if c[0] != "GET"], fake.calls)
        self.assertTrue(any("create path page `Architecture`" in ln for ln in log), log)
        self.assertFalse(os.path.exists(os.path.join(self.dp.mode_dir("as-is"), pd.PUBLISH_FILE)))

    def test_confluence_requires_company_credentials(self):
        self.fill("D4")
        run_main(jd.main, ["approve", "all", "--mode", "as-is", "--by", "t", "--root", self.repo])
        with self.assertRaises(pd.PublishError) as ctx:
            pd.publish_confluence(self.dp, "as-is", "ENG", company=None)
        self.assertIn("--company", str(ctx.exception))

    def test_mcp_plan_and_record_share_the_record_of_the_rest_path(self):
        self.fill("D6")
        run_main(jd.main, ["approve", "all", "--mode", "as-is", "--by", "t", "--root", self.repo])
        site = "https://acme.atlassian.net/wiki/"
        path, plan, _ = pd.confluence_plan(self.dp, "as-is", "ENG", 100, site=site, parent="ENG")
        self.assertEqual(plan["site"], "https://acme.atlassian.net")
        self.assertEqual([(e["key"], e["parent"], e["action"]) for e in plan["pages"]],
                         [("topic", "base", "create"), ("flows", "topic", "create")])
        doc = plan["pages"][1]
        self.assertEqual(len(doc["attachments"]), 2)
        self.assertIn("<ri:attachment", jd.read(doc["storage_file"]))
        self.assertTrue(os.path.isfile(plan["pages"][0]["markdown_file"]))
        with self.assertRaises(pd.PublishError):  # a page without an id: nothing is written
            pd.confluence_record(self.dp, "as-is", {"topic": {"id": "200"}})
        self.assertFalse(os.path.exists(os.path.join(self.dp.mode_dir("as-is"), pd.PUBLISH_FILE)))
        tp, new = pd.confluence_record(self.dp, "as-is", {"topic": {"id": 200, "url": "https://x/t"}, "flows": "201"})
        self.assertEqual((tp["id"], tp["url"], sorted(new)), ("200", "https://x/t", ["flows", "topic"]))
        _, plan, _ = pd.confluence_plan(self.dp, "as-is", "ENG", 100, site=site)
        self.assertEqual([e["action"] for e in plan["pages"]], ["unchanged", "unchanged"])
        self.assertEqual(plan["pages"][1]["page_id"], "201")
        # The REST path finds the pages the MCP published and has nothing to send.
        fake = FakeConfluence()
        fake.pages["200"] = {"id": "200", "title": "t", "version": {"number": 1}}
        fake.pages["201"] = {"id": "201", "title": "d", "version": {"number": 1}}
        cf = pd.Confluence(site, "e@acme", "tok", opener=fake)
        pd.publish_confluence(self.dp, "as-is", "ENG", client=cf, log=lambda *_: None)
        self.assertFalse([c for c in fake.calls if c[0] in ("POST", "PUT")], fake.calls)
        doc_path = jd.latest_path(self.dp, jd.package("D6"))
        jd.write_text(doc_path, jd.read(doc_path) + "\nOne more line.\n")
        _, plan, _ = pd.confluence_plan(self.dp, "as-is", "ENG", 100, site=site)
        self.assertEqual([e["action"] for e in plan["pages"]], ["unchanged", "update"])
        pd.confluence_record(self.dp, "as-is", {"flows": {"id": "201"}})
        rec = jd._read_json(os.path.join(self.dp.mode_dir("as-is"), pd.PUBLISH_FILE), {})["confluence"]
        self.assertEqual(rec["https://acme.atlassian.net|ENG"]["via"], "mcp")

    def test_mcp_plan_needs_the_site_and_the_resolved_parent(self):
        self.fill("D4")
        run_main(jd.main, ["approve", "all", "--mode", "as-is", "--by", "t", "--root", self.repo])
        with self.assertRaises(pd.PublishError) as ctx:
            pd.confluence_plan(self.dp, "as-is", "ENG", "100")
        self.assertIn("--site", str(ctx.exception))
        with self.assertRaises(pd.PublishError):
            pd.confluence_plan(self.dp, "as-is", "ENG", None, site="https://acme.atlassian.net")

    def test_attach_through_the_rest_api(self):
        fake = FakeConfluence()
        cf = pd.Confluence("https://acme.atlassian.net", "e@acme", "tok", opener=fake)
        f = os.path.join(self.repo, "diagram.png")
        with open(f, "wb") as fh:
            fh.write(b"png")
        self.assertEqual(pd.attach_files("100", [f], None, client=cf), 1)
        self.assertEqual(fake.attachments, ["/content/100/child/attachment"])
        with self.assertRaises(pd.PublishError):
            pd.attach_files("100", [f + ".missing"], None, client=cf)


class TasksTest(DocsEnv):
    """Tasks stage: one task per document of the run, in the waves; `path --write` and `stamp` check its boxes and the
    dashboard (stats.py, `docs` profile) reads the state from them."""

    def setUp(self):
        super().setUp()
        self.art = os.path.join(self.tmp, "artifacts")
        os.environ["JARVIS_ARTIFACTS_DIR"] = self.art
        self.dp = jd.resolve(self.repo)

    def plan_dir(self, mode="as-is"):
        return os.path.join(self.art, "shop", "Plan", f"docs-{mode}")

    def test_tasks_in_waves_and_boxes_follow_the_documents(self):
        jd.start_run(self.dp, "as-is")
        path, ids = jd.write_tasks(self.dp, "as-is")
        self.assertEqual(path, os.path.join(self.plan_dir(), "tasks_v1.md"))
        self.assertEqual(ids[0], "D2")  # Discovery is the first wave
        self.assertEqual(ids[-4:], ["D4", "D5", "D6", "D12"])  # the guide explains D4 with D5/D6: last wave
        self.assertEqual(len(ids), 12)
        tasks = stats.doc_task_list(os.path.join(self.art, "shop"), "docs-as-is")
        self.assertEqual([t["id"] for t in tasks], ids)
        self.assertTrue(all(t["status"] == "pending" for t in tasks))
        self.assertEqual(tasks[0]["phase"], "Phase 1 - Discovery")
        self.assertEqual(stats.count_tasks(os.path.join(self.art, "shop"), "docs-as-is", "docs"), 12)
        self.assertEqual(tasks[-1]["id"], "D12")
        self.assertTrue(tasks[-1]["phase"].startswith("Phase 4"), tasks[-1]["phase"])
        self.assertIsNone(stats.count_tasks(os.path.join(self.art, "shop"), "docs-as-is"))  # T[N] parser unchanged

        pkg = jd.package("D2", "as-is")
        jd.write_path(self.dp, pkg)
        st = {t["id"]: t["status"] for t in stats.doc_task_list(os.path.join(self.art, "shop"), "docs-as-is")}
        self.assertEqual(st["D2"], "running")
        self.fill("D2")
        jd.stamp(self.dp, pkg)
        jd.write_path(self.dp, jd.package("D1", "as-is"))
        st = {t["id"]: t["status"] for t in stats.doc_task_list(os.path.join(self.art, "shop"), "docs-as-is")}
        self.assertEqual((st["D2"], st["D1"], st["D3"]), ("done", "running", "pending"))

        # re-running `tasks` (another selection) keeps what was already done
        _, ids = jd.write_tasks(self.dp, "as-is", "D1,D2")
        self.assertEqual(ids, ["D2", "D1"])
        st = {t["id"]: t["status"] for t in stats.doc_task_list(os.path.join(self.art, "shop"), "docs-as-is")}
        self.assertEqual(st, {"D2": "done", "D1": "running"})

    def test_services_and_portuguese(self):
        self.dp.language = "pt-BR"
        jd.start_run(self.dp, "to-be")
        with self.assertRaises(jd.DocsError):
            jd.write_tasks(self.dp, "to-be", "S1")  # per service without --service
        _, ids = jd.write_tasks(self.dp, "to-be", "T1,S1,S2,T8", ["Orders", "billing"])
        self.assertEqual(ids, ["T1", "S1-orders", "S1-billing", "S2-orders", "S2-billing", "T8"])
        text = jd.read(os.path.join(self.plan_dir("to-be"), "tasks_v1.md"))
        self.assertIn("### Fase 1: Alvo", text)
        self.assertIn("Concluída quando:", text)
        tasks = stats.doc_task_list(os.path.join(self.art, "shop"), "docs-to-be")
        self.assertEqual([t["id"] for t in tasks], ids)
        jd.write_path(self.dp, jd.package("S1", "to-be"), "Orders")
        st = {t["id"]: t["status"] for t in stats.doc_task_list(os.path.join(self.art, "shop"), "docs-to-be")}
        self.assertEqual((st["S1-orders"], st["S1-billing"]), ("running", "pending"))

    def test_without_tasks_file_nothing_breaks(self):
        jd.start_run(self.dp, "as-is")
        pkg = jd.package("D1", "as-is")
        self.assertTrue(os.path.isfile(jd.write_path(self.dp, pkg)))
        self.assertFalse(jd.check_task(self.dp, pkg, None, jd.BOX_STAMPED))

    def test_cli(self):
        rc, out, _ = run_main(jd.main, ["start", "--mode", "as-is", "--root", self.repo])
        self.assertEqual(rc, 0)
        rc, out, err = run_main(jd.main, ["tasks", "--mode", "as-is", "--packages", "D2,D7", "--root", self.repo])
        self.assertEqual(rc, 0, err)
        self.assertIn("2 task(s) - one per document: D2, D7", out)
        with open(os.path.join(self.plan_dir(), "docs.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["dir"], self.dp.mode_dir("as-is"))  # pointer for the dashboard


class DocsArtifactsTest(DocsEnv):
    """Dashboard "Artifacts" list of a jarvis-docs run: the documents and attachments of the documentation directory
    (served from there, `root: docs`), plus the run's tasks and statistics - never the jarvis-dev files."""

    plan_dir = TasksTest.plan_dir

    def setUp(self):
        super().setUp()
        self.art = os.path.join(self.tmp, "artifacts")
        os.environ["JARVIS_ARTIFACTS_DIR"] = self.art
        self.dp = jd.resolve(self.repo)
        self.pd = os.path.join(self.art, "shop")
        jd.start_run(self.dp, "as-is")
        self.fill("D1")
        self.fill("D4")
        jd.write_tasks(self.dp, "as-is", "D1,D4")
        os.makedirs(os.path.join(self.pd, "Constitution"), exist_ok=True)
        with open(os.path.join(self.pd, "Constitution", "guidelines.md"), "w", encoding="utf-8") as f:
            f.write("# g\n")
        with open(os.path.join(self.dp.assets("as-is"), "openapi.yaml"), "w", encoding="utf-8") as f:
            f.write("openapi: 3.0.0\n")

    def test_documents_attachments_and_run_files(self):
        arts = stats.list_artifacts(self.pd, "docs-as-is", "docs", None, "shop")
        docs = [a for a in arts if a["group"] == "Documents"]
        self.assertEqual([a["name"] for a in docs], ["D1 · As-Is Architecture v1", "D4 · Business rules catalog v1"])
        self.assertTrue(all(a["root"] == "docs" and not a["file"].startswith("/") for a in docs))
        self.assertEqual(docs[0]["file"], "architecture_v1.md")
        att = {a["name"] for a in arts if a["group"] == "Diagrams and attachments"}
        self.assertIn("openapi.yaml", att)
        self.assertTrue(any(n.endswith(".png") for n in att))
        self.assertTrue(any(a["file"] == "Plan/docs-as-is/tasks_v1.md" and not a.get("root") for a in arts))
        self.assertFalse(any("Constitution" in a["file"] for a in arts))  # jarvis-dev files are not part of the run
        # the jarvis-dev list is unchanged
        self.assertTrue(any("Constitution" in a["file"] for a in stats.list_artifacts(self.pd, "docs-as-is")))

    def test_without_pointer_resolved_from_the_configuration(self):
        os.remove(os.path.join(self.plan_dir(), "docs.json"))  # run opened before the pointer existed
        d, _ = stats.docs_location(self.pd, "docs-as-is", None, "shop")
        self.assertEqual(os.path.normcase(d), os.path.normcase(self.dp.mode_dir("as-is")))
        self.assertEqual(stats.docs_location(self.pd, "NN-1234"), (None, None))  # not a jarvis-docs run

    def test_server_serves_only_inside_the_documentation_directory(self):
        import stats_dashboard as sd
        d = self.dp.mode_dir("as-is")
        png_name = next(n for n in os.listdir(os.path.join(d, "assets")) if n.endswith(".png"))
        self.assertTrue(sd.resolve_artifact(d, "architecture_v1.md", sd.DOCS_ARTIFACT_EXT))
        self.assertTrue(sd.resolve_artifact(d, "assets/" + png_name, sd.DOCS_ARTIFACT_EXT))
        self.assertTrue(sd.resolve_artifact(d, "assets/openapi.yaml", sd.DOCS_ARTIFACT_EXT))
        self.assertIsNone(sd.resolve_artifact(d, "assets/" + png_name))  # default (artifacts root): text only
        self.assertIsNone(sd.resolve_artifact(d, "../../../jarvis.config.json", sd.DOCS_ARTIFACT_EXT))
        self.assertIsNone(sd.resolve_artifact(d, "runs.json.exe", sd.DOCS_ARTIFACT_EXT))
        self.assertIsNone(sd.resolve_artifact(None, "architecture_v1.md", sd.DOCS_ARTIFACT_EXT))
        self.assertEqual(sd.ARTIFACT_TYPES[".png"], "image/png")


class ConfigAndStatsTest(unittest.TestCase):
    def test_template_has_docs_block(self):
        t = ct.template()
        self.assertEqual(t["docs"], {"dir": None, "repo_copy": {"enabled": None, "path": None}})
        with open(os.path.join(ROOT, "setups", "jarvis.config.example.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["docs"], t["docs"])

    def test_docs_profile(self):
        self.assertEqual(stats.normalize_profile("documentação"), "docs")
        self.assertEqual(stats.normalize_profile("Docs"), "docs")
        self.assertEqual(stats.normalize_stage("generation"), "execute")
        self.assertEqual(stats.normalize_stage("publicação"), "resume")
        self.assertEqual(stats.PROFILE_STAGE_NAMES["docs"]["constitution"], "Scope")
        # Specify and Plan do not exist in the flow (hidden, not N/A); Tasks is a real stage; Verification is its own
        self.assertEqual(stats.PROFILE_NA["docs"], frozenset({"specify", "plan"}))
        self.assertEqual(stats.PROFILE_HIDDEN["docs"], frozenset({"specify", "plan"}))
        self.assertNotIn("tasks", stats.PROFILE_NA["docs"])
        self.assertEqual(stats.agent_stage("codebase-cartographer"), "execute")
        self.assertEqual(stats._public_key("verifier", "docs"), "verifier")
        self.assertEqual(stats._public_key("verifier"), "execute")
        tl = stats.Timeline(None, "docs")
        self.assertEqual(tl._next_after("constitution"), "tasks")
        self.assertEqual(tl._next_after("execute"), "verifier")
        self.assertEqual(stats.Timeline(None, "full")._next_after("execute"), "validation")
        self.assertTrue(stats.SKILL_PROMPT_RE.match("/jarvis-docs as-is"))
        self.assertTrue(stats.SKILL_NAME_RE.search("jarvis:jarvis-docs"))


if __name__ == "__main__":
    unittest.main()
