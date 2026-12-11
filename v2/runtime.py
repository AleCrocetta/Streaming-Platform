"""Safe Jellyfin lifecycle planning for a portable external drive.

Experimental: does not configure accounts or media libraries.
"""
import json
import os
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from .portable import DriveError, TARGETS, read_manifest, allocate_profile

RECEIPT = ".streaming-platform-component.json"
STATUS_URL = "http://127.0.0.1:8096/System/Info/Public"


@dataclass(frozen=True)
class LaunchPlan:
    executable: Path
    args: tuple
    cwd: Path
    profile: Path
    ffmpeg: Path


def find_server(layout, target):
    if target not in TARGETS:
        raise DriveError("Unsupported target")
    base = layout.runtime(target, "Jellyfin")
    if not base.is_dir() or not base.resolve().is_relative_to(layout.root.resolve()):
        raise DriveError("Jellyfin bundle not available on the external drive")
    expected = "jellyfin.exe" if target.startswith("windows") else "jellyfin"
    matches = [p for p in base.rglob(expected) if p.is_file() and p.resolve().is_relative_to(base.resolve())]
    if len(matches) != 1:
        raise DriveError("Expected one Jellyfin server binary; found %d" % len(matches))
    try:
        receipt = json.loads((base / RECEIPT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise DriveError("Unverified Jellyfin runtime: missing component receipt")
    if (receipt.get("component"), receipt.get("target"), receipt.get("status")) != ("Jellyfin", target, "staged-not-tested"):
        raise DriveError("Jellyfin runtime receipt does not match target")
    return matches[0]


def find_ffmpeg(layout, target):
    base = layout.runtime(target, "FFmpeg")
    if not base.is_dir() or not base.resolve().is_relative_to(layout.root.resolve()):
        raise DriveError("Portable FFmpeg bundle not available")
    try:
        receipt = json.loads((base / RECEIPT).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DriveError("Unverified FFmpeg runtime: missing component receipt") from exc
    if not isinstance(receipt, dict) or (
        receipt.get("component"), receipt.get("target"), receipt.get("status")
    ) != ("FFmpeg", target, "staged-not-tested"):
        raise DriveError("FFmpeg runtime receipt does not match target")
    suffix = ".exe" if target.startswith("windows") else ""
    matches = [p for p in base.rglob("ffmpeg" + suffix)
               if p.is_file() and p.resolve().is_relative_to(base.resolve())]
    if len(matches) != 1:
        raise DriveError("Expected one portable FFmpeg executable; found %d" % len(matches))
    encoder = matches[0]
    probe = encoder.with_name("ffprobe" + suffix)
    if not probe.is_file() or not probe.resolve().is_relative_to(base.resolve()):
        raise DriveError("Portable FFprobe missing beside FFmpeg")
    return encoder.resolve()


def create_plan(layout, target, device_id):
    if read_manifest(layout).get("layout_version") != 1:
        raise DriveError("Unsupported drive layout")
    executable = find_server(layout, target)
    ffmpeg = find_ffmpeg(layout, target)
    profile = allocate_profile(layout, target, device_id)
    if not profile.resolve().is_relative_to(layout.root.resolve()):
        raise DriveError("Profile must reside on the external drive")
    args = (str(executable), "--datadir", str(profile / "data"),
            "--configdir", str(profile / "config"), "--cachedir", str(profile / "cache"),
            "--logdir", str(profile / "logs"), "--ffmpeg", str(ffmpeg))
    return LaunchPlan(executable, args, executable.parent, profile, ffmpeg)


def check_local_server(timeout=1.5):
    request = urllib.request.Request(STATUS_URL, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return False
            data = json.loads(response.read(65536))
        return isinstance(data, dict) and bool(data.get("Version") or data.get("Id"))
    except (OSError, ValueError):
        return False


class ManagedServer:
    def __init__(self, plan):
        self.plan = plan
        self.process = None

    def start(self):
        if self.process is not None:
            raise DriveError("Server already managed")
        if check_local_server():
            raise DriveError("Existing Jellyfin already responds at port 8096")
        self.process = subprocess.Popen(
            self.plan.args, cwd=str(self.plan.cwd), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
        return self.process.pid

    def wait_ready(self, timeout=30):
        if self.process is None:
            raise DriveError("Not started")
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.process.poll() is not None:
                raise DriveError("Jellyfin exited before becoming ready")
            if check_local_server():
                return True
            time.sleep(0.25)
        raise DriveError("Jellyfin startup timed out")

    def stop(self):
        if self.process is None:
            return
        proc, self.process = self.process, None
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
