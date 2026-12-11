"""Audit official Jellyfin portable server archives before pinning them.

The audit checks HTTPS-origin, byte count, package structure and SHA-256.
A computed digest is a reproducibility pin, not an independent publisher
signature. Nothing downloaded here is executed, installed or trusted as ready.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from .gift_builder import (MAX_ARCHIVE_BYTES, MAX_MEMBERS, CHUNK,
                           load_artifacts, safe_member_name, trusted_url)
from .portable import DriveError, TARGETS

SOURCE_ROOT = "https://ams1.mirror.jellyfin.org/main/files/server/"
PLATFORMS = {
    "windows-x64": ("windows", "amd64", "zip"),
    "macos-x64": ("macos", "amd64", "tar.xz"),
    "macos-arm64": ("macos", "arm64", "tar.xz"),
}


def validate_candidates(data):
    if (not isinstance(data, dict) or data.get("schema") != 1
            or not isinstance(data.get("version"), str)
            or not isinstance(data.get("artifacts"), list)):
        raise DriveError("Invalid candidate schema")
    version = data["version"]
    if version != "12.4":
        raise DriveError("Unknown pinned Jellyfin release: " + version)
    found = {}
    for entry in data["artifacts"]:
        if not isinstance(entry, dict):
            raise DriveError("Invalid candidate entry")
        target = entry.get("target")
        if target not in PLATFORMS or target in found:
            raise DriveError("Unknown or duplicate candidate target")
        platform, arch, ext = PLATFORMS[target]
        filename = "jellyfin_" + version + "-" + arch + "." + ext
        url = (SOURCE_ROOT + platform + "/latest-stable/" +
               arch + "/" + filename)
        if (entry.get("component") != "Jellyfin"
                or entry.get("version") != version
                or entry.get("filename") != filename
                or entry.get("url") != url
                or entry.get("format") != ext
                or type(entry.get("size")) is not int
                or not (1 <= entry["size"] <= MAX_ARCHIVE_BYTES)):
            raise DriveError("Invalid or untrusted Jellyfin candidate: " + str(target))
        found[target] = entry
    if set(found) != set(TARGETS):
        raise DriveError("Missing supported Jellyfin server candidate")
    return found


def inspect_archive(archive, fmt, target):
    """Metadata-only scan: no extraction or binary execution."""
    expected = "jellyfin.exe" if target.startswith("windows") else "jellyfin"
    if fmt == "zip":
        with zipfile.ZipFile(archive) as source:
            names = [e.filename for e in source.infolist() if not e.is_dir()]
    elif fmt == "tar.xz":
        with tarfile.open(archive, "r:xz") as source:
            names = [e.name for e in source.getmembers() if e.isfile()]
    else:
        raise DriveError("Unsupported archive format")
    if len(names) == 0 or len(names) > MAX_MEMBERS:
        raise DriveError("Empty or oversized archive listing")
    # Accept only harmless leading "./" prefixes found in tar archives.
    # Traversal, absolute paths and backslashes remain forbidden.
    normalized = []
    for name in names:
        while name.startswith("./"):
            name = name[2:]
        try:
            safe_member_name(name)
        except DriveError as exc:
            raise DriveError("Unsafe archive member %r: %s" % (name, exc)) from exc
        normalized.append(name)
    if not any(PurePosixPath(name).name.lower() == expected for name in normalized):
        raise DriveError("Jellyfin executable missing from candidate archive")


def download_and_audit(entry, destination):
    if not trusted_url(entry["url"]):
        raise DriveError("Candidate URL not approved")
    digest = hashlib.sha256()
    read = 0
    request = urllib.request.Request(
        entry["url"], headers={"User-Agent": "StreamingPlatform-ArchiveAudit/2"})
    try:
        print("Downloading:", entry["url"], flush=True)
        with urllib.request.urlopen(request, timeout=60) as response:
            print("Response:", response.status, response.geturl(), flush=True)
            if not trusted_url(response.geturl(), redirect=True):
                raise DriveError("Untrusted download redirect")
            if response.status != 200:
                raise DriveError("Unexpected server response")
            with open(destination, "xb") as output:
                while True:
                    chunk = response.read(CHUNK)
                    if not chunk:
                        break
                    read += len(chunk)
                    if read > MAX_ARCHIVE_BYTES or read > entry["size"]:
                        raise DriveError("Candidate download exceeds expected size: read %d, expected %d" % (read, entry["size"]))
                    digest.update(chunk)
                    output.write(chunk)
        if read != entry["size"]:
            raise DriveError("Candidate download size mismatch: read %d, expected %d" % (read, entry["size"]))
        print("Downloaded %d bytes; inspecting %s archive" % (read, entry["format"]), flush=True)
        inspect_archive(destination, entry["format"], entry["target"])
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as exc:
        if isinstance(exc, DriveError):
            raise
        raise DriveError("Failed to audit %s: %s: %s" % (entry["target"], type(exc).__name__, exc)) from exc
    return {**entry, "sha256": digest.hexdigest()}


def build_manifest(candidates, previous, workdir, targets=None):
    """Audit every target before proposing a manifest; fail atomically."""
    values = validate_candidates(candidates)
    verified = [x for x in previous["artifacts"] if x.get("component") != "Jellyfin"]
    for target in (TARGETS if targets is None else targets):
        entry = values[target]
        destination = workdir / entry["filename"]
        print("Auditing official server:", target, entry["filename"], flush=True)
        try:
            pinned = download_and_audit(entry, destination)
        except DriveError as exc:
            raise DriveError("Target %s, archive %s: %s" % (target, entry["filename"], exc)) from exc
        print(target + " SHA-256 " + pinned["sha256"], flush=True)
        verified.append(pinned)
    return {"schema": 1, "artifacts": verified}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Audit official Jellyfin release archives")
    parser.add_argument("--candidates", type=Path,
                        default=Path(__file__).with_name("server-candidates.json"))
    parser.add_argument("--manifest", type=Path,
                        default=Path(__file__).with_name("artifacts.json"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--target", choices=("all",) + TARGETS, default="all")
    args = parser.parse_args(argv)
    try:
        candidates = json.loads(args.candidates.read_text(encoding="utf-8"))
        validate_candidates(candidates)
        if args.validate_only:
            print("Candidate schema and official URLs valid. No files downloaded.")
            return 0
        previous = json.loads(args.manifest.read_text(encoding="utf-8"))
        load_artifacts(args.manifest)
        with tempfile.TemporaryDirectory(prefix="jellyfin-audit-") as directory:
            selection = TARGETS if args.target == "all" else (args.target,)
            result = build_manifest(candidates, previous, Path(directory), selection)
        # Never overwrite the checked-in manifest. Publish as a review artifact.
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "x", encoding="utf-8") as file:
            json.dump(result, file, indent=2)
            file.write("\n")
        load_artifacts(args.output)
        print("Audit complete: generated a review candidate, NOT an approved install manifest.")
        return 0
    except (DriveError, OSError, ValueError) as exc:
        parser.exit(1, "Archive audit failed: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
