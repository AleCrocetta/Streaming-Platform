import json
import tempfile
import unittest
from unittest.mock import Mock
from pathlib import Path

from v2.portable import DriveError, prepare_drive
from v2.watch_history import collect_watch_state, export_watch_state

USER = "12345678-1234-1234-1234-123456789abc"
ITEM = "22345678-1234-1234-1234-123456789abc"


class WatchHistoryTests(unittest.TestCase):
    def fixture(self, layout):
        path = layout.media("Movies") / "Movie.mp4"
        path.write_bytes(b"fixture")
        return {"Id": ITEM, "Type": "Movie", "Path": str(path),
                "RunTimeTicks": 90000000,
                "UserData": {"PlaybackPositionTicks": 40000000, "Played": False,
                             "PlayCount": 0, "LastPlayedDate": None}}

    def client(self, items, total=None):
        client = Mock(token="secret-token")
        client.request.side_effect = [
            {"Id": USER, "Name": "viewer"},
            {"Items": items, "TotalRecordCount": len(items) if total is None else total}]
        return client

    def test_snapshot_is_portable_and_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            item = self.fixture(layout)
            client = self.client([item])
            result = export_watch_state(client, layout)
            raw = result.read_text(encoding="utf-8")
            data = json.loads(raw)
            self.assertEqual(data["items"][0]["path"], "Media/Movies/Movie.mp4")
            self.assertEqual(data["items"][0]["position_ticks"], 40000000)
            self.assertNotIn(str(layout.root), raw)
            self.assertNotIn("secret-token", raw)
            self.assertTrue(all(call.args[0] == "GET" for call in client.request.call_args_list))
            second = export_watch_state(self.client([item]), layout)
            self.assertNotEqual(result, second)
            self.assertEqual(result.read_text(encoding="utf-8"), raw)

    def test_nonlocal_media_skipped(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as outside:
            layout = prepare_drive(td)
            item = self.fixture(layout)
            other = Path(outside) / "outside.mp4"
            other.write_bytes(b"outside")
            item["Path"] = str(other)
            result = collect_watch_state(self.client([item]), layout)
            self.assertEqual(result["items"], [])
            self.assertEqual(result["skipped"], 1)

    def test_duplicate_items_refused(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            item = self.fixture(layout)
            with self.assertRaises(DriveError):
                export_watch_state(self.client([item, item]), layout)
            self.assertFalse((layout.root / "Data/Preferences/WatchHistory").exists())

    def test_unauthenticated_export_refused(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            client = Mock(token=None)
            with self.assertRaises(DriveError):
                export_watch_state(client, layout)
            client.request.assert_not_called()

    def test_incomplete_pagination_refused(self):
        with tempfile.TemporaryDirectory() as td:
            layout = prepare_drive(td)
            client = self.client([], total=1)
            with self.assertRaises(DriveError):
                collect_watch_state(client, layout)
