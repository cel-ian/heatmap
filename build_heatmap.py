"""Build your personal heatmap (heatmap.html) from your own GPS tracks.

Sources, all in this folder (all optional, all gitignored):
- tracks-synced.json : made by strava_sync.py (Strava's free API), full-detail tracks + stats
- tracks-strava-*.json : optional one-off exports (list of {id, name, sport, date, km, polyline})
- samsung.json, import-garmin.json, import-apple.json : workouts from other apps (import_*.py)
- manual-additions.json : hand-made tracks, pins, races, duplicate overrides (see manual-additions.example.json)
- config.json : places for the "Aller à" chips, countries, start view (see config.example.json)
- add-tracks/ : drop files here (Strava archive, Garmin exports...). Supports
  .gpx, .tcx (also .gz). .fit works only if `pip install fitdecode` was done.
  A file named <strava activity id>.gpx replaces the low-res Strava version of that activity.

Run: double-click update-heatmap.bat (or `python build_heatmap.py`).
Demo with fake data: `python build_heatmap.py --demo` -> docs/index.html (the GitHub Pages demo)
No internet needed to build; the page needs internet only for the map background.
"""
import glob, gzip, json, os, re, sys, xml.etree.ElementTree as ET
from datetime import datetime

BUNDLE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
HERE = (os.path.join(os.path.expanduser("~/Library/Application Support"), "heatmap")
        if getattr(sys, "frozen", False) and sys.platform == "darwin" else
        os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "heatmap")
        if getattr(sys, "frozen", False) and sys.platform == "win32" else
        os.path.dirname(os.path.abspath(__file__)))
os.makedirs(HERE, exist_ok=True)
ADD = os.path.join(HERE, "add-tracks")
OUT = os.path.join(HERE, "heatmap.html")


def encode_polyline(coords):
    """Google polyline encoding (same format Strava uses), keeps the page small."""
    out, plat, plng = [], 0, 0
    for lat, lng in coords:
        for v, prev in ((lat, plat), (lng, plng)):
            d = int(round(v * 1e5)) - int(round(prev * 1e5))
            d = ~(d << 1) if d < 0 else d << 1
            while d >= 0x20:
                out.append(chr((0x20 | (d & 0x1F)) + 63)); d >>= 5
            out.append(chr(d + 63))
        plat, plng = lat, lng
    return "".join(out)


def thin(coords, step=3):
    """Keep every Nth point: plenty for a heatmap, much smaller page."""
    return coords[::step] + ([coords[-1]] if coords and (len(coords) - 1) % step else [])


def read_xml_track(raw):
    root = ET.fromstring(raw)
    pts, when, name, sport = [], None, None, None
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag in ("trkpt", "rtept") and el.get("lat"):
            pts.append((float(el.get("lat")), float(el.get("lon"))))
        elif tag == "Position":
            lat = lng = None
            for c in el:
                t = c.tag.split("}")[-1]
                if t == "LatitudeDegrees": lat = float(c.text)
                if t == "LongitudeDegrees": lng = float(c.text)
            if lat is not None: pts.append((lat, lng))
        elif tag in ("time", "Id") and when is None and el.text and re.match(r"\d{4}-\d\d-\d\d", el.text):
            try: when = local_time(el.text).strftime("%Y-%m-%d")
            except ValueError: when = el.text[:10]
        elif tag == "name" and name is None and el.text:
            name = el.text.strip()
        elif tag == "type" and sport is None and el.text:
            sport = el.text.strip()
        elif tag == "Activity" and el.get("Sport"):
            sport = el.get("Sport")
    return pts, when, name, sport


def local_time(text, utc=False):
    """GPX/TCX time (UTC, e.g. 2018-11-08T12:03:05Z) -> local clock time on this computer, without time zone.
    Uses this computer's time zone (with summer time): right for activities at home, close enough abroad."""
    from datetime import timezone
    t = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    if t.tzinfo is None: t = t.replace(tzinfo=timezone.utc)      # GPX times are UTC by definition
    return (t.astimezone(timezone.utc) if utc else t.astimezone()).replace(tzinfo=None)


def read_fit(path):
    try:
        import fitdecode
    except ImportError:
        return None
    pts, when, sport = [], None, None
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f, fitdecode.FitReader(f) as fr:
        for frame in fr:
            if not isinstance(frame, fitdecode.FitDataMessage): continue
            if frame.name == "record" and frame.has_field("position_lat") and frame.get_value("position_lat") is not None:
                k = 180 / 2 ** 31
                pts.append((frame.get_value("position_lat") * k, frame.get_value("position_long") * k))
                if when is None and frame.has_field("timestamp"): when = str(frame.get_value("timestamp"))[:10]
            if frame.name == "sport" and frame.has_field("sport"): sport = str(frame.get_value("sport"))
    return pts, when, None, sport


def norm_sport(s):
    s = (s or "").lower()
    if s in ("9",): return "Run"      # old Strava GPX exports use numbers
    if s in ("1",): return "Ride"
    if "swim" in s: return "Other"
    if "run" in s: return "Run"
    if "bik" in s or "rid" in s or "cycl" in s: return "Ride"
    if "hik" in s or "walk" in s: return "Hike"
    return "Other"


def km(coords):
    from math import radians, sin, cos, asin, sqrt
    t = 0
    for (a, b), (c, d) in zip(coords, coords[1:]):
        x = sin(radians(c - a) / 2) ** 2 + cos(radians(a)) * cos(radians(c)) * sin(radians(d - b) / 2) ** 2
        t += 12742 * asin(sqrt(x))
    return round(t, 2)


def decode_polyline(s):
    out, i, lat, lng = [], 0, 0, 0
    while i < len(s):
        for k in (0, 1):
            res = shift = 0
            while True:
                b = ord(s[i]) - 63; i += 1; res |= (b & 0x1F) << shift; shift += 5
                if b < 0x20: break
            d = ~(res >> 1) if res & 1 else res >> 1
            if k == 0: lat += d
            else: lng += d
        out.append((lat / 1e5, lng / 1e5))
    return out


def calendar_sport(raw):
    """Strava sport_type -> the groups used in the calendar and stats."""
    r = (raw or "").lower()
    if "run" in r: return "Run"
    if "ride" in r or "bik" in r or "cycl" in r: return "Ride"
    if "swim" in r: return "Swim"
    if "hike" in r or "walk" in r: return "Hike"
    if "ski" in r or "snowboard" in r: return "Ski"
    return "Other"


# sports the user picks in the setup (config.json "sports"); unticked ones are never downloaded
SPORT_GROUPS = {"Run": "Running", "Ride": "Cycling", "Hike": "Walking & hiking", "Ski": "Skiing & snowboarding",
                "Swim": "Swimming", "Other": "Everything else (gym, yoga, ...)"}


def wanted(sport, gps, cfg):
    """Does the user want this activity? cfg = config.json: "sports" (groups above), "no_gps" (keep activities without GPS)."""
    sports = cfg.get("sports")
    if sports and calendar_sport(sport) not in sports: return False
    return bool(gps) or cfg.get("no_gps", True)


GENERIC = re.compile(r"^((course à pied|course)( (le|en|du|de))?( (matin|matinale|soir|soirée|midi|après-midi|nuit))?|(morning|afternoon|evening|lunch|night) (run|ride|walk|swim)|(sortie|vélo) .*(matin|soir|soirée|midi))$", re.I)


def find_duplicates(meta, keep=(), hide=()):
    """Same activity recorded twice (e.g. watch + phone). Strava keeps both; the app ignores the worse one.
    Overlapping activities of the same kind form a group, then:
    - no-GPS copies go when a GPS one exists;
    - a recording that contains others: kept if you named it, dropped (pieces kept) if it has a default name;
    - two copies of the same run, both named: the faster pace wins; none named: the longest wins.
    manual-additions.json "keep" / "hide" lists override the rule."""
    from datetime import datetime, timedelta
    kind = lambda a: calendar_sport(a["sport"])
    acts = []
    for i, a in meta.items():
        try: t0 = datetime.fromisoformat(a["start"])
        except ValueError: continue
        acts.append((i, a, t0, t0 + timedelta(seconds=a.get("elapsed") or 0)))
    acts.sort(key=lambda x: x[2])
    def overlap(x, y):
        ov = (min(x[3], y[3]) - max(x[2], y[2])).total_seconds()
        return ov / max(1, min((x[3] - x[2]).total_seconds(), (y[3] - y[2]).total_seconds()))
    parent = {x[0]: x[0] for x in acts}
    def root(i):
        while parent[i] != i: i = parent[i]
        return i
    for a in range(len(acts)):
        for b in range(a + 1, len(acts)):
            if acts[b][2] - acts[a][2] > timedelta(hours=5): break
            if kind(acts[a][1]) == kind(acts[b][1]) and overlap(acts[a], acts[b]) > 0.5:
                parent[root(acts[b][0])] = root(acts[a][0])
    groups = {}
    for x in acts: groups.setdefault(root(x[0]), []).append(x)
    hidden = set()
    for g in groups.values():
        if len(g) < 2: continue
        if any(x[1].get("gps") for x in g):
            hidden |= {x[0] for x in g if not x[1].get("gps")}
            g = [x for x in g if x[1].get("gps")]
        named = lambda x: not GENERIC.match(x[1].get("name", "").strip())
        dur = lambda x: (x[3] - x[2]).total_seconds()
        pace = lambda x: x[1]["moving"] / x[1]["km"] if x[1].get("km") and x[1].get("moving") else 1e9
        g.sort(key=dur, reverse=True)
        kept = []
        for x in g:                                   # longest first
            inside = [k for k in kept if overlap(x, k) > 0.5]
            if not inside: kept.append(x); continue
            k = inside[0]
            same_run = dur(x) > 0.8 * dur(k)          # near-identical span = a second copy, not a piece
            if same_run:
                if named(x) and named(k): better = x if pace(x) < pace(k) else k
                elif named(x) != named(k): better = x if named(x) else k
                else: better = k
                if better is x: kept.remove(k); hidden.add(k[0]); kept.append(x)
                else: hidden.add(x[0])
            elif named(k):  hidden.add(x[0])          # named full session: pieces are already in it
            elif named(x):  kept.remove(k); hidden.add(k[0]); kept.append(x)   # default-named container: keep the named pieces
            else:           hidden.add(x[0])
        # a dropped container may hold several named pieces: they all stay
    hidden |= {str(i) for i in hide}
    return hidden - {str(i) for i in keep}


def load_config(data_dir):
    for name in ("config.json", "config.example.json"):
        path = os.path.join(data_dir, name)
        if os.path.exists(path):
            cfg = json.load(open(path, encoding="utf-8"))
            return {k: v for k, v in cfg.items() if not k.startswith("_")}
    return {}


def main(data_dir=HERE, out=OUT):
    HERE, ADD = data_dir, os.path.join(data_dir, "add-tracks")   # demo mode reads from another folder
    tracks = {}
    for f in sorted(glob.glob(os.path.join(HERE, "tracks-strava-*.json"))):
        for t in json.load(open(f, encoding="utf-8")):
            t["sport"] = norm_sport(t["sport"])
            tracks[str(t["id"])] = t
    base = len(tracks)
    # full-detail tracks from the automatic Strava sync (replace the low-res ones)
    synced = os.path.join(HERE, "tracks-synced.json")
    n_sync = 0
    if os.path.exists(synced):
        store = json.load(open(synced, encoding="utf-8"))
        if store.get("all_ids"):  # hide activities deleted on Strava since the export
            alive = set(store["all_ids"])
            tracks = {k: v for k, v in tracks.items() if k in alive}
        for t in store["tracks"].values():
            t = dict(t, sport=norm_sport(t["sport"]))
            n_sync += str(t["id"]) not in tracks
            tracks[str(t["id"])] = t
    # activities without GPS that were rebuilt by hand (approximate) + pins (e.g. ski days)
    extra = os.path.join(HERE, "manual-additions.json")
    pins = []
    if os.path.exists(extra):
        man = json.load(open(extra, encoding="utf-8"))
        for t in man.get("tracks", []):
            tracks.setdefault(str(t["id"]), t)   # a real GPS version always wins
        pins = man.get("pins", [])
    # workouts from other apps (import_samsung.py, import_garmin.py, import_apple_health.py), only those not on Strava
    samsung = {"meta": {}, "tracks": {}, "efforts": {}}
    for path in [os.path.join(HERE, "samsung.json")] + sorted(glob.glob(os.path.join(HERE, "import-*.json"))):
        if os.path.exists(path):
            part = json.load(open(path, encoding="utf-8"))
            samsung["meta"].update(part.get("meta") or {}); samsung["tracks"].update(part.get("tracks") or {})
            samsung["efforts"].update(part.get("efforts") or {})
    for k, t in (samsung.get("tracks") or {}).items():
        base += k not in tracks
        tracks.setdefault(k, t)
    added, upgraded, skipped = 0, 0, []
    os.makedirs(ADD, exist_ok=True)
    for path in sorted(glob.glob(os.path.join(ADD, "**", "*"), recursive=True)):
        if os.path.isdir(path): continue
        low = path.lower()
        try:
            if low.endswith((".fit", ".fit.gz")):
                res = read_fit(path)
                if res is None: skipped.append(os.path.basename(path) + " (needs: pip install fitdecode)"); continue
            elif low.endswith((".gpx", ".tcx", ".gpx.gz", ".tcx.gz")):
                raw = gzip.open(path).read() if low.endswith(".gz") else open(path, "rb").read()
                res = read_xml_track(raw.strip())
            else:
                continue
        except Exception as e:
            skipped.append(f"{os.path.basename(path)} ({e.__class__.__name__})"); continue
        pts, when, name, sport = res
        if len(pts) < 2: skipped.append(os.path.basename(path) + " (no GPS)"); continue
        key = re.split(r"[.]", os.path.basename(path))[0]
        old = tracks.get(key)
        tracks[key] = {"id": key, "name": name or (old or {}).get("name") or key,
                       "sport": (old or {}).get("sport") or norm_sport(sport),
                       "date": when or (old or {}).get("date") or "", "km": km(pts),
                       "polyline": encode_polyline(thin(pts))}
        if old: upgraded += 1
        else: added += 1

    data = sorted(tracks.values(), key=lambda t: t["date"])
    # Stats for every activity (GPS or not) and efforts from sync or import files.
    store = json.load(open(synced, encoding="utf-8")) if os.path.exists(synced) else {}
    meta = store.get("meta") or {}
    if not meta:   # no sync yet: fall back to what the tracks know
        meta = {str(t["id"]): {"name": t.get("name", ""), "start": t.get("date", ""), "sport": t["sport"], "km": t.get("km", 0),
                               "moving": 0, "elapsed": 0, "elev": 0, "hr": None, "gps": True} for t in data}
    # imported workouts keep their own sport and stats; Strava's win when both exist
    meta = {**meta, **(samsung.get("meta") or {})} if not store.get("meta") else {**(samsung.get("meta") or {}), **meta}
    cfg = load_config(HERE)   # sports and no-GPS choices from the setup
    unwanted = {k for k, v in meta.items() if not wanted(v.get("sport"), v.get("gps", True), cfg)}
    meta = {k: v for k, v in meta.items() if k not in unwanted}
    data = [t for t in data if str(t["id"]) not in unwanted and (str(t["id"]) in meta or wanted(t["sport"], True, cfg))]
    man = json.load(open(extra, encoding="utf-8")) if os.path.exists(extra) else {}
    dupes = find_duplicates(meta, man.get("keep", []), man.get("hide", []))
    data = [t for t in data if str(t["id"]) not in dupes]
    races = {str(k): v for k, v in (man.get("races") or {}).items()}   # id -> official time (s) or null
    acts = sorted(({"id": k, **v, "cal": calendar_sport(v["sport"]), "race": bool(v.get("race")) or k in races,
                    **({"official": races[k]} if races.get(k) else {}),
                    **({"km": (man.get("race_km") or {})[k]} if k in (man.get("race_km") or {}) else {})}
                   for k, v in meta.items() if k not in dupes), key=lambda a: a["start"])
    efforts = {k: v for k, v in (store.get("efforts") or {}).items() if v and k in meta and k not in dupes}
    for k, values in (samsung.get("efforts") or {}).items():
        if values and k in meta and k not in dupes: efforts.setdefault(k, values)
    for k, sec in races.items():          # official race time on an exact distance counts as a best effort
        dist = {10.0: "10K", 5.0: "5K", 21.1: "Half-Marathon", 42.2: "Marathon"}.get(round((man.get("race_km") or {}).get(k) or 0, 1))
        if sec and dist: efforts.setdefault(k, []).append([dist, sec])
    html = open(os.path.join(BUNDLE_DIR, "template.html"), encoding="utf-8").read()
    html = html.replace("/*DATA*/[]", json.dumps(data, ensure_ascii=False))
    html = html.replace("/*PINS*/[]", json.dumps(pins, ensure_ascii=False))
    html = html.replace("/*ACTS*/[]", json.dumps(acts, ensure_ascii=False))
    html = html.replace("/*EFFORTS*/{}", json.dumps(efforts, ensure_ascii=False))
    html = html.replace("/*CONFIG*/{}", json.dumps(load_config(HERE), ensure_ascii=False))
    html = html.replace("__BUILT__", datetime.now().strftime("%Y-%m-%d %H:%M"))
    open(out, "w", encoding="utf-8").write(html)
    print(f"Heatmap built: {len(data)} activities ({base} from exports, {n_sync} new from sync, "
          f"{added} new from files, {upgraded} replaced by files). Best efforts for {len(efforts)} runs. "
          f"{len(dupes)} duplicates ignored.")
    if skipped:
        print("Skipped:", *skipped[:20], sep="\n  ")
    print("Open:", out)


def demo():
    """Build the made-up demo using bundled resources."""
    import make_demo_data, shutil
    target = os.path.join(HERE, "demo")
    os.makedirs(target, exist_ok=True)
    make_demo_data.OUT = target
    shutil.copytree(os.path.join(BUNDLE_DIR, "lib"), os.path.join(target, "lib"), dirs_exist_ok=True)
    shutil.copy(os.path.join(BUNDLE_DIR, "app-logo.svg"), target)
    out = os.path.join(target, "index.html")
    main(make_demo_data.main(), out)
    if not os.environ.get("HEATMAP_NO_OPEN"):
        import webbrowser
        webbrowser.open(out)


if __name__ == "__main__":
    root = os.path.dirname(os.path.abspath(__file__))
    out = OUT
    if "--demo" in sys.argv:
        # demo with fake data in docs/ (served as the GitHub Pages live demo), with its own copy of lib/
        import make_demo_data, shutil
        docs = os.path.join(root, "docs")
        shutil.copytree(os.path.join(root, "lib"), os.path.join(docs, "lib"), dirs_exist_ok=True)
        shutil.copy(os.path.join(root, "app-logo.svg"), docs)
        out = os.path.join(docs, "index.html")
        main(make_demo_data.main(), out)
    else:
        main()
    if "--open" in sys.argv:
        import webbrowser
        webbrowser.open("file://" + out)
