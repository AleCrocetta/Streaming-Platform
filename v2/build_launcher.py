"""Build the experimental v2 app on its native OS, never publish a release."""
import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from v2.portable import TARGETS, target_for

ROOT = Path(__file__).resolve().parents[1]
NAME = "StreamingPlatformV2"


def build(target):
    if target != target_for():
        raise SystemExit("Build must run on its native target")
    work = ROOT / "build-v2"
    dist = work / "dist"
    windows = target.startswith("windows")
    command = [sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
               "--windowed", "--name", NAME, "--paths", str(ROOT),
               "--distpath", str(dist), "--workpath", str(work / "work"),
               "--specpath", str(work), "--onefile" if windows else "--onedir"]
    if not windows:
        command += ["--osx-bundle-identifier", "org.streamingplatform.v2.experimental"]
    work.mkdir(exist_ok=True)
    subprocess.run(command + [str(ROOT / "v2" / "app.py")], cwd=ROOT, check=True)
    package = work / ("Streaming Platform v2 - " + target)
    if package.exists():
        shutil.rmtree(package)
    package.mkdir()
    if windows:
        binary = package / (NAME + ".exe")
        shutil.copy2(dist / binary.name, binary)
    else:
        bundle = package / (NAME + ".app")
        shutil.copytree(dist / bundle.name, bundle, symlinks=True)
        binary = bundle / "Contents" / "MacOS" / NAME
    subprocess.run([str(binary), "--self-test", target], check=True, timeout=90)
    (package / "LEGGIMI.txt").write_text(
        "Streaming Platform v2 - TEST SPERIMENTALE\n"
        "Non usare dati importanti. Il launcher richiede una cartella gia preparata "
        "con Gift Builder e runtime Jellyfin/FFmpeg per questa piattaforma.\n"
        "Non installa Python e non scarica i runtime da solo.\n"
        "Su macOS estrarre su APFS; il bundle contiene link simbolici e non e notarizzato.\n"
        "I profili sono separati per computer. Arrestare Jellyfin prima di espellere il disco.\n",
        encoding="utf-8")
    output = ROOT / "packages-v2"
    output.mkdir(exist_ok=True)
    archive = output / ("StreamingPlatformV2-" + target + ".zip")
    if archive.exists():
        archive.unlink()
    if windows:
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for file in sorted(package.rglob("*")):
                if file.is_file():
                    z.write(file, file.relative_to(package.parent))
    else:
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                        str(package), str(archive)], check=True)
    print("Created:", archive)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, required=True)
    build(parser.parse_args().target)
