#!/usr/bin/env python3
"""Launcher for portable media streaming: PC, HDMI fullscreen, or local network TV."""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

from server import PORT, create_server, local_ip

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    RICH_CONSOLE = Console()
except ImportError:
    RICH_CONSOLE = None

from paths import data_root
ROOT = data_root()
LOCAL_URL = f"http://127.0.0.1:{PORT}"


def choose_mode():
    if RICH_CONSOLE:
        menu = Table(show_header=False, box=None, padding=(0, 2))
        menu.add_column("Option", style="bold cyan", no_wrap=True)
        menu.add_column("Description", style="white")
        menu.add_row("1", "PC - standard browser")
        menu.add_row("2", "TV via HDMI - fullscreen [recommended]")
        menu.add_row("3", "Smart TV via Wi-Fi/LAN - server address")
        menu.add_row("0", "Exit")
        RICH_CONSOLE.print(Panel(menu, title="[bold green]STREAMING PLATFORM[/]", subtitle="Choose where to watch"))
    else:
        print("\n" + "=" * 63)
        print("   STREAMING PLATFORM - CHOOSE YOUR VIEWING MODE")
        print("=" * 63)
        print("  1) PC - standard browser")
        print("  2) TV via HDMI - fullscreen browser (recommended)")
        print("  3) Smart TV via Wi-Fi/LAN - show server address")
        print("  0) Exit")
        print("=" * 63)
    while True:
        try:
            value = input("Select [1/2/3/0]: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            return "0"
        if value in {"0", "1", "2", "3"}:
            return value
        print("Invalid selection: enter 1, 2, 3, or 0.")


def first_existing(candidates):
    for candidate in candidates:
        if not candidate:
            continue
        candidate = os.path.expandvars(str(candidate))
        found = shutil.which(candidate)
        if found:
            return found
        if Path(candidate).is_file():
            return candidate
    return None


def find_kiosk_browser():
    """Return (executable, flavor) for a Chromium or Firefox browser."""
    if sys.platform == "win32":
        program_files = [
            os.environ.get("PROGRAMFILES", ""),
            os.environ.get("PROGRAMFILES(X86)", ""),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        chrome = ["chrome.exe"] + [
            str(Path(prefix) / suffix)
            for prefix in program_files if prefix
            for suffix in ("Google/Chrome/Application/chrome.exe",)
        ]
        edge = ["msedge.exe"] + [
            str(Path(prefix) / "Microsoft/Edge/Application/msedge.exe")
            for prefix in program_files if prefix
        ]
        firefox = ["firefox.exe"] + [
            str(Path(prefix) / "Mozilla Firefox/firefox.exe")
            for prefix in program_files if prefix
        ]
    elif sys.platform == "darwin":
        chrome = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            "google-chrome", "chromium",
        ]
        edge = [
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            str(Path.home() / "Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ]
        firefox = [
            "/Applications/Firefox.app/Contents/MacOS/firefox",
            str(Path.home() / "Applications/Firefox.app/Contents/MacOS/firefox"),
            "firefox",
        ]
    else:
        chrome = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave-browser"]
        edge = ["microsoft-edge", "microsoft-edge-stable"]
        firefox = ["firefox"]

    for flavor, paths in (("chrome", chrome), ("edge", edge), ("firefox", firefox)):
        executable = first_existing(paths)
        if executable:
            return executable, flavor
    return None, None


def launch_fullscreen(url):
    """Launch fullscreen browser; return (process, disposable_profile_path)."""
    binary, flavor = find_kiosk_browser()
    if not binary:
        print("\nChrome, Edge, or Firefox was not found.")
        print("Opening your default browser. Enable fullscreen manually:")
        print("  Windows/Linux: F11    macOS: Control + Command + F")
        webbrowser.open(url)
        return None, None

    profile_path = None
    if flavor == "firefox":
        command = [binary, "--kiosk", url]
    else:
        # A separate, temporary profile prevents an already-running Chrome/Edge
        # process from ignoring the fullscreen startup flags.
        profile_path = tempfile.mkdtemp(prefix="streaming-platform-browser-")
        command = [
            binary,
            f"--user-data-dir={profile_path}",
            "--no-first-run",
            "--no-default-browser-check",
            "--new-window",
        ]
        if flavor == "edge":
            command.extend(["--kiosk", url, "--edge-kiosk-type=fullscreen"])
        else:
            command.extend(["--kiosk", url])

    try:
        process = subprocess.Popen(command, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("\nBrowser started in fullscreen TV mode.")
        if sys.platform == "darwin":
            print("To exit: Command + Q (or close the browser window).")
        else:
            print("To exit: Alt + F4 (or close the browser window).")
        return process, profile_path
    except OSError as exc:
        print(f"Could not open the fullscreen browser: {exc}")
        print("Opening your default browser; press F11 for fullscreen (on macOS: Control + Command + F).")
        webbrowser.open(url)
        if profile_path:
            shutil.rmtree(profile_path, ignore_errors=True)
        return None, None


def main(mode=None):
    if sys.version_info < (3, 9):
        print("Python 3.9 or later is required.")
        return 1
    mode = mode or choose_mode()
    if mode == "0":
        return 0

    is_lan = mode == "3"
    try:
        server = create_server(host="0.0.0.0" if is_lan else "127.0.0.1")
    except OSError as exc:
        print(f"\nCould not use port {PORT}: {exc}")
        print("Check whether another copy of the server is already running.")
        input("Press ENTER to exit...")
        return 1

    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    browser_process = None
    browser_profile = None
    try:
        print("\n" + "=" * 63)
        print("SERVER RUNNING")
        print("On your PC:", LOCAL_URL)
        if is_lan:
            print(f"On your Smart TV: http://{local_ip()}:{PORT}")
            print("Your TV and PC must be on the same local network.")
            print("Do not forward this port on your router to the Internet.")
            print("Open the TV browser and enter the address above.")
        elif mode == "2":
            print("Connect the HDMI cable and select the correct TV input.")
            if sys.platform == "win32":
                print("Tip: press Win + P and select 'Duplicate'.")
            elif sys.platform == "darwin":
                print("Tip: System Settings > Displays > Mirror Displays.")
            else:
                print("Tip: enable 'Mirror displays' in your display settings.")
            print("If you use extended displays, set the TV as the primary display.")
        print("=" * 63)

        if mode == "1":
            webbrowser.open(LOCAL_URL)
        elif mode == "2":
            browser_process, browser_profile = launch_fullscreen(LOCAL_URL)
        print("\nKeep this window open while watching videos.")
        input("To stop the server, return here and press ENTER... ")
    except (KeyboardInterrupt, EOFError):
        print("\nShutdown requested.")
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)
        # This kiosk uses a private, disposable browser profile. Close it when
        # the server exits, then remove the profile when the process has ended.
        if browser_process is not None:
            if browser_process.poll() is None:
                browser_process.terminate()
                try:
                    browser_process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    browser_process.kill()
                    browser_process.wait(timeout=3)
            if browser_profile:
                shutil.rmtree(browser_profile, ignore_errors=True)
        print("Server stopped. You may safely eject the external drive.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
