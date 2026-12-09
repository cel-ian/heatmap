# Plan: public heatmap app

Goal: a public, open-source app inspired by the author's private heatmap
(left untouched). Portfolio project. Claude Code builds; the author reviews.

## Decisions (2026-12-09)
- Name: "heatmap" (no "Strava" in the app name: Strava's brand rules forbid it). Repo folder may be renamed later.
- UI language: English only.
- Platforms: Windows, Mac, Linux (one Python setup command; hourly sync via Task Scheduler / cron / launchd).
- Features: map + Strava sync, calendar + yearly recap, records + progression.
- Imports: Garmin Connect export, Apple Health export, Samsung Health export, generic GPX/TCX/FIT files.
- Live demo with fake data on GitHub Pages (folder `docs/`).
- License: MIT.
- Work locally only: commits OK, no push until the author says so.
- Commit email for this repo: GitHub noreply (repo-only setting). Before pushing, swap in the exact
  `ID+username@users.noreply.github.com` from github.com/settings/emails.

## Status
- [x] Data-free copy, config for places, opt-in Strava write, fake-data demo
- [x] English UI, name "heatmap" in the app and README
- [x] Cross-platform setup (Windows tested; macOS launchd and Linux cron written, not tested)
- [x] Garmin / Apple Health importers (tested on small fake exports only; real exports not tested)
- [x] GitHub Pages demo in docs/ (built with `python build_heatmap.py --demo`)
- [x] Map tile attribution shown (required by Esri)

## Before publishing
- [ ] Test the importers on a real Garmin export and a real Apple Health export
- [ ] Screenshot of the demo -> docs/screenshot.png
- [ ] Rename the repo folder / GitHub repo to "heatmap"; fix the demo link in the README
- [ ] Swap the commit email for the exact noreply address (ID+username@users.noreply.github.com)
- [ ] Enable GitHub Pages: Settings > Pages > branch main, folder /docs
