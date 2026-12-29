# heatmap

[![tests](https://github.com/cel-ian/heatmap/actions/workflows/tests.yml/badge.svg)](https://github.com/cel-ian/heatmap/actions/workflows/tests.yml)

A heatmap of all your runs, rides and hikes, with a calendar, personal records and a yearly
recap. **It runs on your computer and your data never leaves it**: no account, no server, no tracking.

Works with **Strava** (automatic hourly sync), **Garmin Connect**, **Apple Health**,
**Samsung Health** and any **GPX / TCX / FIT** file (Coros, Polar, Suunto, Wahoo, Komoot...).

**[Try the live demo](https://cel-ian.github.io/heatmap/)** (nothing to install): two years of a made-up London runner,
on real streets, with races, weekend rides and a few trips abroad.

![The heatmap demo, with made-up data](docs/screenshot.png)

## Features

- **Map**: glow heatmap of every GPS track (brighter = more passes) or plain lines, 3 map styles,
  filters by sport and year, shortcuts to your places, stats panel
- **Calendar**: every activity of the year, with or without GPS
- **Records**: best times from 400 m to the marathon, progress chart, races; GPS glitches are set aside
- **Year in review**: distance, hours, climbing, active days, best month and week, new places and countries
- **Duplicates handled**: the same run recorded by a watch and a phone counts once

## Your data stays yours

- Everything happens on your computer. The map is one file, `heatmap.html`.
- Strava sends your activities **directly to your computer**, through your own Strava API app,
  with **read-only** access that you can revoke any time.
- Only the sports you pick are downloaded. Activities you set to "Only You" on Strava are included
  by default (they are yours too, and stay on your computer); untick it in the setup if you prefer.
- Exports from other apps are read from a folder on your computer, never uploaded.
- The only other connection is the map background (Esri tiles), like any online map.
- Remove everything with one command: `python heatmap.py disconnect`.

Details: [PRIVACY.md](PRIVACY.md). The code is short and open: you can check all of this yourself.

## Install

1. Download the matching ZIP from [GitHub Releases](https://github.com/cel-ian/heatmap/releases) and unzip it.
2. On Windows, right-click the ZIP > **Extract All** and **wait until it has finished** (it can take a few minutes; if Windows says it "cannot access" `Heatmap.exe`, it is most likely still extracting). Put the `Heatmap` folder where you want to keep it, then open `Heatmap.exe` inside. Keep `Heatmap.exe` and the `_internal` folder together: the app needs both. On Mac, drag `Heatmap.app` into Applications. Then open the app. **macOS blocks it the first time: System Settings > Privacy & Security > Open Anyway.**

   Python is included. The setup page opens in your browser and runs only on this computer. The Python ZIP version is still available from the green **Code** button > **Download ZIP**; on that version, run `python heatmap.py setup` with Python 3.10 or newer.
   A welcome page opens in your browser (it runs on your computer only). Pick the apps you use,
   the sports you do, and whether to include activities without GPS (treadmill, pool, gym).
   Only the sports you pick are downloaded. For each app, the page shows the 1 or 2 steps to do:

   | App | What you do once |
   |---|---|
   | Strava | Create your own API app (Strava requires a Strava subscription for this since June 2026): the page walks you through it, with a copy button for each value and a check of your keys. Then click Authorize. After that it syncs every hour by itself. |
   | Strava export | No subscription? Request your archive on strava.com (the setup opens the page) and drop the zip on the setup page. A one-off copy: drop a newer export later, it replaces the old one. |
   | Garmin Connect | Request your data export on garmin.com (the setup opens the page), then drop the zip Garmin emails you on the setup page. |
   | Apple Health | On the iPhone: Health > your picture > Export All Health Data. Drop export.zip on the setup page. |
   | Samsung Health | Settings > Download personal data. Drop the folder on the setup page. |
   | GPX / TCX / FIT files | Drop them on the setup page. |

   The page copies each file into the app's folder on this computer (`add-strava-export/`, `add-garmin/`...), says
   whether it's the right file, and adds it to the map. You can also put files in those folders yourself.
   Files are imported automatically at the next update. Activities already on Strava are not counted twice.
   A new export (Strava, Garmin, Apple, Samsung) replaces the one before: the old one moves to `previous/`,
   and the setup page has a button to switch back. A file that isn't the right export puts the old one back
   by itself. GPX/TCX/FIT files add up instead.
   Garmin `.fit` files work in the desktop app without installing anything.

The setup can update your heatmap every hour in the background (Task Scheduler on Windows,
launchd on macOS, cron on Linux). Packaged apps schedule their own executable.

## Everyday use

On the desktop app, double-click `Heatmap.app` / `Heatmap.exe` to open the setup page again. The app stores data in `~/Library/Application Support/heatmap` on Mac and `%LOCALAPPDATA%\heatmap` on Windows. For the Python ZIP version:

```
python heatmap.py            # open your heatmap
python heatmap.py update     # sync and rebuild now (Windows: double-click update.bat)
python heatmap.py setup      # add another app
python heatmap.py demo       # the demo with made-up data
python heatmap.py disconnect # stop, revoke Strava, delete your data if you want
```

Optional settings: copy `config.example.json` to `config.json` (your places, countries, start view),
and `manual-additions.example.json` to `manual-additions.json` (routes redrawn by hand, pins for
activities without GPS, official race times).

The first Strava sync can take a few hours for a long history: Strava allows 100 requests per
15 minutes and 1000 per day, so the sync pauses at the limit and continues the next hour.

## Sharing

Your `heatmap.html` contains all your GPS tracks, so it shows where you live and train.
**Don't publish it.** Hide your home with Strava's privacy zones, and share the demo to show the app.

## Strava

The map shows the official "Compatible with Strava" logo, as Strava's API rules require. That logo is
Strava's trademark: it is **not** covered by this project's MIT license, and must stay unchanged.
This project uses the Strava API and is not made or endorsed by Strava. Strava's
[API agreement](https://www.strava.com/legal/api) allows this kind of personal use with your own API app:
your data is only shown to you. Anything multi-user (hosting it for other people) needs Strava's approval.
Strava access is read-only unless you set `"mark_races_on_strava": true` in `config.json`.

## For developers

```
python -m unittest discover -s tests
```
The tests run on Windows, macOS and Linux in GitHub Actions, including installing and removing
the real hourly job on each system, and importing a real Garmin watch file.

| File | What it does |
|---|---|
| `heatmap.py` | The command: setup, update, open, demo, disconnect |
| `.github/workflows/release.yml` | Builds and attaches macOS (Apple Silicon and Intel) and Windows releases on version tags |
| `setup.bat`, `update.bat`, `setup.command`, `tools/find-python.bat` | Optional setup scripts for the Python ZIP version |
| `welcome.py`, `welcome.html` | The setup page in your browser (runs on your computer only) |
| `strava_sync.py` | Strava connection, hourly sync, scheduling on Windows/macOS/Linux |
| `build_heatmap.py` | Merges every source, removes duplicates, writes `heatmap.html` |
| `template.html` | The whole app: Leaflet map, calendar, records, year in review |
| `import_garmin.py`, `import_apple_health.py`, `import_samsung.py`, `import_strava_export.py`, `importers_common.py` | Importers for app exports |
| `make_demo_data.py`, `demo_routes.json`, `docs/` | The demo (published with GitHub Pages). Routes computed once on OpenStreetMap data (© OpenStreetMap contributors, ODbL) by `tools/fetch_demo_routes.py` |
| `lib/` | Leaflet 1.9.4, bundled so the page works offline except for map tiles |

## License

Made by [Célian Abid](https://github.com/cel-ian).

MIT, see [LICENSE](LICENSE). Leaflet is BSD-2. Map tiles by Esri.
