"""Import activities from a Garmin Connect data export.

Get it at https://www.garmin.com/account/datamanagement/ > Export Your Data (Garmin emails a zip link).
Put that zip (or the unzipped folder) in add-garmin/, then run:
    pip install fitdecode        (reads Garmin's .fit files; free, one time)
    python import_garmin.py
Writes import-garmin.json, which build_heatmap.py merges with the rest.
Reads every .fit / .gpx / .tcx in the export (also inside the zips within the zip), plus Garmin's
activity summaries for activities that have no file. Activities already on Strava are skipped.
"""
import glob, gzip, io, json, os, re, sys, zipfile, zlib
from datetime import datetime, timedelta

import importers_common as c

HERE = c.HERE
FOLDER = os.path.join(HERE, "add-garmin")
OUT = "import-garmin.json"
def files():
    """Yield (name, bytes) for every file in add-garmin/, opening zips inside zips."""
    def walk_zip(z, prefix):
        for n in z.namelist():
            if n.endswith("/") or c.junk(n): continue
            try:                       # one damaged part must not stop the rest of the export
                data = z.read(n)
                inner = zipfile.ZipFile(io.BytesIO(data)) if n.lower().endswith(".zip") else None
            except (zipfile.BadZipFile, zlib.error, EOFError, OSError) as e:
                print(f"Skipped {prefix + n}: damaged ({e.__class__.__name__})"); continue
            if inner: yield from walk_zip(inner, prefix + n + "/")
            else: yield prefix + n, data
    for path in glob.glob(os.path.join(FOLDER, "**", "*"), recursive=True):
        if os.path.isdir(path) or c.junk(path): continue
        if path.lower().endswith(".zip"): yield from walk_zip(zipfile.ZipFile(path), "")
        else: yield path, open(path, "rb").read()


def read_fit(data):
    """GPS points + summary of one .fit activity file. Needs fitdecode."""
    import fitdecode
    recs, sessions, offset, first_time = [], [], None, None   # recs: (UTC time, lat, lng, cumulative metres)
    k = 180 / 2 ** 31
    with fitdecode.FitReader(io.BytesIO(data)) as fr:
        for fm in fr:
            if not isinstance(fm, fitdecode.FitDataMessage): continue
            val = lambda f: fm.get_value(f) if fm.has_field(f) else None
            if fm.name == "file_id" and val("type") not in (None, "activity", 4):
                return None                              # settings, sleep, wellness, courses...: not an activity
            if fm.name == "record":
                ts = val("timestamp")
                if first_time is None and isinstance(ts, datetime): first_time = ts
                lat = val("position_lat") * k if val("position_lat") is not None else None
                lng = val("position_long") * k if val("position_long") is not None else None
                distance = val("distance")
                if isinstance(ts, datetime): recs.append((ts, lat, lng, distance))
            elif fm.name == "session":
                sessions.append({"sport": str(val("sport") or ""), "start": val("start_time"),
                                 "km": (val("total_distance") or 0) / 1000, "secs": val("total_timer_time") or 0,
                                 "elapsed": val("total_elapsed_time") or val("total_timer_time") or 0,
                                 "elev": val("total_ascent") or 0, "hr": val("avg_heart_rate"),
                                 "virtual": any(x in str(val("sub_sport") or "").lower() for x in ("virtual", "indoor", "treadmill"))})
            elif fm.name == "activity" and val("local_timestamp") and val("timestamp"):
                lt, ts = val("local_timestamp"), val("timestamp")    # local time - UTC = time zone offset
                lt = lt if isinstance(lt, datetime) else datetime(1989, 12, 31) + timedelta(seconds=lt)
                off = lt.replace(tzinfo=None) - ts.replace(tzinfo=None)
                if abs(off) <= timedelta(hours=14): offset = off   # some apps leave local time empty (1989)
    # multisport files (triathlon, swimrun...): one activity per leg, transitions left out
    legs = [x for x in sessions if x["sport"] != "transition"]
    if not legs: return None
    for leg in legs:
        start = leg.get("start")
        if not isinstance(start, datetime) or start.year < 2000:
            start = first_time if len(legs) == 1 else None        # some apps (Zwift) leave it empty
        if not isinstance(start, datetime): leg["utc"] = None; continue
        leg["utc"] = start.replace(tzinfo=None)                    # FIT times are UTC
        leg["start"] = leg["utc"] + (offset or timedelta(0))
        end = leg["utc"] + timedelta(seconds=leg.pop("elapsed") or 0)
        selected = [(t, la, lo, dist) for t, la, lo, dist in recs if len(legs) == 1 or
                    (leg["utc"] <= t.replace(tzinfo=None) <= end)]
        mine = [(la, lo) for _, la, lo, _ in selected if la is not None and lo is not None]
        timed = [(t, la, lo) for t, la, lo, _ in selected if la is not None and lo is not None]
        distance_records = [(t, dist) for t, _, _, dist in selected if dist is not None]
        if len(distance_records) >= 2:
            base = distance_records[0][0]
            leg["samples"] = [( (t - base).total_seconds(), float(dist)) for t, dist in distance_records]
        else:
            leg["samples"] = c.gps_samples(timed)
        # Virtual, indoor and treadmill sessions have no outdoor GPS effort samples.
        non_outdoor = leg.pop("virtual")
        leg["pts"] = [] if non_outdoor else mine
        if non_outdoor: leg["samples"] = []
    legs = [x for x in legs if x["utc"]]
    if not legs: return None
    first = dict(legs[0], legs=legs)
    return first


def main():
    if not os.path.isdir(FOLDER) or not os.listdir(FOLDER):
        os.makedirs(FOLDER, exist_ok=True)
        sys.exit("Put the Garmin Connect export (zip or folder) in add-garmin/ first.")
    try: import fitdecode  # noqa: F401
    except ImportError: fitdecode = None; print("Note: `pip install fitdecode` to read .fit files (most Garmin activities).")
    spans, out, skipped, n, summaries, no_fit = c.strava_spans(), {"meta": {}, "tracks": {}}, 0, 0, [], 0
    done = []   # spans imported from files (UTC), so the same activity is never added twice
    seen = set()   # Garmin exports can hold the same file twice
    later = []     # GPX/TCX after the FIT files: a .fit knows the watch's time zone, so it wins

    def all_files():
        for name, data in files():
            if name.lower().endswith((".gpx", ".tcx", ".gpx.gz", ".tcx.gz")): later.append((name, data))
            else: yield name, data
        yield from later

    for name, data in all_files():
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
                times = re.findall(rb"<(?:\w+:)?(?:time|Time|Id)>(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?)", raw)
                if not times: continue
                t0, t1 = (c.b.local_time(t.decode()) for t in (times[0], times[-1]))   # UTC in the file -> local time
                utc = c.b.local_time(times[0].decode(), utc=True)
                info = {"sport": sport or "", "start": t0, "utc": utc, "km": 0, "secs": (t1 - t0).total_seconds(),
                        "pts": pts, "name": title, "samples": c.xml_samples(raw)}
            elif low.endswith("summarizedactivities.json"):
                summaries.append(json.loads(data)); continue
            else:
                continue
        except Exception as e:
            print(f"Skipped {os.path.basename(name)} ({e.__class__.__name__})"); continue
        if not info: continue
        for info in info.get("legs") or [info]:
            info["sport"] = info["sport"] or c.guess_sport(info["pts"], info["secs"])
            if not info["sport"]: continue
            if c.overlaps(info["start"], info["secs"], spans): skipped += 1; continue
            if c.overlaps(info["utc"], info["secs"], done): continue       # same activity as a .fit (or another file)
            n += 1
            sport = info["sport"].replace("_", " ").title().replace(" ", "")
            c.add(out, f"garmin-{info['start']:%Y%m%d%H%M%S}-{n}", info.get("name") or f"{sport} · Garmin", sport,
                  info["start"], info["km"], info["secs"], info["pts"], info.get("elev"), info.get("hr"), "garmin",
                  info.get("samples"))
            done.append((info["utc"], info["utc"] + timedelta(seconds=info["secs"] or 1)))
    # activities without a file (e.g. treadmill, manual entries): Garmin's summary list, no GPS
    for block in summaries:
        for a in (x for part in (block if isinstance(block, list) else [block])
                  for x in (part.get("summarizedActivitiesExport") or [])):
            typ = a.get("activityType") or a.get("sportType") or ""
            if isinstance(typ, dict): typ = typ.get("typeKey") or ""      # some exports use {"typeKey": "running"}
            typ = str(typ)
            if not a.get("startTimeLocal"): continue   # yoga, strength...: kept; the setup's sport choice decides
            # startTimeLocal: local clock time as epoch milliseconds (Garmin units: ms, cm)
            start = datetime(1970, 1, 1) + timedelta(milliseconds=float(a["startTimeLocal"]))
            secs = (a.get("duration") or 0) / 1000
            if c.overlaps(start, secs, spans): skipped += 1; continue
            gmt = datetime(1970, 1, 1) + timedelta(milliseconds=float(a.get("startTimeGmt") or a["startTimeLocal"]))
            if c.overlaps(gmt, secs, done): continue          # already imported from its file
            n += 1
            sport = typ.replace("_", " ").title().replace(" ", "")
            c.add(out, f"garmin-{start:%Y%m%d%H%M%S}-{n}", a.get("name") or f"{sport} · Garmin", sport, start,
                  (a.get("distance") or 0) / 100000, secs, (), (a.get("elevationGain") or 0) / 100, a.get("avgHr"), "garmin")
    if no_fit: print(f"{no_fit} .fit files not read: run `pip install fitdecode`, then this script again.")
    c.save(out, OUT, "Garmin", skipped)


if __name__ == "__main__":
    main()
