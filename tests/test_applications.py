"""No network or real user files. Exercise the same journal used by the worker."""
import concurrent.futures
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from jobwatch import applications as a, discovery as d

NOW = d.stamp("2026-12-23T17:00Z")


def job(n):
    uid = f"00000000-1234-4567-89ab-{n:012d}"
    board = f"acme{n}"
    url = f"https://jobs.lever.co/{board}/{uid}"
    return dict(id=f"lever:{board}:{uid}",company=board,url=url,source="lever",title="Software Engineer",
                us=True,location="Remote US",posted=NOW-30,found=NOW-10,sponsorship="mentioned")


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.multiple(a,APP=self.root,PRIVATE=self.root/"applications"))
        self.clock = self.enterContext(patch.object(a.time,"time",return_value=NOW))
        (self.root/"local").mkdir()
        self.batch = self.root/"local/discovery.json"
        self.jobs = [job(n) for n in range(9)]
        self.save()
        a.prepare()
        self.pdf = self.root/"sample.pdf"
        self.pdf.write_bytes(b"%PDF-1.4 sample")
        self.config = a.PRIVATE/"rules.toml"
        self.config.write_text(f'''boards = {json.dumps([a.board(j) for j in self.jobs])}
locations = ["Remote US"]
max_years = 4
allow_unknown_sponsorship = false
[contact]
name = "Test Applicant"
email = "test@example.invalid"
phone = "5550109999"
[roles]
"Software Engineer" = "{self.pdf}"
[answers]
''')
        self.r = a.rules()
        self.marker = a.PRIVATE/"enabled"

    def save(self):
        self.batch.write_text(json.dumps(dict(generated=NOW,jobs=self.jobs)))

    def arm(self):
        a.enable(self.r)

    def test_disabled_and_window(self):
        a.tick(lambda *_:self.fail("disabled"))
        self.assertFalse(a.summary(NOW)["last"])
        self.arm()
        for date in ["2026-12-26T18:00Z","2026-12-27T18:00Z","2026-12-23T15:59Z","2026-12-24T04:00Z"]:
            self.clock.return_value=d.stamp(date)
            a.tick(lambda *_:self.fail("outside window"))
            self.assertFalse(a.summary(NOW)["last"])
        self.assertTrue(d.in_window(d.stamp("2026-07-13T15:00Z")))

    def test_max_and_reset(self):
        self.arm()
        for _ in range(9):
            a.tick(lambda j,r,gate:gate() or True)
        state = a.summary(NOW)
        self.assertEqual(state["used"],5)
        self.assertEqual(len(state["rows"]),5)
        self.assertEqual({x["status"] for x in state["rows"]},{"confirmed"})
        self.clock.return_value+=86400
        a.tick(lambda j,r,gate:gate() or True)
        self.assertEqual(a.summary(NOW+86400)["used"],1)
        self.assertEqual(len(a.summary(NOW)["rows"]),6)

    def test_concurrent_reservations(self):
        self.arm()
        def submit(j):
            try:
                a.reserve(j,self.r)
                return 1
            except a.Review:
                return 0
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(submit,self.jobs*2)),5)

    def test_disconnect_and_review(self):
        self.arm()
        def lost(j,r,gate):
            gate()
            raise TimeoutError("private text")
        a.tick(lost)
        a.tick(lambda *_: (_ for _ in ()).throw(a.Review("Unknown question")))
        state=a.summary(NOW)
        self.assertEqual(state["used"],1)
        self.assertEqual({x["status"] for x in state["rows"]},{"uncertain","review"})
        self.assertNotIn("private",str(state))
        self.assertNotIn("example.invalid",str(state))
        self.assertNotIn(str(self.pdf),str(state))

    def test_revalidate_at_send(self):
        self.arm()
        a.tick(lambda j,r,gate:a.pause() or gate())
        self.assertEqual(a.summary(NOW)["used"],0)
        self.arm()
        self.clock.return_value=d.stamp("2026-12-24T04:00Z")
        with self.assertRaises(a.Review):
            a.reserve(job(1),self.r)

    def test_pdf_or_config_change(self):
        self.arm()
        self.pdf.write_bytes(b"%PDF-1.4 revised")
        a.tick(lambda *_:True)
        self.assertFalse(self.marker.exists())
        self.config.chmod(0o644)
        with self.assertRaises(a.Review):
            a.rules()

    def test_scope_and_historical_priority(self):
        self.jobs[-1].update(h1bName="Acme",h1b=50)
        self.save()
        self.assertEqual(a.candidates(NOW)[0]["id"],job(8)["id"])
        for change in [dict(url="https://jobs.lever.co.fake/example"),dict(url=job(3)["url"]),
                       dict(source="workday"),dict(location="Remote Canada"),dict(title="Staff Software Engineer"),
                       dict(sponsorship="unknown",h1b=100),dict(visaWarning=True),dict(intern=True),
                       dict(over=True),dict(us=False),dict(expMin=6)]:
            self.assertTrue(a.reason(dict(job(0),**change),self.r))
        self.assertFalse(a.candidates(NOW+172800))

    def test_tracker_and_duplicate(self):
        self.arm()
        a.sync([job(0)["id"]])
        with self.assertRaises(a.Review):
            a.reserve(job(0),self.r)
        a.reserve(job(1),self.r)
        with self.assertRaises(a.Review):
            a.reserve(job(1),self.r)
        with self.assertRaises(ValueError):
            a.sync(["not an opening"])
        with a.journal() as db:
            repost = dict(job(2),id=job(2)["id"].replace("acme2","acme1"),url=job(2)["url"].replace("acme2","acme1"))
            self.assertFalse(a.available(db,repost,NOW+86400))

    def test_missing_receipt(self):
        self.arm()
        a.tick(lambda j,r,gate:gate() or False)
        self.assertEqual(a.summary(NOW)["rows"][0]["status"],"uncertain")


if __name__=="__main__":
    unittest.main()
