"""Personal discovery from Jobright's public GitHub lists. No site login or crawler."""
from datetime import datetime, timedelta, timezone
import re

LISTS = {"software": "2026-Software-Engineer-New-Grad", "data": "2026-Data-Analysis-New-Grad"}
HISTORY = "https://api.github.com/repos/jobright-ai/{}/commits?path=README.md&per_page=1"
RAW = "https://raw.githubusercontent.com/jobright-ai/{}/{}/README.md"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
COMPANY = re.compile(r"\*\*\[(.{1,160}?)\]\(.*?\)\*\*")
JOB = re.compile(r"\*\*\[(.{1,320}?)\]\(https://jobright\.ai/jobs/info/([a-f0-9]{24})"
                 r"(?:\?[^\s)]*)?\)\*\*")
HEADER = "| Company | Job Title | Location | Work Model | Date Posted |"


def parse(text, revision):
    """Interpret the yearless dates relative to the commit, never the download date."""
    if HEADER not in text:
        raise ValueError("Jobright table changed")
    jobs, invalid, company = [], 0, ""
    for line in text.split(HEADER, 1)[1].splitlines():
        if not line.startswith("|"):
            if line.strip():
                break
            continue
        if line.startswith("| --"):
            continue
        if len(line) > 2400 or not line.endswith("|"):
            company = ""
            invalid += 1
            continue
        # Company names sometimes contain literal pipes. Ignore company URLs entirely.
        label, sep, details = line[1:-1].partition(" | **[")
        if label.strip() != "↳":
            named = COMPANY.fullmatch(label.strip())
            company = named[1].strip() if named else ""
        if not company or not sep:
            invalid += 1
            continue
        try:
            title, location, model, date = ("**[" + details).rsplit(" | ", 3)
            job = JOB.fullmatch(title.strip())
            if not job or not job[1].strip() or len(location) > 320:
                raise ValueError()
            month, day = date.split()
            month = MONTHS.index(month) + 1
            year = revision.year - int(revision.month == 1 and month == 12)
            stamp = datetime(year, month, int(day), tzinfo=timezone.utc)
            if stamp > revision + timedelta(days=1):
                raise ValueError()
            jobs.append(dict(companyName=company, title=job[1], id=job[2], location=location.strip(),
                             jobUrl="https://jobright.ai/jobs/info/" + job[2],
                             publishedAt=int(stamp.timestamp()), day=stamp.date().isoformat(),
                             model=model.strip() if model.strip() in {"Remote", "On Site", "Hybrid"} else ""))
        except ValueError:
            invalid += 1
    if not jobs:
        raise ValueError("No readable Jobright rows")
    return dict(jobs=jobs, malformed=invalid)


def load(token, history, now, reader):
    # Pin each read to a fresh commit. A dormant list must not reappear next year.
    latest = history[0]
    revision = datetime.fromisoformat(latest["commit"]["committer"]["date"])
    sha = latest["sha"]
    if (not re.fullmatch(r"[a-f0-9]{40}", sha) or revision.tzinfo is None
            or not -300 <= now - revision.timestamp() < 48 * 3600):
        raise ValueError("Stale or invalid Jobright revision")
    return parse(reader(RAW.format(LISTS[token], sha)), revision)
