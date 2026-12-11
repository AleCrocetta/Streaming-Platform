"""Offline tests for the disposable-profile setup API."""
import tempfile
import unittest
from unittest.mock import Mock

from v2.portable import DriveError, prepare_drive
from v2.setup_jellyfin import configure_new_profile, expected_libraries


class SetupTests(unittest.TestCase):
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
            for name, (kind, path) in libraries.items():
                client.request.assert_any_call(
                    "POST", "/Library/VirtualFolders",
                    {"LibraryOptions": {"PathInfos": [{"Path": path}], "EnableRealtimeMonitor": False}},
                    {"name": name, "collectionType": kind, "refreshLibrary": "false"})


if __name__ == "__main__":
    unittest.main()
