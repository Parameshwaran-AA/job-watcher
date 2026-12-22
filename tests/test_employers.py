"""Offline regression tests for weekly employers, Workday, and H-1B matching."""
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.request import Request
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mac
import cloud_runner
from jobwatch import employers as e, workday as w, discovery as d

NOW = d.stamp("2026-12-22T18:30:00Z")
CONFIG = dict(role_families=["swe", "ai", "data"], max_years_experience=8)
BOARD = ("workday", "nvidia", "NVIDIA")
HOME = "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite"
PATH = "/job/US-CA-Santa-Clara/Software-Engineer_JR123"


def job(path=PATH, day="Posted Today"):
    return dict(title="Software Engineer", locationsText="Santa Clara, CA", postedOn=day, externalPath=path)


def hiring(slug):
    return dict(name=slug.title(), slug=slug, isHiring=True, status="Active",
                website="https://www."+slug+".com", regions=["United States of America"])


class WorkdayTests(unittest.TestCase):
    def test_roster_and_paths(self):
        self.assertGreaterEqual(len(w.SITES), 42)
        self.assertNotIn(BOARD, d.boards(False))
        self.assertIn(BOARD, d.boards(True))
        self.assertEqual(w.home("nvidia", w.SITES["nvidia"]), HOME)
        for tenant, site in w.SITES.items():
            self.assertIn(".myworkdayjobs.com/", w.home(tenant, site))
        for path in ["//invalid", "/job/../evil", "/job/%2e%2e/evil", "/job/x?redirect=y",
                     "https://invalid/job/x", "/job/a%5cb", "/job/%0A", "/job//x", None]:
            self.assertIsNone(w.job_url(HOME, path))
        with self.assertRaises(ValueError):
            w.root("tenant.evil", "wd5", "External")

    def test_body_and_expiry(self):
        requests = []
        def read(req):
            requests.append(req)
            return dict(jobPostings=[job(), job(PATH+"2", "Posted Yesterday"), job(PATH+"3","Posted 2 Days Ago"),
                                     job(PATH+"4","Posted 30+ Days Ago"), job(PATH+"5", "unknown"), job("../bad")])
        data = w.load("nvidia", w.SITES["nvidia"], NOW, read)
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0].get_method(), "POST")
        self.assertEqual(requests[0].full_url, "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs")
        self.assertEqual([json.loads(r.data)["searchText"] for r in requests], ["software", "data"])
        self.assertTrue(all(json.loads(r.data)["limit"]==20 for r in requests))
        self.assertEqual(len(data["jobs"]), 5)
        rows, stats = d.extract(BOARD, data, NOW, CONFIG, {})
        self.assertEqual(len(rows), 2)
        self.assertEqual(stats["undated"], 1)
        self.assertEqual(rows[0]["url"], HOME+PATH)
        self.assertEqual(rows[1]["postedDay"], "2026-12-21")
        self.assertGreater(rows[0]["h1b"], 0)
        self.assertFalse(d.active(rows[0], rows[0]["posted"]+d.TTL))

    def test_partial_and_throttle(self):
        calls = []
        def read(req):
            if req == w.RECENT:
                return []
            if not isinstance(req, Request):
                raise OSError()
            calls.append(req)
            if len(calls)>1:
                raise TimeoutError()
            return {"jobPostings":[job()]}
        with TemporaryDirectory() as tmp, patch.object(d, "boards", return_value=[BOARD]), \
                patch.object(d.time, "time", return_value=NOW) as clock, patch.object(d.time, "sleep"):
            scan = d.collect(True, Path(tmp), read)
            self.assertEqual(scan["stats"]["workday:nvidia"]["detailErrors"], 1)
            clock.return_value += 1200
            self.assertEqual(d.collect(True, Path(tmp), read)["jobs"], scan["jobs"])
            self.assertEqual(len(calls),2)
            clock.return_value += 3600
            self.assertEqual(d.collect(True, Path(tmp), read)["jobs"], scan["jobs"])
            self.assertEqual(len(calls),3)
            clock.return_value += 600
            d.collect(True, Path(tmp), read)
            self.assertEqual(len(calls),3)
            clock.return_value = NOW + d.TTL
            self.assertEqual(d.collect(True, Path(tmp), read)["jobs"], [])

    def test_review_boundaries(self):
        hit = dict(company="Spoof", title="Software Engineer", locations=["New York"], platform="workday",
                   firstSeenAt=NOW-60, jobId=PATH, applyUrl=HOME+PATH)
        results = w.review_links([hit,hit,dict(hit,applyUrl="https://evil.test"+PATH),
                                  dict(hit,jobId=PATH+"1",applyUrl=HOME+PATH+"1",firstSeenAt=NOW-d.TTL),
                                  dict(hit,jobId=PATH+"2",applyUrl=HOME+PATH+"2",postedAt=NOW-d.TTL)],
                                 NOW, d.stamp, CONFIG)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["company"], "NVIDIA")
        self.assertNotIn("posted",results[0])

    def test_deadline(self):
        with TemporaryDirectory() as tmp, patch.object(d, "boards", return_value=[BOARD]), \
                patch.object(d.time,"time",return_value=NOW):
            scan=d.collect(True,Path(tmp),self.fail,deadline=0)
            self.assertTrue(scan["partial"])
            self.assertIn("error",scan["stats"]["workday:nvidia"])


class WeeklyTests(unittest.TestCase):
    def test_matching_approval_and_restriction(self):
        self.assertEqual(e.evidence("NVIDIA, Inc."),e.evidence("Nvidia"))
        self.assertEqual(e.evidence("Cisco")[0],"Cisco Systems")
        for name in ("Nvidia Power", "NVIDIA Staffing", "Current", "AI", "Unknown", "Remote"):
            self.assertIsNone(e.evidence(name))
        row=dict(company="NVIDIA",title="Software Engineer")
        e.tag(row)
        d.enrich(row, "We cannot sponsor visas.", CONFIG)
        self.assertTrue(row["h1b"] and row["visaWarning"])
        self.assertEqual(row["sponsorship"],"warning")

    def test_two_weeks(self):
        names=["employer%03d"%i for i in range(125)]
        names2=["startup%03d"%i for i in range(64)]
        history={n:[n.title(),50,2026] for n in names}
        calls=[]
        def reader(url):
            calls.append(url)
            if url==e.YC:
                return [hiring(n) for n in names2]+[hiring("backup")]
            kind=url.split("/")[-1].split(".")[0]
            return [dict(ats=kind,slug=t,status="live") for t in names+names2+["../foo"]] + [
                dict(ats=kind,slug="backup",status="dead")]
        def fresh(prior,now):
            return e.weekly(prior,[("ashby", names[0], names[0])],now,reader,lambda:True)
        with patch.object(e,"HISTORY",history):
            a=fresh({}, NOW)
            self.assertEqual(len(a["boards"]),40)
            self.assertEqual(sum(bool(b[3]) for b in a["boards"]),12)
            self.assertEqual(a["pages"],[["Backup","backup"]])
            self.assertNotIn(names[0],[b[1] for b in a["boards"]])
            self.assertEqual(a,fresh(a,NOW+86400))
            self.assertEqual(len(calls),4)
            b=fresh(a,NOW+604800)
            self.assertFalse({r[1] for r in a["boards"]} & {r[1] for r in b["boards"]})
            self.assertEqual(b["boards"],fresh({},NOW+604800)["boards"])

    def test_untrusted_directory_and_failure(self):
        one=hiring("example")
        self.assertEqual(e.yc_companies([dict(one,website="https://unrelated.test/"),
                                         dict(one,regions=["France"]), dict(one,isHiring=False)]),{})
        current=dict(week="2026-12-14",boards=[["lever","example","Example","example"],
                                                ["ashby","../example","Example","example"]])
        result=e.weekly(current,[],NOW,lambda u:[],lambda:True)
        self.assertTrue(result["stale"])
        self.assertEqual(result["boards"],current["boards"][:1])
        self.assertEqual(result,e.weekly(result,[],NOW+60,self.fail,lambda:True))

    def test_end_to_end_private_snapshot(self):
        def read(url):
            if isinstance(url,Request):
                return {"jobPostings":[job()]}
            if url==e.YC:
                return [hiring("example")]
            if url==e.OPEN+"ashby.json":
                return [dict(ats="ashby",slug="example",status="live")]
            if url==d.API["ashby"].format("example"):
                return {"jobs":[dict(id="x",title="Founding Engineer",location="New York",publishedAt=NOW-180,
                                     jobUrl="https://jobs.ashbyhq.com/example/x")]}
            return []
        with TemporaryDirectory() as tmp,patch.object(d,"boards",return_value=[BOARD]), \
                patch.object(d.time,"time",return_value=NOW),patch.object(d.time,"sleep"):
            d.collect(True,Path(tmp),read)
            result=json.loads(cloud_runner.snapshot(Path(tmp)))["discovery.json"]
            self.assertEqual(len(result["jobs"]),2)
            self.assertIn("ashby:example",result["ycBoards"])
            self.assertTrue(result["jobs"][1]["weekly"] and result["jobs"][1]["yc"])
            self.assertNotIn("HISTORY",result)
            self.assertIn("h1bName",result["jobs"][0])

    def test_update_preserves_mode(self):
        for cloud in (True,False):
            with patch.object(mac.sys,"platform","darwin"),patch.object(mac.sys,"argv",["mac.py","update"]), \
                    patch.object(mac,"install") as install,patch.object(mac,"cloud_enabled",return_value=cloud), \
                    patch.object(mac.os,"execv") as switch:
                mac.main()
                self.assertEqual(install.called,not cloud)
                self.assertEqual(switch.called,cloud)
                if cloud:
                    self.assertTrue(switch.call_args[0][1][-1].endswith("cloud_setup.py"))


if __name__=="__main__":
    unittest.main()
