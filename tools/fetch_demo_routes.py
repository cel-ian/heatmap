"""Compute the demo's routes on real streets and paths (run once; the result is committed).

Uses the free OpenStreetMap routing service of FOSSGIS (routing.openstreetmap.de), foot and bike
profiles. Writes demo_routes.json: {name: {"profile", "polyline"}}.
Route data (c) OpenStreetMap contributors, ODbL.
    python tools/fetch_demo_routes.py
"""
import json, os, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "demo_routes.json")
URL = "https://routing.openstreetmap.de/routed-{profile}/route/v1/driving/{coords}?overview=full&geometries=polyline"

HOME = (51.5517, -0.0985)   # the made-up runner lives near Highbury, North London
# name: (profile, [(lat, lng), ...]) waypoints, routed along real paths
ROUTES = {
    # --- everyday London runs
    "highbury_clissold": ("foot", [HOME, (51.5614, -0.0880), (51.5590, -0.0800), (51.5580, -0.0920), HOME]),
    "canal_victoria_park": ("foot", [HOME, (51.5335, -0.1035), (51.5360, -0.0700), (51.5363, -0.0390), (51.5420, -0.0610), HOME]),
    "finsbury_park": ("foot", [HOME, (51.5640, -0.1050), (51.5690, -0.1010), (51.5660, -0.0990), HOME]),
    "hampstead_heath": ("foot", [HOME, (51.5560, -0.1340), (51.5600, -0.1590), (51.5713, -0.1676), (51.5650, -0.1500), (51.5560, -0.1340), HOME]),
    "regents_primrose": ("foot", [HOME, (51.5335, -0.1035), (51.5270, -0.1450), (51.5313, -0.1570), (51.5390, -0.1610), (51.5360, -0.1450), HOME]),
    "thames_long": ("foot", [HOME, (51.5335, -0.1035), (51.5098, -0.1043), (51.5008, -0.1218), (51.5055, -0.0754), (51.5230, -0.0800), HOME]),
    "highbury_fields_lap": ("foot", [(51.5490, -0.1030), (51.5470, -0.1010), (51.5455, -0.1035), (51.5480, -0.1050), (51.5490, -0.1030)]),
    "hyde_park_lunch": ("foot", [(51.5136, -0.1400), (51.5073, -0.1657), (51.5050, -0.1740), (51.5030, -0.1600), (51.5100, -0.1520), (51.5136, -0.1400)]),
    # --- races (approximate courses on real streets)
    "london_marathon": ("foot", [(51.4690, 0.0090), (51.4800, 0.0300), (51.4915, 0.0770), (51.4870, 0.0330), (51.4826, -0.0096),
                                 (51.4930, -0.0400), (51.5010, -0.0330), (51.5040, -0.0420), (51.5010, -0.0520), (51.5055, -0.0754), (51.5110, -0.0390), (51.5050, -0.0200),
                                 (51.4900, -0.0100), (51.4870, -0.0200), (51.5000, -0.0280), (51.5110, -0.0390), (51.5080, -0.0740),
                                 (51.5098, -0.1043), (51.5008, -0.1218), (51.5040, -0.1330)]),
    "hackney_half": ("foot", [(51.5430, -0.0160), (51.5530, -0.0350), (51.5620, -0.0520), (51.5720, -0.0560), (51.5650, -0.0700),
                              (51.5480, -0.0560), (51.5420, -0.0610), (51.5363, -0.0390), (51.5480, -0.0200), (51.5600, -0.0280),
                              (51.5560, -0.0400), (51.5430, -0.0160)]),
    "london_10k": ("foot", [(51.5040, -0.1330), (51.5080, -0.1280), (51.5110, -0.1040), (51.5130, -0.0890), (51.5125, -0.0815),
                            (51.5098, -0.1043), (51.5008, -0.1218), (51.4990, -0.1300), (51.5040, -0.1330)]),
    # --- weekend rides
    "richmond_park": ("bike", [HOME, (51.5000, -0.1500), (51.4700, -0.2100), (51.4555, -0.2470), (51.4182, -0.2850), (51.4483, -0.2950),
                               (51.4555, -0.2470), (51.4700, -0.2100), (51.5000, -0.1500), HOME]),
    "box_hill": ("bike", [HOME, (51.4700, -0.2100), (51.4182, -0.2850), (51.3500, -0.3200), (51.2960, -0.3300), (51.2550, -0.3080),
                          (51.2400, -0.2700), (51.3100, -0.2500), (51.4182, -0.2850), (51.4700, -0.2100), HOME]),
    "epping_forest": ("bike", [HOME, (51.5880, -0.0600), (51.6300, -0.0150), (51.6600, 0.0360), (51.6300, 0.0200), (51.5880, -0.0600), HOME]),
    # --- trips elsewhere
    "barcelona_beach": ("foot", [(41.3780, 2.1925), (41.3870, 2.2000), (41.4040, 2.2150), (41.4110, 2.2210), (41.3870, 2.2000), (41.3780, 2.1925)]),
    "barcelona_montjuic": ("foot", [(41.3780, 2.1925), (41.3750, 2.1770), (41.3640, 2.1650), (41.3680, 2.1520), (41.3740, 2.1680), (41.3780, 2.1925)]),
    "mallorca_sa_calobra": ("bike", [(39.9060, 3.0810), (39.8770, 3.0160), (39.8230, 2.8850), (39.8500, 2.8000), (39.8230, 2.8850), (39.8770, 3.0160), (39.9060, 3.0810)]),
    "mallorca_formentor": ("bike", [(39.9060, 3.0810), (39.9320, 3.1250), (39.9620, 3.2120), (39.9320, 3.1250), (39.9060, 3.0810)]),
    "lake_district_helvellyn": ("foot", [(54.5440, -2.9500), (54.5350, -2.9800), (54.5270, -3.0160), (54.5380, -3.0060), (54.5440, -2.9500)]),
    "lake_district_catbells": ("foot", [(54.5960, -3.1540), (54.5680, -3.1700), (54.5530, -3.1720), (54.5700, -3.1600), (54.5960, -3.1540)]),
    "new_york_central_park": ("foot", [(40.7681, -73.9819), (40.7850, -73.9650), (40.7967, -73.9496), (40.7990, -73.9580), (40.7800, -73.9720), (40.7681, -73.9819)]),
}


def main():
    out = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    for name, (profile, pts) in ROUTES.items():
        if name in out: continue
        coords = ";".join(f"{lng},{lat}" for lat, lng in pts)
        req = urllib.request.Request(URL.format(profile=profile, coords=coords), headers={"User-Agent": "heatmap-demo-route-builder"})
        with urllib.request.urlopen(req, timeout=60) as r:
            route = json.load(r)["routes"][0]
        out[name] = {"profile": profile, "km": round(route["distance"] / 1000, 2), "polyline": route["geometry"]}
        print(f"{name}: {out[name]['km']} km")
        time.sleep(1.5)   # be gentle with the free service
    out = {"_source": "Routes computed on OpenStreetMap data, (c) OpenStreetMap contributors, ODbL. Made-up activities.", **out}
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=0)


if __name__ == "__main__":
    main()
