# Collect jobs while your Mac is closed

Once activated, **job-watch-private** runs scheduled searches in your personal GitHub account. Your Mac downloads the results when you return. You still review jobs, apply and track them on [your Mac dashboard](http://127.0.0.1:8765/). The public job-watcher website and its own workflows continue independently.

## 1. Keep paid usage off

- Open [GitHub billing](https://github.com/settings/billing) and check your included usage. In [Budgets and alerts](https://github.com/settings/billing/budgets), confirm that paid Actions usage is blocked. If there is a payment method, check that a zero-spend budget with **Stop usage when budget limit is reached** covers Actions compute and storage. An email alert alone allows further spending. With no valid payment method, GitHub blocks excess compute. If you cannot confirm protection against charges, stay local. See [GitHub billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) and [budget controls](https://docs.github.com/en/billing/how-tos/set-up-budgets).
- Leave **Pay as you go** off at [Tavily](https://app.tavily.com/). Use a key dedicated to Job Watch and set a 900-credit monthly limit on that key if available. The installer copies your saved Mac key to the private repository as a GitHub Actions secret through GitHub CLI. Keep it out of chat, Git commits and command arguments. No LinkedIn password or browser session is used.
- The installer prints a usage report before it changes anything. It cannot verify your payment settings or change them. **Only type FREE after checking both services.** Any other input cancels setup.

## 2. Install once

Use the Mac where you already run Job Watch. You need Python 3.11 or later, Git and [GitHub CLI](https://cli.github.com/). If `gh --version` says command not found and you have Homebrew, run `brew install gh`. Without Homebrew, use the macOS installer from [GitHub CLI releases](https://github.com/cli/cli/releases/latest).

Update your existing Git checkout in Terminal. This works even if your clone initially fetched only main.

```bash
cd "$HOME/Downloads/job-watcher-git" &&
git fetch origin refs/heads/feature/startup-job-search:refs/remotes/origin/feature/startup-job-search &&
if git show-ref --verify --quiet refs/heads/feature/startup-job-search; then
  git switch feature/startup-job-search
else
  git switch --no-track -c feature/startup-job-search origin/feature/startup-job-search
fi &&
git pull --ff-only origin feature/startup-job-search
```

Sign in as the personal owner of job-watcher. The workflow scope lets the CLI publish the private workflow. Use your browser to complete GitHub's prompts.

```bash
gh auth login --hostname github.com --web --git-protocol https --scopes workflow
```

If already signed in, use `gh auth refresh -h github.com -s workflow` instead. Check `gh auth status` if needed. Never share a token or authorization code.

Run the installer in the same window.

```bash
python3 cloud_setup.py
```

It checks the account, displays usage and asks for **FREE**. It then creates a private repository, verifies its visibility, sets the secret and activates the verified version. It installs the updated Mac dashboard and stops automatic local scans. This enables the cloud schedule even if automatic Tavily was previously paused on your Mac. If your key is missing, run `python3 mac.py key` and enter it only at the hidden prompt. Then retry setup.

## 3. Verify the first scan

1. Open [Private collection](https://github.com/Parameshwaran-AA/job-watch-private/actions) after setup. Check the repository is marked **Private**. During collection hours, the first install requests a scan. Otherwise wait for the next scheduled slot.
2. Open the latest **Private collection** run. A completed scan produces a **jobwatch-snapshot** artifact. The search step reports whether Tavily ran, paused or encountered an error. A skipped scan creates no artifact. To test manually during the window, select **Private collection → Run workflow → main**. A completed scan in the same time slot or within 90 minutes suppresses a duplicate.
3. Open [Job Watch](http://127.0.0.1:8765/). The Mac checks for results every 15 minutes on weekdays while awake and logged in. Look for **Private scan** and the age of the result. **Private runs** opens GitHub. The browser refreshes the listings automatically. You may close Terminal, your browser and the lid after setup. The dashboard itself runs on the Mac and is unavailable while it sleeps.

For a readable status report and a fresh usage check, run the following from your checkout. The usage command does not start a scan or alter billing.

```bash
cd "$HOME/Downloads/job-watcher-git"
python3 mac.py status
python3 cloud_setup.py usage
```

The report requests this month's Actions totals and each repository's active artifacts and caches. Unavailable totals can mean the CLI lacks billing access. The private repository is expected to be unavailable before setup. Use the account billing page for your complete bill, including other repositories, shared storage and any delayed usage.

## 4. Schedule, spending and storage

- Four weekday slots at **8:23 am, 11:23 am, 2:23 pm and 5:23 pm Pacific**. GitHub may delay or skip scheduled runs. The collector checks for a Pacific weekday between 8 am and 8 pm before it starts. [GitHub scheduling](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
- Each standard Linux job has an eight-minute timeout. At 23 weekdays, four runs a day would use 736 job minutes if every one reached its timeout. Initial, manual and extra attempts can add usage. Other repositories can draw on the same included allowance.
- Each scheduled scan requests at most four [Basic searches](https://docs.tavily.com/documentation/api-credits), up to 368 credits for those 92 scans. Employer boards use zero Tavily credits. **Sweep all** on the Mac adds three credits. One manual source adds one. The 8h and 24h filters are free. Tavily can miss posts that LinkedIn shows to signed-in members.
- The cloud and Mac each check account usage against a 900-credit ceiling before searching and pause when they cannot verify it. Reservations are separate and can lag or expire between runs. Avoid simultaneous manual searches. Keep paid usage off at the provider. Free board scans can continue if Tavily pauses.
- The private workflow creates no dependency cache. It requests two-day artifact retention, limits each uncompressed snapshot to 4 MB, and stops before uploading if ten artifacts are active or existing artifacts exceed 44 MB. This targets under 50 MB of active snapshots. Logs, billing history, GitHub Packages and repository history are separate. GitHub tracks storage over time. You can lower the private repository's log retention under **Settings → Actions → General**.

## 5. Privacy and operation

Only the collector modules, public board IDs, generic role settings and workflow are installed in the new repository. The original Git history, personal configuration, browser tracker, application materials, contact records and job database are excluded. This setup does not remove information previously committed to your existing public repository. Review its public configuration separately.

GitHub stores the private code, Actions secret, temporary listings, usage counts and logs. The workflow uses read-only repository permissions, pinned actions and a separate step for the Tavily secret. It removes extracted recruiter names, inbox fields and form previews from snapshots. Public titles and URLs may still contain names. Keep private repository access limited. Anyone with write access could change a workflow to access secrets. Use two-factor authentication.

Listings expire from active views at 48 hours. An older artifact can contain an expired listing until GitHub deletes that artifact. Newer Mac scans take priority. Fresh manually discovered links and existing local previews on matching listings survive a refresh. Use **Boards only** to load local question previews. Automatic Mac alerts are suspended in cloud mode. The Mac sends no tracker or application information back to GitHub.

## 6. Troubleshooting and updates

- **No scan or sync failed** — Check the private Actions run, `gh auth status`, the Mac's internet connection and `python3 mac.py status`. Allow one sync interval after the workflow finishes. GitHub CLI must remain signed in. No weekend sync runs.
- **Interrupted setup** — Retry on the same Mac. The installer remembers the repository ID and checks the branch before it resumes. It refuses to adopt an unrelated repository with the same name or overwrite independent edits. Keep the local JobWatcher folder intact. Do not delete a repository to fix a name conflict.
- **Update the private collector or rotate the key** — Pull the feature branch as above, then rerun `python3 cloud_setup.py`. For key rotation use `python3 mac.py key` first. A plain Git pull only updates your checkout. The private schedule is pinned to its installed commit. Reinstalling an unchanged version creates no new private commit.
- **Pause** — Open the private repository's **Actions → Private collection → … → Disable workflow**. This stops future cloud runs. Cancel any in progress separately. Use **Enable workflow** there to resume.
- **Return to local scheduling** — Disable the private workflow first. In your updated checkout run `python3 mac.py local` and type **LOCAL**. To return to cloud mode later, rerun the setup script and re-enable the workflow.
- **Disconnect** — Disable the workflow, delete the private repository's **TAVILY_API_KEY** under **Settings → Secrets and variables → Actions**, then revoke that key at Tavily. The Mac's forget and uninstall commands alone do not remove cloud resources.
