"""Native smoke test for pinned Jellyfin/FFmpeg on a disposable directory."""
import argparse
import secrets
import socket
import subprocess
import time
from pathlib import Path

from .gift_builder import install_artifact, load_artifacts
from .portable import DriveError, prepare_drive, preflight, target_for
from .runtime import ManagedServer, check_local_server, create_plan
from .setup_jellyfin import LocalJellyfin, configure_new_profile, verify_libraries
from .smoke_playback import test_direct_stream
from .launcher import ensure_local_network, graceful_shutdown


def wait_for_full_startup(server, plan, timeout=120):
    """The setup HTTP server can answer before core initialization completes."""
    deadline = time.monotonic() + timeout
    expected = str(plan.ffmpeg).casefold()
    while time.monotonic() < deadline:
        if server.process.poll() is not None:
            raise DriveError("Jellyfin exited during full startup")
        logs = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                         for p in (plan.profile / "logs").glob("*.log"))
        encoder_confirmed = any(
            'ffmpeg: "' in line.casefold() and expected in line.casefold()
            for line in logs.splitlines())
        if encoder_confirmed and "Core startup complete" in logs and check_local_server():
            if server.process.poll() is None:
                return
        time.sleep(0.5)
    raise DriveError("Full startup or use of portable FFmpeg not confirmed in logs")


def smoke(root, expected_target):
    root = Path(root).absolute()
    if root.is_symlink() or not root.is_dir() or any(root.iterdir()):
        raise DriveError("Smoke test requires an existing empty disposable folder")
    target = target_for()
    if target != expected_target:
        raise DriveError("Unexpected runner architecture: " + target)
    # This is an isolated CI runner, not a recipient machine.
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", 8096))
        except OSError as exc:
            raise DriveError("Smoke test requires free local port 8096") from exc
    layout = prepare_drive(root)
    manifest = load_artifacts(Path(__file__).with_name("artifacts.json"))
    for component in ("Jellyfin", "FFmpeg"):
        print("Staging", component, target, flush=True)
        print(install_artifact(layout, manifest[(component, target)]), flush=True)
    report = preflight(layout, target, min_free_bytes=0)
    if any(v != "staged-not-tested" for v in report["components"].values()):
        raise DriveError("Components were not staged successfully")
    suffix = ".exe" if target.startswith("windows") else ""
    for tool in ("ffmpeg", "ffprobe"):
        matches = [p for p in layout.runtime(target, "FFmpeg").rglob(tool + suffix)
                   if p.is_file()]
        if len(matches) != 1:
            raise DriveError("Expected exactly one " + tool + " executable")
        subprocess.run([str(matches[0]), "-version"], cwd=matches[0].parent,
                       check=True, timeout=30)
    plan = create_plan(layout, target, "ci-smoke")
    ensure_local_network(plan.profile)
    print("Launching Jellyfin from", plan.executable, flush=True)
    server = ManagedServer(plan)
    try:
        server.start()
        wait_for_full_startup(server, plan, timeout=180)
        print("Jellyfin core startup and portable FFmpeg confirmed", flush=True)
        username = "smoke-admin"
        password = secrets.token_urlsafe(32)
        client = LocalJellyfin()
        configure_new_profile(client, layout, username, password)
        ensure_local_network(plan.profile)
        print("Initial setup, administrator login and both libraries confirmed", flush=True)
        graceful_shutdown(server, client)
        print("Authenticated shutdown confirmed", flush=True)
    finally:
        server.stop()
        for log in sorted((plan.profile / "logs").glob("*.log")):
            print("Jellyfin log:", log.name, flush=True)
            print(log.read_text(encoding="utf-8", errors="replace")[-12000:], flush=True)
    if check_local_server():
        raise DriveError("Jellyfin endpoint remains active after shutdown")
    # Restart with the same profile to check that setup survives a shutdown.
    try:
        server.start()
        server.wait_ready(timeout=180)
        client = LocalJellyfin()
        deadline = time.monotonic() + 120
        while True:
            if server.process.poll() is not None:
                raise DriveError("Jellyfin exited during restart")
            try:
                client.authenticate(username, password)
                verify_libraries(client, layout)
                break
            except DriveError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(1)
        print("Restart preserved administrator account and both libraries", flush=True)
        test_direct_stream(client, layout, plan)
        ensure_local_network(plan.profile)
        graceful_shutdown(server, client)
    finally:
        server.stop()
    if check_local_server():
        raise DriveError("Jellyfin endpoint remains active after restart shutdown")
    print("Native staging, startup, first-run setup, restart and direct stream passed. "
          "Browser playback, transcoding and physical external-drive durability remain untested.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--target", required=True,
                        choices=("windows-x64", "macos-x64", "macos-arm64"))
    args = parser.parse_args()
    smoke(args.root, args.target)


if __name__ == "__main__":
    main()
