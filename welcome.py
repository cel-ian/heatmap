"""The welcome page: first-run setup (and settings later) in the browser.

`python heatmap.py setup` runs a small web server on this computer only (http://localhost:8766)
and opens welcome.html: pick your apps, your sports, activities without GPS, hourly updates,
then connect Strava. Nothing here is reachable from another computer, and every request must
carry a random key that only the page opened by this program knows.
"""
import csv, glob, io, json, os, re, secrets, socket, sys, threading, urllib.parse, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import app_paths
BUNDLE_DIR, HERE = app_paths.BUNDLE_DIR, app_paths.DATA_DIR
sys.path.insert(0, BUNDLE_DIR)
import build_heatmap, heatmap, strava_sync  # noqa: E402

PORT = strava_sync.PORT
BASE = f"http://localhost:{PORT}"
KEY = secrets.token_urlsafe(24)
STATUS = {"building": False, "done": False, "error": "", "log": []}


def state():
    """What the page shows: current choices, nothing secret (the Client Secret never goes back to the page)."""
    cfg, env = heatmap.load_config(), strava_sync.read_env()
    return {"sources": cfg.get("sources", []), "sports": cfg.get("sports", list(build_heatmap.SPORT_GROUPS)),
            "no_gps": cfg.get("no_gps", True), "strava_private": cfg.get("strava_private", True),
            "hourly": cfg.get("hourly", True), "client_id": env.get("CLIENT_ID", ""), "has_secret": bool(env.get("CLIENT_SECRET")),
            "strava_connected": bool(env.get("REFRESH_TOKEN")), "first_time": not os.path.exists(heatmap.CONFIG),
            "apps": {k: {"name": v["name"], "steps": v.get("steps", v.get("how", "")), "folder": v.get("folder"), "url": v.get("url")}
                     for k, v in heatmap.SOURCES.items()},
            "install_warning": app_paths.install_warning(),
            "sport_names": build_heatmap.SPORT_GROUPS,
            "api_fields": [{"label": l, "value": v, "hint": h, "copy": l != "Category"} for l, v, h in strava_sync.API_FIELDS]}


def clean(s):
    """A pasted code without spaces or line breaks (copying from a web page often adds some)."""
    return "".join(str(s or "").split())


def check_keys(d):
    """Format first (no internet needed), then ask Strava. An empty Secret means: the one already saved."""
    cid, secret = clean(d.get("client_id")), clean(d.get("client_secret")).lower()
    secret = secret or strava_sync.read_env().get("CLIENT_SECRET", "")
    if not cid or not secret:
        return {"ok": False, "field": "client_id" if not cid else "client_secret",
                "error": "Paste your " + ("Client ID" if not cid else "Client Secret") + " first."}
    for field, problem in (("client_id", strava_sync.check_format(cid, "")), ("client_secret", strava_sync.check_format("", secret))):
        if problem: return {"ok": False, "field": field, "error": problem}
    ok, field, msg = strava_sync.check_keys(cid, secret)
    return {"ok": ok, "field": field, "error": "" if ok else msg, "note": msg if ok else ""}


def save(d):
    cfg = heatmap.load_config()
    cfg["sources"] = [s for s in d.get("sources", []) if s in heatmap.SOURCES]
    cfg["sports"] = [s for s in d.get("sports", []) if s in build_heatmap.SPORT_GROUPS] or list(build_heatmap.SPORT_GROUPS)
    cfg["no_gps"], cfg["strava_private"], cfg["hourly"] = bool(d.get("no_gps")), bool(d.get("strava_private")), bool(d.get("hourly"))
    heatmap.save_config(cfg)
    for k in cfg["sources"]:
        if heatmap.SOURCES[k].get("folder"): os.makedirs(os.path.join(HERE, heatmap.SOURCES[k]["folder"]), exist_ok=True)
    try:
        warning = app_paths.install_warning()
        if cfg["hourly"] and warning:
            STATUS["log"].append(warning + ". Hourly updates are disabled until you reopen the app.")
        else:
            strava_sync.schedule() if cfg["hourly"] else strava_sync.unschedule()
    except Exception as e:
        STATUS["log"].append(f"Could not set the hourly update ({e}). Run `python heatmap.py update` yourself.")
    if "strava" not in cfg["sources"]:
        return {"next": "/?step=done"}
    env = strava_sync.read_env()
    cid, secret = clean(d.get("client_id")), clean(d.get("client_secret")).lower()
    problem = strava_sync.check_format(cid, secret)
    if problem: return {"error": problem}
    if cid: env["CLIENT_ID"] = cid
    if secret: env["CLIENT_SECRET"] = secret
    if not env.get("CLIENT_ID") or not env.get("CLIENT_SECRET"):
        return {"error": "Paste your Strava Client ID and Client Secret first (in the Strava steps above)."}
    strava_sync.write_env(env)
    if env.get("REFRESH_TOKEN") and not d.get("reconnect"):
        return {"next": "/?step=done"}
    return {"next": strava_sync.auth_url(env["CLIENT_ID"], cfg["strava_private"], redirect=f"{BASE}/strava")}


def build():
    """First sync + imports + build, in the background; the page polls /api/status."""
    STATUS.update(building=True, done=False, error="")
    while True:
        STATUS["again"] = False
        try:
            heatmap.update()
            STATUS["done"] = True
        except Exception as e:
            STATUS["error"] = f"{e.__class__.__name__}: {e}"
        if not STATUS.get("again"): break    # a file was dropped during this update: run it once more
    STATUS["building"] = False


UPLOAD_MAX = 6 * 1024 ** 3          # Apple Health exports can be a few GB
UPLOAD_EXT = (".zip", ".gpx", ".tcx", ".fit", ".gz", ".xml", ".csv", ".json")


def upload_path(source, name):
    """Where a dropped file goes: inside that app's folder, keeping a folder's own sub-folders. None = refuse."""
    src = heatmap.SOURCES.get(source)
    if not src or not src.get("folder"): return None
    raw = re.split(r"[/\\]", urllib.parse.unquote(name or ""))
    if ".." in raw: return None
    parts = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", p).strip(" .") for p in raw]
    parts = [p for p in parts if p]
    if not parts or not parts[-1].lower().endswith(UPLOAD_EXT): return None
    root = os.path.realpath(os.path.join(HERE, src["folder"]))
    path = os.path.realpath(os.path.join(root, *parts))
    return path if path.startswith(root + os.sep) else None


def zips(folder):
    for z in sorted(glob.glob(os.path.join(folder, "*.zip"))):
        try: yield zipfile.ZipFile(z)
        except zipfile.BadZipFile: pass


def peek(source):
    """A quick look at what was dropped, in plain words: (ok, message)."""
    src = heatmap.SOURCES.get(source) or {}
    folder = os.path.join(HERE, src.get("folder") or "_")
    if not os.path.isdir(folder): return False, "Nothing here yet."
    every = [os.path.relpath(p, folder).replace(os.sep, "/").lower() for p in glob.glob(os.path.join(folder, "**", "*"), recursive=True)]
    if source == "strava_export":
        for z in zips(folder):
            name = next((n for n in z.namelist() if n.lower().rsplit("/", 1)[-1] == "activities.csv"), None)
            if name:
                rows = list(csv.reader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig", errors="replace")))
                n = max(0, len(rows) - 1)
                return True, f"Strava export found: {n} activit{'y' if n == 1 else 'ies'}."
        if any(p.endswith("activities.csv") for p in every): return True, "Strava export found (unzipped folder)."
        return False, "This doesn't look like a Strava export: there's no activities.csv inside. Use the zip from Strava's email."
    if source == "garmin":
        names = [n.lower() for z in zips(folder) for n in z.namelist()] + every
        if any("di_connect" in n or n.endswith(".fit") for n in names):   # Garmin's export: DI_CONNECT/ folders, .fit files
            return True, "Garmin export found."
        return False, "This doesn't look like a Garmin export. Use the zip from Garmin's email."
    if source == "apple":
        names = [n.lower() for z in zips(folder) for n in z.namelist()] + every
        if any(n.endswith("export.xml") for n in names): return True, "Apple Health export found."
        return False, "This doesn't look like an Apple Health export: there's no export.xml inside. Use export.zip from the Health app."
    if source == "samsung":
        csvs = glob.glob(os.path.join(folder, "samsunghealth_*", "com.samsung.shealth.exercise.*.csv"))
        if csvs:
            with open(csvs[0], encoding="utf-8-sig", errors="replace") as f: n = sum(1 for _ in f) - 2
            return True, f"Samsung Health export found: {max(0, n)} workouts."
        return False, "This doesn't look like a Samsung Health export. Drop the whole samsunghealth_... folder."
    n = sum(p.endswith((".gpx", ".tcx", ".fit", ".gpx.gz", ".tcx.gz", ".fit.gz")) for p in every)
    return (n > 0), (f"{n} activity file{'s' if n != 1 else ''} in the folder." if n else "No .gpx, .tcx or .fit files yet.")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json" else body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(data)

    def local(self):   # only pages served by this program, on this computer
        return self.headers.get("Host", "") in (f"localhost:{PORT}", f"127.0.0.1:{PORT}")

    def do_GET(self):
        if not self.local(): return self.send(403, "Forbidden", "text/plain")
        url = urllib.parse.urlparse(self.path)
        if url.path == "/":
            html = open(os.path.join(BUNDLE_DIR, "welcome.html"), encoding="utf-8").read().replace("__KEY__", KEY)
            return self.send(200, html, "text/html")
        if url.path in ("/app-logo.svg",):
            return self.send(200, open(os.path.join(BUNDLE_DIR, "app-logo.svg"), "rb").read(), "image/svg+xml")
        if url.path == "/strava":   # Strava sends the browser back here after 'Authorize'
            q = urllib.parse.parse_qs(url.query)
            try:
                notes = strava_sync.connect(strava_sync.read_env(), q.get("code", [None])[0], q.get("scope", [""])[0],
                                            heatmap.load_config().get("strava_private", True))
                where = "/?step=done&strava=ok" + "".join("&note=" + urllib.parse.quote(n) for n in notes)
            except Exception as e:
                where = "/?step=strava&error=" + urllib.parse.quote(str(e))
            self.send_response(302); self.send_header("Location", where); self.end_headers(); return
        if url.path == "/api/state": return self.send(200, state())
        if url.path == "/api/status": return self.send(200, STATUS)
        self.send(404, "Not found", "text/plain")

    def upload(self, n):
        """A file dropped on the page, written in pieces (exports can be several GB)."""
        allowed = self.local() and self.headers.get("X-Key") == KEY
        path = upload_path(self.headers.get("X-Source"), self.headers.get("X-Name")) if allowed else None
        if not allowed or not path or n > UPLOAD_MAX:
            if n <= 100_000: self.rfile.read(n)     # small: read it, so macOS doesn't reset the connection
            else: self.close_connection = True
            code, msg = (403, "forbidden") if not allowed else (413, "too large") if path else (400, "not a file this app reads")
            return self.send(code, {"error": msg})
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp, left = path + ".part", n
        with open(tmp, "wb") as f:
            while left > 0:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk: break
                f.write(chunk); left -= len(chunk)
        if left:
            os.remove(tmp); return self.send(400, {"error": "upload interrupted"})
        if path.lower().endswith(".zip") and not zipfile.is_zipfile(tmp):   # half-downloaded, or not a zip at all
            os.remove(tmp); return self.send(400, {"error": "this isn't a complete zip file (maybe the download didn't finish)"})
        os.replace(tmp, path)
        return self.send(200, {"ok": True, "size": n, "replaced": heatmap.keep_newest(self.headers.get("X-Source"), HERE)})

    def do_POST(self):
        n = max(0, int(self.headers.get("Content-Length") or 0))
        if urllib.parse.urlparse(self.path).path == "/api/upload": return self.upload(n)
        # read the body first, even to refuse: closing with unread data makes macOS reset the connection
        if n > 100_000: self.close_connection = True; return self.send(413, {"error": "too large"})
        raw = self.rfile.read(n) if n else b""
        if not self.local() or self.headers.get("X-Key") != KEY: return self.send(403, {"error": "forbidden"})
        d = json.loads(raw or b"{}")
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/save": return self.send(200, save(d))
        if path == "/api/strava-check": return self.send(200, check_keys(d))   # never sends the secret back
        if path == "/api/open":     # open an app's folder (and its export page) on this computer
            src = heatmap.SOURCES.get(d.get("source"))
            if src and src.get("folder"):
                folder = os.path.join(HERE, src["folder"]); os.makedirs(folder, exist_ok=True); heatmap.open_path(folder)
            if src and d.get("page") and src.get("url"): webbrowser.open(src["url"])
            if d.get("source") == "strava_api": webbrowser.open(strava_sync.API_SETTINGS)
            return self.send(200, {"ok": True})
        if path == "/api/check":    # what's in an app's folder now, in plain words
            ok, msg = peek(d.get("source"))
            return self.send(200, {"ok": ok, "message": msg, "previous": heatmap.has_previous(d.get("source"), HERE)})
        if path == "/api/back":     # go back to the export the last one replaced (again: forward)
            ok = heatmap.go_back(d.get("source"), HERE)
            if ok and d.get("discard"): heatmap.drop_previous(d.get("source"), HERE)   # it was the wrong file: forget it
            return self.send(200, {"ok": ok})
        if path == "/api/build":
            if STATUS["building"]: STATUS["again"] = True
            else:
                STATUS.update(building=True, done=False, error="")   # set now, so the page never sees an old "done"
                threading.Thread(target=build, daemon=True).start()
            return self.send(200, {"ok": True})
        if path == "/api/finish":
            heatmap.open_heatmap()
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})


class SetupHTTPServer(ThreadingHTTPServer):
    # Windows permits shared binds with SO_REUSEADDR, so reserve the setup port exclusively.
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def run(open_browser=True):
    try:
        server = SetupHTTPServer(("localhost", PORT), Handler)
    except OSError:
        print(f"Setup is already running. Opening {BASE} in your browser.")
        if open_browser and not os.environ.get("HEATMAP_NO_OPEN"): webbrowser.open(BASE)
        return
    print(f"Setup page: {BASE}  (only on this computer). Close this window when you are done.")
    if open_browser and not os.environ.get("HEATMAP_NO_OPEN"): webbrowser.open(BASE)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    server.server_close()


if __name__ == "__main__":
    run()
