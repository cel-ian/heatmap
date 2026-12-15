"""Strava connection: setup (OAuth), hourly sync, scheduling, disconnect.

Use it through heatmap.py:  python heatmap.py setup  /  update  /  disconnect
Uses Strava's official API. Each user creates their own Strava API app: your keys and data never
go to anyone else. Since June 2026 Strava requires a Strava subscription to create or use an API app;
without one, import a Strava export instead (import_strava_export.py).

Secrets live in .env next to this file (local only). Log: sync.log.
Strava limits: 100 reads per 15 min, 1000 per day. The first run upgrades all past
activities to full detail; if it hits the limit it stops and continues next hour.

Optional: set "mark_races_on_strava": true in config.json (then run setup again) to let the
sync set the "Race" flag on your Strava runs that look like races. Off by default: it
changes your Strava account, so it needs the extra activity:write permission.
"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import app_paths
FROZEN, BUNDLE_DIR, HERE = app_paths.FROZEN, app_paths.BUNDLE_DIR, app_paths.DATA_DIR
sys.path.insert(0, BUNDLE_DIR)
import build_heatmap  # noqa: E402

ENV = os.path.join(HERE, ".env")
STORE = os.path.join(HERE, "tracks-synced.json")
LOG = os.path.join(HERE, "sync.log")
API = "https://www.strava.com/api/v3"
PORT = 8766
TASK = "Heatmap sync"
LAUNCHD = "com.github.heatmap.sync"   # macOS job name
RUN_TYPES = ("Run", "TrailRun", "VirtualRun")
EFFORTS_PER_RUN = 60   # stays under the 100 calls / 15 min limit
# only with "mark_races_on_strava": true in config.json. Runs marked "Race" on Strava: the ones listed in manual-additions.json "races", plus new runs named like a race
RACE_NAME = re.compile(r"(\d+\s?km d['’e u]|\bsemi\b|marathon|\bhalve\b|\bhalf\b|\b10\s?k\b|\bcross\b|\brace\b|course officielle)", re.I)
NOT_RACE = re.compile(r"(pr[ée]pa|entra[iî]nement|training|[ée]chauffement|warm|cool|r[ée]cup|\bavec\b)", re.I)


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M} {msg}"
    try: print(line)
    except Exception: pass  # pythonw has no console
    with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")
    # keep the log short
    lines = open(LOG, encoding="utf-8").read().splitlines()
    if len(lines) > 500: open(LOG, "w", encoding="utf-8").write("\n".join(lines[-300:]) + "\n")


def read_env():
    env = {}
    if os.path.exists(ENV):
        for line in open(ENV, encoding="utf-8"):
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1); env[k] = v
    return env


def write_env(env):
    # only this user may read the keys (0600 on Mac/Linux; on Windows the data folder is already per-user)
    fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    if hasattr(os, "fchmod"): os.fchmod(fd, 0o600)   # also tighten a file made by an older version
    with open(fd, "w", encoding="utf-8") as f:
        f.write("# Strava API secrets. Local only, never share or upload.\n")
        for k, v in env.items(): f.write(f"{k}={v}\n")


def post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)


class RateLimited(Exception): pass


NO_ACCESS = ("Strava refused access. Since June 2026, Strava's API needs a Strava subscription on the account that "
             "created the key. Everything already downloaded stays on your map. Without a subscription, add new "
             "activities with a Strava export instead (python heatmap.py setup > Strava export).")


def get(path, token, **params):
    url = f"{API}{path}?{urllib.parse.urlencode(params)}" if params else f"{API}{path}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 429: raise RateLimited()
        if e.code == 404: return None
        if e.code in (401, 402, 403): raise RuntimeError(NO_ACCESS) from None
        raise


def put(path, token, data):
    req = urllib.request.Request(f"{API}{path}", data=json.dumps(data).encode(), method="PUT",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)


def disconnect():
    """Revoke this computer's access on Strava and delete the saved keys (your files stay until you delete them)."""
    env = read_env()
    if env.get("REFRESH_TOKEN"):
        try:
            token = access_token(env)
            # /oauth/revoke needs the app's keys (checked on 2026-12-10); /oauth/deauthorize retires June 2027
            try: post("https://www.strava.com/oauth/revoke", {"client_id": env["CLIENT_ID"], "client_secret": env["CLIENT_SECRET"],
                                                               "token": token})
            except urllib.error.HTTPError: post("https://www.strava.com/oauth/deauthorize", {"access_token": token})
            print("Strava access revoked.")
        except Exception as e:
            print(f"Could not revoke on Strava ({e.__class__.__name__}): remove 'My heatmap' in Strava > Settings > My Apps.")
    if os.path.exists(ENV): os.remove(ENV); print("Saved Strava keys deleted (.env).")


def mark_races_enabled():
    return bool(build_heatmap.load_config(HERE).get("mark_races_on_strava"))


API_SETTINGS = "https://www.strava.com/settings/api"
# What to type in Strava's "create an app" form (the welcome page shows each with a copy button)
API_FIELDS = [("Application Name", "My heatmap", "Any name without the word Strava"),
              ("Category", "Visualizer", "Pick it in the list"),
              ("Website", "http://localhost", ""),
              ("Authorization Callback Domain", "localhost", "Must be exactly this")]
API_STEPS = " ".join(f"{label}: {value}." for label, value, _ in API_FIELDS)
CLIENT_ID_RE, CLIENT_SECRET_RE = re.compile(r"\d{1,12}"), re.compile(r"[0-9a-f]{40}")


def check_format(client_id, client_secret):
    """Plain-English problem with a pasted Client ID / Secret, or "" if they look right. Empty = not checked."""
    if client_id and not CLIENT_ID_RE.fullmatch(client_id):
        return "The Client ID is a number only (like 123456). Copy the number next to \"Client ID\" on the Strava page."
    if client_secret and not CLIENT_SECRET_RE.fullmatch(client_secret.lower()):
        return (f"The Client Secret is 40 letters and numbers (you pasted {len(client_secret)}). On the Strava page, "
                "click \"show\" next to Client Secret, then copy the whole code.")
    return ""


def check_keys(client_id, client_secret):
    """Ask Strava whether this Client ID and Secret go together, before the Authorize page.

    We send a made-up authorization code: with wrong keys Strava refuses the app itself, with right keys
    it only refuses the code. Returns (ok, field, message); field is "client_id", "client_secret" or "".
    Anything we don't recognise counts as OK, so a change on Strava's side can never block good keys.
    """
    try:
        post("https://www.strava.com/oauth/token", {"client_id": client_id, "client_secret": client_secret,
                                                    "code": "heatmap-key-check", "grant_type": "authorization_code"})
        return True, "", ""
    except urllib.error.HTTPError as e:
        try: errors = json.load(e).get("errors") or []
        except Exception: errors = []
        app = [x for x in errors if isinstance(x, dict) and x.get("resource") == "Application"]
        if e.code == 400 and any(x.get("field") == "client_id" for x in app):
            return False, "client_id", ("Strava doesn't know this Client ID. Copy it again from the Strava page: "
                                        "it's the number next to \"Client ID\".")
        if e.code == 401 and app:
            return False, "client_secret", ("This Client Secret doesn't match the Client ID. On the Strava page, click "
                                            "\"show\" next to Client Secret and copy it again.")
        if e.code == 429 or e.code >= 500:
            return True, "", "Strava is busy, so the keys couldn't be checked now. You can continue."
        return True, "", ""
    except (urllib.error.URLError, OSError):
        return False, "", "Can't reach Strava. Check that this computer is online, then try again."


def auth_url(client_id, include_private, redirect=f"http://localhost:{PORT}/"):
    """Strava's 'Authorize' page. Read-only; 'Only You' activities only if include_private."""
    return "https://www.strava.com/oauth/authorize?" + urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code", "redirect_uri": redirect, "approval_prompt": "force",
        "scope": "read," + ("activity:read_all" if include_private else "activity:read")
                 + (",activity:write" if mark_races_enabled() else "")})


def connect(env, code, scope, include_private):
    """Finish the connection after 'Authorize': store the refresh token in .env. Returns notes to show."""
    if not code: raise ValueError("No authorization received from Strava.")
    if "activity:read" not in scope:
        raise ValueError("Strava did not give access to your activities: on the Authorize page, keep the activity box ticked.")
    notes = []
    if include_private and "activity:read_all" not in scope:
        notes.append("Activities set to 'Only You' were not allowed: the others will sync.")
    if mark_races_enabled() and "activity:write" not in scope:
        notes.append("'Upload/edit activities' was not allowed, so races won't be marked on Strava (everything else works).")
    tok = post("https://www.strava.com/oauth/token", {"client_id": env["CLIENT_ID"], "client_secret": env["CLIENT_SECRET"],
                                                      "code": code, "grant_type": "authorization_code"})
    env["REFRESH_TOKEN"], env["SCOPE"] = tok["refresh_token"], scope
    write_env(env)
    return notes


def setup(include_private=True):
    """Connect to Strava from the terminal (the welcome page does the same in the browser)."""
    print("Strava, step 1 of 2: create your own Strava API app (1 minute; needs a Strava subscription).")
    print(f"  Your browser opens {API_SETTINGS}. Fill in:\n    {API_STEPS}")
    print("  This app is yours alone: no one else, not even the author of this project, gets your keys or data.\n")
    webbrowser.open(API_SETTINGS)
    env = read_env()
    while True:
        env["CLIENT_ID"] = input("  Paste the Client ID (right-click or Ctrl+V, then Enter): ").strip() or env.get("CLIENT_ID", "")
        s = input("  Paste the Client Secret (right-click or Ctrl+V, then Enter): ").strip().lower()
        env["CLIENT_SECRET"] = s or env.get("CLIENT_SECRET", "")
        problem = check_format(env["CLIENT_ID"], env["CLIENT_SECRET"])
        if not problem:
            ok, _, problem = check_keys(env["CLIENT_ID"], env["CLIENT_SECRET"])
            if ok: break
        print(f"\n  {problem}\n")
    code = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code["v"] = q.get("code", [None])[0]; code["scope"] = q.get("scope", [""])[0]
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            msg = ("Connected. You can close this tab: your heatmap is being built on your computer."
                   if code["v"] else "Not connected. Run the setup again: python heatmap.py setup")
            self.wfile.write(f"<div style='font:18px system-ui;margin:15vh auto;max-width:520px;text-align:center'>"
                             f"<h2>{msg}</h2><p style='color:#666'>Your activities go from Strava straight to this computer. "
                             f"Nothing is sent anywhere else.</p></div>".encode())
        def log_message(self, *a): pass

    print("\nStrava, step 2 of 2: your browser opens Strava. Check what is asked (read-only access to your"
          "\n  activities), then click 'Authorize'. You can revoke it any time in Strava > Settings > My Apps.")
    webbrowser.open(auth_url(env["CLIENT_ID"], include_private))
    HTTPServer(("localhost", PORT), H).handle_request()
    try:
        for n in connect(env, code.get("v"), code.get("scope", ""), include_private): print("Note:", n)
    except ValueError as e:
        sys.exit(f"\n{e} Run the setup again: python heatmap.py setup")
    print("\nConnected. Running the first sync now (can take a few runs to fetch all history)...\n")


def schedule():
    """Run this script every hour in the background (no window), on Windows, macOS or Linux."""
    import platform, subprocess
    warning = app_paths.install_warning()
    if warning: raise RuntimeError(warning)
    executable = sys.executable
    args = ["update"] if FROZEN else [os.path.join(BUNDLE_DIR, "heatmap.py"), "update"]
    system = platform.system()
    if system == "Windows":
        # runs on battery too, catches up after sleep
        pyw = executable
        if not FROZEN:
            pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            if not os.path.exists(pyw): pyw = sys.executable
        ps = f"""
$a = New-ScheduledTaskAction -Execute '{pyw}' -Argument '{' '.join('"' + a + '"' for a in args)}' -WorkingDirectory '{HERE}'
$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1)
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName '{TASK}' -Action $a -Trigger $t -Settings $s -Description 'Updates the local heatmap from Strava' -Force | Out-Null
"""
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30)
        if r.returncode: raise RuntimeError("Could not create the scheduled task: " + r.stderr.strip()[:300])
    elif system == "Darwin":
        plist = os.path.expanduser(f"~/Library/LaunchAgents/{LAUNCHD}.plist")
        os.makedirs(os.path.dirname(plist), exist_ok=True)
        with open(plist, "w", encoding="utf-8") as f:
            f.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LAUNCHD}</string>
  <key>ProgramArguments</key><array><string>{executable}</string>{''.join(f'<string>{a}</string>' for a in args)}</array>
  <key>WorkingDirectory</key><string>{HERE}</string>
  <key>StartInterval</key><integer>3600</integer>
  <key>RunAtLoad</key><true/>
</dict></plist>
""")
        subprocess.run(["launchctl", "unload", plist], capture_output=True, timeout=15)
        r = subprocess.run(["launchctl", "load", plist], capture_output=True, text=True, timeout=30)
        if r.returncode: raise RuntimeError("Could not load the launchd job: " + r.stderr.strip()[:300])
    else:
        if FROZEN:
            command = f'"{executable}" update'
        else:
            command = f'"{executable}" "{args[0]}" update'
        line = f'0 * * * * cd "{HERE}" && {command}  # {TASK}'
        cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=15)
        lines = [l for l in (cur.stdout if cur.returncode == 0 else "").splitlines() if TASK not in l]
        r = subprocess.run(["crontab", "-"], input="\n".join(lines + [line]) + "\n", capture_output=True, text=True, timeout=15)
        if r.returncode:
            print(f"Could not edit your crontab. Add this line yourself (crontab -e):\n{line}"); return
    print(f"Hourly sync scheduled ({system}).")


def unschedule():
    import platform, subprocess
    system = platform.system()
    if system == "Windows":
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false"], capture_output=True, timeout=30)
    elif system == "Darwin":
        plist = os.path.expanduser(f"~/Library/LaunchAgents/{LAUNCHD}.plist")
        subprocess.run(["launchctl", "unload", plist], capture_output=True, timeout=15)
        if os.path.exists(plist): os.remove(plist)
    else:
        cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=15)
        if cur.returncode == 0:
            keep = [l for l in cur.stdout.splitlines() if TASK not in l]
            subprocess.run(["crontab", "-"], input="\n".join(keep) + "\n", text=True, timeout=15)
    print("Hourly sync removed. Your data files are untouched.")


def access_token(env):
    try:
        tok = post("https://www.strava.com/oauth/token", {"client_id": env["CLIENT_ID"], "client_secret": env["CLIENT_SECRET"],
                                                          "refresh_token": env["REFRESH_TOKEN"], "grant_type": "refresh_token"})
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            raise RuntimeError("Strava refused the saved login: access revoked in Strava's settings, or no Strava "
                               "subscription any more (needed since June 2026). " + NO_ACCESS.split(". ", 2)[2])
        raise
    if tok.get("refresh_token") and tok["refresh_token"] != env["REFRESH_TOKEN"]:
        env["REFRESH_TOKEN"] = tok["refresh_token"]; write_env(env)
    return tok["access_token"]


def mark_races(acts, store, token):
    """Set the 'Race' flag on Strava for your races (never on the duplicate copy the app ignores)."""
    extra = os.path.join(HERE, "manual-additions.json")
    man = json.load(open(extra, encoding="utf-8")) if os.path.exists(extra) else {}
    listed = {str(k) for k in (man.get("races") or {})}
    hidden = build_heatmap.find_duplicates(store["meta"], man.get("keep", []), man.get("hide", []))
    done, changed = store.setdefault("race_marked", []), 0
    for a in acts:
        aid, name = str(a["id"]), a.get("name", "")
        if (a.get("sport_type") or a.get("type")) not in RUN_TYPES or a.get("workout_type") == 1 or aid in hidden or aid in done:
            continue
        if aid in listed or (RACE_NAME.search(name) and not NOT_RACE.search(name)):
            try:
                put(f"/activities/{aid}", token, {"workout_type": 1})
            except urllib.error.HTTPError as e:
                log(f"Could not mark '{name}' as a race (HTTP {e.code})."); continue
            done.append(aid); store["meta"][aid]["race"] = True; changed += 1
            log(f"Marked as race on Strava: {name} ({a['start_date_local'][:10]})")
    return changed


def sync():
    env = read_env()
    if not env.get("REFRESH_TOKEN"):
        log("Strava not connected (python heatmap.py setup)."); return False
    store = json.load(open(STORE, encoding="utf-8")) if os.path.exists(STORE) else {"tracks": {}, "no_gps": []}
    token = access_token(env)
    new = 0
    try:
        # list every activity (cheap: 1 call per 200), then fetch GPS only for ones not stored yet
        acts, page = [], 1
        while True:
            batch = get("/athlete/activities", token, per_page=200, page=page)
            acts += batch or []
            if not batch or len(batch) < 200: break
            page += 1
        if not acts and store["tracks"]:   # never wipe the map because Strava answered with nothing
            log("Strava returned no activities: nothing changed."); return False
        # only the sports picked in the setup (and activities without GPS only if wanted): the rest is never stored
        cfg = build_heatmap.load_config(HERE)
        acts = [a for a in acts if build_heatmap.wanted(a.get("sport_type") or a.get("type"),
                                                        (a.get("map") or {}).get("summary_polyline"), cfg)]
        # full list received: forget activities deleted on Strava (the builder hides them too)
        ids = {str(a["id"]) for a in acts}
        gone = [i for i in store["tracks"] if i not in ids]
        for i in gone: del store["tracks"][i]
        deleted = set(store.get("all_ids", [])) - ids
        if gone or deleted:
            new += 1; log(f"{len(deleted | set(gone))} activities deleted on Strava or unticked in the setup, removed.")
        store["all_ids"] = sorted(ids)
        # basic stats for every activity (from the list above: no extra API calls)
        meta = {str(a["id"]): {"name": a.get("name", ""), "start": a.get("start_date_local", "")[:16],
                               "sport": a.get("sport_type") or a.get("type") or "", "km": round((a.get("distance") or 0) / 1000, 2),
                               "moving": a.get("moving_time") or 0, "elapsed": a.get("elapsed_time") or 0,
                               "elev": round(a.get("total_elevation_gain") or 0), "hr": a.get("average_heartrate"),
                               "gps": bool((a.get("map") or {}).get("summary_polyline")),
                               "race": a.get("workout_type") in (1, 11)} for a in acts}
        if meta != store.get("meta"):
            store["meta"] = meta; new += 1
        for a in acts:
            aid = str(a["id"])
            if aid in store["tracks"] or aid in store["no_gps"]: continue
            if a.get("trainer") or a.get("manual") or not a.get("distance"):
                store["no_gps"].append(aid); continue
            s = get(f"/activities/{aid}/streams", token, keys="latlng", key_by_type="true")
            pts = (s or {}).get("latlng", {}).get("data") if isinstance(s, dict) else None
            if not pts or len(pts) < 2:
                store["no_gps"].append(aid); continue
            sport = a.get("sport_type") or a.get("type") or ""
            store["tracks"][aid] = {"id": aid, "name": a.get("name", ""), "date": a["start_date_local"][:10],
                                    "sport": sport, "km": round(a["distance"] / 1000, 2),
                                    "polyline": build_heatmap.encode_polyline(build_heatmap.thin(pts))}
            new += 1
        # best efforts (1 km, 5 km, 10 km, half...) for runs: one detail call each, a few per hour
        eff = store.setdefault("efforts", {})
        todo = [a for a in acts if str(a["id"]) not in eff and (a.get("sport_type") or a.get("type")) in RUN_TYPES
                and not a.get("manual") and a.get("distance")]
        for a in sorted(todo, key=lambda a: a["start_date"], reverse=True)[:EFFORTS_PER_RUN]:
            d = get(f"/activities/{a['id']}", token)
            eff[str(a["id"])] = [[b["name"], b["elapsed_time"]] for b in (d or {}).get("best_efforts") or []]
            new += 1
        if todo: log(f"Best efforts: {max(0, len(todo) - EFFORTS_PER_RUN)} runs left to fetch.")
        if mark_races_enabled() and "activity:write" in env.get("SCOPE", ""):
            new += mark_races(acts, store, token)
    except RateLimited:
        log("Strava rate limit reached, will continue next run.")
    finally:
        json.dump(store, open(STORE, "w", encoding="utf-8"), ensure_ascii=False)
    log(f"Sync ok: {new} changes, {len(store['tracks'])} activities synced in total.")
    return True


if __name__ == "__main__":
    import heatmap   # old entry point: same as heatmap.py
    heatmap.main(["setup"] if "--setup" in sys.argv else ["unschedule"] if "--unschedule" in sys.argv else ["update"])
