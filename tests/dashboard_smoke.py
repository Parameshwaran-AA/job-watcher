"""Optional browser test. Uses a temporary loopback server, fake data and no real searches."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import time
from unittest.mock import patch

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mac
from jobwatch import discovery, leads


def exercise(page, url, calls, folder):
    page.goto(url)
    page.wait_for_selector("#sweepAll:enabled")
    page.select_option("#topic", label="Backend engineer")
    page.click("#sweepAll")
    page.wait_for_selector("#list .row")
    page.wait_for_selector("#sweepAll:enabled")
    page.wait_for_selector("#miniList .row")
    assert len(calls) == 3 and all("backend engineer" in q for q in calls)
    assert page.locator("#miniList .row").count() == 3
    page.click("#togglePreview")
    assert page.locator("#miniList .row").count() == 4
    page.click("#startupsTab")
    page.wait_for_selector("#list .row")
    assert page.locator("#list .row").count() == 2
    page.check("#ycOnly")
    assert page.locator("#list .row").count() == 1
    page.fill("#keyword", "Python")
    row = page.locator("#list .row").first
    row.get_by_text("Save", exact=True).click()
    row.get_by_text("Contact", exact=True).click()
    assert "Company & founders" in page.inner_text("#peopleLinks")
    assert "Resend" in page.get_by_text("Recruiters ↗").get_attribute("href")
    page.fill("#recordPerson", "Sam Example")
    page.fill("#recordReceipt", "sample reference")
    page.fill("#recordResume", "Backend 1")
    page.fill("#recordVerified", "2020-12-10")
    page.fill("#recordLink", "sam@example.com")
    page.select_option("#recordStage", "referral")
    page.select_option("#recordKind", "Alumni or referral")
    page.fill("#recordLast", "2020-12-10")
    page.fill("#recordNext", "2020-12-17")
    page.fill("#recordNotes", 'Personal note, "private"')
    page.click("#draftNote summary")
    page.fill("#recordProof", "I built a backend service.")
    page.click("#makeDraft")
    assert "referral" in page.input_value("#messageDraft")
    assert page.get_attribute("#emailDraft", "href").startswith("mailto:sam@example.com")
    page.click("#saveRecord")
    assert page.is_visible("#dueBtn")
    # Exercise the confirmation without navigating to a real employer.
    page.locator("#list a.apply").first.evaluate(
        "(a)=>{a.addEventListener('click',e=>e.preventDefault());a.click()}")
    page.wait_for_selector("#modal")
    page.click("#mYes")
    page.click("#dueBtn")
    assert "Sam Example" in page.inner_text("#trackerList")
    assert "1 applied" in page.inner_text("#trackerSummary")
    page.click("#metrics summary")
    assert "YC startups" in page.inner_text("#funnel")
    with page.expect_download() as file:
        page.click("#downloadAll")
    backup = folder / "backup.csv"
    file.value.save_as(backup)
    page.click("[data-close=tracker]")
    page.click("#leadsTab")
    page.wait_for_selector("#links article")
    page.locator("#links article").first.get_by_text("Save", exact=True).click()
    page.click("#appliedBtn")
    assert page.locator("#trackerList .pr").count() == 2
    page.click("[data-close=tracker]")
    page.click("#startupsTab")
    page.wait_for_selector("#list .row")
    page.click("#linkBox summary")
    page.fill("#externalUrl", "https://example.org/engineering")
    page.fill("#externalCompany", "Sample")
    page.fill("#externalTitle", "Backend Engineer")
    page.click("#externalForm button")
    page.click("#saveRecord")
    page.reload()
    page.click("#appliedBtn")
    assert page.locator("#trackerList .pr").count() == 3
    page.click("[data-close=tracker]")
    page.evaluate('localStorage.removeItem("jobwatch.applied.v1")')
    page.reload()
    page.click("#appliedBtn")
    page.on("dialog", lambda dialog: dialog.accept())
    page.set_input_files("#importFile", backup)
    page.wait_for_selector("#trackerList .pr")
    assert page.locator("#trackerList .pr").count() == 1
    page.get_by_text("Edit & contact", exact=True).click()
    assert page.input_value("#recordNotes") == 'Personal note, "private"'
    assert page.input_value("#recordPerson") == "Sam Example"
    assert page.input_value("#recordReceipt") == "sample reference"
    assert page.input_value("#recordResume") == "Backend 1"
    assert page.input_value("#recordVerified") == "2020-12-10"
    assert page.input_value("#recordStage") == "applied"
    assert page.input_value("#recordDate")
    page.click("[data-close=editor]")
    page.click("[data-close=tracker]")
    page.set_viewport_size({"width": 360, "height": 850})
    for view in ["startups", "leads", "jobs"]:
        page.goto(url+"?view="+view)
        page.wait_for_selector("#links article" if view == "leads" else "#list .row")
        if view == "jobs":
            page.click("#miniLeads summary")
        assert page.evaluate("document.body.scrollWidth") <= 360
    assert len(calls) == 3


def main(folder):
    mac.DATA = folder
    mac.KEY = folder / "search.key"
    mac.KEY.write_text("dummy")
    calls = []

    def search(key, domain, query, now):
        calls.append(query)
        if "indeed.com/viewjob" in domain:
            return [dict(url=f"https://indeed.com/jobs?vjk={n}", title="Backend Engineer", published_date=now-1200)
                    for n in (123, 456)]
        elif "linkedin.com/jobs/view" in domain:
            url = "https://linkedin.com/jobs/search/?currentJobId=12"
        else:
            url = "https://www.linkedin.com/posts/post_activity-999-demo"
        return [dict(url=url, title="Hiring a backend engineer", published_date=now-1200)]

    def collect(**kw):
        assert kw == dict(local=True, directory=folder, manual=True)
        now = int(time.time())
        jobs = []
        for code, label in [("resend", "Resend"), ("modal", "Modal")]:
            fake = dict(id="test", title="Backend Engineer", descriptionPlain="Python",
                        jobUrl="https://example.org/"+code, publishedAt=now-60, location="Seattle")
            settings = dict(role_families=["swe"], max_years_experience=8)
            rows, _ = discovery.extract(("ashby", code, label), {"jobs": [fake]}, now, settings, {})
            jobs.extend(rows)
        result = dict(generated=now, jobs=jobs, stats={}, startupBoards=list(discovery.STARTUPS))
        discovery.save(folder/"discovery.json", result)
        return result

    def lookup(*args, **kw):
        return leads.lookup(*args, **kw, request=search)

    with mac.ThreadingHTTPServer(("127.0.0.1", 0), mac.Dashboard) as server, \
            patch.object(mac, "collect", collect), patch.object(mac, "lookup", lookup), \
            patch.object(mac, "in_window", return_value=True), patch.object(leads, "in_window", return_value=True):
        mac.PORT = server.server_port
        url = f"http://127.0.0.1:{mac.PORT}/"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
                page = browser.new_page(viewport={"width": 1120, "height": 890})
                page.set_default_timeout(10000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
                exercise(page, url, calls, folder)
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        main(Path(tmp))
    print("Dashboard browser checks passed.")
