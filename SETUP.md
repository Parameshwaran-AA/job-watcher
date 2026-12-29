# Job Watch for Mac and GitHub Pages

[Optional private cloud collection while your Mac sleeps](CLOUD.md) includes the billing check and installation instructions. The local schedule below applies when cloud mode is off.

The **Mac edition** puts fresh employer listings, public LinkedIn and Indeed leads, startup jobs and past H-1B sponsors in four tabs. They share an application and referral tracker. The collector runs while you study. Open a browser when you want to review jobs, prepare a form or reach out. No LinkedIn password, Gmail label or Telegram setup is needed for the Mac collector.

The **GitHub Pages edition** keeps your existing scored watchlist and Telegram settings, adds the extra employer feeds, and offers manual platform searches. In local-only mode the Mac's private leads and remote feeds stay on your Mac. You can use either edition independently.

**Already installed?** Use [Update an existing installation](#update-an-existing-installation). Then open [All jobs](http://127.0.0.1:8765/) and check for **H-1B history** beside **Startups**. Choose **Boards only** to fill the new sections on a weekday. Your existing key stays in place. The local update needs no extra key. An existing private collector needs its temporary setup token.

| What you want | Where to go |
| --- | --- |
| Search without spending credits | **Boards only** or **Startups → Sweep now**. Select **Pause automatic Tavily** to keep future scheduled searches off. |
| Find enterprise openings | **All jobs → All sources → Workday** with **Last 48h**. |
| Find less familiar companies | **This week’s employers** and **One per company**. |
| Find past sponsors | [H-1B history](http://127.0.0.1:8765/?view=h1b) or the history checkbox on **All jobs** and **Startups**. |
| Review hiring posts first | [LinkedIn & Indeed](http://127.0.0.1:8765/?view=leads) → **LinkedIn posts**. Try **Include 24h** if the list is short. |
| Get a quick shortlist | **All jobs → Apply first** combines sources, with one opening per known employer. |
| Draft answers or fill fields | **Prepare** on an opening. See [Application help](#application-help) for setup. AI is optional. |
| Find a person or follow up | **Contact** on an opening or **Tracker → Edit & contact**. You send any message. |
| Check a stale private scan | [Cloud diagnostics](CLOUD.md#diagnose-a-stale-dashboard) and automatic free Mac board backup. |
| Set up optional unattended submission | [Mac auto-apply](AUTO_APPLY.md) for approved, compatible Lever forms. Starts paused. |
| Measure progress | **Tracker → Total minutes today** and **Results by source**. |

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

One update includes Jobright, the earlier board expansion and the new employer collections. If you want a tracker backup first, export the CSV in **Tracker**. Use the same Mac and browser. Replace the path below only if you cloned to another folder.

```bash
cd "$HOME/Downloads/job-watcher-git" &&
git -c credential.helper= fetch https://github.com/Parameshwaran-AA/job-watcher.git refs/heads/feature/startup-job-search:refs/remotes/origin/feature/startup-job-search &&
if git show-ref --verify --quiet refs/heads/feature/startup-job-search; then
  git switch feature/startup-job-search
else
  git switch --no-track -c feature/startup-job-search origin/feature/startup-job-search
fi &&
git merge --ff-only origin/feature/startup-job-search &&
python3 mac.py update
```

The update command detects this Mac's existing configuration. In local mode it installs the dashboard and collector. In private cloud mode it starts the [private collector update](CLOUD.md#update-an-existing-private-collector), which updates both. Use a fresh setup token limited to the personal **job-watch-private** repository. Keep organization permissions empty. Verify spending controls before entering **FREE**. Never paste keys into a command or chat. Delete the setup token after a successful update. If you cancel the cloud setup, the new version has not been activated.

Use the Git folder in Downloads every time. Opening the GitHub website or reloading an old local dashboard cannot install the code. If you see a missing `mac.py`, confirm `pwd` and `git branch --show-current`. A folder extracted from a ZIP has no Git history. In that case use the first Git installation above once, in a new folder. Never delete your installed data to fix a missing file.

Reload the local dashboard. Click **Boards only** on a Pacific weekday to refresh the startup directory if you still see older data. Your key, search cache and browser history stay in place when using the same browser and address. The installer refreshes bundled configuration files, so keep a copy of any custom settings. If Git reports local changes, review them before updating.

### Sweep now

Open the [Mac dashboard](http://127.0.0.1:8765/). On **All jobs**, choose the role for the public index and press **Sweep all**. This starts two separate operations. Check both status lines. The employer sweep always checks all configured role families. The selected role only affects the three public searches. Use the keyword box to narrow results across employers and the link preview. You can close the tab during a sweep. Keep the Mac awake. Reloading the page, filtering existing links, and opening manual searches do not trigger a paid search.

| Page or selection | What happens | Estimated Tavily credits |
| --- | --- | --- |
| All jobs → Sweep all | Starts the shared board scan and one public search each for LinkedIn posts, LinkedIn jobs and Indeed. A configured key is required. | 3 |
| All jobs → Boards only, or Sweep now on Startups or H-1B history | Checks employer boards, two public Jobright lists, Hacker News job ads and remote feeds. Workday, Jobright, Jobicy and Himalayas reuse recent results for an hour. | 0 |
| LinkedIn & Indeed → LinkedIn posts | Searches for public hiring posts for the selected role. This is the default. | 1 |
| LinkedIn jobs or Indeed | Searches for job postings from one source. | 1 |
| All three sources | Runs one search for each source for the same role. | 3 |

- On the [leads page](http://127.0.0.1:8765/?view=leads), choose **Search role** and **Search in**, then click **Sweep now**. One click starts one sweep. The button disables until it finishes. A sweep already running on that page blocks a second one, including from another tab.
- A manual sweep skips the three-hour wait. Both automatic and manual collection stop on Saturday and Sunday in Pacific time. A manual employer refresh restarts that page’s three-hour clock. A targeted leads sweep leaves the next scheduled rotation intact. Scheduled searches and manual sweeps both use the same Tavily account. Check actual usage in [Tavily](https://app.tavily.com/).
- The summary reports distinct direct links returned in that run and how many were new. A manual sweep leaves **Latest sweep only** off so previous links remain visible. Select it to restrict the view to that sweep. First-time hits are labeled **New link**. Use **All sources** under **Hiring posts & jobs** to filter, or enter terms such as Java or Python. **Dated matches only** keeps links with a recent index date and a recognized role. Posts must also mention hiring. **Hide visa warnings** hides possible restrictions only where text was available. Verify each requirement on the original page.
- For zero links, check **Source checks**. Hits can include list pages, profiles, duplicates or old results. The Mac requests cached results for direct posting paths and prioritizes US results. Availability varies. Use **Open directly** to search a platform yourself. Check the platform's date and location filters after it opens.
- If you find a missed post, use **Add a link you found yourself**, paste the direct HTTPS link, optionally enter its original posting time in your local time zone and paste the requirements text, then click **Add link**. Leave the time blank when unsure. This works without a key. The Mac processes the excerpt locally without fetching the page. The browser saves the link and inferred fields. It discards the excerpt. Use a direct post or job permalink instead of a shortened link, a profile, or a generic search URL.
- A dated link expires after 48 hours from its estimated date or first discovery, whichever comes first. Links with no usable time are marked **Date unknown** and expire 48 hours after discovery or addition. An undated listing could already be old. Expired rows disappear on refresh. Browser storage is pruned when the leads page opens or refreshes. The index keeps a short history of link fingerprints so repeated undated hits cannot continuously reset the clock.

## 2. Enable automatic searches for posts and job links

1. At [Tavily](https://app.tavily.com/), sign up for a free key. Leave paid billing off. Use a separate key for this app.
2. In the same Terminal folder, run `python3 mac.py key`. Paste **only the Tavily API key** at the hidden prompt and press Return. Keep it out of GitHub, screenshots, chat and your terminal commands. Never provide a LinkedIn password, cookies or authentication code.
3. During collection hours the next check begins within about a minute if the collector is idle. Open **LinkedIn & Indeed → Source checks**. The check lists returned hits, excluded links, missing dates, unmatched text and any errors. A 401 usually means the key is invalid. For 429 wait for the provider limit to reset. For 434 try the next scheduled run.
4. Every three hours the Mac schedules four Basic searches within the daytime window. Each round checks LinkedIn posts and LinkedIn jobs for backend roles, one rotating role on LinkedIn, and one Indeed search. The rotation includes software, data, machine learning, inference, AI infrastructure, applied AI, forward deployed engineering and technical staff. Use a manual sweep to target one title immediately.
5. It requests cached results only with [max_age_hours set to -1](https://docs.tavily.com/documentation/api-reference/endpoint/search). The app never loads LinkedIn or Indeed pages automatically. It uses [path filters](https://docs.tavily.com/documentation/best-practices/best-practices-search) to favor direct posts and job URLs. It excludes profiles and keeps undated direct links for review. Index timestamps may reflect updates. Results can be stale, incomplete or empty even when your logged-in feed has posts. The search provider sees your queries. The filter uses US search terms but cannot verify each post's location, author or visa policy.
6. For network-only content select your role and click **Open directly → LinkedIn posts**. In LinkedIn, confirm **Posts**, **Past 24 hours**, **Latest**. Try another term if needed. These buttons require your click. Keep native job alerts on as an additional source. Ordinary job alert emails are listings and do not reliably contain personal posts.

### How the monthly credit limit works

The Mac stops at **900 used or reserved** on a 1,000-credit account. This leaves 100 credits in reserve. Keep **Pay as you go** off in [Tavily billing](https://app.tavily.com/). The app cannot stop another key, device, service or older installation from spending credits. It never changes your billing settings. See [Tavily pricing](https://docs.tavily.com/documentation/api-credits) and [account usage](https://docs.tavily.com/documentation/api-reference/endpoint/usage).

- A typical 22-weekday month costs at most 352 scheduled search credits at four rounds a day. One extra **Sweep all** each weekday adds 66 for a total of 418 credits. One manual single-source sweep adds one credit. A 24-hour filter change, reload, saved link, board sweep, preparation, follow-up or tracker update costs zero Tavily credits.
- Before every paid batch, the app checks Tavily's account and key usage. It uses the higher of current reported usage and its own conservative saved total, respects lower account or key limits and reserves the entire batch first. At 898, a three-credit sweep is refused. A one-credit search can still run. Failed searches may leave unused reservations. The app total can therefore be higher than the provider's bill.
- If the check fails, usage is malformed, paid usage is reported or the local ledger is unreadable, the search pauses. Check the status line, then **Usage**. Free boards continue. Never delete the ledger to force more searches. Its accounting month is UTC. On a new month it consults the provider again. Changing keys or reinstalling leaves the ledger intact.
- **Pause automatic Tavily** stops future scheduled index searches. It leaves an in-progress batch and deliberate manual sweeps alone. For zero new index spending, check that switch and use **Boards only**. Hover over the usage text for the last reported account total and the amount reserved on the Mac. The first check runs before the first indexed sweep.

## 3. Review jobs and apply

### Respond to new listings

Open the LinkedIn & Indeed tab. LinkedIn posts and jobs have separate lists. Each list shows up to 11 timed links first, with **Show all** when more qualify. **Include 24h** adds links aged 8 to under 24 hours and stays selected while you move between tabs in this browser session. At exactly 8 hours a result leaves the default list. At 24 hours it moves into **Earlier** until 48 hours. Indeed has its own 48-hour list.

**Your timestamps** are the times you entered. **Link estimates** use a [timestamp embedded in some LinkedIn post IDs](https://maynier.eu/blog/2025/08/02/timestamps-and-linkedin/), calculated on the Mac with no extra request. This is an unofficial estimate of the activity time and can describe a reshare. It never supplies a date for the linked job. **Index estimates** can refer to updates. When both are available the app takes the older estimate. Only timestamps with a usable time and zone qualify automatically. **Date unknown** includes date-only results without a usable post ID and older cache entries whose precision was lost. **Found** measures discovery and never makes a LinkedIn post fresh. A post with one explicit supported opening link is paired with that opening. Always verify the title, eligibility, original time and author. A link labeled **Review link** may be unrelated. Use **Dated matches only** to remove weak or untimed results. No search guarantees 11 recent results.

Select **Mac alerts** for optional local notifications during automatic scans. New, recent matches with technical signals from employer boards and estimated recent LinkedIn matches can trigger separate summaries. Allow notifications in macOS if prompted. Manual sweeps stay quiet. The alert does not check your private tracker, send email or contact anyone.

### All jobs

**Apply first** shows three recommendations by default. Use **All** for the remaining shortlist. The ranking considers role and skill signals, experience, time and contact evidence. Flagged restrictions, known non-US jobs and internships are left out of this shortlist. Use the full lists to review them. Unknown sponsorship stays visible. The board filters apply to employers. Keyword and time settings also affect indexed leads. The preview beneath the shortlist uses the selected LinkedIn time window and up to 48 hours for Indeed.

The number at the top counts employer listings. The link preview underneath has its own count because some public links are hiring posts, duplicates or undated leads. The preview expands after a combined sweep and initially shows up to three links, preferring one per source. Click **Show all** to review the complete list on this screen, or use **LinkedIn & Indeed** for more filters. The keyword and visa warning filters also affect this preview.

### Find more employers

1. On a Pacific weekday open **All jobs → Boards only**. Allow several minutes for a complete pass. Check **Source checks** for errors. The Mac and private collector ship with 673 fixed direct boards across Greenhouse, Ashby, Lever, SmartRecruiters and Workday, including the previous expansion of 222. The 130 startup boards are part of the fixed list. Only boards with qualifying roles appear in the listings.
2. Keep **One per company** and **Last 48h** selected. Under **Employer listings**, check **Added sources only** to see matches from the added boards, startups, Workday, the weekly list and Jobright. The count shows how many employers currently appear exclusively through these sources after your other filters. This does not measure who you have seen in the past.
3. Select **Hide tracked companies** to skip employers with any tracker record, including saved jobs. Click **Hide company for 7 days** beside a specific employer to skip its other jobs too. Use **Restore** above the list to undo it. Clearing filters leaves the seven-day choices intact. Names and expiry times stay in this browser. These controls affect employer listings, startup results and known companies in the All jobs shortlist and preview. The tracker and dedicated LinkedIn & Indeed tab stay available.
4. Select **All sources → Jobright · new grad** to isolate Jobright links when present. The Mac and private collector check Jobright's public GitHub lists for [software](https://github.com/jobright-ai/2026-Software-Engineer-New-Grad) and [data](https://github.com/jobright-ai/2026-Data-Analysis-New-Grad). These are subsets. Check graduation requirements and the employer's application page. No signed-in account, paid search or API key is used to read these lists. A Jobright detail page may ask you to sign in when you open it.
5. For experienced roles, use **Browse directly** for [CodeMind mid-level openings](https://github.com/codemind-hq/software-jobs-us/blob/main/jobs/mid-level.md), [Jobright](https://jobright.ai/), [HiringCafe](https://hiringcafe.com/) and [OpenRoles](https://openroles.today/). The OpenRoles link uses the selected role on the Mac and requests US jobs from the past day. Check the destination's filters. These links open on demand. Paste any employer URL into **Track a job from another site** to add it to the tracker.

Jobright reports calendar dates. For expiry the collector counts 48 hours from 00:00 UTC on the listed date, so a listing may disappear early. It never treats that midnight as a verified posting time for alerts, **Apply first**, or the 6h and 24h live filters. A stale or unreadable list shows a source error and previously collected links still expire on time. If Jobright changes its annual repository names or table format, check the links in `jobwatch/jobright.py`. The public Pages collector excludes Jobright.

The Greenhouse description budget stays at 75 new requests per pass. The collector checks one recent US role per board before taking a second from any board. The order of these lookups affects available details, not the number of eligible titles.

### Workday and weekly discovery

1. Choose **All jobs → Boards only** once on a Pacific weekday. After the scan, check **Source checks** or run `python3 mac.py status`. The status shows how many Workday sites responded, weekly and startup board counts and the size of the approval index. Numbers refer to sources before filtering. Each feed can return zero qualifying jobs.
2. Choose **Workday** under **All sources** and keep **Last 48h**. The scanner tries 42 public sites, including NVIDIA, Intel, Adobe, Salesforce, General Motors and PayPal. Each gets one software query and up to one rotating query for data, machine learning or backend. It examines up to 20 results per query and keeps recent matches across sweeps. This samples each board. Workday labels such as “Posted Yesterday” are estimated from Pacific midnight. These rows can expire early and never enter precise hourly filters or the timed shortlist.
3. **Workday career pages** opens the actual employer pages, even if automated requests fail. A 429 means the site limited requests. The collector waits at least an hour between attempts per site. It never signs in or tries to bypass access controls. **Workday links to verify** can show additional roles from Open Jobs Data first seen within 48 hours. These may be older and stay outside the job counts. Use **Track** to review one. Workday application forms remain manual.
4. The first eligible board run of a Pacific week refreshes [the public directories](data/SOURCES.md) automatically. This works even if you miss Monday. Job Watch selects up to 40 extra Ashby, Greenhouse or Lever boards after excluding the configured employers. Up to 12 slots go to US hiring companies matched to YC profiles. The rest use board identifiers matching names in the approval index. It samples different parts of these lists each week. Earlier employers can return. A directory or name match is a lead, and an active board may have no recent openings. A failed refresh can reuse the previous list and retry the next weekday.
5. Check **This week’s employers** to isolate jobs from those boards. **Employers selected for this week** opens the boards even when they have no matching jobs. **One per company** and **Hide tracked companies** keep the list varied. Freshness still uses the 48-hour cutoff. The weekly list changes the employer pool, never the posting date.

### H-1B history

Open **H-1B history** to see recent roles at employers matched to historical approvals. The same checkbox on **All jobs** and **Startups** combines with the source, YC and weekly filters. Use **Last 48h** for the broadest selection. **Clear** on the dedicated tab restores the history requirement and hides known visa warnings. You can uncheck **Hide visa warnings** to inspect them.

The bundle contains 1,905 normalized employer names matched against a [FY2024–26 compilation](data/SOURCES.md). Each matching job shows the source name, approved petition count and last recorded fiscal year. Historical approvals can include people continuing existing employment and related entities. Check the company and ask about the specific role. A name match may be wrong, missing history is inconclusive and a warning can be absent when the feed provides no description. The filter covers employer listings. It does not infer a sponsor from a LinkedIn post or an unverified link.

### Startups

- Open [Startups](http://127.0.0.1:8765/?view=startups) and choose **YC only**. There are 130 fixed startup boards, 90 with YC profile links. Weekly matches can add more. **More YC companies marked as hiring** gives up to 20 other company pages from YC-OSS for manual review. These profiles do not add to job counts. Check dates and identity on the original site.
- The collector uses public Ashby, Greenhouse and Lever postings. It also checks the [official Hacker News API](https://github.com/HackerNews/API) for up to 25 recent [YC job ads](https://news.ycombinator.com/newsfaq.html), stopping at the 48-hour cutoff. The date is the ad date and can differ from the original job opening. **Open post** takes you to the ad or its destination. HN job ads and the monthly **Who is hiring?** thread are different sources.
- **Browse directly** and **More startup boards and referral networks** open manual searches, including YC, Wellfound, VC portfolios, UB alumni and referral sites. These directories are not scanned. Use **Track a job from another site** for a direct HTTPS job URL, company and role. It creates a tracker entry without fetching the page. Sites may require a separate login.
- **Priority** sorts startup jobs by recent posting time, technical role, matched skills and stated experience, with penalties for possible work restrictions and high minimum experience. It also works in **All jobs**. This is a sorting aid. Verify the full requirements, especially location, eligibility and experience. Growth-stage companies are included. An empty YC field means the company has no YC tag here.
- Maintain [the startup list](data/startups.json) with entries such as `"ashby:resend": ["Resend", "resend"]`. Use the public board token and the verified YC company page slug, or an empty string for an untagged company. Run the startup tests and reinstall. Check **Source checks** after the next sweep.

### Application help

**Prepare** shows a suggested résumé type, relevant skills, possible restrictions and public form labels where available. Job Watch does not store a candidate profile, access your ChatGPT account, choose a file from your Mac or upload it. You can keep your background in your own [ChatGPT Project](https://help.openai.com/en/articles/10169521-projects-in-chatgpt). Follow the employer’s rules on AI and form assistance.

#### Write answers

1. Open **Prepare → Open original** to verify the posting. Read the employer's questions. If a Greenhouse preview is available, select **Use question** for a written prompt. Otherwise, paste the exact question. The live form takes precedence.
2. **AI assistance** starts off. Write answers yourself in **Answers for review**, one field per line. Use the exact label followed by a colon and the answer. Turn AI on only when permitted and useful.
3. For ChatGPT, select **Copy Project prompt → Open ChatGPT**. Choose your own Project, paste the prompt and add any missing job requirements. Paste the reviewed answers back. With the question box empty, the prompt can include multiple eligible preview questions. The Mac has no direct access to your Project. No OpenAI API key is used.
4. For optional drafting without ChatGPT, install and open [Ollama for Mac](https://ollama.com/download/mac) and run `ollama pull llama3.2:3b` once. Enter a written question and facts for this draft, then click **Draft with Ollama**. The app uses the local model at `127.0.0.1:11434`. The first model download needs an internet connection and disk space. Skip this installation if you only want manual answers or copy and paste with ChatGPT.
5. Verify every claim and remove unanswered prompts. Enter legal, screening, pay, start date, identity, demographic, work authorization and future sponsorship answers yourself. Turning AI off disables drafting and clears the fact box. Closing **Prepare** clears the temporary inputs. A request already sent may finish. Clipboard history and anything you paste into another app are managed separately.

#### Fill a permitted employer form without AI

The optional **Job Watch Fill** bookmark runs only when you click it on a supported direct employer form. Use it only if the employer permits autofill. It does not run on LinkedIn or Indeed. Use their own application tools there.

1. In the local dashboard, pick a supported Greenhouse, Lever or Ashby listing. Open **Prepare → Fill an employer form without AI**. Show the browser Favorites bar and drag **Job Watch Fill** onto it once. The bookmark contains the helper code only. Replace it after a helper update.
2. Open the original application in its own tab. Click the bookmark. Leave its first prompt blank and press OK to see eligible empty text fields. Copy the labels to **Answers for review**. If the page or browser blocks the bookmark, use the site’s own tools or copy individual answers manually.
3. Enter one reviewed answer per line, for example `First name: Alex`. Remove unused lines. Tick the permission and review checkbox. Choose **Copy approved fields**. This puts plain text for the selected job on the clipboard. Avoid shared devices and clear your clipboard afterward.
4. On the same job form, click the bookmark again. Paste, check the proposed matches and confirm. The helper checks the employer host and job path, and rejects entries after ten minutes. It skips unmatched, ambiguous, existing or unsupported fields. This time limit does not erase clipboard contents.
5. Check the full application, including any answers the site reset. Handle uploads, selectors, consent, tests and verification yourself. Submit on the original site. Wait for confirmation before marking **Yes, applied** in Job Watch. If unsure, check the portal before retrying.

### Review and track

- The first view shows a single opening per distinct employer, newest posted first. Choose **All · rotate employers** to see second and subsequent openings in rounds. Click a company and select All to see every matching role there. **Core software, AI & data** narrows the broader role filter.
- The headline counts filtered, deduplicated jobs and normalized employer names. Subsidiaries, aliases and agencies can distort that estimate. Exact duplicates by ID, URL or normalized company/title/location are combined, so identical titles may hide separate requisitions.
- **Title** means a role keyword match. Only scored watchlist jobs use the model slider. US possible includes ambiguous or remote locations. Experience, technical keywords and sponsorship warnings are heuristic where text is available. The Mac checks up to 75 new US Greenhouse descriptions per pass. No warning does not guarantee sponsorship. Check location, clearance, visa support and date on the employer site.
- **Apply** opens the employer form or original listing. After submitting, return to Job Watch and choose **Yes, applied**. Choose **Not yet** if you only reviewed the listing. For a post, use **Save** and set the stage manually after applying. There is no auto-apply, automatic messaging, file upload or access to your profile. Verify the employer's domain and avoid requests for money or sensitive identity documents from unverified contacts.
- **Save** holds a job for later. **Contact** opens the job record. Verify any listed recruiting inbox against the original ad. The scanner looks for explicit recruiter or hiring manager labels and selected recruiting inboxes when the listing invites questions or applications. A name is a suggestion to verify. The app never guesses an email address. Use **Contact verified on** to record your check. If the company is blank, enter it to enable searches for recruiters, team leads and alumni. Check current team and employment yourself. For a startup, check its company and founders page. Use the original author for a hiring post when appropriate.
- Choose a contact type and record a public profile or professional address. Add a specific project under **Draft a message** and select **Create draft**. Edit before copying or opening an email draft. Record outreach yourself. Confirming an application suggests a reminder five weekdays later. Change or clear **Follow up on** and select **Save record**. The **Follow-up draft** button prepares text for your review. A recorded response or closed stage clears the unchanged reminder. No interview coaching or automatic sending is included. The due count only appears on the dashboard. Weekends are skipped by the preset, holidays are not.
- **Tracker** holds saved jobs and application records after the 48-hour feed expires. **Results by source** counts dated applications, records that reached a reply or later stage, and records that reached a screen or later stage. A contact may reply before you apply. Use **Application ID or confirmation** and **Résumé version used** for a reference number and file label only. Avoid storing sensitive links or documents. Use **Edit & contact** to update a stage and clear or move the next date after following up.
- Your tracker lives in browser storage at the current address. Use the same browser profile and **127.0.0.1** each time. Under **Tracker** use **Export CSV** to make a private backup. **Import CSV** adds missing job IDs without overwriting current entries. Older Job Watch CSV exports also work. Keep CSVs off GitHub because they include notes, messages and contacts. Clearing browser data can erase the tracker.
- Active rows expire after 48 hours, including over weekends. Reload after waking. Discovery requires a date. Legacy watchlist jobs without dates use first discovery. On-screen expiry is checked at refresh. Cached files are replaced on collection. Historical database rows, Git commits, application records and exports are separate and retained. A closed or recently removed role can remain until a successful check or expiry.

### Check whether the workflow is saving time

Try two sessions of 50 minutes each. In each, spend 10 minutes reviewing fresh leads, 30 minutes on applications and 10 minutes on contacts or follow-ups. In **Tracker**, enter the whole day's total in **Total minutes today** and press **Save time**. Saving again replaces that day's entry. Zero clears it. This browser keeps the time log separately from the tracker CSV.

The 30-day summary shows applications, unique known employers, recorded screens, median time from discovery to confirmation where timestamps exist, and minutes per logged day. It compares your day with a 120-minute target. Log all sessions to interpret screens per hour. A screen can arrive days after an application. **Results by source** compares recorded replies or later milestones against dated applications. Once a source has five applications, its reply rate can break ties between equally ranked openings. It cannot initiate new searches, increase spending or submit applications.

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

1. The Mac installation is independent of Pages. To publish the new interface separately, first review and integrate the feature branch with the latest main branch, preserving current job data. The existing Pages source should remain **main → /docs**. The original job data, Telegram secrets and application storage keys are preserved.
2. During the weekday window open **Actions → job watch → Run workflow**, select main, leave tiers at **1 2 3** and run once. This uses your existing Telegram settings. New discovery boards are silent. Scheduled runs use Pacific time, hourly at minute 17 for tier 1, plus tier 2 at 8 am and 2 pm and tier 3 at 8 am. Discovery runs at 8, 11, 2 and 5, subject to GitHub delays.
3. Wait for the green check, then open [Job Watch](https://parameshwaran-aa.github.io/job-watcher/). Check the timestamps. On this Pages domain the dashboard tries the latest raw public JSON on main, with the deployed copies as fallback. GitHub's built-in workflow token does not trigger a branch-based Pages rebuild for each generated commit. Do not publish local leads or credentials.
4. Discovery includes the startup registry and Hacker News ads alongside the existing discovery boards. It reads Greenhouse, Ashby and Lever feeds and the first 100 SmartRecruiters postings per configured employer. The Mac also reads the original Greenhouse, Lever and Ashby boards plus up to 100 [Jobicy](https://jobicy.com/) and 80 [Himalayas](https://himalayas.app/) rows per pass. Check source names and direct links on each listing. Failed feeds retain unexpired rows. Coverage varies and does not represent every employer on those platforms.
5. To add employers, use the existing watchlist workflow or add an entry to `data/boards.json` with provider, public board token and company name. Initial board identifiers were drawn in part from public posting URLs in [SimplifyJobs](https://github.com/SimplifyJobs/New-Grad-Positions), then checked directly with employer feeds. The [added board directory](data/expanded.json) uses [Open Jobs Data](https://github.com/ConorsCode/open-jobs-data/tree/660a2f8e938e64c7c3e4c34f457c6ebdd2c584bf) under its [MIT license](data/open-jobs-data-LICENSE.txt). The selection used the December 22, 2026 successful nonempty board reports, excluded existing names and tokens, and corrected two display names. Job Watch queries those public boards directly on subsequent scans. Employers can move or close their boards.

## Account restrictions

[LinkedIn automation policy](https://www.linkedin.com/help/linkedin/answer/a1341543) and [restriction guidance](https://www.linkedin.com/help/linkedin/answer/a1340522) cover unauthorized software, including browser extensions. Using your normal browser on your Mac does not grant permission. [Indeed terms](https://www.indeed.com/legal) also restrict automated access and applications. No safe polling frequency for a logged-in bot is assumed here.

Job Watch uses public index results and links you open yourself. The helper never submits a form. Never guess work authorization, citizenship, salary or screening answers.

## Developer verification

Run `python3 tests/test_employers.py`, `python3 tests/test_cloud.py`, `python3 tests/test_workflow.py`, `python3 tests/test_startups.py`, `python3 tests/test_sweep.py`, `python3 tests/test_discovery.py` and, after installing the watchlist dependencies, `python3 tests/test_pipeline.py`. These tests send no applications or messages.

For an optional offline browser smoke test with Playwright and Chromium installed, run `python3 tests/dashboard_smoke.py` and `python3 tests/workflow_smoke.py`. They use loopback servers and synthetic results. They check the combined sweep, three tabs, freshness, AI controls, simulated forms, contacts, follow-up, CSV restore and mobile layout. The Mac service has no dependency on Playwright.
