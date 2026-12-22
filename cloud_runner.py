"""Private repository snapshot transport. Only the three named JSON objects travel."""
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile

from jobwatch import budget, discovery, leads

LIMIT = 4_000_000
FILES = ("discovery.json", "leads.json", budget.NAME)
NAME = "jobwatch-snapshot"
PRIVATE_FIELDS = ("inbox", "recruiter", "contactKind", "questions")


def gh(binary, *args, data=None):
    if callable(binary):  # Mac client supplies isolated credentials for this call.
        return binary(*args, data=data)
    if binary != "gh" or not os.environ.get("GH_TOKEN"):
        raise ValueError("Missing runner credential")
    env = dict(os.environ, GH_HOST="github.com", GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    for key in ("GH_REPO", "GH_DEBUG", "DEBUG"):
        env.pop(key, None)
    return subprocess.run([binary, *args], input=data, stdout=subprocess.PIPE, env=env,
                          stderr=subprocess.PIPE, check=True, timeout=60).stdout


def remote(binary, repo, identity):
    if not re.fullmatch(r"[A-Za-z0-9-]+/job-watch-private", repo):
        raise ValueError("Unexpected repository")
    info = json.loads(gh(binary, "api", "repos/" + repo))
    if (info["private"] is not True or info["visibility"] != "private"
            or info["full_name"] != repo or info["fork"] or info["default_branch"] != "main"
            or info["id"] != identity):
        raise ValueError("Repository must remain private and unchanged")
    return info


def download(binary, repo, identity, runner=False, *, commit=None, previous=None, status=None):
    remote(binary, repo, identity)
    base = "repos/" + repo + "/actions/artifacts"
    result = json.loads(gh(binary, "api", base + "?per_page=100"))
    items = [a for a in result["artifacts"] if not a["expired"]]
    size = sum(a["size_in_bytes"] for a in items)
    if runner and (result["total_count"] > 100 or len(items) >= 10 or size > 44_000_000):
        raise ValueError("Storage guard")
    if status is not None:
        status.update(artifacts=len(items), bytes=size)
    choices = [a for a in items if a["name"] == NAME and a["workflow_run"]["head_branch"] == "main"
               and a["workflow_run"]["head_repository_id"] == identity
               and (not commit or a["workflow_run"]["head_sha"] == commit)]
    if not choices:
        return {}
    item = max(choices, key=lambda a: a["id"])
    if status is not None:
        status["artifact"] = item["id"]
    if item["id"] == previous:
        return None  # No need to download the same archive every 15 minutes.
    if item["size_in_bytes"] > LIMIT + 10000:
        raise ValueError("Oversized archive")
    blob = gh(binary, "api", base+"/"+str(int(item["id"]))+"/zip")
    if len(blob) > LIMIT + 10000 or (item.get("digest") and
            item["digest"] != "sha256:" + hashlib.sha256(blob).hexdigest()):
        raise ValueError("Archive did not match GitHub metadata")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if z.namelist() != ["snapshot.json"] or z.infolist()[0].file_size > LIMIT:
            raise ValueError("Unexpected archive")
        return json.loads(z.read("snapshot.json"))


def fresh(row, now):
    return (0 <= now - row["found"] < discovery.TTL and
            (not row.get("posted") or discovery.active(row, now)))


def merge_local(name, data, prior, now):
    # Keep locally acquired question previews and contacts on the Mac only.
    if name == FILES[0]:
        existing = {j["id"]: j for j in prior.get("jobs", []) if j.get("id") and fresh(j, now)}
        for row in data["jobs"]:
            old = existing.get(row.get("id"))
            if old and old.get("url") == row.get("url"):
                row.update({k: old[k] for k in PRIVATE_FIELDS if k in old})
        return
    # A targeted manual search may have found links the cloud never saw.
    groups = ("leads", "review")
    rows = {leads.identity(row["url"]): row for group in groups for row in data[group]}
    for group in groups:
        for old in prior.get(group, []):
            if not fresh(old, now):
                continue
            ident = leads.identity(old["url"])
            if ident not in rows:
                data[group].append(old)
                rows[ident] = old
            else:
                row = rows[ident]
                row.update({k: old[k] for k in PRIVATE_FIELDS if k in old})
                row["found"] = min(row["found"], old["found"])
    for key, dates in prior.get("history", {}).items():
        if now - dates[1] < discovery.TTL:
            incoming = data.setdefault("history", {}).setdefault(key, dates)
            incoming[:] = [min(dates[0], incoming[0]), max(dates[1], incoming[1])]


def restore(folder, bundle, runner=False):
    if not bundle:
        return []
    if not isinstance(bundle, dict) or set(bundle)-set(FILES):
        raise ValueError("Unexpected objects")
    updated = []
    now = time.time()
    for name, data in bundle.items():
        path = folder/name
        if name == budget.NAME:
            if runner:
                discovery.save(path, data)
                budget.read(path)
            continue
        if not 0 <= now - data["generated"] < discovery.TTL:
            continue
        keys = ("jobs",) if name == FILES[0] else ("leads", "review")
        for k in keys:
            data[k] = [row for row in data[k] if fresh(row, now)]
        if name == FILES[0] and "workdayReview" in data:
            backup = data["workdayReview"]
            backup["links"] = [r for r in backup.get("links", []) if fresh(r, now)]
        prior = discovery.read_json(path, {})
        if data["generated"] > prior.get("generated", 0):
            if prior and not runner:
                merge_local(name, data, prior, now)
            discovery.save(path, data)
            updated.append(name)
    return updated


def snapshot(folder):
    bundle = {k: discovery.read_json(folder/k, {}) for k in FILES if (folder/k).exists()}
    if not bundle.get(FILES[0]):
        raise ValueError("No board scan")
    for section in ("jobs", "leads", "review"):
        for data in bundle.values():
            for row in data.get(section, []):
                for field in PRIVATE_FIELDS:
                    row.pop(field, None)
    raw = json.dumps(bundle, separators=(",", ":")).encode()
    if len(raw) > LIMIT:
        raise ValueError("Snapshot too large")
    return raw


def slot(stamp):
    pt = datetime.fromtimestamp(stamp, discovery.PT)
    return pt.date(), (pt.hour - 8) // 3


def main(mode):
    folder = Path("state")
    folder.mkdir(exist_ok=True)
    if mode == "restore":
        Path("ready").unlink(missing_ok=True)
        now = int(time.time())
        if not discovery.in_window(now):
            print("Outside weekday collection hours.")
            return
        prior = download("gh", os.environ["GITHUB_REPOSITORY"], int(os.environ["GITHUB_REPOSITORY_ID"]),
                         True, commit=os.environ["GITHUB_SHA"])
        last = prior.get(FILES[0], {}).get("generated", 0)
        if slot(last) >= slot(now) or now - last < 5400:
            print("Already collected in this slot or within 90 minutes.")
            return
        restore(folder, prior, True)
        Path("ready").write_text("yes")
        return
    if mode != "collect" or not Path("ready").exists() or not discovery.in_window(time.time()):
        raise ValueError()
    # Leave headroom for startup, restore, the last response and snapshot upload.
    deadline = time.monotonic() + 350
    key = os.environ.pop("TAVILY_API_KEY", "")
    outcome = "No key"
    if key:
        try:
            result = leads.lookup(folder, key, interval=5400)
            outcome = "Checked" if result else "Skipped"
            if result and any("error" in s for s in result["stats"].values()):
                outcome = "Search error"
        except budget.Paused:
            outcome = "Paused by usage check"
        except Exception:
            outcome = "Search error"
    print("Tavily ·", outcome)
    scan = discovery.collect(local=True, directory=folder, deadline=deadline)
    if not scan or not any("error" not in status for status in scan["stats"].values()):
        raise RuntimeError("No employer boards reached")
    scan["cloudSearch"] = outcome
    discovery.save(folder/FILES[0], scan)
    Path("snapshot.json").write_bytes(snapshot(folder))


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as exc:
        sys.exit("Private scan stopped. Check settings and quota. " + type(exc).__name__)
