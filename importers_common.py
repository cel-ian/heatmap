"""Shared helpers for the import_*.py scripts (Garmin, Apple Health, Samsung Health).

Every importer writes a JSON file {"meta": {...}, "tracks": {...}} that build_heatmap.py
merges with the Strava data. Strava always wins: a workout that overlaps a Strava
activity in time is skipped.
"""
import functools, json, os
from datetime import datetime, timedelta

import build_heatmap as b

HERE = os.path.dirname(os.path.abspath(__file__))


def junk(name):
    """Hidden files a Mac adds to zips (__MACOSX/, ._name): not real data."""
    parts = name.replace("\\", "/").split("/")
    return "__MACOSX" in parts or parts[-1].startswith("._")


def guess_sport(pts, secs):
    """For files that don't say their sport: guess it from the average speed."""
    if len(pts) < 2 or not secs: return "Other"
    kmh = b.km(pts) / (secs / 3600)
    return "Hike" if kmh < 6.5 else "Run" if kmh < 16 else "Ride"


def strava_spans():
    """(start, end) of every synced Strava activity, to skip workouts that are already there."""
    path = os.path.join(HERE, "tracks-synced.json")
    meta = (json.load(open(path, encoding="utf-8")).get("meta") or {}) if os.path.exists(path) else {}
    spans = []
    for v in meta.values():
        try: t0 = datetime.fromisoformat(v["start"][:19])
        except (KeyError, ValueError): continue
        spans.append((t0, t0 + timedelta(seconds=v.get("elapsed") or v.get("moving") or 0)))
    return spans


def overlaps(start, secs, spans):
    end = start + timedelta(seconds=secs)
    return any(min(end, e) - max(start, s) > timedelta(0) for s, e in spans)


@functools.lru_cache()
def _config(here, mtime):
    return b.load_config(here)


def config(here):
    """config.json, read again only when it changes (the setup page can change it while running)."""
    p = os.path.join(here, "config.json")
    return _config(here, os.path.getmtime(p) if os.path.exists(p) else 0)


def add(out, aid, name, sport, start, km, secs, pts=(), elev=0, hr=None, source=""):
    """Add one workout. start: local datetime; km: distance; secs: duration; pts: [(lat, lng), ...]."""
    gps = len(pts) >= 2
    if not b.wanted(sport, gps, config(HERE)): return     # a sport the user didn't pick: not stored
    if gps and not km: km = b.km(pts)
    out["meta"][aid] = {"name": name, "start": start.strftime("%Y-%m-%dT%H:%M:%S"), "sport": sport,
                        "km": round(km or 0, 2), "moving": round(secs or 0), "elapsed": round(secs or 0),
                        "elev": round(elev or 0), "hr": hr and round(hr, 1), "gps": gps, "race": False,
                        "source": source}
    if gps:
        out["tracks"][aid] = {"id": aid, "name": name, "sport": b.norm_sport(sport),
                              "date": start.strftime("%Y-%m-%dT%H:%M:%S"), "km": b.km(pts),
                              "polyline": b.encode_polyline(b.thin(pts))}


def save(out, filename, label, skipped):
    json.dump(out, open(os.path.join(HERE, filename), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{label}: {len(out['meta'])} workouts imported ({len(out['tracks'])} with GPS), "
          f"{skipped} skipped because they are already on Strava.")
