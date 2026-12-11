"""Portable storage and per-device runtime paths, without installing Jellyfin.

No network, no process launches and no destructive filesystem operations.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

TARGETS = ("windows-x64", "macos-x64", "macos-arm64")
LAYOUT_VERSION = 1
MARKER = ".streaming-platform.json"


class DriveError(RuntimeError):
    pass


def target_for(system=None, machine=None):
    system = (system or sys.platform).lower()
    machine = (machine or platform.machine()).lower()
    if system.startswith("win") and machine in ("amd64", "x86_64"):
        return "windows-x64"
    if system == "darwin" and machine in ("amd64", "x86_64"):
        return "macos-x64"
    if system == "darwin" and machine in ("arm64", "aarch64"):
        return "macos-arm64"
    raise DriveError("Unsupported operating system / CPU: %s / %s" % (system, machine))


def profile_key(target, device_id):
    if target not in TARGETS or not isinstance(device_id, str) or not device_id.strip():
        raise DriveError("Invalid runtime target or device identifier")
    fingerprint = hashlib.sha256(("sp-v2|" + device_id).encode("utf-8")).hexdigest()[:20]
    return target + "-" + fingerprint


@dataclass(frozen=True)
class DriveLayout:
    root: Path

    @property
    def manifest(self):
        return self.root / MARKER

    def media(self, category):
        if category not in ("Movies", "TV-Shows", "Downloads", "Imports"):
            raise DriveError("Invalid media category")
        return self.root / "Media" / category

    def runtime(self, target, component):
        if target not in TARGETS or component not in ("Jellyfin", "FFmpeg"):
            raise DriveError("Invalid runtime")
        return self.root / "System" / component / target

    def profile(self, target, device_id):
        return self.root / "Data" / "Profiles" / profile_key(target, device_id)

    def all_directories(self):
        return (
            *(self.media(x) for x in ("Movies", "TV-Shows", "Downloads", "Imports")),
            *(self.runtime(t, c) for t in TARGETS for c in ("Jellyfin", "FFmpeg")),
            self.root / "System" / "Web",
            self.root / "System" / "Themes",
            self.root / "Data" / "Profiles",
            self.root / "Data" / "Preferences",
            self.root / "Data" / "Manifests",
            self.root / "Backups",
        )


def read_manifest(layout):
    try:
        data = json.loads(layout.manifest.read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or data.get("project") != "Streaming Platform"
                or type(data.get("layout_version")) is not int):
            raise ValueError("Invalid manifest data")
        return data
    except (OSError, UnicodeError, ValueError) as exc:
        raise DriveError("Missing or invalid drive manifest") from exc


def prepare_drive(root, *, allow_nonempty=False):
    """Prepare a user-selected drive directory. NEVER deletes existing content."""
    original = Path(root).expanduser()
    if original.is_symlink():
        raise DriveError("Drive root must not be a symlink")
    root = original.resolve()
    if not root.is_dir():
        raise DriveError("Drive root must exist")
    layout = DriveLayout(root)
    if layout.manifest.exists():
        if read_manifest(layout)["layout_version"] != LAYOUT_VERSION:
            raise DriveError("Unsupported layout version")
    elif not allow_nonempty and any(root.iterdir()):
        raise DriveError("Directory not empty; explicit consent required")
    for folder in layout.all_directories():
        folder.mkdir(parents=True, exist_ok=True)
    if not layout.manifest.exists():
        data = {"project": "Streaming Platform", "layout_version": LAYOUT_VERSION,
                "data_policy": "external-drive-only"}
        fd, name = tempfile.mkstemp(prefix=".sp-", suffix=".tmp", dir=str(root))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=2)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, layout.manifest)
        finally:
            if os.path.exists(name):
                os.unlink(name)
    return layout


def allocate_profile(layout, target, device_id):
    if read_manifest(layout)["layout_version"] != LAYOUT_VERSION:
        raise DriveError("Unsupported layout version")
    path = layout.profile(target, device_id)
    if not path.resolve().is_relative_to((layout.root / "Data" / "Profiles").resolve()):
        raise DriveError("Profile escapes drive root")
    for folder in ("config", "data", "cache", "logs"):
        (path / folder).mkdir(parents=True, exist_ok=True)
    return path


def preflight(layout, target, *, min_free_bytes=2 * 1024**3):
    """Read-only report. Does not claim Jellyfin is operational."""
    if target not in TARGETS:
        raise DriveError("Unsupported target")
    if read_manifest(layout)["layout_version"] != LAYOUT_VERSION:
        raise DriveError("Unsupported layout version")
    missing = [
        component for component in ("Jellyfin", "FFmpeg")
        if not layout.runtime(target, component).is_dir()
        or not any(layout.runtime(target, component).iterdir())
    ]
    free = shutil.disk_usage(layout.root).free
    warnings = []
    if free < min_free_bytes:
        warnings.append("Low disk space")
    if missing:
        warnings.append("Missing runtime: " + ", ".join(missing))
    return {"target": target, "free_bytes": free, "missing_components": missing,
            "warnings": warnings, "runtime_verified": False, "database_storage_verified": False}
