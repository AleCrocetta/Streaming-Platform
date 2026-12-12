import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from v2.portable import DriveError, prepare_drive
from v2.prepare_app import prepare_test_folder


class PrepareAppTests(unittest.TestCase):
    @patch("v2.prepare_app.shutil.disk_usage")
    @patch("v2.prepare_app.load_artifacts")
    @patch("v2.prepare_app.install_artifact")
    def test_refuses_unprepared_nonempty_folder(self, install, load, usage):
        usage.return_value = Mock(free=8 * 1024**3)
        load.return_value = {("Jellyfin", "windows-x64"): {}, ("FFmpeg", "windows-x64"): {}}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "important.txt").write_text("keep")
            with self.assertRaises(DriveError):
                prepare_test_folder(root, "windows-x64")
            install.assert_not_called()
            self.assertEqual((root / "important.txt").read_text(), "keep")

    @patch("v2.prepare_app.shutil.disk_usage")
    @patch("v2.prepare_app.load_artifacts")
    @patch("v2.prepare_app.preflight", return_value={"warnings": []})
    @patch("v2.prepare_app.install_artifact")
    def test_prepares_both_components(self, install, preflight, load, usage):
        usage.return_value = Mock(free=8 * 1024**3)
        entries = [{"component": "Jellyfin"}, {"component": "FFmpeg"}]
        load.return_value = {(entry["component"], "windows-x64"): entry for entry in entries}
        with tempfile.TemporaryDirectory() as td:
            messages = []
            layout = prepare_test_folder(td, "windows-x64", messages.append)
            self.assertTrue(layout.manifest.is_file())
            self.assertEqual([call.args[1] for call in install.call_args_list], entries)
            self.assertEqual(len(messages), 2)
