#!/usr/bin/env python3
"""Optional GitHub tag updater for Streaming Platform. Python >= 3.9, stdlib only.

Only files belonging to the app are updated. User media, online.json and cached
Python packages are always left untouched. Downloads occur only after consent.
"""

import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from paths import data_root, asset_path
ROOT = data_root()
REPO = "AleCrocetta/Streaming-Platform"
API = f"https://api.github.com/repos/{REPO}"
VERSION_FILE = asset_path("scripts/version.txt")
APP_FILES = frozenset({
    "Start-Windows.bat", "Start-macOS.command", "README.md", "README.txt",
    "scripts/Start-Linux.sh", "scripts/Update-Dependencies-Windows.bat",
    "scripts/Update-Dependencies-macOS.command", "scripts/bootstrap.py",
    "scripts/index.html", "scripts/launcher.py", "scripts/server.py",
    "scripts/welcome.py", "scripts/paths.py", "scripts/jellyfin_portable.py", "scripts/requirements.txt", "scripts/updater.py",
    "scripts/version.txt",
})
REQUIRED_FILES = {"scripts/welcome.py", "scripts/paths.py", "scripts/jellyfin_portable.py", "scripts/bootstrap.py", "scripts/index.html", "scripts/launcher.py", "scripts/server.py", "scripts/updater.py", "scripts/version.txt"}
MAX_ARCHIVE_BYTES = 30 * 1024 * 1024
MAX_TOTAL_BYTES = 60 * 1024 * 1024


def version_parts(value):
    """Numeric versions like 1, 2, v1.1 and v2.0.3. Never use lexicographic sorting."""
    value = value.strip()
    if not re.fullmatch(r"v?\d+(?:\.\d+)*", value):
        return None
    return tuple(int(component) for component in value.lstrip("v").split("."))


def is_newer(remote, local):
    r, l = version_parts(remote), version_parts(local)
    if r is None or l is None:
        return False
    length = max(len(r), len(l))
    return r + (0,) * (length - len(r)) > l + (0,) * (length - len(l))


def request_bytes(url, *, limit=MAX_ARCHIVE_BYTES):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Streaming-Platform-Updater/1",
        "Accept": "application/vnd.github+json" if url.startswith(API) else "application/octet-stream",
    })
    with urllib.request.urlopen(req, timeout=7) as res:
        length = res.headers.get("Content-Length")
        if length and int(length) > limit:
            raise ValueError("Download exceeds the allowed size")
        result = res.read(limit + 1)
    if len(result) > limit:
        raise ValueError("Download exceeds the allowed size")
    return result


def latest_tag():
    tags = []
    for page in range(1, 4):
        payload = request_bytes(f"{API}/tags?per_page=100&page={page}", limit=1_000_000)
        batch = json.loads(payload.decode("utf-8"))
        if not isinstance(batch, list):
            raise ValueError("Invalid GitHub response")
        tags.extend(item["name"] for item in batch if isinstance(item, dict)
                    and isinstance(item.get("name"), str) and version_parts(item["name"]) is not None)
        if len(batch) < 100:
            break
    return max(tags, key=lambda x: version_parts(x) + (0,) * (8 - len(version_parts(x))), default=None)


def latest_release_tag():
    """Detect published binary releases, not source-only tags, for packaged apps."""
    payload = json.loads(request_bytes(f"{API}/releases/latest", limit=1_000_000).decode("utf-8"))
    tag = payload.get("tag_name") if isinstance(payload, dict) else None
    return tag if isinstance(tag, str) and version_parts(tag) is not None else None


def source_files_from_zip(data, tag):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        file_records = [x for x in archive.infolist() if not x.is_dir()]
        if sum(x.file_size for x in file_records) > MAX_TOTAL_BYTES:
            raise ValueError("Archive exceeds the allowed size")
        names = {}
        for item in file_records:
            # GitHub's tag source download has one top-level repo directory.
            parts = item.filename.replace("\\", "/").split("/")
            if len(parts) < 2 or "/".join(parts[1:]) not in APP_FILES:
                continue
            if (item.external_attr >> 16) & 0o170000 == stat.S_IFLNK:
                raise ValueError("Unexpected symbolic link in the archive")
            if item.file_size > 15 * 1024 * 1024:
                raise ValueError("File exceeds the allowed size")
            path_name = "/".join(parts[1:])
            if path_name in names:
                raise ValueError("Duplicate file in the archive")
            names[path_name] = archive.read(item)
    if not REQUIRED_FILES.issubset(names):
        raise ValueError("The GitHub version is missing required application files")
    if version_parts(names["scripts/version.txt"].decode("utf-8").strip()) != version_parts(tag):
        raise ValueError("The Git tag does not match the declared version")
    return names


def install_files(files):
    """Stage writes, save replacements, and roll back on copy/replace failures."""
    runtime = ROOT / "_runtime"
    runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="app-update-", dir=str(runtime)) as td:
        stage = Path(td)
        backups = stage / "backup"
        backups.mkdir()
        for name, body in files.items():
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            (stage / name).write_bytes(body)
            if (ROOT / name).is_file():
                (backups / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, backups / name)
        # Save version.txt last so interrupted updates can be retried.
        names = [name for name in sorted(files) if name != "scripts/version.txt"] + ["scripts/version.txt"]
        changed = []
        try:
            for name in names:
                destination = ROOT / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / name, destination)
                changed.append(name)
                if name.endswith((".sh", ".command")) and os.name != "nt":
                    destination.chmod(destination.stat().st_mode | stat.S_IXUSR)
        except OSError:
            for name in reversed(changed):
                previous = backups / name
                if previous.exists():
                    os.replace(previous, ROOT / name)
                else:
                    (ROOT / name).unlink(missing_ok=True)
            raise


def check_and_install():
    local = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else "1"
    print(f"\nStreaming Platform - installed version: {local}")
    try:
        tag = latest_tag()
    except (OSError, ValueError, json.JSONDecodeError, urllib.error.URLError, TimeoutError) as exc:
        print(f"Update check unavailable ({exc.__class__.__name__}); starting normally.")
        return
    if not tag or not is_newer(tag, local):
        print("No new updates available.")
        return
    print(f"\n*** NEW UPDATE AVAILABLE: {local} -> {tag} ***")
    if not sys.stdin.isatty():
        print("Non-interactive session: skipping the update prompt.")
        return
    answer = input("Would you like to update now? [y/N]: ").strip().lower()
    if answer not in {"y", "yes"}:
        print("Update postponed.")
        return
    try:
        import urllib.parse
        safe_tag = urllib.parse.quote(tag, safe="")
        print("Downloading the tagged version from GitHub...")
        data = request_bytes(f"https://github.com/{REPO}/archive/refs/tags/{safe_tag}.zip")
        files = source_files_from_zip(data, tag)
        install_files(files)
        print(f"Successfully updated to version {tag}!")
        print("Movies, TV-Shows, online.json and _runtime were preserved.\n")
    except (OSError, ValueError, zipfile.BadZipFile, UnicodeError, urllib.error.URLError) as exc:
        print(f"Update failed: {exc}")
        print("The update will be offered again on the next launch. Starting the installed version.\n")


def main():
    if sys.version_info < (3, 9):
        print("Python 3.9 or later is required.")
        return 1
    check_and_install()
    # Important: start freshly from disk, including the newly updated bootstrap.
    return subprocess.call([sys.executable, str(ROOT / "scripts" / "welcome.py"), *sys.argv[1:]], cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
