"""Writable media locations and read-only assets for source and bundled builds."""
import sys
from pathlib import Path


def is_bundled():
    return bool(getattr(sys, "frozen", False))


def data_root():
    """Folder beside the executable or .app, never the temporary extraction folder."""
    if is_bundled():
        exe = Path(sys.executable).absolute()
        if sys.platform == "darwin":
            for parent in exe.parents:
                if parent.suffix == ".app":
                    return parent.parent
        return exe.parent
    return Path(__file__).resolve().parents[1]


def asset_path(relative):
    """Location of files embedded by PyInstaller or checked out from Git."""
    if is_bundled():
        return Path(sys._MEIPASS) / relative
    return Path(__file__).resolve().parents[1] / relative
