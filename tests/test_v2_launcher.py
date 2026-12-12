import errno
import socket
import sys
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

    @patch("v2.launcher.sys.platform", "darwin")
    @patch("v2.launcher.socket.socket")
    def test_posix_active_connection_refused(self, socket_factory):
        probe = socket_factory.return_value.__enter__.return_value
        probe.connect_ex.return_value = 0
        with self.assertRaises(DriveError):
            require_free_port()
        probe.bind.assert_not_called()

    @patch("v2.launcher.sys.platform", "darwin")
    @patch("v2.launcher.socket.socket")
    def test_posix_connection_refused_means_no_listener(self, socket_factory):
        probe = socket_factory.return_value.__enter__.return_value
        probe.connect_ex.return_value = errno.ECONNREFUSED
        require_free_port()
        probe.bind.assert_not_called()

    @patch("v2.launcher.sys.platform", "darwin")
    @patch("v2.launcher.socket.socket")
    def test_posix_unexpected_error_fails_closed(self, socket_factory):
        probe = socket_factory.return_value.__enter__.return_value
        probe.connect_ex.return_value = errno.ETIMEDOUT
        with self.assertRaises(DriveError):
            require_free_port()

    def test_active_listener_refused(self):
        for host in ("127.0.0.1", "0.0.0.0"):
            with self.subTest(host=host), socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
                if sys.platform == "win32":
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                listener.bind((host, 0))
                listener.listen(1)
                with self.assertRaises(DriveError):
                    require_free_port(listener.getsockname()[1])

    @unittest.skipIf(sys.platform == "win32", "POSIX address reuse semantics")
    def test_restart_after_active_close(self):
        # The server closes its accepted connection first, producing TIME_WAIT.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = listener.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port), timeout=5) as peer:
                connection, _ = listener.accept()
                with connection:
                    connection.shutdown(socket.SHUT_WR)
                    self.assertEqual(peer.recv(1), b"")
                    peer.shutdown(socket.SHUT_WR)
                    connection.settimeout(5)
                    self.assertEqual(connection.recv(1), b"")
        require_free_port(port)

    @unittest.skipUnless(sys.platform == "win32", "Windows exclusive binding")
    @patch("v2.launcher.socket.socket")
    def test_windows_listen_collision_refused(self, socket_factory):
        socket_factory.return_value.__enter__.return_value.listen.side_effect = OSError("busy")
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
