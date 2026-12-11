import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import paths


class PathTests(unittest.TestCase):
    def test_source_data_root(self):
        self.assertEqual(paths.data_root(), Path(__file__).resolve().parents[1])

    def test_windows_exe_next_to_media(self):
        with patch.object(paths.sys, "frozen", True, create=True), patch.object(paths.sys, "executable", "C:/Gift/StreamingPlatform.exe"), patch.object(paths.sys, "platform", "win32"):
            self.assertEqual(paths.data_root(), Path("C:/Gift").absolute())

    def test_mac_app_next_to_media(self):
        with patch.object(paths.sys, "frozen", True, create=True), patch.object(paths.sys, "executable", "/Gift/StreamingPlatform.app/Contents/MacOS/StreamingPlatform"), patch.object(paths.sys, "platform", "darwin"):
            self.assertEqual(paths.data_root(), Path("/Gift").absolute())

    def test_embedded_asset_path(self):
        with patch.object(paths.sys, "frozen", True, create=True), patch.object(paths.sys, "_MEIPASS", "/bundle", create=True):
            self.assertEqual(paths.asset_path("scripts/index.html"), Path("/bundle/scripts/index.html"))


if __name__ == "__main__":
    unittest.main()
