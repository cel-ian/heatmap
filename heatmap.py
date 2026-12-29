"""heatmap: one command for everything.

    python heatmap.py            first time: the setup; after that: update and open the map
    python heatmap.py setup      choose your apps and sports, on a page in your browser
    python heatmap.py setup --terminal   the same questions in the terminal (no browser needed)
    python heatmap.py update     sync Strava, import new exports, rebuild heatmap.html (the hourly job runs this)
    python heatmap.py open       open your heatmap
    python heatmap.py demo       try it with fake data
    python heatmap.py disconnect stop the hourly job, revoke Strava, and (if you want) delete all your data

Everything stays on this computer. Nothing is sent anywhere except to Strava (to fetch your
own activities, if you connect it) and to the map server (for the map background).
"""
import glob, json, os, platform, shutil, subprocess, sys, tempfile, webbrowser

import app_paths
FROZEN, BUNDLE_DIR, HERE = app_paths.FROZEN, app_paths.BUNDLE_DIR, app_paths.DATA_DIR
sys.path.insert(0, BUNDLE_DIR)
import build_heatmap  # noqa: E402

CONFIG = os.path.join(HERE, "config.json")
STATE = os.path.join(HERE, ".import-state.json")   # which export files were already imported
PREVIOUS = os.path.join(HERE, "previous")   # the export each new one replaced, to go back to

# Apps you can connect. "folder" ones: export your data from the app, drop the file in the folder:
# the next update (hourly, or `python heatmap.py update`) imports it by itself.
SOURCES = {
    "strava": {"name": "Strava", "how": "automatic: connects once, then syncs every hour"},
    "strava_export": {"name": "Strava export (no subscription needed)", "folder": "add-strava-export", "replace": True,
                      "module": "import_strava_export", "url": "https://www.strava.com/athlete/download_my_account",
                      "steps": "On Strava's page, click 'Request Download'. Strava emails you a link (can take a few hours). "
                               "Download the zip and drop it in the folder that opens. It's a copy: for newer activities, "
                               "drop a newer export later (it replaces this one; Strava allows one a week), or export "
                               "single activities as GPX (activity page > ... > Export GPX) into the GPX folder."},
    "garmin": {"name": "Garmin Connect", "folder": "add-garmin", "module": "import_garmin", "replace": True,
               "url": "https://www.garmin.com/account/datamanagement/exportdata/",
               "steps": "Click 'Request Data Export'. Garmin emails you a link (can take a few days). "
                        "Download the zip and drop it in the folder that opens."},
    "apple": {"name": "Apple Health (iPhone, Apple Watch)", "folder": "add-apple", "module": "import_apple_health", "replace": True,
              "steps": "On your iPhone: Health app > your picture (top right) > Export All Health Data. "
                       "Send export.zip to this computer (AirDrop, email, cloud) and drop it in the folder that opens."},
    "samsung": {"name": "Samsung Health", "folder": "add-samsung", "module": "import_samsung", "replace": True,
                "steps": "In Samsung Health: menu > Settings > Download personal data. Copy the "
                         "samsunghealth_... folder to this computer and drop it in the folder that opens."},
    "files": {"name": "GPX / TCX / FIT files (Coros, Polar, Suunto, Wahoo, Komoot...)", "folder": "add-tracks",
              "steps": "Export activities as GPX, TCX or FIT from your app and drop them in the folder that opens."},
}

PRIVACY = """\
  Your data stays on this computer.
  - No account, no server, no tracking. The map is one file: heatmap.html.
  - Strava sends your activities directly to this computer, through your own
    Strava API app. Read-only by default. You can revoke it any time.
  - Exports from other apps are read from the folders on this computer, nowhere else.
  - The code is open source: anyone can check exactly what it does.
  - To remove everything: python heatmap.py disconnect
"""


def load_config():
    return app_paths.load_json(CONFIG, {})


def save_config(cfg):
    app_paths.save_json(CONFIG, cfg, indent=2)


def open_path(path):
    """Open a file or folder in the system's file explorer / browser."""
    if os.environ.get("HEATMAP_NO_OPEN"): return      # tests and CI: don't pop up windows
    try:
        if platform.system() == "Windows": os.startfile(path)
        elif platform.system() == "Darwin": subprocess.run(["open", path])
        else: subprocess.run(["xdg-open", path])
    except Exception:
        print(f"  Open this yourself: {path}")


def ask(question, default=True):
    ans = input(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not ans else ans.startswith("y")


def setup():
    """The welcome page in the browser (welcome.py)."""
    import welcome
    welcome.run()


def setup_terminal():
    print("\nheatmap setup\n")
    print(PRIVACY)
    keys = list(SOURCES)
    for i, k in enumerate(keys, 1):
        print(f"  {i}. {SOURCES[k]['name']}")
    picked = input("\nWhich apps do you use? Type the numbers, e.g. 1 3 (Enter = 1): ").replace(",", " ").split() or ["1"]
    chosen = [keys[int(x) - 1] for x in picked if x.isdigit() and 1 <= int(x) <= len(keys)]
    groups = list(build_heatmap.SPORT_GROUPS)
    print("\nWhich sports do you do? Only these are downloaded and shown.")
    for i, k in enumerate(groups, 1):
        print(f"  {i}. {build_heatmap.SPORT_GROUPS[k]}")
    picked = input("Type the numbers (Enter = all): ").replace(",", " ").split()
    sports = [groups[int(x) - 1] for x in picked if x.isdigit() and 1 <= int(x) <= len(groups)] or groups
    no_gps = ask("Include activities without GPS (treadmill, indoor bike, pool, gym, manual entries) in your calendar and totals?")
    cfg = load_config()
    cfg.update(sources=chosen, sports=sports, no_gps=no_gps)
    import strava_sync
    if "strava" in chosen:
        print()
        cfg["strava_private"] = ask("Include Strava activities you set to 'Only You'? They stay on this computer too.")
    save_config(cfg)
    if "strava" in chosen:
        strava_sync.setup(include_private=cfg["strava_private"])
    for k in chosen:
        src = SOURCES[k]
        if "folder" not in src: continue
        folder = os.path.join(HERE, src["folder"])
        os.makedirs(folder, exist_ok=True)
        print(f"\n{src['name']}: {src['steps']}")
        if src.get("url") and not os.environ.get("HEATMAP_NO_OPEN"): webbrowser.open(src["url"])
        open_path(folder)
        print("  That's all: it's imported automatically at the next update.")
    print()
    cfg["hourly"] = ask("Update your heatmap every hour in the background (recommended)?")
    save_config(cfg)
    if cfg["hourly"]: strava_sync.schedule()
    update()
    open_heatmap()
    print("\nDone. Run `python heatmap.py setup` again any time to add an app.")


def fingerprint(folder):
    """Names, sizes and dates of the files in a folder: changes when a new export is dropped."""
    out = []
    for p in sorted(glob.glob(os.path.join(folder, "**", "*"), recursive=True)):
        if os.path.isfile(p):
            st = os.stat(p); out.append(f"{os.path.relpath(p, folder)}|{st.st_size}|{int(st.st_mtime)}")
    return out


def _items(folder):
    """What's at the top of an app's folder: one entry per export (a zip, or an unzipped folder)."""
    skip = lambda n: n.startswith(".") or n.lower() in ("desktop.ini", "thumbs.db") or n.endswith(".part")
    return [os.path.join(folder, n) for n in os.listdir(folder) if not skip(n)] if os.path.isdir(folder) else []


def _arrived(path):
    """When an export arrived here (copying keeps the file's date on some systems, so take the latest)."""
    files = [path] if os.path.isfile(path) else glob.glob(os.path.join(path, "**", "*"), recursive=True) or [path]
    return max(max(os.stat(f).st_mtime, os.stat(f).st_ctime) for f in files)


def keep_newest(key, here=None):
    """A full export (Strava, Garmin, Apple, Samsung) replaces the one before: keep only the newest in the folder.

    The older ones move to previous/<folder>/ (one step back; what was there before is dropped).
    Returns True when something was replaced.
    """
    src = SOURCES.get(key) or {}
    if not src.get("replace"): return False
    here = here or HERE
    items = sorted(_items(os.path.join(here, src["folder"])), key=_arrived)
    if len(items) < 2: return False
    back = os.path.join(here, "previous", src["folder"])
    shutil.rmtree(back + ".older", ignore_errors=True)        # kept only until the next export (see drop_previous)
    if os.path.isdir(back): os.replace(back, back + ".older")
    os.makedirs(back)
    for p in items[:-1]: shutil.move(p, os.path.join(back, os.path.basename(p)))
    return True


def has_previous(key, here=None):
    """Name of the export the current one replaced ("" if none)."""
    src = SOURCES.get(key) or {}
    items = _items(os.path.join(here or HERE, "previous", src["folder"])) if src.get("replace") else []
    return ", ".join(sorted(os.path.basename(p) for p in items))


def drop_previous(key, here=None):
    """Forget the wrong file that was just dropped; the export before it becomes 'previous' again."""
    back = os.path.join(here or HERE, "previous", SOURCES[key]["folder"])
    shutil.rmtree(back, ignore_errors=True)
    if os.path.isdir(back + ".older"): os.replace(back + ".older", back)


def go_back(key, here=None):
    """Swap the current export and the previous one (doing it again swaps them back)."""
    if not has_previous(key, here): return False
    here = here or HERE
    folder, back = os.path.join(here, SOURCES[key]["folder"]), os.path.join(here, "previous", SOURCES[key]["folder"])
    swap = back + ".swap"
    shutil.rmtree(swap, ignore_errors=True); os.makedirs(folder, exist_ok=True)
    os.replace(folder, swap); os.replace(back, folder); os.replace(swap, back)
    return True


def imported(key):
    """Is the result of this app's last import still there and readable?"""
    name = {"strava_export": "import-strava-export.json", "garmin": "import-garmin.json",
            "apple": "import-apple.json", "samsung": "samsung.json"}[key]
    try: return app_paths.load_json(os.path.join(HERE, name)) is not None
    except ValueError: return False


def import_new_exports():
    """Run an app's importer when its folder has new files."""
    import importlib
    try: state = app_paths.load_json(STATE, {})
    except ValueError: state = {}                        # damaged: import everything again
    for k, src in SOURCES.items():
        if "module" not in src: continue
        folder = os.path.join(HERE, src["folder"])
        if keep_newest(k): print(f"{src['folder']}/: the newest export replaces the older one (kept in previous/{src['folder']}/).")
        fp = fingerprint(folder) if os.path.isdir(folder) else []
        if not fp or state.get(k) == fp and imported(k): continue
        print(f"New {src['name']} export found, importing...")
        try:
            importlib.import_module(src["module"]).main()
            state[k] = fp
        except SystemExit as e:
            print(f"  {e}")
        except Exception as e:
            print(f"  Could not import {src['name']} ({e.__class__.__name__}: {e}). The file may be incomplete.")
    app_paths.save_json(STATE, state)


def forget_heart_rate():
    """Versions before beta.4 saved the average heart rate of each activity. Nothing used it: erase it."""
    for path in glob.glob(os.path.join(HERE, "import-*.json")) + [os.path.join(HERE, n) for n in (
            "samsung.json", "tracks-synced.json", "tracks-synced.json.bak")]:
        try: data = app_paths.load_json(path, {})
        except ValueError: continue
        old = [m for m in (data.get("meta") or {}).values() if "hr" in m]
        for m in old: del m["hr"]
        if old: app_paths.save_json(path, data)


def update():
    import strava_sync
    forget_heart_rate()
    if strava_sync.read_env().get("REFRESH_TOKEN"):
        try: strava_sync.sync()
        except Exception as e: strava_sync.log(f"Strava sync failed: {e.__class__.__name__}: {e}")
    import_new_exports()
    build_heatmap.main()


def open_heatmap():
    if not os.path.exists(build_heatmap.OUT): update()
    open_path(build_heatmap.OUT)


def disconnect():
    import strava_sync
    print(PRIVACY)
    strava_sync.unschedule()
    strava_sync.disconnect()
    data = [p for p in glob.glob(os.path.join(HERE, "*")) + glob.glob(os.path.join(HERE, ".import-state.json*")) if os.path.basename(p) in (
        "heatmap.html", "sync.log", "samsung.json", "manual-additions.json", "config.json", ".import-state.json")
        or os.path.basename(p).startswith(("tracks-", "import-")) and p.endswith((".json", ".bak", ".tmp"))]
    data += [os.path.join(HERE, s["folder"]) for s in SOURCES.values() if "folder" in s and os.path.isdir(os.path.join(HERE, s["folder"]))]
    if os.path.isdir(PREVIOUS): data.append(PREVIOUS)
    if not data:
        print("No data files left."); return
    print("Your data files on this computer:\n  " + "\n  ".join(os.path.relpath(p, HERE) for p in data))
    if ask("Delete them all now? This cannot be undone.", False):
        import shutil
        for p in data:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        print("Deleted. The app itself is still here; you can delete this folder too.")
    else:
        print("Kept. Delete them yourself whenever you want.")


def main(argv):
    if "--selftest" in argv:
        return selftest(argv)
    if FROZEN and not argv:
        setup()  # Double-clicking the app always opens the setup page.
        return
    cmd = argv[0] if argv else ("open" if os.path.exists(CONFIG) else "setup")
    if cmd == "setup": setup_terminal() if "--terminal" in argv else setup()
    elif cmd == "update":
        update()
        if "--open" in argv: open_heatmap()
    elif cmd == "open": open_heatmap()
    elif cmd == "demo":
        if FROZEN: build_heatmap.demo()
        else: subprocess.run([sys.executable, os.path.join(BUNDLE_DIR, "build_heatmap.py"), "--demo", "--open"])
    elif cmd == "disconnect": disconnect()
    elif cmd == "unschedule":
        import strava_sync; strava_sync.unschedule()
    else:
        print(__doc__)


def selftest(argv):
    """Check frozen resources and a generated map; write status even without a console."""
    result_path = os.path.join(tempfile.gettempdir(), "heatmap-selftest.txt")
    if "--selftest-result" in argv:
        i = argv.index("--selftest-result")
        if i + 1 < len(argv): result_path = argv[i + 1]
    try:
        import fitdecode  # noqa: F401
        required = ("welcome.html", "template.html", "demo_routes.json", "app-logo.svg",
                    "lib/leaflet.js", "lib/leaflet.css", "lib/compatible-with-strava.svg")
        missing = [p for p in required if not os.path.isfile(os.path.join(BUNDLE_DIR, p))]
        if missing: raise RuntimeError("Missing bundled files: " + ", ".join(missing))
        if FROZEN and os.path.normcase(os.path.abspath(HERE)) != os.path.normcase(os.path.abspath(app_paths.DATA_DIR)):
            raise RuntimeError("App data folder is not in the expected user location")
        import import_apple_health, import_garmin, import_samsung, import_strava_export
        for m in (import_apple_health, import_garmin, import_samsung, import_strava_export):
            if m.HERE != app_paths.DATA_DIR: raise RuntimeError(f"{m.__name__} does not read the app data folder")
        old_open = os.environ.get("HEATMAP_NO_OPEN")
        os.environ["HEATMAP_NO_OPEN"] = "1"
        try:
            with tempfile.TemporaryDirectory(prefix="heatmap-selftest-") as temp_dir:
                out = build_heatmap.demo(temp_dir)
                if not FROZEN: build_heatmap.copy_runtime_assets(out)
                lib = os.path.join(temp_dir, "lib", "leaflet.js")
                if not os.path.isfile(out): raise RuntimeError("Demo map HTML was not created")
                if not os.path.isfile(lib): raise RuntimeError("Leaflet was not copied beside the demo map")
                if not os.path.isfile(os.path.join(temp_dir, "app-logo.svg")):
                    raise RuntimeError("App logo was not copied beside the demo map")
        finally:
            if old_open is None: os.environ.pop("HEATMAP_NO_OPEN", None)
            else: os.environ["HEATMAP_NO_OPEN"] = old_open
        report = "PASS: bundled resources, fitdecode and generated map verified\n"
        status = 0
    except Exception as exc:
        report = f"FAIL: {type(exc).__name__}: {exc}\n"
        status = 1
    try:
        os.makedirs(os.path.dirname(os.path.abspath(result_path)), exist_ok=True)
        with open(result_path, "w", encoding="utf-8") as f: f.write(report)
    except Exception:
        return 1
    return status


if __name__ == "__main__":
    result = main(sys.argv[1:])
    if result is not None: raise SystemExit(result)
