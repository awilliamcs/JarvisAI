"""The compatibility layer with the Atlassian APIs (atlassian_compat.py) and the clients that use it: jira_client.py
(Cloud v3 and Server / Data Center v2) and the Confluence of publish_docs.py (Cloud v2, Server / Data Center v1) - one
class per cell of the compatibility matrix, with a fake site (opener) that answers like the real one."""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import atlassian_compat as ac  # noqa: E402
import jarvis_company as jc  # noqa: E402
import jira_client  # noqa: E402
import publish_docs as pd  # noqa: E402

TOKEN = "tok-SECRET-123"


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(url, code, body=b""):
    return urllib.error.HTTPError(url, code, "err", {}, io.BytesIO(body if isinstance(body, bytes) else body.encode()))


class Site:
    """A fake Atlassian site: routes (method, path regex) -> handler(req, match, query, body) returning a JSON-able
    value, or raising an HTTPError. Records every call as (method, path, Authorization, body)."""

    def __init__(self):
        self.routes, self.calls = [], []

    def on(self, method, pattern, handler):
        self.routes.append((method, re.compile("^" + pattern + "$"), handler))
        return self

    def paths(self, method=None):
        return [c[1] for c in self.calls if method is None or c[0] == method]

    def __call__(self, req, timeout=None):
        u = urllib.parse.urlparse(req.full_url)
        method = req.get_method()
        raw = req.data
        body = None
        if raw and (req.get_header("Content-type") or "").startswith("application/json"):
            body = json.loads(raw.decode("utf-8"))
        self.calls.append((method, u.path, req.get_header("Authorization"), body if body is not None else raw))
        query = dict(urllib.parse.parse_qsl(u.query))
        for m, rx, handler in self.routes:
            match = rx.match(u.path)
            if m == method and match:
                out = handler(req, match, query, body)
                return Resp(b"" if out is None else json.dumps(out).encode("utf-8"))
        raise http_error(req.full_url, 404, b"<html><body>Not Found</body></html>")


class CacheIsolated(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cache = os.path.join(self.tmp, "cache", "atlassian.json")
        self.env = mock.patch.dict(os.environ, {"JARVIS_ATLASSIAN_CACHE": self.cache})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cache_text(self):
        with open(self.cache, encoding="utf-8") as f:
            return f.read()


def issue_payload(key="NN-1", description=None):
    return {"key": key, "fields": {"summary": "Limite", "status": {"name": "To Do", "id": "1"}, "issuetype": {"name": "Story"},
                                   "labels": [], "description": description,
                                   "assignee": {"displayName": "Ana", "accountId": "acc-1", "name": "ana"}}}


# =========================================================================== Jira Cloud (v3)

class JiraCloudV3Test(CacheIsolated):
    def site(self):
        s = Site()
        s.on("GET", r"/rest/api/3/issue/NN-1", lambda *a: issue_payload(description=jira_client.to_adf("linha 1\nlinha 2")))
        s.on("GET", r"/rest/api/3/issue/NN-404", lambda req, *a: (_ for _ in ()).throw(
            http_error(req.full_url, 404, b'{"errorMessages":["Issue does not exist or you do not have permission to see it."]}')))
        s.on("POST", r"/rest/api/3/issue", lambda *a: {"key": "NN-9", "id": "10009"})
        pages = {None: ({"issues": [{"key": "NN-1", "fields": {"summary": "a"}}], "nextPageToken": "p2"}),
                 "p2": ({"issues": [{"key": "NN-2", "fields": {"summary": "b"}}], "isLast": True})}
        s.on("POST", r"/rest/api/3/search/jql", lambda req, m, q, body: pages[body.get("nextPageToken")])
        return s

    def client(self, site):
        return jira_client.Client("https://acme.atlassian.net", "bot@acme.com", TOKEN, opener=site)

    def test_v3_paths_adf_and_basic_auth_without_any_detection_call(self):
        site = self.site()
        c = self.client(site)
        issue = c.get_issue("NN-1")
        self.assertEqual(issue["description"], "linha 1\nlinha 2")
        self.assertEqual(issue["assignee_id"], "acc-1")
        self.assertEqual(site.paths(), ["/rest/api/3/issue/NN-1"])  # no serverInfo: the host says Cloud
        self.assertTrue(site.calls[0][2].startswith("Basic "))
        self.assertEqual(c.caps["source"], "host")
        self.assertFalse(os.path.exists(self.cache))

    def test_create_with_markdown_description_in_adf_and_epic_as_parent(self):
        site = self.site()
        created = self.client(site).create_issue("nn", "Exportar", "Task", "# Título\n\n- um\n- dois", ["csv"], epic="nn-5")
        self.assertEqual(created["key"], "NN-9")
        fields = site.calls[-1][3]["fields"]
        self.assertEqual(fields["parent"], {"key": "NN-5"})
        self.assertEqual(fields["project"], {"key": "NN"})
        self.assertEqual(fields["description"]["type"], "doc")
        self.assertEqual([n["type"] for n in fields["description"]["content"]], ["heading", "bulletList"])

    def test_search_jql_follows_next_page_token(self):
        site = self.site()
        keys = [i["key"] for i in self.client(site).search("project = NN")]
        self.assertEqual(keys, ["NN-1", "NN-2"])
        self.assertEqual(site.paths("POST"), ["/rest/api/3/search/jql"] * 2)

    def test_a_missing_card_is_an_error_and_not_a_reason_to_detect_again(self):
        site = self.site()
        with self.assertRaises(jira_client.JiraError) as ctx:
            self.client(site).get_issue("NN-404")
        self.assertNotIsInstance(ctx.exception, jira_client.JiraRouteGone)
        self.assertIn("404", str(ctx.exception))
        self.assertNotIn("/rest/api/2/serverInfo", site.paths())

    def test_epic_link_field_when_jira_refuses_the_parent(self):
        site = Site()

        def create(req, m, q, body):
            if "parent" in body["fields"]:
                raise http_error(req.full_url, 400, b'{"errors":{"parent":"Field cannot be set"}}')
            return {"key": "NN-10", "id": "1"}
        site.on("POST", r"/rest/api/3/issue", create)
        site.on("GET", r"/rest/api/3/field", lambda *a: [{"id": "customfield_10014", "name": "Epic Link",
                                                           "schema": {"custom": "com.pyxis.greenhopper.jira:gh-epic-link"}}])
        self.client(site).create_issue("NN", "x", epic="NN-5")
        self.assertEqual(site.calls[-1][3]["fields"]["customfield_10014"], "NN-5")
        self.assertNotIn("parent", site.calls[-1][3]["fields"])

    def test_link_blocks_is_read_back_and_kept_when_jira_shows_it_as_asked(self):
        site, links = Site(), []
        site.on("GET", r"/rest/api/3/issue/NN-1", lambda *a: {"fields": {"issuelinks": list(links)}})

        def post(req, m, q, body):
            links.append({"id": "77", "type": {"name": "Blocks", "outward": "blocks", "inward": "is blocked by"},
                          "outwardIssue": {"key": body["outwardIssue"]["key"]}})
        site.on("POST", r"/rest/api/3/issueLink", post)
        c = self.client(site)
        self.assertEqual(c.link("NN-1", "NN-2"), ("77", "linked"))
        self.assertEqual(c.link("NN-1", "NN-2"), ("77", "already"))
        self.assertEqual(site.paths("POST"), ["/rest/api/3/issueLink"])

    def test_link_that_came_out_reversed_is_removed_and_created_the_other_way(self):
        site, links = Site(), []
        site.on("GET", r"/rest/api/3/issue/NN-1", lambda *a: {"fields": {"issuelinks": list(links)}})
        counter = iter(["80", "81"])

        def post(req, m, q, body):  # this site stores inwardIssue as the one that "blocks"
            lid = next(counter)
            if body["inwardIssue"]["key"] == "NN-1":
                links.append({"id": lid, "type": {"name": "Blocks", "outward": "blocks"}, "inwardIssue": {"key": "NN-2"}})
            else:
                links.append({"id": lid, "type": {"name": "Blocks", "outward": "blocks"}, "outwardIssue": {"key": "NN-2"}})
        site.on("POST", r"/rest/api/3/issueLink", post)
        site.on("DELETE", r"/rest/api/3/issueLink/(\d+)", lambda req, m, *a: links.remove(next(x for x in links if x["id"] == m.group(1))))
        links.append({"id": "5", "type": {"name": "Blocks", "outward": "blocks"}, "inwardIssue": {"key": "NN-2"}})  # NN-2 blocks NN-1, kept
        self.assertEqual(self.client(site).link("NN-1", "NN-2", "blocks"), ("81", "corrected"))
        self.assertEqual(site.paths("DELETE"), ["/rest/api/3/issueLink/80"])  # never the link that already existed
        self.assertEqual({x["id"] for x in links}, {"5", "81"})


class JiraCloudSearchFallbackTest(CacheIsolated):
    def test_search_jql_404_falls_back_to_search_with_start_at_and_is_remembered(self):
        site = Site()
        site.on("POST", r"/rest/api/3/search", lambda req, m, q, body: {
            "total": 3, "issues": [{"key": f"NN-{body['startAt'] + i + 1}", "fields": {}} for i in range(2 if body["startAt"] == 0 else 1)]})
        c = jira_client.Client("https://acme.atlassian.net", "bot@acme.com", TOKEN, opener=site)
        self.assertEqual([i["key"] for i in c.search("project = NN")], ["NN-1", "NN-2", "NN-3"])
        self.assertEqual(site.paths("POST"), ["/rest/api/3/search/jql", "/rest/api/3/search", "/rest/api/3/search"])
        self.assertEqual(c.caps["search"], "legacy")
        again = jira_client.Client("https://acme.atlassian.net", "bot@acme.com", TOKEN, opener=site)
        site.calls.clear()
        again.search("project = NN", limit=1)
        self.assertEqual(site.paths("POST"), ["/rest/api/3/search"])  # learned: no new try of /search/jql
        self.assertNotIn(TOKEN, self.cache_text())
        self.assertNotIn("bot@acme.com", self.cache_text())


# =========================================================================== Jira Server / Data Center (v2)

class JiraDataCenterV2Test(CacheIsolated):
    BASE = "https://jira.acme.local/jira"

    def site(self):
        s = Site()
        s.on("GET", r"/jira/rest/api/2/serverInfo", lambda *a: {"deploymentType": "DataCenter", "versionNumbers": [9, 12, 2]})
        s.on("GET", r"/jira/rest/api/2/issue/NN-1", lambda req, m, q, b: (
            {"key": "NN-1", "changelog": {"histories": [{"id": "9", "author": {"displayName": "Ana", "name": "ana"},
                                                         "created": "2026-12-01T10:00:00.000-0300",
                                                         "items": [{"field": "status", "fromString": "To Do", "toString": "Done"}]}]}}
            if q.get("expand") == "changelog" else issue_payload(description="h1. Título\n* um")))
        s.on("POST", r"/jira/rest/api/2/issue/NN-1/comment", lambda *a: {"id": "300"})
        s.on("POST", r"/jira/rest/api/2/issue", lambda *a: {"key": "NN-11", "id": "11"})
        s.on("GET", r"/jira/rest/api/2/field", lambda *a: [{"id": "customfield_10100", "name": "Epic Link",
                                                             "schema": {"custom": "com.pyxis.greenhopper.jira:gh-epic-link"}}])
        s.on("POST", r"/jira/rest/api/2/search", lambda *a: {"total": 1, "issues": [{"key": "NN-1", "fields": {"summary": "a"}}]})
        s.on("GET", r"/jira/rest/api/2/myself", lambda *a: {"name": "bot", "displayName": "Bot"})
        s.on("GET", r"/jira/rest/api/2/user/search", lambda req, m, q, b: [{"name": "ana", "emailAddress": q["username"]}])
        return s

    def test_detects_data_center_and_uses_v2_bearer_and_wiki_markup(self):
        site = self.site()
        c = jira_client.Client(self.BASE, "", TOKEN, opener=site)  # personal access token: no e-mail
        issue = c.get_issue("NN-1")
        self.assertEqual(issue["description"], "h1. Título\n* um")
        self.assertEqual(issue["assignee_id"], "acc-1")
        self.assertEqual(site.paths()[:2], ["/jira/rest/api/2/serverInfo", "/jira/rest/api/2/issue/NN-1"])
        self.assertEqual(site.calls[1][2], f"Bearer {TOKEN}")
        self.assertEqual((c.caps["deployment"], c.caps["api"], c.caps["search"], c.caps["auth"]), ("server", "2", "legacy", "bearer"))
        c.add_comment("NN-1", "texto simples")
        self.assertEqual(site.calls[-1][3], {"body": "texto simples"})  # a string, not ADF
        created = c.create_issue("NN", "Exportar", "Task", "# Título\n\n- um\n\n```sql\nselect 1\n```", epic="NN-5")
        self.assertEqual(created["url"], f"{self.BASE}/browse/NN-11")
        fields = site.calls[-1][3]["fields"]
        self.assertEqual(fields["description"], "h1. Título\n\n* um\n\n{code:sql}\nselect 1\n{code}")
        self.assertEqual(fields["customfield_10100"], "NN-5")
        self.assertNotIn("parent", fields)
        self.assertEqual([i["key"] for i in c.search("project = NN")], ["NN-1"])
        self.assertEqual(site.paths("POST")[-1], "/jira/rest/api/2/search")
        self.assertEqual(c.changelog("NN-1")[0]["items"][0]["to"], "Done")
        self.assertEqual(c.myself()["id"], "bot")
        self.assertEqual(c.resolve_user("ana@acme.com"), "ana")

    def test_detection_is_cached_without_secrets_and_reused(self):
        jira_client.Client(self.BASE, "", TOKEN, opener=self.site()).get_issue("NN-1")
        text = self.cache_text()
        self.assertNotIn(TOKEN, text)
        self.assertIn('"deployment": "server"', text)
        site = self.site()
        jira_client.Client(self.BASE, "", TOKEN, opener=site).get_issue("NN-1")
        self.assertNotIn("/jira/rest/api/2/serverInfo", site.paths())
        self.assertEqual(ac.jira_caps(self.BASE)["source"], "cache")

    def test_expired_cache_detects_again(self):
        jira_client.Client(self.BASE, "", TOKEN, opener=self.site()).get_issue("NN-1")
        with mock.patch.object(ac.time, "time", return_value=time.time() + ac.CACHE_TTL + 5):
            site = self.site()
            jira_client.Client(self.BASE, "", TOKEN, opener=site).get_issue("NN-1")
        self.assertEqual(site.paths()[0], "/jira/rest/api/2/serverInfo")

    def test_bearer_refused_with_a_user_falls_back_to_basic_once(self):
        site = self.site()
        original = site.routes[:]
        site.routes = []

        def issue(req, m, q, b):
            if req.get_header("Authorization").startswith("Bearer"):
                raise http_error(req.full_url, 401, b'{"message":"unauthorized"}')
            return issue_payload()
        site.on("GET", r"/jira/rest/api/2/issue/NN-1", issue)
        site.routes += original
        c = jira_client.Client(self.BASE, "andrew", "password", opener=site)
        self.assertEqual(c.get_issue("NN-1")["key"], "NN-1")
        self.assertTrue(site.calls[-1][2].startswith("Basic "))
        self.assertEqual(c.caps["auth"], "basic")

    def test_a_v3_route_that_is_gone_detects_the_site_again_and_retries(self):
        site = self.site()
        c = jira_client.Client(self.BASE, "", TOKEN, opener=site,
                               caps={"deployment": "cloud", "api": "3", "search": "jql", "auth": "bearer", "version": [], "source": "cache"})
        self.assertEqual(c.get_issue("NN-1")["key"], "NN-1")
        self.assertEqual(site.paths(), ["/jira/rest/api/3/issue/NN-1", "/jira/rest/api/2/serverInfo", "/jira/rest/api/2/issue/NN-1"])


# =========================================================================== overrides and old configuration

class ConfigTest(CacheIsolated):
    def write(self, jira):
        path = os.path.join(self.tmp, "c.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"companies": [{"id": "acme", "jira": jira}]}, f)
        return path

    def test_old_configuration_without_the_new_fields_behaves_as_before(self):
        cfg = self.write({"base_url": "https://acme.atlassian.net", "email": "bot@acme.com", "token": TOKEN})
        j = jc.resolve("acme", cfg)["jira"]
        self.assertTrue(j["complete"])
        self.assertEqual(ac.settings_of(j), {"deployment": "auto", "jira_api": "auto", "confluence_api": "auto",
                                             "confluence_base_url": "", "auth": "auto"})
        site = Site().on("GET", r"/rest/api/3/issue/NN-1", lambda *a: issue_payload())
        c = jira_client.from_company("acme", cfg, opener=site)
        c.get_issue("NN-1")
        self.assertEqual(site.paths(), ["/rest/api/3/issue/NN-1"])
        self.assertTrue(site.calls[0][2].startswith("Basic "))
        no_email = self.write({"base_url": "https://acme.atlassian.net", "token": TOKEN})
        self.assertFalse(jc.resolve("acme", no_email)["jira"]["complete"])  # Cloud still needs the e-mail

    def test_override_server_v2_bearer_without_email_and_without_detection(self):
        cfg = self.write({"base_url": "https://jira.acme.local", "token": TOKEN, "deployment": "Data Center",
                          "jira_api": "2", "auth": "bearer"})
        self.assertTrue(jc.resolve("acme", cfg)["jira"]["complete"])
        site = Site().on("GET", r"/rest/api/2/issue/NN-1", lambda *a: issue_payload())
        c = jira_client.from_company("acme", cfg, opener=site)
        c.get_issue("NN-1")
        self.assertEqual(site.paths(), ["/rest/api/2/issue/NN-1"])  # no serverInfo
        self.assertEqual(c.caps["source"], "override")
        self.assertEqual(site.calls[0][2], f"Bearer {TOKEN}")

    def test_override_of_the_api_version_on_a_cloud_host(self):
        cfg = self.write({"base_url": "https://acme.atlassian.net", "email": "bot@acme.com", "token": TOKEN, "jira_api": 2})
        site = Site().on("GET", r"/rest/api/2/issue/NN-1", lambda *a: issue_payload(description="texto"))
        self.assertEqual(jira_client.from_company("acme", cfg, opener=site).get_issue("NN-1")["description"], "texto")

    def test_setup_tests_the_credentials_on_the_detected_api(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "setups"))
        import setup as st  # noqa: E402
        dc = Site().on("GET", r"/jira/rest/api/2/serverInfo", lambda *a: {"deploymentType": "DataCenter", "versionNumbers": [10, 3, 1]})
        dc.on("GET", r"/jira/rest/api/2/myself", lambda *a: {"name": "bot", "displayName": "Jarvis Bot"})
        with mock.patch("urllib.request.urlopen", dc):
            ok, msg = st.test_jira(st.normalize_base_url("https://jira.acme.local/jira/browse/NN-1"), "", TOKEN)
        self.assertTrue(ok, msg)
        self.assertIn("Jarvis Bot (Jira Server / Data Center 10.3.1, REST v2, bearer auth)", msg)
        self.assertEqual(dc.calls[-1][2], f"Bearer {TOKEN}")
        cloud = Site().on("GET", r"/rest/api/3/myself", lambda req, *a: (_ for _ in ()).throw(http_error(req.full_url, 401, b"{}")))
        with mock.patch("urllib.request.urlopen", cloud):
            ok, msg = st.test_jira("https://acme.atlassian.net", "bot@acme.com", TOKEN)
        self.assertEqual((ok, msg), (False, "HTTP 401 invalid/revoked email, user or token"))
        self.assertEqual(cloud.paths(), ["/rest/api/3/myself"])

    def test_the_template_carries_the_new_fields_as_null(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "setups"))
        import config_template as ct  # noqa: E402
        for key in ac.SETTING_KEYS:
            self.assertIn(key, ct.COMPANY["jira"])
            self.assertIsNone(ct.COMPANY["jira"][key])


# =========================================================================== Confluence Cloud (v2)

class FakeConfluenceV2(Site):
    """Confluence Cloud as a current Cloud site has it: v2 for pages, spaces, children and attachment lists; v1 content endpoints
    gone (410), v1 attachment upload only by POST (the PUT answers 410)."""

    def __init__(self):
        super().__init__()
        self.pages = {"100": {"id": "100", "title": "Home", "spaceId": "9", "parentId": None, "version": {"number": 1}}}
        self.attachments = {}  # (page id, name) -> {"id", "versions"}
        w = r"/wiki"
        self.on("GET", w + r"/api/v2/spaces", self.spaces)
        self.on("GET", w + r"/api/v2/spaces/9", lambda *a: self.space())
        self.on("GET", w + r"/api/v2/pages", lambda r, m, q, b: {"results": [p for p in self.pages.values()
                                                                            if p["title"] == q["title"] and p["spaceId"] == q["space-id"]]})
        self.on("GET", w + r"/api/v2/pages/(\d+)", self.get_page)
        self.on("GET", w + r"/api/v2/pages/(\d+)/children", lambda r, m, *a: {"results": [
            {"id": p["id"], "title": p["title"]} for p in self.pages.values() if p["parentId"] == m.group(1)]})
        self.on("GET", w + r"/api/v2/pages/(\d+)/attachments", lambda r, m, q, b: {"results": [
            {"id": "att" + a["id"], "title": name} for (pid, name), a in self.attachments.items()
            if pid == m.group(1) and name == q.get("filename")]})
        self.on("POST", w + r"/api/v2/pages", self.create)
        self.on("PUT", w + r"/api/v2/pages/(\d+)", self.update)
        self.on("POST", w + r"/rest/api/content/(\d+)/child/attachment", self.attach_new)
        self.on("POST", w + r"/rest/api/content/(\d+)/child/attachment/(\d+)/data", self.attach_version)
        for method in ("GET", "PUT", "POST"):
            self.on(method, w + r"/rest/api/(content|space).*", self.gone)

    @staticmethod
    def space():
        return {"id": "9", "key": "ENGINEERING", "homepageId": "100", "_links": {"webui": "/spaces/ENG"}}

    def spaces(self, req, m, q, b):
        return {"results": [self.space()] if q.get("keys") in ("ENG", "ENGINEERING") else []}

    @staticmethod
    def gone(req, *a):
        raise http_error(req.full_url, 410, b'{"statusCode":410,"message":"GoneException: This deprecated endpoint has been removed"}')

    def _page(self, p):
        return dict(p, _links={"webui": f"/spaces/ENG/pages/{p['id']}"})

    def get_page(self, req, m, *a):
        p = self.pages.get(m.group(1))
        if not p:
            raise http_error(req.full_url, 404, b'{"errors":[{"status":404,"code":"NOT_FOUND","title":"Not Found"}]}')
        return self._page(p)

    def create(self, req, m, q, b):
        pid = str(200 + len(self.pages))
        self.pages[pid] = {"id": pid, "title": b["title"], "spaceId": b["spaceId"], "parentId": b.get("parentId"),
                           "version": {"number": 1}, "body": b["body"]["value"]}
        return self._page(self.pages[pid])

    def update(self, req, m, q, b):
        p = self.pages[m.group(1)]
        p.update(title=b["title"], body=b["body"]["value"], version={"number": b["version"]["number"]})
        return self._page(p)

    @staticmethod
    def _name(req):
        return re.search(rb'filename="([^"]+)"', req.data).group(1).decode()

    def attach_new(self, req, m, *a):
        key = (m.group(1), self._name(req))
        if key in self.attachments:
            raise http_error(req.full_url, 400, b'{"message":"Cannot add a new attachment with same file name"}')
        self.attachments[key] = {"id": str(500 + len(self.attachments)), "versions": 1}
        return {"results": [{"id": "att" + self.attachments[key]["id"]}]}

    def attach_version(self, req, m, *a):
        entry = next(v for (pid, _), v in self.attachments.items() if pid == m.group(1) and v["id"] == m.group(2))
        entry["versions"] += 1
        return {"id": "att" + entry["id"]}


class ConfluenceCloudV2Test(CacheIsolated):
    def cf(self, site):
        return pd.Confluence("https://acme.atlassian.net", "e@acme.com", TOKEN, opener=site)

    def test_pages_spaces_and_children_through_v2_in_the_v1_shape(self):
        site = FakeConfluenceV2()
        cf = self.cf(site)
        self.assertEqual(cf.space_home("ENG"), ("100", "ENGINEERING"))  # the alias in the URL resolves to the API key
        page = cf.page("100")
        self.assertEqual(page["space"], {"key": "ENGINEERING"})
        self.assertEqual(page["version"]["number"], 1)
        created = cf.create("ENG", "Topic", "<p>x</p>", "100")
        self.assertEqual(site.pages[created["id"]]["parentId"], "100")
        self.assertEqual([c["title"] for c in cf.children("100")], ["Topic"])
        self.assertEqual(cf.find("ENGINEERING", "Topic")["id"], created["id"])
        updated = cf.update(cf.page(created["id"]), "Topic", "<p>y</p>", "100")
        self.assertEqual(updated["version"]["number"], 2)
        self.assertEqual(cf.url(updated), f"https://acme.atlassian.net/wiki/spaces/ENG/pages/{created['id']}")
        self.assertEqual(cf.site, "https://acme.atlassian.net")
        self.assertFalse([p for p in site.paths() if "/rest/api/" in p], site.paths())

    def test_attachments_never_use_the_removed_put_create_then_new_version(self):
        site = FakeConfluenceV2()
        cf = self.cf(site)
        f = os.path.join(self.tmp, "diagram.png")
        with open(f, "wb") as fh:
            fh.write(b"png")
        cf.attach("100", f)
        cf.attach("100", f)
        self.assertEqual(site.attachments[("100", "diagram.png")]["versions"], 2)
        self.assertEqual(site.paths("POST"), ["/wiki/rest/api/content/100/child/attachment",
                                              "/wiki/rest/api/content/100/child/attachment/500/data"])
        self.assertEqual(site.paths("PUT"), [])

    def test_a_put_that_answers_410_falls_back_to_post(self):
        site = FakeConfluenceV2()
        cf = pd.Confluence("https://acme.atlassian.net", "e@acme.com", TOKEN, opener=site,
                           caps={"deployment": "server", "api": "v2", "base": "https://acme.atlassian.net/wiki",
                                 "auth": "basic", "attach": "put", "source": "cache"})
        f = os.path.join(self.tmp, "a.txt")
        with open(f, "w") as fh:
            fh.write("x")
        cf.attach("100", f)
        self.assertEqual(site.paths("PUT"), ["/wiki/rest/api/content/100/child/attachment"])
        self.assertEqual(site.paths("POST"), ["/wiki/rest/api/content/100/child/attachment"])
        self.assertEqual(cf.caps["attach"], "post")

    def test_publish_confluence_end_to_end_on_v2_with_a_page_url_whose_key_is_an_alias(self):
        site = FakeConfluenceV2()
        cf = self.cf(site)
        space, parent = pd.resolve_parent(cf, "https://acme.atlassian.net/wiki/spaces/ENG/pages/100/Home")
        self.assertEqual((space, parent), ("ENGINEERING", "100"))
        space, parent = pd.resolve_parent(cf, "https://acme.atlassian.net/wiki/spaces/ENG/overview")
        self.assertEqual((space, parent), ("ENGINEERING", "100"))


# =========================================================================== Confluence Server / Data Center (v1)

class FakeConfluenceDC(Site):
    """Confluence Data Center under /confluence: no v2, v1 content, PUT attachments, Bearer."""

    def __init__(self, context="/confluence"):
        super().__init__()
        self.pages = {"100": {"id": "100", "title": "Home", "version": {"number": 1}, "space": {"key": "ENG"}},
                      "150": {"id": "150", "title": "Architecture", "version": {"number": 1}, "space": {"key": "ENG"},
                              "parent": "100"}}
        self.puts = []
        api = context + "/rest/api"
        self.on("GET", api + r"/space", lambda *a: {"results": [{"key": "ENG"}]})
        self.on("GET", api + r"/space/ENG", lambda *a: {"key": "ENG", "homepage": {"id": "100"}})
        self.on("GET", api + r"/content", lambda r, m, q, b: {"results": [p for p in self.pages.values() if p["title"] == q["title"]]})
        self.on("GET", api + r"/content/(\d+)/child/page", lambda r, m, *a: {"results": [
            p for p in self.pages.values() if p.get("parent") == m.group(1)]})
        self.on("GET", api + r"/content/(\d+)", lambda r, m, *a: dict(self.pages[m.group(1)], _links={
            "webui": f"/display/ENG/{self.pages[m.group(1)]['title']}"}))
        self.on("POST", api + r"/content", self.create)
        self.on("PUT", api + r"/content/(\d+)/child/attachment", lambda r, m, *a: self.puts.append(m.group(1)) or {"results": [{}]})
        self.on("PUT", api + r"/content/(\d+)", self.update)

    def create(self, req, m, q, b):
        pid = str(200 + len(self.pages))
        self.pages[pid] = {"id": pid, "title": b["title"], "version": {"number": 1}, "space": b["space"],
                           "parent": (b.get("ancestors") or [{}])[0].get("id")}
        return dict(self.pages[pid], _links={"webui": f"/display/ENG/{b['title']}"})

    def update(self, req, m, q, b):
        p = self.pages[m.group(1)]
        p.update(title=b["title"], version=b["version"])
        return dict(p, _links={"webui": f"/display/ENG/{b['title']}"})


class ConfluenceDataCenterV1Test(CacheIsolated):
    def test_detects_the_context_path_and_works_on_v1_with_bearer(self):
        site = FakeConfluenceDC()
        cf = pd.Confluence("https://wiki.acme.local", "", TOKEN, opener=site)
        self.assertEqual((cf.caps["deployment"], cf.caps["api"], cf.base, cf.caps["auth"]),
                         ("server", "v1", "https://wiki.acme.local/confluence", "bearer"))
        self.assertEqual(site.paths()[:4], ["/api/v2/spaces", "/rest/api/space", "/confluence/api/v2/spaces",
                                            "/confluence/rest/api/space"])
        space, parent = pd.resolve_parent(cf, "https://wiki.acme.local/confluence/display/ENG/Architecture")
        self.assertEqual((space, parent), ("ENG", "150"))
        page = cf.create(space, "Topic", "<p/>", parent)
        self.assertEqual(cf.url(page), "https://wiki.acme.local/confluence/display/ENG/Topic")
        self.assertEqual(cf.site, "https://wiki.acme.local/confluence")
        self.assertTrue(all(c[2] == f"Bearer {TOKEN}" for c in site.calls if c[2]))
        f = os.path.join(self.tmp, "a.png")
        with open(f, "wb") as fh:
            fh.write(b"x")
        cf.attach(page["id"], f)
        self.assertEqual(site.puts, [page["id"]])
        self.assertNotIn(TOKEN, self.cache_text())

    def test_confluence_base_url_of_the_company_skips_the_search_of_the_context_path(self):
        site = FakeConfluenceDC()
        cf = pd.Confluence("https://jira.acme.local", "", TOKEN, opener=site,
                           settings={"confluence_base_url": "https://wiki.acme.local/confluence/", "confluence_api": "v1"})
        self.assertEqual(cf.space_home("ENG"), ("100", "ENG"))
        self.assertEqual(site.paths(), ["/confluence/rest/api/space/ENG"])

    def test_server_urls_of_pages_and_spaces(self):
        self.assertEqual(pd.parse_parent("https://w.acme/confluence/pages/viewpage.action?pageId=42"), (None, "42", []))
        self.assertEqual(pd.parse_parent("https://w.acme/display/ENG/Arquitetura+Alvo"), ("ENG", None, ["Arquitetura Alvo"]))
        self.assertEqual(pd.parse_parent("https://w.acme/display/ENG"), ("ENG", None, []))
        self.assertEqual(pd.parse_parent("https://w.acme/spaces/ENG/pages/42/Title"), ("ENG", "42", []))
        self.assertEqual(pd.parse_parent("https://w.acme/spaces/viewspace.action?key=ENG"), ("ENG", None, []))
        self.assertEqual(pd.parse_parent("https://x.atlassian.net/wiki/spaces/ENG/pages/42/To+Be"), ("ENG", "42", []))


# =========================================================================== pieces of the module

class ModuleTest(CacheIsolated):
    def test_route_gone_tells_a_missing_route_from_a_missing_resource(self):
        self.assertTrue(ac.route_gone(410, '{"errorMessages":["removed"]}'))
        self.assertTrue(ac.route_gone(404, "<html>Not Found</html>"))
        self.assertTrue(ac.route_gone(404, '{"message":"null for uri: https://x/rest/api/3/issue/NN-1"}'))
        self.assertFalse(ac.route_gone(404, '{"errorMessages":["Issue does not exist"]}'))
        self.assertFalse(ac.route_gone(404, '{"statusCode":404,"message":"No content found with id"}'))
        self.assertFalse(ac.route_gone(404, ""))
        self.assertFalse(ac.route_gone(400, "<html/>"))

    def test_normalize_base_url_keeps_the_context_path_of_a_self_hosted_site(self):
        self.assertEqual(ac.normalize_base_url("acme"), "https://acme.atlassian.net")
        self.assertEqual(ac.normalize_base_url("https://acme.atlassian.net/jira/software/projects/NN"), "https://acme.atlassian.net")
        self.assertEqual(ac.normalize_base_url("https://jira.acme.com/jira/browse/NN-1"), "https://jira.acme.com/jira")
        self.assertEqual(ac.normalize_base_url("jira.acme.com:8443/"), "https://jira.acme.com:8443")

    def test_markdown_to_wiki(self):
        md = "## Critérios\n\n1. um **forte** e `código`\n- [link](https://x)\n  - sub\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\n> nota"
        self.assertEqual(ac.markdown_to_wiki(md),
                         "h2. Critérios\n\n# um *forte* e {{código}}\n* [link|https://x]\n** sub\n\n||a||b||\n|1|2|\n\nbq. nota")

    def test_markdown_to_adf_marks(self):
        doc = ac.markdown_to_adf("um **forte** e `x`")
        nodes = doc["content"][0]["content"]
        self.assertEqual([(n["text"], [m["type"] for m in n.get("marks", [])]) for n in nodes],
                         [("um ", []), ("forte", ["strong"]), (" e ", []), ("x", ["code"])])

    def test_confluence_cloud_is_v2_without_network_and_data_center_needs_detection(self):
        self.assertEqual(ac.confluence_caps("https://acme.atlassian.net")["api"], "v2")
        self.assertEqual(ac.confluence_caps("https://acme.atlassian.net")["base"], "https://acme.atlassian.net/wiki")
        with self.assertRaises(ac.AtlassianError):
            ac.confluence_caps("https://wiki.acme.local", opener=Site())

    def test_caps_cli_reports_the_company_without_secrets(self):
        cfg = os.path.join(self.tmp, "c.json")
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({"companies": [{"id": "acme", "jira": {"base_url": "https://acme.atlassian.net", "email": "bot@acme.com",
                                                             "token": TOKEN}}]}, f)
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(ac.main(["caps", "--company", "acme", "--config", cfg, "--json"]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual((data["jira"]["api"], data["confluence"]["api"]), ("3", "v2"))
        self.assertNotIn(TOKEN, out.getvalue())


if __name__ == "__main__":
    unittest.main()
