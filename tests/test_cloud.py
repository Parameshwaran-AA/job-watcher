from contextlib import chdir, redirect_stdout
import io
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cloud_setup as setup
import cloud_runner as runner
import mac


class Cloud(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.repo = "example/job-watch-private"
        self.meta = dict(full_name=self.repo, private=True, visibility="private", fork=False,
                         default_branch="main", id=42)

    def test_bundle(self):
        setup.stage(self.folder)
        self.assertNotIn("profile", (self.folder/"config.toml").read_text())
        self.assertFalse((self.folder/"jobs.db").exists())
        self.assertFalse((self.folder/"search.key").exists())
        subprocess.run([sys.executable, "-c", "import cloud_runner as c; assert len(c.discovery.boards(True))>=300"],
                       cwd=self.folder,check=True)

    def test_privacy(self):
        for update in [dict(private=False),dict(visibility="public"),dict(id=123),dict(fork=True)]:
            with patch.object(runner,"gh",return_value=json.dumps(dict(self.meta,**update))) as request:
                with self.assertRaises(ValueError):
                    runner.download("gh", self.repo, 42)
                request.assert_called_once()

    def test_limits(self):
        items = dict(total_count=10, artifacts=[dict(expired=False, size_in_bytes=20)]*10)
        with patch.object(runner,"gh",side_effect=[json.dumps(self.meta),json.dumps(items)]):
            with self.assertRaises(ValueError):
                runner.download("gh", self.repo, 42, True)
        runner.discovery.save(self.folder/"discovery.json",dict(jobs=[],bad="x"*runner.LIMIT))
        with self.assertRaises(ValueError):
            runner.snapshot(self.folder)

    def test_roundtrip(self):
        now=int(time.time())
        job=dict(found=now-20,posted=now-30,inbox="hidden",recruiter="hidden",questions=["hidden"])
        runner.discovery.save(self.folder/"discovery.json",dict(generated=now,jobs=[job,dict(job,posted=now-172800)]))
        (self.folder/"search.key").write_text("hidden")
        raw=runner.snapshot(self.folder)
        self.assertNotIn(b"hidden",raw)
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,"w") as arc:
            arc.writestr("snapshot.json",raw)
        listing=dict(total_count=1, artifacts=[dict(id=9,expired=False,name=runner.NAME,size_in_bytes=500,
                     workflow_run=dict(head_branch="main",head_repository_id=42))])
        with patch.object(runner,"gh",side_effect=[json.dumps(self.meta),json.dumps(listing),stream.getvalue()]):
            data=runner.download("gh",self.repo,42)
        new=self.folder/"new"
        self.assertEqual(runner.restore(new,data),["discovery.json"])
        self.assertEqual(len(json.loads((new/"discovery.json").read_text())["jobs"]),1)
        self.assertFalse(runner.restore(new,data))
        with self.assertRaises(ValueError):
            runner.restore(new,{"../test":{}})


    def test_rejects_bad_archives_and_skips_repeated_downloads(self):
        item = dict(id=99, expired=False, name=runner.NAME, size_in_bytes=100, digest="sha256:wrong",
                    workflow_run=dict(head_branch="main", head_repository_id=42, head_sha="a"*40))
        responses = [json.dumps(self.meta), json.dumps(dict(total_count=1, artifacts=[item]))]
        with patch.object(runner, "gh", side_effect=responses+[b"invalid"]):
            with self.assertRaisesRegex(ValueError, "metadata"):
                runner.download("gh", self.repo, 42, commit="a"*40)
        with patch.object(runner, "gh", side_effect=responses):
            self.assertIsNone(runner.download("gh", self.repo, 42, previous=99))
        with patch.object(runner, "gh", side_effect=responses):
            self.assertEqual(runner.download("gh", self.repo, 42, commit="b"*40), {})

    def test_no_duplicate_mac_schedule_and_sync_preserves_manual(self):
        now = runner.discovery.stamp("2026-12-18T18:00Z")
        save = runner.discovery.save
        old = dict(url="https://www.linkedin.com/jobs/view/777", found=now-500, posted=now-600)
        job = dict(id="demo", found=now-100, posted=now-200, url="https://example.org")
        save(self.folder/"leads.json", dict(generated=now-100, leads=[old, dict(old, url="other", found=now-172800)]))
        save(self.folder/"discovery.json", dict(generated=now-100, jobs=[dict(job, questions=["local"])]))
        save(self.folder/"cloud.json", dict(repo=self.repo, identity=42, gh="/usr/bin/gh", commit="a"*40))
        data = {"discovery.json": dict(generated=now-20, jobs=[job]),
                "leads.json": dict(generated=now-30, leads=[], review=[])}
        states = {k:dict(busy=False, finished=0) for k in ("jobs", "leads")}
        with patch.multiple(mac, DATA=self.folder, STATES=states), patch("time.time", return_value=now), \
                patch.object(setup, "download", return_value=data), patch("threading.Thread") as worker:
            setup.sync()
            self.assertEqual(mac.snapshot()["sync"]["snapshot"], now-20)
            self.assertEqual(mac.start_sweep("jobs")[0], 204)
            self.assertEqual(mac.start_sweep("leads")[0], 204)
            worker.assert_not_called()
            self.assertEqual(mac.start_sweep("jobs", manual=True)[0], 202)
        self.assertEqual(json.loads((self.folder/"leads.json").read_text())["leads"], [old])
        self.assertEqual(json.loads((self.folder/"discovery.json").read_text())["jobs"][0]["questions"], ["local"])

    def test_cloud_schedule_and_credit_pause(self):
        now = runner.discovery.stamp("2026-12-18T19:24Z")
        prior = {"discovery.json": dict(generated=now-10000, jobs=[])}
        with chdir(self.folder), patch("time.time", return_value=now) as clock, \
                patch.dict(os.environ, GITHUB_REPOSITORY=self.repo, GITHUB_REPOSITORY_ID="42",
                           GITHUB_SHA="a"*40, TAVILY_API_KEY="fake-key"), \
                patch.object(runner, "download", return_value=prior) as get, \
                patch.object(runner.leads, "lookup", side_effect=runner.budget.Paused()) as lookup, \
                patch.object(runner.discovery, "collect", return_value=dict(stats={"feed": {}}, jobs=[], generated=now)):
            runner.main("restore")
            self.assertTrue(Path("ready").exists())
            runner.main("collect")
            lookup.assert_called_once()
            result = Path("snapshot.json").read_text()
            self.assertIn("Paused by usage check", result)
            self.assertNotIn("fake-key", result)
            get.return_value = json.loads(result)
            clock.return_value += 6000
            runner.main("restore")
            self.assertFalse(Path("ready").exists())
            clock.return_value = runner.discovery.stamp("2026-12-19T19:00Z")
            runner.main("restore")
            self.assertFalse(Path("ready").exists())
            self.assertEqual(get.call_count, 2)

    def test_publish_isolated_git_and_resume(self):
        # Redirect git to an empty local bare repo. No GitHub login or network.
        bare = self.folder/"private.git"
        subprocess.run(["git", "init", "--bare", "-q", "-b", "main", str(bare)], check=True)
        record = self.folder/"identity.json"
        meta = dict(self.meta, full_name=self.repo)
        def api(binary, cmd, *args):
            if "user/repos" in args:
                self.assertIn("private=true", args)
            if args[-1].endswith("git/ref/heads/main"):
                return json.dumps({"object":{"sha":git("rev-parse", "main")}})
            return json.dumps(meta)
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=bare).decode().strip()
        env = dict(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url."+bare.as_uri()+".insteadOf",
                   GIT_CONFIG_VALUE_0="https://github.com/"+self.repo+".git", GIT_ALLOW_PROTOCOL="file")
        with patch.dict(os.environ, env), patch.object(setup, "gh", side_effect=api) as calls, \
                patch.object(runner, "gh", side_effect=api):
            one = setup.publish("/usr/bin/gh", self.repo, record)
            two = setup.publish("/usr/bin/gh", self.repo, record)
            self.assertEqual(one, two)
            self.assertEqual(sum("user/repos" in c.args for c in calls.call_args_list), 1)
            self.assertEqual(git("rev-list", "--count", "main"), "1")
            self.assertEqual(set(git("ls-tree", "-r", "--name-only", "main").splitlines()),
                             set(setup.FILES) | {"companies.txt", "config.toml", ".github/workflows/collect.yml"})
            self.assertNotIn("profile", git("show", "main:config.toml"))
            record.write_text(json.dumps(dict(one, commit="0"*40)))
            with self.assertRaises(SystemExit):
                setup.publish("/usr/bin/gh", self.repo, record)

    def test_installer_billing_gate_and_secret_channel(self):
        key = self.folder/"key"
        key.write_text("dummy-token")
        cfg = dict(gh="/usr/bin/gh", repo="Parameshwaran-AA/job-watch-private", identity=42, commit="a"*40)
        with patch.object(setup, "in_window", return_value=True), \
                patch.object(setup.shutil, "which", return_value=cfg["gh"]), \
                patch.object(setup, "gh", return_value=b"Parameshwaran-AA") as request, \
                patch.object(setup, "usage"), patch.object(setup, "publish", return_value=cfg) as publish, \
                patch.multiple(mac, DATA=self.folder, KEY=key), patch.object(mac, "stop"), \
                patch.object(mac, "install") as install, patch("builtins.input", side_effect=["", "FREE"]):
            setup.setup("usage")
            setup.setup()
            publish.assert_not_called()
            install.assert_not_called()
            setup.setup()
            self.assertTrue(mac.cloud_enabled())
            install.assert_called_once()
            secret = [c for c in request.call_args_list if "secret" in c.args]
            self.assertEqual(len(secret), 1)
            self.assertEqual(secret[0].kwargs["data"], b"dummy-token")
            self.assertNotIn("dummy-token", str([c.args for c in request.call_args_list]))
            self.assertNotIn("dummy-token", (self.folder/"cloud.json").read_text())
            self.assertEqual(request.call_args.args[1:4], ("workflow", "run", "collect.yml"))

    def test_usage_read_only_does_not_infer_missing_values(self):
        key = self.folder/"key"
        key.write_text("example-only")
        report = io.StringIO()
        replies = [ValueError(), json.dumps(dict(active_caches_size_in_bytes=5000000, active_caches_count=1)),
                   json.dumps(dict(total_count=2, artifacts=[dict(expired=False, size_in_bytes=3500000),
                                                             dict(expired=True, size_in_bytes=5000000)])),
                   ValueError(), ValueError()]
        with patch.object(setup, "gh", side_effect=replies) as calls, patch.object(mac, "KEY", key), \
                patch.object(setup.budget, "usage", return_value=dict(account=dict(
                    plan_usage=42, plan_limit=1000, paygo_usage=0))), redirect_stdout(report):
            setup.usage("gh", "example")
        self.assertTrue(all(c.args[1]=="api" and len(c.args)==3 for c in calls.call_args_list))
        self.assertIn("Account totals unavailable", report.getvalue())
        self.assertIn("5.00 MB", report.getvalue())
        self.assertIn("3.50 MB", report.getvalue())
        self.assertIn("42 of 1000", report.getvalue())
        self.assertNotIn("example-only", report.getvalue())


if __name__ == "__main__":
    unittest.main()
