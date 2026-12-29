"""Install the private collector from macOS with dedicated fine-grained tokens."""
from datetime import datetime
import getpass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
import warnings

from cloud_runner import gh, remote, download, restore
import mac
from jobwatch import budget
from jobwatch.discovery import save, read_json, in_window

ROOT = Path(__file__).resolve().parent
BINARIES = ("/opt/homebrew/bin/gh", "/usr/local/bin/gh", "/usr/bin/gh")
OWNER = "Parameshwaran-AA"
REPO = OWNER + "/job-watch-private"
BASE = "repos/" + REPO
SERVICE = "local.jobwatcher.github.sync"
TOKEN_URL = "https://github.com/settings/personal-access-tokens/new?target_name=" + OWNER
FILES = ["cloud_runner.py", "data/boards.json", "data/startups.json", "data/expanded.json",
         "data/workday.json", "data/history.json", "data/openroles-LICENSE.txt", "data/SOURCES.md",
         "data/open-jobs-data-LICENSE.txt"] + [
    "jobwatch/"+n+".py" for n in ("__init__", "budget", "discovery", "employers", "workday", "geo", "jobright", "leads", "match", "roles", "startups")]


def check_token(value):
    if not re.fullmatch(r"github_pat_[A-Za-z0-9_]{20,240}", value):
        raise ValueError("Expected a GitHub fine-grained token")
    return value


def prompt(kind):
    print("Resource owner", OWNER, "· Only select repositories → job-watch-private.")
    print("Leave organization and account permissions empty. Keep automatic Metadata read.")
    if kind == "setup":
        url = TOKEN_URL + ("&name=Job+Watch+setup&expires_in=1&contents=write&workflows=write"
                           "&actions=write&actions_variables=write&secrets=write")
        print("Setup only · 1 day · Actions, Contents, Workflows, Secrets and Variables read/write.")
    else:
        url = TOKEN_URL + "&name=Job+Watch+sync&expires_in=90&actions=read"
        print("Sync · 90 days · Actions read-only. Generate a separate token.")
    print("Check the permissions before generating. If the browser did not open, use", url, flush=True)
    subprocess.run(["/usr/bin/open", url], capture_output=True)
    if not sys.stdin.isatty():
        sys.exit("Run interactively in Terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        token = getpass.getpass("Paste the " + kind + " token here (hidden), then press Return: ").strip()
    try:
        return check_token(token)
    except ValueError:
        sys.exit("Expected a fine-grained token starting with github_pat_. No classic tokens or codes.")


def keychain(value=None):
    # Batch mode keeps the token out of the process argument list and shell history.
    tool = "/usr/bin/security"
    if value is not None:
        command = f"add-generic-password -U -s {SERVICE} -a {REPO} -w {check_token(value)}\n"
        subprocess.run([tool, "-i"], input=command.encode(), capture_output=True, timeout=60, check=True)
    stored = subprocess.run([tool, "find-generic-password", "-s", SERVICE, "-a", REPO, "-w"],
                            capture_output=True, timeout=60, check=True).stdout.decode().strip()
    if value is not None and stored != value:
        raise ValueError("Keychain write failed")
    return check_token(stored)


class Client:
    """Do not inherit the signed-in CLI account, credentials, aliases, git config or debug flags."""
    def __init__(self, binary, token):
        if binary not in BINARIES:
            raise ValueError("Unexpected GitHub CLI path")
        self.binary = binary
        self.token = check_token(token)

    def env(self, tmp):
        return dict(HOME=tmp, PATH="/usr/bin:/bin:/usr/sbin:/sbin", GH_TOKEN=self.token,
                    GH_CONFIG_DIR=tmp, GH_HOST="github.com", GH_PROMPT_DISABLED="1",
                    GH_NO_UPDATE_NOTIFIER="1", GH_NO_EXTENSION_UPDATE_NOTIFIER="1",
                    GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
                    GIT_ALLOW_PROTOCOL="https")

    def __call__(self, *args, data=None):
        with tempfile.TemporaryDirectory() as tmp:
            return subprocess.run([self.binary, *args], input=data, cwd=tmp, env=self.env(tmp),
                                  capture_output=True, timeout=60, check=True).stdout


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


def storage(name, request):
    print(name)
    try:
        cache = json.loads(request("cache/usage"))
        print("  Cache · %d entries · %.2f MB" % (cache["active_caches_count"], cache["active_caches_size_in_bytes"]/1e6))
    except Exception:
        print("  Cache unavailable.")
    try:
        result = json.loads(request("artifacts?per_page=100"))
        active = [a for a in result["artifacts"] if not a["expired"]]
        print("  Artifacts · %d active · %.2f MB" % (len(active), sum(a["size_in_bytes"] for a in active)/1e6),
              "(first 100 only)" if result["total_count"] > 100 else "")
    except Exception:
        print("  Artifacts unavailable.")


def usage(client=None):
    print("Account totals and paid usage settings · https://github.com/settings/billing")
    def public(path):
        url = "https://api.github.com/repos/" + OWNER + "/job-watcher/actions/" + path
        with urlopen(Request(url, headers={"User-Agent": "job-watch-usage"}), timeout=12) as response:
            return response.read(2_000_000)
    storage("job-watcher (public, anonymous)", public)
    if client is not None:
        storage("job-watch-private", lambda path: gh(client, "api", BASE+"/actions/"+path))
    else:
        print("Private storage unavailable without a Job Watch token.")
    try:
        account = budget.usage(mac.KEY.read_text().strip())["account"]
        print("Tavily ·", budget.count(account["plan_usage"]), "of", budget.count(account["plan_limit"]),
              "plan credits used ·", budget.count(account["paygo_usage"]), "paid credits used")
    except Exception:
        print("Tavily usage unavailable. Check the Mac key or https://app.tavily.com/")
    print("Usage can lag. This report cannot confirm paid usage is blocked.")


def publish(client, record):
    """Only a new empty personal repo or this Mac's previously verified install can be used."""
    url = "https://github.com/" + REPO + ".git"
    cfg = read_json(record, {}) if record.exists() else None
    if cfg is None:
        identity = json.loads(gh(client, "api", BASE))["id"]
        cfg = dict(repo=REPO, identity=identity)
    if cfg["repo"] != REPO:
        raise ValueError("Unexpected repository")
    meta = remote(client, REPO, cfg["identity"])
    if meta["owner"]["type"] != "User" or meta["owner"]["login"] != OWNER:
        sys.exit("Use your personal account. Nothing uploaded.")
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as home:
        folder = Path(tmp)
        stage(folder)

        def git(*args):
            # Git receives the token only through a transient process environment.
            helper = """!f() { if test "$1" = get; then printf 'username=x-access-token\\npassword=%s\\n' "$GH_TOKEN"; fi; }; f"""
            command = ["git", "-c", "credential.helper=", "-c", "credential.helper="+helper,
                       "-c", "http.followRedirects=false", "-c", "user.name=Job Watch",
                       "-c", "user.email=job-watch@users.noreply.github.com",
                       "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null", *args]
            return subprocess.run(command, cwd=folder, check=True, timeout=120,
                                  capture_output=True, env=client.env(home)).stdout.decode().strip()

        git("init", "-b", "main")
        git("add", "-f", "--", *FILES, "config.toml", "companies.txt", ".github/workflows/collect.yml")
        tree = git("write-tree")
        refs = git("ls-remote", "--refs", url)
        if not record.exists() and refs:
            sys.exit("First setup requires an empty job-watch-private. No changes made. Do not delete existing work.")
        head = next((line.split()[0] for line in refs.splitlines() if line.split()[1] == "refs/heads/main"), None)
        if head not in (cfg.get("commit"), cfg.get("pending")) or (not head and (cfg.get("commit") or refs)):
            sys.exit("Private main changed independently. No update made.")
        if head:
            git("fetch", "--quiet", "--no-tags", url, "refs/heads/main")
            if git("rev-parse", "FETCH_HEAD") != head:
                sys.exit("Branch changed. Retry setup.")
        if not head or tree != git("rev-parse", head+"^{tree}"):
            parent = ["-p", head] if head else []
            target = git("commit-tree", tree, *parent, "-m", "Install private public-source collector")
            save(record, dict(cfg, pending=target))
            git("push", url, target+":refs/heads/main")
            head = target
        remote(client, REPO, cfg["identity"])
        if json.loads(gh(client, "api", BASE+"/git/ref/heads/main"))["object"]["sha"] != head:
            raise ValueError("Unexpected private HEAD")
        cfg = dict(repo=REPO, identity=cfg["identity"], gh=client.binary, commit=head)
        save(record, cfg)
        return cfg


def verify_reader(reader, cfg):
    remote(reader, REPO, cfg["identity"])
    gh(reader, "api", BASE+"/actions/artifacts?per_page=1")


def reader_for(cfg):
    if cfg["repo"] != REPO or not re.fullmatch(r"[a-f0-9]{40}", cfg["commit"]):
        raise ValueError("Invalid local cloud settings")
    return Client(cfg["gh"], keychain())


def activate(client, cfg):
    remote(client, REPO, cfg["identity"])
    if json.loads(gh(client, "api", BASE+"/git/ref/heads/main"))["object"]["sha"] != cfg["commit"]:
        raise ValueError("Private main changed before activation")
    path = BASE + "/actions/variables"
    variables = json.loads(gh(client, "api", path+"?per_page=100"))["variables"]
    exists = any(row["name"] == "JOBWATCH_COMMIT" for row in variables)
    gh(client, "api", "--method", "PATCH" if exists else "POST",
       path + ("/JOBWATCH_COMMIT" if exists else ""), "-f", "name=JOBWATCH_COMMIT", "-f", "value="+cfg["commit"])


def setup(command="install"):
    if command not in ("usage", "install", "renew"):
        sys.exit("Usage: python3 cloud_setup.py [usage | renew]")
    active = mac.DATA/"cloud.json"
    prior = read_json(active, {})
    if command == "usage":
        try:
            client = reader_for(prior) if prior else None
        except Exception:
            client = None
        usage(client)
        return
    binary = shutil.which("gh")
    if binary not in BINARIES:
        sys.exit("Install GitHub CLI from https://cli.github.com/ or brew install gh. Skip gh auth login.")
    if command == "renew":
        if not prior or prior["repo"] != REPO:
            sys.exit("No active private cloud. Run python3 cloud_setup.py first.")
        reader = Client(binary, prompt("sync"))
        verify_reader(reader, prior)
        keychain(reader.token)
        save(active, dict(prior, gh=binary))
        print("Sync token verified and saved in Keychain. Allow 15 minutes on a weekday.")
        return
    if not (ROOT/"cloud/collect.yml").is_file():
        sys.exit("Run from your Git checkout.")
    if not mac.KEY.is_file() or not mac.KEY.read_bytes().strip():
        sys.exit("Configure your Tavily key with python3 mac.py key first.")
    print("Private collector ·", REPO, "· main · create it empty at https://github.com/new")
    print("Your Mac Tavily key will become a private Actions secret. Scheduled searches will start even if paused locally.")
    print("Verify paid use is blocked at https://github.com/settings/billing/budgets and https://app.tavily.com/")
    client = Client(binary, prompt("setup"))
    usage(client)
    if input("Type FREE only if GitHub paid Actions usage is blocked and Tavily pay-as-you-go is off: ") != "FREE":
        print("Cancelled. No changes made by the installer.")
        return
    mac.DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    print("Checking the private repository and publishing the collector...")
    cfg = publish(client, mac.DATA/"private-repo.json")
    reader = None
    if prior and prior.get("identity") == cfg["identity"]:
        try:
            reader = reader_for(cfg)
            verify_reader(reader, cfg)
        except Exception:
            reader = None
    if reader is None:
        reader = Client(binary, prompt("sync"))
        if reader.token == client.token:
            sys.exit("Use two different tokens. Never save the setup token for sync. Retry setup.")
        verify_reader(reader, cfg)
        keychain(reader.token)
    print("Saving the Tavily secret and activating this collector version...")
    remote(client, REPO, cfg["identity"])
    gh(client, "secret", "set", "TAVILY_API_KEY", "--repo", REPO, data=mac.KEY.read_bytes().strip())
    mac.stop()
    try:
        activate(client, cfg)
        save(active, cfg)
    finally:
        mac.install()
    print("Cloud configured. Verify the first run at https://github.com/"+REPO+"/actions")
    if not prior and in_window(time.time()):
        try:
            gh(client, "api", "--method", "POST", BASE+"/actions/workflows/collect.yml/dispatches", "-f", "ref=main")
            print("Requested an initial scan. Allow several minutes for GitHub and the next Mac sync.")
        except Exception:
            print("Could not request the initial scan. Check Actions and the next scheduled slot.")
    else:
        print("Next automatic run during the next weekday slot. Manual Mac sweeps remain available.")
    print("Delete the setup token only at https://github.com/settings/personal-access-tokens")


def workflow_status(reader, cfg):
    """Inspect the private collector without returning log contents or identifiers."""
    try:
        wf = BASE+"/actions/workflows/collect.yml"
        info = json.loads(gh(reader, "api", wf))
        if info.get("state") != "active":
            return "Workflow disabled. Check Private runs."
        rows = json.loads(gh(reader, "api", wf+"/runs?branch=main&per_page=5"))["workflow_runs"]
        if not rows:
            return "No runs on main. Check the schedule in Private runs."
        latest = rows[0]
        if latest["head_sha"] != cfg["commit"]:
            return "Collector version differs from the version approved on this Mac."
        result = latest.get("conclusion") or latest.get("status")
        allowed = {"success","failure","cancelled","skipped","in_progress","waiting","queued",
                   "action_required","timed_out","pending","requested","startup_failure","stale"}
        if result not in allowed:
            return "Check the latest result in Private runs."
        when = datetime.fromisoformat(latest["created_at"]).astimezone().strftime("%a %I:%M %p %Z")
        event = "Scheduled" if latest.get("event")=="schedule" else "Manual"
        return f"{event} run {when} · {result.replace('_',' ')}"
    except Exception:
        return "Workflow status unavailable. Open Private runs."


def diagnose():
    cfg = read_json(mac.DATA/"cloud.json", {})
    print("Next scheduled run",time.ctime(mac.schedule(time.time())[1]))
    try:
        reader = reader_for(cfg)
        verify_reader(reader,cfg)
    except Exception:
        print("Cannot read private Actions. Check network, gh, Keychain and the read-only sync token.")
        return
    print("Private Actions readable.",workflow_status(reader,cfg))
    try:
        listing = json.loads(gh(reader,"api",BASE+"/actions/artifacts?per_page=100"))
        valid = [x for x in listing["artifacts"] if not x["expired"] and x["name"]=="jobwatch-snapshot"
                 and x["workflow_run"]["head_branch"]=="main"
                 and x["workflow_run"]["head_sha"]==cfg["commit"]
                 and x["workflow_run"]["head_repository_id"]==cfg["identity"]]
        state = read_json(mac.DATA/"sync.json",{})
        print("Last successful Mac sync",time.ctime(state["checked"]) if state.get("checked") else "none")
        if not valid:
            print("No current snapshot for this version. Check Private runs for upload failures or skipped jobs.")
            return
        newest = max(valid,key=lambda x:x["id"])
        print("Newest approved upload",datetime.fromisoformat(newest["created_at"]).astimezone())
        if newest["id"]!=state.get("artifact"):
            print("Newer upload awaiting Mac sync. Keep the Mac awake for one sync interval.")
        elif mac.cloud_health(state,time.time())["late"]:
            print("Mac has the newest upload. A scheduled cloud result is overdue. Check Private runs.")
        else:
            print("Mac has the newest upload. No overdue scheduled upload detected.")
    except Exception:
        print("Could not compare uploads. Check Private runs.")


def sync():
    cfg = read_json(mac.DATA/"cloud.json", {})
    reader = reader_for(cfg)
    path = mac.DATA/"sync.json"
    prior = read_json(path, {})
    status = {}
    data = download(reader, REPO, cfg["identity"], commit=cfg["commit"],
                    previous=prior.get("artifact"), status=status)
    stamp = prior.get("snapshot",0) if data is None else data.get("discovery.json",{}).get("generated",0)
    run = workflow_status(reader,cfg) if stamp < mac.schedule(time.time())[0] else ""
    with mac.LOCK:
        if any(s["busy"] for s in mac.STATES.values()):
            return False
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
        status.update(checked=int(time.time()), error=False, run=run)
        save(path, status)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.platform != "darwin":
        sys.exit("Run on your Mac.")
    try:
        setup(sys.argv[1] if len(sys.argv) == 2 else "install" if len(sys.argv) == 1 else "invalid")
    except (KeyboardInterrupt, EOFError):
        sys.exit("Cancelled. You can rerun from this checkout.")
    except Exception as exc:
        sys.exit("Setup stopped ("+type(exc).__name__+"). Check the private repository, token permissions "
                 "and Mac Keychain. Retry on the same Mac. Never share keys or tokens.")
