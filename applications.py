"""Mac-only application commands. Always use the installed copy for live work."""
import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time
import venv

from jobwatch import applications as a


def preview():
    jobs = a.candidates(int(time.time()))
    print("Available Lever openings · exact board, location and title")
    try:
        rules = a.rules()
    except a.Review as e:
        print("Setup incomplete ·", e)
        rules = None
    with a.journal() as db:
        for j in jobs:
            status = a.reason(j,rules) if rules else "Not configured"
            if not status and not a.available(db,j,int(time.time())):
                status = "Already checked, tracked or employer limit"
            print(" · ".join((a.board(j),j["location"],j["title"],status or "Eligible for form check")))
            print(j["url"])
    if not jobs:
        print("No current direct Lever openings. Run Boards only on the dashboard.")
    print("Offline preview only. Form questions and receipts are checked separately.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices="setup demo edit preview enable status pause tick".split())
    cmd = parser.parse_args().command
    os.umask(0o077)
    installed = a.APP/"applications.py"
    if cmd=="pause":
        a.pause()
        print("Paused. A request already sent cannot be recalled.")
        return
    if not installed.exists():
        raise SystemExit("Run python3 mac.py install first.")
    if Path(__file__).resolve()!=installed:
        os.execv(sys.executable,[sys.executable,str(installed),cmd])
    if cmd=="setup":
        a.pause()
        a.prepare()
        venv.create(a.PRIVATE/"venv",with_pip=True)
        subprocess.run([a.PYTHON,"-m","pip","install","playwright>=1.51,<2"],check=True)
        subprocess.run([a.PYTHON,"-m","playwright","install","--only-shell","chromium"],check=True)
        subprocess.run([a.PYTHON,installed,"demo"],check=True)
        print("Paused. Reload your usual dashboard to sync tracked Lever IDs.")
        print("Private settings ·",a.PRIVATE/"rules.toml")
        return
    if not a.PYTHON.exists():
        raise SystemExit("Run python3 applications.py setup first.")
    if Path(sys.prefix)!=a.PRIVATE/"venv":
        os.execv(str(a.PYTHON),[str(a.PYTHON),str(installed),cmd])
    if cmd=="edit":
        a.pause()
        subprocess.run(["open","-e",a.PRIVATE/"rules.toml"],check=True)
    elif cmd=="demo":
        from jobwatch.practice import demo
        demo()
    elif cmd=="preview":
        preview()
    elif cmd=="status":
        state = a.summary(time.time())
        print("Enabled" if state["enabled"] else "Paused", "·", state["used"], "of 5 attempts today (Pacific)")
        print("Window open" if state["window"] else "Outside weekday window")
        for row in state["rows"][:15]:
            print(row["day"],row["company"],row["title"],row["status"],row["reason"])
    elif cmd=="enable":
        a.pause()
        r = a.rules()
        with a.journal() as db:
            stamp = db.execute("SELECT value FROM meta WHERE key='sync'").fetchone()
            a.check(stamp and 0<=time.time()-int(stamp[0])<900,
                    "Reload http://127.0.0.1:8765/ in your usual Tracker browser, then try again.")
        from jobwatch.practice import demo
        demo()
        print("Approved boards ·",", ".join(r["boards"]))
        print("Locations ·",", ".join(r["locations"]))
        print("Titles ·",", ".join(r["roles"]))
        print("Include unknown sponsorship ·",r["allow_unknown_sponsorship"])
        print("Up to five attempts per Pacific weekday. Contact details, answers and PDF go to approved employers.")
        print("Confirm permission, your answers, PDFs, and that Tracker includes prior applications.")
        if input("Type ENABLE to allow unattended submission or press Return to cancel · ")=="ENABLE":
            a.check(a.rules()["signature"]==r["signature"],"Settings changed. Run enable again.")
            a.enable(r)
            print("Enabled on this Mac. Pause with python3 applications.py pause")
    elif cmd=="tick":
        from jobwatch.lever_form import send
        with (a.PRIVATE/"worker.lock").open("a") as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                return
            a.tick(send)


if __name__=="__main__":
    try:
        main()
    except a.Review as e:
        sys.exit(str(e))
    except (OSError, ValueError) as e:
        sys.exit("Check installation, local file access and PDF paths. "+type(e).__name__)
