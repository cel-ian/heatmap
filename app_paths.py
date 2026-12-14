"""Shared paths and install-location checks for packaged Heatmap apps."""
import ntpath, os, sys, tempfile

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
