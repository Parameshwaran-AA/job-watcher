"""Install the local, private edition on macOS. No pip, sudo or browser access."""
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

from jobwatch.discovery import collect, in_window, read_json
from jobwatch.leads import lookup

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


class Dashboard(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}:
            return self.send_error(403)
        name = urlsplit(self.path).path
        if name in ("/", "/index.html"):
            content, mime = (ROOT / "docs/index.html").read_bytes(), "text/html"
        elif name in ("/discovery.json", "/leads.json", "/jobs.json"):
            file = DATA / name[1:]
            content = file.read_bytes() if file.exists() else b"{}"
            mime = "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):
        pass


def monitor():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    while True:
        # Prune cached output even when no board requests are scheduled.
        for name in ("leads", "discovery"):
            path = DATA / (name + ".json")
            if path.exists() and time.time()-path.stat().st_mtime >= 172800:
                path.unlink(missing_ok=True)
        if in_window(time.time()):
            try:
                if KEY.is_file():
                    lookup(DATA, KEY.read_text().strip())
                last = read_json(DATA / "discovery.json", {}).get("generated", 0)
                if time.time() - last >= 10800:
                    collect(local=True, directory=DATA)
            except Exception:
                traceback.print_exc()
                time.sleep(600)
        time.sleep(60)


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
    for name in ("mac.py", "companies.txt", "config.toml", "data/boards.json", "docs/index.html",
                 "jobwatch/__init__.py", "jobwatch/geo.py", "jobwatch/match.py", "jobwatch/roles.py",
                 "jobwatch/discovery.py", "jobwatch/leads.py", "sponsors.json"):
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
        server.serve_forever()
    elif sys.platform != "darwin":
        raise SystemExit("Installation requires macOS.")
    elif cmd == "install":
        install()
    elif cmd == "key":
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
        if cmd == "uninstall":
            stop()
            PLIST.unlink(missing_ok=True)
        KEY.unlink(missing_ok=True)
        (DATA / "leads.json").unlink(missing_ok=True)
        print("Key and indexed results removed.")
        if cmd == "uninstall":
            print("Agent stopped. Remaining app files:", APP)
    elif cmd == "status":
        print("Dashboard", URL, "· API key", "configured" if KEY.exists() else "off")
        print("In weekday collection window:", in_window(time.time()))
        for name in ("discovery", "leads"):
            d = read_json(DATA / (name + ".json"), {})
            print(name, time.ctime(d["generated"]) if d else "no run yet")
        if LOG.exists():
            print(LOG.read_text()[-1500:])
    else:
        raise SystemExit("Usage: python3 mac.py install | key | status | forget | uninstall")


if __name__ == "__main__":
    os.umask(0o077)
    main()
