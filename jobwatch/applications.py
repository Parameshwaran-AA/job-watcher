"""Local application policy and durable journal. No browser imports in the server."""
from contextlib import closing, contextmanager
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import tomllib

from .discovery import PT, TTL, active, in_window

LIMIT = 5
APP = Path.home() / "Library/Application Support/JobWatcher"
PRIVATE = APP / "applications"
PYTHON = PRIVATE / "venv/bin/python"
KEY = re.compile(r"lever:([a-zA-Z0-9][a-zA-Z0-9_-]{0,69}):([a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12})")
TEMPLATE = '''# Private Mac file. Use straight quotes. Run preview to see exact values.
# Add only Lever board slugs where the employer and site permit automated submission.
boards = []
locations = []
max_years = 4
# Leave false to require a positive sponsorship signal in the job description.
allow_unknown_sponsorship = false

[contact]
name = ""
email = ""
phone = ""
# org = ""
# linkedin = ""
# github = ""
# portfolio = ""

[roles]
# Exact title on the left and local PDF on the right. Remove # to activate a line.
# "Software Engineer" = "~/Documents/software.pdf"
# "Backend Engineer" = "~/Documents/backend.pdf"
# "Data Engineer" = "~/Documents/data.pdf"

[answers]
# Optional. Use exact question text and exact answer, valid for EVERY approved employer.
# "How did you hear about us?" = "Company careers page"
'''


class Review(Exception):
    """Only safe, fixed messages may enter the journal."""


def norm(s):
    return " ".join(s.split()).casefold()


def today(now):
    return datetime.fromtimestamp(now, PT).date().isoformat()


def prepare():
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    PRIVATE.chmod(0o700)
    file = PRIVATE/"rules.toml"
    if not file.exists():
        with file.open("x") as out:
            out.write(TEMPLATE)
    file.chmod(0o600)


def pause():
    (PRIVATE/"enabled").unlink(missing_ok=True)


def check(ok, message):
    if not ok:
        raise Review(message)


def rules():
    file = PRIVATE/"rules.toml"
    check(not file.is_symlink() and file.stat().st_mode & 0o077 == 0, "Make rules.toml private with chmod 600.")
    raw = file.read_bytes()
    try:
        r = tomllib.loads(raw.decode())
    except (ValueError, UnicodeError):
        raise Review("Check quotes and syntax in rules.toml.") from None
    check(set(r) == {"boards","locations","roles","contact","answers","max_years","allow_unknown_sponsorship"},
          "Check the section and setting names against the template.")
    for k in ("boards","locations"):
        check(isinstance(r[k], list) and r[k] and all(isinstance(v,str) and v.strip() for v in r[k]),
              "Add approved boards and exact locations.")
    check(all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,69}", b) for b in r["boards"]), "Use board slugs only.")
    check(type(r["allow_unknown_sponsorship"]) is bool and type(r["max_years"]) is int and 0 <= r["max_years"] <= 70,
          "Check sponsorship and experience settings.")
    for k in ("roles","contact","answers"):
        section = r[k]
        check(isinstance(section,dict) and all(norm(a) and isinstance(b,str) and b.strip() for a,b in section.items()),
              "Complete the required details and remove empty optional values.")
        r[k] = {norm(a):b.strip() for a,b in section.items()}
        check(len(r[k]) == len(section), "Remove duplicate labels.")
    c = r["contact"]
    check({"name","email","phone"} <= c.keys() <= {"name","email","phone","org","linkedin","github","portfolio"}
          and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", c["email"]) and len(re.sub(r"\D","",c["phone"])) >= 7,
          "Check the name, email, phone and optional contact fields.")
    check(r["roles"], "Add an exact job title and a PDF.")
    signature = hashlib.sha256(raw)
    for code in (Path(__file__), Path(__file__).with_name("lever_form.py"), Path(__file__).parents[1]/"applications.py"):
        signature.update(hashlib.sha256(code.read_bytes()).digest())
    files = {}
    for title, name in r["roles"].items():
        path = Path(name).expanduser()
        check(path.is_absolute() and path.suffix.lower() == ".pdf" and path.is_file()
              and 0 < path.stat().st_size <= 5000000, "Use an existing local PDF up to 5 MB.")
        if name not in files:
            files[name] = path.read_bytes()
        check(files[name].startswith(b"%PDF-"), "Invalid PDF.")
        r["roles"][title] = files[name]
        signature.update(hashlib.sha256(files[name]).digest())
    r["signature"] = signature.hexdigest()
    return r


def enable(r):
    with journal() as db:
        db.execute("INSERT OR REPLACE INTO meta VALUES('approval',?)",(r["signature"],))
    (PRIVATE/"enabled").write_text(r["signature"])


def armed(r, db=None):
    marker = PRIVATE/"enabled"
    if db is None:
        with journal() as conn:
            return armed(r,conn)
    return (marker.exists() and marker.read_text()==r["signature"]
                and db.execute("SELECT 1 FROM meta WHERE key='approval' AND value=?",
                               (r["signature"],)).fetchone() is not None)


@contextmanager
def journal():
    with closing(sqlite3.connect(PRIVATE/"journal.sqlite", timeout=10, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
        CREATE TABLE IF NOT EXISTS entries(
          id TEXT PRIMARY KEY, board TEXT, title TEXT, company TEXT, location TEXT, url TEXT,
          posted INTEGER, stamp INTEGER, day TEXT, status TEXT, reason TEXT, fingerprint TEXT);
        CREATE TABLE IF NOT EXISTS blocked(id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
        """)
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db


def sync(ids):
    if not isinstance(ids,list) or len(ids)>500 or any(not isinstance(k,str) or not KEY.fullmatch(k) for k in ids):
        raise ValueError()
    with journal() as db:
        db.executemany("INSERT OR IGNORE INTO blocked VALUES(?)", [(k,) for k in ids])
        db.execute("INSERT OR REPLACE INTO meta VALUES('sync',?)", (int(time.time()),))


def usage(db, now):
    return db.execute("SELECT COUNT(*) FROM entries WHERE day=? AND status!='review'", (today(now),)).fetchone()[0]


def summary(now):
    if not (PRIVATE/"rules.toml").exists():
        return {"installed":False}
    with journal() as db:
        rows = db.execute("SELECT id,company,title,url,location,status,reason,day,stamp FROM entries "
                          "WHERE status!='review' OR posted>? ORDER BY stamp DESC", (now-TTL,)).fetchall()
        last = db.execute("SELECT value FROM meta WHERE key='last'").fetchone()
        return dict(installed=True, enabled=(PRIVATE/"enabled").exists(), used=usage(db, now),
                    window=in_window(now), last=int(last[0]) if last else 0, rows=[dict(x) for x in rows])


def board(j):
    m = KEY.fullmatch(j.get("id",""))
    if m and j.get("source")=="lever" and j.get("url")==f"https://jobs.lever.co/{m[1]}/{m[2]}":
        return m[1]
    return ""


def candidates(now):
    file = APP/"local/discovery.json"
    if not file.exists():
        return []
    batch = json.loads(file.read_bytes())
    if not 0 <= now-batch.get("generated",0) < TTL:
        return []
    valid = [j for j in batch["jobs"] if board(j) and active(j, now)]
    return sorted(valid, key=lambda j:(not bool(j.get("h1bName") and j.get("h1b")),
                                        j.get("sponsorship")!="mentioned", -j["posted"]))


def reason(j, r):
    if board(j) not in r["boards"]:
        return "Board outside approval list"
    if norm(j["title"]) not in r["roles"]:
        return "Title outside rules"
    if not j.get("us") or norm(j["location"]) not in {norm(x) for x in r["locations"]}:
        return "Location outside rules"
    if j.get("intern") or j.get("over") or (j.get("expMin") or 0)>r["max_years"]:
        return "Experience or internship"
    if j.get("visaWarning") or j.get("sponsorship")=="warning":
        return "Visa or clearance warning"
    if j.get("sponsorship")!="mentioned" and not r["allow_unknown_sponsorship"]:
        return "Sponsorship unclear"
    return ""


def fingerprint(j):
    return json.dumps([board(j).casefold(),norm(j["title"]),norm(j["location"])])


def available(db, j, now):
    return not db.execute("""
        SELECT 1 FROM blocked WHERE id=? UNION ALL SELECT 1 FROM entries WHERE id=?
        OR (status!='review' AND ((board=? AND day=?) OR (fingerprint=? AND stamp>?))) LIMIT 1
    """, (j["id"],j["id"],board(j),today(now),fingerprint(j),now-30*86400)).fetchone()


def record(db,j,now,status,message):
    db.execute("INSERT INTO entries VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               (j["id"],board(j),j["title"],j["company"],j["location"],j["url"],j["posted"],
                now,today(now),status,message,fingerprint(j)))


def reserve(j,r):
    # Commit the slot before any request containing application data can leave.
    # An interrupted or rejected POST consumes its slot and stays uncertain.
    with journal() as db:
        check(armed(r,db) and rules()["signature"]==r["signature"], "Paused or approval changed")
        now = int(time.time())
        check(in_window(now) and active(j,now) and not reason(j,r), "Outside application window")
        check(usage(db,now)<LIMIT and available(db,j,now), "Already tracked or at limit")
        check(armed(r,db), "Paused")
        record(db,j,now,"uncertain","Check with employer before applying again")


def tick(send):
    if not (PRIVATE/"enabled").exists():
        return
    if not (PRIVATE/"journal.sqlite").is_file():
        pause()
        return
    now = int(time.time())
    if not in_window(now):
        return
    try:
        r = rules()
        if not armed(r):
            pause()
            return
        jobs = candidates(now)
    except Exception:
        pause()
        return
    with journal() as db:
        db.execute("DELETE FROM entries WHERE status='review' AND posted<=?",(now-TTL,))
        db.execute("INSERT OR REPLACE INTO meta VALUES('last',?)",(now,))
        if usage(db,now)>=LIMIT:
            return
        chosen = next((j for j in jobs if not reason(j,r) and available(db,j,now)),None)
    if not chosen:
        return
    try:
        confirmed = send(chosen,r,lambda:reserve(chosen,r))
        message = "Receipt missing or unsupported"
    except Review as e:
        confirmed, message = False,str(e)
    except Exception:
        confirmed, message = False,"Browser or network error"
    with journal() as db:
        entry = db.execute("SELECT status FROM entries WHERE id=?",(chosen["id"],)).fetchone()
        if not entry:
            record(db,chosen,now,"review",message)
        elif confirmed and entry[0]=="uncertain":
            db.execute("UPDATE entries SET status='confirmed',reason='Employer form confirmed receipt' WHERE id=?",
                       (chosen["id"],))
