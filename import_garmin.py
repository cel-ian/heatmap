"""Import activities from a Garmin Connect data export.

Get it at https://www.garmin.com/account/datamanagement/ > Export Your Data (Garmin emails a zip link).
Put that zip (or the unzipped folder) in add-garmin/, then run:
    pip install fitdecode        (reads Garmin's .fit files; free, one time)
    python import_garmin.py
Writes import-garmin.json, which build_heatmap.py merges with the rest.
Reads every .fit / .gpx / .tcx in the export (also inside the zips within the zip), plus Garmin's
activity summaries for activities that have no file. Activities already on Strava are skipped.
"""
import glob, gzip, io, json, os, re, sys, zipfile
from datetime import datetime, timedelta

import importers_common as c

HERE = c.HERE
FOLDER = os.path.join(HERE, "add-garmin")
OUT = "import-garmin.json"
SPORTS = ("run", "cycl", "bik", "rid", "hik", "walk", "swim", "ski", "snowboard")


def files():
    """Yield (name, bytes) for every file in add-garmin/, opening zips inside zips."""
    def walk_zip(z, prefix):
        for n in z.namelist():
            if n.endswith("/") or c.junk(n): continue
            data = z.read(n)
            if n.lower().endswith(".zip"): yield from walk_zip(zipfile.ZipFile(io.BytesIO(data)), prefix + n + "/")
            else: yield prefix + n, data
    for path in glob.glob(os.path.join(FOLDER, "**", "*"), recursive=True):
        if os.path.isdir(path) or c.junk(path): continue
        if path.lower().endswith(".zip"): yield from walk_zip(zipfile.ZipFile(path), "")
        else: yield path, open(path, "rb").read()


def read_fit(data):
    """GPS points + summary of one .fit activity file. Needs fitdecode."""
    import fitdecode
    pts, info, offset, first_time = [], {}, None, None
    k = 180 / 2 ** 31
    with fitdecode.FitReader(io.BytesIO(data)) as fr:
        for fm in fr:
            if not isinstance(fm, fitdecode.FitDataMessage): continue
            val = lambda f: fm.get_value(f) if fm.has_field(f) else None
            if fm.name == "file_id" and val("type") not in (None, "activity", 4):
                return None                              # settings, workouts, courses...: not an activity
            if fm.name == "record":
                if first_time is None and isinstance(val("timestamp"), datetime): first_time = val("timestamp")
                if val("position_lat") is not None and val("position_long") is not None:
                    pts.append((val("position_lat") * k, val("position_long") * k))
            elif fm.name == "session" and "start" not in info:
                info = {"sport": str(val("sport") or ""), "start": val("start_time"), "km": (val("total_distance") or 0) / 1000,
                        "secs": val("total_timer_time") or 0, "elev": val("total_ascent") or 0, "hr": val("avg_heart_rate"),
                        "virtual": "virtual" in str(val("sub_sport") or "") or "indoor" in str(val("sub_sport") or "")}
            elif fm.name == "activity" and val("local_timestamp") and val("timestamp"):
                lt, ts = val("local_timestamp"), val("timestamp")    # local time - UTC = time zone offset
                lt = lt if isinstance(lt, datetime) else datetime(1989, 12, 31) + timedelta(seconds=lt)
                off = lt.replace(tzinfo=None) - ts.replace(tzinfo=None)
                if abs(off) <= timedelta(hours=14): offset = off   # some apps leave local time empty (1989)
    if not info: return None
    start = info.get("start")
    if not isinstance(start, datetime) or start.year < 2000: start = first_time   # some apps (Zwift) leave it empty
    if not isinstance(start, datetime): return None
    info["start"] = start.replace(tzinfo=None) + (offset or timedelta(0))
    # virtual rides/runs (Zwift, MyWhoosh...) have made-up coordinates in a game world: no map track
    info["pts"] = [] if info.pop("virtual") else pts
    return info


def main():
    if not os.path.isdir(FOLDER) or not os.listdir(FOLDER):
        os.makedirs(FOLDER, exist_ok=True)
        sys.exit("Put the Garmin Connect export (zip or folder) in add-garmin/ first.")
    try: import fitdecode  # noqa: F401
    except ImportError: fitdecode = None; print("Note: `pip install fitdecode` to read .fit files (most Garmin activities).")
    spans, out, skipped, n, summaries, no_fit = c.strava_spans(), {"meta": {}, "tracks": {}}, 0, 0, [], 0
    done = []   # spans imported from files, so the summaries don't add them twice
    seen = set()   # Garmin exports can hold the same file twice
    for name, data in files():
        low = name.lower()
        h = hash(data)
        if h in seen: continue
        seen.add(h)
        try:
            if low.endswith((".fit", ".fit.gz")):
                if not fitdecode: no_fit += 1; continue
                info = read_fit(gzip.decompress(data) if low.endswith(".gz") else data)
            elif low.endswith((".gpx", ".tcx", ".gpx.gz", ".tcx.gz")):
                raw = (gzip.decompress(data) if low.endswith(".gz") else data).strip()
                pts, day, title, sport = c.b.read_xml_track(raw)
                times = re.findall(rb"<(?:\w+:)?(?:time|Time|Id)>(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", raw)
                if not times: continue
                t0, t1 = (datetime.fromisoformat(t.decode()) for t in (times[0], times[-1]))   # UTC: close enough to skip duplicates
                info = {"sport": sport or "", "start": t0, "km": 0, "secs": (t1 - t0).total_seconds(), "pts": pts, "name": title}
            elif low.endswith("summarizedactivities.json"):
                summaries.append(json.loads(data)); continue
            else:
                continue
        except Exception as e:
            print(f"Skipped {os.path.basename(name)} ({e.__class__.__name__})"); continue
        if not info: continue
        if info["sport"] and not any(s in info["sport"].lower() for s in SPORTS): continue   # yoga, strength...
        info["sport"] = info["sport"] or c.guess_sport(info["pts"], info["secs"])
        if not info["sport"]: continue
        if c.overlaps(info["start"], info["secs"], spans): skipped += 1; continue
        n += 1
        sport = info["sport"].replace("_", " ").title().replace(" ", "")
        c.add(out, f"garmin-{info['start']:%Y%m%d%H%M%S}-{n}", info.get("name") or f"{sport} · Garmin", sport,
              info["start"], info["km"], info["secs"], info["pts"], info.get("elev"), info.get("hr"), "garmin")
        done.append((info["start"], info["start"] + timedelta(seconds=info["secs"] or 1)))
    # activities without a file (e.g. treadmill, manual entries): Garmin's summary list, no GPS
    for block in summaries:
        for a in (x for part in (block if isinstance(block, list) else [block])
                  for x in (part.get("summarizedActivitiesExport") or [])):
            typ = a.get("activityType") or a.get("sportType") or ""
            if isinstance(typ, dict): typ = typ.get("typeKey") or ""      # some exports use {"typeKey": "running"}
            typ = str(typ)
            if not a.get("startTimeLocal") or not any(s in typ.lower() for s in SPORTS): continue
            # startTimeLocal: local clock time as epoch milliseconds (Garmin units: ms, cm)
            start = datetime(1970, 1, 1) + timedelta(milliseconds=float(a["startTimeLocal"]))
            secs = (a.get("duration") or 0) / 1000
            if c.overlaps(start, secs, spans): skipped += 1; continue
            if c.overlaps(start, secs, done): continue
            n += 1
            sport = typ.replace("_", " ").title().replace(" ", "")
            c.add(out, f"garmin-{start:%Y%m%d%H%M%S}-{n}", a.get("name") or f"{sport} · Garmin", sport, start,
                  (a.get("distance") or 0) / 100000, secs, (), (a.get("elevationGain") or 0) / 100, a.get("avgHr"), "garmin")
    if no_fit: print(f"{no_fit} .fit files not read: run `pip install fitdecode`, then this script again.")
    c.save(out, OUT, "Garmin", skipped)


if __name__ == "__main__":
    main()
