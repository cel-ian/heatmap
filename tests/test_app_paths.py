import sys, unittest
from unittest import mock

import app_paths


class InstallWarning(unittest.TestCase):
    def test_windows_temp_executable_requires_unzipping(self):
        with mock.patch.object(app_paths, "FROZEN", True), \
                mock.patch.object(sys, "platform", "win32"):
            warning = app_paths.install_warning(
                r"C:\Users\celia\AppData\Local\Temp\Heatmap\Heatmap.exe",
                r"C:\Users\celia\AppData\Local\Temp")
        self.assertEqual(warning, app_paths.WINDOWS_INSTALL_WARNING)

    def test_windows_executable_outside_temp_is_allowed(self):
        with mock.patch.object(app_paths, "FROZEN", True), \
                mock.patch.object(sys, "platform", "win32"):
            warning = app_paths.install_warning(
                r"C:\Users\celia\Apps\Heatmap\Heatmap.exe",
                r"C:\Users\celia\AppData\Local\Temp")
        self.assertEqual(warning, "")

    def test_unfrozen_windows_python_has_no_install_warning(self):
        with mock.patch.object(app_paths, "FROZEN", False), \
                mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(app_paths.install_warning(r"C:\Temp\python.exe", r"C:\Temp"), "")


if __name__ == "__main__":
    unittest.main()
