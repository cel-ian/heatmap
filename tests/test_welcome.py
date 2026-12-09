"""The welcome page server: choices are saved, Strava connects, and other sites can't use it.

Strava itself is faked (no internet) and nothing is scheduled on the computer running the tests.
"""
import http.client, json, os, shutil, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["HEATMAP_NO_OPEN"] = "1"
import heatmap, strava_sync, welcome  # noqa: E402


class WelcomePage(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.server = ThreadingHTTPServer(("localhost", 0), welcome.Handler)
        self.port = self.server.server_address[1]
        self.patches = [mock.patch.object(welcome, "PORT", self.port),
                        mock.patch.object(welcome, "BASE", f"http://localhost:{self.port}"),
                        mock.patch.object(heatmap, "CONFIG", os.path.join(self.dir, "config.json")),
                        mock.patch.object(strava_sync, "ENV", os.path.join(self.dir, ".env")),
                        mock.patch.object(strava_sync, "schedule"), mock.patch.object(strava_sync, "unschedule"),
                        mock.patch.object(strava_sync, "post", return_value={"refresh_token": "fake-refresh"})]
        for p in self.patches: p.start()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
        for p in self.patches: p.stop()
        shutil.rmtree(self.dir)

    def request(self, method, path, body=None, key=True, host=None):
        c = http.client.HTTPConnection("localhost", self.port, timeout=10)
        headers = {"Host": host or f"localhost:{self.port}", "Content-Type": "application/json"}
        if key: headers["X-Key"] = welcome.KEY
        c.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = c.getresponse()
        return r.status, r.getheader("Location"), r.read()

    def test_page_and_state(self):
        status, _, html = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(welcome.KEY.encode(), html)
        state = json.loads(self.request("GET", "/api/state")[2])
        self.assertTrue(state["first_time"])
        self.assertNotIn("client_secret", state)

    def test_other_sites_are_refused(self):
        self.assertEqual(self.request("POST", "/api/save", {"sources": ["files"]}, key=False)[0], 403)
        self.assertEqual(self.request("GET", "/", host="evil.example:80")[0], 403)   # DNS rebinding
        self.assertFalse(os.path.exists(heatmap.CONFIG))

    def test_save_and_connect_strava(self):
        status, _, body = self.request("POST", "/api/save", {
            "sources": ["strava", "garmin"], "sports": ["Run", "Ride"], "no_gps": False, "strava_private": True,
            "hourly": True, "client_id": "12345", "client_secret": "s3cret"})
        nxt = json.loads(body)["next"]
        self.assertTrue(nxt.startswith("https://www.strava.com/oauth/authorize?"))
        self.assertIn("activity%3Aread_all", nxt)
        cfg = json.load(open(heatmap.CONFIG))
        self.assertEqual((cfg["sources"], cfg["sports"], cfg["no_gps"]), (["strava", "garmin"], ["Run", "Ride"], False))
        strava_sync.schedule.assert_called_once()
        # Strava sends the browser back after 'Authorize'
        status, where, _ = self.request("GET", "/strava?code=abc&scope=read,activity:read_all", key=False)
        self.assertEqual((status, where), (302, "/?step=done&strava=ok"))
        env = strava_sync.read_env()
        self.assertEqual((env["CLIENT_ID"], env["CLIENT_SECRET"], env["REFRESH_TOKEN"]), ("12345", "s3cret", "fake-refresh"))

    def test_strava_access_refused(self):
        strava_sync.write_env({"CLIENT_ID": "1", "CLIENT_SECRET": "2"})
        status, where, _ = self.request("GET", "/strava?code=abc&scope=read", key=False)   # activity box unticked
        self.assertEqual(status, 302)
        self.assertTrue(where.startswith("/?step=strava&error="))
        self.assertNotIn("REFRESH_TOKEN", strava_sync.read_env())


if __name__ == "__main__":
    unittest.main()
