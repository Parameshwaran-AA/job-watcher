"""Offline tests for the startup registry, activity window and local contacts."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jobwatch import discovery as d, startups as s

NOW = d.stamp("2026-12-18T18:00:00Z")
SETTINGS = {"role_families": ["swe", "ai", "data"], "max_years_experience": 8}
BOARD = ("ashby", "resend", "Resend")
HN = ("hackernews", "yc", "YC via Hacker News")
URL = "https://jobs.ashbyhq.com/resend/test"


def item(i=1, **kw):
    return dict(dict(id=i, type="job", time=NOW-60, title="Acme (YC S24) is hiring a Founding Engineer in NYC",
                     url="https://example.org/role"), **kw)


def job(**kw):
    return dict(dict(id="test", title="Backend Engineer", team="Infrastructure",
                     location="Remote, Europe", jobUrl=URL, applyUrl=URL+"/application",
                     descriptionPlain="Java, Spring Boot. Send your resume to jobs@example.org.",
                     publishedAt=NOW-1), **kw)


def extract(*jobs):
    return d.extract(BOARD, {"jobs": list(jobs)}, NOW, SETTINGS, {})[0]


class StartupTests(unittest.TestCase):
    def test_unique_boards_in_both_modes(self):
        for local in (True, False):
            codes = [k+":"+t for k, t, _ in d.boards(local)]
            self.assertEqual(len(codes), len(set(codes)))
            self.assertTrue(s.registry().keys() <= set(codes))
            self.assertEqual(codes.count("hackernews:yc"), 1)
            self.assertEqual(codes.count("ashby:resend"), 1)

    def test_invalid_board(self):
        with patch.object(Path, "read_text", return_value=json.dumps({"ashby:../test": ["X", "x"]})):
            with self.assertRaises(ValueError):
                s.registry()

    def test_titles(self):
        rows = extract(*(job(id=i, title=t) for i, t in enumerate([
            "Founding Engineer", "Forward-Deployed Engineer", "Member of Technical Staff, Inference",
            "Staff Software Engineer", "Founding Sales Engineer", "Member of Technical Staff, Principal"])))
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(j["startup"] for j in rows))

    def test_ashby(self):
        row, = extract(job())
        self.assertEqual(row["applyUrl"], URL+"/application")
        self.assertTrue(row["yc"])
        self.assertEqual(row["ycUrl"], "https://www.ycombinator.com/companies/resend")
        self.assertFalse(row["us"])
        self.assertEqual(row["team"], "Infrastructure")
        self.assertEqual(row["inbox"], "jobs@example.org")
        self.assertEqual(row["skills"], ["JAVA", "SPRING BOOT"])
        other, = extract(job(applyUrl="https://example.org/other", secondaryLocations=[{"location": "NYC, NY"}]))
        self.assertTrue(other["us"])
        self.assertIn("NYC", other["location"])
        self.assertNotIn("applyUrl", other)
        self.assertFalse(extract(job(isListed=False), job(publishedAt=NOW-d.TTL), job(publishedAt=NOW+1)))
        self.assertEqual(len(extract(job(jobUrl="https://user@example.org/"), job())), 1)

    def test_inbox(self):
        self.assertEqual(s.recruiting_inbox("Apply by email at careers@example.com."), "careers@example.com")
        for message in ["Send your resume to rob@example.org", "Contact jobs@example.org",
                        "For an accommodation reach out to talent@example.org",
                        "If you suspect fraud, reach out to hiring@example.com",
                        "Please do not send your application to jobs@example.org."]:
            self.assertFalse(s.recruiting_inbox(message))

    def test_years_and_workplace(self):
        row, = extract(job(title="Member of Technical Staff", workplaceType="OnSite",
                           descriptionPlain="Generous equity grant vested over 4 years."))
        self.assertEqual(row["workplace"], "On-site")
        self.assertIsNone(row["expMin"])
        row, = extract(job(descriptionPlain="5+ years of experience. Equity vested over 4 years."))
        self.assertEqual(row["expMin"], 5)

    def test_inbox_local_only(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, "boards", return_value=[BOARD]), \
                patch.object(d.time, "time", return_value=NOW), patch.object(d.time, "sleep"):
            for local in (True, False):
                result = d.collect(local, Path(tmp), lambda u: {"jobs": [job()]})
                self.assertEqual("inbox" in result["jobs"][0], local)
                self.assertEqual("jobs@example.org" in Path(tmp, "discovery.json").read_text(), local)

    def test_hn_job_ad(self):
        urls = []
        def read(url):
            urls.append(url)
            return item()
        data = s.story_jobs([None, "../x", False, 1], read, NOW, d.TTL, lambda: True)
        self.assertEqual(urls, [s.HN_API+"item/1.json"])
        rows, _ = d.extract(HN, data, NOW, SETTINGS, {})
        row, = rows
        self.assertEqual((row["company"], row["batch"], row["location"]), ("Acme", "S24", "NYC"))
        self.assertTrue(row["startup"] and row["yc"])
        self.assertEqual(row["url"], "https://example.org/role")
        self.assertNotIn("applyUrl", row)

    def test_profile_from_official_yc_url_only(self):
        for host in ("www.ycombinator.com", "ycombinator.com.example.org"):
            ad = item(url="https://"+host+"/companies/acme/jobs/123")
            data = s.story_jobs([1], lambda u: ad, NOW, d.TTL, lambda: True)
            rows, _ = d.extract(HN, data, NOW, SETTINGS, {})
            self.assertEqual("ycUrl" in rows[0], host == "www.ycombinator.com")

    def test_hn_types_and_ttl(self):
        values = [item(1, type="comment"), item(2, dead=True), item(3, deleted=True),
                  item(4, time=NOW+10), item(5, url="javascript:void(0)"),
                  item(6, time=NOW-d.TTL), item(7)]
        data = s.story_jobs(list(range(1, 8)), lambda u: values.pop(0), NOW, d.TTL, lambda: True)
        self.assertEqual(data["checked"], 6)
        row, = data["jobs"]
        self.assertEqual(row["jobUrl"], "https://news.ycombinator.com/item?id=5")
        with self.assertRaises(TimeoutError):
            s.story_jobs([1], lambda u: self.fail("Window closed"), NOW, d.TTL, lambda: False)
        with self.assertRaises(ValueError):
            s.story_jobs([1], lambda u: item(2), NOW, d.TTL, lambda: True)

    def test_hn_partial_failure_cannot_extend_ttl(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, "boards", return_value=[HN]), \
                patch.object(d.time, "time", return_value=NOW), patch.object(d.time, "sleep"):
            def read(url):
                if url == s.HN_JOBS:
                    return [2, 1]
                return item(2) if url.endswith("/2.json") else None
            old = s.story_jobs([1], lambda u: item(1), NOW, d.TTL, lambda: True)
            recent = d.extract(HN, old, NOW, SETTINGS, {})[0][0]
            expired = dict(recent, id="hackernews:yc:3", posted=NOW-d.TTL)
            d.save(Path(tmp, "discovery.json"), {"jobs": [recent, expired]})
            result = d.collect(True, Path(tmp), read)
            self.assertEqual(result["stats"]["hackernews:yc"]["detailErrors"], 1)
            self.assertEqual({row["id"] for row in result["jobs"]}, {"hackernews:yc:1", "hackernews:yc:2"})

    def test_hn_request_cap(self):
        values = iter(range(1, 41))
        data = s.story_jobs(list(range(1, 41)), lambda u: item(next(values)), NOW, d.TTL, lambda: True)
        self.assertEqual(data["checked"], 25)


if __name__ == "__main__":
    unittest.main()
