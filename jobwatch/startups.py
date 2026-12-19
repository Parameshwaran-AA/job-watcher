"""Startup board registry and public job ads from the official Hacker News API."""
from pathlib import Path
import json
import re
from urllib.parse import urlsplit

REGISTRY = Path(__file__).resolve().parents[1] / "data/startups.json"
HN_API = "https://hacker-news.firebaseio.com/v0/"
HN_JOBS = HN_API + "jobstories.json"
ROLE = re.compile(r"\b(?:forward[ -]deployed|founding|product|developer tools|inference|"
                  r"agent infrastructure|applied|growth|database|infra|member of technical staff)"
                  r"\s+(?:software |product )?engineers?\b|\b(?:FDE|product engineering|"
                  r"engineering, infra|member of technical staff)\b", re.I)
YC = re.compile(r"^(.+?)\s*\(YC\s+([A-Z]\d{2})\)\s*", re.I)


def registry():
    result = json.loads(REGISTRY.read_text(encoding="utf-8"))
    for code, (name, slug) in result.items():
        if (not re.fullmatch(r"(?:ashby|greenhouse|lever):[\w.-]+", code)
                or not name or not re.fullmatch(r"[a-z0-9-]*", slug)):
            raise ValueError("Invalid startup board")
    return result


def story_jobs(ids, reader, now, ttl, allowed):
    """Only request official item IDs. Never follow a link from a story."""
    if not isinstance(ids, list):
        raise ValueError("Invalid job index")
    rows, failures = [], 0
    checked = 0
    for item_id in ids[:25]:
        if type(item_id) is not int or item_id <= 0:
            continue
        if not allowed():
            raise TimeoutError("Window closed")
        checked += 1
        try:
            item = reader(HN_API + f"item/{item_id}.json")
            if not isinstance(item, dict) or item.get("id") != item_id:
                raise ValueError("Bad story")
            if item.get("type") != "job" or item.get("deleted") or item.get("dead"):
                continue
            posted = int(item["time"])
            # Job stories are returned newest first. Stop once past the 48h window.
            if now-posted >= ttl:
                break
            title = str(item.get("title") or "").strip()
            if not title or posted > now:
                continue
            link = item.get("url") or ""
            page = f"https://news.ycombinator.com/item?id={item_id}"
            u = urlsplit(link)
            if u.scheme != "https" or not u.hostname or u.username is not None or "\\" in link:
                link = page
            match = YC.match(title)
            if match:
                company, batch = match.groups()
                title = title[match.end():]
            else:
                company, batch = re.split(r" (?:is hiring|is looking for|hiring|hires) ", title,
                                          maxsplit=1, flags=re.I)[0], ""
                if company == title:
                    company = "HN job #" + str(item_id)
            title = re.sub(r"^(?:is )?hiring (?:for )?(?:an? )?", "", title, flags=re.I)
            location = re.search(r"\s+in\s+([^|]{2,65})$|\((Remote|NYC|SF|London)\)$", title, re.I)
            rows.append(dict(id=item_id, title=title, companyName=company, publishedAt=posted,
                             location=(location[1] or location[2]) if location else "",
                             jobUrl=link, story=page, batch=batch))
        except Exception:
            failures += 1
            if failures >= 3:
                break
    if failures and not rows:
        raise ValueError("Job details unavailable")
    return dict(jobs=rows, failures=failures, checked=checked)


# The role must explicitly invite applications or recruiting questions. Never
# infer an address from a name or reuse accessibility, legal or fraud contacts.
INBOX = re.compile(r"\b(?:recruiting|careers|talent|jobs|hiring)@[a-z0-9-]+(?:\.[a-z0-9-]+)+\b", re.I)
INVITE = re.compile(r"(?:apply (?:by|via|at)|send (?:your |a )?(?:cv|resum[eé]|application)|"
                    r"reach out (?:to (?:our )?(?:us|recruiting team) )?(?:at|to)|"
                    r"questions about (?:the|this) (?:job|role|position))", re.I)
EXCLUDE = re.compile(r"accommodat|accessibilit|disabilit|phishing|fraud|privacy|security concern|"
                     r"do not (?:email|contact|send)|please don.t|no unsolicited|scam|agency inquiries", re.I)


def recruiting_inbox(text):
    for match in INBOX.finditer(text):
        before = text[max(0, match.start()-130):match.start()]
        context = text[max(0, match.start()-230):match.end()+170]
        if INVITE.search(before) and not EXCLUDE.search(context):
            return match[0]
    return ""
