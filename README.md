# heatmap

A private heatmap of all your runs, rides and hikes, built from your own data and kept on
your own computer. One HTML page, no server, no account, no tracking.
Works with Strava (automatic hourly sync), Garmin, Apple Health, Samsung Health and any GPX/TCX/FIT file.

**[Live demo with fake data](https://USERNAME.github.io/heatmap/)** <!-- TODO: real link once published -->

![Screenshot](docs/screenshot.png)
<!-- TODO: screenshot of the demo (fake data), never of your own heatmap -->

## Features

- **Map**: glow heatmap of every GPS track (brighter = more passes) or plain lines, 3 map styles,
  filters by sport and year, "Go to" shortcuts for your places, stats panel
- **Calendar**: every activity of the year, with or without GPS, sized by distance
- **Records**: best times (400 m to marathon), progression chart, races; GPS glitches are set aside
- **Year in review**: km, hours, climbing, active days, best month and week, new places and countries
- **Duplicates handled**: the same run recorded by a watch and a phone counts once
- **Works offline** except for the map background; nothing is sent anywhere but Strava and the map tile server

## Try it

Needs Python 3.9+ (no extra packages for the demo).

```
python build_heatmap.py --demo --open
```
This builds `docs/index.html` with random activities around a demo city and opens it.

## Use it with your own data

### Strava (automatic)
1. Create a free Strava API app at https://www.strava.com/settings/api
   (Category: Visualizer, Website: `http://localhost`, Authorization Callback Domain: `localhost`).
2. Run the setup once:
   ```
   python strava_sync.py --setup
   ```
   (On Windows you can double-click `setup-sync.bat`.) It asks for the Client ID and Secret,
   opens Strava to authorize, keeps the keys in `.env`, schedules an hourly sync
   (Task Scheduler on Windows, launchd on macOS, cron on Linux) and opens your `heatmap.html`.
3. Stop the hourly sync any time: `python strava_sync.py --unschedule`.

The first sync can take a few hours to fetch your whole history: Strava allows 100 requests per
15 minutes and 1000 per day, so the sync pauses at the limit and continues the next hour.

By default the app only **reads** your Strava data. With `"mark_races_on_strava": true` in
`config.json` (then run the setup again), the sync also sets the "Race" flag on your runs that
look like races. That needs write access to your Strava account.

### Other apps (export files)

| App | How to export | Put it in | Then run |
|---|---|---|---|
| Garmin Connect | garmin.com/account/datamanagement > Export Your Data | `add-garmin/` | `pip install fitdecode`, then `python import_garmin.py` |
| Apple Health | Health app > profile picture > Export All Health Data | `add-apple/` | `python import_apple_health.py` |
| Samsung Health | Samsung Health > Settings > Download personal data | `add-samsung/` | `python import_samsung.py` |
| Any GPX / TCX / FIT file (Coros, Polar, Suunto...) | from the app or website | `add-tracks/` | nothing, it's read on every build |

Workouts that are already on Strava are skipped. Then rebuild: `python build_heatmap.py --open`
(or double-click `update-heatmap.bat` on Windows).

### Optional settings
- `config.example.json` -> copy to `config.json`: your places ("Go to" shortcuts), countries, start view.
- `manual-additions.example.json` -> copy to `manual-additions.json`: routes redrawn by hand,
  pins for activities without GPS (e.g. ski days), official race times, duplicate overrides.

## Privacy

Your heatmap shows where you live, train and travel.
- **Hide your home**: use privacy zones in Strava, and don't share screenshots zoomed in on your street.
- **Never publish your `heatmap.html`**: it contains all your GPS tracks. Share the demo instead.
- Your data and keys (`.env`, `tracks-*.json`, `import-*.json`, `samsung.json`, `config.json`,
  `manual-additions.json`, `heatmap.html`, `sync.log`, the `add-*/` folders) are in `.gitignore`. Keep it that way.

## Strava API terms

This project uses the Strava API but is not made or endorsed by Strava. Strava's API agreement
allows this kind of personal, single-user use with your own API app. Anything multi-user
(hosting it for other people, a public service) needs Strava's review and approval.
Check the current terms: https://www.strava.com/legal/api

## Files

| File | What it does |
|---|---|
| `strava_sync.py` | Setup, hourly sync with the Strava API, scheduling on Windows/macOS/Linux |
| `build_heatmap.py` | Merges every source, removes duplicates, writes `heatmap.html` from `template.html` |
| `template.html` | The whole app: Leaflet map, calendar, records, year in review |
| `import_garmin.py`, `import_apple_health.py`, `import_samsung.py` | Importers for app exports |
| `importers_common.py` | Shared code for the importers |
| `make_demo_data.py` | Fake data for the demo |
| `docs/` | The live demo (GitHub Pages) |
| `lib/` | Leaflet 1.9.4, bundled so the page works offline except for map tiles |
| `app-logo.svg`, `heatmap-pin.ico` | App icons (e.g. for a desktop shortcut to `heatmap.html`) |

## License

MIT (see `LICENSE`). Leaflet is BSD-2. Map tiles by Esri (attribution in the page).
