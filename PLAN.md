# Plan: public heatmap app

Goal: a public, open-source app inspired by the author's private heatmap
(left untouched). Portfolio project. Claude Code builds; the author reviews.

## Decisions (2026-12-09)
- Name: "heatmap" (no "Strava" in the app name: Strava's brand rules forbid it). Repo folder may be renamed later.
- UI language: English only.
- Platforms: Windows, Mac, Linux (one Python setup command; hourly sync via Task Scheduler / cron / launchd).
- Features: map + Strava sync, calendar + yearly recap, records + progression.
- Imports: Garmin Connect export, Apple Health export, Samsung Health export, generic GPX/TCX/FIT files.
- Live demo on GitHub Pages (folder `docs/`): a made-up London runner on real OSM routes, races, trips.
- First run: a welcome page in the browser (apps, 6 sport groups, activities without GPS, Strava "Only You"
  included by default, hourly updates). Unticked sports are never downloaded.
- License: MIT.
- GitHub repo cel-ian/heatmap (created 2026-12-09, private so CI could test Mac/Linux). Public since 2026-12-10.
- Commit email for this repo: GitHub noreply (repo-only setting).
- Author: Célian Abid (named in LICENSE and README, for the portfolio).
- Audience: anyone, friends first; must not feel technical. v1 needs Python; v2 = ready-to-run app (Heatmap.exe, Mac app) built by CI.
- Strava: each user creates their own API app, with a guided step (no shared key).
- After publishing: issues and pull requests open; no promise of support.
- App logo: crossing routes (chosen 2026-12-09).
- Mac (2026-12-10, ~half the audience): free unsigned app built by CI (Python included), Windows .exe from the same
  build, both in GitHub Releases. No Apple Developer account (99 $/yr) for now; users click "Open Anyway" once.

## Status (2026-12-09)
- [x] Data-free copy, English UI, name "heatmap", MIT license
- [x] `heatmap.py` setup wizard: pick your apps; exports dropped in a folder are imported automatically
- [x] Strava: read-only by default, "Only You" activities included unless unticked, `disconnect` revokes access and deletes data
- [x] Importers checked on real public files: Apple Watch export (incl. Apple's broken XML header),
      Garmin watch FIT files (values match the FIT SDK), Garmin export layout and units (cm, ms) from research
- [x] Scheduling: simulated tests for Windows/macOS/Linux pass; CI workflow tests the real job on all 3
- [x] Privacy: badge + explanation in the app, PRIVACY.md, SECURITY.md, CONTRIBUTING.md, issue template
- [x] Demo in docs/ + screenshot (London persona, 2026-12-09)
- [x] Welcome page (welcome.py/html), sports + no-GPS filter in sync, importers and build
- [x] Garmin re-tested on 16 real files (FIT/TCX/GPX, 9 devices incl. Zwift, Coros, Wahoo, Apple Watch TCX);
      fixed: virtual rides, empty local time, "Biking", files without a sport, imported sport lost without Strava
- [x] gitleaks: no secrets in code or history; also runs in CI
- [x] Garmin multisport FIT (triathlon) split into legs; same activity as .fit and .tcx counted once
- [x] Official "Compatible with Strava" logo on the map (Strava's trademark, not MIT)
- [x] Install walk-through from the GitHub-style ZIP; fixed: exports dropped late were not on the map
- [x] CI (2026-12-09): Ubuntu, Windows and macOS (3.13) pass
- [x] Guided setup (2026-12-10): setup.bat / update.bat / setup.command find Python (Store stub ignored) and offer
      to install it; Strava wizard in the welcome page (4 screens, illustrations, copy buttons, format check,
      live key check against Strava). Walked through from the ZIP with fake keys.

## Not verified yet
- A real full Garmin bulk export: tested on a full-layout export built from 22 real public watch files;
  only summarizedActivities.json is synthetic (format from community parsers). Recent (iOS 17+) Apple export not seen.
- Strava revoke endpoint (`/oauth/revoke`): written from Strava's docs, not tried with a real account.
- Guided setup: the real Python install (winget, python.org) was not run; `setup.command` never ran on a real Mac
  (only `bash -n`, also in CI). Key check with *correct* keys: assumed (wrong ID / wrong secret replies seen live).

## Strava API changes found on 2026-12-10 (official FAQ + changelog)
- Since June 2026 a **paid Strava subscription is required** to create or keep an API app (Standard tier, no extra fee).
  The people who only click Authorize on someone's app don't need one (Strava developer support on the forum; the
  API Policy wording leaves room for doubt). So "each user creates their own free key" no longer works for non-subscribers.
- An app starts at 1 athlete; its owner can raise it to 10 in the API settings without review (friends and family).
- New API address `https://api-v3.strava.com` from 2027-01-04; the old one keeps working, no end date. Not live yet
  (does not resolve on 2026-12-10), path unclear: switch after it is live and documented.
- `/oauth/deauthorize` retires 2027-06-01; `/oauth/revoke` needs client_id + client_secret + token (fixed in disconnect).
- Decided 2026-12-10: keep each user's own API app (needs a subscription) and add a one-off **Strava export**
  import for people without one (import_strava_export.py; English and French activities.csv; files linked through
  the Filename column). Sync never wipes the map if Strava answers with nothing; refused access says why.
- 2026-12-10: setup page takes files by drag and drop (checks each one, then rebuilds), plainer layout and copy,
  nothing ticked by default; heatmap fixes: day-only track dates (12-week chart), start view, hidden empty places/countries,
  Records text for export-only users, phone layout. Not verified: a real drag from Explorer/Finder (only scripted).
- 2026-12-10 (ea3673d): best times computed from activity files (Codex), GPS jumps filtered; on the author's
  real export they match Strava's within 1-12 s. Several Strava exports in one folder: all read, newest wins.
  The author re-ran the full setup with the new ZIP. CI #18 green (gitleaks, Windows, Linux, macOS 3.10 + 3.13).
- 2026-12-10: a new full export replaces the old one (old one kept in previous/, 'Use <file> instead' button,
  a wrong file restores the old one). add-strava-export/ and previous/ added to .gitignore (were missing).
- Real export checked (French, 2026-12-10): dates, sports and distances read; activities deleted on Strava after the
  export are skipped (sync's all_ids). Some start times differ from Strava's by 1-2 h: uploads from other apps whose
  files carry no time zone (the export can't tell us which one).
- Not verified: other CSV languages than EN/FR,
  what Strava really answers once a subscription ends (we handle 401/402/403 and an empty list).

## Before publishing: guided setup for non-technical friends (decided 2026-12-09)
The app must guide people itself, interactively, free, simple and professional-looking; not a document.
1. Python missing: double-clicking setup (Windows `setup.bat`, Mac a `.command` file) detects it,
   explains in one sentence, and offers to install it for them (Windows: `winget`, user scope, free;
   Mac: python.org installer), then continues the setup by itself.
2. Strava step as a wizard in the welcome page: one small step per screen, an illustration of
   Strava's API page with where to click, a copy button for each value to type
   (name, website, callback domain `localhost`), checks the pasted Client ID / Secret format,
   tests the keys right away and explains any error in plain words.
3. Then the author tests the GitHub-style ZIP himself (in his heatmap-test folder), we fix what he finds, then publish. Done 2026-12-10: works.

## Publishing steps (done 2026-12-10)
- [x] 1. Settings > General > Danger zone > Change visibility > Public (same repo: history checked clean 2026-12-09).
- [x] 2. The author clicks; Claude guides.
- [x] 3. Settings > Pages: Deploy from a branch, `main`, folder `/docs`. Demo live: https://cel-ian.github.io/heatmap/
- [x] 4. Settings > Code security: Dependabot alerts (+ dependency graph), secret scanning + push protection,
   private vulnerability reporting.
- [x] 5. Settings > Rules: ruleset "protect main" (active, default branch): no force-push, no deletion.
- [x] 6. About box: description, topics (heatmap, strava, garmin, running, cycling, leaflet, python), demo link.
- [x] 7. Check the Actions tab: run #19 on 9d5f7f7 green on Windows, macOS and Linux.
- [x] 8. Close Dependabot PRs #1 and #2 (already done by hand: actions v7).
- [x] 9. CodeQL default setup on (2026-12-10): scans Python and GitHub Actions on each push and weekly.
  Alert #2 (Strava keys stored in clear in .env) dismissed as "Won't fix" on 2026-12-16: by design, local and owner-only.

## What's left (2026-12-16)
Done and live: Mac + Windows app built by CI (PR #3), step-by-step setup page, records progression chart and
Windows fixes (PR #4). Demo checked online on 2026-12-15.
Beta `v1.0.0-beta.2` published 2026-12-15 as a pre-release with the 3 ZIPs (PR #5 + release job fix b57fddc).
A tag with a dash (`v1.0.0-beta.N`) makes a pre-release; a plain tag (`v1.0.0`) makes the real release.
0. (2026-12-29) Publish `v1.0.0-beta.4`. Fixed since beta.3, with tests (tests/test_loose_files.py):
   - files in add-tracks/: the same activity from another source showed up twice; with a Strava sync they were missing from the
     calendar, records and year in review; `5.3km.gpx` and `5.8km.gpx` overwrote each other; swims became "Other";
   - one damaged zip inside a Garmin export stopped the whole import;
   - a computer that stopped while saving could leave a cut-off data file, and every later update failed: files are now saved
     in one go, and the Strava data has a second copy (`tracks-synced.json.bak`).
   - heart rate is no longer saved (nothing used it); values saved by older versions are erased at the next update.
   Done: `v1.0.0-beta.3` published 2026-12-28. In beta.2 the downloadable app never imported exports (Strava, Garmin, Apple,
   Samsung): importers looked next to the code, not in the data folder. Fixed, with a packaged-layout test (tests/test_packaged.py)
   and a check in `--selftest`. Also fixed: an activity name containing `</script>` broke the map.
   Files already dropped into beta.2 are imported on the first update. The Mac test must use the newest beta.
   - (2026-12-29, for beta.5) Microsoft Defender flagged beta.4's `Heatmap.exe` as `Trojan:Win32/Wacatac.B!ml` and quarantined it.
     False alarm: its launcher code is identical to the official PyInstaller 6.22.3 one, and the other parts match beta.3 except our own
     code and build metadata. The Windows zip is now a normal folder (`Heatmap.exe` + `_internal`), with a launcher compiled in CI,
     an icon and version details. A new build can be flagged again (the app isn't signed): scan the published zip after each release
     and again a few hours later; report a false alarm at https://www.microsoft.com/en-us/wdsi/filesubmission.
   - (2026-12-29, for the next version) Opening `Heatmap.exe` while Windows is still extracting gives "Windows cannot access the specified
     device, path or file". The order of files in the ZIP doesn't help (tested: Explorer ignores it), so the README and the release page
     say to wait. The release page had no text before; the workflow now adds the install steps.
1. A real test on a Mac (blocks the release): the app has never run on a real Mac (only CI).
   Ask a friend with a Mac (message sent by the author, using the newest beta on the Releases page);
   check the "Open Anyway" step, the setup page and the hourly sync.
2. Release v1.0.0 after that test: fix what the tester found, then tag `v1.0.0` on `main`; the release workflow
   builds the 3 ZIPs and publishes them as the latest release.
3. Still not verified with a real account or file (see "Not verified yet"): full Garmin bulk export,
   recent Apple Health export, Strava `/oauth/revoke`, correct-key check, CSV languages other than EN/FR,
   what Strava answers after a subscription ends, a real drag and drop from Explorer/Finder.
4. Strava's new API address (`api-v3.strava.com`, from 2027-01-04): switch once it is live and documented.
   `/oauth/deauthorize` retires 2027-06-01 (we already use `/oauth/revoke`).
5. Watch the repo: CodeQL and Dependabot alerts, issues and pull requests from users (no promise of support).
   Open: CodeQL alert #2 (Strava keys stored in clear in `.env`): on purpose, file is owner-only; the author dismisses it as "Won't fix".
6. Later, only if needed: signed Mac app (Apple Developer, 99 $/yr) to remove the "Open Anyway" step.

## Setup page, one question per screen (2026-12-10, merged in PR #4)
- [x] Screens: apps -> sports -> activities without GPS -> hourly update -> Strava (only if picked) -> add files + map.
  Big tiles, progress bar, Back, "Continue" (no "Save": answers are stored after the last question).
  Yes/no questions move on by themselves. First time: nothing pre-picked. Tested in the browser (files path and Strava screen).
- [x] Records: click a distance to unfold its progression chart under the row (1 point per run, line breaks after
  1 month without one, fastest at the top, 3 months / 6 months / 1 year / 5 years / Max; record-at-the-time dots in orange).
  Replaces the separate Progress card. Checked on the demo (5 km Max, 10 km 1 year); docs/ demo rebuilt.
- [x] Windows fixes (merged in PR #4): Windows now reserves the setup port exclusively, so a second launch opens the existing
  setup page; an app launched from Windows' temporary ZIP folder shows an unzip warning and does not schedule an hourly
  task. README now tells Windows users to extract the ZIP first.
