# Auto-apply on one Mac

This optional worker starts paused. It uses direct US Lever listings in Job Watch and does not use a ChatGPT subscription, Jobright extension, LinkedIn session, or Tavily credits. The cloud collector can keep finding listings while your Mac is closed. Submitting requires this Mac to be online, awake and logged in.

**Coverage is experimental.** The tests use fictional forms on a local server. No live employer has been used to validate a submission. Only a standard single-page HTML form at the exact matching jobs.lever.co application URL can qualify. Dynamic forms, verification and additional questions may mean zero submissions. NVIDIA Workday, LinkedIn, Indeed, Greenhouse and all other sites remain manual. Check the employer and site rules before approving any board. Leave the feature off if you cannot confirm permission.

## Install and rehearse

1. Update the [Git checkout](CLOUD.md#2-install-once-from-your-mac). Run the following in Terminal. The first command after changing directories installs the Mac dashboard. The second installs a separate Python environment and Playwright Chromium headless shell, then tests a sample submission and a CAPTCHA stop using fictional data on this Mac.

```bash
cd "$HOME/Downloads/job-watcher-git" &&
python3 mac.py install &&
python3 applications.py setup
```

2. Wait for **PASS**. Open [All jobs](http://127.0.0.1:8765/) in your usual Tracker browser. Choose **Boards only** on a weekday if needed. Check Tracker and add any previous applications with their direct Lever links before enabling. Use one Mac and one browser for tracking.
3. List exact board names, locations and titles, then open the private settings file in TextEdit.

```bash
python3 applications.py preview
python3 applications.py edit
```

4. Edit the existing lines, using straight quotes. A board slug is the first part after the domain in a Lever URL. The following fictional example illustrates the format. Replace all example values. Specify your actual experience ceiling. You can reuse one PDF for several exact titles. Store PDFs outside the repository. A file must be 5 MB or smaller. Use local files that the background process can read.

```toml
boards = ["example-company"]
locations = ["Remote US", "Seattle, WA"]
max_years = 4
allow_unknown_sponsorship = false

[contact]
name = "Test Applicant"
email = "test@example.invalid"
phone = "5550100000"

[roles]
"Software Engineer" = "~/Documents/software.pdf"
"Backend Engineer" = "~/Documents/backend.pdf"

[answers]
"How did you hear about us?" = "Company careers page"
```

5. Leave an empty [answers] section if needed. Enter an answer only if the exact wording is safe for every approved job. Avoid guesses about authorization, sponsorship, salary or start dates. Unknown questions stop the form. Labels ignore case, whitespace and trailing required markers. This worker uses the same approved values every time, with no AI. Never put passwords, account tokens, government identifiers or bank details in this file.
6. Save and close the file. Run `python3 applications.py preview` again. This reads the local job list without sending anything. Check every approved combination of board, location and title. These rules apply to future listings even when hidden in dashboard filters. There is no per-job prompt once enabled.
7. Only when ready for **real applications**, reload the dashboard and run `python3 applications.py enable`. The browser syncs tracked Lever IDs. The command checks your files, repeats the local demo and asks you to type `ENABLE`. Press Return without typing to cancel.

## Using it

- The installed background service checks one candidate about every five minutes, weekdays from 8 am to 8 pm Pacific. Terminal and your browser can close. Jobs expire from consideration at 48 hours. The worker favors employers with recorded H-1B history. History and wording matches cannot guarantee sponsorship. The default requires a positive wording match. Warnings, internships and recognized experience floors above your limit are excluded. Missing experience requirements are possible.
- The limit is **five automated attempts per Pacific weekday**, one per board per day. A reservation counts before sending, even if the request fails. Manual submissions are separate. Direct job IDs stay blocked after an attempt. Matching titles and locations on the same board are also blocked for 30 days. Different links, employers or devices can still create duplicates. Pause before applying manually and record the result in Tracker.
- **All jobs → Auto-apply → Activity and manual review** shows the log. A confirmed form receipt adds an Applied entry to Tracker when the dashboard syncs. Review means no submission was reserved. Uncertain means a request may have reached the employer. Check your inbox or the employer portal before trying manually. The worker never retries uncertain applications. A receipt is a page signal and can be wrong.
- Use **Pause applications** or `python3 applications.py pause` at any time. An in-flight request cannot be recalled. Use `python3 applications.py status` to check the count or `python3 applications.py demo` to rehearse. Editing via the command or reinstalling pauses the worker. Changing the rules, PDF bytes or worker code invalidates approval on the next check. Recheck the preview and enable again.
- The rules, approval and journal live under `~/Library/Application Support/JobWatcher/applications`. They are local files with restricted permissions, without separate encryption. Protect the Mac account and backups. Keep the journal to prevent retries. The dashboard syncs Lever identifiers to this Mac and displays confirmations from the journal. Browser notes stay in the browser. No application data goes to the private GitHub collector. When enabled, the approved employer form receives your selected PDF, contact details and approved answers. Each check uses a fresh browser without your saved cookies.
- If settings are rejected, use plain text in TextEdit, remove empty optional fields, and check PDF paths. If file permissions changed, run `chmod 600 "$HOME/Library/Application Support/JobWatcher/applications/rules.toml"`. For no matches, compare preview wording with your exact rules. Avoid widening settings just to hit the daily limit.
