#!/usr/bin/env python3
"""One-time dependency setup for Streaming Platform (portable, per OS/Python)."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from paths import data_root, asset_path
ROOT = data_root()
REQUIREMENTS = asset_path("scripts/requirements.txt")
SETUP_VERSION = "1"


def runtime_home():
    """Different compiled wheels are stored separately per OS/CPU/Python ABI."""
    identity = "-".join([
        platform.system().lower(),
        platform.machine().lower(),
        sys.implementation.cache_tag or "python",
    ])
    return ROOT / "_runtime" / identity


def requirements_digest():
    contents = REQUIREMENTS.read_bytes()
    return hashlib.sha256(SETUP_VERSION.encode() + b"\n" + contents).hexdigest()


def requested_packages():
    # Pip resolves their latest compatible releases and transitive dependencies.
    return [
        line.strip()
        for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def installed_versions(packages):
    return sorted(
        [
            {"name": dist.metadata.get("Name", "unknown"), "version": dist.version}
            for dist in importlib.metadata.distributions(path=[str(packages)])
        ],
        key=lambda item: item["name"].lower(),
    )


def setup(force=False):
    if sys.version_info < (3, 9):
        raise RuntimeError("Python 3.9 or later is required. Install Python from python.org.")

    home = runtime_home()
    marker = home / "setup-complete.json"
    packages_dir = home / "packages"
    digest = requirements_digest()

    if not force and marker.is_file() and packages_dir.is_dir():
        try:
            record = json.loads(marker.read_text(encoding="utf-8"))
            if record.get("requirements_sha256") == digest and record.get("success") is True:
                # No network access or installation: truly silent on later runs.
                sys.path.insert(0, str(packages_dir))
                return False
        except (ValueError, OSError):
            pass

    print("\n" + "=" * 62)
    print(" STREAMING PLATFORM - INITIAL SETUP")
    print("=" * 62)
    print("Setup is required only on the first launch on this system.")
    print("Packages will be stored on the external drive, not in the system Python installation.")
    print("An Internet connection is required to download packages.")

    deps = requested_packages()
    home.mkdir(parents=True, exist_ok=True)
    # Stage installs into a separate directory; incomplete downloads never
    # overwrite a working setup or produce a success marker.
    staging = Path(tempfile.mkdtemp(prefix="setup-", dir=str(home)))
    backup = home / "packages-old"
    try:
        if deps:
            command = [
                sys.executable, "-m", "pip", "install",
                "--disable-pip-version-check", "--no-input", "--prefer-binary",
                "--upgrade", "--target", str(staging), "-r", str(REQUIREMENTS),
            ]
            print("\nFinding and installing the latest COMPATIBLE releases:")
            for dep in deps:
                print(" -", dep)
            sys.stdout.flush()
            result = subprocess.run(command, cwd=str(ROOT), check=False)
            if result.returncode != 0:
                raise RuntimeError(
                    "Download or installation failed. Check your Internet connection and pip. "
                    "Setup has NOT been marked as complete."
                )
        else:
            print("\nNo external Python packages are currently required.")

        if backup.exists():
            shutil.rmtree(backup)
        if packages_dir.exists():
            packages_dir.rename(backup)
        try:
            staging.rename(packages_dir)
        except OSError:
            if backup.exists():
                backup.rename(packages_dir)
            raise
        if backup.exists():
            shutil.rmtree(backup)
        versions = installed_versions(packages_dir)
        record = {
            "success": True,
            "completed_utc": datetime.now(timezone.utc).isoformat(),
            "requirements_sha256": digest,
            "environment": home.name,
            "installed_packages": versions,
        }
        temporary_marker = home / "setup-complete.json.tmp"
        temporary_marker.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary_marker, marker)
        sys.path.insert(0, str(packages_dir))
        print("\nSetup complete! Marker file created:")
        print(" ", marker)
        if versions:
            print("Installed packages:")
            for info in versions:
                print(f" - {info['name']} {info['version']}")
        print("This setup screen will not appear on future launches.\n")
        return True
    finally:
        if staging.is_dir():
            shutil.rmtree(staging, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="Start Streaming Platform and install dependencies on first use")
    parser.add_argument("--update", action="store_true", help="Reinstall dependencies using the latest currently compatible versions")
    args = parser.parse_args()
    try:
        setup(force=args.update)
    except (OSError, RuntimeError) as exc:
        print("\nSETUP NOT COMPLETED:", exc)
        print("No success marker was created. Setup will be retried on the next launch.")
        print("If pip is missing, install Python with pip from the official website.")
        print("You can still use the offline player with the standard menu.\n")
    from launcher import main as launch
    return launch()


if __name__ == "__main__":
    raise SystemExit(main())
