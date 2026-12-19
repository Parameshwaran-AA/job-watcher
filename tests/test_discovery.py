"""Offline checks for watch windows, board filters, failure handling and search."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jobwatch import discovery as d, leads

NOW = d.stamp("2026-12-18T18:00:00Z")
BOARD = ("greenhouse", "demo", "Demo")
SETTINGS = {"role_families": ["swe", "ai", "data"], "max_years_experience": 8}


def sample(**kw):
    return dict(dict(id=2, title="Backend engineer", first_published=NOW-1,
                     absolute_url="https://example.org/job", location={"name":"Seattle, WA"}), **kw)


class TestBoards(unittest.TestCase):
    def test_clock(self):
        for iso, accepted in [("2026-12-19T18:00Z",False), ("2026-12-20T17:00Z",False),
                              ("2026-12-19T03:59Z",True), ("2026-12-19T04:00Z",False),
                              ("2026-07-06T15:00Z",True), ("2026-07-06T14:59Z",False),
                              ("2026-12-21T16:00Z",True)]:
            self.assertEqual(d.in_window(d.stamp(iso)), accepted)

    def test_dates(self):
        self.assertEqual(d.stamp(NOW*1000),NOW)
        self.assertEqual(d.stamp("Fri, 18 Dec 2026 18:00:00 GMT"), NOW)
        self.assertEqual(d.stamp("not a date"),0)

    def test_cutoff_and_title(self):
        jobs = [sample(first_published=NOW-172800),sample(first_published=NOW-172799),
                sample(first_published=NOW+1),sample(title="AI Electrical Engineer"),
                sample(first_published=None, updated_at=NOW),sample(title="Director of Data Engineering")]
        rows, status = d.extract(BOARD, {"jobs":jobs}, NOW, SETTINGS, {})
        self.assertEqual(len(rows),1)
        self.assertEqual(status["undated"],1)
        self.assertEqual(rows[0]["company"],"Demo")
        self.assertFalse(d.active(rows[0], NOW+1))

    def test_visa(self):
        row = dict(title="Software Engineer")
        d.enrich(row,"We do not provide work sponsorship. Java and Python required.",SETTINGS)
        self.assertTrue(row["visaWarning"])
        self.assertEqual(row["skills"],["JAVA","PYTHON"])
        d.enrich(row,"Will you require sponsorship in the future?", SETTINGS)
        self.assertFalse(row["visaWarning"])

    @patch("jobwatch.discovery.time.time",return_value=NOW)
    def test_form_warning(self,*_):
        jobs, _ = d.extract(BOARD,{"jobs":[sample()]},NOW,SETTINGS,{})
        def reader(url):
            self.assertTrue(url.endswith("?questions=true"))
            return {"content":"Java and SQL", "questions":[{"description":"We do not provide work sponsorship."}]}
        d.details({jobs[0]["id"]:jobs[0]}, {}, reader, SETTINGS, {"greenhouse:demo":{}})
        self.assertTrue(jobs[0]["visaWarning"])

    def test_smart(self):
        j = dict(id="123",name="Software Engineer",releasedDate=NOW,location=dict(country="in"))
        rows, _ = d.extract(("smartrecruiters","Test","Company"),{"content":[j]},NOW,SETTINGS,{})
        self.assertFalse(rows[0]["us"])
        self.assertEqual(rows[0]["url"],"https://jobs.smartrecruiters.com/Test/123")

    @patch("jobwatch.discovery.time.time",return_value=NOW)
    @patch("jobwatch.discovery.boards",return_value=[BOARD])
    def test_failure(self,*_):
        with TemporaryDirectory() as tmp:
            def run(reader):
                return d.collect(False,Path(tmp),reader)
            self.assertEqual(len(run(lambda u:{"jobs":[sample()]})["jobs"]),1)
            def fail(u):
                raise TimeoutError()
            result = run(fail)
            self.assertEqual(len(result["jobs"]),1)
            self.assertIn("error",result["stats"]["greenhouse:demo"])
            self.assertEqual(len(run(lambda u:{"jobs":[]})["jobs"]),0)


class TestIndex(unittest.TestCase):
    def parse(self, **kw):
        return leads.parse("LinkedIn posts", dict(dict(title="We're hiring a software engineer",
                         url="https://www.linkedin.com/posts/example-123?trk=foo",
                         published_date=NOW-1000),**kw), NOW)[0]

    def test_post(self):
        hit=self.parse()
        self.assertEqual(hit["title"],"Software Engineer")
        self.assertTrue(hit["url"].endswith("example-123"))
        self.assertNotIn("content",hit)

    def test_non_posts(self):
        for url in ["https://linkedin.com.evil.test/posts/a","https://www.linkedin.com/in/person",
                    "https://linkedin.com/jobs/view/123","https://indeed.com/viewjob?jk=123"]:
            self.assertIsNone(self.parse(url=url))
        self.assertIsNone(self.parse(title="Software engineer open to work #hiring"))
        self.assertIsNone(self.parse(title="We're hiring a finance manager"))
        self.assertIsNone(self.parse(published_date=None))
        self.assertIsNone(self.parse(published_date=NOW-172800))

    def test_review_undated_and_safe(self):
        hit = dict(url="https://www.indeed.com/viewjob?jk=abc", title="Backend Engineer")
        row = leads.review_link("Indeed", hit, NOW)
        self.assertEqual(row["posted"], 0)
        self.assertIsNone(leads.review_link("Indeed", dict(url="https://evil.test/viewjob?jk=abc"), NOW))
        self.assertIsNone(leads.review_link("Indeed", dict(hit, published_date=NOW-172800), NOW))

    def test_job_url(self):
        self.assertEqual(leads.canonical("Indeed","https://www.indeed.com/viewjob?jk=abc&x=1"),
                         "https://www.indeed.com/viewjob?jk=abc")
        self.assertEqual(leads.canonical("LinkedIn jobs","https://linkedin.com/jobs/view/backend-at-acme-123/"),
                         "https://www.linkedin.com/jobs/view/123")

    @patch("jobwatch.leads.time.time",return_value=NOW)
    def test_budget_and_privacy(self,*_):
        with TemporaryDirectory() as tmp:
            calls = []
            def mock(key,domain,query,now):
                calls.append(query)
                return [dict(title="Hiring backend engineer", url="https://www.linkedin.com/posts/a",
                             content="private text",published_date=NOW)]
            for _ in range(2):
                leads.lookup(Path(tmp),"test-secret",mock)
            s=(Path(tmp)/"leads.json").read_text()
            self.assertEqual(len(calls),4)
            self.assertNotIn("test-secret",s)
            self.assertNotIn("private text",s)
            self.assertEqual(len(json.loads(s)["leads"]),1)


if __name__ == "__main__":
    unittest.main()
