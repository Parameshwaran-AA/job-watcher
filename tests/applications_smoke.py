"""Chromium against fictional forms and a local dashboard. No external requests."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import mac
from jobwatch import applications as a, lever_form as lever, practice
from test_applications import job


def forms(browser):
    with practice.practice() as (server,row):
        slots=[]
        def attempt():
            return lever.run(browser,row,practice.RULES,lambda:slots.append(1))
        for extra in ['<label>Another question<input name="other" required></label>',
                      '<input type="password" name="password">',
                      '<div>By submitting this form you agree</div>',
                      '<script src="/captcha.js"></script>',
                      '<button type="submit" formaction="/another">Continue</button>',
                      '<label>Eligibility<select name="eligibility"><option>Yes</option></select></label>']:
            server.form = practice.FORM.replace("</form>",extra+"</form>")
            try:
                attempt()
            except a.Review:
                continue
            raise AssertionError(extra)
        for form in [practice.FORM.replace("Remote US","Remote CA"),
                     practice.FORM.replace('method="post"','method="post" action="/wrong"'),
                     practice.FORM.replace("Software Engineer","Other title")]:
            server.form=form
            try:
                attempt()
            except a.Review:
                continue
            raise AssertionError("Unrecognized form allowed")
        assert not slots and not server.posts
        server.form=practice.FORM
        server.redirect=None
        server.receipt="<h2>Thanks</h2>"
        assert not attempt()
        server.receipt="<h2>Application received!</h2><div>Error processing your information</div>"
        assert not attempt()
        server.receipt="<h2>Application submitted!</h2>"
        assert attempt()
        assert len(slots)==len(server.posts)==3


def dashboard(browser,folder):
    with patch.multiple(a,PRIVATE=folder/"applications",APP=folder), \
            mac.ThreadingHTTPServer(("127.0.0.1",0),mac.Dashboard) as server, \
            patch.multiple(mac,PORT=server.server_port,DATA=folder):
        a.prepare()
        (a.PRIVATE/"enabled").write_text("fixture")
        now=int(time.time())
        with a.journal() as db:
            for n,status in enumerate(["confirmed","review","uncertain"]):
                a.record(db,dict(job(n),posted=now-10),now,status,"sample")
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            page=browser.new_page()
            url=f"http://127.0.0.1:{server.server_port}/"
            page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url) else r.abort())
            (folder/"cloud.json").write_text("{}")
            (folder/"sync.json").write_text(json.dumps(dict(checked=now,snapshot=now-7*86400,run="Scheduled run failed")))
            page.goto(url)
            page.wait_for_function('document.querySelector("#cloudInfo").textContent.includes("overdue")',timeout=5000)
            assert "Scheduled run failed" in page.inner_text("#cloudInfo")
            page.wait_for_selector("#autoPause:visible",timeout=5000)
            page.wait_for_function("Object.values(readTracker()).length === 1")
            assert "2/5" in page.inner_text("#autoState")
            page.click("#autoPanel summary")
            assert "uncertain" in page.inner_text("#autoLog")
            page.click("#autoPause")
            page.wait_for_selector("#autoPause",state="hidden")
            assert not a.summary(now)["enabled"]
            page.evaluate("""j=>{let rows=readTracker();let first=Object.values(rows)[0];
                first.notes="private";first.stage="screen";rows[j.id]={...j,stage:"applied"};
                persist(rows)}""", job(5))
            page.wait_for_timeout(600)
            with a.journal() as db:
                assert not a.available(db,job(5),now)
            page.reload()
            page.wait_for_selector("#autoPanel:visible")
            records=page.evaluate("readTracker()")
            assert len(records)==2 and records[job(0)["id"]]["stage"]=="screen"
            assert records[job(0)["id"]]["notes"]=="private"
            assert "private" not in json.dumps(a.summary(now))
            assert page.evaluate("""async()=> (await fetch('/api/applications',{method:'POST',
              headers:{'Content-Type':'application/json','X-Job-Watch':'1'},body:'{"enable":true}'})).status""")==400
            page.close()
        finally:
            server.shutdown()


if __name__=="__main__":
    exe=os.environ.get("CHROMIUM_PATH")
    practice.demo(exe)
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        browser=pw.chromium.launch(executable_path=exe)
        forms(browser)
        dashboard(browser,Path(tmp))
        browser.close()
    print("Application browser checks passed.")
