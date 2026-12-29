# Collect jobs while your Mac is closed

Once activated, **job-watch-private** runs scheduled searches in your personal GitHub account. Your Mac downloads the results when you return. You still review jobs, apply and track them on [your Mac dashboard](http://127.0.0.1:8765/). The public job-watcher website and its own workflows continue independently.

## 1. Keep paid usage off

- Open [GitHub billing](https://github.com/settings/billing) and check your included usage. In [Budgets and alerts](https://github.com/settings/billing/budgets), confirm that paid Actions usage is blocked. If there is a payment method, check that a zero-spend budget with **Stop usage when budget limit is reached** covers Actions compute and storage. An email alert alone allows further spending. With no valid payment method, GitHub blocks excess compute. If you cannot confirm protection against charges, stay local. See [GitHub billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) and [budget controls](https://docs.github.com/en/billing/how-tos/set-up-budgets).
- Leave **Pay as you go** off at [Tavily](https://app.tavily.com/). Use a key dedicated to Job Watch and set a 900-credit monthly limit on that key if available. The installer copies your saved Mac key to the private repository as a GitHub Actions secret through GitHub CLI. Keep it out of chat, Git commits and command arguments. No LinkedIn password or browser session is used.
- The installer prints a usage report before it changes anything. It cannot verify your payment settings or change them. **Only type FREE after checking both services.** Any other input cancels setup.

## 2. Install once from your Mac

Use the Mac where Job Watch already runs. You need Python 3.11+, Git and [GitHub CLI](https://cli.github.com/). Run `gh --version`. If the command is missing, run `brew install gh` if you have Homebrew, or install the macOS package from [GitHub CLI releases](https://github.com/cli/cli/releases/latest). **Skip GitHub CLI sign-in.** Cancel any pending OAuth screen. This setup uses two dedicated fine-grained tokens. It leaves any existing GitHub CLI sign-in and its permissions unchanged.

1. On [GitHub's new repository page](https://github.com/new?name=job-watch-private), choose **Parameshwaran-AA** as owner, enter **job-watch-private**, select **Private** and leave README, .gitignore and license off. Click **Create repository**. Leave it empty. The default branch should be `main`. Skip creation if you have already created the empty repo or this Mac has installed it before.
2. Update the existing public checkout in Terminal. This reads the public code without a GitHub sign-in and handles a clone that originally fetched only main.

```bash
cd "$HOME/Downloads/job-watcher-git" &&
git -c credential.helper= fetch https://github.com/Parameshwaran-AA/job-watcher.git refs/heads/feature/startup-job-search:refs/remotes/origin/feature/startup-job-search &&
if git show-ref --verify --quiet refs/heads/feature/startup-job-search; then
  git switch feature/startup-job-search
else
  git switch --no-track -c feature/startup-job-search origin/feature/startup-job-search
fi &&
git merge --ff-only origin/feature/startup-job-search
```

3. After the update finishes without errors, run the following in the same Terminal window. No separate build or pip install is needed.

```bash
python3 cloud_setup.py
```

4. The installer opens a GitHub page for each token as needed. On **both** pages, select **Resource owner → Parameshwaran-AA** and **Only select repositories → job-watch-private**. Leave organization and account permissions empty. Check the table below, including expiration. GitHub automatically includes read access to metadata. If a field is missing, use **Add permissions** under repository permissions. Never choose all repositories.
5. Click **Generate token** for setup. Paste its value only into Terminal at the hidden **setup token** prompt and press Return. You will see no characters as you paste. Review the usage report and type **FREE** only after confirming spending protection above.
6. After the collector is published, follow the same steps on the second page for the separate **sync token**. The installer checks that the token can read the private repository's Actions artifacts. Allow the Keychain save if macOS requests it. When Terminal prints **Cloud configured**, [delete just the setup token](https://github.com/settings/personal-access-tokens). Keep the sync token active. Clear the clipboard if you copied a token. Never post tokens or paste them into a shell command.

| Token | Expiration | Repository permissions | Where it goes |
| --- | --- | --- | --- |
| Job Watch setup | 1 day | Read and write for Actions, Contents, Secrets, Variables and Workflows | Temporary during publication, setting the secret, activation and initial dispatch |
| Job Watch sync | 90 days | Actions read-only | Mac Keychain item `local.jobwatcher.github.sync` for downloading snapshots |

[GitHub's token guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) explains repository selection. These permissions are choices you make in GitHub. The installer verifies the target, privacy and required access, but cannot certify that you selected no additional permissions. GitHub tokens also have read access to public information. No private organization permission is required.

The installer uploads the collector to the dedicated repository. It copies your saved Tavily key as the private Actions secret `TAVILY_API_KEY`, activates the verified commit, installs the Mac dashboard and stops its duplicate automatic scans. Cloud searches start even if automatic Tavily was previously paused on your Mac. If your key is missing, use `python3 mac.py key` and enter it at the hidden prompt, then retry setup. If you want to stay local, skip cloud setup and run `python3 mac.py install` in your updated checkout instead.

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

The report checks the public repository anonymously and uses the dedicated token for the private repository. It displays available active artifacts and cache sizes. Unavailable data is unknown. This does not check historical consumption or request account billing permissions. Use the account billing page for your complete bill, including other repositories, shared storage and any delayed usage.

### Update an existing private collector

Use the Mac that installed the private collector. Update the public Git checkout with the commands in step 2 of [Install once from your Mac](#2-install-once-from-your-mac). Run `python3 cloud_setup.py` from that checkout. This refreshes the existing private collector and reinstalls the Mac dashboard. Use a fresh setup token restricted to the same personal repository with the permissions in the table above. The installer reuses a valid sync token. Keep organization permissions empty and confirm your spending controls before typing `FREE`. Delete the setup token after success.

The combined update includes Jobright and the earlier expansion, 42 Workday career sites, weekly employer rotation, startup boards and a local copy of the H-1B name index. The shortcut `python3 mac.py update` also selects this cloud installer on an already configured Mac. The expanded sweep may take longer. The schedule, eight-minute job limit, snapshot size guard and Tavily ceiling stay unchanged. On a weekday, choose **All jobs → Boards only** to check the new sources immediately on the Mac. The next scheduled private run uses the new collector. Look for **Workday** and **Jobright · new grad** under **Source checks** after sync. The collector stops starting new board requests after about 350 seconds in the search step to leave time for saving results. Slow feeds can leave a partial scan. Check **Source checks** for skipped sources and **Workday career pages** for direct links.

## 4. Schedule, spending and storage

- Four weekday slots at **8:23 am, 11:23 am, 2:23 pm and 5:23 pm Pacific**. That is **11:23 am, 2:23 pm, 5:23 pm and 8:23 pm Eastern**. GitHub may delay or skip scheduled runs. The collector checks for a Pacific weekday between 8 am and 8 pm before it starts. [GitHub scheduling](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
- Each standard Linux job has an eight-minute timeout. At 23 weekdays, four runs a day would use 736 job minutes if every one reached its timeout. Initial, manual and extra attempts can add usage. Other repositories can draw on the same included allowance.
- Each scheduled scan requests at most four [Basic searches](https://docs.tavily.com/documentation/api-credits), up to 368 credits for those 92 scans. Employer boards use zero Tavily credits. **Sweep all** on the Mac adds three credits. One manual source adds one. The 8h and 24h filters are free. Tavily can miss posts that LinkedIn shows to signed-in members.
- The cloud and Mac each check account usage against a 900-credit ceiling before searching and pause when they cannot verify it. Reservations are separate and can lag or expire between runs. Avoid simultaneous manual searches. Keep paid usage off at the provider. Free board scans can continue if Tavily pauses.
- The private workflow creates no dependency cache. It requests two-day artifact retention, limits each uncompressed snapshot to 4 MB, and stops before uploading if ten artifacts are active or existing artifacts exceed 44 MB. This targets under 50 MB of active snapshots. Logs, billing history, GitHub Packages and repository history are separate. GitHub tracks storage over time. You can lower the private repository's log retention under **Settings → Actions → General**.

## 5. Privacy and operation

Only the collector modules, public board directories, historical employer index, source notices, generic role settings and workflow are installed in the new repository. The original Git history, personal configuration, browser tracker, application materials, contact records and job database are excluded. This setup does not remove information previously committed to your existing public repository. Review its public configuration separately.

GitHub stores the private code, Actions secret, temporary listings, usage counts and logs. The workflow uses read-only repository permissions, pinned actions and a separate step for the Tavily secret. It removes extracted recruiter names, inbox fields and form previews from snapshots. Public titles and URLs may still contain names. Keep private repository access limited. Anyone with write access could change a workflow to access secrets. Use two-factor authentication.

Listings expire from active views at 48 hours. An older artifact can contain an expired listing until GitHub deletes that artifact. Newer Mac scans take priority. Fresh manually discovered links and existing local previews on matching listings survive a refresh. Use **Boards only** to load local question previews. Automatic Mac alerts are suspended in cloud mode. The Mac sends no tracker or application information back to GitHub.

## 6. Troubleshooting and updates

- **No scan or sync failed** — Check the private Actions run, your internet connection and `python3 mac.py status`. Allow one sync interval after the workflow finishes. Keep the gh binary installed. No weekend sync runs.
- **Expired or missing sync token** — From your updated checkout, run `python3 cloud_setup.py renew`. Generate a new Actions read-only token as above with a unique name. After verification, delete the old sync token on GitHub. No new setup token is needed for renewal.
- **Token page** — If an automatic page fails to open, use the URL printed by Terminal. If a token name is already taken, choose a unique name and recheck the owner, scope and permissions. If you see an OAuth authorization or an organization access request, cancel it.
- **Interrupted setup** — Retry on the same Mac. The installer remembers the repository ID and checks the branch before it resumes. It refuses to adopt an unrelated repository with the same name or overwrite independent edits. Keep the local JobWatcher folder intact. Do not delete a repository to fix a name conflict.
- **Update the private collector or rotate the key** — Update the feature branch as above, then rerun `python3 cloud_setup.py` with a fresh setup token. A valid saved sync token is reused. For key rotation use `python3 mac.py key` first. A plain Git pull only updates your checkout. The private schedule is pinned to its installed commit. Reinstalling an unchanged version creates no new private commit.
- **Pause** — Open the private repository's **Actions → Private collection → … → Disable workflow**. This stops future cloud runs. Cancel any in progress separately. Use **Enable workflow** there to resume.
- **Return to local scheduling** — Disable the private workflow first. In your updated checkout run `python3 mac.py local` and type **LOCAL**. To return to cloud mode later, rerun the setup script and re-enable the workflow.
- **Disconnect** — Disable the workflow, delete the private repository's **TAVILY_API_KEY** under **Settings → Secrets and variables → Actions**, then revoke that key at Tavily. Delete the dedicated Job Watch tokens in GitHub and the item `local.jobwatcher.github.sync` in Keychain Access. The Mac's forget and uninstall commands alone do not remove cloud resources.

## Diagnose a stale dashboard

**Private scan** shows when GitHub collected the data. **Mac sync** shows when the Mac last reached the private results. A recent sync can still report an old scan. The Mac polls every 15 minutes on weekdays while awake. It retries in about one minute if an active sweep prevented saving the result. The private schedule targets 8:23 am, 11:23 am, 2:23 pm and 5:23 pm Pacific on weekdays. Overnight and weekend gaps are normal.

Update the public checkout using step 2 above, then run these commands. This update preserves your existing private setup. It does not publish to the private repository or request a new setup token.

```bash
python3 mac.py install &&
python3 mac.py diagnose
```

The diagnostic checks the existing read-only Actions connection and compares the newest approved snapshot with your local copy. It spends no Tavily credits. If it reports a pending upload, keep your Mac awake for one sync interval and reload the dashboard. If it reports a failed or skipped run, open [Private runs](https://github.com/Parameshwaran-AA/job-watch-private/actions) and inspect the first failed step or the skip reason. A green run can skip collection if the time window or duplicate guard blocks it. Check for a new jobwatch-snapshot artifact. A different private commit requires checking the installation on the Mac that manages the private collector. Keep the version guard in place.

If a scheduled snapshot is at least 45 minutes late and the local board results are at least three hours old, an awake Mac can collect employer boards automatically during weekday collection hours. It waits for the first scheduled run each day and respects recent manual scans. The backup contacts public feeds from your Mac and leaves Tavily searches to GitHub. Select **Boards only** for an immediate free board refresh on weekdays. **Sweep all** also searches the index and uses credits. Neither button repairs GitHub Actions.
