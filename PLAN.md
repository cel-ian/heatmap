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
- Private GitHub repo cel-ian/heatmap (created 2026-12-09) so CI can test Mac/Linux. Stays private until the author says so.
- Commit email for this repo: GitHub noreply (repo-only setting). Before pushing, swap in the exact
  `ID+username@users.noreply.github.com` from github.com/settings/emails.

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

## Not verified yet
- A real full Garmin bulk export and a recent (iOS 17+) Apple export: only samples and documented formats.
- Real launchd/cron runs: they happen in CI after the first push.
- Strava revoke endpoint (`/oauth/revoke`): written from Strava's docs, not tried with a real account.

## Publishing steps (when the author says go)
1. Create an empty **public** repo `heatmap` on GitHub (no README, no license: they're here already).
2. `git remote add origin https://github.com/cel-ian/heatmap.git` then `git push -u origin main`.
3. Settings > Pages: Deploy from a branch, `main`, folder `/docs`. Demo: https://cel-ian.github.io/heatmap/
4. Settings > Code security: turn on Dependabot alerts, secret scanning + push protection,
   private vulnerability reporting.
5. Settings > Rules: protect `main` against force-push and deletion.
6. About box: description, topics (heatmap, strava, garmin, running, cycling, leaflet, python), demo link.
7. Check the Actions tab: the tests must be green on Windows, macOS and Linux.
8. Optional: official "Compatible with Strava" logo (Strava brand guidelines) instead of the text mark.
