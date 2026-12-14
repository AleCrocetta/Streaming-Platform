"""CI-only direct-stream test using a locally generated, synthetic video."""
import hashlib
import subprocess
import time
import uuid
from pathlib import Path

from .portable import DriveError


def match_movie(result, expected):
    if not isinstance(result, dict) or not isinstance(result.get("Items"), list):
        raise DriveError("Unexpected Jellyfin movie query response")
    matches = [item for item in result["Items"]
               if isinstance(item, dict) and isinstance(item.get("Path"), str)
               and Path(item["Path"]).resolve() == expected.resolve()]
    if not matches:
        return None
    if len(matches) != 1:
        raise DriveError("Synthetic movie indexed more than once")
    try:
        return str(uuid.UUID(matches[0]["Id"]))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise DriveError("Invalid movie identifier") from exc


def test_direct_stream(client, layout, plan, *, refresh=None):
    movie_dir = layout.media("Movies") / "SP Synthetic CI Video"
    movie_dir.mkdir()
    movie = movie_dir / "SP Synthetic CI Video.mp4"
    # No external media or system FFmpeg; short software-encoded fixture.
    subprocess.run([str(plan.ffmpeg), "-hide_banner", "-loglevel", "error",
                    "-nostdin", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-movflags", "+faststart", str(movie)],
                   check=True, timeout=60)
    original = movie.read_bytes()
    if not original or len(original) > 8_000_000:
        raise DriveError("Invalid synthetic video size")
    # Local NFO supplies the title; no downloaded media is used.
    movie.with_suffix(".nfo").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><movie><title>SP Synthetic CI Video</title></movie>',
        encoding="utf-8")
    print("Synthetic video created; requesting library scan", flush=True)
    if refresh is None:
        client.request("POST", "/Library/Refresh", timeout=180)
    else:
        refresh()
    deadline = time.monotonic() + 180
    item_id = None
    while time.monotonic() < deadline:
        items = client.request("GET", "/Items", query={
            "recursive": "true", "includeItemTypes": "Movie", "fields": "Path",
            "limit": 100})
        item_id = match_movie(items, movie)
        if item_id:
            break
        time.sleep(2)
    if not item_id:
        raise DriveError("Synthetic movie not indexed")
    print("Synthetic movie indexed; requesting authenticated direct stream", flush=True)
    received = client.request("GET", "/Videos/" + item_id + "/stream.mp4",
                              query={"static": "true"}, binary=True, timeout=60)
    if hashlib.sha256(received).digest() != hashlib.sha256(original).digest():
        raise DriveError("Direct stream does not match the source video")
    output = plan.profile / "cache" / "ci-direct-stream.mp4"
    output.write_bytes(received)
    subprocess.run([str(plan.ffmpeg), "-hide_banner", "-loglevel", "error",
                    "-xerror", "-nostdin", "-i", str(output), "-map", "0:v:0",
                    "-map", "0:a:0", "-f", "null", "-"], check=True, timeout=60)
    print("Direct stream bytes matched; video and audio decoded successfully", flush=True)
    return item_id
