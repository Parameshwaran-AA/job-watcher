"""Local searches of the public index. Never loads the linked pages."""
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4
import json
import re
import time
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import Request, urlopen

from . import budget
from .discovery import TTL, active, clean, enrich, in_window, read_json, save, stamp

TOPICS = ("software engineer", "machine learning engineer", "data engineer", "inference engineer",
          "forward deployed engineer", "ai infrastructure engineer", "member of technical staff", "applied ai engineer")
MANUAL_TOPICS = TOPICS + ("backend engineer", "java spring boot developer", "python developer", "full stack engineer",
                          "ai engineer", "platform engineer", "data scientist")
POSTS, JOBS, INDEED = SOURCES = ("LinkedIn posts", "LinkedIn jobs", "Indeed")
INTERVAL = 3 * 3600
ROLES = re.compile(r"\b(?:members? of technical staff|(?:forward[ -]deployed|inference|ai infrastructure|"
                   r"founding|distributed systems|llm|applied ai|software|back[ -]?end|front[ -]?end|full[ -]?stack|platform|ai|ml|machine learning|"
                   r"data|mlops|java(?: spring boot)?|python|cloud|devops)\s+(?:software |development )?"
                   r"(?:engineers?|developers?|scientists?)|swe|sde|fde)\b", re.I)
HIRING = re.compile(r"\b(?:hiring|recruiting|join us|open (?:roles?|positions?|headcount)|we have an? opening|job openings?|join (?:my|our|the) team|"
                    r"(?:looking for|seeking) (?:an? |experienced |senior )?(?:software|backend|data|ml|ai|java|python|inference|forward deployed|platform|member of technical staff))\b", re.I)
EXCLUDE = re.compile(r"\b(?:open to work|opentowork|looking for (?:a |an )?(?:new )?(?:role|job|opportunities|opportunity)|"
                     r"job seeker|not hiring|hiring freeze|position filled|applications closed)\b", re.I)


def resolve(url):
    """Classify the URL itself, even if a post search returned a job or vice versa."""
    if not isinstance(url, str) or len(url) > 4096 or re.search(r"[\x00-\x20\\]", url):
        return None, "invalid link"
    try:
        u = urlsplit(url)
        host = u.hostname or ""
        if u.scheme != "https" or u.username is not None or u.port is not None:
            return None, "invalid link"
    except ValueError:
        return None, "invalid link"
    path = unquote(u.path).rstrip("/")
    args = parse_qs(u.query)
    if re.fullmatch(r"(?:[a-z0-9-]+\.)*linkedin\.com", host):
        base = "https://www.linkedin.com"
        if re.fullmatch(r"/posts/[\w.~-]+", path) and path.split("/")[-1] not in {".", ".."}:
            return POSTS, base + quote(path)
        if re.fullmatch(r"/feed/update/urn:li:(?:activity|share|ugcPost):[0-9]+", path):
            return POSTS, base + path
        match = re.fullmatch(r"/jobs/view/(?:[^/]*-)?([0-9]+)", path)
        if match:
            return JOBS, base + "/jobs/view/" + match[1]
        if path == "/jobs" or path.startswith("/jobs/"):
            job = args.get("currentJobId", [""])[0]
            if re.fullmatch(r"[0-9]+", job):
                return JOBS, base + "/jobs/view/" + job
            return None, "search or list pages"
        if path.startswith(("/in/", "/company/", "/pub/")):
            return None, "profiles or companies"
        if path.startswith("/search/"):
            return None, "search or list pages"
    elif re.fullmatch(r"(?:[a-z0-9-]+\.)*indeed\.com", host):
        if path in {"/viewjob", "/m/viewjob", "/rc/clk", "/pagead/clk", "/clk", "/jobs", "/m/jobs"} or path.endswith("-jobs.html"):
            for param in ("jk", "vjk"):
                key = args.get(param, [""])[0]
                if re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", key):
                    return INDEED, "https://www.indeed.com/viewjob?jk=" + key
            return None, "search or list pages"
    return None, "other links"


def canonical(kind, url):
    source, target = resolve(url)
    if source and source == kind:
        return target


def identity(url):
    # A shared post and its feed permalink can point to the same update.
    match = re.search(r"(?:/urn:li:|[-_])(activity|ugcPost|share)[:-]([0-9]+)(?:-|$)", url)
    if "/jobs/" not in url and match:
        return ":".join(match.groups())
    return url


def posting_time(raw):
    """Missing time or offset is too imprecise for an hourly filter."""
    value = str(raw or "").strip()
    if re.fullmatch(r"(?:\d{10}|\d{13})", value):
        return stamp(value)
    if not re.search(r"\d{1,2}:\d{2}", value):
        return 0
    try:
        try:
            date = datetime.fromisoformat(value)
        except ValueError:
            date = parsedate_to_datetime(value)
        return int(date.timestamp()) if date.tzinfo is not None else 0
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


def activity_time(url):
    """Estimate a post's activity time offline, never a linked job's opening time."""
    # Public format notes: https://maynier.eu/blog/2025/08/02/timestamps-and-linkedin/
    match = re.fullmatch(r"(?:activity|share|ugcPost):(\d{19})", identity(url))
    if not match:
        return 0
    value = int(match[1])
    if value.bit_length() != 63:
        return 0
    return (value >> 22) // 1000


def review_link(kind, result, now):
    """Keep only direct links and derived signals, even when the date is missing."""
    url = canonical(kind, result.get("url", ""))
    if not url:
        return None
    posted = posting_time(result.get("published_date"))
    source = "estimate" if posted else "unknown"
    if kind == POSTS:
        activity = activity_time(url)
        if activity and (not posted or activity <= posted):
            posted, source = activity, "activity"
    if posted and not 0 <= now-posted < TTL:
        return None
    title = clean(str(result.get("title") or ""))[:250]
    text = (title + " " + clean(str(result.get("content") or ""))[:1600]).replace("’", "'")
    role = ROLES.search(text if kind == POSTS or not title else title)
    if role and re.fullmatch("members? of technical staff", role[0], re.I) and not re.search(
            r"\b(?:software|developer|ai|data|ml|inference|engineer|llms?|python|platform|infrastructure)\b", text, re.I):
        role = None
    matched = bool(role and (kind != POSTS or (HIRING.search(text) and not EXCLUDE.search(text))))
    label = title[:125] or (role.group().title() if role else kind)
    if kind == POSTS:
        label = role.group().title() if role else "LinkedIn post"
    row = dict(url=url, source=kind, title=label, posted=posted, found=now, matched=matched,
               timeSource=source)
    if kind == JOBS:
        company = re.search(r" (?:at|@) ([^|—]{2,85})(?: — | \||$)", title, re.I)
        if company:
            row["company"] = company[1].strip()
    if kind == POSTS:
        # Only a direct job link stated in the same excerpt. Never infer an opening from a name.
        embedded = {canonical(JOBS, u.rstrip(".,)")) for u in re.findall(r"https://[^\s<>]+", text)}
        embedded.discard(None)
        if len(embedded) == 1:
            row["relatedJob"] = embedded.pop()
    enrich(row, text, {"max_years_experience": 8})
    return row


def parse(kind, result, now):
    row = review_link(kind, result, now)
    if not row:
        return None, "outside 48h" if canonical(kind, result.get("url", "")) else "other links"
    if not row["posted"]:
        return None, "undated"
    if not row["matched"]:
        return None, "unmatched"
    return row, "qualified"


# Path filters keep profile, category and directory pages out of the result budget.
PATHS = {
    POSTS: ["linkedin.com/posts", "linkedin.com/feed/update"],
    JOBS: ["linkedin.com/jobs/view"],
    INDEED: ["indeed.com/viewjob", "indeed.com/m/viewjob"],
}


def search(key, paths, query, now):
    body = dict(query=query, include_domains=paths, search_depth="basic", auto_parameters=False,
                max_results=20, max_age_hours=-1, include_published_date=True,
                start_date=datetime.fromtimestamp(now-TTL, timezone.utc).date().isoformat(),
                country="united states", include_raw_content=False, include_answer=False)
    req = Request("https://api.tavily.com/search", data=json.dumps(body).encode(),
                  headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urlopen(req, timeout=25) as response:
        return json.load(response)["results"]


def plans_for(i, source="", topic=""):
    """One basic request per selected source manually, four per scheduled batch."""
    if topic:
        plans = [(POSTS, PATHS[POSTS], f"{topic} hiring United States"),
                 (JOBS, PATHS[JOBS], f"{topic} jobs United States"),
                 (INDEED, PATHS[INDEED], f"{topic} jobs United States")]
        return [plan for plan in plans if not source or source == plan[0]]
    # Four credits per full round. Double up on each alternate title across two rounds.
    other = TOPICS[(i // 2) % len(TOPICS)]
    source = JOBS if i % 2 else POSTS
    phrase = "jobs" if source == JOBS else "hiring"
    signal = "join our team" if i % 2 else "hiring"
    return [
        (POSTS, PATHS[POSTS], f"backend engineer {signal} United States"),
        (JOBS, PATHS[JOBS], "backend engineer jobs United States"),
        (source, PATHS[source], f"{other} {phrase} United States"),
        (INDEED, PATHS[INDEED], f"{other if i % 2 else 'backend engineer'} jobs United States"),
    ]


def lookup(directory, key, request=None, *, manual=False, source="", topic="", interval=INTERVAL):
    path = directory / "leads.json"
    now = int(time.time())
    if not key or not in_window(now, manual=manual):
        return
    if manual and (source not in ("", *SOURCES) or topic not in MANUAL_TOPICS):
        raise ValueError("Choose a source and role from the dashboard.")
    old = read_json(path, {})
    scheduled = old.get("scheduled", old.get("generated", 0))
    if not manual and now - scheduled < interval:
        return
    i = old.get("round", 0)
    plans = plans_for(i, source, topic) if manual else plans_for(i)
    # A caller-supplied transport is for offline fixtures. The live client is always metered.
    period = budget.month(now)
    if request is None or request is search:
        period = budget.reserve(directory, key, len(plans))
        request = search
    # Track first sight of repeated undated hits without keeping expired link text.
    history = {k: v for k, v in old.get("history", {}).items() if now-v[1] < TTL}
    rows = {}
    for row in old.get("review", []):
        row.setdefault("matched", False)
    for row in old.get("review", []) + old.get("leads", []):
        if row.get("posted") and not active(row, now):
            continue
        if "timeSource" not in row:
            # Old caches discarded original precision. Don't promise an exact clock.
            row.update(posted=0, timeSource="unknown")
        ident = identity(row["url"])
        digest = sha256(ident.encode()).hexdigest()
        history.setdefault(digest, [row["found"], row["found"]])
        if 0 <= now-row["found"] < TTL and (not row["posted"] or active(row, now)):
            rows[ident] = row
    before = set(rows)
    sweep_id = uuid4().hex
    seen, stats = set(), {}
    for kind, paths, query in plans:
        if budget.month(time.time()) != period or not in_window(time.time(), manual=manual):
            break
        counts = stats.setdefault(kind, dict(hits=0))
        try:
            hits = request(key, paths, query, now)
            if not isinstance(hits, list):
                raise ValueError("Unexpected results")
        except Exception as e:
            counts["error"] = str(getattr(e, "code", type(e).__name__))
            if getattr(e, "code", None) in (401, 402, 403, 429, 432, 433, 434):
                break
            continue
        counts["hits"] += len(hits)
        for hit in hits:
            actual, url = resolve(hit.get("url") if isinstance(hit, dict) else None)
            if not actual:
                counts[url] = counts.get(url, 0) + 1
                continue
            ident = identity(url)
            digest = sha256(ident.encode()).hexdigest()
            first = history.setdefault(digest, [now, now])[0]
            history[digest][1] = now
            row = review_link(actual, hit, now)
            if not row or now-first >= TTL:
                counts["expired or future"] = counts.get("expired or future", 0) + 1
                continue
            row.update(found=first, sweep=sweep_id, new=ident not in before)
            previous = rows.get(ident)
            if previous:
                if previous["posted"] and (not row["posted"] or previous["posted"] < row["posted"]):
                    row.update(posted=previous["posted"], timeSource=previous["timeSource"])
                for field in ("company", "inbox", "relatedJob", "recruiter", "contactKind"):
                    if previous.get(field) and not row.get(field):
                        row[field] = previous[field]
                if previous.get("matched") and not row["matched"]:
                    row["title"], row["matched"] = previous["title"], True
                row["skills"] = sorted(set(row["skills"] + previous.get("skills", [])))
                row["visaWarning"] |= previous.get("visaWarning", False)
                if row["visaWarning"]:
                    row["sponsorship"] = "warning"
                if row["expMin"] is None and previous.get("expMin") is not None:
                    for field in ("expMin", "expMax", "over"):
                        row[field] = previous.get(field)
            rows[ident] = row
            if ident in seen:
                reason = "duplicates"
            else:
                reason = "direct" if actual == kind else "filed under " + actual
                if row["timeSource"] == "activity":
                    counts["link estimates"] = counts.get("link estimates", 0) + 1
                if row["matched"] and row["posted"]:
                    counts["dated matches"] = counts.get("dated matches", 0) + 1
                if not row["matched"]:
                    counts["review"] = counts.get("review", 0) + 1
                if not row["posted"]:
                    counts["undated"] = counts.get("undated", 0) + 1
            counts[reason] = counts.get(reason, 0) + 1
            seen.add(ident)
    qualified, review = [], []
    for row in rows.values():
        if row.get("matched", True) and row["posted"]:
            qualified.append(row)
        else:
            review.append(row)
    result = dict(generated=now, sweep=sweep_id, scheduled=scheduled if manual else now, round=i if manual else i+1,
                  topic=topic if manual else "", source=source if manual else "", stats=stats,
                  leads=qualified, review=review, history=history, new=len(seen-before), direct=len(seen))
    save(path, result)
    return result
