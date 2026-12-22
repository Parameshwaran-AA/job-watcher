"""Offline browser exercises. All web requests, employers, AI and listings are simulated."""
import json
import os
from pathlib import Path
import sys
import threading
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mac
from jobwatch import discovery as d, leads as l

LINK = "https://job-boards.greenhouse.io/example/jobs/1122334"
FORM = """<form>
<label>First name *<input name="first_name"></label>
<label>Email<input type="email" value="kept@example.org"></label>
<label>Why this role?<textarea></textarea></label>
<label>Salary<input name="salary"></label>
<label>Verification code<input name="captcha"></label>
<label>Phone<input style="display:none"></label>
<button type="submit">Send</button></form>"""


def seed(folder):
    now = int(time.time())
    job = dict(id="greenhouse:sample:1", source="greenhouse", company="Example",
               title="Backend Engineer", location="Remote US", url=LINK,
               skills=["PYTHON", "JAVA"], posted=now-600, found=now-500,
               us=True, intern=False, over=False, inbox="careers@example.org",
               recruiter="Kim Taylor", contactKind="Recruiter",
               questions=[dict(label="Why this role?", required=True),dict(label="Email", required=True)])
    other = dict(job, id="greenhouse:sample:2", url=LINK+"1", title="Software Engineer")
    startup = dict(job, id="ashby:sample:3", company="Sample", startup=True, source="ashby",
                   title="Inference Engineer", url="https://jobs.ashbyhq.com/sample/abc",posted=now-3600)
    d.save(folder/"discovery.json", dict(jobs=[job,other,startup], generated=now,stats={}))
    rows = []
    for i in range(13):
        rows.append(dict(url=f"https://www.linkedin.com/posts/test-activity-{100+i}-demo",
                         source=l.POSTS, title="Backend Engineer", matched=True, skills=["KAFKA"],
                         posted=now-100-i, found=now-45, timeSource="estimate"))
    for i,age in enumerate([100, 28800, 86400, 172800, 0]):
        rows.append(dict(url=f"https://www.linkedin.com/jobs/view/{300+i}", source=l.JOBS,
                         title="Backend Engineer at Example", matched=True, found=now-30,
                         posted=now-age if age else 0, timeSource="estimate" if age else "unknown"))
    d.save(folder/"leads.json",dict(leads=rows, review=[], generated=now, stats={}))
    return now


def expansion(page, home, folder):
    now=seed(folder)
    path=folder/"discovery.json"
    data=d.read_json(path,{})
    first,other,startup=data["jobs"]
    first.update(visaWarning=True,h1b=10,h1bName="Example",h1bYear=2025)
    startup.update(yc=True,weekly=True,h1b=2,h1bName="Sample",h1bYear=2026)
    base="https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite"
    data["jobs"].append(dict(other,company="NVIDIA",id="workday:nvidia:1",source="workday",
                             postedDay="2026-12-22",h1bName="Nvidia",h1bYear=2026,h1b=120,
                             url=base+"/job/US/Engineer_1"))
    data.update(historySize=1905,workdaySites={"nvidia":["NVIDIA",base]},
                workdayReview=dict(links=[dict(company="NVIDIA",title="Other Engineer",found=now-500,
                                                url=base+"/job/US/Engineer_22")]),
                weekly=dict(week="2026-12-21",boards=[["ashby","sample","Sample","sample"]],
                            pages=[["Example","example"]]),
                stats={"workday:nvidia":dict(success=now,matches=1,undated=0),
                       "ashby:sample":dict(success=now,matches=1,undated=0)})
    d.save(path,data)
    page.goto(home)
    page.wait_for_selector("#list .row")
    assert "1/1 sites read" in page.inner_text("#directoryStatus")
    page.check("#weeklyOnly")
    assert page.locator("#list .row").count()==1
    assert "Sample" in page.inner_text("#list")
    page.click("#reset")
    page.check("#h1bOnly")
    page.select_option("#source","workday")
    assert page.locator("#list .row").count()==1 and "NVIDIA" in page.inner_text("#list")
    assert "Other Engineer" not in page.inner_text("#list")
    assert page.locator("#queueList .pick").count()==0
    page.select_option("#live","24")
    assert "Last 48h" in page.inner_text("#list")
    page.click("#workdayDirectory summary")
    assert page.locator("#workdayPages a").get_attribute("href")==base
    page.click("#workdayReview summary")
    page.click("#reviewLinks button")
    page.wait_for_selector("#editor[open]")
    page.keyboard.press("Escape")
    page.click("#historyTab")
    page.wait_for_selector("#list .row")
    assert page.is_checked("#avoid") and not page.is_visible("#h1bOnly")
    assert page.locator("#list .row").count()==2 and "Example" not in page.inner_text("#list")
    page.uncheck("#avoid")
    assert "Example" in page.inner_text("#list") and "Check restrictions" in page.inner_text("#list")
    assert "120 approved petitions" in page.inner_text("#list")
    page.click("#reset")
    assert page.is_checked("#avoid") and page.locator("#list .row").count()==2
    assert not page.is_visible("#workdayReview")
    page.set_viewport_size(dict(width=360,height=830))
    assert page.evaluate("document.body.scrollWidth")<=360
    page.click("#startupsTab")
    page.wait_for_selector("#list .row")
    page.check("#ycOnly")
    page.check("#h1bOnly")
    page.check("#weeklyOnly")
    assert page.locator("#list .row").count()==1
    page.click("#ycDirectory summary")
    assert page.locator("#ycPages a").get_attribute("href")=="https://www.ycombinator.com/companies/example"
    page.set_viewport_size(dict(width=1230,height=960))
    seed(folder)


def run(folder):
    mac.DATA=folder
    mac.KEY=folder/"search.key"
    seed(folder)
    with mac.ThreadingHTTPServer(("127.0.0.1",0),mac.Dashboard) as server, \
            patch.object(mac.assistant,"draft",return_value=(200,"A reviewed draft.")) as model, \
            patch.object(mac,"lookup") as search, sync_playwright() as p:
        mac.PORT=server.server_port
        home=f"http://127.0.0.1:{mac.PORT}/"
        threading.Thread(target=server.serve_forever,daemon=True).start()
        browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        ctx=browser.new_context(viewport={"width":1230,"height":960},color_scheme="dark")
        ctx.grant_permissions(["clipboard-read","clipboard-write"],origin=home.rstrip("/"))
        page=ctx.new_page()
        page.set_default_timeout(4000)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(home) else r.abort())
        try:
            expansion(page,home,folder)
            page.goto(home)
            page.wait_for_selector("#queueList .pick")
            assert page.locator("#list .row").count()==2
            assert page.locator("#queueList .pick").count()==3
            assert page.is_visible("#careerSites") and page.is_visible("#linkBox")
            page.locator("#list .mute").first.click()
            assert page.locator("#list .row").count()==1
            page.reload()
            page.wait_for_selector("#mutedList button")
            assert page.locator("#list .row").count()==1
            page.get_by_text("Restore Example",exact=True).click()
            assert page.locator("#list .row").count()==2
            page.evaluate("""()=>{
                loadRecords({old:{company:"Example, Inc.",stage:"saved"}});
                const j={...DATA.jobs[0],id:"jobright:software:1",company:"New Co",source:"jobright",
                  url:"https://jobright.ai/jobs/info/1234567890abcdef12345678",expanded:true,
                  postedDay:"2026-12-17",posted:Math.floor(Date.now()/1000)-90};
                DATA.jobs.push(j);render();
            }""")
            page.check("#skipTracked")
            assert page.locator("#list .row").count()==2
            assert "Example" not in page.inner_text("#list")
            page.check("#expandedOnly")
            assert page.locator("#list .row").count()==1
            assert "1 only from added sources" in page.inner_text("#count")
            assert "View on Jobright" in page.inner_text("#list")
            assert "time unknown" in page.inner_text("#list")
            assert "New Co" not in page.inner_text("#queueList")
            page.select_option("#live","24")
            assert not page.locator("#list .row").count()
            page.click("#reset")
            assert page.locator("#list .row").count()==3
            page.evaluate("DATA.jobs.pop();loadRecords(readTracker());render()")
            assert not page.is_checked("#aiOpt")
            assert page.locator("#queueList a.apply").first.evaluate(
                "el=>getComputedStyle(el).color!==getComputedStyle(el).backgroundColor")
            snapshot=os.environ.get("JW_TEST_IMAGES")
            def capture(name):
                if snapshot:
                    page.screenshot(path=str(Path(snapshot)/(name+".png")))
            capture("priority")
            # Use reply history to break an exact tie, never to override a stronger match.
            page.evaluate("""()=>{
                const records={};
                for(let i=0;i<5;i++)records[i]={date:day(),url:"https://example.org/"+i,
                  stage:i?"applied":"replied",origin:"Other startups",company:"Sample "+i};
                records.duplicate={...records[0]};
                records.saved={stage:"saved",url:"https://example.org/to-review"};
                loadRecords(records);render();
            }""")
            assert page.evaluate("sourceHistory().n")==5
            assert "Inference Engineer" in page.locator("#queueList .pick").first.inner_text()
            assert "Recent replies" in page.locator("#queueList .pick").first.inner_text()
            page.evaluate("""()=>{
                loadRecords({a:{url:"https://www.linkedin.com/posts/demo-activity-123-x",
                  relatedJob:"https://www.linkedin.com/jobs/view/10",stage:"applied"}});
            }""")
            assert page.evaluate("isTracked({url:'https://www.linkedin.com/feed/update/urn:li:activity:123'})")
            assert page.evaluate("isTracked({url:'https://www.linkedin.com/jobs/view/10'})")
            assert not page.evaluate("isTracked({url:'https://www.linkedin.com/jobs/view/11'})")
            page.evaluate("loadRecords(readTracker());render()")
            page.locator("#list .row").first.get_by_text("Prepare",exact=True).click()
            assert not page.is_visible("#withAI")
            assert page.locator("#questionPreview button").count()==1
            page.click("#questionPreview button")
            assert page.input_value("#promptQuestion")=="Why this role?"
            page.check("#prepAI")
            page.wait_for_selector("#localDraft")
            page.fill("#promptFacts","Only for this question")
            page.click("#projectCopy")
            page.wait_for_function("document.querySelector('#aiStatus').textContent.includes('Copied')")
            assert "Only for this question" in page.evaluate("navigator.clipboard.readText()")
            page.click("#localDraft")
            page.wait_for_function("document.querySelector('#reviewAnswers').value.includes('reviewed')")
            model.assert_called_once()
            page.uncheck("#prepAI")
            page.wait_for_selector("#withAI",state="hidden")
            assert page.input_value("#promptFacts")==""
            assert "Only for this question" not in page.evaluate("JSON.stringify(localStorage)")
            page.click("#fillHelp summary")
            page.fill("#reviewAnswers","First name: Sample\nEmail: new@example.org\nWhy this role?: A reviewed draft.\nSalary: 10\nVerification code: 123\nPhone: 123")
            page.check("#allowFill")
            page.click("#copyPacket")
            page.wait_for_function("document.querySelector('#fillFeedback').textContent.includes('Copied')")
            capture("prepare")
            packet=page.evaluate("navigator.clipboard.readText()")
            assert json.loads(packet)["url"]==LINK
            assert "Salary" not in packet and "Verification" not in packet
            bm=page.get_attribute("#fillBookmark","href")
            assert "Sample" not in bm and "example.org" not in bm
            page.click("[data-close=prepare]")
            page.wait_for_function("!document.querySelector('#reviewAnswers').value")
            page.check("#pauseSearch")
            page.wait_for_function("document.querySelector('#toolsFeedback').textContent.includes('paused')")
            page.click("#leadsTab")
            page.wait_for_selector("#links .lane article")
            assert page.locator("#links .lane").count()==3
            page.wait_for_selector("#pauseSearch:checked")
            posts=page.locator("#links .lane").nth(0)
            jobs=page.locator("#links .lane").nth(1)
            assert posts.locator("article:visible").count()==11
            posts.get_by_text("Show all 13",exact=True).click()
            assert posts.locator("article:visible").count()==13
            assert jobs.locator("article:visible").count()==1
            page.check("#dayWindow")
            assert jobs.locator("article:visible").count()==2
            assert jobs.locator("article").count()==4
            assert "Date unknown (1)" in jobs.inner_text()
            assert "Earlier · 24–48h (1)" in jobs.inner_text()
            capture("leadpage")
            page.uncheck("#dayWindow")
            page.click("#pasteBox summary")
            page.fill("#pasteUrl","https://linkedin.com/jobs/view/300")
            page.fill("#pasteTime",page.evaluate("new Date(Date.now()-3600000-new Date().getTimezoneOffset()*60000).toISOString().slice(0,16)"))
            page.click("#pasteForm button")
            page.wait_for_selector('[data-freshness="manual"]')
            assert jobs.locator("article:visible").count()==1
            page.set_viewport_size({"width":360,"height":845})
            for view in ("leads","jobs","startups"):
                page.goto(home+"?view="+view)
                page.wait_for_selector("#links article" if view=="leads" else "#list .row")
                assert page.evaluate("document.body.scrollWidth")<=360
                capture(view+"-small")
            page.click("#jobsTab")
            page.wait_for_selector("#list .row")
            page.locator("#list a.apply").first.evaluate("(a)=>{a.addEventListener('click',e=>e.preventDefault());a.click()}")
            page.click("#mYes")
            page.click("#appliedBtn")
            page.fill("#todayMinutes","90")
            page.click("#todaySave")
            assert "30 min left" in page.inner_text("#timeGoal")
            assert "discovery to confirmation" in page.inner_text("#paceSummary")
            assert "Follow up" in page.inner_text("#trackerList")
            assert page.evaluate("document.body.scrollWidth")<=360
            page.locator("#trackerList").get_by_text("Edit & contact",exact=True).click()
            assert page.input_value("#recordPerson")=="Kim Taylor"
            assert "Kim Taylor" in page.inner_text("#contactEvidence")
            assert "Check Kim Taylor" in page.inner_text("#peopleLinks")
            page.click("#draftNote summary")
            page.click("#followNote")
            assert "following up" in page.input_value("#messageDraft")
            assert not errors,errors
            search.assert_not_called()
            # A cloud installation exposes the sync and credit checks but never the key.
            now = int(time.time())
            d.save(folder/"cloud.json", dict(identity=42))
            d.save(folder/"sync.json", dict(snapshot=now-600, checked=now, search="Checked",
                artifacts=2, bytes=2500, budget=dict(month=mac.budget.month(now), limit=900,
                checked=now-600, reported=36, used=40)))
            page.goto(home)
            page.wait_for_selector("#cloudRuns")
            assert "Private scan" in page.inner_text("#cloudInfo")
            assert "40 / 900" in page.inner_text("#budgetText")
            assert not page.is_visible("#pauseSearch")
            assert page.is_visible("#aiOpt")
            assert page.evaluate("document.body.scrollWidth")<=360
            d.save(folder/"sync.json", dict(error=True))
            page.reload()
            page.wait_for_selector("#cloudRuns")
            assert "Sync failed" in page.inner_text("#cloudInfo")
            assert not errors,errors
            form=ctx.new_page()
            form.route("**/*",lambda r:r.fulfill(status=200,content_type="text/html",body=FORM))
            def invoke(url,approved=True,content=packet):
                form.goto(url)
                form.evaluate("""([packet,approved])=>{
                  window.reports=[]; window.prompt=()=>packet;window.confirm=()=>approved;
                  window.alert=s=>reports.push(s);
                  document.forms[0].onsubmit=()=>{throw Error("Unexpected submit")};
                }""",[content,approved])
                form.evaluate("s=>{location.href=s}",bm)
                form.wait_for_function("reports.length>0")
                return form.evaluate("reports[0]")
            assert "unsupported" in invoke("https://www.linkedin.com/jobs/view/123")
            assert "unsupported" in invoke("https://www.indeed.com/viewjob?jk=123")
            assert "invalid" in invoke(LINK+"1")
            form.goto(LINK)
            form.evaluate("""packet=>{
                    window.prompt=()=>packet;window.confirm=()=>false;
                    window.alert=s=>{throw Error("Unexpected write")};
                }""",packet)
            form.evaluate("s=>{location.href=s}",bm)
            assert form.input_value("[name=first_name]")==""
            assert "individual" in invoke("https://boards.greenhouse.io/embed/job_app?token=123")
            for listing,suffix in (("https://jobs.ashbyhq.com/org/xyz","/application"),
                                   ("https://jobs.lever.co/org/abc","/apply")):
                assert "Filled 2" in invoke(listing+suffix,content=json.dumps(dict(json.loads(packet),url=listing)))
            assert "invalid" in invoke(LINK,content=json.dumps(dict(json.loads(packet),until=0)))
            assert "Filled 2" in invoke(LINK)
            assert form.evaluate("Array.from(document.forms[0].elements).map(e=>e.value)")[:6]==[
                "Sample","kept@example.org","A reviewed draft.","","",""]
            assert not errors,errors
        finally:
            browser.close()
            server.shutdown()


if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        run(Path(tmp))
    print("Workflow browser checks passed.")
