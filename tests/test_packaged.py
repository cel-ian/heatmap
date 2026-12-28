"""The downloadable app keeps its code and its data in two different folders. These tests run the real
update in that layout: in beta.2, exports were looked for next to the code and never imported."""
import json, os, shutil, subprocess, sys, tempfile, unittest, zipfile

CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD_NAME = "</script><script>window.HACKED=1</script><!--<script>"

# what PyInstaller sets in the packaged app, then the same update as the hourly job
RUN = """
import os, sys
sys.frozen, sys._MEIPASS = True, sys.argv[1]
sys.path.insert(0, sys._MEIPASS)
import app_paths, heatmap
heatmap.update()
import import_apple_health, import_garmin, import_samsung, import_strava_export
for m in (import_apple_health, import_garmin, import_samsung, import_strava_export):
    assert m.HERE == app_paths.DATA_DIR, m.__name__
print("DATA_DIR=" + app_paths.DATA_DIR)
"""


def data_dir(home):
    if sys.platform == "darwin": return os.path.join(home, "Library", "Application Support", "heatmap")
    return os.path.join(home, "heatmap")


class PackagedApp(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.data = data_dir(self.home)
        folder = os.path.join(self.data, "add-strava-export")
        os.makedirs(folder)
        gpx = "<gpx><trk><trkseg>" + "".join(
            f'<trkpt lat="{48.85 + i * 0.001:.4f}" lon="2.35"><time>2026-06-03T08:{i:02d}:00Z</time></trkpt>' for i in range(30)
        ) + "</trkseg></trk></gpx>"
        with zipfile.ZipFile(os.path.join(folder, "export.zip"), "w") as z:
            z.writestr("activities.csv", "Activity ID,Activity Date,Activity Name,Activity Type,Activity Description,"
                       f'Elapsed Time,Distance,Filename\n1,"Jun 3, 2026, 8:00:00 AM",{BAD_NAME},Run,,1740,3.2,activities/1.gpx\n')
            z.writestr("activities/1.gpx", gpx)

    def test_export_reaches_the_map_and_names_stay_text(self):
        env = dict(os.environ, HOME=self.home, LOCALAPPDATA=self.home, XDG_DATA_HOME=self.home,
                   HEATMAP_NO_OPEN="1", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-c", RUN, CODE], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("DATA_DIR=" + self.data, r.stdout)
        with open(os.path.join(self.data, "import-strava-export.json"), encoding="utf-8") as f: out = json.load(f)
        self.assertEqual(list(out["tracks"]), ["1"])
        with open(os.path.join(self.data, "heatmap.html"), encoding="utf-8") as f: html = f.read()
        self.assertIn("window.HACKED=1", html)                 # the activity is on the page...
        self.assertNotIn("<script>window.HACKED", html)        # ...as text, not as code
        with open(os.path.join(CODE, "template.html"), encoding="utf-8") as f:
            self.assertEqual(html.count("</script>"), f.read().count("</script>"))
        self.assertFalse(os.path.exists(os.path.join(CODE, "import-strava-export.json")))


if __name__ == "__main__":
    unittest.main()
