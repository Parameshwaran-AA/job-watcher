"""Offline tests for on-demand scans, local HTTP controls and direct links."""
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mac
from jobwatch import discovery as d, leads as l

NOW = d.stamp("2026-12-18T18:00Z")
EVENING = d.stamp("2026-12-19T05:00Z")  # Friday night in California
SAT = d.stamp("2026-12-19T08:00Z")
POST = "https://www.linkedin.com/posts/sample_activity-123456-test"
JOB = "https://www.linkedin.com/jobs/view/123"
INDEED = "https://www.indeed.com/viewjob?jk=abc"
TOPIC = "backend engineer"


class TestLinks(unittest.TestCase):
    def test_permalinks(self):
        for url, expected in [
            ("https://linkedin.com/jobs/search/?currentJobId=123&tracking=4", JOB),
            ("https://uk.linkedin.com/jobs/view/acme-engineer-123?src=1", JOB),
            ("https://www.linkedin.com/feed/update/urn%3Ali%3Aactivity%3A123456/?x=3",
             "https://www.linkedin.com/feed/update/urn:li:activity:123456"),
            ("https://m.indeed.com/m/viewjob?jk=abc", INDEED),
            ("https://indeed.com/jobs?q=test&vjk=abc", INDEED),
            ("https://www.indeed.com/rc/clk?jk=abc&ad=1", INDEED)]:
            self.assertEqual(l.resolve(url)[1], expected)
        self.assertEqual(l.identity(POST), l.identity("https://www.linkedin.com/feed/update/urn:li:activity:123456"))

    def test_unusable(self):
        for url in [None, [], "http://linkedin.com/posts/a", "https://linkedin.com/posts/%2e%2e",
                    "https://linkedin.com/posts/abc%2fdef", "https://evil.test@linkedin.com/posts/test",
                    "https://linkedin.com/in/test", "https://linkedin.com/jobs/search/",
                    "https://indeed.com.evil.test/viewjob?jk=test", "https://indeed.com/jobs?jk=%3C",
                    "https://indeed.com/jobs?q=software", "https://[bad/url", "https://www.linkedin.com:44/posts/x"]:
            self.assertIsNone(l.resolve(url)[0], url)

    def test_request_paths_and_cost(self):
        with patch("jobwatch.leads.urlopen") as http:
            http.return_value.__enter__.return_value.read.return_value = b'{"results":[]}'
            for kind, paths, query in l.plans_for(0, topic=TOPIC):
                l.search("hidden", paths, query, NOW)
                req = http.call_args.args[0]
                body = json.loads(req.data)
                self.assertEqual(body["include_domains"], l.PATHS[kind])
                self.assertTrue(all("/" in p for p in body["include_domains"]))
                self.assertNotIn("site:", body["query"])
                self.assertEqual(body["country"], "united states")
                self.assertEqual(body["max_age_hours"], -1)
                self.assertEqual(body["search_depth"], "basic")
                self.assertNotIn("hidden", str(body))
            self.assertEqual(http.call_count, 3)

    def test_off_hours(self):
        self.assertFalse(d.in_window(EVENING))
        self.assertTrue(d.in_window(EVENING, manual=True))
        self.assertFalse(d.in_window(SAT, manual=True))
        with TemporaryDirectory() as tmp, patch("time.time", return_value=SAT):
            self.assertIsNone(l.lookup(Path(tmp), "key", self.fail, manual=True, topic=TOPIC))
            self.assertIsNone(d.collect(True, Path(tmp), self.fail, manual=True))

    def test_manual_budget_rotation_and_summary(self):
        calls = []
        def search(key, domain, query, now):
            calls.append((domain, query))
            return [dict(url=POST, title="We’re hiring a backend engineer", published_date=NOW-60,
                         content="Java, SQL, 4+ years of experience. We cannot sponsor. Confidential."),
                    dict(url=POST+"?trk=foo"), dict(url=JOB), dict(url=INDEED),
                    dict(url="https://linkedin.com/in/sample"), dict(url="https://indeed.com/jobs?q=x")]
        with TemporaryDirectory() as tmp, patch("time.time", return_value=NOW) as t:
            def run(**options):
                return l.lookup(Path(tmp), "secret", search, **options)
            first = run()
            self.assertEqual(first["round"], 1)
            self.assertTrue(first["leads"][0]["new"])
            self.assertEqual(first["leads"][0]["sweep"], first["sweep"])
            self.assertEqual(len(calls), 4)
            t.return_value += 2*3600
            single = run(manual=True, topic=TOPIC, source=l.POSTS)
            self.assertEqual(len(calls), 5)
            self.assertIn(TOPIC, calls[-1][1])
            self.assertEqual(single["new"], 0)
            self.assertEqual(single["direct"], 3)
            self.assertNotEqual(single["sweep"], first["sweep"])
            self.assertFalse(single["leads"][0]["new"])
            self.assertEqual(single["round"], 1)
            self.assertEqual(single["scheduled"], NOW)
            self.assertEqual(single["stats"][l.POSTS]["profiles or companies"], 1)
            self.assertEqual(single["stats"][l.POSTS]["search or list pages"], 1)
            self.assertEqual(single["stats"][l.POSTS]["filed under Indeed"], 1)
            self.assertEqual(len(single["leads"]), 1)
            row = single["leads"][0]
            self.assertTrue(row["visaWarning"])
            self.assertEqual(row["expMin"], 4)
            self.assertEqual(row["skills"], ["JAVA", "SQL"])
            self.assertEqual({j["url"] for j in single["review"]}, {JOB, INDEED})
            self.assertNotIn("Confidential", json.dumps(single))
            self.assertNotIn("secret", json.dumps(single))
            run(manual=True, topic=TOPIC)
            self.assertEqual(len(calls), 8)
            self.assertIsNone(run())
            t.return_value = NOW+10800
            self.assertEqual(run()["round"], 2)
            self.assertEqual(len(calls), 12)

    def test_expiry_cannot_be_renewed_by_repeated_undated_result(self):
        start = d.stamp("2026-12-14T18:00Z")
        with TemporaryDirectory() as tmp, patch("time.time") as t:
            for offset, count in [(0, 1), (86400, 1), (172800, 0), (172820, 0)]:
                t.return_value = start + offset
                result = l.lookup(Path(tmp), "k", lambda *_: [{"url": JOB}], manual=True, topic=TOPIC)
                self.assertEqual(len(result["review"]), count)
                if not count:
                    self.assertNotIn(JOB, json.dumps(result))

    def test_failure_leaves_previous_links(self):
        def denied(*args):
            raise HTTPError("url", 401, "secret", {}, None)
        with TemporaryDirectory() as tmp, patch("time.time", return_value=NOW):
            l.lookup(Path(tmp), "k", lambda *_: [dict(url=JOB)])
            result = l.lookup(Path(tmp), "k", denied, manual=True, topic=TOPIC)
            self.assertEqual(result["stats"], {l.POSTS: {"hits": 0, "error": "401"}})
            self.assertEqual(result["review"][0]["url"], JOB)


class TestLocal(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server = mac.ThreadingHTTPServer(("127.0.0.1", 0), mac.Dashboard)
        self.port = server.server_port
        self.origin = "http://127.0.0.1:" + str(self.port)
        self.key = Path(tmp.name) / "search.key"
        states = {s: dict(busy=False, message="", finished=0) for s in ("jobs", "leads")}
        self.enterContext(patch.multiple(mac, PORT=self.port, KEY=self.key, DATA=Path(tmp.name), STATES=states))
        self.clock = self.enterContext(patch("time.time", return_value=EVENING))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.data = dict(scope="leads", source=l.POSTS, topic=TOPIC)

    def send(self, body=None, url="/api/sweep", **headers):
        base = {"Origin": self.origin, "Content-Type": "application/json", "X-Job-Watch": "1"}
        c = HTTPConnection("127.0.0.1", self.port, timeout=2)
        c.request("GET" if body is None else "POST", url, json.dumps(body), {**base, **headers})
        r = c.getresponse()
        result = (r.status, r.read().decode())
        c.close()
        return result

    def test_protection(self):
        self.assertEqual(self.send(self.data, Origin="https://example.com")[0], 403)
        self.assertEqual(self.send(self.data, Host="example.com")[0], 403)
        self.assertEqual(self.send(self.data, **{"X-Job-Watch": ""})[0], 403)
        self.assertEqual(self.send(self.data, **{"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.send({"scope": []})[0], 400)
        self.assertEqual(self.send(dict(self.data, topic="arbitrary search"))[0], 400)
        self.assertEqual(self.send(self.data)[0], 409)  # no key
        self.key.write_text("hidden")
        self.assertNotIn("hidden", self.send()[1])
        self.assertEqual(self.send(url="/search.key")[0], 404)
        self.clock.return_value = SAT
        self.assertEqual(self.send(self.data)[0], 403)
        self.assertEqual(self.send(dict(scope="jobs"))[0], 403)

    def test_switches_and_no_saved_answers(self):
        settings, draft = "/api/settings", "/api/draft"
        question = dict(role="Engineer", question="Describe a project", facts="Only for this draft")
        status = json.loads(self.send()[1])
        self.assertEqual(status["settings"], {"ai": False, "alerts": False, "pauseSearch": False})
        self.assertEqual(status["budget"]["limit"], 900)
        with patch.object(mac.assistant, "draft", return_value=(200, "Example draft")) as create:
            self.assertEqual(self.send(question, draft)[0], 403)
            self.assertEqual(self.send({"ai": True}, settings, Origin="https://example.org")[0], 403)
            self.assertEqual(self.send({"ai": "yes"}, settings)[0], 400)
            self.assertEqual(self.send({"profile": True}, settings)[0], 400)
            self.assertEqual(self.send({"alerts": True}, settings)[0], 200)
            self.assertEqual(self.send(question, draft)[0], 403)
            create.assert_not_called()
            self.assertEqual(self.send({"ai": True}, settings)[0], 200)
            self.assertEqual(json.loads(self.send(question, draft)[1]), {"message": "Example draft"})
            self.assertEqual(self.send({"ai": False}, settings)[0], 200)
            self.assertEqual(self.send(question, draft)[0], 403)
            create.assert_called_once_with(question)
        self.assertEqual(json.loads((mac.DATA/"settings.json").read_text()), {"ai": False, "alerts": True, "pauseSearch": False})
        self.assertEqual([p.name for p in mac.DATA.iterdir()], ["settings.json"])
        self.assertEqual(self.send(url="/local/settings.json")[0], 404)
        self.assertEqual(self.send(url="/workflow.js")[0], 200)
        self.assertEqual(self.send(url="/workflow.css")[0], 200)

    def test_scheduled_pause_keeps_key_and_allows_manual_and_boards(self):
        self.key.write_text("dummy")
        self.clock.return_value = NOW
        self.assertEqual(self.send({"pauseSearch": True}, "/api/settings")[0], 200)
        with patch("mac.threading.Thread") as worker:
            self.assertEqual(mac.start_sweep("leads")[0], 204)
            worker.assert_not_called()
            self.assertEqual(mac.start_sweep("jobs")[0], 202)
            self.assertEqual(mac.start_sweep("leads", manual=True, topic=TOPIC)[0], 202)
            self.assertEqual(worker.call_count, 2)
        self.assertEqual(self.key.read_text(), "dummy")

    def test_manual_time_boundaries(self):
        for bad in (EVENING+1, EVENING-172800, True, "Fri"):
            self.assertEqual(self.send(dict(url=JOB, posted=bad), "/api/review")[0], 400)
        status, data = self.send(dict(url=JOB, posted=EVENING-1), "/api/review")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["timeSource"], "manual")
        self.assertFalse(list(mac.DATA.iterdir()))

    def test_single_run_and_same_lock_for_scheduler(self):
        self.key.write_text("hidden")
        release, started = threading.Event(), threading.Event()
        def wait_for_release(*a, **kw):
            started.set()
            release.wait(3)
            return dict(stats={}, new=1, direct=2)
        with patch("mac.lookup", side_effect=wait_for_release) as run:
            try:
                self.assertEqual(self.send(self.data)[0], 202)
                self.assertTrue(started.wait(1))
                self.assertTrue(json.loads(self.send()[1])["leads"]["busy"])
                self.assertEqual(self.send(self.data)[0], 409)
                self.assertEqual(mac.start_sweep("leads")[0], 409)
                run.assert_called_once_with(mac.DATA, "hidden", manual=True, source=l.POSTS, topic=TOPIC)
            finally:
                release.set()
            for _ in range(50):
                state = json.loads(self.send()[1])["leads"]
                if not state["busy"]:
                    break
            self.assertIn("1 new", state["message"])

    def test_manual_paste_is_offline(self):
        with patch("jobwatch.leads.urlopen") as fetch:
            status, body = self.send(dict(url=POST, description="Hiring a Python developer. Secret"), "/api/review")
            self.assertEqual(status, 200)
            self.assertIn("PYTHON", body)
            self.assertNotIn("Secret", body)
            self.assertEqual(self.send(dict(url="https://other.example"), "/api/review")[0], 400)
            self.assertFalse(list(mac.DATA.iterdir()))
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
