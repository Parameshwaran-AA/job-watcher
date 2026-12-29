"""Narrow single-page Lever adapter. A fresh context per opening, no account."""
import re
from urllib.parse import urljoin

from .applications import Review, board, check, norm

# Both a known field name and its expected label are required.
FIELDS = {
    "name": ("name", {"name","full name"}),
    "email": ("email", {"email","email address"}),
    "phone": ("phone", {"phone","phone number"}),
    "org": ("org", {"current company","current employer","company"}),
    "urls[linkedin]": ("linkedin", {"linkedin","linkedin url","linkedin profile"}),
    "urls[github]": ("github", {"github","github url"}),
    "urls[portfolio]": ("portfolio", {"portfolio","portfolio url"}),
}
SENSITIVE = re.compile(r"\b(agree|consent|certify|attest|signature|acknowledge|legal declaration|"
                       r"disability|veteran|gender|race|ethnicity|ssn|social security|passport|"
                       r"date of birth|password|verification|captcha|voluntary self.identification)\b", re.I)

DESCRIBE = r"""e => {
  const row = e.closest('.application-question, .application-field, li, fieldset');
  const question = row?.querySelector('.application-label,legend') ||
                   e.closest('fieldset')?.querySelector('legend') ||
                   e.closest('.application-question')?.querySelector('.application-label');
  const copy = e.labels?.[0]?.cloneNode(true);
  copy?.querySelectorAll('input,select,textarea').forEach(c=>c.remove());
  const label = copy?.textContent || e.getAttribute('aria-label') || '';
  return {name:e.name, type:e.type, required:e.required || e.getAttribute('aria-required')==='true',
    label:question?.innerText || label, choice:label, disabled:e.disabled, value:e.value,
    checked:e.checked};
}"""


def label(text):
    return norm(text.strip().rstrip(" ✱*＊:"))


def inspect_form(page, job, target):
    markup = page.content().lower()
    check(not re.search(r'captcha|hcaptcha|turnstile|geetest|challenge-platform|data-sitekey|'
                        r'one-time-code|enable javascript|javascript is required|type=["\x27]password', markup)
          and not page.locator('iframe,object,embed,base,meta[http-equiv="refresh" i],'
                               '[onsubmit],[formaction],[formmethod],[formenctype],[formtarget],'
                               '[formnovalidate],[form],[onclick],input[type=password]').count(),
          "Verification, login or interactive form")
    check(not re.search(r'\b(sign in to apply|log in to apply|i certify|by (?:clicking|submitting)|'
                        r'i agree to|i acknowledge|automated applications|no bots)\b',
                        page.locator("body").inner_text(),re.I), "Consent, account or manual application required")
    for selector,field in ((".posting-headline h2","title"),(".posting-headline .location","location")):
        item = page.locator(selector)
        check(item.count()==1 and item.is_visible() and norm(item.inner_text())==norm(job[field]),
              "Title or location changed")
    form = page.locator("form")
    check(form.count()==1 and form.get_attribute("id")=="application-form"
          and form.evaluate("e=>[e.method,e.enctype,e.action,e.target,e.noValidate]") ==
          ["post","multipart/form-data",target,"",False], "Unsupported form or destination")
    button = form.locator('button[type=submit],input[type=submit],button:not([type])')
    check(button.count()==1 and button.is_visible() and button.is_enabled()
          and norm(button.evaluate("e=>e.innerText || e.value")) in ("submit application","submit my application"),
          "Multiple steps or unfamiliar submit button")
    return form, button


def fill(form, job, rules):
    seen, checked, radio = set(), [], {}
    for el in form.locator("input,textarea,select").all():
        info = el.evaluate(DESCRIBE)
        key, kind = info["name"],info["type"]
        name, question = key.casefold(),label(info["label"])
        required = info["required"] or any(c in info["label"] for c in "✱*＊")
        if kind=="submit":
            continue
        check(key and not info["disabled"],"Disabled or unnamed field")
        if kind=="hidden":
            check(name in {"_csrf","csrf","csrftoken","source","referrer","origin","postingid","lever-origin","lever-source"},
                  "Unrecognized hidden field")
            continue
        check(not SENSITIVE.search(question+" "+name), "Sensitive question or consent")
        if kind=="radio":
            check(question and question in rules["answers"] and el.is_visible() and not info["checked"],
                  "Radio question needs review")
            radio.setdefault(key,[]).append((el,question,norm(info["choice"])))
            continue
        check(name not in seen,"Duplicate field")
        seen.add(name)
        if kind=="file":
            check(name=="resume" and question in {"resume","resume/cv","resume / cv","résumé","cv"}
                  and el.get_attribute("multiple") is None and not info["value"], "Unrecognized attachment")
            el.set_input_files({"name":"resume.pdf","mimeType":"application/pdf",
                                "buffer":rules["roles"][norm(job["title"])]})
            continue
        check(el.is_visible() and question, "Hidden or unlabelled field")
        if name in FIELDS:
            contact, allowed = FIELDS[name]
            check(question in allowed,"Contact label mismatch")
            answer = rules["contact"].get(contact)
        elif name in {"comments","additional-information","urls[other]"} and question in {
                "additional information","cover letter","other","other website"} and not required:
            answer = None
        else:
            answer = rules["answers"].get(question)
            check(answer,"Unknown question")
        if kind=="select-one":
            options = el.locator("option").evaluate_all("els=>els.map(e=>[e.label,e.value,e.disabled])")
            match = [v for text,v,disabled in options if answer and norm(text)==norm(answer) and v and not disabled]
            check(len(match)==1 and not info["value"],"Review dropdown choices")
            el.select_option(value=match[0])
            checked.append((el,match[0]))
        else:
            check(kind in ("text","email","tel","url","textarea","number") and not info["value"]
                  and (answer or not required), "Unsupported, missing or prefilled answer")
            if answer:
                el.fill(answer)
                checked.append((el,answer))
    for key, choices in radio.items():
        check(len({q for _,q,_ in choices})==1 and key.casefold() not in seen, "Ambiguous options")
        matches = [el for el,q,c in choices if c and norm(rules["answers"][q])==c]
        check(len(matches)==1, "Radio answer mismatch")
        matches[0].check()
        check(matches[0].is_checked(),"Radio selection failed")
    check({"name","email","resume"}<=seen and all(el.input_value()==answer for el,answer in checked)
          and form.evaluate("e=>e.checkValidity()"), "Incomplete or invalid application")


def run(browser, job, rules, reserve):
    check(board(job), "Unrecognized board")
    target = job["url"]+"/apply"
    ctx = browser.new_context(java_script_enabled=False, service_workers="block", accept_downloads=False)
    state = {"sent":False,"receipt":False,"opened":False}

    def guard(route):
        req = route.request
        if req.resource_type!="document" or req.frame!=page.main_frame:
            return route.abort()
        if req.method=="GET" and req.url==target and not state["opened"]:
            state["opened"] = True
        elif req.method=="POST" and req.url==target and state.get("ready") and not state["sent"]:
            data = req.post_data_buffer or b""
            if (rules["roles"][norm(job["title"])] not in data
                    or rules["contact"]["email"].encode() not in data):
                return route.abort()
            try:
                reserve()
            except Review:
                return route.abort()
            state["sent"] = True
        elif req.method=="GET" and state.get("redirect")==req.url and not state["receipt"]:
            state["receipt"] = True
        else:
            return route.abort()
        response = route.fetch(max_redirects=0,max_retries=0,timeout=15000)
        if response.status in (302,303) and req.method=="POST":
            dest = urljoin(target,response.headers.get("location",""))
            if dest in (job["url"]+"/thanks",job["url"]+"/thank-you",target+"/thanks"):
                state["redirect"] = dest
                # Return a synthetic empty page. Follow only this verified GET below.
                return route.fulfill(status=200,body="<html></html>",content_type="text/html")
        if response.status not in (200,201) or "text/html" not in response.headers.get("content-type",""):
            return route.abort()
        if req.method=="POST":
            state["receipt"] = True
        return route.fulfill(response=response)

    try:
        page = ctx.new_page()
        page.set_default_timeout(20000)
        ctx.route("**/*",guard)
        page.goto(target,wait_until="domcontentloaded")
        form,button = inspect_form(page,job,target)
        fill(form,job,rules)
        inspect_form(page,job,target)
        state["ready"] = True
        with page.expect_navigation(wait_until="domcontentloaded"):
            button.click()
        if state.get("redirect"):
            page.goto(state["redirect"],wait_until="domcontentloaded")
        if not (state["sent"] and state["receipt"]) or page.locator("form").count():
            return False
        body = norm(page.locator("body").inner_text())
        if re.search(r"\b(error|failed|unable|invalid|already|unsuccessful|not received)\b",body):
            return False
        return any(norm(h.inner_text()).strip("!. ") in {
            "application submitted","application received","thank you for applying",
            "thanks for applying","your application has been submitted","application submitted successfully"
        } for h in page.locator("h1,h2,h3,[role=heading]").all() if h.is_visible())
    finally:
        ctx.close()


def send(job, rules, reserve):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            return run(browser,job,rules,reserve)
        finally:
            browser.close()
