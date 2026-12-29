"""Install the local Mac dashboard. Optional browser tools have separate setup."""
from datetime import datetime, timedelta
import getpass
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

if sys.version_info < (3, 11):
    raise SystemExit("Install Python 3.11 or later from python.org, then reopen Terminal.")

from jobwatch import assistant, budget, applications
from jobwatch.discovery import PT, collect, in_window, read_json, save
from jobwatch.leads import INTERVAL, MANUAL_TOPICS, SOURCES, lookup, resolve, review_link

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
APP = HOME / "Library/Application Support/JobWatcher"
DATA = APP / "local"
KEY = APP / "search.key"
LABEL = "local.jobwatcher.dashboard"
PLIST = HOME / "Library/LaunchAgents" / (LABEL + ".plist")
LOG = APP / "monitor.log"
PORT = 8765
URL = "http://127.0.0.1:8765/"
DOMAIN = f"gui/{os.getuid()}"


LOCK = threading.Lock()
STATES = {s: dict(busy=False, message="", finished=0) for s in ("jobs", "leads")}


PREFERENCES = ("ai", "alerts", "pauseSearch")


def prefs():
    try:
        data = read_json(DATA / "settings.json", {})
        if not isinstance(data, dict) or not all(type(data.get(k, False)) is bool for k in PREFERENCES):
            raise ValueError()
        return {k: data.get(k) is True for k in PREFERENCES}
    except Exception:
        return {"ai": False, "alerts": False, "pauseSearch": True}


def notify(scope, result):
    """One generic notification per successful automatic sweep with new matches."""
    if sys.platform != "darwin" or not prefs()["alerts"] or not in_window(time.time()):
        return
    now = int(time.time())
    if scope == "leads":
        hits = [r for r in result["leads"] if r.get("new") and r.get("sweep") == result["sweep"]
                and r["source"].startswith("LinkedIn") and not r.get("visaWarning")
                and r["posted"] and 0 <= now - r["posted"] < 28800]
        text = f"{len(hits)} new LinkedIn links estimated under 8 hours. Verify posting times."
    else:
        hits = [r for r in result["jobs"] if r["found"] == result["generated"]
                and r["us"] and not r["intern"] and not r["over"] and not r.get("visaWarning")
                and not r.get("postedDay") and r.get("skills") and 0 <= now - r["posted"] < 28800]
        text = f"{len(hits)} new employer matches under 8 hours. Review your shortlist."
    if hits:
        try:
            subprocess.run(["/usr/bin/osascript", "-e",
                            f'display notification "{text}" with title "Job Watch"'],
                           capture_output=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass


def schedule(now):
    """Ignore nights and weekends. Allow 45 minutes for launch, upload and sync."""
    local = datetime.fromtimestamp(now, PT)
    times = [(local + timedelta(days=day)).replace(hour=h, minute=23, second=0, microsecond=0)
             for day in range(-4, 5) for h in (8, 11, 14, 17)]
    stamps = [int(t.timestamp()) for t in times if t.weekday()<5]
    return max(t for t in stamps if t <= now-2700), min(t for t in stamps if t > now)


def cloud_health(sync, now):
    due, upcoming = schedule(now)
    return dict(sync, nextRun=upcoming, late=sync.get("snapshot",0)<due,
                syncLate=in_window(now, manual=True) and now-sync.get("checked",0)>1200)


def fallback_due(now):
    if not in_window(now):
        return False
    due, _ = schedule(now)
    # Allow today's first run time to deliver before starting any fallback.
    if datetime.fromtimestamp(due,PT).date() != datetime.fromtimestamp(now,PT).date():
        return False
    sync = read_json(DATA/"sync.json", {})
    if sync.get("snapshot",0)>=due:
        return False
    return read_json(DATA/"discovery.json",{}).get("generated",0)<due


def snapshot():
    with LOCK:
        cloud = cloud_enabled()
        sync = read_json(DATA/"sync.json", {}) if cloud else {}
        local = budget.summary(DATA)
        remote = sync.get("budget", {})
        # Both ledgers include account usage. Adding them would double-count.
        report = local
        if (remote.get("month") == budget.month(time.time())
                and remote.get("checked", 0) > local.get("checked", 0) and not local.get("error")):
            report = remote
        return dict(cloud=cloud, sync=cloud_health(sync,time.time()) if cloud else {}, weekday=in_window(time.time(), manual=True), key=KEY.is_file(),
                    settings=prefs(), budget=report,
                    **{scope: dict(state) for scope, state in STATES.items()})


def run_sweep(scope, manual, source, topic):
    message = "Collection window ended."
    try:
        if scope == "leads":
            result = lookup(DATA, KEY.read_text().strip(), manual=manual, source=source, topic=topic)
            if result:
                errors = [v["error"] for v in result["stats"].values() if "error" in v]
                message = f"{result['new']} new · {result['direct']} distinct direct links returned."
                if errors:
                    message += f" Search error ({errors[0]}). See Source checks."
                elif not result["direct"]:
                    message += " Try a direct search below."
        else:
            result = collect(local=True, directory=DATA, manual=manual)
            if result:
                stats = result["stats"]
                ok = sum("error" not in v for v in stats.values())
                message = f"{ok}/{len(stats)} feeds available · {len(result['jobs'])} roles before filters."
                if ok < len(stats):
                    message += " See Source checks."
        if result and not manual and not cloud_enabled():
            notify(scope, result)
    except budget.Paused as paused:
        message = str(paused)
    except Exception as error:
        # A request exception can contain sensitive information. Show only the type.
        message = f"Sweep failed ({type(error).__name__}). Check your connection and retry."
    finally:
        with LOCK:
            STATES[scope].update(busy=False, message=message, finished=int(time.time()))


def start_sweep(scope, *, manual=False, source="", topic=""):
    if not isinstance(scope, str) or scope not in STATES:
        return 400, "Choose employer listings or leads."
    if scope == "leads" and manual and (source not in ("", *SOURCES) or topic not in MANUAL_TOPICS):
        return 400, "Choose a listed source and role."
    with LOCK:
        now = int(time.time())
        state = STATES[scope]
        if state["busy"]:
            return 409, "A sweep is already running."
        if not in_window(now, manual=manual):
            return 403, "Sweeps run Monday through Friday, Pacific time."
        fallback = not manual and cloud_enabled()
        if fallback and (scope != "jobs" or not fallback_due(now)):
            return 204, ""
        if scope == "leads" and not KEY.is_file():
            return 409, "Set up your Tavily key with python3 mac.py key."
        if not manual:
            if scope == "leads" and prefs()["pauseSearch"]:
                return 204, ""
            path = DATA / ("leads.json" if scope == "leads" else "discovery.json")
            prior = read_json(path, {})
            last = prior.get("generated", 0)
            if scope == "leads":
                last = prior.get("scheduled", last)
            if now-last < INTERVAL or now-state.get("attempt", 0) < (INTERVAL if scope == "leads" else 600):
                return 204, ""
            state["attempt"] = now
        label = "Free Mac board backup" if fallback else ("Manual" if manual else "Scheduled") + " sweep"
        if manual and scope == "leads":
            label += " · " + (source or "All sources") + " · " + topic
        state.update(busy=True, label=label, message="Checking sources…")
        try:
            threading.Thread(target=run_sweep, args=(scope, manual, source, topic), daemon=True).start()
        except RuntimeError:
            state.update(busy=False, message="Could not start the sweep.")
            return 503, state["message"]
    return 202, "Started."


class Dashboard(BaseHTTPRequestHandler):
    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

    def reply(self, status, data):
        self.output(status, json.dumps(data).encode(), "application/json")

    def do_POST(self):
        # No cross-origin writes. Only this loopback dashboard should spend credits.
        if (not self.valid_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get("X-Job-Watch") != "1"):
            return self.send_error(403)
        if self.path not in ("/api/sweep", "/api/review", "/api/settings", "/api/draft", "/api/applications"):
            return self.send_error(404)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= (32768 if self.path in ("/api/review", "/api/draft", "/api/applications") else 1024):
                return self.send_error(413)
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError()
            if self.path == "/api/applications":
                if not (applications.PRIVATE/"rules.toml").exists():
                    return self.reply(200, {"installed": False})
                if data == {"pause": True}:
                    applications.pause()
                elif set(data) == {"tracked"}:
                    applications.sync(data["tracked"])
                elif data:
                    raise ValueError()
                return self.reply(200, applications.summary(time.time()))
            if self.path == "/api/settings":
                if not data or set(data) - set(PREFERENCES) or not all(type(v) is bool for v in data.values()):
                    raise ValueError()
                with LOCK:
                    settings = {**prefs(), **data}
                    save(DATA / "settings.json", settings)
                return self.reply(200, settings)
            if self.path == "/api/draft":
                if not prefs()["ai"]:
                    return self.reply(403, {"message": "AI assistance is turned off."})
                status, message = assistant.draft(data)
                return self.reply(status, {"message": message})
            if self.path == "/api/review":
                # Process a pasted link offline. No page fetch, key access or disk write.
                kind, url = resolve(data.get("url"))
                if not kind:
                    return self.reply(400, {"message": "Use a direct LinkedIn post, LinkedIn job or Indeed job URL."})
                description = data.get("description") or ""
                if not isinstance(description, str):
                    raise ValueError()
                now = int(time.time())
                row = review_link(kind, {"url": url, "content": description}, now)
                if row is None:
                    return self.reply(400, {"message": "The link appears older than 48 hours or in the future. Check its original date."})
                if data.get("posted") is not None:
                    posted = data["posted"]
                    if type(posted) is not int or not 0 <= now - posted < 172800:
                        return self.reply(400, {"message": "Enter a past posting time within 48 hours."})
                    row.update(posted=posted, timeSource="manual")
                return self.reply(200, row)
            if self.path != "/api/sweep" or not isinstance(data, dict) or set(data) - {"scope", "topic", "source"}:
                raise ValueError()
        except (ValueError, RecursionError):
            return self.send_error(400)
        code, message = start_sweep(data.get("scope"), manual=True,
                                    topic=data.get("topic", ""), source=data.get("source", ""))
        self.reply(code, {"message": message})

    def do_GET(self):
        if not self.valid_host():
            return self.send_error(403)
        name = urlsplit(self.path).path
        if name == "/api/sweep":
            return self.reply(200, snapshot())
        if name in ("/", "/index.html"):
            content, mime = (ROOT / "docs/index.html").read_bytes(), "text/html"
        elif name in ("/workflow.js", "/workflow.css"):
            content = (ROOT / "docs" / name[1:]).read_bytes()
            mime = "text/javascript" if name.endswith(".js") else "text/css"
        elif name in ("/discovery.json", "/leads.json", "/jobs.json"):
            file = DATA / name[1:]
            try:
                content = file.read_bytes()
            except FileNotFoundError:
                content = b"{}"
            mime = "application/json"
        else:
            return self.send_error(404)
        self.output(200, content, mime)

    def output(self, status, content, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):
        pass


def cloud_enabled():
    return (DATA/"cloud.json").is_file()


def monitor():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    next_sync = 0
    while True:
        cloud = cloud_enabled()
        if cloud and time.time() >= next_sync and in_window(time.time(), manual=True):
            next_sync = time.time()+900
            try:
                import cloud_setup
                if cloud_setup.sync() is False:
                    next_sync = time.time()+60
            except Exception:
                print("Private sync unavailable. Check Actions and run python3 cloud_setup.py renew if the sync token expired.", flush=True)
                try:
                    status = read_json(DATA/"sync.json", {})
                    save(DATA/"sync.json", dict(status, error=True))
                except Exception:
                    pass
        for scope, name in (("leads", "leads"), ("jobs", "discovery")):
            try:
                path = DATA / (name + ".json")
                with LOCK:
                    if (not STATES[scope]["busy"] and path.exists()
                            and time.time() - path.stat().st_mtime >= 172800):
                        path.unlink(missing_ok=True)
                if not cloud or scope=="jobs":
                    start_sweep(scope)
            except Exception:
                traceback.print_exc()
        time.sleep(60)


def application_monitor():
    # Separate from collection. This runs only in the installed Mac dashboard.
    while True:
        if (applications.PRIVATE/"enabled").exists() and in_window(time.time()):
            try:
                subprocess.run([applications.PYTHON, APP/"applications.py", "tick"], timeout=120,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, check=True)
            except (OSError, subprocess.SubprocessError):
                applications.pause()
                print("Applications paused. Check setup and run the local demo.", flush=True)
        time.sleep(300)


def launch_config():
    return dict(Label=LABEL, ProgramArguments=[sys.executable, "-u", str(APP / "mac.py"), "serve"],
                WorkingDirectory=str(APP), RunAtLoad=True, KeepAlive=True, ThrottleInterval=60,
                StandardErrorPath=str(LOG), StandardOutPath=str(LOG))


def stop():
    subprocess.run(["launchctl", "bootout", DOMAIN + "/" + LABEL], capture_output=True)


def install():
    # Run as the current login user, with no privileged helper.
    APP.mkdir(mode=0o700, exist_ok=True, parents=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    stop()
    applications.pause()
    for name in ("applications.py", "jobwatch/applications.py", "jobwatch/lever_form.py",
                 "jobwatch/practice.py", "mac.py", "cloud_setup.py", "cloud_runner.py", "companies.txt", "config.toml", "data/boards.json", "data/startups.json", "docs/index.html",
                 "jobwatch/__init__.py", "jobwatch/geo.py", "jobwatch/match.py", "jobwatch/roles.py",
                 "jobwatch/assistant.py", "jobwatch/budget.py", "docs/workflow.js", "docs/workflow.css",
                 "data/workday.json", "data/history.json", "data/openroles-LICENSE.txt", "data/SOURCES.md",
                 "jobwatch/employers.py", "jobwatch/workday.py",
                 "data/expanded.json", "data/open-jobs-data-LICENSE.txt", "jobwatch/jobright.py",
                 "jobwatch/discovery.py", "jobwatch/startups.py", "jobwatch/leads.py", "sponsors.json"):
        src, dest = ROOT / name, APP / name
        if src.is_file() and src != dest:
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src, dest)
    PLIST.write_bytes(plistlib.dumps(launch_config()))
    subprocess.run(["launchctl", "bootstrap", DOMAIN, str(PLIST)], check=True)
    print("Dashboard", URL, "\nLog", LOG)
    time.sleep(2)
    subprocess.run(["open", URL])


def main():
    cmd = sys.argv[1] if len(sys.argv) == 2 else ""
    if cmd == "serve":
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Dashboard)
        threading.Thread(target=monitor, daemon=True).start()
        threading.Thread(target=application_monitor, daemon=True).start()
        server.serve_forever()
    elif sys.platform != "darwin":
        raise SystemExit("Installation requires macOS.")
    elif cmd == "update":
        if cloud_enabled():
            print("Updating the existing private collector and this Mac.", flush=True)
            os.execv(sys.executable, [sys.executable, str(ROOT / "cloud_setup.py")])
        else:
            print("Updating this Mac. Local scheduling stays enabled.")
            install()
    elif cmd == "install":
        install()
    elif cmd == "key":
        if cloud_enabled():
            print("This only changes manual searches. Update TAVILY_API_KEY separately in the private repository.")
        APP.mkdir(mode=0o700, exist_ok=True, parents=True)
        key = getpass.getpass("Paste your Tavily API key (hidden), then press Return: ").strip()
        if not key or any(c.isspace() for c in key):
            raise SystemExit("No valid key entered.")
        tmp = KEY.with_suffix(".tmp")
        tmp.write_text(key)
        tmp.chmod(0o600)
        tmp.replace(KEY)
        (DATA / "leads.json").unlink(missing_ok=True)
        print("Key saved. The installed monitor checks within the next collection window.")
    elif cmd in ("forget", "uninstall"):
        if cloud_enabled():
            print("This removes the Mac key only. Disable Private collection and delete TAVILY_API_KEY in your private repository.")
        if cmd == "uninstall":
            applications.pause()
            stop()
            PLIST.unlink(missing_ok=True)
        KEY.unlink(missing_ok=True)
        (DATA / "leads.json").unlink(missing_ok=True)
        print("Key and indexed results removed.")
        if cmd == "uninstall":
            print("Agent stopped. Remaining app files:", APP)
    elif cmd == "local":
        if not cloud_enabled():
            raise SystemExit("Already local.")
        if input("Disable Private collection in GitHub Actions first. Type LOCAL to resume local scheduling: ") == "LOCAL":
            (DATA/"cloud.json").unlink(missing_ok=True)
            install()
    elif cmd == "diagnose":
        if not cloud_enabled():
            print("Local collection. No private schedule configured.")
            return
        import cloud_setup
        cloud_setup.diagnose()
    elif cmd == "status":
        print("Dashboard", URL, "· API key", "configured" if KEY.exists() else "off")
        state = snapshot()
        report = state["budget"]
        print("Tavily used or reserved:", report.get("used", "unchecked"), "/", report["limit"], "·",
              report.get("error", report.get("month", "")))
        if state["cloud"]:
            sync = state["sync"]
            print("Cloud sync:", "unavailable · check Actions and the Job Watch sync token" if sync.get("error") else
                  time.ctime(sync["checked"]) if sync.get("checked") else "waiting for first check")
            print("Last private scan:", time.ctime(sync["snapshot"]) if sync.get("snapshot") else "no snapshot yet")
            print("Next scheduled GitHub run", time.ctime(sync["nextRun"]))
            if sync.get("late"):
                print("Private scan overdue. Free Mac board backup available during weekday hours.")
            if sync.get("run"):
                print("Latest private workflow", sync["run"])
            if sync.get("search"):
                print("Cloud Tavily:", sync["search"])
            if "bytes" in sync:
                print("Private artifacts:", sync["artifacts"], "· %.2f MB" % (sync["bytes"]/1e6))
        print("Scheduled index searches:", "GitHub Actions" if cloud_enabled() else "paused" if prefs()["pauseSearch"] else "enabled" if KEY.exists() else "no key")
        print("In weekday collection window:", in_window(time.time()))
        for name in ("discovery", "leads"):
            d = read_json(DATA / (name + ".json"), {})
            print(name, time.ctime(d["generated"]) if d else "no run yet")
            if name == "discovery" and d.get("historySize"):
                sites = d.get("workdaySites", {})
                ok = sum(1 for token in sites if d["stats"].get("workday:"+token, {}).get("success")
                         and not d["stats"]["workday:"+token].get("error"))
                print(f"Workday {ok}/{len(sites)} sites read ·", len(d["startupBoards"]), "startup boards ·",
                      len(d.get("weekly", {}).get("boards", [])), "weekly boards ·", d["historySize"], "H-1B names")
        if LOG.exists():
            print(LOG.read_text()[-1500:])
    else:
        raise SystemExit("Usage: python3 mac.py install | update | key | status | local | forget | diagnose | uninstall")


if __name__ == "__main__":
    sys.modules["mac"] = sys.modules[__name__]
    os.umask(0o077)
    main()
