"""Additional, silent job feeds. Runs on Python 3.11+ without third-party packages."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
import json
from pathlib import Path
import re
import threading
import time
import tomllib
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from . import employers, geo, jobright, match, roles, startups, workday

ROOT = Path(__file__).resolve().parents[1]
PT = ZoneInfo("America/Los_Angeles")
TTL = 48 * 3600
API = {
    "workday": None,  # Tenant-specific POST prepared by workday.load
    "jobright": jobright.HISTORY,
    "hackernews": startups.HN_JOBS,
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{}/postings?limit=100",
    "jobicy": "https://jobicy.com/api/jobs?count=100&geo=usa",
    "himalayas": "https://himalayas.app/jobs/api?limit=20",
}
LOCKS = {k: threading.Lock() for k in API}
LAST = dict.fromkeys(API, 0.0)


def in_window(now, *, manual=False):
    local = datetime.fromtimestamp(now, PT)
    return local.weekday() < 5 and (manual or 8 <= local.hour < 20)


def stamp(value):
    if not value:
        return 0
    try:
        if str(value).isdigit():
            n = int(value)
            return n // 1000 if n > 10**12 else n
        try:
            d = datetime.fromisoformat(value)
        except ValueError:
            d = parsedate_to_datetime(value)
        return int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp())
    except (ValueError, TypeError, OverflowError, AttributeError):
        return 0


def active(row, now):
    return (0 < row["posted"] <= now and now - min(row["posted"], row["found"]) < TTL
            and (not row.get("expires") or now < row["expires"]))


def read_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, result):
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(path)


def fetch(url):
    if isinstance(url, Request):
        with urlopen(url, timeout=10) as stream:
            return json.loads(stream.read(2_000_000))
    markdown = url.startswith("https://raw.githubusercontent.com/jobright-ai/")
    req = Request(url, headers={"Accept": "text/plain" if markdown else "application/json",
                                "User-Agent": "JobWatcher/3 personal career monitor"})
    with urlopen(req, timeout=18) as stream:
        if markdown:
            raw = stream.read(1_000_001)
            if len(raw) > 1_000_000:
                raise ValueError("Jobright table too large")
            return raw.decode("utf-8")
        return json.loads(stream.read(32 * 1024 * 1024))


STARTUPS = startups.registry()
EXPANDED = read_json(ROOT / "data/expanded.json", [])
EXTRA_CODES = {f"{kind}:{token}" for kind, token, _ in EXPANDED}
DIRECT = {"ashby", "greenhouse", "lever", "smartrecruiters"}


def boards(local):
    codes = {}
    if local:
        for line in (ROOT / "companies.txt").read_text().splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                fields = line.split("#", 1)[0].split(maxsplit=3)
                code = fields[0]
                name = fields[3] if len(fields) == 4 else code.split(":")[-1]
                kind, token = code.split(":", 1)
                if kind in DIRECT:
                    codes[kind, token] = name
    for kind, token, name in read_json(ROOT / "data/boards.json", []) + EXPANDED:
        if kind not in DIRECT or not re.fullmatch(r"[\w-]+", token):
            raise ValueError("Invalid employer board")
        codes.setdefault((kind, token), name)
    for code, (name, _) in STARTUPS.items():
        kind, token = code.split(":")
        codes.setdefault((kind, token), name)
    codes["hackernews", "yc"] = "YC via Hacker News"
    if local:
        for token, (name, _, _) in workday.SITES.items():
            codes["workday", token] = name
        for kind in ("himalayas", "jobicy"):
            codes[kind, "remote"] = kind.title()
        for token in jobright.LISTS:
            codes["jobright", token] = "Jobright"
    return [(k, t, n.strip()) for (k, t), n in codes.items()]


def clean(text):
    return html.unescape(re.sub(r"<[^>]*>", " ", text or "")).strip()


def fields(kind, token, j):
    if kind == "greenhouse":
        return j["title"], (j.get("location") or {}).get("name"), j["absolute_url"], j.get("first_published"), "", ""
    if kind == "lever":
        return (j["text"], j["categories"].get("location"), j["hostedUrl"], j.get("createdAt"),
                j.get("descriptionPlain"), j.get("country"))
    if kind in ("ashby", "hackernews", "jobright", "workday"):
        locations = [j.get("location")] + [s.get("location") for s in (j.get("secondaryLocations") or [])]
        where = " · ".join(dict.fromkeys(loc for loc in locations if loc))
        return j["title"], where, j["jobUrl"], j.get("publishedAt"), j.get("descriptionPlain"), ""
    if kind == "smartrecruiters":
        loc = j.get("location") or {}
        where = loc.get("fullLocation") or ", ".join(filter(None, [loc.get("city"), loc.get("region"), loc.get("country")]))
        url = "https://jobs.smartrecruiters.com/" + token + "/" + j["id"]
        return j["name"], where, url, j.get("releasedDate"), "", loc.get("country")
    if kind == "jobicy":
        return j["jobTitle"], j.get("jobGeo"), j["url"], j.get("pubDate"), j.get("jobDescription"), ""
    loc = ", ".join(j.get("locationRestrictions") or []) or "Worldwide"
    return j["title"], loc, j["applicationLink"], j.get("pubDate"), j.get("description"), ""


NO_VISA = re.compile(
    r"\b(?:cannot|can't|unable to|will not|does not|do not|not able to|won't)\s+"
    r"(?:currently\s+)?(?:offer |provide |support |consider )?(?:any |immigration |work |employment |visa |h-?1b ){0,4}sponsor"
    r"|\bwithout (?:the need for )?(?:current or future |any |visa |employment )*sponsorship\b"
    r"|\bno (?:visa |employment |immigration )?sponsorship (?:is |will be )?(?:available|provided|offered)"
    r"|\bsponsorship (?:of new applicants [^.]{0,150})?(?:is |will be )?not (?:available|provided|offered|possible)"
    r"|\b(?:must be (?:a )?|only )u\.?s\.? citizens?\b", re.I)
SKILLS = re.compile(r"\b(?:java|python|kafka|kubernetes|gcp|bigquery|vllm|tensorflow|fastapi|spark|airflow|snowflake|postgresql|aws|pytorch|spring boot|sql|rag|llms?|docker|dbt|mysql|redis)\b", re.I)
VESTING = re.compile(r"\b(?:equity|stock|vesting|vested|options)\b[^.!?]{0,40}?\b(?:over |for )?\d+\s+years?\b", re.I)


def required_years(text, title, startup):
    # Do not interpret stock vesting as work experience or infer seniority
    # from an employer's generic "Member of Technical Staff" title.
    if startup:
        title = re.sub(r"\bmember of technical staff\b", "", title, flags=re.I)
    return match.parse_experience(VESTING.sub(" ", text), title)


def listed_contact(text):
    """Require a named recruiting role in the listing. No guessing from authors or email."""
    label = r"(?i:\b(recruiter|talent acquisition contact|recruiting contact|hiring manager))\s*:\s*"
    name = r"[A-Z][^\W\d_]{1,30}(?:[-'][A-Z][^\W\d_]{1,30})?"
    names = set()
    for m in re.finditer(label + rf"({name}(?: {name}){{1,2}})(?=$|[.,;:|()•·]|\s+[-<(]| \|)", text):
        if startups.EXCLUDE.search(text[max(0, m.start()-140):m.end()+140]):
            continue
        if re.search(r"\b(?:Team|Recruiter|Recruiting|Manager|Contact|Talent|Acquisition|Hiring|"
                     r"People|Support|Careers|Apply|Now|Human|Resources|Required|Engineering)\b", m[2]):
            continue
        names.add((m[2], "Hiring manager" if m[1].lower() == "hiring manager" else "Recruiter"))
    return names.pop() if len(names) == 1 else None


def enrich(row, desc, settings):
    text = re.sub(r"\s+", " ", clean(html.unescape(desc or ""))).replace("’", "'")
    row["visaWarning"] = bool(NO_VISA.search(text) or re.search(
        r"\b(?:no (?:visa |h-?1b )?sponsorship\b|not sponsor(?:ing)? (?:now|visas?)|"
        r"must (?:have|hold) (?:active |an active )?(?:security |secret )clearance)", text, re.I))
    row["sponsorship"] = "warning" if row["visaWarning"] else (
        "mentioned" if re.search(r"\b(?:visa sponsorship (?:is )?(?:available|offered)|"
                                  r"we (?:can |will )?sponsor (?:work |employment )?visas)\b", text, re.I)
        else "unknown")
    if row.get("source") in {"greenhouse", "ashby", "lever", "LinkedIn posts", "LinkedIn jobs", "Indeed"}:
        contact = listed_contact(text)
        if contact:
            row["recruiter"], row["contactKind"] = contact
        mailbox = startups.recruiting_inbox(text)
        if mailbox:
            row["inbox"] = mailbox
    row["skills"] = sorted(set(t.upper() for t in SKILLS.findall(text)))
    row["expMin"], row["expMax"] = required_years(text, row["title"], row.get("startup") or "member of technical staff" in row["title"].lower())
    row["over"] = not match.within_ceiling(row["expMin"], settings["max_years_experience"])


def collect_questions(data):
    """Public question labels only. Do not keep screening responses or demographic sections."""
    items = []
    for q in (data.get("questions") or [])[:60]:
        if not isinstance(q, dict):
            continue
        label = " ".join(clean(html.unescape(str(q.get("label") or ""))).split())[:280]
        if not label or re.search(r"\b(gender|race|ethnicity|disability|veteran|orientation|pronouns?|"
                                  r"religion|birth|ssn|social security|passport|national origin)\b", label, re.I):
            continue
        items.append(dict(label=label, required=q.get("required") is True))
    return items


def details(jobs, existing, reader, settings, stats, *, manual=False, deadline=None):
    # Reuse every cached description before spending the 75-request budget.
    counts, pending = defaultdict(int), []
    for j in sorted(jobs.values(), key=lambda j: j["posted"], reverse=True):
        if not (j["source"] == "greenhouse" and j["us"] and not j["intern"]):
            continue
        prior = existing.get(j["id"], {})
        if prior.get("detail") and "questions" in prior:
            for field in ("detail", "expMin", "expMax", "over", "visaWarning", "skills", "questions", "sponsorship"):
                j[field] = prior[field]
            for field in ("inbox", "recruiter", "contactKind"):
                if prior.get(field):
                    j[field] = prior[field]
            continue
        _, token, job_id = j["id"].split(":", 2)
        if not job_id.isdigit():
            continue
        pending.append((counts[token], token, job_id, j))
        counts[token] += 1
    # Take the newest role per board first. Stable sorting preserves recency within a round.
    for _, token, job_id, j in sorted(pending, key=lambda row: row[0])[:75]:
        if (deadline is not None and time.monotonic() >= deadline) or not in_window(time.time(), manual=manual):
            break
        time.sleep(.3)
        try:
            data = reader(API["greenhouse"].format(token)+"/"+job_id+"?questions=true")
            if data.get("content") or data.get("questions"):
                enrich(j, data.get("content", ""), settings)
                j["questions"] = collect_questions(data)
                for field in data.get("questions") or []:
                    if not isinstance(field, dict):
                        continue
                    note = clean(html.unescape(str(field.get("label", "")) + " " + str(field.get("description") or "")))
                    if NO_VISA.search(note):
                        j["visaWarning"] = True
                        j["sponsorship"] = "warning"
                j["detail"] = True
        except Exception:
            key = "greenhouse:" + token
            stats[key]["detailErrors"] = stats[key].get("detailErrors", 0)+1


def extract(board, data, now, settings, sponsors, registry=None):
    kind, token, name = board
    rows = data if kind == "lever" else data["content" if kind == "smartrecruiters" else "jobs"]
    if not isinstance(rows, list):
        raise ValueError("Invalid feed")
    stats = dict(total=len(rows), undated=0, invalid=0, fresh=0, matches=0)
    found = []
    code = f"{kind}:{token}"
    startup = (STARTUPS if registry is None else registry).get(code)
    for j in rows:
        try:
            if j.get("isListed") is False:
                continue
            title, loc, url, date, desc, country = fields(kind, token, j)
            posted, expires = stamp(date), stamp(j.get("expiryDate"))
            if not posted:
                stats["undated"] += 1
                continue
            if posted > now or now - posted >= TTL or (expires and expires <= now):
                continue
            stats["fresh"] += 1
            title, loc = clean(title), clean(loc)
            family = match.title_family(title)
            technical = (re.search(r"\bmember of technical staff\b", title, re.I)
                         and re.search(r"\b(?:software|data|LLM|ML|AI|Python|inference|platform|backend|engineering)\b",
                                       title + " " + clean(desc or ""), re.I))
            if technical and not family and not match.NOT_ENGINEERING.search(title):
                family = "swe"
            if ((startup or kind == "hackernews") and not family
                    and not match.NOT_ENGINEERING.search(title) and startups.ROLE.search(title)):
                family = "swe"
            senior_title = title
            if technical or startup or kind == "hackernews":
                # Some startups use this as a generic engineering title.
                senior_title = re.sub(r"\bmember of technical staff\b", "", title, flags=re.I)
            if family not in settings["role_families"] or match.TOO_SENIOR.search(senior_title):
                continue
            if re.search(r"\b(?:electrical|analog design|mechanical|pre[- ]?sales|extern)\b", title, re.I):
                continue
            if family == "ai" and not technical and not re.search(r"engineer|scientist|developer|research|mlops|programmer", title, re.I):
                continue
            if (not url or urlsplit(url).scheme != "https" or not urlsplit(url).hostname
                    or urlsplit(url).username is not None or "\\" in url):
                stats["invalid"] += 1
                continue
            lo, hi = required_years(clean(desc), title, technical or startup or kind == "hackernews")
            uid = f"{kind}:{token}:" + str(j.get("id") or j.get("guid") or url)
            us = country.upper() == "US" if country else geo.is_us(loc)
            if kind == "ashby" and not j.get("secondaryLocations"):
                address = (j.get("address") or {}).get("postalAddress") or {}
                if address.get("addressCountry"):
                    us = geo.is_us(loc + " " + address["addressCountry"])
            company = clean(j.get("companyName") or name)
            if not company:
                stats["invalid"] += 1
                continue
            item = dict(id=uid, company=company, title=title, location=loc, url=url,
                              posted=posted, expires=expires, found=now, family=family, source=kind,
                              score=None, expMin=lo, expMax=hi, liveDays=(now-posted)//86400,
                              over=not match.within_ceiling(lo, settings["max_years_experience"]),
                              us=us, intern=roles.is_intern(title),
                              h1b=sponsors.get(token, {}).get("approvals"),
                              capExempt=f"{kind}:{token}" in settings.get("cap_exempt", []))
            if code in EXTRA_CODES or kind in ("jobright", "workday") or startup:
                item["expanded"] = True
            if kind == "jobright":
                item.update(postedDay=j["day"], workplace=j["model"], h1b=None)
            if kind == "workday":
                item.update(postedDay=j["day"], h1b=None)
            employers.tag(item)
            if startup or kind == "hackernews":
                item.update(startup=True, yc=bool(kind == "hackernews" or startup[1]))
                if startup and startup[1]:
                    item["ycUrl"] = "https://www.ycombinator.com/companies/" + startup[1]
            if kind == "hackernews":
                item.update(story=j["story"], batch=j["batch"])
                link = urlsplit(url)
                slug = re.match(r"^/companies/([a-z0-9-]+)(?:/|$)", link.path)
                if link.hostname in {"www.ycombinator.com", "ycombinator.com"} and slug:
                    item["ycUrl"] = "https://www.ycombinator.com/companies/" + slug[1]
            if kind == "ashby":
                # Accept only the matching Ashby application URL for this role.
                apply = j.get("applyUrl")
                if apply == url.rstrip("/") + "/application" and urlsplit(url).hostname == "jobs.ashbyhq.com":
                    item["applyUrl"] = apply
                item["team"] = clean(j.get("team") or j.get("department") or "")[:80]
                item["remote"] = j.get("isRemote") is True
                item["workplace"] = {"OnSite": "On-site", "Remote": "Remote", "Hybrid": "Hybrid"}.get(
                    j.get("workplaceType"), "Remote" if item["remote"] else "")
            if desc:
                enrich(item, desc, settings)
            found.append(item)
        except (KeyError, ValueError, TypeError, AttributeError):
            stats["invalid"] += 1
    if rows and stats["invalid"] == len(rows):
        raise ValueError("No readable entries")
    stats["matches"] = len(found)
    return found, stats


def collect(local=False, directory=None, reader=fetch, *, manual=False, deadline=None):
    now = int(time.time())
    if not in_window(now, manual=manual):
        print("Outside weekday collection hours (08:00–20:00 Pacific).")
        return
    path = (directory or ROOT / "docs") / "discovery.json"
    previous = read_json(path, {})
    settings = tomllib.loads((ROOT / "config.toml").read_text())["match"]
    sponsors = read_json(ROOT / "sponsors.json", {})
    sponsors = sponsors.get("companies", sponsors)
    existing = {j["id"]: j for j in previous.get("jobs", []) if active(j, now)}

    def allowed():
        return ((deadline is None or time.monotonic() < deadline)
                and in_window(time.time(), manual=manual))

    def checked_read(request):
        if not allowed():
            raise TimeoutError("Collection paused")
        return reader(request)

    stats, jobs = {}, {}
    roster = boards(local)
    registry = dict(STARTUPS)
    weekly = {}
    with_workday = local and any(b[0] == "workday" for b in roster)
    if with_workday:
        weekly = employers.weekly(previous.get("weekly", {}), roster, now, reader, allowed)
    weekly_codes = set()
    for kind, token, name, slug in weekly.get("boards", []):
        code = f"{kind}:{token}"
        weekly_codes.add(code)
        roster.append((kind, token, name))
        if slug:
            registry[code] = [name, slug]

    def paced(kind, request):
        if not allowed():
            raise TimeoutError("Collection paused")
        with LOCKS[kind]:
            time.sleep(max(0, LAST[kind] + (0.55 if kind == "workday" else 0.30) - time.monotonic()))
            LAST[kind] = time.monotonic()
        return checked_read(request)

    def process(board):
        kind, token, name = board
        code = kind + ":" + token
        prior = previous.get("stats", {}).get(code, {})
        last = prior.get("success", 0)
        if kind == "workday" and now - prior.get("attempt", last) < 3600:
            return code, None, prior
        if kind in ("jobicy", "himalayas", "jobright") and now-last < 3600:
            return code, None, prior
        try:
            if kind == "workday":
                data = workday.load(token, workday.SITES[token], now, lambda req: paced(kind, req))
            else:
                url = API[kind].format(jobright.LISTS[token] if kind == "jobright" else token)
                data = paced(kind, url)
            if kind == "jobright":
                data = jobright.load(token, data, now, checked_read)
            if kind == "hackernews":
                data = startups.story_jobs(data, checked_read, now, TTL, allowed)
            if kind == "himalayas":
                for _ in range(3):
                    cursor = data.get("nextCursor")
                    if not cursor or not allowed():
                        break
                    more = reader(url + "&" + urlencode({"cursor":cursor}))
                    data["jobs"].extend(more["jobs"])
                    data["nextCursor"] = more.get("nextCursor")
            items, status = extract(board, data, now, settings, sponsors, registry)
            if code in weekly_codes:
                for job in items:
                    job.update(weekly=True, expanded=True)
            if kind == "workday":
                status.update(detailErrors=data["failures"])
            if kind in ("jobright", "workday"):
                status["invalid"] += data["malformed"]
            if kind == "hackernews":
                status.update(detailErrors=data["failures"], checked=data["checked"])
            return code, items, dict(status, success=now)
        except Exception as e:
            return code, None, dict(error=str(getattr(e, "code", type(e).__name__)), success=last, attempt=now)

    # Interleave providers so one rate-limited queue cannot tie up all workers.
    # Keep the original result order so direct boards win over directory links.
    offsets = defaultdict(int)
    def order(board):
        kind = board[0]
        offsets[kind] += 1
        return (kind in DIRECT and kind+":"+board[1] not in weekly_codes, offsets[kind])

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = {b[:2]: pool.submit(process, b) for b in sorted(roster, key=order)}
        for board in roster:
            code, items, status = results[board[:2]].result()
            stats[code] = status
            if (items is None or code.endswith(":remote") or code.startswith(("smartrecruiters:", "workday:"))
                    or (code == "hackernews:yc" and status.get("detailErrors"))):
                for key, j in existing.items():
                    if key.startswith(code + ":"):
                        jobs[key] = j
            for item in items or []:
                prior = existing.get(item["id"], {})
                item["found"] = prior.get("found", now)
                if item["source"] == "workday" and prior and prior["posted"] < item["posted"]:
                    item.update(posted=prior["posted"], postedDay=prior["postedDay"])
                jobs[item["id"]] = item
    result = dict(generated=now, jobs=list(jobs.values()), stats=stats,
                  startupBoards=list(registry), ycBoards=[k for k, (_, slug) in registry.items() if slug])
    if local:
        sites = {t:[name, workday.home(t, workday.SITES[t])] for k,t,name in roster if k == "workday"}
        result.update(weekly=weekly, workdaySites=sites, historySize=len(employers.HISTORY))
        if with_workday:
            backup = previous.get("workdayReview", {})
            if now - backup.get("checked", 0) >= 3600 and allowed():
                try:
                    links = workday.review_links(reader(workday.RECENT), now, stamp, settings)
                    backup = dict(checked=now, links=links)
                except Exception:
                    backup = dict(backup, checked=now, error=True)
            present = {job["url"] for job in jobs.values()}
            links = [r for r in backup.get("links", [])
                     if 0 <= now - r["found"] < TTL and r["url"] not in present]
            result["workdayReview"] = dict(backup, links=links)
        save(path, result)
        details(jobs, existing, reader, settings, stats, manual=manual, deadline=deadline)
        result["jobs"] = [j for j in result["jobs"] if active(j, time.time())]
        if deadline is not None and time.monotonic() >= deadline:
            result["partial"] = True
    if not local:
        for j in result["jobs"]:
            for field in ("inbox", "questions", "recruiter", "contactKind"):
                j.pop(field, None)
    save(path, result)
    errors = sum("error" in v for v in stats.values())
    print(f"{len(stats)-errors}/{len(stats)} feeds read, {len(jobs)} active role matches, "
          f"{len({j['company'] for j in jobs.values()})} employers before dashboard filters.", flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", help="Also check the watchlist and remote feeds")
    result = collect(local=parser.parse_args().local)
    if result and all("error" in v for v in result["stats"].values()):
        raise SystemExit("All boards failed. Check network and Python certificates.")
