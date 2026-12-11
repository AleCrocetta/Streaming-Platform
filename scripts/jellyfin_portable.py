#!/usr/bin/env python3
"""Optional official Jellyfin server companion (no credentials or media included)."""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

from paths import data_root

ROOT = data_root()
SERVER_INFO_URL = "http://127.0.0.1:8096/System/Info/Public"


def status():
    """Probe only this computer; never proxy arbitrary internet addresses."""
    result = {"online": False, "name": "", "portableInstalled": False}
    executable = ROOT / "Jellyfin" / "system" / "jellyfin.exe"
    result["portableInstalled"] = executable.is_file() if sys.platform == "win32" else False
    req = urllib.request.Request(SERVER_INFO_URL, headers={"Accept": "application/json", "User-Agent": "StreamingPlatform/1"})
    try:
        with urllib.request.urlopen(req, timeout=1.5) as response:
            if response.status != 200:
                return result
            data = json.loads(response.read(65536))
        if isinstance(data, dict) and (data.get("ServerName") or data.get("Version") or data.get("Id")):
            result["online"] = True
            result["name"] = str(data.get("ServerName", "Jellyfin"))[:80]
    except (OSError, ValueError, UnicodeError, urllib.error.URLError, TimeoutError):
        pass
    return result


def start_portable():
    """Start an explicitly installed Windows portable Jellyfin, if available."""
    if sys.platform != "win32" or status()["online"]:
        return None
    executable = ROOT / "Jellyfin" / "system" / "jellyfin.exe"
    if not executable.is_file():
        return None
    data = ROOT / "Jellyfin" / "data"
    data.mkdir(parents=True, exist_ok=True)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        [str(executable), "-d", str(data), "-noautorunwebapp"],
        cwd=str(executable.parent),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags,
    )


def stop_portable(process):
    """Stop only a process started by this application, never an existing server."""
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
