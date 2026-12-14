"""Prepare a separate, versioned Jellyfin web client; never edit upstream files."""
import hashlib
import json
import re
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path
from .portable import DriveError

ASSETS = ("sp-library-refresh.js", "sp-library-refresh.css")
INJECTION = ('<link rel="stylesheet" href="./sp-library-refresh.css">'
             '<script defer src="./sp-library-refresh.js"></script>')


def patched_index(original):
    if any(name in original for name in ASSETS):
        raise DriveError("Unexpected existing Streaming Platform web customization")
    result, count = re.subn(r"</head\s*>", lambda match: INJECTION + match.group(0),
                            original, flags=re.IGNORECASE)
    if count != 1:
        raise DriveError("Unsupported Jellyfin web index structure")
    return result


def prepare_web_plan(layout, target, plan):
    source = plan.executable.parent / "jellyfin-web"
    index = source / "index.html"
    runtime = layout.runtime(target, "Jellyfin").resolve()
    if not source.is_dir() or source.is_symlink() or not source.resolve().is_relative_to(runtime):
        raise DriveError("Original Jellyfin web client not available")
    if index.is_symlink() or not index.is_file():
        raise DriveError("Original Jellyfin web index not available")
    receipt = json.loads((runtime / ".streaming-platform-component.json").read_text(encoding="utf-8"))
    digest = receipt["sha256"]
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise DriveError("Invalid web source receipt")
    payloads = {name: (Path(__file__).parent / "web_assets" / name).read_bytes() for name in ASSETS}
    original = index.read_bytes()
    modified = patched_index(original.decode("utf-8")).encode("utf-8")
    key = hashlib.sha256(digest.encode() + original + b"".join(payloads.values())).hexdigest()[:24]
    base = layout.root / "System" / "Web" / target
    if not base.resolve().is_relative_to(layout.root.resolve()) or any(
        p.is_symlink() for p in (base, base.parent, base.parent.parent)):
        raise DriveError("Unsafe customized web directory")
    base.mkdir(parents=True, exist_ok=True)
    dest = base / key
    expected = {"index.html": modified, **payloads}
    if not dest.exists():
        with tempfile.TemporaryDirectory(prefix=".sp-web-", dir=base) as temp:
            staged = Path(temp) / "web"
            # Official extracted archives reject symbolic links; refuse any added later.
            if any(p.is_symlink() for p in source.rglob("*")):
                raise DriveError("Unexpected link in original web client")
            shutil.copytree(source, staged)
            for name, data in expected.items():
                (staged / name).write_bytes(data)
            staged.rename(dest)
    if dest.is_symlink() or not dest.is_dir():
        raise DriveError("Unsafe customized web client")
    for name, data in expected.items():
        path = dest / name
        if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
            raise DriveError("Customized web client changed; refusing to overwrite it")
    return replace(plan, args=plan.args + ("--webdir", str(dest)))
