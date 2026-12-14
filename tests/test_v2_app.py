import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import plistlib

from v2.app import LauncherWindow, Session, application_folder, device_identifier
from v2.portable import DriveError


class AppTests(unittest.TestCase):
    def test_windows_folder(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            self.assertEqual(application_folder(root / "StreamingPlatformV2.exe", "windows-x64"), root)

    def test_mac_bundle_folder(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            executable = root / "StreamingPlatformV2.app" / "Contents" / "MacOS" / "StreamingPlatformV2"
            self.assertEqual(application_folder(executable, "macos-arm64"), root)

    @patch("v2.app.subprocess.check_output")
    def test_mac_device_identifier(self, command):
        identifier = "12345678-1234-1234-1234-123456789abc"
        command.return_value = plistlib.dumps([{"IOPlatformUUID": identifier.upper()}])
        self.assertEqual(device_identifier("macos-arm64"), identifier)

    @patch("v2.app.subprocess.check_output")
    def test_bad_device_identifier(self, command):
        command.return_value = plistlib.dumps([{"IOPlatformUUID": "invalid"}])
        with self.assertRaises(DriveError):
            device_identifier("macos-x64")

    def test_refresh_requires_running_authenticated_session(self):
        session = Session()
        session.client = Mock(token="test-token")
        with self.assertRaises(DriveError):
            session.refresh_library()
        session.server = Mock(process=None)
        with self.assertRaises(DriveError):
            session.refresh_library()
        session.server.process = Mock()
        session.server.process.poll.return_value = 1
        with self.assertRaises(DriveError):
            session.refresh_library()
        session.server.process.poll.return_value = None
        session.client.token = None
        with self.assertRaises(DriveError):
            session.refresh_library()
        session.client.request.assert_not_called()

    def test_refresh_requests_authenticated_library_scan(self):
        session = Session()
        session.server = Mock()
        session.server.process.poll.return_value = None
        session.client = Mock(token="test-token")
        session.refresh_library()
        session.client.request.assert_called_once_with("POST", "/Library/Refresh", timeout=30)

    def test_refresh_button_runs_worker_only_when_running(self):
        window = LauncherWindow.__new__(LauncherWindow)
        window.session = Mock()
        window.set_state = Mock()
        window.launch_worker = Mock()
        window.state = "idle"
        window.refresh_library()
        window.launch_worker.assert_not_called()
        window.state = "running"
        window.refresh_library()
        self.assertEqual(window.set_state.call_args.args[0], "refreshing")
        window.launch_worker.assert_called_once_with("refresh", window.session.refresh_library)

    @patch("v2.app.messagebox.showerror")
    def test_refresh_failure_preserves_stop_controls(self, error):
        window = LauncherWindow.__new__(LauncherWindow)
        window.session = Mock()
        window.window = Mock()
        window.events = Mock()
        window.events.get_nowait.return_value = ("refresh", "scan failed")
        window.set_state = Mock()
        window.poll()
        self.assertEqual(window.set_state.call_args.args[0], "running")
        error.assert_called_once()

    def test_refresh_acceptance_keeps_server_running(self):
        window = LauncherWindow.__new__(LauncherWindow)
        window.window = Mock()
        window.events = Mock()
        window.events.get_nowait.return_value = ("refresh", None)
        window.set_state = Mock()
        window.poll()
        state, status = window.set_state.call_args.args
        self.assertEqual(state, "running")
        self.assertIn("Scansione richiesta", status)
