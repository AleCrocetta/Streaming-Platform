import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from v2.launcher import ensure_local_network, graceful_shutdown, require_free_port
from v2.portable import DriveError


class LauncherTests(unittest.TestCase):
    def make_profile(self, root):
        profile = Path(root)
        (profile / "config").mkdir()
        (profile / "data").mkdir()
        return profile

    def test_local_network_is_created_and_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            profile = self.make_profile(td)
            ensure_local_network(profile)
            path = profile / "config" / "network.xml"
            before = path.read_bytes()
            self.assertIn(b"127.0.0.1", before)
            ensure_local_network(profile)
            self.assertEqual(path.read_bytes(), before)

    def test_unsafe_network_not_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            profile = self.make_profile(td)
            path = profile / "config" / "network.xml"
            path.write_text("<NetworkConfiguration />", encoding="utf-8")
            with self.assertRaises(DriveError):
                ensure_local_network(profile)
            self.assertEqual(path.read_text(encoding="utf-8"), "<NetworkConfiguration />")

    def test_missing_network_in_existing_profile_refused(self):
        with tempfile.TemporaryDirectory() as td:
            profile = self.make_profile(td)
            (profile / "data" / "existing.db").touch()
            with self.assertRaises(DriveError):
                ensure_local_network(profile)
            self.assertFalse((profile / "config" / "network.xml").exists())

    @patch("v2.launcher.socket.socket")
    def test_occupied_port_refused(self, socket_factory):
        socket_factory.return_value.__enter__.return_value.bind.side_effect = OSError("busy")
        with self.assertRaises(DriveError):
            require_free_port()

    @patch("v2.launcher.check_local_server", return_value=False)
    def test_graceful_shutdown_waits_for_managed_process(self, health):
        server = Mock()
        proc = server.process
        proc.poll.return_value = None
        proc.wait.return_value = 0
        client = Mock()
        client.token = "test-token"
        graceful_shutdown(server, client)
        client.request.assert_called_once_with("POST", "/System/Shutdown", timeout=10)
        proc.wait.assert_called_once_with(timeout=30)
        proc.terminate.assert_not_called()
        self.assertIsNone(server.process)

    def test_shutdown_without_token_refused(self):
        server = Mock()
        server.process.poll.return_value = None
        client = Mock()
        client.token = None
        with self.assertRaises(DriveError):
            graceful_shutdown(server, client)
        client.request.assert_not_called()
