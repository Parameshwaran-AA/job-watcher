# Job Watch for Mac and GitHub Pages

The **Mac edition** puts fresh employer listings, public LinkedIn and Indeed leads, and startup jobs in three tabs. All three share an application and referral tracker. No browser, LinkedIn account, Gmail label or Telegram setup is needed to run the collector. You choose where to apply.

The **GitHub Pages edition** keeps your existing scored watchlist and Telegram settings, adds the extra employer feeds, and offers manual platform searches. The Mac's private leads and remote feeds stay on your Mac. You can use either edition independently.

## 1. Install the Mac edition

1. Install the latest stable [Python 3 for macOS](https://www.python.org/downloads/macos/) from python.org. Use Python 3.11 or later. Open **Applications → Python 3.x** and double-click **Install Certificates.command**. Reopen Terminal. Check with `python3 --version`.
2. If you already have a Git clone, skip to **Update an existing installation**. For the first Git installation, run these commands once. If macOS asks for command line tools, install them and retry.

```bash
git clone --single-branch --branch feature/startup-job-search https://github.com/Parameshwaran-AA/job-watcher.git "$HOME/Downloads/job-watcher-git" &&
cd "$HOME/Downloads/job-watcher-git" &&
python3 mac.py install
```

3. Bookmark [the local dashboard](http://127.0.0.1:8765/). macOS may ask whether to allow Python to run in the background. The installation uses a user LaunchAgent and needs no administrator privileges. The process starts when you log in. You can close Terminal and your browser.
4. Keep the Mac plugged in, online, awake and logged in during the collection window. In **System Settings → Battery → Options**, enable **Prevent automatic sleeping on power adapter when the display is off**, if available. Leave the lid open. The display can turn off. [Apple guidance](https://support.apple.com/guide/mac-help/mchlp2995/mac).
5. Allow several minutes for the first scan. Automatic collection runs Monday–Friday from 8 am to 8 pm Pacific. You can also start a manual sweep at any hour on a Pacific weekday. For example, 8 am Pacific is 11 am Eastern. Check **Source checks**. The initial list appears before some Greenhouse descriptions finish loading.

### Update an existing installation

For the first switch, export your existing application CSV as a backup, then use Terminal in the Git clone. The extra remote setting lets a single-branch clone see the new branch. The installed copy in Application Support is a separate folder. If you cloned elsewhere, replace the first path with your clone's location.

```bash
cd "$HOME/Downloads/job-watcher-git" &&
git remote set-branches --add origin feature/startup-job-search &&
git fetch origin &&
git switch feature/startup-job-search &&
git pull --ff-only origin feature/startup-job-search &&
python3 mac.py install
```

For later updates on this branch, run the following commands.

```bash
cd "$HOME/Downloads/job-watcher-git" &&
git switch feature/startup-job-search &&
git pull --ff-only origin feature/startup-job-search &&
python3 mac.py install
```

Reload the local dashboard. Click **Boards only** on a Pacific weekday to refresh the startup directory if you still see older data. Your key, search cache and browser history stay in place when using the same browser and address. The installer refreshes bundled configuration files, so keep a copy of any custom settings. If Git reports local changes, review them before updating.

### Sweep now

Open the [Mac dashboard](http://127.0.0.1:8765/). On **All jobs**, choose the role for the public index and press **Sweep all**. This starts two separate operations. Check both status lines. The employer sweep always checks all configured role families. The selected role only affects the three public searches. Use the keyword box to narrow results across employers and the link preview. You can close the tab during a sweep. Keep the Mac awake. Reloading the page, filtering existing links, and opening manual searches do not trigger a paid search.

| Page or selection | What happens | Estimated Tavily credits |
| --- | --- | --- |
| All jobs → Sweep all | Starts the shared board scan and one public search each for LinkedIn posts, LinkedIn jobs and Indeed. A configured key is required. | 3 |
| All jobs → Boards only, or Startups → Sweep now | Checks startup and other configured employer boards, Hacker News job ads and eligible remote feeds. Jobicy and Himalayas reuse recent results for an hour. | 0 |
| LinkedIn & Indeed → LinkedIn posts | Searches for public hiring posts for the selected role. This is the default. | 1 |
| LinkedIn jobs or Indeed | Searches for job postings from one source. | 1 |
| All three sources | Runs one search for each source for the same role. | 3 |

- On the [leads page](http://127.0.0.1:8765/?view=leads), choose **Search role** and **Search in**, then click **Sweep now**. One click starts one sweep. The button disables until it finishes. A sweep already running on that page blocks a second one, including from another tab.
- A manual sweep skips the three-hour wait. Both automatic and manual collection stop on Saturday and Sunday in Pacific time. A manual employer refresh restarts that page’s three-hour clock. A targeted leads sweep leaves the next scheduled rotation intact. Scheduled searches and manual sweeps both use the same Tavily account. Check actual usage in [Tavily](https://app.tavily.com/).
- The summary reports distinct direct links returned in that run and how many were new. The app selects **Latest sweep only** when you start a manual search and labels first-time links **New**. Uncheck it or use **Clear filters** to see all recent results. Use **All sources** under **Direct links** to filter, or enter terms such as Java or Python. **Dated matches only** keeps links with a recent index date and a recognized role. Posts must also mention hiring. **Hide visa warnings** hides possible restrictions only where text was available. Verify each requirement on the original page.
- For zero links, check **Source checks**. Hits can include list pages, profiles, duplicates or old results. The Mac requests cached results for direct posting paths and prioritizes US results. Availability varies. Use **Open directly** to search a platform yourself. Check the platform's date and location filters after it opens.
- If you find a missed post, use **Add a link you found yourself**, paste the direct HTTPS link and optionally the requirements text, then click **Add link**. This works without a key. The Mac processes the excerpt locally without fetching the page. The browser saves the link and inferred fields. It discards the excerpt. Use a direct post or job permalink instead of a shortened link, a profile, or a generic search URL.
- A dated link expires after 48 hours from its estimated date or first discovery, whichever comes first. Undated and manually added links are marked **Date unknown** and expire 48 hours after discovery or addition. An undated listing could already be old. Expired rows disappear on refresh. Browser storage is pruned when the leads page opens or refreshes. The index keeps a short history of link fingerprints so repeated undated hits cannot continuously reset the clock.

## 2. Enable automatic searches for posts and job links

1. At [Tavily](https://app.tavily.com/), sign up for a free key. Leave paid billing off. Use a separate key for this app.
2. In the same Terminal folder, run `python3 mac.py key`. Paste **only the Tavily API key** at the hidden prompt and press Return. Keep it out of GitHub, screenshots, chat and your terminal commands. Never provide a LinkedIn password, cookies or authentication code.
3. During collection hours the next check begins within about a minute if the collector is idle. Open **LinkedIn & Indeed → Source checks**. The check lists returned hits, excluded links, missing dates, unmatched text and any errors. A 401 usually means the key is invalid. For 429 wait for the provider limit to reset. For 434 try the next scheduled run.
4. Every three hours the Mac sends four generic US role searches to Tavily, two for hiring posts, one for LinkedIn Jobs and one for Indeed. They rotate across software, backend, machine learning and data engineering. Four daily batches over 23 weekdays use about 368 basic search credits. Other uses of your key count too. [Pricing](https://docs.tavily.com/documentation/api-credits).
5. It requests cached results only with [max_age_hours set to -1](https://docs.tavily.com/documentation/api-reference/endpoint/search). The app never loads LinkedIn or Indeed pages automatically. It uses [path filters](https://docs.tavily.com/documentation/best-practices/best-practices-search) to favor direct posts and job URLs. It excludes profiles and keeps undated direct links for review. Index timestamps may reflect updates. Results can be stale, incomplete or empty even when your logged-in feed has posts. The search provider sees your queries. The filter uses US search terms but cannot verify each post's location, author or visa policy.
6. For network-only content select your role and click **Open directly → LinkedIn posts**. In LinkedIn, confirm **Posts**, **Past 24 hours**, **Latest**. Try another term if needed. These buttons require your click. Keep native job alerts on as an additional source. Ordinary job alert emails are listings and do not reliably contain personal posts.

## 3. Review jobs and apply

### All jobs

The number at the top counts employer listings. The link preview underneath has its own count because some public links are hiring posts, duplicates or undated leads. The preview expands after a combined sweep and initially shows up to three links, preferring one per source. Click **Show all** to review the complete list on this screen, or use **LinkedIn & Indeed** for more filters. Only the keyword and visa warning filters also affect this preview.

### Startups

- Open [Startups](http://127.0.0.1:8765/?view=startups) and choose **YC only** for the YC-tagged subset. The initial list has 49 company boards including 28 YC profiles. Nine boards were already in the Mac watchlist or discovery list. The scanner deduplicates board IDs, bringing the Mac configuration from 290 to 331 feeds including Hacker News. These counts can change as the list grows. A read board can have zero relevant new jobs.
- The collector uses public Ashby, Greenhouse and Lever postings. It also checks the [official Hacker News API](https://github.com/HackerNews/API) for up to 25 recent [YC job ads](https://news.ycombinator.com/newsfaq.html), stopping at the 48-hour cutoff. The date is the ad date and can differ from the original job opening. **Open post** takes you to the ad or its destination. HN job ads and the monthly **Who is hiring?** thread are different sources.
- **Browse directly** and **More startup boards and referral networks** open manual searches, including YC, Wellfound, VC portfolios, UB alumni and referral sites. These directories are not scanned. Use **Track a job from another site** for a direct HTTPS job URL, company and role. It creates a tracker entry without fetching the page. Sites may require a separate login.
- **Priority** sorts startup jobs by recent posting time, technical role, matched skills and stated experience, with penalties for possible work restrictions and high minimum experience. It also works in **All jobs**. This is a sorting aid. Verify the full requirements, especially location, eligibility and experience. Growth-stage companies are included. An empty YC field means the company has no YC tag here.
- Maintain [the startup list](data/startups.json) with entries such as `"ashby:resend": ["Resend", "resend"]`. Use the public board token and the verified YC company page slug, or an empty string for an untagged company. Run the startup tests and reinstall. Check **Source checks** after the next sweep.

### Review and track

- The first view shows a single opening per distinct employer, newest posted first. Choose **All · rotate employers** to see second and subsequent openings in rounds. Click a company and select All to see every matching role there. **Core software, AI & data** narrows the broader role filter.
- The headline counts filtered, deduplicated jobs and normalized employer names. Subsidiaries, aliases and agencies can distort that estimate. Exact duplicates by ID, URL or normalized company/title/location are combined, so identical titles may hide separate requisitions.
- **Title** means a role keyword match. Only scored watchlist jobs use the model slider. US possible includes ambiguous or remote locations. Experience, technical keywords and sponsorship warnings are heuristic where text is available. The Mac checks up to 75 new US Greenhouse descriptions per pass. No warning does not guarantee sponsorship. Check location, clearance, visa support and date on the employer site.
- **Apply** opens the employer form or original listing. After submitting, return to Job Watch and choose **Yes, applied**. Choose **Not yet** if you only reviewed the listing. For a post, use **Save** and set the stage manually after applying. There is no auto-apply, automatic messaging, file upload or access to your profile. Verify the employer's domain and avoid requests for money or sensitive identity documents from unverified contacts.
- **Save** holds a job for later. **Contact** opens the job record. Verify any listed recruiting inbox against the original ad. The scanner only recognizes select role inboxes when a listing invites applications or questions. It does not discover individual recruiters. If the company is blank, enter it to enable searches for recruiters, team leads and alumni. Check current team and employment yourself. For a startup, check its company and founders page. Use the original author for a hiring post when appropriate.
- Choose a contact type and record a public profile or professional address. Add a specific project under **Draft a message** and select **Create draft**. Edit before copying or opening an email draft. Record outreach yourself. Set **Follow up on** or **In 5 weekdays** and select **Save record**. The due count only appears on the dashboard. Weekends are skipped by the preset, holidays are not.
- **Tracker** holds saved jobs and application records after the 48-hour feed expires. **Results by source** counts dated applications, records that reached a reply or later stage, and records that reached a screen or later stage. A contact may reply before you apply. These are counts of recorded milestones, not conversion rates. Use **Edit & contact** to update a stage and clear or move the next date after following up.
- Your tracker lives in browser storage at the current address. Use the same browser profile and **127.0.0.1** each time. Under **Tracker** use **Export CSV** to make a private backup. **Import CSV** adds missing job IDs without overwriting current entries. Older Job Watch CSV exports also work. Keep CSVs off GitHub because they include notes, messages and contacts. Clearing browser data can erase the tracker.
- Active rows expire after 48 hours, including over weekends. Reload after waking. Discovery requires a date. Legacy watchlist jobs without dates use first discovery. On-screen expiry is checked at refresh. Cached files are replaced on collection. Historical database rows, Git commits, application records and exports are separate and retained. A closed or recently removed role can remain until a successful check or expiry.

## 4. Maintain or remove the Mac service

In any new Terminal window, return to the installed folder first.

```bash
cd "$HOME/Library/Application Support/JobWatcher"
python3 mac.py status
```

- The dashboard listens on 127.0.0.1 port 8765 only. It is for a trusted, single-user Mac. Other processes on the Mac can reach it. The search key is in a plain local file accessible to your user, outside the served files. Review **monitor.log** in that folder for setup errors. A certificate failure usually means the python.org certificate step was missed. A port error means another app is already using 8765.
- Run `python3 mac.py forget` to remove the local key and indexed leads. Revoke the key in Tavily to invalidate it. Run `python3 mac.py uninstall` to stop and remove the login agent and clear the key and indexed leads. You can then move the remaining JobWatcher folder to Trash. Browser records remain separate.
- Keep your Python installation available. The LaunchAgent uses the interpreter that ran the installer. The local scheduler checks the clock once a minute and collects at most once every three hours during the weekday window. Missed windows are skipped. No LinkedIn browser tab is needed.

## 5. Update the public GitHub page

1. Review the pull request and merge when ready. The existing Pages source should remain **main → /docs**. The original job data, Telegram secrets and application storage keys are preserved.
2. During the weekday window open **Actions → job watch → Run workflow**, select main, leave tiers at **1 2 3** and run once. This uses your existing Telegram settings. New discovery boards are silent. Scheduled runs use Pacific time, hourly at minute 17 for tier 1, plus tier 2 at 8 am and 2 pm and tier 3 at 8 am. Discovery runs at 8, 11, 2 and 5, subject to GitHub delays.
3. Wait for the green check, then open [Job Watch](https://parameshwaran-aa.github.io/job-watcher/). Check the timestamps. On this Pages domain the dashboard tries the latest raw public JSON on main, with the deployed copies as fallback. GitHub's built-in workflow token does not trigger a branch-based Pages rebuild for each generated commit. Do not publish local leads or credentials.
4. Discovery includes the startup registry and Hacker News ads alongside the existing discovery boards. It reads Greenhouse, Ashby and Lever feeds and the first 100 SmartRecruiters postings per configured employer. The Mac also reads the original Greenhouse, Lever and Ashby boards plus up to 100 [Jobicy](https://jobicy.com/) and 80 [Himalayas](https://himalayas.app/) rows per pass. Check source names and direct links on each listing. Failed feeds retain unexpired rows. Coverage varies and does not represent every employer on those platforms.
5. To add employers, use the existing watchlist workflow or add an entry to `data/boards.json` with provider, public board token and company name. Initial board identifiers were drawn in part from public posting URLs in [SimplifyJobs](https://github.com/SimplifyJobs/New-Grad-Positions), then checked directly with employer feeds. No third-party listings repository is required at runtime.

## Account restrictions and next phase

[LinkedIn automation policy](https://www.linkedin.com/help/linkedin/answer/a1341543) and [restriction guidance](https://www.linkedin.com/help/linkedin/answer/a1340522) cover unauthorized software, including browser extensions. Using your normal browser on your Mac does not grant permission. [Indeed terms](https://www.indeed.com/legal) also restrict automated access and applications. No safe polling frequency for a logged-in bot is assumed here.

A future phase can prepare tailored drafts and track which application questions require review. Keep submission manual unless the specific employer or platform explicitly permits an application integration. Never guess work authorization, citizenship, salary or screening answers.

## Developer verification

Run `python3 tests/test_startups.py`, `python3 tests/test_sweep.py`, `python3 tests/test_discovery.py` and, after installing the watchlist dependencies, `python3 tests/test_pipeline.py`. These tests send no applications or messages.

For an optional offline browser smoke test with Playwright and Chromium installed, run `python3 tests/dashboard_smoke.py`. It uses an isolated local server, a temporary folder and synthetic results. It checks the combined sweep, three tabs, YC filter, contacts, follow-up, CSV restore and mobile layout. The Mac service has no dependency on Playwright.
