"""End-to-end rehearsal on a temporary 127.0.0.1 employer. Synthetic inputs only."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from unittest.mock import patch

from . import lever_form

FORM = """<!doctype html><meta charset="utf-8">
<div class="posting-headline"><h2>Software Engineer</h2><div class="location">Remote US</div></div>
<form id="application-form" method="post" enctype="multipart/form-data">
<label>Full name *<input name="name" required></label>
<label>Email *<input type="email" name="email" required></label>
<label>Phone<input name="phone" type="tel"></label>
<label>Resume/CV *<input type="file" name="resume" required></label>
<label>Preferred office<select name="office" required><option value="">Choose</option>
<option value="remote">Remote</option></select></label>
<fieldset><legend>Available for travel?</legend>
<label>Yes<input type="radio" name="travel" value="yes"></label>
<label>No<input type="radio" name="travel" value="no"></label></fieldset>
<button type="submit">Submit application</button></form>"""
PDF = b"%PDF-1.4\n%\xff\xab\x00 fictional resume\n%%EOF"
RULES = {"roles":{"software engineer":PDF},
         "contact":{"name":"Test Applicant","email":"test@example.invalid","phone":"5550100000"},
         "answers":{"preferred office":"Remote","available for travel?":"No"}}


@contextmanager
def practice():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def respond(self,content):
            self.send_response(200)
            self.send_header("Content-Type","text/html")
            self.end_headers()
            self.wfile.write(content.encode())

        def do_GET(self):
            self.respond(self.server.receipt if self.path.endswith("/thanks") else self.server.form)

        def do_POST(self):
            self.server.posts.append(self.rfile.read(int(self.headers["Content-Length"])))
            if self.server.redirect:
                self.send_response(303)
                self.send_header("Location",self.server.redirect)
                self.end_headers()
            else:
                self.respond(self.server.receipt)

    with ThreadingHTTPServer(("127.0.0.1",0), Handler) as server:
        server.posts = []
        server.form = FORM
        server.receipt = "<h2>Application received!</h2>"
        server.redirect = "/sample/thanks"
        threading.Thread(target=server.serve_forever,daemon=True).start()
        job = dict(url=f"http://127.0.0.1:{server.server_port}/sample",title="Software Engineer",location="Remote US")
        try:
            with patch.object(lever_form,"board",lambda j:j==job):
                yield server,job
        finally:
            server.shutdown()


def demo(executable=None):
    from playwright.sync_api import sync_playwright
    with practice() as (server,job), sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        slots = []
        try:
            ok = lever_form.run(browser,job,RULES,lambda:slots.append(1))
            if not (ok and slots==[1] and len(server.posts)==1 and all(
                    value in server.posts[0] for value in (PDF,b"Test Applicant",b"test@example.invalid",
                    b'office"\r\n\r\nremote',b'travel"\r\n\r\nno'))):
                raise RuntimeError("Sample receipt or submitted values missing")
            server.form = FORM.replace("<form",'<div class="captcha">Verify</div><form')
            try:
                lever_form.run(browser,job,RULES,lambda:slots.append(1))
            except lever_form.Review:
                if slots==[1] and len(server.posts)==1:
                    print("PASS · Local sample form, PDF, approved answers, receipt and CAPTCHA stop")
                    return
            raise RuntimeError("Sample challenge did not stop")
        finally:
            browser.close()
