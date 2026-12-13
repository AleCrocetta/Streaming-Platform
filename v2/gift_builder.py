"""Verified, non-destructive staging of official portable media components.

Developer command for the v2 Gift Builder. Not the final end-user installer.
No unpinned downloads, no install-over-existing-data, no execution of downloads.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import shutil
import ssl
import sys
import stat
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from .portable import DriveError, TARGETS, prepare_drive, preflight

RECEIPT = ".streaming-platform-component.json"
MAX_ARCHIVE_BYTES = 1_000_000_000
MAX_EXPANDED_BYTES = 4_000_000_000
MAX_MEMBERS = 30_000
CHUNK = 1024 * 1024
TRUSTED_ORIGINS = {"github.com", "repo.jellyfin.org"}
TRUSTED_REDIRECTS = TRUSTED_ORIGINS | {
    "release-assets.githubusercontent.com", "objects.githubusercontent.com",
}


def trusted_url(value, *, redirect=False):
    parsed = urllib.parse.urlsplit(value)
    hosts = TRUSTED_REDIRECTS if redirect else TRUSTED_ORIGINS
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
        return False
    return parsed.hostname in hosts or (
        parsed.hostname is not None and
        parsed.hostname.endswith(".mirror.jellyfin.org")
    )


def load_artifacts(path):
    try:
        manifest = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError) as exc:
        raise DriveError("Unable to read component manifest") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != 1 or not isinstance(manifest.get("artifacts"), list):
        raise DriveError("Invalid artifact manifest schema")
    result = {}
    for entry in manifest["artifacts"]:
        if not isinstance(entry, dict):
            raise DriveError("Invalid artifact")
        component, target = entry.get("component"), entry.get("target")
        archive_format = entry.get("format")
        key = (component, target)
        if component not in ("Jellyfin", "FFmpeg") or target not in TARGETS or key in result:
            raise DriveError("Invalid or duplicate component/target")
        if archive_format not in ("zip", "tar.xz"):
            raise DriveError("Unsupported archive format")
        if not trusted_url(entry.get("url", "")):
            raise DriveError("Untrusted artifact URL")
        if not isinstance(entry.get("sha256"), str) or not re.fullmatch(r"[a-f0-9]{64}", entry["sha256"]):
            raise DriveError("Artifact missing a pinned SHA-256 digest")
        if type(entry.get("size")) is not int or not (1 <= entry["size"] <= MAX_ARCHIVE_BYTES):
            raise DriveError("Invalid artifact size")
        if not isinstance(entry.get("version"), str) or not re.fullmatch(r"[0-9A-Za-z.+_-]{1,60}", entry["version"]):
            raise DriveError("Invalid artifact version")
        filename = entry.get("filename")
        if not isinstance(filename, str) or filename != PurePosixPath(filename).name:
            raise DriveError("Unsafe artifact filename")
        if not filename.endswith(".zip" if archive_format == "zip" else ".tar.xz"):
            raise DriveError("Artifact filename and archive format differ")
        result[key] = entry
    return result


def tls_backend_name():
    if not getattr(sys, "frozen", False):
        return "Python default trust"
    if sys.platform == "darwin":
        return "macOS native trust"
    return "bundled public CA trust"


def download_tls_context():
    """Use native macOS certificate evaluation for the frozen Mac launcher.

    This honors macOS trust settings and intermediate-certificate retrieval.
    Windows retains its tested bundled public CA store. Source commands retain
    Python defaults. No global SSL injection or insecure retry is allowed.
    """
    backend = tls_backend_name()
    try:
        if backend == "macOS native trust":
            import truststore
            context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        elif backend == "bundled public CA trust":
            import certifi
            context = ssl.create_default_context(cafile=certifi.where())
        else:
            context = ssl.create_default_context()
    except (ImportError, OSError, ValueError) as exc:
        raise DriveError("Unable to initialize HTTPS trust (" + backend + "): " + str(exc)) from exc
    if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname:
        raise DriveError("HTTPS verification is not enabled")
    return context


def download_verified(entry, destination):
    """Stream, enforce known size, and verify digest before extracting anything."""
    if not trusted_url(entry["url"]):
        raise DriveError("Untrusted artifact URL")
    request = urllib.request.Request(
        entry["url"], headers={"User-Agent": "StreamingPlatform-GiftBuilder/2"}
    )
    digest = hashlib.sha256()
    read_bytes = 0
    try:
        with urllib.request.urlopen(request, timeout=30, context=download_tls_context()) as response:
            if not trusted_url(response.geturl(), redirect=True):
                raise DriveError("Download redirected to an untrusted host")
            if getattr(response, "status", 200) != 200:
                raise DriveError("Unexpected HTTP status")
            with open(destination, "xb") as output:
                while True:
                    chunk = response.read(CHUNK)
                    if not chunk:
                        break
                    read_bytes += len(chunk)
                    if read_bytes > MAX_ARCHIVE_BYTES or read_bytes > entry["size"]:
                        raise DriveError("Artifact exceeds declared download size")
                    digest.update(chunk)
                    output.write(chunk)
        if read_bytes != entry["size"]:
            raise DriveError("Artifact size mismatch")
        if not hmac.compare_digest(digest.hexdigest(), entry["sha256"]):
            raise DriveError("Artifact SHA-256 mismatch; refusing to install")
    except (urllib.error.URLError, ssl.SSLError) as exc:
        reason = getattr(exc, "reason", exc)
        source = urllib.parse.urlsplit(entry["url"]).hostname
        detail = ("Download failed [" + entry["component"] + " | origin " +
                  str(source) + " | " + tls_backend_name() + "]: ")
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise DriveError(detail + "TLS certificate validation failed: " +
                             str(reason.verify_message or reason)) from exc
        # Avoid displaying redirect URLs or proxy credentials in errors.
        if isinstance(reason, ssl.SSLError):
            raise DriveError(detail + "TLS connection failed: " + str(reason)) from exc
        if isinstance(exc, urllib.error.HTTPError):
            raise DriveError(detail + "HTTP status " + str(exc.code)) from exc
        raise DriveError(detail + type(reason).__name__) from exc
    except (OSError, ValueError) as exc:
        if isinstance(exc, DriveError):
            raise
        raise DriveError("Download failed: " + str(exc)) from exc


def safe_member_name(name):
    if not isinstance(name, str) or not name or "\x00" in name:
        raise DriveError("Invalid archive entry")
    while name.startswith("./"):
        name = name[2:]
    if "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise DriveError("Unsafe archive entry path")
    path = PurePosixPath(name)
    if any(part in (".", "..") for part in name.split("/")) or not path.parts:
        raise DriveError("Archive entry escapes its destination")
    return path


def extract_verified(archive, archive_format, destination):
    """Reject paths, links, special files and decompression bombs."""
    total = 0
    count = 0
    if archive_format == "zip":
        with zipfile.ZipFile(archive) as source:
            entries = source.infolist()
            if len(entries) > MAX_MEMBERS:
                raise DriveError("Too many archive entries")
            for entry in entries:
                # A root directory marker is not a payload member.
                if entry.is_dir() and entry.filename in (".", "./"):
                    continue
                rel = safe_member_name(entry.filename)
                mode = entry.external_attr >> 16
                if stat.S_IFMT(mode) == stat.S_IFLNK:
                    raise DriveError("Archive contains symbolic links")
                if entry.file_size < 0:
                    raise DriveError("Invalid expanded file size")
                total += entry.file_size
                if total > MAX_EXPANDED_BYTES:
                    raise DriveError("Archive expanded size exceeds limit")
                location = destination.joinpath(*rel.parts)
                if entry.is_dir():
                    location.mkdir(parents=True, exist_ok=True)
                    continue
                location.parent.mkdir(parents=True, exist_ok=True)
                with source.open(entry) as src, open(location, "xb") as dst:
                    shutil.copyfileobj(src, dst, CHUNK)
                if mode & 0o111:
                    location.chmod(location.stat().st_mode | 0o111)
                count += 1
    elif archive_format == "tar.xz":
        with tarfile.open(archive, "r:xz") as source:
            members = source.getmembers()
            if len(members) > MAX_MEMBERS:
                raise DriveError("Too many archive entries")
            for entry in members:
                if entry.isdir() and entry.name in (".", "./"):
                    continue
                rel = safe_member_name(entry.name)
                if not (entry.isfile() or entry.isdir()):
                    raise DriveError("Archive contains links or special files")
                total += entry.size
                if total > MAX_EXPANDED_BYTES:
                    raise DriveError("Archive expanded size exceeds limit")
                location = destination.joinpath(*rel.parts)
                if entry.isdir():
                    location.mkdir(parents=True, exist_ok=True)
                    continue
                location.parent.mkdir(parents=True, exist_ok=True)
                reader = source.extractfile(entry)
                if reader is None:
                    raise DriveError("Unreadable archive entry")
                with reader, open(location, "xb") as dst:
                    shutil.copyfileobj(reader, dst, CHUNK)
                if entry.mode & 0o111:
                    location.chmod(location.stat().st_mode | 0o111)
                count += 1
    else:
        raise DriveError("Unsupported archive")
    if not count:
        raise DriveError("Empty archive")


def payload_present(path, component, target):
    expected = ("ffmpeg.exe",) if component == "FFmpeg" and target.startswith("windows") else (
        ("ffmpeg",) if component == "FFmpeg" else
        (("jellyfin.exe",) if target.startswith("windows") else ("jellyfin",))
    )
    return any(item.is_file() and item.name.lower() in expected for item in path.rglob("*"))


def install_artifact(layout, entry):
    component, target = entry["component"], entry["target"]
    target_dir = layout.runtime(target, component)
    root = layout.root.resolve()
    # Check every ancestor to prevent symlink escapes into another disk.
    for candidate in (layout.root / "System", target_dir.parent, target_dir):
        if candidate.is_symlink() or not candidate.resolve().is_relative_to(root):
            raise DriveError("Runtime destination redirects outside the drive")
    if target_dir.exists() and any(target_dir.iterdir()):
        try:
            receipt = json.loads((target_dir / RECEIPT).read_text(encoding="utf-8"))
            if (receipt.get("sha256") == entry["sha256"] and
                    receipt.get("component") == component and
                    receipt.get("target") == target):
                return "already-staged"
        except (OSError, ValueError, AttributeError):
            pass
        raise DriveError("Existing runtime is not empty: refusing to overwrite " + str(target_dir))
    stage_parent = layout.root / "System"
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=stage_parent) as temporary:
        temporary = Path(temporary)
        compressed = temporary / entry["filename"]
        payload = temporary / "payload"
        payload.mkdir()
        download_verified(entry, compressed)
        extract_verified(compressed, entry["format"], payload)
        if not payload_present(payload, component, target):
            raise DriveError("Archive does not contain the expected executable")
        receipt = {
            "component": component, "target": target,
            "version": entry["version"], "sha256": entry["sha256"],
            "source": entry["url"], "status": "staged-not-tested",
        }
        (payload / RECEIPT).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        if target_dir.exists():
            target_dir.rmdir()  # only an empty directory may be replaced
        payload.replace(target_dir)
    return "staged-not-tested"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Gift Builder: verified Jellyfin component staging")
    parser.add_argument("--root", type=Path, required=True, help="Existing empty test folder or prepared drive")
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("artifacts.json"))
    parser.add_argument("--target", choices=("all",) + TARGETS, default="all")
    parser.add_argument("--component", choices=("all", "Jellyfin", "FFmpeg"), default="all")
    parser.add_argument("--install", action="store_true", help="Download and stage (default: plan only)")
    parser.add_argument("--allow-nonempty", action="store_true", help="Explicit consent to initialize a nonempty directory")
    args = parser.parse_args(argv)
    try:
        available = load_artifacts(args.manifest)
        targets = TARGETS if args.target == "all" else (args.target,)
        components = ("Jellyfin", "FFmpeg") if args.component == "all" else (args.component,)
        wanted = [(component, target) for target in targets for component in components]
        missing = [key for key in wanted if key not in available]
        if missing:
            raise DriveError("No VERIFIED artifact pinned for: " + ", ".join("/".join(x) for x in missing))
        if args.install:
            layout = prepare_drive(args.root, allow_nonempty=args.allow_nonempty)
            for key in wanted:
                print("/".join(key), ":", install_artifact(layout, available[key]), flush=True)
            print("Staging complete. Runtime and database have NOT been tested.")
        else:
            for key in wanted:
                artifact = available[key]
                print("/".join(key), artifact["version"], artifact["size"], "bytes (SHA-256 pinned)")
            print("Dry run only. Add --install to download and stage.")
        return 0
    except DriveError as exc:
        parser.exit(1, "Gift Builder failed safely: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
