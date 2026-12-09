# Strava heatmap (local, private)

A personal heatmap of all your runs, rides and hikes, built from your own Strava data
and kept on your own computer. One HTML page, no server, no account, no tracking.

![Screenshot](docs/screenshot.png)
<!-- TODO: add a screenshot of heatmap-demo.html (fake data), never of your own heatmap -->

**Features**
- Glow heatmap of every GPS track (brighter = more passes), or plain lines; 3 map backgrounds
- Filters by sport and year, "go to" chips for your places, stats panel
- Calendar of every activity (with or without GPS), personal records with a progression chart, yearly recap
- Hourly sync with Strava's free API (no Strava premium needed)
- Smart duplicate handling (watch + phone recording the same run)
- Extra sources: GPX/TCX/FIT files, Samsung Health export, hand-drawn tracks and pins
- The UI is in French for now

## Try the demo (fake data)

Needs Python 3.9+ (no extra packages).

```
python build_heatmap.py --demo
python -m http.server 8000
```
Then open http://localhost:8000/heatmap-demo.html. The demo data is random, around a demo city.
(Opening the HTML file directly also works in most browsers.)

## Use it with your own Strava data

1. **Create a free Strava API app** at https://www.strava.com/settings/api
   - Category: Visualizer, Website: `http://localhost`, Authorization Callback Domain: `localhost`
2. **Connect and schedule the sync** (Windows): double-click `setup-sync.bat`.
   It asks for the Client ID and Secret, opens Strava to authorize, saves the keys in `.env`,
   creates an hourly Windows scheduled task, and builds `heatmap.html`.
   On Mac/Linux: run `python strava_sync.py --setup` once (the scheduling step is Windows-only:
   use cron to run `python strava_sync.py` every hour).
3. **Rebuild any time**: double-click `update-heatmap.bat` (or `python build_heatmap.py`).
4. **Optional**
   - `config.example.json` -> copy to `config.json`: your places ("Aller à" chips), countries, start view.
   - `manual-additions.example.json` -> copy to `manual-additions.json`: hand-made tracks, pins, races, duplicate overrides.
   - Drop `.gpx`, `.tcx` or `.fit` files in `add-tracks/` (`.fit` needs `pip install fitdecode`).
   - Samsung Health: put the export folder in `add-samsung/`, run `python import_samsung.py`.

The first sync may take several hours to fetch your whole history: Strava allows 100 requests
per 15 minutes and 1000 per day, so the sync stops at the limit and continues the next hour.

By default the app only **reads** your Strava data. Setting `"mark_races_on_strava": true`
in `config.json` (then running setup again) lets the sync set the "Race" flag on your runs
that look like races; that needs write access to your Strava account.

## Privacy

Your heatmap shows where you live, train and travel. So:
- **Hide your home.** Use Strava's privacy zones, and don't share screenshots zoomed in on your street.
- **Never publish your `heatmap.html`**: it embeds all your GPS tracks. Share the demo instead.
- Your data files (`tracks-*.json`, `samsung.json`, `manual-additions.json`, `config.json`,
  `heatmap.html`, `sync.log`) and your keys (`.env`) are in `.gitignore`. Keep it that way.
- Nothing is sent anywhere except to Strava (sync) and to the map tile server (map background).

## Strava API terms

Strava's API agreement allows this kind of personal, single-user use with your own API app.
Anything multi-user (hosting it for other people, a public service) needs Strava's approval
and a review of your app. Check the current terms: https://www.strava.com/legal/api

## Files

| File | What it does |
|---|---|
| `strava_sync.py` | Pulls activities, GPS tracks and best efforts from the Strava API, then rebuilds the page |
| `build_heatmap.py` | Merges all sources, removes duplicates, writes `heatmap.html` from `template.html` |
| `template.html` | The whole app (Leaflet map, calendar, records, recap) |
| `import_samsung.py` | Converts a Samsung Health export into `samsung.json` |
| `make_demo_data.py` | Fake data for the demo |
| `app-logo.svg`, `heatmap-pin.ico` | App icons (e.g. for a desktop shortcut to `heatmap.html`) |
| `lib/` | Leaflet 1.9.4 (BSD-2), bundled so the page works offline except for map tiles |

## License

MIT (see `LICENSE`). Leaflet is BSD-2. Map tiles: Esri (see the attribution in the page).
