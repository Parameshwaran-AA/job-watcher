"""Select a bounded weekly employer rotation and attach historical H-1B evidence."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Los_Angeles")
DATA = Path(__file__).resolve().parents[1]/"data"
HISTORY = json.loads((DATA/"history.json").read_text(encoding="utf-8")) if (DATA/"history.json").is_file() else {}
YC = "https://raw.githubusercontent.com/yc-oss/api/main/companies/hiring.json"
OPEN = "https://raw.githubusercontent.com/datascry/openroles/main/data/tenants/"
KINDS = ("ashby", "greenhouse", "lever")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,69}")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,95}")
LIMIT = 40
ALIASES = {"amd":"advancedmicrodevices", "geico":"governmentemployeesinsurancecompanygeico",
           "travelers":"thetravelersindemnity", "cisco":"ciscosystems", "micron":"microntechnology", "openai":"openaiopco",
           "target":"targetenterprise", "doordashusa":"doordash", "gilead":"gileadsciences",
           "agilent":"agilenttechnologies", "metaplatforms":"meta"}
SHORT = {"ibm","amd","hp","sap","dell","meta","uber","visa","lyft","ebay","att","geico","apple",
         "adobe","cisco","tesla","amgen","waymo","sofi","okta","zoom","intel","cvs","ford","etsy"}
AMBIGUOUS = {"current","general","modern","simple","applied","verge","platform","bridge","square",
             "forward","linear","spring","source","circle","parallel","remote","rocket","public","together"}


def key(name):
    # Never match a prefix or a substring. Preserve words such as Systems and Health.
    name = re.sub(r"(?i)(?:[ ,]+(?:incorporated|inc|corporation|corp|l[.]?l[.]?c|ltd)[.]?)+$", "", name.strip())
    return re.sub("[^a-z0-9]", "", name.lower()) if name.isascii() else ""


def eligible(k):
    return (len(k) >= 6 or k in SHORT) and k not in AMBIGUOUS


def evidence(name):
    k = key(name)
    return HISTORY.get(ALIASES.get(k, k)) if eligible(k) or k in ALIASES else None


def tag(row):
    record = evidence(row["company"])
    if record:
        row.update(h1bName=record[0], h1b=record[1], h1bYear=record[2])


def yc_companies(rows):
    result = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("isHiring") is not True or row.get("status") != "Active":
            continue
        name, slug = row.get("name"), row.get("slug")
        if not (isinstance(name, str) and 0 < len(name) < 85 and isinstance(slug, str) and SLUG.fullmatch(slug)
                and isinstance(row.get("regions"), list) and "United States of America" in row["regions"]):
            continue
        try:
            host = (urlsplit(str(row.get("website"))).hostname or "").removeprefix("www.")
        except ValueError:
            continue
        k = key(name)
        if "." in host and len(k) >= 6 and k == key(slug) == key(host.split(".")[0]):
            result[k] = [name, slug]
    return result


def rotate(items, week, n):
    if not items:
        return []
    start = week*n % len(items)
    return (items[start:] + items[:start])[:n]


def valid(board):
    return (isinstance(board, list) and len(board) == 4 and all(isinstance(x, str) for x in board)
            and board[0] in KINDS and TOKEN.fullmatch(board[1]) and 0 < len(board[2]) < 85
            and (not board[3] or SLUG.fullmatch(board[3])) and key(board[1]) == key(board[2])
            and (not board[3] or key(board[3]) == key(board[1])))


def weekly(prior, roster, now, reader, allowed):
    today = datetime.fromtimestamp(now, PT).date()
    monday = today - timedelta(days=today.weekday())
    week = monday.isoformat()
    week_number = monday.toordinal() // 7
    excluded = {key(v) for _, token, name in roster for v in (token, name)}
    excluded.update({ALIASES.get(k, k) for k in excluded})
    old = [b for b in prior.get("boards", [])[:LIMIT] if valid(b) and key(b[1]) not in excluded]
    if prior.get("week") == week or prior.get("attempt") == str(today):
        return dict(prior, boards=old)

    errors = []

    def read(label, url):
        try:
            if allowed():
                rows = reader(url)
                if isinstance(rows, list) and rows and len(rows) <= 60000:
                    return rows
        except Exception:
            pass
        errors.append(label)
        return []

    yc = yc_companies(read("YC", YC))
    live = {}
    for kind in KINDS:
        for row in read(kind, OPEN+kind+".json"):
            if not isinstance(row, dict) or row.get("status") != "live" or row.get("ats") != kind:
                continue
            token = row.get("slug")
            if isinstance(token, str) and TOKEN.fullmatch(token) and len(key(token)) >= 6:
                live.setdefault(key(token), (kind, token))
    yc_pool, other = [], []
    last = {key(b[1]) for b in old}
    for k in sorted(live.keys() - excluded):
        if ALIASES.get(k, k) in excluded:
            continue
        if k in yc:
            yc_pool.append([*live[k], *yc[k]])
        elif eligible(k) and k in HISTORY and key(HISTORY[k][0]) == k:
            other.append([*live[k], HISTORY[k][0], ""])
    # Use fixed weekly offsets even when Friday's cloud artifact has expired by Monday.
    def choose(pool, n):
        candidates = rotate(pool, week_number, n)
        if not last.intersection(key(b[1]) for b in candidates):
            return candidates
        return rotate([b for b in pool if key(b[1]) not in last], week_number, n)
    boards = choose(yc_pool, 12)
    boards += choose(other, LIMIT-len(boards))
    if not boards and (yc_pool or other):
        boards = rotate(yc_pool + other, week_number, LIMIT)
    if not boards:
        return dict(prior, boards=old, attempt=str(today), errors=errors or ["No matches"], stale=True)
    # Additional YC pages are for manual review. A hiring flag carries no job timestamp.
    pages = rotate([yc[k] for k in sorted(yc.keys() - excluded - set(live))], week_number, 20)
    return dict(week=week, attempt=str(today), boards=boards, pages=pages, errors=errors)
