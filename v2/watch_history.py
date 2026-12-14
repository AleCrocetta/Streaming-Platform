"""Read-only export of a single authenticated user's portable watch state.

No database access, passwords, API tokens, automatic user matching or import.
"""
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .portable import DriveError, read_manifest

PAGE_SIZE = 100
MAX_ITEMS = 10000
MAX_BYTES = 16 * 1024 * 1024


def media_record(layout, item):
    raw = item.get("Path")
    kind = item.get("Type")
    if kind not in ("Movie", "Episode") or not isinstance(raw, str) or not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        return None
    root = layout.root.resolve()
    resolved = path.resolve()
    if not resolved.is_file() or path.is_symlink() or not resolved.is_relative_to(root):
        return None
    relative = resolved.relative_to(root)
    if len(relative.parts) < 3 or relative.parts[:2] not in (
        ("Media", "Movies"), ("Media", "TV-Shows")):
        return None
    # A relative path is a portable candidate, not proof of content identity.
    data = item.get("UserData")
    if not isinstance(data, dict):
        raise DriveError("Missing watch state for indexed local video")
    position = data.get("PlaybackPositionTicks")
    played = data.get("Played")
    count = data.get("PlayCount")
    if type(position) is not int or position < 0 or type(played) is not bool or type(count) is not int or count < 0:
        raise DriveError("Invalid Jellyfin watch state")
    runtime = item.get("RunTimeTicks")
    if type(runtime) is not int or runtime <= 0:
        runtime = None
    last = data.get("LastPlayedDate")
    if not isinstance(last, str):
        last = None
    return {"path": relative.as_posix(), "kind": kind, "size_bytes": resolved.stat().st_size,
            "runtime_ticks": runtime, "position_ticks": position, "played": played,
            "play_count": count, "last_played": last}


def collect_watch_state(client, layout):
    if not client.token:
        raise DriveError("Authenticated session required")
    user = client.request("GET", "/Users/Me")
    if not isinstance(user, dict) or not isinstance(user.get("Name"), str):
        raise DriveError("Cannot identify authenticated Jellyfin user")
    try:
        user_id = str(uuid.UUID(user["Id"]))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise DriveError("Invalid Jellyfin user identity") from exc
    entries = {}
    seen = set()
    offset = 0
    expected = None
    skipped = 0
    while True:
        response = client.request("GET", "/Items", query={
            "userId": user_id, "recursive": "true", "includeItemTypes": "Movie,Episode",
            "fields": "Path", "enableUserData": "true", "enableImages": "false",
            "enableTotalRecordCount": "true", "sortBy": "SortName",
            "startIndex": offset, "limit": PAGE_SIZE})
        if not isinstance(response, dict) or not isinstance(response.get("Items"), list):
            raise DriveError("Invalid watch state page")
        total = response.get("TotalRecordCount")
        page = response["Items"]
        if type(total) is not int or total < 0 or total > MAX_ITEMS or len(page) > PAGE_SIZE:
            raise DriveError("Watch state exceeds export limits or has invalid count")
        if expected is None:
            expected = total
        if total != expected or offset + len(page) > total or (not page and offset < total):
            raise DriveError("Library changed during export; retry after scanning")
        for item in page:
            if not isinstance(item, dict):
                raise DriveError("Invalid indexed video")
            try:
                item_id = str(uuid.UUID(item["Id"]))
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                raise DriveError("Invalid indexed item identity") from exc
            if item_id in seen:
                raise DriveError("Duplicate item across export pages; retry")
            seen.add(item_id)
            record = media_record(layout, item)
            if record is None:
                skipped += 1
                continue
            key = record["path"]
            if key in entries:
                raise DriveError("Ambiguous media path; export stopped without changes")
            entries[key] = record
        offset += len(page)
        if offset == total:
            break
    return {"schema": 1, "exported_at": datetime.now(timezone.utc).isoformat(),
            "source_user": {"id": user_id, "name": user["Name"]},
            "skipped": skipped, "items": [entries[key] for key in sorted(entries)]}


def export_watch_state(client, layout):
    if read_manifest(layout)["layout_version"] != 1:
        raise DriveError("Unsupported drive layout")
    root = layout.root.resolve()
    folder = root / "Data" / "Preferences" / "WatchHistory"
    for path in (folder.parent.parent, folder.parent, folder):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise DriveError("Unsafe watch history location")
    snapshot = collect_watch_state(client, layout)
    payload = (json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(payload) > MAX_BYTES:
        raise DriveError("Watch state export exceeds size limit")
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / ("watch-" + uuid.uuid4().hex + ".json")
    # New immutable snapshot per action: never replace an existing user's export.
    fd, temp = tempfile.mkstemp(prefix=".watch-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if dest.exists():
            raise DriveError("Watch history export name collision")
        os.replace(temp, dest)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return dest
