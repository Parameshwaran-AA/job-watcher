"""Offline checks. No accounts, browsing, notifications or real credit usage."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mac
from jobwatch import assistant, budget, discovery as d, leads as l, match

NOW = d.stamp("2026-12-18T18:00Z")
POST = "https://www.linkedin.com/posts/team-activity-111-abc"
JOB = "https://www.linkedin.com/jobs/view/234"
TOPIC = "backend engineer"


def status(n=0, key_limit=None):
    return {"account": {"plan_usage": n, "plan_limit": 1000, "paygo_usage": 0, "paygo_limit": None},
            "key": {"usage": 0, "limit": key_limit}}


class CreditTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.now = self.enterContext(patch("time.time", return_value=NOW))
        self.http = self.enterContext(patch.object(budget, "usage", return_value=status()))
        self.search = self.enterContext(patch.object(l, "search", return_value=[]))

    def run_search(self, source=""):
        return l.lookup(self.folder, "mock-key", manual=True, topic=TOPIC, source=source)

    def test_stop_at_900_manual_and_scheduled_with_lag(self):
        self.http.return_value = status(896)
        self.run_search()
        self.assertEqual(self.search.call_count, 3)
        with self.assertRaises(budget.Paused):
            l.lookup(self.folder, "other-key")
        self.run_search(l.POSTS)
        with self.assertRaises(budget.Paused):
            self.run_search(l.JOBS)
        self.assertEqual(self.search.call_count, 4)
        row = budget.summary(self.folder)
        self.assertEqual((row["used"], row["reserved"]), (900, 4))
        self.assertNotIn("mock-key", (self.folder / budget.NAME).read_text())

    def test_lower_provider_limits_and_failed_search(self):
        self.http.return_value = status(99, 1)
        with self.assertRaises(budget.Paused):
            self.run_search()
        self.search.assert_not_called()
        self.search.side_effect = TimeoutError()
        self.run_search(l.POSTS)
        with self.assertRaises(budget.Paused):
            self.run_search(l.JOBS)
        self.assertEqual(self.search.call_count, 1)
        self.http.return_value = status(999)
        with self.assertRaises(budget.Paused):
            self.run_search(l.POSTS)
        self.assertEqual(self.search.call_count, 1)

    def test_ledger_never_loosens_if_provider_behind_or_over_quota(self):
        self.http.return_value = status(898)
        self.run_search(l.JOBS)
        self.http.return_value = status(2)
        with self.assertRaises(budget.Paused):
            self.run_search()
        self.now.return_value = d.stamp("2027-01-04T18:00Z")
        self.run_search()
        self.assertEqual(budget.summary(self.folder)["used"], 5)

    def test_invalid_response_fails_closed(self):
        for response in [None, {}, {"account": {}}, status(-1), status(1.5), status("0"), status(False),
                         {"account": dict(status()["account"], paygo_usage=1), "key": status()["key"]}]:
            self.http.return_value = response
            with self.assertRaises(budget.Paused):
                self.run_search()
        self.http.side_effect = OSError("mock-key")
        with self.assertRaises(budget.Paused) as err:
            self.run_search()
        self.assertNotIn("mock-key", str(err.exception))
        self.http.side_effect = None
        self.http.return_value = status()
        (self.folder / budget.NAME).write_text("{")
        with self.assertRaises(budget.Paused):
            self.run_search()
        self.search.assert_not_called()

    def test_even_a_single_query_cannot_cross_a_lower_limit(self):
        for data in (status(0, 0), status(1000), status(900), status(1100)):
            self.http.return_value = data
            with self.assertRaises(budget.Paused):
                self.run_search(l.JOBS)
        self.search.assert_not_called()

    def test_concurrent_reservations(self):
        self.http.return_value = status(899)
        results = []
        def book():
            try:
                budget.reserve(self.folder, "k", 1)
                results.append(True)
            except budget.Paused:
                results.append(False)
        threads = [threading.Thread(target=book) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(4)
        self.assertEqual(sum(results), 1)
        self.assertEqual(len(results), 5)

    def test_weekend_is_free(self):
        self.now.return_value = d.stamp("2026-12-20T18:00Z")
        self.assertIsNone(self.run_search())
        self.http.assert_not_called()
        self.search.assert_not_called()


class WorkflowTests(unittest.TestCase):
    def test_dates_and_roles(self):
        for raw in ["2026-12-18", "2026-12-18T14:00", "yesterday", "20261218", None]:
            self.assertEqual(l.posting_time(raw), 0)
        for raw in [NOW, NOW * 1000, "2026-12-18T18:00Z", "2026-12-18T13:00:00-05:00",
                    "Fri, 18 Dec 2026 18:00:00 GMT"]:
            self.assertEqual(l.posting_time(raw), NOW)
        for title in ["Inference Engineer", "AI Infrastructure Engineer", "Forward Deployed Engineer",
                      "Member of Technical Staff, ML", "Applied AI Engineer"]:
            row = l.review_link(l.POSTS, dict(title="Hiring a "+title, url=POST,
                                content="Apply via jobs@example.org "+JOB, published_date=NOW-59), NOW)
            self.assertTrue(row["matched"], title)
            self.assertEqual(row["timeSource"], "estimate")
            self.assertEqual(row["inbox"], "jobs@example.org")
            self.assertEqual(row["relatedJob"], JOB)
        self.assertFalse(l.review_link(l.POSTS, dict(url=POST,
            title="Hiring a Member of Technical Staff in radiology"), NOW)["matched"])
        self.assertEqual(match.title_family("Inference Engineer"), "ai")
        self.assertEqual(match.title_family("Forward Deployed Engineer"), "swe")

    def test_no_contact_in_public_export(self):
        item = dict(id="a", title="Backend engineer", publishedAt=NOW-70,
                    location="Seattle, WA", jobUrl="https://jobs.ashbyhq.com/example/123",
                    descriptionPlain="Recruiter: Kim Taylor. Apply via careers@example.org")
        board = ("ashby", "example", "Test")
        def reader(url):
            return {"jobs": [item]}
        with TemporaryDirectory() as tmp, patch("time.time", return_value=NOW), \
                patch.object(d, "boards", return_value=[board]), patch.object(d.time, "sleep"):
            local = d.collect(True, Path(tmp), reader)["jobs"][0]
            self.assertEqual(local["recruiter"], "Kim Taylor")
            self.assertEqual(local["contactKind"], "Recruiter")
            self.assertEqual(local["inbox"], "careers@example.org")
            public = d.collect(False, Path(tmp), reader)["jobs"][0]
            for field in ("inbox", "recruiter", "contactKind", "questions"):
                self.assertNotIn(field, public)
        for bad in ("Recruiter: Talent Team", "Contact Kim Taylor", "Do not contact recruiter: Kim Taylor.",
                    "For accessibility only. Recruiter: Kim Taylor.", "Recruiter: Sam Wu. Recruiter: Kim Taylor."):
            self.assertIsNone(d.listed_contact(bad))
        self.assertEqual(d.listed_contact("Hiring manager: Sam Wu"), ("Sam Wu", "Hiring manager"))

    def test_post_id_is_an_offline_estimate_and_never_dates_a_job(self):
        def permalink(t):
            return "https://www.linkedin.com/posts/team-activity-" + str(((t*1000+59)<<22)+35) + "-demo"
        url = permalink(NOW-28799)
        self.assertEqual(l.activity_time(url), NOW-28799)
        self.assertEqual(l.activity_time(POST), 0)
        with patch.object(l, "urlopen") as network:
            row = l.review_link(l.POSTS, dict(url=url, content="We are hiring backend engineers "+JOB,
                                             published_date="2026-12-18"), NOW)
            self.assertEqual(row["timeSource"], "activity")
            self.assertEqual(row["posted"], NOW-28799)
            self.assertEqual(row["relatedJob"], JOB)
            self.assertEqual(l.review_link(l.JOBS, dict(url=JOB), NOW)["posted"], 0)
            self.assertIsNone(l.review_link(l.POSTS, dict(url=permalink(NOW-172800), published_date=NOW-10), NOW))
            self.assertIsNone(l.review_link(l.POSTS, dict(url=permalink(NOW+1)), NOW))
            earlier = l.review_link(l.POSTS, dict(url=url, published_date=NOW-36000), NOW)
            self.assertEqual((earlier["posted"], earlier["timeSource"]), (NOW-36000, "estimate"))
            network.assert_not_called()

    def test_old_cache_does_not_renew_an_expired_date(self):
        with TemporaryDirectory() as tmp, patch("time.time", return_value=NOW):
            d.save(Path(tmp)/"leads.json", {"leads": [dict(url=POST, found=NOW-40, posted=NOW-172800),
                                                       dict(url=JOB, found=NOW-20, posted=NOW-40)]})
            result = l.lookup(Path(tmp), "key", lambda *_: [], manual=True, topic=TOPIC)
            self.assertFalse(result["leads"])
            self.assertEqual([r["url"] for r in result["review"]], [JOB])
            self.assertEqual(result["review"][0]["timeSource"], "unknown")

    def test_alerts_require_opt_in_and_recent_matches(self):
        post = dict(new=True, sweep="a", source=l.POSTS, posted=NOW-120)
        result = dict(leads=[post], sweep="a")
        with patch.object(mac.sys, "platform", "darwin"), patch("time.time", return_value=NOW), \
                patch.object(mac, "prefs", return_value={"alerts": False}) as prefs, \
                patch.object(mac.subprocess, "run") as run:
            mac.notify("leads", result)
            run.assert_not_called()
            prefs.return_value = {"alerts": True}
            mac.notify("leads", result)
            run.assert_called_once()
            for changes in [{"new": False}, {"sweep": "b"}, {"posted": NOW-28800}, {"visaWarning": True}]:
                mac.notify("leads", dict(result, leads=[dict(post, **changes)]))
            run.assert_called_once()

    def test_schedule(self):
        for i in range(16):
            plans = l.plans_for(i)
            self.assertEqual(len(plans), 4)
            for source in [l.POSTS, l.JOBS]:
                self.assertTrue(any(p[0] == source and TOPIC in p[2] for p in plans))
            self.assertEqual(sum(p[0] == l.INDEED for p in plans), 1)
        self.assertEqual(len(l.plans_for(0, topic=TOPIC)), 3)

    def test_public_question_labels_only(self):
        data = dict(questions=[dict(label="<b>Why this role?</b>", required=True, value="discard"),
                               dict(label="Ethnicity"), dict(label="Gender"), dict(label="Veteran status")],
                    demographic_questions=[dict(label="private")])
        self.assertEqual(d.collect_questions(data), [{"label":"Why this role?", "required": True}])

    def test_no_outbound_data_for_sensitive_questions(self):
        with patch.object(assistant, "HTTPConnection") as local:
            data = {"role": TOPIC, "question": "Will you need sponsorship?", "facts": "Sample"}
            self.assertEqual(assistant.draft(data)[0], 422)
            local.assert_not_called()
            response = local.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"message":{"content":"Sample draft"}}'
            self.assertEqual(assistant.draft(dict(data, question="Describe your project.")), (200, "Sample draft"))
            self.assertEqual(local.call_args.args, ("127.0.0.1", 11434))
            body = json.loads(local.return_value.request.call_args.args[2])
            self.assertEqual(body["model"], "llama3.2:3b")
            self.assertFalse(body["stream"])
            self.assertNotIn("tools", body)

    def test_install_contains_all_assets_and_preserves_private_data(self):
        with TemporaryDirectory() as tmp:
            app = Path(tmp) / "App"
            app.mkdir()
            key = app / "search.key"
            key.write_text("test")
            with patch.multiple(mac, APP=app, PLIST=app/"agent.plist"), \
                    patch.object(mac.subprocess, "run"), patch.object(mac.time, "sleep"):
                mac.install()
            self.assertEqual(key.read_text(), "test")
            for name in ["docs/workflow.css", "docs/workflow.js", "jobwatch/assistant.py", "jobwatch/budget.py",
                         "jobwatch/jobright.py", "data/expanded.json", "data/open-jobs-data-LICENSE.txt",
                         "jobwatch/workday.py", "jobwatch/employers.py", "data/workday.json", "data/history.json",
                         "data/openroles-LICENSE.txt", "data/SOURCES.md"]:
                self.assertEqual((app/name).read_bytes(), (mac.ROOT/name).read_bytes())


if __name__ == "__main__":
    unittest.main()
