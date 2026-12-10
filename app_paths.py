"""Shared paths for packaged and Python ZIP versions of Heatmap."""
import os, sys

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
