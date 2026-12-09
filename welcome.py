"""The welcome page: first-run setup (and settings later) in the browser.

`python heatmap.py setup` runs a small web server on this computer only (http://localhost:8766)
and opens welcome.html: pick your apps, your sports, activities without GPS, hourly updates,
then connect Strava. Nothing here is reachable from another computer, and every request must
carry a random key that only the page opened by this program knows.
"""
import json, os, secrets, sys, threading, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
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
    try:
        heatmap.update()
        STATUS["done"] = True
    except Exception as e:
        STATUS["error"] = f"{e.__class__.__name__}: {e}"
    STATUS["building"] = False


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
            html = open(os.path.join(HERE, "welcome.html"), encoding="utf-8").read().replace("__KEY__", KEY)
            return self.send(200, html, "text/html")
        if url.path in ("/app-logo.svg",):
            return self.send(200, open(os.path.join(HERE, url.path[1:]), "rb").read(), "image/svg+xml")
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

    def do_POST(self):
        # read the body first, even to refuse: closing with unread data makes macOS reset the connection
        n = max(0, int(self.headers.get("Content-Length") or 0))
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
        if path == "/api/build":
            if not STATUS["building"]:
                STATUS.update(building=True, done=False, error="")   # set now, so the page never sees an old "done"
                threading.Thread(target=build, daemon=True).start()
            return self.send(200, {"ok": True})
        if path == "/api/finish":
            heatmap.open_heatmap()
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})


def run(open_browser=True):
    try:
        server = ThreadingHTTPServer(("localhost", PORT), Handler)
    except OSError:
        sys.exit(f"Port {PORT} is busy: is the setup already open? Close it, or open {BASE} in your browser.")
    print(f"Setup page: {BASE}  (only on this computer). Close this window when you are done.")
    if open_browser and not os.environ.get("HEATMAP_NO_OPEN"): webbrowser.open(BASE)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    server.server_close()


if __name__ == "__main__":
    run()
