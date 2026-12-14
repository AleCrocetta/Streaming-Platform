"""Build the experimental v2 app on its native OS, never publish a release."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from v2.portable import TARGETS, target_for

ROOT = Path(__file__).resolve().parents[1]
NAME = "StreamingPlatformV2"


def run_frozen_check(binary, arguments, diagnostics, label, timeout, *, env=None):
    diagnostic = diagnostics / (label + ".log")
    process_log = diagnostics / (label + "-process.log")
    print("Running frozen check:", label, flush=True)
    try:
        with process_log.open("wb") as stream:
            subprocess.run([str(binary), *arguments, "--diagnostic-log", str(diagnostic)],
                           stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=timeout, env=env)
    finally:
        for path in (diagnostic, process_log):
            if path.exists():
                print("Diagnostic:", path.name, flush=True)
                print(path.read_text(encoding="utf-8", errors="replace")[-20000:], flush=True)
            else:
                print("Diagnostic not created:", path.name, flush=True)


def build(target):
    if target != target_for():
        raise SystemExit("Build must run on its native target")
    work = ROOT / "build-v2"
    dist = work / "dist"
    windows = target.startswith("windows")
    command = [sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
               "--windowed", "--name", NAME, "--paths", str(ROOT),
               "--add-data", str(ROOT / "v2" / "artifacts.json") + ":v2",
               "--add-data", str(ROOT / "v2" / "web_assets") + ":v2/web_assets",
               "--collect-data", "certifi", "--copy-metadata", "certifi",
               "--distpath", str(dist), "--workpath", str(work / "work"),
               "--specpath", str(work), "--onefile" if windows else "--onedir"]
    if not windows:
        command += ["--osx-bundle-identifier", "org.streamingplatform.v2.experimental",
                    "--collect-submodules", "truststore", "--copy-metadata", "truststore"]
    work.mkdir(exist_ok=True)
    diagnostics = work / "diagnostics"
    diagnostics.mkdir(exist_ok=True)
    print("Compiling frozen executable for", target, flush=True)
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
    # Reproduce a machine without Python's usual CA files.
    with tempfile.TemporaryDirectory(prefix="sp no system ca ", dir=work) as ca_dir:
        env = dict(os.environ, SSL_CERT_FILE=str(Path(ca_dir) / "missing.pem"),
                   SSL_CERT_DIR=ca_dir)
        run_frozen_check(binary, ["--self-test", target], diagnostics, "self-test", 90, env=env)
    # Exercise the actual packaged app, not the Python checkout, against a disposable folder.
    with tempfile.TemporaryDirectory(prefix="sp packaged test ", dir=work) as temporary:
        arguments = ["--prepare-test", temporary]
        # Exercise all-target staging from a Mac once per packaging matrix;
        # Windows and Intel continue testing their native lifecycle.
        if target == "macos-arm64":
            arguments.append("--prepare-all-test")
        run_frozen_check(binary, arguments, diagnostics, "integration", 1200 if target == "macos-arm64" else 900)
    (package / "LEGGIMI.txt").write_text(
        "Streaming Platform v2 - TEST SPERIMENTALE (Portable-2)\n"
        "Non usare dati importanti. Crea una cartella di prova vuota sul disco e selezionala.\n"
        "Premi Prepara questo computer per i runtime locali, oppure Prepara Windows e Mac per tutti e tre i sistemi.\n"
        "La preparazione completa richiede almeno 8 GiB liberi; i runtime gia preparati vengono riutilizzati.\n"
        "Ogni computer richiede il proprio launcher; i profili restano separati.\n"
        "Serve Internet durante la preparazione; non serve installare Python.\n"
        "Poi inserisci nome, password di almeno 16 caratteri e conferma; premi Avvia.\n"
        "Con Jellyfin avviato, premi Aggiorna libreria nella homepage web (amministratore) o nel launcher dopo aver aggiunto video a Media/Movies o Media/TV-Shows.\n"
        "La scansione e asincrona: ricarica Jellyfin Web dopo la scansione.\n"
        "Su macOS estrarre su APFS; il bundle contiene link simbolici e non e notarizzato.\n"
        "Esporta progressi di visione salva un file JSON locale; il ripristino non e ancora disponibile.\n"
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
