import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from v2.portable import DriveError, TARGETS, prepare_drive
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

    @patch("v2.prepare_app.shutil.disk_usage", return_value=Mock(free=12 * 1024**3))
    @patch("v2.prepare_app.load_artifacts")
    @patch("v2.prepare_app.preflight", return_value={"warnings": []})
    @patch("v2.prepare_app.install_artifact")
    def test_prepare_all_preserves_existing_media(self, install, preflight, load, usage):
        entries = {(component, target): {"component": component, "target": target}
                   for target in TARGETS for component in ("Jellyfin", "FFmpeg")}
        load.return_value = entries
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            media = layout.media("Movies") / "existing.mp4"
            media.write_bytes(b"keep")
            messages = []
            result = prepare_test_folder(td, "all", messages.append)
            self.assertEqual(result, layout)
            self.assertEqual(media.read_bytes(), b"keep")
            self.assertEqual([call.args[1] for call in install.call_args_list],
                             list(entries.values()))
            self.assertEqual([call.args[1] for call in preflight.call_args_list], list(TARGETS))
            self.assertEqual(len(messages), 6)

    @patch("v2.prepare_app.shutil.disk_usage", return_value=Mock(free=7 * 1024**3))
    @patch("v2.prepare_app.load_artifacts")
    @patch("v2.prepare_app.install_artifact")
    def test_all_requires_reserve_before_changes(self, install, load, usage):
        load.return_value = {(component, target): {"component": component}
                             for target in TARGETS for component in ("Jellyfin", "FFmpeg")}
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(DriveError, "8 GiB"):
                prepare_test_folder(td, "all")
            install.assert_not_called()
            self.assertEqual(list(Path(td).iterdir()), [])

    def test_unknown_target_refused(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(DriveError):
                prepare_test_folder(td, "unsupported")
