"""Made-up sample data for the demo: `python build_heatmap.py --demo` -> docs/index.html

A fictional runner who lives in North London: two years of runs, weekend rides, races and a few
trips, on real streets and paths (demo_routes.json, computed once on OpenStreetMap data by
tools/fetch_demo_routes.py). Writes demo/ (gitignored) in the same shape as the real files:
tracks-synced.json, manual-additions.json, config.json. Fixed seed: same output every time.
"""
import json, math, os, random
from datetime import datetime, timedelta

import build_heatmap as b

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "demo")
R = random.Random(7)
ROUTES = {k: b.decode_polyline(v["polyline"]) for k, v in json.load(open(os.path.join(HERE, "demo_routes.json"), encoding="utf-8")).items()
          if not k.startswith("_")}

# metres of climbing per km, per route (rough, from the real terrain)
CLIMB = {"hampstead_heath": 14, "regents_primrose": 8, "thames_long": 4, "box_hill": 10.5, "richmond_park": 8, "epping_forest": 9,
         "mallorca_sa_calobra": 17, "mallorca_formentor": 13, "lake_district_helvellyn": 60, "lake_district_catbells": 40,
         "barcelona_montjuic": 15, "barcelona_beach": 2}


def gps(pts, noise=0.7):
    """Make a route look recorded: a point every ~20 m with slowly drifting GPS error."""
    out, e_n, e_e = [], 0.0, 0.0
    for (a, b_), (c, d) in zip(pts, pts[1:]):
        steps = max(1, int(b.km([(a, b_), (c, d)]) * 1000 / 20))
        for i in range(steps):
            e_n = 0.9 * e_n + R.gauss(0, noise); e_e = 0.9 * e_e + R.gauss(0, noise)
            lat, lng = a + (c - a) * i / steps, b_ + (d - b_) * i / steps
            out.append((lat + e_n / 111_320, lng + e_e / (111_320 * math.cos(math.radians(lat)))))
    out.append(pts[-1])
    return out


def cut(pts, km_):
    """First km_ kilometres of a track (e.g. 5 km of a lap)."""
    out, t = [pts[0]], 0
    for p, q in zip(pts, pts[1:]):
        t += b.km([p, q]); out.append(q)
        if t >= km_: break
    return out


def auto_name(sport, t):
    part = "Morning" if t.hour < 11 else "Lunch" if t.hour < 14 else "Afternoon" if t.hour < 18 else "Evening"
    return f"{part} {sport}"


EFFORTS = [("400m", .4), ("1/2 mile", .805), ("1K", 1), ("1 mile", 1.609), ("2 mile", 3.219), ("5K", 5), ("10K", 10),
           ("15K", 15), ("10 mile", 16.093), ("20K", 20), ("Half-Marathon", 21.0975), ("30K", 30), ("Marathon", 42.195)]


class Diary:
    def __init__(self):
        self.store = {"tracks": {}, "no_gps": [], "meta": {}, "efforts": {}}
        self.races, self.race_km, self.next_id = {}, {}, 11_000_000_000

    def add(self, start, sport, name, route=None, km=None, pace=None, hr=None, race=None, elev=None, stops=1.04, fast=1.0):
        """pace in s/km. route = demo_routes name, or a list of points. Without a route: no GPS (pool, gym...)."""
        self.next_id += R.randint(20_000_000, 60_000_000)
        aid = str(self.next_id)
        pts = None
        if route is not None:
            pts = gps(ROUTES[route] if isinstance(route, str) else route)
            if km: pts = cut(pts, km)
            km = b.km(pts)
        moving = int(km * pace) if pace else int(km)
        elapsed = moving if race else int(moving * stops * R.uniform(1, 1.04))
        climb = elev if elev is not None else int(km * CLIMB.get(route if isinstance(route, str) else "", 6) * R.uniform(.9, 1.1))
        self.store["meta"][aid] = {"name": name, "start": start.strftime("%Y-%m-%dT%H:%M"), "sport": sport, "km": round(km, 2),
                                   "moving": moving, "elapsed": elapsed, "elev": climb, "hr": hr, "gps": pts is not None, "race": bool(race)}
        if pts:
            self.store["tracks"][aid] = {"id": aid, "name": name, "date": start.strftime("%Y-%m-%d"), "sport": sport,
                                         "km": round(km, 2), "polyline": b.encode_polyline(b.thin(pts))}
            if sport == "Run":   # best efforts: shorter pieces of a run are a bit faster than its average
                self.store["efforts"][aid] = [[n, int(d * pace * (d / km) ** .02 * (fast if d < 1.7 else 1) * R.uniform(.99, 1.01))]
                                              for n, d in EFFORTS if d <= km]
        else:
            self.store["no_gps"].append(aid)
        if race:
            official, exact = race
            self.races[aid], self.race_km[aid] = official, exact
        return aid


def fitness(day, end):
    """1.0 = two years ago; lower = faster. Steady progress, a winter dip, a marathon peak in April."""
    x = 1 - (end - day).days / 730
    f = 1 - 0.07 * x + 0.015 * math.cos(2 * math.pi * (day.timetuple().tm_yday - 30) / 365)
    if day.month in (3, 4) and day.year == end.year: f -= 0.02          # marathon block
    return f


def main():
    os.makedirs(OUT, exist_ok=True)
    d = Diary()
    end = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    first = end - timedelta(days=730)
    y1, y2 = first.year + 1, first.year + 2   # the two full seasons in the data
    marathon = datetime(y2, 4, 26, 10, 0) if datetime(y2, 4, 26) < end else datetime(y1, 4, 27, 10, 0)
    half, ten_k = [datetime(y1, 5, 18, 9, 0)], [datetime(y, 7, 12, 9, 0) for y in (y1, y2) if datetime(y, 7, 12) < end]
    injury = (datetime(y1, 9, 8), datetime(y1, 9, 24))
    trips = {  # (start, days): what happens there
        "mallorca": (datetime(y1, 10, 2), 4), "lakes": (datetime(y1, 8, 14), 3), "nyc": (datetime(y1, 11, 20), 5),
        "ski": (datetime(y2, 2, 7), 7), "barcelona": (datetime(y2, 9, 17), 4)}
    away = {first + timedelta(days=i) for s, n in trips.values() for i in range((s - first).days, (s - first).days + n)}
    christmas = lambda t: (t.month == 12 and t.day >= 22) or (t.month == 1 and t.day <= 2)

    day = first
    while day < end:
        day += timedelta(days=1)
        f, wd, summer = fitness(day, end), day.weekday(), 4 <= day.month <= 9
        hurt = injury[0] <= day <= injury[1]
        recovering = marathon <= day <= marathon + timedelta(days=9)
        build = marathon - timedelta(days=112) <= day < marathon - timedelta(days=10)
        if day in away or day.date() == marathon.date() or day in (h.replace(hour=0) for h in half + ten_k): continue
        if R.random() < (0.35 if christmas(day) else 0.12): continue      # life happens
        at = lambda h, m=0: day.replace(hour=h) + timedelta(minutes=R.randint(0, 25) + m)
        if wd == 0 and not summer and R.random() < .5:
            t = at(7); d.add(t, "Swim", R.choice(["Pool swim", auto_name("Swim", t)]), km=R.choice([1.5, 1.8, 2.0]) , pace=1350, hr=128); continue
        if wd == 0 and R.random() < .3:
            t = at(19); d.add(t, "WeightTraining", "Gym", km=0, pace=None, hr=112); d.store["meta"][list(d.store["meta"])[-1]]["moving"] = 2700; continue
        if hurt or recovering:
            if wd in (2, 5) and R.random() < .6:
                t = at(9); d.add(t, "Ride", "Easy spin, no running for now" if hurt else "Recovery spin", "richmond_park", pace=150, hr=118)
            continue
        if wd == 1:     # Tuesday: easy run
            t = at(18, 30); d.add(t, "Run", R.choice(["Easy 5", auto_name("Run", t), auto_name("Run", t)]),
                                  R.choice(["highbury_clissold", "finsbury_park"]), pace=345 * f * R.uniform(.97, 1.04), hr=R.randint(138, 148))
        elif wd == 2 and R.random() < .7:   # Wednesday: lunch run from the office
            t = at(12, 30); d.add(t, "Run", auto_name("Run", t), "hyde_park_lunch", pace=335 * f * R.uniform(.97, 1.04), hr=R.randint(140, 150))
        elif wd == 3:   # Thursday: intervals on Highbury Fields
            reps = R.choice([5, 6, 6, 8]); t = at(18, 45)
            d.add(t, "Run", R.choice([f"Intervals {reps}x800", f"{reps} laps tempo", "Track-ish session"]),
                  ROUTES["highbury_fields_lap"] * 5, km=reps * 0.8 + 2.5, pace=310 * f * R.uniform(.98, 1.03), hr=R.randint(155, 163), fast=.84)
        elif wd == 5:   # Saturday: parkrun, or a ride in summer
            if summer and R.random() < .5:
                t = at(8); r = R.choice(["richmond_park", "richmond_park", "epping_forest", "epping_forest", "box_hill"])
                d.add(t, "Ride", R.choice(["Box Hill loop", "Surrey hills"]) if r == "box_hill" else auto_name("Ride", t), r,
                      pace=3600 / (R.uniform(24, 27.5) / f), hr=R.randint(128, 140), stops=1.12)
            else:
                t = day.replace(hour=9, minute=0)
                d.add(t, "Run", "parkrun", ROUTES["highbury_fields_lap"] * 4, km=5.02, pace=270 * f * R.uniform(.98, 1.03),
                      hr=R.randint(168, 175), stops=1.0)
        elif wd == 6:   # Sunday: long run, longer during the marathon block
            t = at(8, 30)
            if build:
                weeks_left = (marathon - day).days / 7
                longest = 32 - max(0, weeks_left - 5) * 1.3
                route = R.choice(["thames_long", "hampstead_heath", "regents_primrose"]) if longest < 20 else None
                pts = ROUTES[route] if route else ROUTES["thames_long"] + ROUTES["canal_victoria_park"]
                d.add(t, "Run", R.choice(["Long run", "Sunday long run", f"LR {round(longest)}k"]), pts,
                      km=longest if not route else None, pace=350 * f * R.uniform(.98, 1.03), hr=R.randint(142, 150), stops=1.06)
            elif summer and R.random() < .15:
                d.add(at(7), "Ride", R.choice(["Box Hill loop", "Long ride south"]), "box_hill", pace=3600 / (R.uniform(23, 26) / f),
                      hr=R.randint(130, 138), stops=1.15)
            elif R.random() < .15:
                t = at(14); d.add(t, "Walk", auto_name("Walk", t), "hampstead_heath", pace=700, hr=98, stops=1.2)
            else:
                d.add(t, "Run", R.choice(["Long run", "Sunday long run", auto_name("Run", t)]),
                      R.choice(["canal_victoria_park", "hampstead_heath", "regents_primrose", "thames_long"]),
                      pace=355 * f * R.uniform(.97, 1.04), hr=R.randint(140, 150), stops=1.06)

    # races: exact official distances and times, as the results page says
    for t in half:
        sec = int(21.0975 * 283 * fitness(t, end)); d.add(t, "Run", "Hackney Half", "hackney_half", pace=sec / 21.77, hr=172, race=(sec, 21.1))
    for t in ten_k:
        sec = int(10 * 266 * fitness(t, end)); d.add(t, "Run", "London 10K", "london_10k", pace=sec / 10.23, hr=176, race=(sec, 10.0))
    sec = int(42.195 * 312 * fitness(marathon, end))
    d.add(marathon, "Run", "London Marathon", "london_marathon", pace=sec / 42.67, hr=165, race=(sec, 42.2))

    # trips
    s = trips["mallorca"][0]
    d.add(s.replace(hour=9), "Ride", "Sa Calobra!", "mallorca_sa_calobra", pace=3600 / 21, hr=139, stops=1.2)
    d.add((s + timedelta(days=1)).replace(hour=10), "Ride", "Cap de Formentor", "mallorca_formentor", pace=3600 / 24, hr=131, stops=1.15)
    d.add((s + timedelta(days=3)).replace(hour=9, minute=30), "Ride", "Formentor again, windier", "mallorca_formentor", pace=3600 / 22.5, hr=134, stops=1.1)
    s = trips["lakes"][0]
    d.add(s.replace(hour=8, minute=40), "Hike", "Helvellyn via Striding Edge", "lake_district_helvellyn", pace=1150, hr=121, stops=1.3)
    d.add((s + timedelta(days=2)).replace(hour=10, minute=15), "Hike", "Catbells", "lake_district_catbells", pace=900, hr=114, stops=1.25)
    s = trips["nyc"][0]
    for i, h in ((1, 7), (3, 7)):
        d.add((s + timedelta(days=i)).replace(hour=h, minute=10), "Run", "Central Park loop", "new_york_central_park",
              pace=340 * fitness(s, end), hr=146)
    s = trips["barcelona"][0]
    d.add((s + timedelta(days=1)).replace(hour=8), "Run", "Barceloneta beach run", "barcelona_beach", pace=338 * fitness(s, end), hr=149)
    d.add((s + timedelta(days=2)).replace(hour=8, minute=20), "Run", "Montjuïc hills", "barcelona_montjuic", pace=360 * fitness(s, end), hr=154)
    s = trips["ski"][0]
    for i in range(1, 6):   # ski days recorded without GPS: counted in the calendar, shown as one pin on the map
        d.add((s + timedelta(days=i)).replace(hour=9, minute=30), "AlpineSki", "Ski day", km=0, pace=None, hr=None)
        d.store["meta"][list(d.store["meta"])[-1]]["moving"] = R.randint(4, 6) * 3600

    store = d.store
    store["all_ids"] = sorted(store["meta"])
    pins = [{"name": "Ski week in the Alps", "sport": "Ski", "date": s.strftime("%Y-%m-%d"), "dates": f"{s:%d %b} - {s + timedelta(days=6):%d %b %Y}",
             "km": 0, "lat": 45.2980, "lng": 6.5800, "country": "France", "note": "No GPS: shown as a pin"}]
    config = {"places": [
        {"name": "London", "bounds": [[51.28, -0.51], [51.70, 0.33]], "country": "United Kingdom"},
        {"name": "Surrey Hills", "bounds": [[51.15, -0.60], [51.28, -0.10]], "country": "United Kingdom"},
        {"name": "Lake District", "bounds": [[54.30, -3.40], [54.70, -2.70]], "country": "United Kingdom"},
        {"name": "Mallorca", "bounds": [[39.25, 2.30], [40.00, 3.50]], "country": "Spain"},
        {"name": "Barcelona", "bounds": [[41.32, 2.05], [41.47, 2.25]], "country": "Spain"},
        {"name": "New York", "bounds": [[40.68, -74.05], [40.88, -73.90]], "country": "United States"},
        {"name": "Europe", "bounds": [[35, -11], [60, 20]]}],
        "countries": [{"name": "United Kingdom", "boxes": [[[49.9, -8.2], [60.9, 1.8]]]},
                      {"name": "Spain", "boxes": [[[36.0, -9.3], [43.8, 4.4]]]},
                      {"name": "France", "boxes": [[[42.3, -4.8], [51.1, 8.2]]]},
                      {"name": "United States", "boxes": [[[24.5, -125], [49.4, -66.9]]]}],
        "start_view": {"center": [51.53, -0.11], "zoom": 11}}
    json.dump(store, open(os.path.join(OUT, "tracks-synced.json"), "w", encoding="utf-8"))
    json.dump({"pins": pins, "races": d.races, "race_km": d.race_km}, open(os.path.join(OUT, "manual-additions.json"), "w", encoding="utf-8"))
    json.dump(config, open(os.path.join(OUT, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"Demo data: {len(store['meta'])} made-up activities ({len(store['tracks'])} with GPS) in {OUT}")
    return OUT


if __name__ == "__main__":
    main()
