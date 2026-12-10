"""Import activities from a Strava data export (free, no subscription needed, does not update by itself).

Get it on strava.com: Settings > My Account > Download your account > Get Started > Request Download
(https://www.strava.com/athlete/download_my_account, once a week at most). Strava emails you a link. Put that zip (or the unzipped folder) in add-strava-export/,
then run `python heatmap.py update` (or this script).
Writes import-strava-export.json, which build_heatmap.py merges with the rest.

The export has activities.csv (one row per activity: name, type, date, distance...) and an activities/
folder with the GPS files. The files are named after the upload, not the activity: the CSV's
"Filename" column links them. Activities already in the automatic sync are left to the sync.
"""
import csv, glob, gzip, io, json, os, re, sys, zipfile
from datetime import datetime, timedelta, timezone

import importers_common as c
import import_garmin

HERE = c.HERE
FOLDER = os.path.join(HERE, "add-strava-export")
OUT = "import-strava-export.json"

# activities.csv may be in the account's language: types and months we know, English first
TYPES = {"course à pied": "Run", "course": "Run", "trail": "TrailRun", "vélo": "Ride", "vélo virtuel": "VirtualRide",
         "course virtuelle": "VirtualRun", "marche": "Walk", "randonnée": "Hike", "natation": "Swim",
         "ski alpin": "AlpineSki", "ski de fond": "NordicSki", "ski de randonnée": "BackcountrySki",
         "snowboard": "Snowboard", "vtt": "MountainBikeRide", "vélo électrique": "EBikeRide",
         "musculation": "WeightTraining", "entraînement": "Workout", "yoga": "Yoga", "aviron": "Rowing"}
MONTHS = {"janv": "Jan", "févr": "Feb", "fevr": "Feb", "mars": "Mar", "avr": "Apr", "mai": "May", "juin": "Jun",
          "juil": "Jul", "août": "Aug", "aout": "Aug", "sept": "Sep", "oct": "Oct", "nov": "Nov", "déc": "Dec", "dec": "Dec"}


def sport_of(text):
    t = (text or "").strip()
    return TYPES.get(t.lower()) or t.replace(" ", "")      # "Virtual Ride" -> "VirtualRide", like the API


def parse_date(text):
    """activities.csv date (UTC), e.g. 'Jun 8, 2019, 7:14:22 AM' or '8 juin 2019, 07:14:22' -> local time."""
    t = re.sub(r"\s+", " ", (text or "").replace("\u202f", " ").replace(" à ", ", ")).strip()
    for fr, en in MONTHS.items():
        t = re.sub(rf"\b{fr}\.?(?=\s)", en, t, flags=re.I)
    for fmt in ("%b %d, %Y, %I:%M:%S %p", "%d %b %Y, %H:%M:%S", "%b %d, %Y, %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(t, fmt).replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
        except ValueError:
            pass
    return None


def number(text):
    try: return float(str(text).replace("\u202f", "").replace(" ", "").replace(",", "."))
    except ValueError: return 0.0


def read_export():
    """Every export in the folder, oldest first: [(rows of activities.csv, {path inside: bytes}), ...].

    Each zip is one export; loose files (an unzipped export) are one more. A newer export then
    wins for the activities both have, so dropping a newer export next to an old one just works.
    """
    found = []
    def reader():
        rows, files = [None], {}
        def take(name, read):
            low = name.replace("\\", "/").lower()
            if c.junk(name): return
            base = low.rsplit("/", 1)[-1]
            if base == "activities.csv":
                rows[0] = list(csv.reader(io.StringIO(read().decode("utf-8-sig", "replace"))))
            elif "/activities/" in "/" + low and low.endswith((".fit", ".fit.gz", ".gpx", ".gpx.gz", ".tcx", ".tcx.gz")):
                files["activities/" + base] = read()
        return rows, files, take
    loose = reader()
    paths = [p for p in glob.glob(os.path.join(FOLDER, "**", "*"), recursive=True) if not os.path.isdir(p)]
    for path in sorted(paths, key=os.path.getmtime):
        if path.lower().endswith(".zip"):
            rows, files, take = reader()
            try:
                with zipfile.ZipFile(path) as z:     # only what we need: the export also holds photos
                    for n in z.namelist():
                        if not n.endswith("/"): take(n, lambda n=n: z.read(n))
            except zipfile.BadZipFile:
                print(f"Skipped {os.path.basename(path)}: not a complete zip file."); continue
            if rows[0]: found.append((rows[0], files))
        else:
            loose[2](os.path.relpath(path, FOLDER), lambda p=path: open(p, "rb").read())
    if loose[0][0]: found.append((loose[0][0], loose[1]))
    return found


def columns(header, rows):
    """Where each value is. English names when we find them, else Strava's usual column order."""
    h = [x.strip().lower() for x in header]
    def find(name, default, last=False):
        idx = [i for i, x in enumerate(h) if x == name]
        return (idx[-1] if last else idx[0]) if idx else default
    col = {"id": find("activity id", 0), "date": find("activity date", 1), "name": find("activity name", 2),
           "type": find("activity type", 3), "elapsed": find("elapsed time", 5, last=True),
           "km": find("distance", None, last=True), "elev": find("elevation gain", None), "hr": find("average heart rate", None)}
    col["meters"] = h.count("distance") > 1           # the second "Distance" column is in meters, the first in km
    if col["km"] is None: col["km"] = 6               # unknown language: Strava's usual place, in km
    files = [i for i in range(len(header)) if sum(1 for r in rows[:50] if i < len(r) and r[i].startswith("activities/")) > 0]
    col["file"] = find("filename", files[0] if files else None)
    return col


def read_file(name, data):
    """GPS points, start (local time) and sport of one activity file, or None."""
    low = name.lower()
    raw = gzip.decompress(data) if low.endswith(".gz") else data
    if low.endswith((".fit", ".fit.gz")):
        info = import_garmin.read_fit(raw)
        if info and info["start"] == info["utc"]:   # the file doesn't say its time zone: this computer's
            info["start"] = info["utc"].replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
        return info and {"pts": info["pts"], "start": info["start"], "sport": info["sport"], "secs": info["secs"],
                         "km": info["km"], "elev": info.get("elev"), "hr": info.get("hr"), "samples": info.get("samples")}
    raw = raw.strip()
    pts, _, _, sport = c.b.read_xml_track(raw)
    times = re.findall(rb"<(?:\w+:)?(?:time|Time|Id)>(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?)", raw)
    start = c.b.local_time(times[0].decode()) if times else None
    return {"pts": pts, "start": start, "sport": sport or "", "secs": 0, "km": 0, "samples": c.xml_samples(raw)}


def main():
    if not os.path.isdir(FOLDER) or not os.listdir(FOLDER):
        os.makedirs(FOLDER, exist_ok=True)
        sys.exit("Put your Strava export (zip or folder) in add-strava-export/ first.")
    exports = read_export()
    if not exports: sys.exit("No activities.csv found: is this the zip from Strava's 'Download your account'?")
    try: import fitdecode  # noqa: F401
    except ImportError: fitdecode = None
    synced_path = os.path.join(HERE, "tracks-synced.json")
    store = json.load(open(synced_path, encoding="utf-8")) if os.path.exists(synced_path) else {}
    synced, alive = set(store.get("meta") or {}), set(store.get("all_ids") or [])
    # the sync's last full list: an older activity missing from it was deleted on Strava after the export
    last = max((v.get("start", "") for v in (store.get("meta") or {}).values()), default="")
    out, skipped, no_fit, bad, deleted = {"meta": {}, "tracks": {}}, set(), set(), set(), set()
    for rows, files in exports:          # oldest first: a newer export overwrites the same activities
        import_one(rows, files, out, synced, alive, last, fitdecode, skipped, no_fit, bad, deleted)
    if no_fit: print(f"{len(no_fit)} activities kept without their map line: run `pip install fitdecode`, then update again.")
    if bad: print(f"{len(bad)} activities skipped: their date could not be read.")
    if deleted: print(f"{len(deleted)} activities skipped: deleted on Strava since this export.")
    json.dump(out, open(os.path.join(HERE, OUT), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"Strava export: {len(out['meta'])} activities imported ({len(out['tracks'])} with GPS), "
          f"{len(skipped)} left to the automatic sync.")


def import_one(rows, files, out, synced, alive, last, fitdecode, skipped, no_fit, bad, deleted):
    header, rows = rows[0], [r for r in rows[1:] if r and r[0].strip()]
    col = columns(header, rows)   # each export can be in another language
    get = lambda r, k: r[col[k]] if col.get(k) is not None and col[k] < len(r) else ""
    for r in rows:
        aid = get(r, "id").strip()
        if aid in synced: skipped.add(aid); continue
        when = parse_date(get(r, "date"))
        if alive and aid not in alive and when and when.strftime("%Y-%m-%dT%H:%M") <= last: deleted.add(aid); continue
        sport, info = sport_of(get(r, "type")), None
        fname = get(r, "file").strip()
        key = "activities/" + fname.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if fname and key in files:
            if key.endswith((".fit", ".fit.gz")) and not fitdecode: no_fit.add(aid)
            else:
                try: info = read_file(key, files[key])
                except Exception as e: print(f"Skipped {fname} ({e.__class__.__name__})")
        start = (info or {}).get("start") or when
        if not start: bad.add(aid); continue
        km = number(get(r, "km")) / (1000 if col["meters"] else 1)
        secs = number(get(r, "elapsed")) or (info or {}).get("secs") or 0
        pts = [] if "virtual" in sport.lower() else (info or {}).get("pts") or []
        c.add(out, aid, get(r, "name").strip() or sport, sport or (info or {}).get("sport") or "Workout", start,
              km or (info or {}).get("km"), secs, pts, number(get(r, "elev")) or (info or {}).get("elev"),
              number(get(r, "hr")) or (info or {}).get("hr"), "strava-export", (info or {}).get("samples"))



if __name__ == "__main__":
    main()
