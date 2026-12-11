#!/usr/bin/env python3
"""Lightweight LAN media server, Python 3.9+, no dependencies."""
import json
import mimetypes
import os
import re
import socket
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from paths import data_root, asset_path
from jellyfin_portable import status as jellyfin_status
ROOT = data_root()
WEB_INDEX = asset_path("scripts/index.html")
PORT = 8765
MEDIA_DIRS = (("Movies", "Movies"), ("TV-Shows", "TV Shows"))
VIDEO_EXTS = {".mp4", ".m4v", ".webm", ".mov", ".mkv"}


def local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("1.1.1.1", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "PC_IP_ADDRESS"


def library():
    result = []
    for folder, typ in MEDIA_DIRS:
        root = ROOT / folder
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in VIDEO_EXTS:
                continue
            rel = path.relative_to(ROOT).as_posix()
            title = re.sub(r"[._]+", " ", path.stem).strip()
            result.append({
                "title": title,
                "type": typ,
                "source": "local",
                "url": "/media/" + urllib.parse.quote(rel, safe="/"),
                "format": path.suffix.lower(),
                "folder": str(path.parent.relative_to(ROOT)),
            })
    return result


def online():
    try:
        entries = json.loads((ROOT / "online.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    result = []
    if not isinstance(entries, list):
        return result
    for item in entries:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url", ""))
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            continue
        result.append({
            "title": str(item.get("title", "Online video"))[:160],
            "type": str(item.get("type", "Online"))[:60],
            "source": "online",
            "mode": "video" if item.get("mode") == "video" else "external",
            "url": url,
            "format": urllib.parse.urlsplit(url).path.lower().rsplit(".", 1)[-1]
        })
    return result


class Handler(BaseHTTPRequestHandler):
    server_version = "StreamingPlatform/1.0"

    def do_GET(self):
        self.handle_method(False)

    def do_HEAD(self):
        self.handle_method(True)

    def send_data(self, code, payload, content_type, head=False):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if not head:
            self.wfile.write(payload)

    def handle_method(self, head):
        path = urllib.parse.urlsplit(self.path).path
        if path in ("/", "/index.html"):
            self.send_data(200, WEB_INDEX.read_bytes(), "text/html; charset=utf-8", head)
        elif path == "/api/catalog":
            payload = json.dumps({"items": library() + online()}, ensure_ascii=False).encode("utf-8")
            self.send_data(200, payload, "application/json; charset=utf-8", head)
        elif path == "/api/jellyfin/status":
            payload = json.dumps(jellyfin_status()).encode("utf-8")
            self.send_data(200, payload, "application/json; charset=utf-8", head)
        elif path.startswith("/media/"):
            self.stream_media(path[len("/media/"):], head)
        else:
            self.send_error(404, "Not found")

    def stream_media(self, encoded_path, head):
        # Only allow files underneath the two designated media folders.
        try:
            path = (ROOT / urllib.parse.unquote(encoded_path)).resolve()
            if not any(path.is_relative_to((ROOT / folder).resolve()) for folder, _ in MEDIA_DIRS):
                self.send_error(403, "Access denied")
                return
            if path.suffix.lower() not in VIDEO_EXTS or not path.is_file():
                self.send_error(404, "Video not found")
                return
        except (ValueError, OSError):
            self.send_error(400, "Invalid path")
            return
        size = path.stat().st_size
        start, end = 0, size - 1
        status = 200
        range_header = self.headers.get("Range", "")
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not match or (not match.group(1) and not match.group(2)):
                self.send_error(416, "Invalid range")
                return
            first, last = match.groups()
            if not first:
                suffix = int(last)
                start = max(0, size - suffix)
            else:
                start = int(first)
                end = min(int(last), size - 1) if last else size - 1
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        length = end - start + 1
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("X-Content-Type-Options", "nosniff")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if head:
            return
        try:
            with path.open("rb") as f:
                f.seek(start)
                remaining = length
                while remaining:
                    chunk = f.read(min(1024 * 512, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


def create_server(host="127.0.0.1", port=PORT):
    """Make a server for the launcher, without opening a browser."""
    for folder, _ in MEDIA_DIRS:
        (ROOT / folder).mkdir(exist_ok=True)
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main():
    url = f"http://127.0.0.1:{PORT}"
    try:
        server = create_server(host="0.0.0.0")
    except OSError as exc:
        print(f"Could not start the server on port {PORT}: {exc}")
        sys.exit(1)
    print("\n" + "=" * 55)
    print("  STREAMING PLATFORM STARTED")
    print("  On your PC:      " + url)
    print(f"  On your TV:    http://{local_ip()}:{PORT}")
    print("  TV and PC must be on the same Wi-Fi / LAN network")
    print("  Press CTRL+C to stop the server")
    print("=" * 55 + "\n")
    threading.Timer(0.7, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
