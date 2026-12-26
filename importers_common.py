"""Shared helpers for the import_*.py scripts (Garmin, Apple Health, Samsung Health).

Every importer writes a JSON file {"meta": {...}, "tracks": {...}} that build_heatmap.py
merges with the Strava data. Strava always wins: a workout that overlaps a Strava
activity in time is skipped.
"""
import functools, json, os, xml.etree.ElementTree as ET
from bisect import bisect_right
from datetime import datetime, timedelta

import app_paths
import build_heatmap as b

HERE = app_paths.DATA_DIR   # not the code folder: in the packaged app they differ

MAX_SPEED = 10.0   # m/s; Usain Bolt peaks near 12, a 3:00/km runner does 5.6
# Keep these keys and distances in sync with DIST in template.html.
EFFORT_DISTANCES = [("400m", 400), ("1/2 mile", 804.67), ("1K", 1000), ("1 mile", 1609.34),
                    ("2 mile", 3218.69), ("5K", 5000), ("10K", 10000), ("15K", 15000),
                    ("10 mile", 16093.4), ("20K", 20000), ("Half-Marathon", 21097.5),
                    ("30K", 30000), ("Marathon", 42195)]


def xml_samples(raw):
    """Return timestamped GPS points from a GPX or TCX file."""
    root = ET.fromstring(raw)
    points = []
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        lat = lng = stamp = None
        if tag in ("trkpt", "rtept") and el.get("lat") is not None:
            lat, lng = float(el.get("lat")), float(el.get("lon"))
            stamp = next((c.text for c in el if c.tag.split("}")[-1] == "time" and c.text), None)
        elif tag == "Trackpoint":
            for c in el.iter():
                sub = c.tag.split("}")[-1]
                if sub == "Time" and c.text: stamp = c.text
                elif sub == "LatitudeDegrees" and c.text: lat = float(c.text)
                elif sub == "LongitudeDegrees" and c.text: lng = float(c.text)
        if lat is not None and lng is not None and stamp:
            try: points.append((datetime.fromisoformat(stamp.replace("Z", "+00:00")), lat, lng))
            except ValueError: pass
    return gps_samples(points)


def gps_samples(points):
    """Convert (datetime, lat, lng) points to (elapsed seconds, cumulative metres)."""
    from math import radians, sin, cos, asin, sqrt
    points = [p for p in points if p[0] is not None]
    if len(points) < 2: return []
    base = points[0][0]
    elapsed, metres, result = 0.0, 0.0, []
    prev = None
    for stamp, lat, lng in points:
        if prev is not None:
            a, b = prev
            x = sin(radians(lat - a) / 2) ** 2 + cos(radians(a)) * cos(radians(lat)) * sin(radians(lng - b) / 2) ** 2
            metres += 12742000 * asin(sqrt(x))
        elapsed = (stamp - base).total_seconds()
        result.append((elapsed, metres))
        prev = (lat, lng)
    return result


def best_efforts(samples):
    """Fastest interpolated sliding windows for each supported distance."""
    samples = [(float(t), float(d)) for t, d in samples if t is not None and d is not None]
    samples.sort(key=lambda x: x[0])
    clean, cut, last = [], 0.0, None
    for t, d in samples:
        if last and (t <= last[0] or d < last[1]): continue
        # a GPS jump (50 m+ faster than any runner, 10 m/s) adds distance without running it: leave it out
        if last and d - last[1] > 50 and (d - last[1]) / (t - last[0]) > MAX_SPEED: cut += d - last[1]
        last = (t, d)
        clean.append((t, d - cut))
    if len(clean) < 2: return []

    distances = [d for _, d in clean]

    def time_at(distance):
        i = bisect_right(distances, distance) - 1
        if i < 0: return None
        if i == len(clean) - 1: return clean[i][0] if distance == clean[i][1] else None
        t0, d0 = clean[i]; t1, d1 = clean[i + 1]
        if d1 == d0: return t0
        return t0 + (distance - d0) * (t1 - t0) / (d1 - d0)

    result = []
    for name, target in EFFORT_DISTANCES:
        fastest = None
        candidates = {d for _, d in clean}
        candidates.update(d + target for _, d in clean)
        for end_d in candidates:
            if end_d - target < clean[0][1] or end_d > clean[-1][1]: continue
            start_t, end_t = time_at(end_d - target), time_at(end_d)
            if start_t is None or end_t is None: continue
            duration = end_t - start_t
            if duration > 0 and (fastest is None or duration < fastest): fastest = duration
        if fastest is not None: result.append([name, round(fastest)])
    return result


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


def add(out, aid, name, sport, start, km, secs, pts=(), elev=0, hr=None, source="", samples=None):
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
                              "date": start.strftime("%Y-%m-%d"), "km": b.km(pts),
                              "polyline": b.encode_polyline(b.thin(pts))}
    non_outdoor = any(x in (sport + " " + name).lower() for x in ("virtual", "treadmill", "indoor"))
    if b.calendar_sport(sport) == "Run" and not non_outdoor:
        efforts = best_efforts(samples or [])
        if efforts: out.setdefault("efforts", {})[str(aid)] = efforts


def save(out, filename, label, skipped):
    json.dump(out, open(os.path.join(HERE, filename), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{label}: {len(out['meta'])} workouts imported ({len(out['tracks'])} with GPS), "
          f"{skipped} skipped because they are already on Strava.")
