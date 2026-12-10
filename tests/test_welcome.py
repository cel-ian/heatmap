"""The welcome page server: choices are saved, Strava connects, and other sites can't use it.

Strava itself is faked (no internet) and nothing is scheduled on the computer running the tests.
"""
import http.client, io, json, os, shutil, sys, tempfile, threading, unittest, urllib.error
from http.server import ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["HEATMAP_NO_OPEN"] = "1"
import heatmap, strava_sync, welcome  # noqa: E402

SECRET = "ab" * 20   # a made-up Client Secret in the right format (40 hex characters)


class SetupServer(unittest.TestCase):
    def test_only_one_setup_server_can_bind_a_port(self):
        first = welcome.SetupHTTPServer(("localhost", 0), welcome.Handler)
        try:
            with self.assertRaises(OSError):
                welcome.SetupHTTPServer(first.server_address, welcome.Handler)
        finally:
            first.server_close()

    def test_busy_port_reopens_existing_setup_page(self):
        with mock.patch.object(welcome, "SetupHTTPServer", side_effect=OSError("port busy")), \
                mock.patch.object(welcome.webbrowser, "open") as open_browser, \
                mock.patch.dict(os.environ, {"HEATMAP_NO_OPEN": ""}), \
                mock.patch("builtins.print"):
            welcome.run()
        open_browser.assert_called_once_with(welcome.BASE)

    def test_windows_zip_warning_disables_hourly_schedule(self):
        status = {"log": []}
        with mock.patch.object(heatmap, "load_config", return_value={}), \
                mock.patch.object(heatmap, "save_config"), \
                mock.patch.object(welcome, "STATUS", status), \
                mock.patch.object(welcome.app_paths, "install_warning", return_value=welcome.app_paths.WINDOWS_INSTALL_WARNING), \
                mock.patch.object(strava_sync, "schedule") as schedule, \
                mock.patch.object(strava_sync, "unschedule") as unschedule:
            result = welcome.save({"sources": [], "sports": ["Run"], "hourly": True})
        self.assertEqual(result, {"next": "/?step=done"})
        schedule.assert_not_called()
        unschedule.assert_not_called()
        self.assertIn(welcome.app_paths.WINDOWS_INSTALL_WARNING, status["log"][0])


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

    def upload(self, source, name, data, key=True, host=None):
        c = http.client.HTTPConnection("localhost", self.port, timeout=10)
        headers = {"Host": host or f"localhost:{self.port}", "X-Source": source, "X-Name": name}
        if key: headers["X-Key"] = welcome.KEY
        c.request("POST", "/api/upload", data, headers)
        r = c.getresponse()
        return r.status, json.loads(r.read() or b"{}")

    def strava_zip(self, rows=3):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("activities.csv", "Activity ID,Activity Date\n" + "".join(f"{i},x\n" for i in range(rows)))
        return buf.getvalue()

    def test_drop_a_file(self):
        with mock.patch.object(welcome, "HERE", self.dir):
            status, r = self.upload("strava_export", "export%20%C3%A9t%C3%A9.zip", self.strava_zip())
            self.assertEqual((status, r["ok"]), (200, True))
            self.assertTrue(os.path.exists(os.path.join(self.dir, "add-strava-export", "export été.zip")))
            ok = json.loads(self.request("POST", "/api/check", {"source": "strava_export"})[2])
            self.assertEqual(ok, {"ok": True, "message": "Strava export found: 3 activities.", "previous": ""})
            # a zip that isn't a Strava export is named as such
            self.assertEqual(self.upload("garmin", "broken.zip", b"not a zip")[0], 400)   # not kept
            self.upload("garmin", "photos.zip", self.strava_zip())
            bad = json.loads(self.request("POST", "/api/check", {"source": "garmin"})[2])
            self.assertFalse(bad["ok"])
            # a folder keeps its own sub-folders (Samsung Health)
            self.assertEqual(self.upload("samsung", "samsunghealth_1/a/b.csv", b"x")[0], 200)
            self.assertTrue(os.path.exists(os.path.join(self.dir, "add-samsung", "samsunghealth_1", "a", "b.csv")))

    def test_new_export_replaces_the_old_one(self):
        with mock.patch.object(welcome, "HERE", self.dir):
            folder = os.path.join(self.dir, "add-strava-export")
            check = lambda: json.loads(self.request("POST", "/api/check", {"source": "strava_export"})[2])
            self.assertFalse(self.upload("strava_export", "old.zip", self.strava_zip(3))[1]["replaced"])
            self.assertTrue(self.upload("strava_export", "new.zip", self.strava_zip(5))[1]["replaced"])
            self.assertEqual(os.listdir(folder), ["new.zip"])
            self.assertEqual(check(), {"ok": True, "message": "Strava export found: 5 activities.", "previous": "old.zip"})
            # go back, and forward again
            self.request("POST", "/api/back", {"source": "strava_export"})
            self.assertEqual(os.listdir(folder), ["old.zip"])
            self.request("POST", "/api/back", {"source": "strava_export"})
            self.assertEqual(os.listdir(folder), ["new.zip"])
            # the wrong file: the page puts the last good export back and forgets the wrong one
            self.upload("strava_export", "photos.zip", self.garmin_zip())
            self.assertFalse(check()["ok"])
            self.request("POST", "/api/back", {"source": "strava_export", "discard": True})
            self.assertEqual(os.listdir(folder), ["new.zip"])
            self.assertEqual(check()["previous"], "old.zip")     # still there to go back to
            self.request("POST", "/api/back", {"source": "strava_export"})
            self.assertEqual(os.listdir(folder), ["old.zip"])
            self.request("POST", "/api/back", {"source": "strava_export"})
            # GPX files add up: nothing is replaced
            self.upload("files", "a.gpx", b"<gpx/>"); self.upload("files", "b.gpx", b"<gpx/>")
            self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "add-tracks"))), ["a.gpx", "b.gpx"])
            # nothing left the app's own folder
            self.assertEqual(sorted(os.listdir(self.dir)), ["add-strava-export", "add-tracks", "previous"])

    def garmin_zip(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z: z.writestr("DI_CONNECT/x.json", "{}")
        return buf.getvalue()

    def test_drop_is_private_and_stays_in_its_folder(self):
        with mock.patch.object(welcome, "HERE", self.dir):
            self.assertEqual(self.upload("files", "a.gpx", b"<gpx/>", key=False)[0], 403)
            self.assertEqual(self.upload("files", "a.gpx", b"<gpx/>", host="evil.example:80")[0], 403)
            for name in ("../a.gpx", "x%2F..%2F..%2Fa.gpx", "..%5Ca.gpx", "a.exe", ".."):
                self.assertEqual(self.upload("files", name, b"x")[0], 400, name)
            self.assertEqual(self.upload("strava", "a.zip", b"x")[0], 400)       # no folder for the live sync
            self.assertEqual(self.upload("nope", "a.zip", b"x")[0], 400)
            with mock.patch.object(welcome, "UPLOAD_MAX", 10):
                self.assertEqual(self.upload("files", "a.gpx", b"x" * 11)[0], 413)
            self.assertEqual(os.listdir(self.dir), [])                             # nothing written anywhere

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
            "hourly": True, "client_id": " 12345 ", "client_secret": SECRET.upper() + " "})   # pasted with spaces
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
        self.assertEqual((env["CLIENT_ID"], env["CLIENT_SECRET"], env["REFRESH_TOKEN"]), ("12345", SECRET, "fake-refresh"))

    def test_strava_access_refused(self):
        strava_sync.write_env({"CLIENT_ID": "1", "CLIENT_SECRET": "2"})
        status, where, _ = self.request("GET", "/strava?code=abc&scope=read", key=False)   # activity box unticked
        self.assertEqual(status, 302)
        self.assertTrue(where.startswith("/?step=strava&error="))
        self.assertNotIn("REFRESH_TOKEN", strava_sync.read_env())

    def test_wrong_format_is_refused(self):
        base = {"sources": ["strava"], "sports": ["Run"], "hourly": False}
        for cid, secret, word in (("12a45", SECRET, "Client ID"), ("12345", "too-short", "Client Secret"), ("12345", SECRET + "0", "Client Secret")):
            r = json.loads(self.request("POST", "/api/save", dict(base, client_id=cid, client_secret=secret))[2])
            self.assertIn(word, r["error"])
        self.assertFalse(os.path.exists(strava_sync.ENV))   # nothing written

    def check(self, body, key=True, host=None):
        status, _, raw = self.request("POST", "/api/strava-check", body, key=key, host=host)
        return status, (json.loads(raw) if status == 200 else None), raw

    def strava_says(self, code, body):
        err = urllib.error.HTTPError("https://www.strava.com/oauth/token", code, "x", {}, io.BytesIO(json.dumps(body).encode()))
        return mock.patch.object(strava_sync, "post", side_effect=err)

    def test_check_keys(self):
        keys = {"client_id": "12345", "client_secret": SECRET}
        # right keys: Strava only refuses our made-up code
        with self.strava_says(400, {"message": "Bad Request", "errors": [{"resource": "AuthorizationCode", "field": "code", "code": "invalid"}]}):
            self.assertEqual(self.check(keys)[1]["ok"], True)
        # unknown Client ID, wrong Secret (both seen from Strava on 2026-12-10)
        with self.strava_says(400, {"message": "Bad Request", "errors": [{"resource": "Application", "field": "client_id", "code": "invalid"}]}):
            r = self.check(keys)[1]
            self.assertEqual((r["ok"], r["field"]), (False, "client_id"))
        with self.strava_says(401, {"message": "Authorization Error", "errors": [{"resource": "Application", "field": "", "code": "invalid"}]}):
            r = self.check(keys)[1]
            self.assertEqual((r["ok"], r["field"]), (False, "client_secret"))
            self.assertIn("show", r["error"])
        with self.strava_says(503, {}):   # Strava down: don't block
            self.assertTrue(self.check(keys)[1]["ok"])
        with mock.patch.object(strava_sync, "post", side_effect=urllib.error.URLError("offline")):
            self.assertIn("online", self.check(keys)[1]["error"])
        # format is checked before asking Strava
        with mock.patch.object(strava_sync, "post") as post:
            self.assertEqual(self.check({"client_id": "12345", "client_secret": "abc"})[1]["field"], "client_secret")
            self.assertEqual(self.check({"client_id": "", "client_secret": SECRET})[1]["field"], "client_id")
            post.assert_not_called()
        # an empty Secret means the one already saved
        strava_sync.write_env({"CLIENT_ID": "12345", "CLIENT_SECRET": SECRET})
        with mock.patch.object(strava_sync, "post", return_value={}) as post:
            self.assertTrue(self.check({"client_id": "12345", "client_secret": ""})[1]["ok"])
            self.assertEqual(post.call_args[0][1]["client_secret"], SECRET)

    def test_check_keys_is_private(self):
        keys = {"client_id": "12345", "client_secret": SECRET}
        with mock.patch.object(strava_sync, "post") as post:
            self.assertEqual(self.check(keys, key=False)[0], 403)
            self.assertEqual(self.check(keys, host="evil.example:80")[0], 403)
            post.assert_not_called()
        strava_sync.write_env({"CLIENT_ID": "12345", "CLIENT_SECRET": SECRET})
        for path in ("/api/state", "/"):   # the saved secret never goes back to the page
            self.assertNotIn(SECRET.encode(), self.request("GET", path)[2])
        with self.strava_says(401, {"errors": [{"resource": "Application"}]}):
            self.assertNotIn(SECRET.encode(), self.check({"client_id": "12345", "client_secret": ""})[2])

    def test_disconnect_revokes_with_app_keys(self):
        strava_sync.write_env({"CLIENT_ID": "12345", "CLIENT_SECRET": SECRET, "REFRESH_TOKEN": "r"})
        with mock.patch.object(strava_sync, "access_token", return_value="tok"),              mock.patch.object(strava_sync, "post", return_value={}) as post, mock.patch("builtins.print"):
            strava_sync.disconnect()
        url, data = post.call_args[0]
        self.assertEqual((url, data), ("https://www.strava.com/oauth/revoke", {"client_id": "12345", "client_secret": SECRET, "token": "tok"}))
        self.assertFalse(os.path.exists(strava_sync.ENV))


if __name__ == "__main__":
    unittest.main()
