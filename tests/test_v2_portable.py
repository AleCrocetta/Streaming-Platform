"""Portable storage tests; no Jellyfin installation is required."""
import tempfile
import unittest
from pathlib import Path

from v2.portable import (
    DriveError, allocate_profile, prepare_drive, preflight,
    profile_key, read_manifest, target_for,
)


class TargetTests(unittest.TestCase):
    def test_windows(self):
        self.assertEqual(target_for("win32", "AMD64"), "windows-x64")

    def test_mac_intel(self):
        self.assertEqual(target_for("darwin", "x86_64"), "macos-x64")

    def test_mac_arm(self):
        self.assertEqual(target_for("darwin", "arm64"), "macos-arm64")

    def test_unsupported(self):
        with self.assertRaises(DriveError):
            target_for("linux", "x86_64")


class LayoutTests(unittest.TestCase):
    def test_all_runtime_folders_present(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            self.assertEqual(read_manifest(layout)["layout_version"], 1)
            for target in ("windows-x64", "macos-x64", "macos-arm64"):
                self.assertTrue(layout.runtime(target, "Jellyfin").is_dir())
                self.assertTrue(layout.runtime(target, "FFmpeg").is_dir())

    def test_media_folders_present(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            for kind in ("Movies", "TV-Shows", "Downloads", "Imports"):
                self.assertTrue(layout.media(kind).is_dir())

    def test_idempotent_and_preserves_media(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            (layout.media("Movies") / "example.mp4").write_bytes(b"test")
            prepare_drive(td)
            self.assertTrue((layout.media("Movies") / "example.mp4").exists())

    def test_nonempty_needs_explicit_consent(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "old.txt").write_text("keep")
            with self.assertRaises(DriveError):
                prepare_drive(td)
            prepare_drive(td, allow_nonempty=True)
            self.assertEqual((Path(td) / "old.txt").read_text(), "keep")

    def test_profiles_are_isolated(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            a = allocate_profile(layout, "windows-x64", "one")
            b = allocate_profile(layout, "windows-x64", "two")
            c = allocate_profile(layout, "macos-arm64", "one")
            self.assertEqual(len({a, b, c}), 3)
            self.assertTrue((a / "data").is_dir())
            self.assertNotIn("one", str(a))

    def test_invalid_key(self):
        with self.assertRaises(DriveError):
            profile_key("../escape", "device")
        with self.assertRaises(DriveError):
            profile_key("windows-x64", " ")

    def test_bad_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            layout.manifest.write_text("{", encoding="utf-8")
            with self.assertRaises(DriveError):
                prepare_drive(td)

    def test_preflight_honest_about_missing_components(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            report = preflight(layout, "windows-x64", min_free_bytes=0)
            self.assertEqual(set(report["missing_components"]), {"Jellyfin", "FFmpeg"})
            self.assertFalse(report["runtime_verified"])
            self.assertFalse(report["database_storage_verified"])


    def test_preflight_nonempty_is_not_ready(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            (layout.runtime("windows-x64", "Jellyfin") / "jellyfin.exe").write_bytes(b"fixture")
            result = preflight(layout, "windows-x64", min_free_bytes=0)
            self.assertEqual(result["components"]["Jellyfin"], "unverified")
            self.assertIn("Unverified runtime files present", result["warnings"])
            self.assertFalse(result["runtime_verified"])

    def test_preflight_staged_is_not_verified(self):
        import json
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            folder = layout.runtime("windows-x64", "FFmpeg")
            (folder / "ffmpeg.exe").write_bytes(b"fixture")
            (folder / ".streaming-platform-component.json").write_text(json.dumps({
                "component": "FFmpeg", "target": "windows-x64",
                "status": "staged-not-tested", "sha256": "a" * 64
            }), encoding="utf-8")
            result = preflight(layout, "windows-x64", min_free_bytes=0)
            self.assertEqual(result["components"]["FFmpeg"], "staged-not-tested")
            self.assertFalse(result["runtime_verified"])


if __name__ == "__main__":
    unittest.main()
