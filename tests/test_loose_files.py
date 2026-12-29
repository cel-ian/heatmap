"""Single files in add-tracks/, damaged files, and saving in one go."""
import contextlib, io, json, os, re, shutil, sys, tempfile, unittest, zipfile
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_paths, build_heatmap as b, heatmap, import_garmin, importers_common as c, loose_files  # noqa: E402

DAY = datetime(2026, 11, 5, 12)


def gpx(start=DAY, sport="running", name="Loose", lat=48.85, points=200, seconds=12, header=""):
    kind = f"<type>{sport}</type>" if sport else ""
    pts = "".join(f'<trkpt lat="{lat + i * 0.0003:.6f}" lon="2.35">' +
                  (f"<time>{start + timedelta(seconds=seconds * i):%Y-%m-%dT%H:%M:%SZ}</time>" if start else "") + "</trkpt>"
                  for i in range(points))
    return f"<gpx>{header}<trk><name>{name}</name>{kind}<trkseg>{pts}</trkseg></trk></gpx>"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def put(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f: f.write(text)
        return path

    def build(self):
        out = os.path.join(self.dir, "heatmap.html")
        with contextlib.redirect_stdout(io.StringIO()) as log: b.main(self.dir, out)
        self.log = log.getvalue()
        with open(out, encoding="utf-8") as f: html = f.read()
        get = lambda v: json.JSONDecoder().raw_decode(html, re.search(rf"const {v}\s*=\s*", html).end())[0]
        return {t["id"]: t for t in get("DATA")}, {a["id"]: a for a in get("ACTS")}, get("EFFORTS")

    def synced(self, start=None, gps=True, sport="Run"):
        local = start or b.local_time(f"{DAY:%Y-%m-%dT%H:%M:%SZ}")
        meta = {"name": "On Strava", "start": f"{local:%Y-%m-%dT%H:%M}", "sport": sport, "km": 6.6, "moving": 2388,
                "elapsed": 2388, "elev": 0, "gps": gps, "race": False}
        track = {"id": "7", "name": "On Strava", "date": meta["start"][:10], "sport": sport, "km": 6.6, "polyline": "_p~iF~ps|U_ulLnnqC"}
        self.put("tracks-synced.json", json.dumps({"tracks": {"7": track} if gps else {}, "no_gps": [] if gps else ["7"],
                                                   "all_ids": ["7"], "meta": {"7": meta}, "efforts": {}}))


class LooseFiles(Base):
    def test_counts_like_any_other_activity(self):
        self.synced(datetime(2026, 10, 1, 9))
        self.put("add-tracks/run.gpx", gpx())
        data, acts, efforts = self.build()
        self.assertEqual(set(data), {"7", "run"}); self.assertEqual(set(acts), {"7", "run"})
        self.assertEqual(acts["run"]["elapsed"], 199 * 12)
        self.assertIn("5K", dict(efforts["run"]))

    def test_activity_already_there_is_not_added_twice(self):
        self.synced()
        self.put("add-tracks/run.gpx", gpx()); self.put("add-tracks/no-sport.gpx", gpx(sport=""))
        data, acts, _ = self.build()
        self.assertEqual((set(data), set(acts)), ({"7"}, {"7"})); self.assertEqual(acts["7"]["name"], "On Strava")
        self.assertIn("2 files left out", self.log)

    def test_same_run_twice_in_the_folder(self):
        self.put("add-tracks/a.gpx", gpx()); self.put("add-tracks/b.gpx", gpx(name="Copy"))
        self.assertEqual(set(self.build()[0]), {"a"})

    def test_names_with_dots_and_same_name_in_two_folders(self):
        for i, n in enumerate(("5.3km.gpx", "5.8km.gpx", "x/run.gpx", "y/run.gpx")):
            self.put("add-tracks/" + n, gpx(DAY + timedelta(days=i)))
        self.assertEqual(set(self.build()[0]), {"5.3km", "5.8km", "run", "run-2"})

    def test_file_named_like_an_activity_gives_it_a_line(self):
        self.synced(gps=False)
        self.put("add-tracks/7.gpx", gpx(sport=""))
        data, acts, _ = self.build()
        self.assertEqual((set(data), set(acts)), ({"7"}, {"7"}))
        self.assertTrue(acts["7"]["gps"]); self.assertEqual((acts["7"]["name"], data["7"]["sport"]), ("On Strava", "Run"))

    def test_swim_stays_a_swim(self):
        self.put("add-tracks/swim.gpx", gpx(sport="open_water_swimming"))
        self.assertEqual(self.build()[1]["swim"]["cal"], "Swim")

    def test_route_without_times_is_only_on_the_map(self):
        self.put("config.json", '{"sports": ["Run"]}')
        self.put("add-tracks/route.gpx", gpx(start=None, sport="", header="<metadata><time>2026-01-02T10:00:00Z</time></metadata>"))
        data, acts, _ = self.build()
        self.assertEqual((set(data), acts), ({"route"}, {}))

    def test_export_date_in_the_header_is_not_the_start(self):
        self.put("add-tracks/run.gpx", gpx(header="<metadata><time>2027-01-02T10:00:00Z</time></metadata>"))
        self.assertTrue(self.build()[1]["run"]["start"].startswith("2026-11-05"))

    def test_files_are_read_once_and_again_when_they_change(self):
        path = self.put("add-tracks/run.gpx", gpx())
        first = self.build()
        with mock.patch.object(loose_files, "read", side_effect=AssertionError): self.assertEqual(self.build(), first)
        self.put("add-tracks/run.gpx", gpx(points=100))
        self.assertNotEqual(self.build()[1], first[1])
        os.remove(path); self.assertEqual(self.build()[0], {})


class SameRunFromTwoApps(unittest.TestCase):
    def test_strava_wins(self):
        run = lambda name, km, source: {"name": name, "start": "2026-11-05T09:00:00", "sport": "Run", "km": km, "moving": 2388,
                                        "elapsed": 2388, "gps": True, "source": source}
        for source in ("strava-export", None):
            self.assertEqual(b.find_duplicates({"s": run("Morning Run", 6.6, source), "g": run("City loop", 6.64, "garmin")}), {"g"})


class Disconnect(Base):
    def test_delete_all_leaves_nothing(self):
        import strava_sync
        for n in ("tracks-synced.json", "tracks-synced.json.bak", "tracks-files-cache.json", "import-garmin.json", ".import-state.json",
                  "config.json", "heatmap.html"): self.put(n, "{}")
        with mock.patch.object(heatmap, "HERE", self.dir), mock.patch.object(heatmap, "PREVIOUS", os.path.join(self.dir, "previous")), \
                mock.patch.object(heatmap, "ask", return_value=True), mock.patch.object(strava_sync, "unschedule"), \
                mock.patch.object(strava_sync, "disconnect"), contextlib.redirect_stdout(io.StringIO()):
            heatmap.disconnect()
        self.assertEqual(os.listdir(self.dir), [])


class HeartRate(Base):
    def test_values_saved_by_older_versions_are_erased(self):
        for n in ("tracks-synced.json", "tracks-synced.json.bak", "import-apple.json", "samsung.json"):
            self.put(n, '{"meta": {"1": {"name": "Run", "hr": 150.0}}, "tracks": {"1": {}}}')
        with mock.patch.object(heatmap, "HERE", self.dir): heatmap.forget_heart_rate()
        for n in os.listdir(self.dir):
            self.assertEqual(app_paths.load_json(os.path.join(self.dir, n)), {"meta": {"1": {"name": "Run"}}, "tracks": {"1": {}}}, n)


class DamagedFiles(Base):
    def test_one_bad_zip_inside_a_garmin_export(self):
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as z: z.writestr("run.gpx", gpx())
        folder = os.path.join(self.dir, "add-garmin"); os.makedirs(folder)
        with zipfile.ZipFile(os.path.join(folder, "export.zip"), "w") as z:
            z.writestr("bad.zip", b"PK broken"); z.writestr("good.zip", inner.getvalue())
        with mock.patch.object(import_garmin, "FOLDER", folder), mock.patch.object(c, "HERE", self.dir), \
                contextlib.redirect_stdout(io.StringIO()) as log:
            import_garmin.main()
        self.assertEqual(len(app_paths.load_json(os.path.join(self.dir, "import-garmin.json"))["tracks"]), 1)
        self.assertIn("bad.zip", log.getvalue())

    def test_damaged_data_is_never_taken_for_empty(self):
        path = self.put("tracks-synced.json", '{"tracks": {"1"')
        with self.assertRaisesRegex(ValueError, "left as it is"): app_paths.load_json(path, {})
        app_paths.save_json(path, {"a": 1}, backup=True)
        self.put("tracks-synced.json", '{"a"')
        self.assertEqual(app_paths.load_json(path), {"a": 1})

    def test_failed_save_keeps_the_old_file(self):
        path = os.path.join(self.dir, "x.json"); app_paths.save_json(path, [1])
        with self.assertRaises(TypeError): app_paths.save_json(path, [object()])
        with mock.patch.object(app_paths.os, "fsync", side_effect=OSError), self.assertRaises(OSError): app_paths.save_json(path, [2])
        self.assertEqual(app_paths.load_json(path), [1])

    def test_damaged_import_is_made_again(self):
        with mock.patch.object(heatmap, "HERE", self.dir):
            self.assertFalse(heatmap.imported("garmin"))
            self.put("import-garmin.json", '{"meta"'); self.assertFalse(heatmap.imported("garmin"))
            self.put("import-garmin.json", "{}"); self.assertTrue(heatmap.imported("garmin"))


if __name__ == "__main__":
    unittest.main()
