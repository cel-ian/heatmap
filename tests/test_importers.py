"""Importers (Apple Health, Garmin) and the build, on small made-up exports.

Shaped like real exports, including their quirks: Apple's malformed header (iOS 14+), Mac junk
files in zips, Garmin's nested zips, duplicate copies and units (cm, ms).
If HEATMAP_SAMPLES points to a folder of real public sample files (CI downloads them), they are
tested too.
"""
import io, json, os, shutil, sys, tempfile, unittest, zipfile
from unittest import mock
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import build_heatmap as b, importers_common as c, import_apple_health as apple, import_garmin as garmin  # noqa: E402


def gpx(lat, lng, t0="2025-05-01T05", n=20, kind="running"):
    pts = "".join(f'<trkpt lat="{lat + i * 0.001}" lon="{lng + i * 0.0005}"><time>{t0}:{i:02d}:00Z</time></trkpt>' for i in range(n))
    return f'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Test</name><type>{kind}</type><trkseg>{pts}</trkseg></trk></gpx>'


APPLE_XML = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE HealthData [
  <!ATTLIST VisionPrescription
    brand CDATA #IMPLIED
  <!ELEMENT RightEye EMPTY>
]>
<HealthData locale="en_US"><ExportDate value="2025-06-01 10:00:00 +0200"/><Record type="x" value="1"/>
<Workout workoutActivityType="HKWorkoutActivityTypeRunning" duration="30" durationUnit="min" startDate="2025-05-01 07:30:00 +0200" endDate="2025-05-01 08:00:00 +0200">
 <WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="5.1" unit="km"/>
 <WorkoutStatistics type="HKQuantityTypeIdentifierHeartRate" average="150" unit="count/min"/>
 <WorkoutRoute><FileReference path="/workout-routes/route_2025-05-01_7.30am.gpx"/></WorkoutRoute></Workout>
<Workout workoutActivityType="HKWorkoutActivityTypeCycling" duration="1" durationUnit="h" totalDistance="20" totalDistanceUnit="mi" startDate="2025-05-02 18:00:00 +0200" endDate="x"/>
<Workout workoutActivityType="HKWorkoutActivityTypeYoga" duration="40" durationUnit="min" startDate="2025-05-04 18:00:00 +0200" endDate="x"/>
</HealthData>'''


class Sandbox(unittest.TestCase):
    """Each test runs in an empty temporary folder, like a fresh install."""
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.patches = [mock.patch.object(c, "HERE", self.dir),
                        mock.patch.object(apple, "FOLDER", os.path.join(self.dir, "add-apple")),
                        mock.patch.object(garmin, "FOLDER", os.path.join(self.dir, "add-garmin"))]
        for p in self.patches: p.start()

    def tearDown(self):
        for p in self.patches: p.stop()
        shutil.rmtree(self.dir)

    def result(self, name):
        return json.load(open(os.path.join(self.dir, name), encoding="utf-8"))


class AppleHealth(Sandbox):
    def make_zip(self):
        os.makedirs(apple.FOLDER)
        with zipfile.ZipFile(os.path.join(apple.FOLDER, "export.zip"), "w") as z:
            z.writestr("apple_health_export/export.xml", APPLE_XML)
            z.writestr("apple_health_export/export_cda.xml", "<x/>")
            z.writestr("__MACOSX/apple_health_export/._export.xml", b"\x00\x05junk")
            z.writestr("apple_health_export/workout-routes/route_2025-05-01_7.30am.gpx", gpx(49.28, -123.12))

    def test_import(self):
        self.make_zip()
        json.dump({"sports": ["Run", "Ride", "Hike", "Swim", "Ski"]}, open(os.path.join(self.dir, "config.json"), "w"))
        apple.main()
        meta = self.result("import-apple.json")["meta"]
        self.assertEqual(len(meta), 2)                       # yoga skipped: "Everything else" not ticked
        run = next(v for v in meta.values() if v["sport"] == "Run")
        ride = next(v for v in meta.values() if v["sport"] == "Ride")
        self.assertEqual(run["start"], "2025-05-01T07:30:00")  # local time, as on the phone
        self.assertEqual((run["km"], run["moving"], run["hr"], run["gps"]), (5.1, 1800, 150.0, True))
        self.assertEqual((ride["km"], ride["moving"], ride["gps"]), (32.19, 3600, False))   # miles and hours converted

    def test_skips_what_is_on_strava(self):
        self.make_zip()
        json.dump({"meta": {"1": {"start": "2025-05-01T07:40", "elapsed": 600}}},
                  open(os.path.join(self.dir, "tracks-synced.json"), "w"))
        apple.main()
        self.assertEqual([v["sport"] for v in self.result("import-apple.json")["meta"].values()], ["Ride", "Yoga"])


class Garmin(Sandbox):
    def test_import(self):
        os.makedirs(garmin.FOLDER)
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as z:
            z.writestr("garminuser_1.gpx", gpx(49.3, -123.1, "2025-06-01T06"))
        summary = {"summarizedActivitiesExport": [
            {"name": "Treadmill", "activityType": {"typeKey": "treadmill_running"}, "startTimeLocal": 1749110400000.0,
             "duration": 1800000.0, "distance": 500000.0, "elevationGain": 1200.0, "avgHr": 140.0},
            {"name": "Yoga", "activityType": "yoga", "startTimeLocal": 1749200000000, "duration": 1800000},
            {"name": "Same as the GPX file", "activityType": "running", "startTimeLocal": 1748757900000, "duration": 600000}]}
        with zipfile.ZipFile(os.path.join(garmin.FOLDER, "export.zip"), "w") as z:
            z.writestr("DI_CONNECT/DI-Connect-Uploaded-Files/UploadedFiles_0-_Part1.zip", inner.getvalue())
            z.writestr("DI_CONNECT/DI-Connect-Uploaded-Files/UploadedFiles_0-_Part2.zip", inner.getvalue())  # same file again
            z.writestr("__MACOSX/DI_CONNECT/._user_0_summarizedActivities.json", b"\x00junk")
            z.writestr("DI_CONNECT/DI-Connect-Fitness/user_0_summarizedActivities.json", json.dumps(summary))
        json.dump({"sports": ["Run", "Ride", "Hike", "Swim", "Ski"]}, open(os.path.join(self.dir, "config.json"), "w"))
        utc = lambda t, utc=False: datetime.fromisoformat(t.replace("Z", "")[:19])   # read GPX times as if this computer were on UTC
        with mock.patch.object(b, "local_time", utc):
            garmin.main()
        meta = list(self.result("import-garmin.json")["meta"].values())
        self.assertEqual(sorted(v["name"] for v in meta), ["Test", "Treadmill"])   # duplicate, yoga and repeat skipped
        tread = next(v for v in meta if v["name"] == "Treadmill")
        self.assertEqual((tread["km"], tread["moving"], tread["elev"], tread["gps"]), (5.0, 1800, 12, False))   # cm, ms
        self.assertEqual(tread["start"], "2025-06-05T08:00:00")

    @unittest.skipUnless(os.environ.get("HEATMAP_SAMPLES"), "real sample files: CI only")
    def test_real_fit_files(self):
        """Real Garmin watch files (fitdecode test files). Values checked against the FIT SDK."""
        d = os.environ["HEATMAP_SAMPLES"]
        r = garmin.read_fit(open(os.path.join(d, "20200813_run_garmin_fenix_6.fit"), "rb").read())
        self.assertEqual(r["sport"], "running")
        self.assertAlmostEqual(r["km"], 6.45, places=2)
        self.assertEqual(round(r["secs"]), 1711)
        self.assertEqual(r["start"].strftime("%Y-%m-%d %H:%M"), "2020-08-13 18:04")   # local time (UTC-4)
        self.assertGreater(len(r["pts"]), 100)
        tri = os.path.join(d, "20191117_tri_garmin_fenix_3_hr.fit")
        if os.path.exists(tri):     # triathlon: one activity per leg, each with its own part of the GPS track
            legs = garmin.read_fit(open(tri, "rb").read())["legs"]
            self.assertEqual([x["sport"] for x in legs], ["swimming", "cycling", "running"])
            self.assertAlmostEqual(b.km(legs[1]["pts"]), legs[1]["km"], delta=0.3)
        zwift = os.path.join(d, "20210218_zwift_bike_race.fit")
        if os.path.exists(zwift):   # virtual ride: no map track, and the real date (Zwift leaves local time empty)
            r = garmin.read_fit(open(zwift, "rb").read())
            self.assertEqual((r["pts"], r["start"].strftime("%Y-%m-%d")), ([], "2021-02-18"))


class Choices(Sandbox):
    """The sports and 'activities without GPS' picked on the welcome page."""
    def config(self, **cfg):
        json.dump(cfg, open(os.path.join(self.dir, "config.json"), "w"))

    def test_wanted(self):
        cfg = {"sports": ["Run", "Hike"], "no_gps": False}
        self.assertTrue(b.wanted("TrailRun", True, cfg))
        self.assertTrue(b.wanted("Walk", True, cfg))
        self.assertFalse(b.wanted("Run", False, cfg))          # no GPS, not wanted
        self.assertFalse(b.wanted("Biking", True, cfg))        # Garmin's name for cycling
        self.assertTrue(b.wanted("Biking", True, {}))          # no choice made yet: everything

    def test_importers_skip_unpicked_sports(self):
        from datetime import datetime
        self.config(sports=["Run"], no_gps=True)
        out = {"meta": {}, "tracks": {}}
        pts = [(51.5, -0.1), (51.51, -0.1)]
        c.add(out, "a", "Run", "Running", datetime(2025, 1, 1), 1.1, 400, pts)
        c.add(out, "b", "Ride", "Cycling", datetime(2025, 1, 2), 1.1, 200, pts)
        c.add(out, "c", "Treadmill", "Running", datetime(2025, 1, 3), 5, 1500)
        self.assertEqual(sorted(out["meta"]), ["a", "c"])

    def test_imported_sport_kept_without_strava(self):
        """No Strava sync: an imported swim stays a swim (it used to become 'Other')."""
        self.config(sports=["Swim"])
        pts = [(51.5, -0.1), (51.501, -0.1)]
        json.dump({"meta": {"s": {"name": "Lake swim", "start": "2025-07-01T08:00:00", "sport": "Swimming", "km": 0.11,
                                  "moving": 180, "elapsed": 180, "elev": 0, "hr": None, "gps": True, "race": False}},
                   "tracks": {"s": {"id": "s", "name": "Lake swim", "sport": b.norm_sport("Swimming"), "date": "2025-07-01T08:00:00",
                                    "km": 0.11, "polyline": b.encode_polyline(pts)}}},
                  open(os.path.join(self.dir, "import-garmin.json"), "w"))
        out = os.path.join(self.dir, "heatmap.html")
        b.main(self.dir, out)
        self.assertIn('"cal": "Swim"', open(out, encoding="utf-8").read())

    def test_everything_else(self):
        """Yoga from Apple Health comes in as 'Other' when 'Everything else' is ticked."""
        AppleHealth.make_zip(self)
        apple.main()
        sports = sorted(v["sport"] for v in self.result("import-apple.json")["meta"].values())
        self.assertIn("Yoga", sports)
        self.assertEqual(b.calendar_sport("Yoga"), "Other")

    def test_gpx_time_is_local(self):
        from datetime import timezone
        self.assertEqual(b.local_time("2018-11-07T22:30:26.000Z"),
                         datetime(2018, 11, 7, 22, 30, 26, tzinfo=timezone.utc).astimezone().replace(tzinfo=None))

    def test_guess_sport(self):
        line = lambda km: [(51.5, -0.1), (51.5 + km / 111.2, -0.1)]
        self.assertEqual(c.guess_sport(line(5), 1800), "Run")      # 10 km/h
        self.assertEqual(c.guess_sport(line(20), 2400), "Ride")    # 30 km/h
        self.assertEqual(c.guess_sport(line(3), 3600), "Hike")     # 3 km/h


class Build(Sandbox):
    def test_demo_builds(self):
        import make_demo_data
        with mock.patch.object(make_demo_data, "OUT", os.path.join(self.dir, "demo")):
            out = os.path.join(self.dir, "index.html")
            b.main(make_demo_data.main(), out)
        html = open(out, encoding="utf-8").read()
        for placeholder in ("/*DATA*/", "/*ACTS*/", "/*EFFORTS*/", "/*PINS*/", "/*CONFIG*/", "__BUILT__"):
            self.assertNotIn(placeholder, html)

    def test_polyline_roundtrip(self):
        pts = [(49.28, -123.12), (49.2812, -123.1187), (49.29, -123.1)]
        self.assertEqual(b.decode_polyline(b.encode_polyline(pts)), pts)


if __name__ == "__main__":
    unittest.main()
