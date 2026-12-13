import hashlib
import io
import json
import ssl
import sys
import tarfile
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from v2.gift_builder import download_tls_context, download_verified, RECEIPT, extract_verified, install_artifact, load_artifacts, safe_member_name, trusted_url
from v2.portable import DriveError, prepare_drive


class GiftBuilderTests(unittest.TestCase):
    def entry(self, digest="a" * 64, size=20):
        return {"component": "FFmpeg", "target": "windows-x64", "version": "test1",
                "filename": "sample.zip", "url": "https://github.com/jellyfin/jellyfin-ffmpeg/releases/download/test/sample.zip",
                "sha256": digest, "size": size, "format": "zip"}

    @patch.object(sys, "platform", "win32")
    def test_frozen_tls_uses_explicit_ca_bundle(self):
        fake_certifi = Mock()
        fake_certifi.where.return_value = "/bundle/cacert.pem"
        context = Mock(verify_mode=ssl.CERT_REQUIRED, check_hostname=True)
        with patch.object(sys, "frozen", True, create=True), patch.dict(
            sys.modules, {"certifi": fake_certifi}
        ), patch("v2.gift_builder.ssl.create_default_context", return_value=context) as factory:
            self.assertIs(download_tls_context(), context)
            factory.assert_called_once_with(cafile="/bundle/cacert.pem")

    @patch.object(sys, "platform", "win32")
    def test_frozen_tls_missing_ca_fails_closed(self):
        fake_certifi = Mock()
        fake_certifi.where.return_value = "/missing/cacert.pem"
        with patch.object(sys, "frozen", True, create=True), patch.dict(
            sys.modules, {"certifi": fake_certifi}
        ), patch("v2.gift_builder.ssl.create_default_context", side_effect=FileNotFoundError):
            with self.assertRaises(DriveError):
                download_tls_context()

    @patch.object(sys, "platform", "darwin")
    def test_frozen_macos_uses_native_trust(self):
        native = Mock()
        context = Mock(verify_mode=ssl.CERT_REQUIRED, check_hostname=True)
        native.SSLContext.return_value = context
        with patch.object(sys, "frozen", True, create=True), patch.dict(
            sys.modules, {"truststore": native}
        ), patch("v2.gift_builder.ssl.create_default_context") as default:
            self.assertIs(download_tls_context(), context)
            native.SSLContext.assert_called_once_with(ssl.PROTOCOL_TLS_CLIENT)
            default.assert_not_called()

    @patch.object(sys, "platform", "darwin")
    def test_missing_native_trust_fails_closed(self):
        with patch.object(sys, "frozen", True, create=True), patch.dict(
            sys.modules, {"truststore": None}
        ), patch("v2.gift_builder.ssl.create_default_context") as default:
            with self.assertRaises(DriveError):
                download_tls_context()
            default.assert_not_called()

    def test_tls_failure_identifies_component_origin_and_backend(self):
        reason = ssl.SSLCertVerificationError("certificate verification failed")
        reason.verify_message = "unable to get local issuer certificate"
        with tempfile.TemporaryDirectory() as td, patch(
            "v2.gift_builder.download_tls_context", return_value=Mock()
        ), patch("v2.gift_builder.tls_backend_name", return_value="macOS native trust"), patch(
            "v2.gift_builder.urllib.request.urlopen", side_effect=urllib.error.URLError(reason)
        ):
            destination = Path(td) / "sample.zip"
            with self.assertRaisesRegex(DriveError, r"FFmpeg.*github\.com.*macOS native trust.*unable to get local issuer certificate"):
                download_verified(self.entry(), destination)
            self.assertFalse(destination.exists())

    def test_tls_rejects_disabled_verification(self):
        context = Mock(verify_mode=ssl.CERT_NONE, check_hostname=False)
        with patch.object(sys, "frozen", False, create=True), patch(
            "v2.gift_builder.ssl.create_default_context", return_value=context
        ):
            with self.assertRaises(DriveError):
                download_tls_context()

    def test_download_uses_verified_context(self):
        data = b"fixture"
        entry = self.entry(hashlib.sha256(data).hexdigest(), len(data))
        response = Mock()
        response.geturl.return_value = entry["url"]
        response.status = 200
        response.read.side_effect = [data, b""]
        context = Mock()
        with tempfile.TemporaryDirectory() as td, patch(
            "v2.gift_builder.download_tls_context", return_value=context
        ), patch("v2.gift_builder.urllib.request.urlopen") as opener:
            opener.return_value.__enter__.return_value = response
            destination = Path(td) / "sample.zip"
            download_verified(entry, destination)
            self.assertEqual(destination.read_bytes(), data)
            self.assertIs(opener.call_args.kwargs["context"], context)

    def test_manifest_validation(self):
        with tempfile.TemporaryDirectory() as td:
            manifest = Path(td) / "manifest.json"
            entry = self.entry()
            manifest.write_text(json.dumps({"schema": 1, "artifacts": [entry]}))
            self.assertEqual(len(load_artifacts(manifest)), 1)
            manifest.write_text(json.dumps({"schema": 1, "artifacts": [entry, entry]}))
            with self.assertRaises(DriveError):
                load_artifacts(manifest)
            entry["sha256"] = ""
            manifest.write_text(json.dumps({"schema": 1, "artifacts": [entry]}))
            with self.assertRaises(DriveError):
                load_artifacts(manifest)

    def test_canonical_manifest_has_all_reviewed_components(self):
        from v2.audit_server import validate_candidates
        from v2.portable import TARGETS
        root = Path(__file__).resolve().parents[1] / "v2"
        entries = load_artifacts(root / "artifacts.json")
        candidates = validate_candidates(json.loads(
            (root / "server-candidates.json").read_text(encoding="utf-8")))
        self.assertEqual(set(entries), {
            (component, target) for component in ("Jellyfin", "FFmpeg")
            for target in TARGETS})
        for target, candidate in candidates.items():
            entry = entries[("Jellyfin", target)]
            self.assertEqual({k: v for k, v in entry.items() if k != "sha256"}, candidate)

    def test_trusted_origin(self):
        self.assertTrue(trusted_url("https://github.com/test.zip"))
        self.assertFalse(trusted_url("http://github.com/test.zip"))
        self.assertFalse(trusted_url("https://github.com.evil.example/test.zip"))

    def test_reject_traversal(self):
        for bad in ("../escape", "/absolute", "C:/windows", r"..\windows", "foo/../outside"):
            with self.subTest(path=bad), self.assertRaises(DriveError):
                safe_member_name(bad)

    def test_archive_root_marker_and_leading_dot(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for fmt in ("zip", "tar.xz"):
                with self.subTest(format=fmt):
                    archive_path = root / ("sample." + fmt)
                    dest = root / ("out-" + fmt)
                    dest.mkdir()
                    if fmt == "zip":
                        with zipfile.ZipFile(archive_path, "w") as archive:
                            archive.writestr("./", b"")
                            archive.writestr("./bin/jellyfin.exe", b"fixture")
                    else:
                        with tarfile.open(archive_path, "w:xz") as archive:
                            marker = tarfile.TarInfo(".")
                            marker.type = tarfile.DIRTYPE
                            archive.addfile(marker)
                            entry = tarfile.TarInfo("./bin/jellyfin.exe")
                            entry.size = 7
                            entry.mode = 0o755
                            archive.addfile(entry, io.BytesIO(b"fixture"))
                    extract_verified(archive_path, fmt, dest)
                    self.assertEqual((dest / "bin/jellyfin.exe").read_bytes(), b"fixture")

    def test_dot_prefix_does_not_hide_unsafe_paths(self):
        self.assertEqual(safe_member_name("././bin/jellyfin").as_posix(), "bin/jellyfin")
        for bad in ("./../escape", ".//absolute", "./C:/escape", "./foo/../outside", "./"):
            with self.subTest(path=bad), self.assertRaises(DriveError):
                safe_member_name(bad)

    def test_safe_zip_and_unsafe_tar(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dst = root / "out"
            dst.mkdir()
            zip_path = root / "sample.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("bin/ffmpeg.exe", b"fixture")
            extract_verified(zip_path, "zip", dst)
            self.assertEqual((dst / "bin/ffmpeg.exe").read_bytes(), b"fixture")
            tar_path = root / "bad.tar.xz"
            with tarfile.open(tar_path, "w:xz") as archive:
                link = tarfile.TarInfo("link")
                link.type = tarfile.SYMTYPE
                link.linkname = "/etc/passwd"
                archive.addfile(link)
            with self.assertRaises(DriveError):
                extract_verified(tar_path, "tar.xz", root / "out")

    def test_staging_receipt_and_refusal_to_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w") as archive:
                archive.writestr("ffmpeg.exe", b"fake-binary")
            data = output.getvalue()
            entry = self.entry(hashlib.sha256(data).hexdigest(), len(data))
            with patch("v2.gift_builder.download_verified", side_effect=lambda e, path: Path(path).write_bytes(data)):
                self.assertEqual(install_artifact(layout, entry), "staged-not-tested")
            dest = layout.runtime("windows-x64", "FFmpeg")
            self.assertEqual(json.loads((dest / RECEIPT).read_text())["status"], "staged-not-tested")
            self.assertEqual(install_artifact(layout, entry), "already-staged")
            with self.assertRaises(DriveError):
                install_artifact(layout, {**entry, "sha256": "b" * 64})


if __name__ == "__main__":
    unittest.main()
