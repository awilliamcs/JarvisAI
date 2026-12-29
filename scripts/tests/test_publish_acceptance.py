#!/usr/bin/env python3
"""
publish_acceptance.py and the attachment / single-comment operations of jira_client.py.

Jira is a card in memory: no request leaves the machine.

Run: python3 scripts/tests/test_publish_acceptance.py -v   (standard library only)
"""

import io
import json
import os
import sys
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jira_client  # noqa: E402
import publish_acceptance as pa  # noqa: E402
import run_acceptance as ra  # noqa: E402
from test_run_acceptance import PNG, SECRET, Base  # noqa: E402

TOKEN = "jira-token-acme"


class Response:
    def __init__(self, payload):
        self._raw = b"" if payload is None else json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class FakeCard:
    """One card in memory: comments and attachments."""

    def __init__(self, refuse_edit=False):
        self.comments, self.attachments, self.calls, self.refuse_edit = [], [], [], refuse_edit

    def __call__(self, req, timeout=None):
        method, url = req.get_method(), req.full_url
        self.calls.append((method, url, req.get_header("Authorization"), dict(req.header_items())))
        if url.endswith("/attachments") and method == "POST":
            head, _, rest = req.data.partition(b"\r\n\r\n")
            name = head.decode("utf-8").split('filename="')[1].split('"')[0]
            self.attachments.append({"id": str(700 + len(self.attachments)), "filename": name,
                                     "size": len(rest), "created": "2026-12-29", "head": head.decode("utf-8")})
            return Response([self.attachments[-1]])
        if "fields=attachment" in url:
            return Response({"fields": {"attachment": self.attachments}})
        if "/comment/" in url and method == "PUT":
            if self.refuse_edit:
                raise urllib.error.HTTPError(url, 403, "Forbidden", {}, io.BytesIO(b"{}"))
            comment_id = url.rsplit("/", 1)[1]
            next(c for c in self.comments if c["id"] == comment_id)["body"] = json.loads(req.data)["body"]
            return Response({"id": comment_id})
        if "/comment" in url and method == "POST":
            self.comments.append({"id": str(900 + len(self.comments)), "author": {"displayName": "bot"},
                                  "created": "2026-12-29", "body": json.loads(req.data)["body"]})
            return Response({"id": self.comments[-1]["id"]})
        if "/comment" in url:
            return Response({"total": len(self.comments), "comments": self.comments})
        raise AssertionError(f"unexpected request: {method} {url}")

    def texts(self):
        return [jira_client.adf_text(c["body"]).strip() for c in self.comments]


class ClientTest(unittest.TestCase):
    def client(self, card):
        return jira_client.Client("https://acme.atlassian.net", "bot@acme.com", TOKEN, opener=card)

    def test_attach_sends_the_file_once(self):
        card = FakeCard()
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.path.basename(__file__))
        self.assertEqual(self.client(card).attach("NN-7", path, "report.html"), ("700", "attached"))
        post = next(c for c in card.calls if c[0] == "POST")
        self.assertTrue(post[1].endswith("/rest/api/3/issue/NN-7/attachments"))
        self.assertEqual(post[3]["X-atlassian-token"], "no-check")
        self.assertTrue(post[3]["Content-type"].startswith("multipart/form-data; boundary="))
        self.assertIn("Content-Type: text/html", card.attachments[0]["head"])
        self.assertEqual(self.client(card).attach("NN-7", path, "report.html"), ("700", "already"))
        self.assertEqual(len(card.attachments), 1)
        with self.assertRaises(jira_client.JiraError) as ctx:
            self.client(card).attach("NN-7", path + ".missing")
        self.assertEqual(ctx.exception.code, 2)

    def test_one_comment_per_marker(self):
        card = FakeCard()
        client = self.client(card)
        client.add_comment("NN-7", "someone else's note")
        self.assertEqual(client.upsert_comment("NN-7", "round 1 [m:x]", "[m:x]"), ("901", "created"))
        self.assertEqual(client.upsert_comment("NN-7", "round 2 [m:x]", "[m:x]"), ("901", "updated"))
        self.assertEqual(card.texts(), ["someone else's note", "round 2 [m:x]"])
        with self.assertRaises(jira_client.JiraError):
            client.upsert_comment("NN-7", "no marker here", "[m:x]")
        card.refuse_edit = True                                  # the comment of another account: a new one is created
        self.assertEqual(client.upsert_comment("NN-7", "round 3 [m:x]", "[m:x]")[1], "created")
        self.assertEqual(len(card.comments), 3)

    def test_cli(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = jira_client.main(["--company", "none", "attach", "NN-7", "--file", "x"])
        self.assertEqual(code, 2)


class PublishTest(Base):
    def setUp(self):
        super().setUp()
        with open(self.cfg, encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["companies"][0]["jira"] = {"base_url": "https://acme.atlassian.net", "email": "bot@acme.com", "token": TOKEN}
        cfg["companies"].append({"id": "other", "jira": {"base_url": "https://other.atlassian.net", "email": "bot@other.com", "token": "t-other"}})
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        self.card = FakeCard()

    def report(self, second="passed"):
        self.run_cmd("prepare")
        run_dir = self.run_dir()
        with open(os.path.join(run_dir, "evidence", "CT-01.http"), "w", encoding="utf-8") as f:
            f.write("HTTP/1.1 201")
        with open(os.path.join(run_dir, "evidence", "CT-02.png"), "wb") as f:
            f.write(PNG)
        with open(os.path.join(run_dir, "results.json"), "w", encoding="utf-8") as f:
            json.dump({"scenarios": [
                {"id": "CT-01", "status": "passed", "obtained": "201 with id 42", "evidence": ["evidence/CT-01.http"]},
                {"id": "CT-02", "status": second, "obtained": "order 42 on the first row", "evidence": ["evidence/CT-02.png"]}]}, f)
        self.run_cmd("report")
        return run_dir

    def publish(self, *extra, company="acme", card="NN-7"):
        argv = ["T-1", "--root", self.web, "--company", company] + (["--card", card] if card else []) + list(extra)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = pa.main(argv, opener=self.card)
        return code, out.getvalue()

    def test_dry_run_shows_the_draft_and_calls_nothing(self):
        run_dir = self.report()
        code, out = self.publish("--dry-run")
        self.assertEqual((code, out.splitlines()[-1]), (0, "result=DRY_RUN card=NN-7"))
        self.assertIn("Acceptance tests - NN-7: passed", out)
        self.assertIn("CT-01 [passed] Create an order with a valid payload", out)
        self.assertIn("obtained: 201 with id 42", out)
        self.assertIn("CT-03 [manual (to be run by a person)]", out)
        self.assertRegex(out, r"attachment  acceptance-NN-7-[0-9a-f]{8}-r1\.html <- ")
        self.assertEqual(self.card.calls, [])
        self.assertNotIn("published", ra.load_run(run_dir))
        self.assertNotIn(SECRET, out)
        self.assertNotIn(TOKEN, out)

    def test_publishes_the_report_and_one_comment_with_the_company_credentials(self):
        run_dir = self.report("failed")
        code, out = self.publish()
        self.assertEqual(code, 0, out)
        self.assertIn("result=PUBLISHED card=NN-7", out)
        self.assertTrue(all(c[1].startswith("https://acme.atlassian.net/") for c in self.card.calls))
        self.assertEqual(len(self.card.attachments), 1)
        self.assertRegex(self.card.attachments[0]["filename"], r"^acceptance-NN-7-[0-9a-f]{8}-r1\.html$")
        self.assertIn("NN-7: failed", self.card.texts()[0])
        self.assertIn(f"[{pa.MARKER}]", self.card.texts()[0])
        self.assertEqual(ra.load_run(run_dir)["published"]["comment_action"], "created")
        self.assertNotIn(TOKEN, out)

        self.report("passed")                                    # round 2: the same comment, a new attachment
        code, out = self.publish()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.card.comments), 1)
        self.assertIn("NN-7: passed", self.card.texts()[0])
        self.assertEqual([a["filename"][-8:] for a in self.card.attachments], ["-r1.html", "-r2.html"])
        self.publish()                                           # published again: nothing duplicated
        self.assertEqual((len(self.card.comments), len(self.card.attachments)), (1, 2))

    def test_personal_data_keeps_the_evidence_off_the_card(self):
        self.tests["defaults"] = {}                              # env_has_real not answered = true
        self.save_tests()
        self.report()
        code, out = self.publish()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.card.attachments, [])
        text = self.card.texts()[0]
        self.assertIn("CT-01 [passed] Create an order with a valid payload", text)
        self.assertNotIn("201 with id 42", text)
        self.assertIn("The evidence is not attached", text)

    def test_portuguese_follows_the_language(self):
        run_dir = self.report()
        results = ra.read_json(os.path.join(run_dir, "results.json"))
        results["language"] = "pt-BR"
        ra.write_json(os.path.join(run_dir, "results.json"), results)
        _, out = self.publish("--dry-run")
        self.assertIn("Testes de aceitação - NN-7: aprovado", out)
        self.assertIn("Relatório com as evidências em anexo", out)

    def test_nothing_to_publish(self):
        code, out = self.publish(card=None)                      # T-1 is not a card key
        self.assertEqual((code, out.splitlines()[-1]), (0, "result=SKIP"))
        code, out = self.publish()
        self.assertEqual((code, out.splitlines()[-1]), (1, "result=NO_RUN"))
        self.tests["defaults"]["publish"] = {"jira_comment": False}
        self.save_tests()
        self.report()
        code, out = self.publish()
        self.assertEqual((code, out.splitlines()[-1]), (0, "result=SKIP"))
        self.assertEqual(self.card.calls, [])

    def test_no_credentials_and_a_refusal_are_told_apart(self):
        self.report()
        with open(self.cfg, encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["companies"][0]["jira"]["token"] = ""
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        os.environ.pop("JIRA_API_TOKEN_ACME", None)
        code, out = self.publish()
        self.assertEqual((code, out.splitlines()[-1]), (2, "result=NO_CREDENTIALS"))
        self.assertEqual(self.card.calls, [])                    # never the credentials of the other company
        self.assertNotIn("t-other", out)


if __name__ == "__main__":
    unittest.main()
