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
        self.repo = setup.REPO
        self.setup_key = "github_pat_" + "x" * 40
        self.sync_key = "github_pat_" + "y" * 40
        self.client = setup.Client("/usr/bin/gh", self.setup_key)
        self.cfg = dict(gh="/usr/bin/gh", repo=self.repo, identity=42, commit="a"*40)
        self.meta = dict(full_name=self.repo, private=True, visibility="private", fork=False,
                         default_branch="main", id=42, owner=dict(type="User", login=setup.OWNER))

    def test_cloud_grace_and_timezones(self):
        stamp=runner.discovery.stamp
        self.assertEqual(mac.schedule(stamp("2026-12-29T16:30Z")),
                         (stamp("2026-12-29T01:23Z"),stamp("2026-12-29T19:23Z")))
        self.assertEqual(mac.schedule(stamp("2026-12-29T17:08Z"))[0], stamp("2026-12-29T16:23Z"))
        self.assertEqual(mac.schedule(stamp("2026-07-18T16:00Z"))[1], stamp("2026-07-20T15:23Z"))
        self.assertFalse(mac.cloud_health({"snapshot":stamp("2026-12-29T01:24Z")},
                                          stamp("2026-12-29T15:00Z"))["late"])

    def test_free_fallback(self):
        stamp=runner.discovery.stamp
        now=stamp("2026-12-29T21:40Z")
        save=runner.discovery.save
        save(self.folder/"cloud.json", self.cfg)
        save(self.folder/"sync.json", dict(snapshot=now-72000,checked=now))
        save(self.folder/"discovery.json", dict(generated=now-72000))
        states = {k:dict(busy=False, finished=0) for k in ("jobs", "leads")}
        with patch.multiple(mac, DATA=self.folder, STATES=states), patch("time.time", return_value=now), \
                patch("threading.Thread") as worker:
            self.assertFalse(mac.fallback_due(stamp("2026-12-29T16:59Z")))
            self.assertFalse(mac.fallback_due(stamp("2027-01-02T21:30Z")))
            self.assertEqual(mac.start_sweep("leads")[0],204)
            self.assertTrue(mac.snapshot()["sync"]["late"])
            self.assertEqual(mac.start_sweep("jobs")[0],202)
            self.assertEqual(worker.call_count,1)
            self.assertEqual(worker.call_args.kwargs["args"][0],"jobs")
            save(self.folder/"discovery.json",dict(generated=now))
            self.assertFalse(mac.fallback_due(now))
            save(self.folder/"sync.json",dict(snapshot=now,checked=now))
            self.assertFalse(mac.snapshot()["sync"]["late"])

    def test_private_run_summary(self):
        sample=dict(head_sha=self.cfg["commit"],created_at="2026-12-29T16:23:00Z",
                    event="schedule",conclusion="failure")
        def status(row):
            with patch.object(setup,"gh",side_effect=['{"state":"active"}',json.dumps({"workflow_runs":[row]})]):
                return setup.workflow_status(self.client,self.cfg)
        self.assertIn("failure",status(sample))
        self.assertIn("differs",status(dict(sample,head_sha="x")))
        with patch.object(setup,"gh",return_value='{"state":"disabled_manually"}'):
            self.assertIn("disabled",setup.workflow_status(self.client,self.cfg))

    def test_readonly_diagnosis(self):
        now=runner.discovery.stamp("2026-12-29T21:40Z")
        runner.discovery.save(self.folder/"cloud.json",self.cfg)
        runner.discovery.save(self.folder/"sync.json",dict(checked=now,snapshot=now-72000,artifact=1))
        item=dict(id=1,name=runner.NAME,expired=False,created_at="2026-12-29T01:26:00Z",
                  workflow_run=dict(head_branch="main",head_sha=self.cfg["commit"],head_repository_id=42))
        with patch.object(mac,"DATA",self.folder), patch("time.time",return_value=now), \
                patch.object(setup,"reader_for",return_value=self.client),patch.object(setup,"verify_reader"), \
                patch.object(setup,"workflow_status",return_value="Scheduled run"), \
                patch.object(setup,"gh",return_value=json.dumps({"artifacts":[item]})) as api, \
                redirect_stdout(io.StringIO()) as out:
            setup.diagnose()
            self.assertIn("overdue",out.getvalue())
            self.assertNotIn(self.sync_key,out.getvalue())
            self.assertEqual(api.call_count,1)
            self.assertNotIn("--method",api.call_args.args)

    def test_bundle(self):
        setup.stage(self.folder)
        self.assertNotIn("profile", (self.folder/"config.toml").read_text())
        self.assertFalse((self.folder/"jobs.db").exists())
        self.assertFalse((self.folder/"search.key").exists())
        self.assertTrue((self.folder/"data/open-jobs-data-LICENSE.txt").is_file())
        subprocess.run([sys.executable, "-c", "from jobwatch import discovery as d; "
                        "kinds=[b[0] for b in d.boards(True)]; assert kinds.count('jobright') == 2; "
                        "assert sum(k in d.DIRECT for k in kinds)>=630; assert kinds.count('workday')>=42; "
                        "assert d.employers.evidence('Nvidia'); assert len(d.STARTUPS)>=130"],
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
                patch.object(setup, "keychain", return_value=self.sync_key), patch.object(setup, "download", return_value=data), patch("threading.Thread") as worker:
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
            self.assertTrue(args[-1].startswith(setup.BASE))
            if args[-1].endswith("git/ref/heads/main"):
                return json.dumps({"object":{"sha":git("rev-parse", "main")}})
            return json.dumps(meta)
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=bare).decode().strip()
        env = dict(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url."+bare.as_uri()+".insteadOf",
                   GIT_CONFIG_VALUE_0="https://github.com/"+self.repo+".git", GIT_ALLOW_PROTOCOL="file")
        with patch.object(self.client, "env", return_value=env), patch.object(setup, "gh", side_effect=api) as calls, \
                patch.object(runner, "gh", side_effect=api):
            one = setup.publish(self.client, record)
            two = setup.publish(self.client, record)
            self.assertEqual(one, two)
            self.assertFalse(any("user/repos" in c.args for c in calls.call_args_list))
            with self.assertRaisesRegex(SystemExit, "empty"):
                setup.publish(self.client, self.folder/"no-record.json")
            self.assertNotIn("github_pat_", record.read_text())
            self.assertEqual(git("rev-list", "--count", "main"), "1")
            self.assertEqual(set(git("ls-tree", "-r", "--name-only", "main").splitlines()),
                             set(setup.FILES) | {"companies.txt", "config.toml", ".github/workflows/collect.yml"})
            self.assertNotIn("profile", git("show", "main:config.toml"))
            record.write_text(json.dumps(dict(one, commit="0"*40)))
            with self.assertRaises(SystemExit):
                setup.publish(self.client, record)

    def test_organization_or_other_owner_stops_before_git(self):
        for owner in [dict(type="Organization",login=setup.OWNER), dict(type="User",login="Other")]:
            data = json.dumps(dict(self.meta, owner=owner))
            with patch.object(setup,"gh",return_value=data), patch.object(runner,"gh",return_value=data), \
                    patch.object(setup, "stage") as stage, self.assertRaisesRegex(SystemExit,"personal"):
                setup.publish(self.client, self.folder/"record.json")
            stage.assert_not_called()

    def test_cli_isolation(self):
        env = dict(GH_TOKEN="global", GITHUB_TOKEN="global", GH_DEBUG="api", GH_CONFIG_DIR="/old",
                   GH_REPO="org/repo", GIT_CONFIG_COUNT="3", GIT_TRACE="1", HTTPS_PROXY="old")
        with patch.dict(os.environ, env), patch.object(subprocess, "run") as call:
            runner.gh(self.client, "api", setup.BASE)
            args = call.call_args.args[0]
            child = call.call_args.kwargs["env"]
            self.assertEqual(child["GH_TOKEN"], self.setup_key)
            self.assertNotIn(self.setup_key, str(args))
            self.assertEqual(child["GH_CONFIG_DIR"], child["HOME"])
            self.assertNotIn(child["HOME"], ["/old", str(Path.home())])
            self.assertEqual(child["GIT_CONFIG_GLOBAL"], os.devnull)
            self.assertFalse(set(env).intersection(child) - {"GH_TOKEN", "GH_CONFIG_DIR"})
            self.assertEqual(os.environ["GH_TOKEN"], "global")
            call.reset_mock()
            with self.assertRaises(ValueError):
                runner.gh("/usr/bin/gh", "api", setup.BASE)
            for value in ("", "ghp_classic", "github_pat_"+"X"*30+"\nhi"):
                with self.assertRaises(ValueError):
                    setup.Client("/usr/bin/gh",value)
            call.assert_not_called()

    def test_keychain_stdin_and_verify(self):
        with patch.object(subprocess, "run") as call:
            call.return_value.stdout = self.sync_key.encode()
            self.assertEqual(setup.keychain(self.sync_key),self.sync_key)
            self.assertIn(self.sync_key.encode(),call.call_args_list[0].kwargs["input"])
            self.assertNotIn(self.sync_key,str([c.args for c in call.call_args_list]))
            call.return_value.stdout = b""
            with self.assertRaises(ValueError):
                setup.keychain(self.sync_key)

    def test_setup_and_renew(self):
        key = self.folder/"key"
        key.write_text("dummy-token")
        def api(client, cmd, *args, **kwargs):
            if cmd == "secret":
                return b""
            if args[-1].endswith("git/ref/heads/main"):
                return json.dumps({"object":{"sha":self.cfg["commit"]}})
            if "variables?" in args[-1]:
                return '{"variables":[]}'
            return json.dumps(self.meta)
        with patch.object(setup, "in_window", return_value=True), \
                patch.object(setup.shutil, "which", return_value=self.cfg["gh"]), \
                patch.object(setup, "gh", side_effect=api) as request, patch.object(runner,"gh",side_effect=api), \
                patch.object(setup, "usage"), patch.object(setup, "publish", return_value=self.cfg) as publish, \
                patch.object(setup, "prompt", side_effect=[self.setup_key,self.setup_key,self.sync_key,self.sync_key]), \
                patch.object(setup,"keychain") as save_token, \
                patch.multiple(mac, DATA=self.folder, KEY=key), patch.object(mac, "stop"), \
                patch.object(mac, "install") as install, patch("builtins.input", side_effect=["", "FREE"]):
            setup.setup("usage")
            setup.setup()
            publish.assert_not_called()
            install.assert_not_called()
            save_token.assert_not_called()
            setup.setup()
            self.assertTrue(mac.cloud_enabled())
            install.assert_called_once()
            save_token.assert_called_once_with(self.sync_key)
            secret = [c for c in request.call_args_list if "secret" in c.args]
            self.assertEqual(len(secret), 1)
            self.assertEqual(secret[0].kwargs["data"], b"dummy-token")
            self.assertNotIn("dummy-token", str([c.args for c in request.call_args_list]))
            saved = (self.folder/"cloud.json").read_text()
            self.assertNotIn("dummy-token", saved)
            self.assertNotIn("github_pat_", saved)
            self.assertIn(setup.BASE+"/actions/workflows/collect.yml/dispatches", request.call_args.args)
            request.reset_mock()
            setup.setup("renew")
            self.assertEqual(save_token.call_count,2)
            self.assertEqual(request.call_count,1)
            self.assertIn("artifacts?", request.call_args.args[-1])
            install.assert_called_once()

    def test_same_token_never_persisted(self):
        key = self.folder/"key"
        key.write_text("dummy-token")
        with patch.object(setup.shutil, "which", return_value=self.cfg["gh"]), \
                patch.object(setup, "usage"), patch.object(setup, "publish", return_value=self.cfg), \
                patch.object(setup, "prompt", return_value=self.setup_key), \
                patch.object(setup, "keychain") as save_token, patch.multiple(mac, DATA=self.folder, KEY=key), \
                patch("builtins.input", return_value="FREE"), self.assertRaisesRegex(SystemExit,"different"):
            setup.setup()
        save_token.assert_not_called()
        self.assertFalse((self.folder/"cloud.json").exists())

    def test_activation_rechecks_head(self):
        for exists in (True, False):
            variables = [{"name":"JOBWATCH_COMMIT"}] if exists else []
            with patch.object(setup,"remote"), patch.object(setup, "gh", side_effect=[
                json.dumps(dict(object=dict(sha=self.cfg["commit"]))), json.dumps(dict(variables=variables)), b""
            ]) as calls:
                setup.activate(self.client,self.cfg)
                self.assertIn("PATCH" if exists else "POST", calls.call_args.args)
        with patch.object(setup,"remote"), patch.object(setup,"gh",return_value='{"object":{"sha":"other"}}') as calls:
            with self.assertRaises(ValueError):
                setup.activate(self.client,self.cfg)
            calls.assert_called_once()

    def test_usage_read_only_does_not_infer_missing_values(self):
        key = self.folder/"key"
        key.write_text("example-only")
        report = io.StringIO()
        replies = [json.dumps(dict(active_caches_size_in_bytes=5000000, active_caches_count=1)),
                   json.dumps(dict(total_count=2, artifacts=[dict(expired=False, size_in_bytes=3500000),
                                                             dict(expired=True, size_in_bytes=5000000)]))]
        with patch.object(setup, "gh", side_effect=replies) as calls, patch.object(mac, "KEY", key), \
                patch.object(setup, "urlopen", side_effect=ValueError()) as public, \
                patch.object(setup.budget, "usage", return_value=dict(account=dict(
                    plan_usage=42, plan_limit=1000, paygo_usage=0))), redirect_stdout(report):
            setup.usage(self.client)
        self.assertTrue(all(c.args[1]=="api" and len(c.args)==3 and c.args[-1].startswith(setup.BASE)
                            for c in calls.call_args_list))
        self.assertTrue(all("Authorization" not in c.args[0].headers for c in public.call_args_list))
        self.assertIn("Cache unavailable", report.getvalue())
        self.assertIn("5.00 MB", report.getvalue())
        self.assertIn("3.50 MB", report.getvalue())
        self.assertIn("42 of 1000", report.getvalue())
        self.assertNotIn("example-only", report.getvalue())


if __name__ == "__main__":
    unittest.main()
