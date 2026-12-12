import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import plistlib

from v2.app import application_folder, device_identifier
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
