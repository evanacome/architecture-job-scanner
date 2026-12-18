# Architecture job scanner

[Open the live dashboard](https://evanacome.github.io/architecture-job-scanner/) · [Run or check a scan](https://github.com/evanacome/architecture-job-scanner/actions/workflows/scan.yml)

The scanner checks architecture and computational design jobs across mainland China, Hong Kong, major US cities including Charlotte, Seoul and Japan. It looks at selected firm boards and specific listings. The Sources panel lists coverage, failed checks and recent removals.

## Reading the dashboard

- **All jobs** opens by default with full-time leads first, including jobs that require verification. Older or undated jobs have their own section. The HTML includes real job links even if the interactive dashboard cannot start.
- **Recent** shows postings up to 30 days old. The first 14 days rank highest. An approaching deadline adds weight, and an edit to an existing listing does not restart the clock. A dated opening is evidence of recent recruiting, but it cannot confirm interviews or a future start date.
- **Hiring signals** narrows the recent list to a published application deadline within 14 days or explicit current hiring, interviewing or application review language. Talent pools and expressions of interest are screened out. The scanner retains original dates for known listing IDs through gaps of up to 180 days.
- **Pay matches** requires a published annual base starting at USD 50,000 or more. USD 60,000 and above is preferred. The filter uses the lower bound and excludes bonuses. **Verify first** flags other leads with unanswered questions. Both tabs cover all dates.
- **Older / undated** contains remaining older and undated leads. Failed checks are kept separate. Reopen the original source before applying.
- **Path to hire** only includes paid summer 2027 placements with an explicit possible full-time offer or conversion process. Check the exact conditions with the employer.
- **Computational roles** highlights jobs focused on computation. The broader filter includes tool mentions. Basic Revit or Rhino use alone does not qualify.
- **Saved** and personal notes are stored in the current browser. Export filtered results to CSV to keep a copy before postings disappear. A CSV can contain private notes. The website does not submit applications.

## Refresh and operations

GitHub Actions requests a full scan every day at 8 AM in America/New_York, including weekends. The scheduler can queue runs. The scan timestamp and Sources panel show the actual results. The page checks for new data when it becomes visible and every 15 minutes while open.

**Refresh** requests a new GitHub Actions scan on the configured Windows PC. Allow local network access for this site if prompted. The helper listens only on loopback, accepts a fixed action from the published origin, and uses the signed-in user's Git credential manager. The browser receives a public run number. Repeated requests inside 90 seconds share a run. The site keeps the previous listings visible while it waits for the matching deployment. A running scan can resume in the same tab after a reload.

Without the helper, Refresh queries up to eight public employer feeds from the browser and loads the latest published data for other sources. The page identifies this limited check. New discoveries are provisional, remain in the current tab and require verification. If the helper is installed but the browser cannot reach it from Pages, choose **Open full scanner on this PC**. The helper serves a local copy with the same job data and its own browser storage. A repository maintainer can also request a full scan from **Actions → Daily architecture scan → Run workflow**.

Only the HTML and job data deploy to Pages. Scheduled and manually requested runs check the live sources. Code pushes rebuild the dashboard from the reviewed snapshot without requesting employer feeds again. A validated snapshot of public listings is retained in the repository for comparison and recovery. A failed build leaves the previous deployment available. Partial source failures are reported in the dashboard. The scanner uses posted metadata and text rules, which can miss dynamic listings, alternative titles, pay information or positions without reliable dates.

## Local development

Python 3.10 or later is sufficient. No third-party packages or job board credentials are required.

```sh
python -m unittest -v test_rules
python build.py --snapshot
python -m http.server 8000 --directory site
```

Run `python build.py --daily --fresh` to reproduce the scheduled check. All boards are requested live. Newly discovered roles and recent full-time details get priority. On Workday, unchanged postings over 30 days old and screened-out placements have their details checked on a weekly rotation. Only the same requisition, title, location and path qualify for reuse. The last detail date is preserved. Omit `--daily` to request every detail again.

Keep personal information out of the public files. Edit supplemental listings in `scanner/sources.json` and feed adapters in `scanner/scan.py`. Use the first employer posting date and recheck the source for deadlines, salary, sponsorship and eligibility.
