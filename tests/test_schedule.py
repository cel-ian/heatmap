"""Hourly sync scheduling on Windows, macOS and Linux.

The simulated tests run anywhere: they fake the OS and the system commands, and check what
the code would install. With HEATMAP_REAL_SCHEDULE=1 (set in CI on real macOS/Linux/Windows
machines), the real scheduler is used, then cleaned up.
"""
import os, platform, plistlib, subprocess, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import strava_sync as s  # noqa: E402


class FakeCrontab:
    """Stands in for the `crontab` command: keeps the table in memory."""
    def __init__(self, table=""):
        self.table, self.calls = table, []

    def run(self, cmd, input=None, **kw):
        self.calls.append(cmd)
        if cmd[0] == "crontab" and cmd[1] == "-l":
            return subprocess.CompletedProcess(cmd, 0 if self.table else 1, self.table, "")
        if cmd[0] == "crontab" and cmd[1] == "-":
            self.table = input
            return subprocess.CompletedProcess(cmd, 0, "", "")
        raise AssertionError(f"unexpected command {cmd}")


class LinuxCron(unittest.TestCase):
    def test_install_keeps_other_jobs_and_is_idempotent(self):
        cron = FakeCrontab("30 2 * * * backup.sh\n")
        with mock.patch("platform.system", return_value="Linux"), mock.patch("subprocess.run", cron.run):
            s.schedule(); s.schedule()          # twice: still one line
        lines = cron.table.strip().splitlines()
        self.assertIn("30 2 * * * backup.sh", lines)
        ours = [l for l in lines if s.TASK in l]
        self.assertEqual(len(ours), 1)
        self.assertTrue(ours[0].startswith("0 * * * * "))
        self.assertIn(os.path.join(s.HERE, "heatmap.py") + '" update', ours[0])

    def test_empty_crontab(self):
        cron = FakeCrontab("")
        with mock.patch("platform.system", return_value="Linux"), mock.patch("subprocess.run", cron.run):
            s.schedule()
        self.assertEqual(len(cron.table.strip().splitlines()), 1)

    def test_unschedule_removes_only_ours(self):
        cron = FakeCrontab("30 2 * * * backup.sh\n")
        with mock.patch("platform.system", return_value="Linux"), mock.patch("subprocess.run", cron.run):
            s.schedule(); s.unschedule()
        self.assertEqual(cron.table.strip(), "30 2 * * * backup.sh")


class MacLaunchd(unittest.TestCase):
    def test_plist_is_valid_and_loaded(self):
        calls = []
        with tempfile.TemporaryDirectory() as home, \
                mock.patch("platform.system", return_value="Darwin"), \
                mock.patch("os.path.expanduser", side_effect=lambda p: p.replace("~", home)), \
                mock.patch("subprocess.run", side_effect=lambda c, **k: calls.append(c) or subprocess.CompletedProcess(c, 0, "", "")):
            s.schedule()
            path = os.path.join(home, "Library", "LaunchAgents", s.LAUNCHD + ".plist")
            with open(path, "rb") as f:
                plist = plistlib.load(f)        # fails if the XML is not a valid plist
            self.assertEqual(plist["Label"], s.LAUNCHD)
            self.assertEqual(plist["StartInterval"], 3600)
            self.assertEqual(plist["ProgramArguments"], [sys.executable, os.path.join(s.HERE, "heatmap.py"), "update"])
            self.assertEqual(calls[-1][:2], ["launchctl", "load"])
            self.assertEqual(os.path.normpath(calls[-1][2]), os.path.normpath(path))
            s.unschedule()
            self.assertFalse(os.path.exists(path))


class WindowsTask(unittest.TestCase):
    def test_task_scheduler_command(self):
        calls = []
        with mock.patch("platform.system", return_value="Windows"), \
                mock.patch("subprocess.run", side_effect=lambda c, **k: calls.append(c) or subprocess.CompletedProcess(c, 0, "", "")):
            s.schedule()
        self.assertEqual(calls[0][0], "powershell")
        self.assertIn("Register-ScheduledTask", calls[0][-1])
        self.assertIn(s.TASK, calls[0][-1])

    def test_frozen_app_in_temp_is_not_scheduled(self):
        warning = "Unzip Heatmap to a normal folder, then open it again"
        with mock.patch.object(s.app_paths, "install_warning", return_value=warning), \
                mock.patch("subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, warning):
                s.schedule()
        run.assert_not_called()


@unittest.skipUnless(os.environ.get("HEATMAP_REAL_SCHEDULE") == "1", "real scheduler: CI only")
class RealScheduler(unittest.TestCase):
    """Installs the real hourly job on this machine, checks it exists, removes it."""
    def test_real(self):
        try:
            result = subprocess.run(
                [sys.executable, "-c",
                 "import sys; sys.path[:0] = sys.argv[1:3]; "
                 "from test_schedule import _run_real_schedule_check; _run_real_schedule_check()",
                 os.path.dirname(__file__), os.path.dirname(os.path.dirname(__file__))],
                capture_output=True, text=True, timeout=90,
                cwd=os.path.dirname(os.path.dirname(__file__)))
        except subprocess.TimeoutExpired as e:
            self.fail(f"real scheduler test exceeded 90 seconds: {e}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def _run_real_schedule_check():
    """Run scheduler checks in a killable child so a stuck OS scheduler can't hang unittest."""
    system = platform.system()
    try:
        s.schedule()
        if system == "Linux":
            out = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=15).stdout
            assert s.TASK in out, "scheduled cron entry not found"
        elif system == "Darwin":
            out = subprocess.run(["launchctl", "list"], capture_output=True, text=True, timeout=15).stdout
            assert s.LAUNCHD in out, "launchd job not found"
        else:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-ScheduledTask -TaskName '{s.TASK}'"],
                               capture_output=True, text=True, timeout=15)
            assert r.returncode == 0, r.stderr
    finally:
        s.unschedule()
    if system == "Linux":
        out = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=15).stdout
        assert s.TASK not in out, "cron entry remains after unschedule"


if __name__ == "__main__":
    unittest.main()
