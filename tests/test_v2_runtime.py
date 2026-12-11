"""Offline tests for Jellyfin launch planning and managed shutdown."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from v2.portable import DriveError, prepare_drive
from v2.runtime import ManagedServer, check_local_server, create_plan, find_server


class RuntimeTests(unittest.TestCase):
    def make_layout(self, root):
        layout = prepare_drive(root)
        path = layout.runtime("windows-x64", "Jellyfin")
        executable = path / "jellyfin.exe"
        executable.write_bytes(b"fixture")
        (path / ".streaming-platform-component.json").write_text(json.dumps({
            "component": "Jellyfin", "target": "windows-x64", "status": "staged-not-tested"
        }), encoding="utf-8")
        return layout, executable

    def test_explicit_external_drive_paths(self):
        with tempfile.TemporaryDirectory() as td:
            layout, executable = self.make_layout(td)
            plan = create_plan(layout, "windows-x64", "test-device")
            self.assertEqual(plan.executable, executable)
            for item in ("data", "config", "cache", "logs"):
                self.assertIn(str(plan.profile / item), plan.args)
                self.assertTrue((plan.profile / item).is_dir())
            self.assertTrue(plan.profile.is_relative_to(layout.root))

    def test_missing_receipt_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            layout, executable = self.make_layout(td)
            (executable.parent / ".streaming-platform-component.json").unlink()
            with self.assertRaises(DriveError):
                find_server(layout, "windows-x64")

    def test_health_failure(self):
        with patch("v2.runtime.urllib.request.urlopen", side_effect=OSError("offline")):
            self.assertFalse(check_local_server())

    def test_manages_only_its_process(self):
        with tempfile.TemporaryDirectory() as td:
            layout, _ = self.make_layout(td)
            plan = create_plan(layout, "windows-x64", "device")
            process = Mock()
            process.pid = 1234
            process.poll.return_value = None
            process.wait.return_value = 0
            with patch("v2.runtime.check_local_server", return_value=False), patch(
                "v2.runtime.subprocess.Popen", return_value=process
            ) as popen:
                managed = ManagedServer(plan)
                self.assertEqual(managed.start(), 1234)
                popen.assert_called_once()
                managed.stop()
                process.terminate.assert_called_once()
                self.assertIsNone(managed.process)

    def test_refuses_existing_server(self):
        with tempfile.TemporaryDirectory() as td:
            layout, _ = self.make_layout(td)
            plan = create_plan(layout, "windows-x64", "device")
            with patch("v2.runtime.check_local_server", return_value=True):
                with self.assertRaises(DriveError):
                    ManagedServer(plan).start()


if __name__ == "__main__":
    unittest.main()
