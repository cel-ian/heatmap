# Privacy

**Short version: your data stays on your computer. Nobody else, including the author of this project, ever sees it.**

## What the app does with your data
- It reads your activities from the apps you choose:
  - **Strava**: through your *own* Strava API app, with **read-only** access (unless you turn on
    the optional "mark races" feature). Your keys are saved only in the `.env` file on your computer.
  - **Garmin, Apple Health, Samsung Health, GPX/TCX/FIT files**: from the export files you drop in the
    `add-...` folders. They are read on your computer and never uploaded.
- Heart rate is never saved: files that contain it are read, but the value is left out.
- Only the sports you pick in the setup are downloaded or imported; the rest is never stored.
  Strava activities set to "Only You" are included unless you untick it: they stay on your computer like the rest.
- The setup page (`python heatmap.py setup`) is served by a small program on your computer
  (`http://localhost:8766`), reachable only from this computer, and it closes when you finish.
- It builds one file, `heatmap.html`, on your computer, and opens it in your browser.

## What it never does
- No account, no server, no database somewhere else, no analytics, no tracking, no ads.
- It never sends your activities, location, keys or files to the author or to any third party.
- It never changes your Strava account, unless you turn on `mark_races_on_strava` yourself.

## What goes over the internet
| To | What | Why |
|---|---|---|
| Strava (strava.com) | your own API keys; Strava sends back your activities | to sync your activities, only if you connect Strava |
| Esri map server (arcgisonline.com) | which map area you are looking at | to draw the map background, like any online map |

That's all. You can check it yourself: the code is short and open source.

## Remove everything
```
python heatmap.py disconnect
```
This stops the hourly update, revokes the app's access on Strava, deletes your saved keys, and offers
to delete all your data files. You can also revoke access yourself in Strava > Settings > My Apps,
and delete the whole folder.

## Sharing your heatmap
Your `heatmap.html` contains all your GPS tracks, so it shows where you live and train.
Don't publish it. To show the app to someone, share the demo, which uses made-up data.
