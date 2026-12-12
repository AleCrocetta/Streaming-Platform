"""Offline tests for the disposable-profile setup API."""
import io
import tempfile
import unittest
from unittest.mock import Mock

from v2.portable import DriveError, prepare_drive
from v2.setup_jellyfin import LocalJellyfin, configure_new_profile, expected_libraries


class SetupTests(unittest.TestCase):
    def test_modern_authorization_header_carries_token(self):
        client = LocalJellyfin()
        client.opener = Mock()
        response = io.BytesIO(b"[]")
        client.opener.open.return_value = response
        client.token = "sample-token"
        self.assertEqual(client.request("GET", "/Library/VirtualFolders"), [])
        request = client.opener.open.call_args.args[0]
        self.assertTrue(request.get_header("Authorization").startswith("MediaBrowser "))
        self.assertIn('Token="sample-token"', request.get_header("Authorization"))
        self.assertIsNone(request.get_header("X-emby-token"))
        self.assertNotIn("sample-token", request.full_url)

    def test_binary_stream_requires_token_and_returns_bytes(self):
        client = LocalJellyfin()
        client.opener = Mock()
        with self.assertRaises(DriveError):
            client.request("GET", "/Videos/test/stream.mp4", binary=True)
        client.opener.open.assert_not_called()
        client.token = "sample-token"
        client.opener.open.return_value = io.BytesIO(b"\x00\x01video")
        self.assertEqual(client.request("GET", "/Videos/test/stream.mp4", binary=True),
                         b"\x00\x01video")
        request = client.opener.open.call_args.args[0]
        self.assertEqual(request.get_header("Accept"), "video/mp4")
        self.assertIn('Token="sample-token"', request.get_header("Authorization"))

    def test_unauthenticated_request_has_no_token(self):
        client = LocalJellyfin()
        client.opener = Mock()
        client.opener.open.return_value = io.BytesIO(b"{}")
        client.request("GET", "/System/Info/Public")
        request = client.opener.open.call_args.args[0]
        self.assertNotIn('Token=', request.get_header("Authorization"))

    def test_existing_profile_refused_before_any_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            client = Mock()
            client.request.return_value = {"StartupWizardCompleted": True}
            with self.assertRaises(DriveError):
                configure_new_profile(client, layout, "test-admin", "test-password-long-enough")
            client.request.assert_called_once_with("GET", "/System/Info/Public")
            client.authenticate.assert_not_called()

    def test_initial_setup_and_media_paths(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            client = Mock()
            libraries = expected_libraries(layout)
            entries = [{"Name": name, "CollectionType": kind, "Locations": [path]}
                       for name, (kind, path) in libraries.items()]
            client.request.side_effect = [
                {"StartupWizardCompleted": False}, {"Name": "initial"},
                None, None, None, None, [], None, None, entries,
                {"StartupWizardCompleted": True},
            ]
            configure_new_profile(client, layout, "test-admin", "test-password-long-enough")
            client.authenticate.assert_called_once_with("test-admin", "test-password-long-enough")
            client.request.assert_any_call("POST", "/Startup/RemoteAccess", {"EnableRemoteAccess": False})
            client.request.assert_any_call("POST", "/Startup/Configuration", {
                "ServerName": "Streaming Platform", "UICulture": "it",
                "MetadataCountryCode": "IT", "PreferredMetadataLanguage": "it"})
            for name, (kind, path) in libraries.items():
                client.request.assert_any_call(
                    "POST", "/Library/VirtualFolders",
                    {"LibraryOptions": {"PathInfos": [{"Path": path}], "EnableRealtimeMonitor": False}},
                    {"name": name, "collectionType": kind, "refreshLibrary": "false"})


if __name__ == "__main__":
    unittest.main()
