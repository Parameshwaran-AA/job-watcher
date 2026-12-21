"""Install, verify and update the private GitHub collector from a Mac checkout."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from cloud_runner import gh, remote, download, restore
import mac
from jobwatch import budget
from jobwatch.discovery import save, read_json, in_window

ROOT = Path(__file__).resolve().parent
BINARIES = ("/opt/homebrew/bin/gh", "/usr/local/bin/gh", "/usr/bin/gh")
FILES = ["cloud_runner.py", "data/boards.json", "data/startups.json"] + [
    "jobwatch/"+n+".py" for n in ("__init__", "budget", "discovery", "geo", "leads", "match", "roles", "startups")]


def stage(dest):
    for name in FILES:
        target = dest/name
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT/name, target)
    workflow = dest/".github/workflows/collect.yml"
    workflow.parent.mkdir(parents=True)
    shutil.copyfile(ROOT/"cloud/collect.yml", workflow)
    (dest/"config.toml").write_text('[match]\nrole_families=["swe","ai","data"]\nmax_years_experience=8\n')
    boards = [line.split()[0] for line in (ROOT/"companies.txt").read_text().splitlines()
              if line.strip() and not line.lstrip().startswith("#")]
    boards = [k for k in boards if re.fullmatch(r"(ashby|greenhouse|lever|smartrecruiters):[\w.-]+", k)]
    (dest/"companies.txt").write_text("\n".join(boards)+"\n")


def usage(binary, owner):
    """Read-only preflight. Never treat inaccessible billing or storage as zero."""
    print("Current GitHub usage · https://github.com/settings/billing")
    now = datetime.now(timezone.utc)
    try:
        path = f"users/{owner}/settings/billing/usage/summary?year={now.year}&month={now.month}&product=actions"
        rows = json.loads(gh(binary, "api", path))["usageItems"]
        for row in rows:
            print(" ", row["sku"], row["grossQuantity"], row["unitType"], "· net $%.2f" % row["netAmount"])
        if not rows:
            print("  No Actions items returned for this month.")
    except Exception:
        print("  Account totals unavailable via CLI. Check Billing and licensing in GitHub.")
    for name in ("job-watcher", "job-watch-private"):
        base = "repos/" + owner + "/" + name + "/actions/"
        print(name)
        try:
            cache = json.loads(gh(binary, "api", base+"cache/usage"))
            print("  Cache · %d entries · %.2f MB" % (cache["active_caches_count"], cache["active_caches_size_in_bytes"]/1e6))
        except Exception:
            print("  Cache unavailable or repository not created yet.")
        try:
            result = json.loads(gh(binary, "api", base+"artifacts?per_page=100"))
            active = [a for a in result["artifacts"] if not a["expired"]]
            print("  Artifacts · %d active · %.2f MB" % (len(active), sum(a["size_in_bytes"] for a in active)/1e6),
                  "(first 100 only)" if result["total_count"] > 100 else "")
        except Exception:
            print("  Artifacts unavailable or repository not created yet.")
    try:
        account = budget.usage(mac.KEY.read_text().strip())["account"]
        print("Tavily ·", budget.count(account["plan_usage"]), "of", budget.count(account["plan_limit"]),
              "plan credits used ·", budget.count(account["paygo_usage"]), "paid credits used")
    except Exception:
        print("Tavily usage unavailable. Check the Mac key or https://app.tavily.com/")
    print("Usage can lag. This report cannot confirm paid usage is blocked.")


def publish(binary, repo, record):
    """Publish only the allowlist. Resume a partial install only by saved repo ID and known commit."""
    url = "https://github.com/" + repo + ".git"
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        stage(folder)

        def git(*args):
            command = ["git", "-c", "credential.helper=", "-c", "credential.helper=!"+binary+" auth git-credential",
                       "-c", "user.name=Job Watch", "-c", "user.email=job-watch@users.noreply.github.com",
                       "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null", *args]
            return subprocess.run(command, cwd=folder, check=True, timeout=120,
                                  stdout=subprocess.PIPE, env=dict(os.environ, GIT_TERMINAL_PROMPT="0")).stdout.decode().strip()

        git("init", "-b", "main")
        git("add", "-f", "--", *FILES, "config.toml", "companies.txt", ".github/workflows/collect.yml")
        tree = git("write-tree")
        if record.exists():
            cfg = read_json(record, {})
            if cfg["repo"] != repo:
                raise ValueError("Unexpected repository")
            remote(binary, repo, cfg["identity"])
        else:
            # GitHub rejects name collisions. Never adopt a repository by name.
            meta = json.loads(gh(binary, "api", "--method", "POST", "user/repos",
                                 "-f", "name=job-watch-private", "-F", "private=true",
                                 "-F", "has_issues=false", "-F", "has_wiki=false"))
            if (meta["private"] is not True or meta["visibility"] != "private" or
                    meta["full_name"] != repo or meta["fork"]):
                sys.exit("Unexpected repository. Nothing uploaded.")
            cfg = dict(repo=repo, identity=meta["id"])
            save(record, cfg)
        current = git("ls-remote", url, "refs/heads/main").split()
        head = current[0] if current else None
        if head not in (cfg.get("commit"), cfg.get("pending")) or (not head and cfg.get("commit")):
            sys.exit("The private main branch changed independently. No update made.")
        if head:
            git("fetch", "--quiet", url, "refs/heads/main")
            if git("rev-parse", "FETCH_HEAD") != head:
                sys.exit("Branch changed. Retry setup.")
        if not head or tree != git("rev-parse", head+"^{tree}"):
            parent = ["-p", head] if head else []
            target = git("commit-tree", tree, *parent, "-m", "Install private public-source collector")
            save(record, dict(cfg, pending=target))
            git("push", url, target+":refs/heads/main")
            head = target
        info = json.loads(gh(binary, "api", "repos/"+repo))
        if info["id"] != cfg["identity"] or info["private"] is not True:
            raise ValueError("Repository changed")
        if info["default_branch"] != "main":
            gh(binary, "api", "--method", "PATCH", "repos/"+repo, "-f", "default_branch=main")
        remote(binary, repo, cfg["identity"])
        if json.loads(gh(binary, "api", "repos/"+repo+"/git/ref/heads/main"))["object"]["sha"] != head:
            raise ValueError("Unexpected private HEAD")
        cfg = dict(repo=repo, identity=cfg["identity"], gh=binary, commit=head)
        save(record, cfg)
        return cfg


def setup(command="install"):
    binary = shutil.which("gh")
    if binary not in BINARIES:
        sys.exit("Install GitHub CLI from https://cli.github.com/ and run gh auth login first.")
    owner = gh(binary, "api", "user", "--jq", ".login").decode().strip()
    if owner.lower() != "parameshwaran-aa":
        sys.exit("Switch gh to the owner of job-watcher before setup.")
    usage(binary, owner)
    if command == "usage":
        return
    if command != "install":
        sys.exit("Usage: python3 cloud_setup.py [usage]")
    if not (ROOT/"cloud/collect.yml").is_file():
        sys.exit("Run from your Git checkout.")
    if not mac.KEY.is_file() or not mac.KEY.read_bytes().strip():
        sys.exit("Configure your Tavily key with python3 mac.py key first.")
    repo = owner+"/job-watch-private"
    print("This installs or updates", repo, "and sets your Mac Tavily key as a private Actions secret.")
    print("Check https://github.com/settings/billing/budgets and https://app.tavily.com/")
    print("Cloud searches will run even if your Mac's automatic Tavily switch was paused.")
    if input("Type FREE only if GitHub paid Actions usage is blocked and Tavily pay-as-you-go is off: ") != "FREE":
        return
    mac.DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    first = not mac.cloud_enabled()
    cfg = publish(binary, repo, mac.DATA/"private-repo.json")
    key = mac.KEY.read_bytes().strip()
    gh(binary, "secret", "set", "TAVILY_API_KEY", "--repo", repo, data=key)
    # Only the exact verified version can start. An interrupted first install stays dormant.
    mac.stop()
    try:
        gh(binary, "variable", "set", "JOBWATCH_COMMIT", "--repo", repo, "--body", cfg["commit"])
        save(mac.DATA/"cloud.json", cfg)
    finally:
        mac.install()
    print("Cloud configured. Verify the first run at https://github.com/"+repo+"/actions")
    if first and in_window(time.time()):
        try:
            gh(binary, "workflow", "run", "collect.yml", "--ref", "main", "--repo", repo)
            print("Requested an initial scan. Allow several minutes for GitHub and the next Mac sync.")
        except Exception:
            print("Could not request the initial scan. Check Actions and the next scheduled slot.")
    else:
        print("Next automatic run during the next weekday slot. Manual Mac sweeps remain available.")


def sync():
    cfg = read_json(mac.DATA/"cloud.json", {})
    binary = cfg["gh"]
    if binary not in BINARIES or not re.fullmatch(r"[a-f0-9]{40}", cfg["commit"]):
        raise ValueError("Invalid local cloud settings")
    path = mac.DATA/"sync.json"
    prior = read_json(path, {})
    status = {}
    data = download(binary, cfg["repo"], cfg["identity"], commit=cfg["commit"],
                    previous=prior.get("artifact"), status=status)
    with mac.LOCK:
        if any(s["busy"] for s in mac.STATES.values()):
            return
        if data is None:
            status = {**prior, **status}
        else:
            changed = restore(mac.DATA, data)
            board = data.get("discovery.json", {})
            status.update(snapshot=board.get("generated", 0), budget=data.get(budget.NAME, {}),
                          search=board.get("cloudSearch", ""))
            for name in changed:
                scope = "jobs" if name == "discovery.json" else "leads"
                mac.STATES[scope].update(label="Cloud sync", message="Updated.", finished=int(time.time()))
        status.update(checked=int(time.time()), error=False)
        save(path, status)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.platform != "darwin":
        sys.exit("Run on your Mac.")
    try:
        setup(sys.argv[1] if len(sys.argv) == 2 else "install" if len(sys.argv) == 1 else "invalid")
    except Exception as exc:
        sys.exit("Setup stopped ("+type(exc).__name__+"). Check gh auth status, workflow scope, "
                 "and the private repository. Re-run from the same Mac to resume. Never share keys.")
