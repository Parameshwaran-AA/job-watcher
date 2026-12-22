"""Bounded searches on public Workday career sites. No sessions or sign-in."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from urllib.parse import unquote
from urllib.request import Request
from zoneinfo import ZoneInfo

from . import match, geo

PT = ZoneInfo("America/Los_Angeles")
SITES = json.loads((Path(__file__).resolve().parents[1]/"data/workday.json").read_text())


def root(tenant, shard, site):
    # The directory never supplies a request URL.
    if not (re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", tenant)
            and re.fullmatch(r"wd[0-9]{1,3}", shard)
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,90}", site)):
        raise ValueError("Invalid Workday site")
    return f"https://{tenant}.{shard}.myworkdayjobs.com"


def home(tenant, entry):
    _, shard, site = entry
    return root(tenant, shard, site) + "/" + site


def job_url(base, path):
    if not isinstance(path, str) or not path.startswith("/job/") or not 5 < len(path) < 1600:
        return None
    decoded = unquote(path)
    if (re.search(r"[\\?#%\x00-\x1f\x7f]", decoded)
            or any(part in ("", ".", "..") for part in decoded.split("/")[2:])):
        return None
    return base + path


def posted_day(value, today):
    text = str(value).strip().lower()
    if text in ("posted today", "today"):
        return today
    if text in ("posted yesterday", "yesterday"):
        return today - timedelta(days=1)
    match = re.fullmatch(r"(?:posted )?(\d{1,3})\+? days? ago", text)
    if match:
        return today - timedelta(days=int(match[1]))
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def load(tenant, entry, now, read):
    _, shard, site = entry
    host = root(tenant, shard, site)
    url = f"{host}/wday/cxs/{tenant}/{site}/jobs"
    local = datetime.fromtimestamp(now, PT)
    # The second search rotates. Never walk an entire enterprise directory.
    queries = ("software", ("data", "machine learning", "backend", "data")[((local.hour-8)//3) % 4])
    jobs, invalid, errors = {}, 0, 0
    for i, query in enumerate(queries):
        req = Request(url, data=json.dumps(dict(appliedFacets={}, searchText=query,
                                                limit=20, offset=0)).encode(),
                      headers={"Content-Type":"application/json", "Accept":"application/json",
                               "Accept-Language":"en-US", "User-Agent":"JobWatcher/3 personal career monitor"})
        try:
            rows = read(req)["jobPostings"]
            if not isinstance(rows, list):
                raise ValueError("Bad Workday response")
        except Exception:
            if not i:
                raise
            errors += 1
            break
        for row in rows[:20]:
            if not isinstance(row, dict) or not isinstance(row.get("title"), str):
                invalid += 1
                continue
            path = row.get("externalPath")
            link = job_url(home(tenant, entry), path)
            if not link:
                invalid += 1
                continue
            day = posted_day(row.get("postedOn"), local.date())
            # A date bucket, never a claim about the exact posting hour.
            stamp = int(datetime.combine(day, datetime.min.time(), PT).timestamp()) if day else 0
            jobs[path] = dict(id=path, jobUrl=link, title=row["title"], location=row.get("locationsText"),
                              publishedAt=stamp, day=day.isoformat() if day else "")
    if invalid and not jobs:
        raise ValueError("Workday links unavailable")
    return dict(jobs=list(jobs.values()), malformed=invalid, failures=errors)


RECENT = "https://raw.githubusercontent.com/ConorsCode/open-jobs-data/main/data/new-jobs.json"


def review_links(rows, now, stamp, settings):
    """Unverified dates stay entirely outside the dated job collection."""
    if not isinstance(rows, list):
        raise ValueError("Invalid backup directory")
    sites = {home(k,v):v[0] for k,v in SITES.items()}
    links = {}
    for row in rows[:30000]:
        if not isinstance(row, dict) or row.get("platform") != "workday":
            continue
        url, title = row.get("applyUrl"), row.get("title")
        if not isinstance(url, str) or not isinstance(title, str) or not 0 < len(title) <= 180:
            continue
        base = url.partition("/job/")[0]
        if base not in sites or job_url(base, row.get("jobId")) != url:
            continue
        first = stamp(row.get("firstSeenAt"))
        if not 0 < first <= now or now-first >= 172800:
            continue
        posted = stamp(row.get("postedAt"))
        if posted and not 0 <= now-posted < 172800:
            continue
        if (match.title_family(title) not in settings["role_families"] or match.TOO_SENIOR.search(title)
                or re.search(r"\b(?:intern|internship|extern)\b", title, re.I)):
            continue
        locs = row.get("locations")
        loc = ", ".join(x for x in locs if isinstance(x, str))[:160] if isinstance(locs,list) else ""
        if geo.is_us(loc):
            links[url] = dict(url=url, company=sites[base], title=title, location=loc, found=first)
    return list(links.values())[:60]
