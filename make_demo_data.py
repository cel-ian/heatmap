"""Fake sample data for the demo: `python build_heatmap.py --demo` -> heatmap-demo.html

Writes demo/ (gitignored) in the same shape as the real files: tracks-synced.json,
manual-additions.json, config.json. Everything is random (fixed seed) around a demo city.
"""
import json, math, os, random
from datetime import datetime, timedelta

import build_heatmap as b

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "demo")
CENTER = (49.2800, -123.1200)   # demo city (Vancouver area), unrelated to any real user
R = random.Random(42)


def offset(lat, lng, north_m, east_m):
    return lat + north_m / 111_320, lng + east_m / (111_320 * math.cos(math.radians(lat)))


def loop(center, radius_m, wobble, n=120):
    """A closed, wobbly loop: looks like a run around a park/neighbourhood."""
    phase = R.random() * 6.28
    pts = []
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        r = radius_m * (1 + wobble * math.sin(3 * a + phase) + 0.05 * math.sin(11 * a))
        pts.append(offset(*center, r * math.sin(a), r * math.cos(a)))
    return pts


def out_and_back(start, bearing_deg, length_m, n=150):
    pts, (lat, lng) = [], start
    b_ = math.radians(bearing_deg)
    for i in range(n):
        b_ += R.uniform(-0.12, 0.12)
        lat, lng = offset(lat, lng, length_m / n * math.cos(b_), length_m / n * math.sin(b_))
        pts.append((lat, lng))
    return [start] + pts + pts[::-1]


def jitter(pts, m=6):
    return [offset(la, ln, R.gauss(0, m), R.gauss(0, m)) for la, ln in pts]


ROUTES = {
    "Run": [loop(offset(*CENTER, 800, -1500), 900, .15), loop(offset(*CENTER, -600, 300), 1400, .2),
            loop(offset(*CENTER, 200, 1200), 600, .1), out_and_back(offset(*CENTER, -300, -200), 250, 5000)],
    "Ride": [out_and_back(CENTER, 20, 18000), loop(offset(*CENTER, 2500, 500), 5000, .25),
             out_and_back(CENTER, 120, 15000)],
    "Hike": [loop(offset(*CENTER, 9000, 1500), 2200, .3)],
}
NAMES = {"Run": ["Morning Run", "Easy loop", "Tempo by the water", "Lunch Run", "Long run", "Intervals"],
         "Ride": ["Afternoon Ride", "Coffee ride", "Hill repeats"], "Hike": ["Trail day", "Sunday hike"]}
EFFORT_DIST = [("400m", .4), ("1K", 1), ("1 mile", 1.609), ("5K", 5), ("10K", 10), ("Half-Marathon", 21.0975)]


def main():
    os.makedirs(OUT, exist_ok=True)
    store = {"tracks": {}, "no_gps": [], "meta": {}, "efforts": {}}
    races = {}
    day = datetime.now().replace(hour=7, minute=30, second=0, microsecond=0) - timedelta(days=730)
    aid = 1000
    first = day
    while day < datetime.now():
        day += timedelta(days=R.choice([1, 1, 2, 2, 3]))
        if day > datetime.now(): break
        aid += 1
        sport = R.choices(["Run", "Ride", "Hike", "Swim"], [6, 3, 1, 1])[0]
        start = day + timedelta(hours=R.choice([0, 3, 10, 11]), minutes=R.randint(0, 50))
        x = (day - first).days / 730   # 0 -> 1 over two years: faster overall, with ups and downs
        fitness = 1 - 0.1 * x + 0.05 * math.sin(x * 11)
        if sport == "Swim":   # no GPS: stats only
            km = round(R.uniform(1, 2.5), 2); moving = int(km * 1500)
            store["no_gps"].append(str(aid))
            store["meta"][str(aid)] = {"name": "Pool swim", "start": start.strftime("%Y-%m-%dT%H:%M"), "sport": "Swim",
                                       "km": km, "moving": moving, "elapsed": moving + 300, "elev": 0, "hr": 130, "gps": False, "race": False}
            continue
        race = sport == "Run" and R.random() < 0.04
        pts = jitter(ROUTES["Run"][3] if race else R.choice(ROUTES[sport]))   # races: the 10 km out-and-back
        km = b.km(pts)
        pace = {"Run": 330, "Ride": 130, "Hike": 720}[sport] * fitness * R.uniform(.92, 1.12)   # seconds per km
        moving = int(km * pace)
        name = ("City 10K" if race else R.choice(NAMES[sport]))
        store["tracks"][str(aid)] = {"id": str(aid), "name": name, "date": start.strftime("%Y-%m-%d"), "sport": sport,
                                     "km": km, "polyline": b.encode_polyline(b.thin(pts))}
        store["meta"][str(aid)] = {"name": name, "start": start.strftime("%Y-%m-%dT%H:%M"), "sport": sport, "km": km,
                                   "moving": moving, "elapsed": int(moving * 1.05), "elev": int(km * R.uniform(3, 15)),
                                   "hr": round(R.uniform(135, 165), 1), "gps": True, "race": race}
        if sport == "Run":
            store["efforts"][str(aid)] = [[n, int(d * pace * (d / km) ** .06 * (0.97 if race else 1) * R.uniform(.94, 1.04))]
                                          for n, d in EFFORT_DIST if d <= km]
        if race: races[str(aid)] = None
    store["all_ids"] = sorted(store["meta"])
    pins = [{"name": "Ski weekend", "sport": "Ski", "date": (datetime.now() - timedelta(days=300)).strftime("%Y-%m-%d"),
             "dates": "2 days", "km": 0, "lat": CENTER[0] + 0.3, "lng": CENTER[1] + 0.1, "country": "Canada",
             "note": "No GPS: shown as a pin"}]
    ctr_n, ctr_e = CENTER
    config = {"places": [
        {"name": "Downtown", "bounds": [[ctr_n - 0.03, ctr_e - 0.05], [ctr_n + 0.03, ctr_e + 0.05]], "country": "Canada"},
        {"name": "North Shore", "bounds": [[ctr_n + 0.03, ctr_e - 0.1], [ctr_n + 0.2, ctr_e + 0.1]], "country": "Canada"},
        {"name": "Region", "bounds": [[ctr_n - 0.3, ctr_e - 0.4], [ctr_n + 0.4, ctr_e + 0.4]]}],
        "countries": [{"name": "Canada", "boxes": [[[48.3, -139], [60, -114]]]}]}
    json.dump(store, open(os.path.join(OUT, "tracks-synced.json"), "w", encoding="utf-8"))
    json.dump({"pins": pins, "races": races}, open(os.path.join(OUT, "manual-additions.json"), "w", encoding="utf-8"))
    json.dump(config, open(os.path.join(OUT, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"Demo data: {len(store['meta'])} fake activities in {OUT}")
    return OUT


if __name__ == "__main__":
    main()
