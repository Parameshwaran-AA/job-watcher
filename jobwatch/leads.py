"""Optional local search of indexed links. Never loads the linked pages."""
from datetime import datetime, timezone
import json
import re
import time
from urllib.parse import parse_qs, urlsplit, urlencode
from urllib.request import Request, urlopen

from .discovery import TTL, active, clean, in_window, read_json, save, stamp

TOPICS = ("software engineer", "backend engineer", "machine learning engineer", "data engineer")
ROLES = re.compile(r"\b(?:software|back[ -]?end|full[ -]?stack|platform|ai|ml|machine learning|data|mlops)"
                   r"\s+(?:development\s+)?(?:engineers?|developers?|scientists?)\b", re.I)
HIRING = re.compile(r"\b(?:hiring|we(?:'re| are) recruiting|open (?:roles?|positions?)|"
                    r"job openings?|join (?:my|our) team|looking for (?:an? |experienced )?(?:software|backend|data|ml|ai))\b", re.I)
EXCLUDE = re.compile(r"\b(?:open to work|opentowork|looking for (?:a |an )?(?:new )?(?:role|job|opportunit)|"
                     r"job seeker|not hiring|hiring freeze|position filled|applications closed)\b", re.I)


def canonical(kind, url):
    u = urlsplit(url)
    host = u.hostname or ""
    path = u.path.rstrip("/")
    if u.scheme != "https" or u.username or u.password or u.port:
        return
    if kind == "Indeed":
        key = parse_qs(u.query).get("jk", [""])[0]
        if host in {"www.indeed.com", "indeed.com"} and path == "/viewjob" and re.fullmatch("[a-zA-Z0-9_-]+", key):
            return "https://www.indeed.com/viewjob?" + urlencode({"jk": key})
    elif host == "linkedin.com" or host.endswith(".linkedin.com"):
        if kind == "LinkedIn posts" and re.fullmatch(r"/(?:posts/[^/]+|feed/update/urn:li:(?:activity|share|ugcPost):\d+)", path):
            return "https://www.linkedin.com" + path
        if kind == "LinkedIn jobs" and re.fullmatch(r"/jobs/view/(?:[^/]*-)?\d+", path):
            return "https://www.linkedin.com/jobs/view/" + path.split("-")[-1].split("/")[-1]


def review_link(kind, result, now):
    """Keep safe direct links for manual review, including undated results."""
    try:
        url = canonical(kind, result.get("url", ""))
    except (ValueError, TypeError):
        return None
    if not url:
        return None
    posted = stamp(result.get("published_date"))
    if posted and not 0 <= now-posted < TTL:
        return None
    return dict(url=url, source=kind, title=clean(result.get("title"))[:125] or kind,
                posted=posted, found=now)


def parse(kind, result, now):
    try:
        url = canonical(kind, result.get("url", ""))
    except ValueError:
        return None, "invalid link"
    if not url:
        return None, "other links"
    posted = stamp(result.get("published_date"))
    if not posted:
        return None, "undated"
    if not 0 <= now-posted < TTL:
        return None, "outside 48h"
    title = clean(result.get("title"))
    text = (title + " " + clean(result.get("content"))[:900]).replace("’", "'")
    role = ROLES.search(text if kind == "LinkedIn posts" else title)
    if not role or (kind == "LinkedIn posts" and (not HIRING.search(text) or EXCLUDE.search(text))):
        return None, "unmatched"
    # No snippets or profile details stored. Keep only the role for social posts.
    label = role.group().title() if kind == "LinkedIn posts" else title[:125]
    return dict(url=url, source=kind, title=label, posted=posted, found=now), "qualified"


def search(key, domain, query, now):
    body = dict(query=query, include_domains=[domain], search_depth="basic",
                max_results=20, max_age_hours=-1, include_published_date=True,
                start_date=datetime.fromtimestamp(now-TTL, timezone.utc).date().isoformat(),
                include_raw_content=False, include_answer=False)
    req = Request("https://api.tavily.com/search", data=json.dumps(body).encode(),
                  headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urlopen(req, timeout=25) as response:
        return json.load(response)["results"]


def lookup(directory, key, request=search):
    path = directory / "leads.json"
    now = int(time.time())
    if not key or not in_window(now):
        return
    old = read_json(path, {})
    if now - old.get("generated", 0) < 10800:
        return
    i = old.get("round", 0)
    topic, second = TOPICS[i % 4], TOPICS[(i+2) % 4]
    plans = [
        ("LinkedIn posts", "linkedin.com", f'site:linkedin.com/posts "hiring" "{topic}" United States'),
        ("LinkedIn posts", "linkedin.com", f'site:linkedin.com/posts "hiring" "{second}" USA'),
        ("LinkedIn jobs", "linkedin.com", f'site:linkedin.com/jobs/view "{topic}" United States'),
        ("Indeed", "indeed.com", f'site:indeed.com/viewjob "{topic}" United States'),
    ]
    keep = {j["url"]: j for j in old.get("leads", []) if active(j, now)}
    stats = {}
    review = {j["url"]: j for j in old.get("review", [])
              if 0 <= now-j["found"] < TTL and (not j["posted"] or 0 <= now-j["posted"] < TTL)}
    for kind, domain, query in plans:
        if not in_window(time.time()):
            break
        counts = stats.setdefault(kind, dict(hits=0))
        try:
            hits = request(key, domain, query, now)
            counts["hits"] += len(hits)
            for hit in hits:
                candidate = review_link(kind, hit, now)
                if candidate:
                    candidate["found"] = review.get(candidate["url"], {}).get("found", now)
                    review[candidate["url"]] = candidate
                record, reason = parse(kind, hit, now)
                counts[reason] = counts.get(reason, 0) + 1
                if record:
                    keep.setdefault(record["url"], record)
        except Exception as e:
            counts["error"] = str(getattr(e, "code", type(e).__name__))
    save(path, dict(generated=now, round=i+1, stats=stats, leads=list(keep.values()), review=list(review.values())))
