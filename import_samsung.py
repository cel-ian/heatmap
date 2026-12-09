"""Import workouts from a Samsung Health export into the heatmap (run once per export).

On the phone: Samsung Health > Settings > Download personal data.

Put the export folder (samsunghealth_...) in add-samsung/, then run:  python import_samsung.py
Writes samsung.json, which build_heatmap.py merges with the Strava data.
Strava always wins: a Samsung workout that overlaps a Strava activity in time is skipped.
Kept: runs, rides, hikes, swims, ski. Skipped: walks, gym/other sports, 0 km auto-detections,
and after your first Strava activity anything but runs of 3 km+ on days without a Strava run.
"""
import csv, glob, json, os, sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_heatmap as b

P = "com.samsung.health.exercise."
SPORT = {"1002": "Run", "11007": "Ride", "13001": "Hike", "14001": "Swim", "16002": "AlpineSki", "16008": "AlpineSki"}
NAME = {"Run": "Run", "Ride": "Ride", "Hike": "Hike", "Swim": "Swim", "AlpineSki": "Ski"}


def local_time(d):
    t = datetime.fromisoformat(d[P + "start_time"][:19])
    off = d[P + "time_offset"] or "UTC+0000"
    return t + (1 if off[3] == "+" else -1) * timedelta(hours=int(off[4:6]), minutes=int(off[6:8]))


def gps_points(folder, d):
    name = d[P + "location_data"]
    if not name: return []
    files = glob.glob(os.path.join(folder, "jsons", "com.samsung.shealth.exercise", "*", name))
    if not files: return []
    pts = json.load(open(files[0], encoding="utf-8"))
    return [(p["latitude"], p["longitude"]) for p in pts
            if "latitude" in p and (p.get("accuracy") or 0) <= 30]


def main():
    exports = sorted(glob.glob(os.path.join(HERE, "add-samsung", "samsunghealth_*")))
    if not exports: sys.exit("No Samsung Health export in add-samsung/.")
    folder = exports[-1]
    csv_path = glob.glob(os.path.join(folder, "com.samsung.shealth.exercise.2*.csv"))[0]
    rows = list(csv.reader(open(csv_path, encoding="utf-8-sig")))
    data = [dict(zip(rows[1], r)) for r in rows[2:]]

    synced = os.path.join(HERE, "tracks-synced.json")
    strava = (json.load(open(synced, encoding="utf-8")).get("meta") or {}) if os.path.exists(synced) else {}
    # when you started using Strava: before that, Samsung is the only source
    starts = [v["start"][:19] for v in strava.values() if v.get("start")]
    strava_start = datetime.fromisoformat(min(starts)) if starts else datetime.max
    spans = [(datetime.fromisoformat(v["start"][:19]),
              datetime.fromisoformat(v["start"][:19]) + timedelta(seconds=v.get("elapsed") or v.get("moving") or 0))
             for v in strava.values()]
    run_days = {v["start"][:10] for v in strava.values() if "Run" in v["sport"]}

    out = {"meta": {}, "tracks": {}}
    skipped = 0
    for d in data:
        sport = SPORT.get(d[P + "exercise_type"])
        km = float(d[P + "distance"] or 0) / 1000
        if not sport or km < 0.5:
            continue
        start = local_time(d)
        secs = float(d[P + "duration"] or 0) / 1000
        end = start + timedelta(seconds=secs)
        if any(min(end, b_) - max(start, a) > timedelta(0) for a, b_ in spans):
            skipped += 1; continue                       # already on Strava
        if start >= strava_start and not (sport == "Run" and km >= 3 and start.strftime("%Y-%m-%d") not in run_days):
            continue
        aid = "sh-" + d[P + "datauuid"][:8]
        pts = gps_points(folder, d)
        hr = float(d[P + "mean_heart_rate"] or 0) or None
        alt = [float(d[P + k] or 0) for k in ("max_altitude", "min_altitude")]
        out["meta"][aid] = {"name": NAME[sport] + " · Samsung", "start": start.strftime("%Y-%m-%dT%H:%M:%S"),
                            "sport": sport, "km": round(km, 2), "moving": round(secs), "elapsed": round(secs),
                            "elev": round(max(0, alt[0] - alt[1])), "hr": hr and round(hr, 1),
                            "gps": len(pts) >= 2, "race": False, "source": "samsung"}
        if len(pts) >= 2:
            out["tracks"][aid] = {"id": aid, "name": NAME[sport] + " · Samsung", "sport": b.norm_sport(sport),
                                  "date": start.strftime("%Y-%m-%dT%H:%M:%S"), "km": b.km(pts),
                                  "polyline": b.encode_polyline(b.thin(pts))}
    json.dump(out, open(os.path.join(HERE, "samsung.json"), "w", encoding="utf-8"), ensure_ascii=False)
    m = out["meta"].values()
    print(f"Samsung: {len(m)} workouts imported ({len(out['tracks'])} with GPS), "
          f"{skipped} skipped because they are already on Strava.")


if __name__ == "__main__":
    main()
