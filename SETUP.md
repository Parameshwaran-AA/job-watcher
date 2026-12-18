# Job Watch for Mac and GitHub Pages

The **Mac edition** checks your watchlist, extra employers and remote feeds. Optional public searches add hiring posts, LinkedIn Jobs and Indeed leads in a separate section. No browser, LinkedIn account, Gmail label or Telegram setup is needed to run the collector. You choose where to apply.

The **GitHub Pages edition** keeps your existing scored watchlist and Telegram settings, adds the extra employer feeds, and offers manual platform searches. The Mac's private leads and remote feeds stay on your Mac. You can use either edition independently.

## 1. Install the Mac edition

1. Install the latest stable [Python 3 for macOS](https://www.python.org/downloads/macos/) from python.org. Use Python 3.11 or later. Open **Applications → Python 3.x** and double-click **Install Certificates.command**. Reopen Terminal. Check with `python3 --version`.
2. [Download the review branch ZIP](https://github.com/Parameshwaran-AA/job-watcher/archive/refs/heads/feature/weekday-job-discovery.zip). After merging, use [main](https://github.com/Parameshwaran-AA/job-watcher/archive/refs/heads/main.zip). In Downloads, double-click the ZIP if Safari did not expand it. Find the extracted folder containing **mac.py**.
3. In Terminal, type `cd ` including the space. Drag that folder from Finder into Terminal. Press Return.
4. Run the following command.

```bash
python3 mac.py install
```

5. Bookmark [the local dashboard](http://127.0.0.1:8765/). macOS may ask whether to allow Python to run in the background. The installation uses a user LaunchAgent and needs no administrator privileges. The process starts when you log in. You can close Terminal and your browser.
6. Keep the Mac plugged in, online, awake and logged in during the collection window. In **System Settings → Battery → Options**, enable **Prevent automatic sleeping on power adapter when the display is off**, if available. Leave the lid open. The display can turn off. [Apple guidance](https://support.apple.com/guide/mac-help/mchlp2995/mac).
7. Allow several minutes for the first scan. Outside Monday–Friday 8 am to 8 pm Pacific it will wait until the next collection window. For example, 8 am Pacific is 11 am Eastern. Check **Source checks**. The initial list appears before some Greenhouse descriptions finish loading.

## 2. Enable automatic searches for posts and job links

1. At [Tavily](https://app.tavily.com/), sign up for a free key. Leave paid billing off. Use a separate key for this app.
2. In the same Terminal folder, run `python3 mac.py key`. Paste **only the Tavily API key** at the hidden prompt and press Return. Keep it out of GitHub, screenshots, chat and your terminal commands. Never provide a LinkedIn password, cookies or authentication code.
3. During collection hours the next check begins within about a minute if the collector is idle. Open **Hiring posts & job leads → Source checks**. The check lists returned hits, excluded links, missing dates, unmatched text and any errors. A 401 usually means the key is invalid. For 429 wait for the provider limit to reset. For 434 try the next scheduled run.
4. Every three hours the Mac sends four generic US role searches to Tavily, two for hiring posts, one for LinkedIn Jobs and one for Indeed. They rotate across software, backend, machine learning and data engineering. Four daily batches over 23 weekdays use about 368 basic search credits. Other uses of your key count too. [Pricing](https://docs.tavily.com/documentation/api-credits).
5. It requests cached results only with [max_age_hours set to -1](https://docs.tavily.com/documentation/api-reference/endpoint/search). The app never loads LinkedIn or Indeed pages automatically. It accepts dated direct post links with role and hiring language, separate LinkedIn job URLs and Indeed viewjob URLs. It excludes profiles and drops undated hits. Index timestamps may reflect updates. Results can be stale, incomplete or empty even when your logged-in feed has posts. The search provider sees your queries. The filter uses US search terms but cannot verify each post's location, author or visa policy.
6. For network-only content select your role and click **Search LinkedIn posts**. In LinkedIn, confirm **Posts**, **Past 24 hours**, **Latest**. Try another term if needed. These buttons require your click. Keep native job alerts on as an additional source. Ordinary job alert emails are listings and do not reliably contain personal posts.

## 3. Review jobs and apply

- The first view shows a single opening per distinct employer, newest posted first. Choose **All · rotate employers** to see second and subsequent openings in rounds. Click a company and select All to see every matching role there. **Core software, AI & data** narrows the broader role filter.
- The headline counts filtered, deduplicated jobs and normalized employer names. Subsidiaries, aliases and agencies can distort that estimate. Exact duplicates by ID, URL or normalized company/title/location are combined, so identical titles may hide separate requisitions.
- **Title** means a role keyword match. Only scored watchlist jobs use the model slider. US possible includes ambiguous or remote locations. Experience, technical keywords and sponsorship warnings are heuristic where text is available. The Mac checks up to 75 new US Greenhouse descriptions per pass. No warning does not guarantee sponsorship. Check location, clearance, visa support and date on the employer site.
- **Apply** opens the source for manual review. Answer the prompt on the dashboard after you finish. There is no auto-apply, automatic messaging, file upload or access to your profile. Verify the employer's domain and avoid requests for money or sensitive identity documents from unverified contacts.
- Applied history lives in your browser for that origin. Use Download CSV and Import CSV to move it between the public and Mac dashboards. Keep the file private. Clearing browser data can erase it.
- Active rows expire after 48 hours, including over weekends. Reload after waking. Discovery requires a date. Legacy watchlist jobs without dates use first discovery. On-screen expiry is checked at refresh. Cached files are replaced on collection. Historical database rows, Git commits, application records and exports are separate and retained. A closed or recently removed role can remain until a successful check or expiry.

## 4. Maintain or remove the Mac service

In any new Terminal window, return to the installed folder first.

```bash
cd "$HOME/Library/Application Support/JobWatcher"
python3 mac.py status
```

- The dashboard listens on 127.0.0.1 port 8765 only. It is for a trusted, single-user Mac. Other processes on the Mac can reach it. The search key is in a plain local file accessible to your user, outside the served files. Review **monitor.log** in that folder for setup errors. A certificate failure usually means the python.org certificate step was missed. A port error means another app is already using 8765.
- Run `python3 mac.py forget` to remove the local key and indexed leads. Revoke the key in Tavily to invalidate it. Run `python3 mac.py uninstall` to stop and remove the login agent and clear the key and indexed leads. You can then move the remaining JobWatcher folder to Trash. Browser records remain separate.
- To upgrade, extract the new source ZIP and run `python3 mac.py install` from the new folder. It replaces application files and bundled settings, preserving the key and local caches. Back up custom changes before updating.
- Keep your Python installation available. The LaunchAgent uses the interpreter that ran the installer. The local scheduler checks the clock once a minute and collects at most once every three hours during the weekday window. Missed windows are skipped. No LinkedIn browser tab is needed.

## 5. Update the public GitHub page

1. Review the pull request and merge when ready. The existing Pages source should remain **main → /docs**. The original job data, Telegram secrets and application storage keys are preserved.
2. During the weekday window open **Actions → job watch → Run workflow**, select main, leave tiers at **1 2 3** and run once. This uses your existing Telegram settings. New discovery boards are silent. Scheduled runs use Pacific time, hourly at minute 17 for tier 1, plus tier 2 at 8 am and 2 pm and tier 3 at 8 am. Discovery runs at 8, 11, 2 and 5, subject to GitHub delays.
3. Wait for the green check, then open [Job Watch](https://parameshwaran-aa.github.io/job-watcher/). Check the timestamps. On this Pages domain the dashboard tries the latest raw public JSON on main, with the deployed copies as fallback. GitHub's built-in workflow token does not trigger a branch-based Pages rebuild for each generated commit. Do not publish local leads or credentials.
4. Discovery uses 230 added boards at initial release. It reads Greenhouse and Lever feeds and the first 100 SmartRecruiters postings per configured employer. The Mac also reads the original Greenhouse, Lever and Ashby boards plus up to 100 [Jobicy](https://jobicy.com/) and 80 [Himalayas](https://himalayas.app/) rows per pass. Check source names and direct links on each listing. Failed feeds retain unexpired rows. Coverage varies and does not represent every employer on those platforms.
5. To add employers, use the existing watchlist workflow or add an entry to `data/boards.json` with provider, public board token and company name. Initial board identifiers were drawn in part from public posting URLs in [SimplifyJobs](https://github.com/SimplifyJobs/New-Grad-Positions), then checked directly with employer feeds. No third-party listings repository is required at runtime.

## Account restrictions and next phase

[LinkedIn automation policy](https://www.linkedin.com/help/linkedin/answer/a1341543) and [restriction guidance](https://www.linkedin.com/help/linkedin/answer/a1340522) cover unauthorized software, including browser extensions. Using your normal browser on your Mac does not grant permission. [Indeed terms](https://www.indeed.com/legal) also restrict automated access and applications. No safe polling frequency for a logged-in bot is assumed here.

A future phase can prepare tailored drafts and track which application questions require review. Keep submission manual unless the specific employer or platform explicitly permits an application integration. Never guess work authorization, citizenship, salary or screening answers.

## Developer verification

Run `python3 tests/test_discovery.py` and, after installing the watchlist dependencies, `python3 tests/test_pipeline.py`. These tests send no applications or messages.
