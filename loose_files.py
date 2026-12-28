"""Reads the single activity files in add-tracks/ (.gpx, .tcx, .fit, also .gz) for build_heatmap.py:
map line, start, duration, sport and best times, so they count like any other activity.
"""
import glob, gzip, os, re
from datetime import timezone

import app_paths
import build_heatmap as b
import import_garmin, importers_common as c

EXT = re.compile(r"\.(gpx|tcx|fit)(\.gz)?$", re.I)
TIME = re.compile(rb"<(?:\w+:)?(?:time|Time)>\s*(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?)")
CACHE = "tracks-files-cache.json"    # files already read: the hourly update doesn't read them all again
VERSION = 1                          # change it when the entries below change


def entry(pts, start=None, secs=0, sport="", km=0, elev=0, hr=None, name=None, date="", samples=None):
    raw = {"9": "Run", "1": "Ride"}.get(sport or "", sport or "")     # old Strava GPX exports use numbers
    raw = "" if raw.lower() in ("other", "generic") else raw
    known = bool(raw)
    sport = raw.replace("_", " ").title().replace(" ", "") if raw.islower() else raw
    sport = sport or c.guess_sport(pts, secs)
    e = {"name": name, "start": start.strftime("%Y-%m-%dT%H:%M:%S") if start else "", "date": date or "",
         "sport": sport, "sport_known": known, "km": round(km or b.km(pts), 2), "secs": round(max(0, secs or 0)),
         "elev": round(elev or 0), "hr": hr and round(hr, 1), "track_km": b.km(pts),
         "polyline": b.encode_polyline(b.thin(pts)) if len(pts) >= 2 else ""}
    if b.calendar_sport(sport) == "Run" and samples: e["efforts"] = c.best_efforts(samples)
    return e


def read(path):
    """Activities in one file: usually one, several for a multisport .fit, none when it isn't an activity."""
    with open(path, "rb") as f: data = f.read()
    if path.lower().endswith(".gz"): data = gzip.decompress(data)
    if ".fit" in path.lower()[-7:]:
        info = import_garmin.read_fit(data)
        if not info:                      # no summary in the file (recording cut off): the line only
            pts, when, _, sport = b.read_fit(path)
            return [entry(pts, sport=sport, date=when)] if len(pts) >= 2 else []
        out = []
        for x in info["legs"]:
            start = x["start"]
            if start == x["utc"]:         # the file doesn't say its time zone: this computer's
                start = x["utc"].replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
            out.append(entry(x["pts"], start, x["secs"], x["sport"], x["km"], x["elev"], x["hr"], samples=x["samples"]))
        return out
    data = data.strip()
    pts, when, name, sport = b.read_xml_track(data)
    if len(pts) < 2: return []
    # times of the points only: the time in the file's header can be the day it was exported
    first = re.search(rb"<(?:\w+:)?(?:trkpt|Trackpoint)\b", data)
    times = [b.local_time(t.decode()) for t in TIME.findall(data, first.start())] if first else []
    if not times: return [entry(pts, sport=sport, name=name, date=when)]      # a planned route, not an activity
    return [entry(pts, times[0], (times[-1] - times[0]).total_seconds(), sport, name=name, samples=c.xml_samples(data))]


def read_all(folder, data_dir):
    """([(file name without extension, activity)], [files left out, with the reason])."""
    cache_path = os.path.join(data_dir, CACHE)
    try: old = app_paths.load_json(cache_path, {})
    except ValueError: old = {}
    old = old.get("files", {}) if old.get("version") == VERSION else {}
    new, out, skipped = {}, [], []
    # .fit first: it knows the watch's time zone, so it wins over a .gpx of the same activity
    paths = [p for p in glob.glob(os.path.join(folder, "**", "*"), recursive=True) if EXT.search(p) and os.path.isfile(p) and not c.junk(p)]
    for path in sorted(paths, key=lambda p: (".fit" not in p.lower()[-7:], p)):
        rel, st = os.path.relpath(path, folder), os.stat(path)
        stamp = [st.st_size, st.st_mtime_ns]
        found = old.get(rel)
        if not found or found["stamp"] != stamp:
            try: found = {"stamp": stamp, "activities": read(path)}
            except ImportError: skipped.append(rel + " (needs: pip install fitdecode)"); continue
            except Exception as e: skipped.append(f"{rel} ({e.__class__.__name__})"); continue
        new[rel] = found
        if not found["activities"]: skipped.append(rel + " (no GPS)")
        out += [(EXT.sub("", os.path.basename(path)), a) for a in found["activities"]]
    if new != old: app_paths.save_json(cache_path, {"version": VERSION, "files": new})
    return out, skipped
