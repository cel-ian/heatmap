"""Shared paths and install-location checks for packaged Heatmap apps."""
import json, ntpath, os, shutil, sys, tempfile, time

FROZEN = bool(getattr(sys, "frozen", False))
BUNDLE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))

if FROZEN and sys.platform == "darwin":
    DATA_DIR = os.path.join(os.path.expanduser("~/Library/Application Support"), "heatmap")
elif FROZEN and sys.platform == "win32":
    DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "heatmap")
elif FROZEN:
    DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "heatmap")
else:
    DATA_DIR = os.path.dirname(os.path.abspath(__file__))

os.makedirs(DATA_DIR, exist_ok=True)


def save_text(path, text):
    """Write a file in one go: if the computer stops halfway, the old version is still there, whole."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text); f.flush(); os.fsync(f.fileno())
    _replace(tmp, path)


def _replace(tmp, path):
    for attempt in range(10):
        try: return os.replace(tmp, path)
        except PermissionError:              # Windows: another program is reading the file right now
            if attempt == 9: raise
            time.sleep(0.2)


def save_json(path, value, backup=False, **options):
    """backup: also keep a second copy (<path>.bak), for data that can't always be downloaded again."""
    save_text(path, json.dumps(value, ensure_ascii=False, **options))
    if backup:
        shutil.copyfile(path, path + ".bak.tmp"); _replace(path + ".bak.tmp", path + ".bak")


def load_json(path, default=None):
    """Read a JSON file; default when there is none. A damaged file is never taken for an empty one."""
    if not os.path.exists(path): return default
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except ValueError as e:
        if os.path.exists(path + ".bak"):
            with open(path + ".bak", encoding="utf-8") as f: return json.load(f)
        raise ValueError(f"{os.path.basename(path)} is damaged and was left as it is ({e})") from e

INSTALL_WARNING = "Move Heatmap to Applications, then open it again"
WINDOWS_INSTALL_WARNING = "Unzip Heatmap to a normal folder, then open it again"


def mac_install_warning(executable=None):
    """Explain when a frozen Mac app is being run from a translocated or uninstalled copy."""
    if not FROZEN or sys.platform != "darwin":
        return ""
    executable = os.path.abspath(executable or sys.executable).replace("\\", "/")
    if "/AppTranslocation/" in executable:
        return INSTALL_WARNING
    parts = executable.split("/")
    app_index = next((i for i, part in enumerate(parts) if part.endswith(".app")), -1)
    if app_index < 0:
        return INSTALL_WARNING
    bundle = os.path.realpath("/".join(parts[:app_index + 1]))
    roots = ("/Applications", os.path.expanduser("~/Applications"))
    for root in roots:
        root = os.path.realpath(root)
        try:
            if os.path.commonpath((bundle, root)) == root:
                return ""
        except ValueError:
            pass
    return INSTALL_WARNING


def windows_install_warning(executable=None, temp_dir=None):
    """Prevent a scheduled task from pointing into Windows' temporary ZIP extraction folder."""
    if not FROZEN or sys.platform != "win32":
        return ""
    executable = ntpath.normcase(ntpath.abspath(executable or sys.executable))
    temp_dir = ntpath.normcase(ntpath.abspath(temp_dir or tempfile.gettempdir()))
    try:
        if ntpath.commonpath((executable, temp_dir)) == temp_dir:
            return WINDOWS_INSTALL_WARNING
    except ValueError:
        pass
    return ""


def install_warning(executable=None, temp_dir=None):
    """Warn when the frozen app is launched from a location that won't persist."""
    if sys.platform == "darwin":
        return mac_install_warning(executable)
    if sys.platform == "win32":
        return windows_install_warning(executable, temp_dir)
    return ""
