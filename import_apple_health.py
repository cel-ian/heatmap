"""Import workouts from an Apple Health export (iPhone / Apple Watch).

On the iPhone: Health app > your picture > Export All Health Data. You get export.zip.
Put export.zip (or the unzipped apple_health_export folder) in add-apple/, then run:
    python import_apple_health.py
Writes import-apple.json, which build_heatmap.py merges with the rest.
Kept: runs, rides, hikes, walks, swims, skiing. Workouts already on Strava are skipped.
"""
import glob, os, sys, zipfile
import xml.etree.ElementTree as ET
from datetime import datetime

import importers_common as c

HERE = c.HERE
FOLDER = os.path.join(HERE, "add-apple")
OUT = "import-apple.json"
SPORT = {"Running": "Run", "Cycling": "Ride", "Hiking": "Hike", "Walking": "Walk", "Swimming": "Swim",
         "DownhillSkiing": "AlpineSki", "CrossCountrySkiing": "NordicSki", "Snowboarding": "Snowboard"}
TO_KM = {"km": 1, "m": 0.001, "mi": 1.609344, "yd": 0.0009144}
TO_SEC = {"min": 60, "s": 1, "h": 3600}


def open_export():
    """Return (open_file function, list of names) for export.zip or an unzipped folder."""
    zips = sorted(glob.glob(os.path.join(FOLDER, "*.zip")))
    if zips:
        z = zipfile.ZipFile(zips[-1])
        names = [n for n in z.namelist() if not c.junk(n)]
        return (lambda n: z.open(n)), names
    root = FOLDER
    names = [n for n in (os.path.relpath(p, root).replace(os.sep, "/") for p in glob.glob(os.path.join(root, "**", "*"), recursive=True))
             if not c.junk(n)]
    return (lambda n: open(os.path.join(root, n), "rb")), names


def when(s):
    """'2024-05-01 07:30:12 +0200' -> local datetime (the time as shown on the phone)."""
    return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")


def route_points(opener, names, path):
    """GPX route of a workout. path looks like /workout-routes/route_2024-05-01_7.30am.gpx"""
    tail = path.lstrip("/")
    match = [n for n in names if n.endswith(tail)]
    if not match: return []
    with opener(match[0]) as f:
        pts, *_ = c.b.read_xml_track(f.read().strip())
    return pts


def route_samples(opener, names, path):
    """Timed route samples used to calculate running efforts."""
    tail = path.lstrip("/")
    match = [n for n in names if n.endswith(tail)]
    if not match: return []
    with opener(match[0]) as f:
        return c.xml_samples(f.read().strip())


def xml_events(f):
    """Stream (event, element) from export.xml, skipping its <!DOCTYPE ...]> header:
    since iOS 14 Apple writes a malformed header that strict XML parsers reject."""
    parser = ET.XMLPullParser(events=("start", "end"))
    head = b""
    while True:                                   # read until the end of the header
        chunk = f.read(1 << 16)
        head += chunk
        start = head.find(b"<!DOCTYPE")
        end = head.find(b"]>", start) if start >= 0 else -1
        if start < 0 and b"<HealthData" in head or end >= 0 or not chunk: break
    if start >= 0 and end >= 0: head = head[:start] + head[end + 2:]
    parser.feed(head)
    yield from parser.read_events()
    while chunk := f.read(1 << 20):
        parser.feed(chunk)
        yield from parser.read_events()
    parser.close()
    yield from parser.read_events()


def main():
    if not os.path.isdir(FOLDER) or not os.listdir(FOLDER):
        os.makedirs(FOLDER, exist_ok=True)
        sys.exit("Put Apple Health's export.zip in add-apple/ first.")
    opener, names = open_export()
    xml_name = next((n for n in names if n.endswith("export.xml") and "cda" not in n.lower()), None)
    if not xml_name: sys.exit("No export.xml found in add-apple/.")
    spans, out, skipped, n = c.strava_spans(), {"meta": {}, "tracks": {}}, 0, 0
    with opener(xml_name) as f:
        # the file can be several GB: read it piece by piece and forget each top-level entry once done
        depth, root = 0, None
        for event, el in xml_events(f):
            if event == "start":
                if root is None: root = el
                depth += 1; continue
            depth -= 1
            if depth == 1 and el.tag != "Workout": root.clear(); continue
            if el.tag != "Workout": continue
            kind = el.get("workoutActivityType", "").replace("HKWorkoutActivityType", "")
            sport = SPORT.get(kind, kind)    # yoga, strength...: kept as "Other" if the user ticked "Everything else"
            if not sport: root.clear(); continue
            start = when(el.get("startDate"))
            secs = float(el.get("duration") or 0) * TO_SEC.get(el.get("durationUnit", "min"), 60)
            km = float(el.get("totalDistance") or 0) * TO_KM.get(el.get("totalDistanceUnit", "km"), 1)
            hr, route = None, None
            for st in el.iter("WorkoutStatistics"):       # newer iOS versions put the totals here
                t = st.get("type", "")
                if "Distance" in t and not km: km = float(st.get("sum") or 0) * TO_KM.get(st.get("unit", "km"), 1)
                if t.endswith("HeartRate") and st.get("average"): hr = float(st.get("average"))
            for fr in el.iter("FileReference"):
                route = fr.get("path")
            if c.overlaps(start, secs, spans):
                skipped += 1; root.clear(); continue
            pts = route_points(opener, names, route) if route else []
            samples = route_samples(opener, names, route) if route else []
            n += 1
            c.add(out, f"apple-{start:%Y%m%d%H%M%S}-{n}", f"{sport} · Apple Health", sport, start, km, secs,
                  pts, hr=hr, source="apple", samples=samples)
            root.clear()
    c.save(out, OUT, "Apple Health", skipped)


if __name__ == "__main__":
    main()
