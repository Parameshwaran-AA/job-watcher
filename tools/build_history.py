"""Rebuild the small H-1B snapshot from the pinned file and employer directories."""
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jobwatch import discovery, employers as e

URL = ("https://raw.githubusercontent.com/goodtoapply/us-h1b-sponsors-2026/"
       "1bb45daebb09e2d21d7558f5f878a0bf19bd978b/us-h1b-sponsors-fy2024-2026-all-97k.csv")
SHA = "049dc722e804b3708801ca9f1271cdbe6748ce086b18a9015c51afd39acc5227"


def build(read):
    raw = read(URL)
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Review the source and schema before changing the snapshot")
    roster = {e.key(v) for _, token, name in discovery.boards(True) for v in (token, name)}
    roster.update(e.ALIASES.values())
    live = {e.key(b["slug"]) for kind in e.KINDS for b in json.loads(read(e.OPEN+kind+".json"))
            if b.get("status") == "live"}
    keep, seen, ambiguous = {}, set(), set()
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        name = row["employer_name"]
        k = e.key(name)
        if k in seen:
            ambiguous.add(k)
        seen.add(k)
        total, year = int(row["approvals_fy2024_2026"]), int(row["latest_fiscal_year"])
        if total < 1 or year not in (2024, 2025, 2026) or not e.eligible(k):
            continue
        technical = re.search("developer|computer|software|data |engineer|information|programmer", row["top_roles"], re.I)
        if k in roster or (technical and (k in live or total >= 150)):
            keep[k] = [name, total, year]
    return {k:keep[k] for k in sorted(keep.keys() - ambiguous)}


if __name__ == "__main__":
    def download(url):
        with urlopen(url, timeout=45) as stream:
            return stream.read(16000000)
    data = build(download)
    (e.DATA/"history.json").write_text(json.dumps(data, separators=(",", ":"))+"\n", encoding="utf-8")
    print(len(data), "historical name matches")
