#!/usr/bin/env python3
"""Build a self-contained gift app and a media-ready download archive.

Must be run ON the target OS: PyInstaller does not cross-compile.
"""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "StreamingPlatform"


def build(target):
    is_windows = target == "windows"
    if is_windows != (sys.platform == "win32"):
        raise SystemExit("Build target does not match the current operating system.")
    if not is_windows and sys.platform != "darwin":
        raise SystemExit("macOS apps must be built on a Mac.")
    label = {
        "windows": "StreamingPlatform-Windows",
        "macos-intel": "StreamingPlatform-macOS-Intel",
        "macos-apple-silicon": "StreamingPlatform-macOS-AppleSilicon",
    }[target]
    command = [
        sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
        "--windowed", "--name", NAME,
        "--onefile" if is_windows else "--onedir",
        "--paths", str(ROOT / "scripts"),
        "--add-data", str(ROOT / "scripts" / "index.html") + os.pathsep + "scripts",
        "--add-data", str(ROOT / "scripts" / "version.txt") + os.pathsep + "scripts",
        "--distpath", str(ROOT / "build" / "dist"),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
        str(ROOT / "scripts" / "welcome.py"),
    ]
    subprocess.run(command, cwd=ROOT, check=True)
    package = ROOT / "build" / "staging" / label
    if package.exists():
        shutil.rmtree(package)
    package.mkdir(parents=True)
    if is_windows:
        binary = ROOT / "build" / "dist" / (NAME + ".exe")
        if not binary.is_file():
            raise FileNotFoundError(binary)
        shutil.copy2(binary, package / binary.name)
    else:
        app = ROOT / "build" / "dist" / (NAME + ".app")
        if not app.is_dir():
            raise FileNotFoundError(app)
        shutil.copytree(app, package / app.name, symlinks=True)
    for folder in ("Movies", "TV-Shows"):
        dest = package / folder
        dest.mkdir()
        placeholder = ROOT / folder / "PLACE-YOUR-VIDEOS-HERE.txt"
        if placeholder.is_file():
            shutil.copy2(placeholder, dest / placeholder.name)
    shutil.copy2(ROOT / "online.json", package / "online.json")
    (package / "START-HERE.txt").write_text(
        "Welcome to Streaming Platform!\n\n"
        + ("Double-click StreamingPlatform.exe.\n" if is_windows else "Double-click StreamingPlatform.app.\n")
        + "The friendly setup and tutorial will guide you.\n"
        + "Put your own videos in Movies or TV-Shows, then launch the app.\n"
        + "You do NOT need to install Python or other packages.\n"
        + "If your computer warns about an unverified download, see README on GitHub.\n",
        encoding="utf-8",
    )
    output = ROOT / "packages"
    output.mkdir(exist_ok=True)
    archive = output / (label + ".zip")
    if archive.exists():
        archive.unlink()
    if is_windows:
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for file in sorted(package.rglob("*")):
                if file.is_file():
                    z.write(file, file.relative_to(package.parent))
    else:
        # ditto preserves .app executable permissions, metadata and symlinks.
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                        str(package), str(archive)], check=True)
    print("Created:", archive)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["windows", "macos-intel", "macos-apple-silicon"], required=True)
    build(parser.parse_args().target)
