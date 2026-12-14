"""Prepare a dedicated test folder from the graphical Gift Builder."""
from pathlib import Path
import shutil

from .gift_builder import install_artifact, load_artifacts
from .portable import DriveError, MARKER, TARGETS, prepare_drive, preflight, target_for


def prepare_test_folder(root, target=None, progress=lambda message: None):
    target = target or target_for()
    if target != "all" and target not in TARGETS:
        raise DriveError("Unsupported preparation target")
    targets = TARGETS if target == "all" else (target,)
    root = Path(root).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise DriveError("Choose an existing, dedicated test folder")
    root = root.resolve()
    manifest = load_artifacts(Path(__file__).with_name("artifacts.json"))
    entries = [manifest[(component, system)] for system in targets
               for component in ("Jellyfin", "FFmpeg")]
    # Conservative reserve, including all retained native installations.
    reserve = 8 if target == "all" else 4
    if shutil.disk_usage(root).free < reserve * 1024**3:
        raise DriveError("At least %d GiB of free space is required for preparation" % reserve)
    if (root / MARKER).is_symlink():
        raise DriveError("Unsafe drive marker")
    if (root / MARKER).exists():
        # Only resume a prepared folder with the expected layout; never replace media.
        from .portable import DriveLayout, read_manifest
        layout = DriveLayout(root)
        if read_manifest(layout)["layout_version"] != 1:
            raise DriveError("Unsupported drive layout")
        for folder in layout.all_directories():
            if folder.is_symlink() or not folder.resolve().is_relative_to(root):
                raise DriveError("Prepared folder contains an unsafe path")
    else:
        if any(root.iterdir()):
            raise DriveError("Choose an empty test folder, not the root of your disk")
    layout = prepare_drive(root)
    for number, (system, entry) in enumerate(zip(
        (system for system in targets for _ in ("Jellyfin", "FFmpeg")), entries
    ), start=1):
        progress("Preparazione %d/%d: %s (%s)..." %
                 (number, len(entries), entry["component"], system))
        install_artifact(layout, entry)
    for system in targets:
        report = preflight(layout, system)
        if report["warnings"]:
            raise DriveError(system + ": " + "; ".join(report["warnings"]))
    return layout
