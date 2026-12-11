"""Offline tests for official Jellyfin release candidate audit."""
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from v2.audit_server import (build_manifest, download_and_audit,
                             inspect_archive, validate_candidates)
from v2.portable import DriveError


class FakeResponse(io.BytesIO):
    status = 200

    def __init__(self, content, url):
        super().__init__(content)
        self.url = url

    def geturl(self):
        return self.url


class ServerAuditTests(unittest.TestCase):
    def candidates(self):
        root = Path(__file__).resolve().parents[1]
        return json.loads((root / "v2" / "server-candidates.json").read_text())

    def test_latest_stable_paths_are_version_named(self):
        for target, entry in validate_candidates(self.candidates()).items():
            self.assertTrue(entry["url"].startswith("https://ams1.mirror.jellyfin.org/main/files/server/"))
            self.assertIn("/latest-stable/", entry["url"])
            self.assertIn("jellyfin_12.4-", entry["filename"])

    def test_exact_official_candidates(self):
        self.assertEqual(len(validate_candidates(self.candidates())), 3)

    def test_reject_modified_origin(self):
        entries = self.candidates()
        entries["artifacts"][0]["url"] = "https://example.net/fake.zip"
        with self.assertRaises(DriveError):
            validate_candidates(entries)

    def test_reject_unreviewed_mirror(self):
        entries = self.candidates()
        entries["artifacts"][0]["url"] = entries["artifacts"][0]["url"].replace("ams1.mirror.jellyfin.org", "other.mirror.jellyfin.org")
        with self.assertRaises(DriveError):
            validate_candidates(entries)

    def test_reject_mismatched_target(self):
        entries = self.candidates()
        entries["artifacts"][1]["target"] = "windows-x64"
        with self.assertRaises(DriveError):
            validate_candidates(entries)

    def test_archive_executable_inspection(self):
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "example.zip"
            with zipfile.ZipFile(archive, "w") as file:
                file.writestr("system/jellyfin.exe", b"fixture")
            inspect_archive(archive, "zip", "windows-x64")
            with zipfile.ZipFile(archive, "w") as file:
                file.writestr("fake.exe", b"fixture")
            with self.assertRaises(DriveError):
                inspect_archive(archive, "zip", "windows-x64")

    def test_tarball_dot_prefix_and_path_escape(self):
        import tarfile
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "sample.tar.xz"
            with tarfile.open(archive, "w:xz") as tar:
                info = tarfile.TarInfo("./jellyfin")
                payload = b"fixture"
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
            inspect_archive(archive, "tar.xz", "macos-arm64")
            with tarfile.open(archive, "w:xz") as tar:
                info = tarfile.TarInfo("./../jellyfin")
                info.size = 3
                tar.addfile(info, io.BytesIO(b"bad"))
            with self.assertRaises(DriveError):
                inspect_archive(archive, "tar.xz", "macos-arm64")

    def test_streamed_hash_verification(self):
        with tempfile.TemporaryDirectory() as td:
            content = io.BytesIO()
            with zipfile.ZipFile(content, "w") as z:
                z.writestr("jellyfin.exe", b"fixture")
            data = content.getvalue()
            entry = {
                "component": "Jellyfin",
                "target": "windows-x64", "version": "12.4",
                "filename": "test.zip", "size": len(data), "format": "zip",
                "url": "https://repo.jellyfin.org/main/files/server/windows/stable/v12.4/amd64/test.zip",
            }
            def response(*args, **kwargs):
                return FakeResponse(data, entry["url"])
            with patch("v2.audit_server.urllib.request.urlopen", side_effect=response):
                result = download_and_audit(entry, Path(td) / "download.zip")
            self.assertEqual(result["sha256"], hashlib.sha256(data).hexdigest())
            entry["size"] += 1
            with patch("v2.audit_server.urllib.request.urlopen", side_effect=response):
                with self.assertRaisesRegex(DriveError, "read %d, expected %d" % (len(data), len(data) + 1)):
                    download_and_audit(entry, Path(td) / "wrong-size.zip")

    def test_one_failed_audit_does_not_produce_manifest(self):
        candidates = self.candidates()
        with tempfile.TemporaryDirectory() as td:
            with patch("v2.audit_server.download_and_audit", side_effect=DriveError("network offline")):
                with self.assertRaises(DriveError):
                    build_manifest(candidates, {"schema": 1, "artifacts": []}, Path(td))


if __name__ == "__main__":
    unittest.main()
