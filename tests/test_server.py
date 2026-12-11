"""Local-only smoke tests for the English Streaming Platform catalog."""

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import server


class ServerTests(unittest.TestCase):
    def test_english_catalog_and_video_range(self):
        with tempfile.TemporaryDirectory() as workdir:
            root = Path(workdir)
            (root / "Movies").mkdir()
            (root / "TV-Shows").mkdir()
            (root / "Movies" / "Sample.Movie.mp4").write_bytes(b"video-bytes")
            (root / "TV-Shows" / "Episode01.webm").write_bytes(b"episode")
            (root / "online.json").write_text("[]", encoding="utf-8")
            (root / "scripts").mkdir()
            (root / "scripts" / "index.html").write_text('<html lang="en">English site</html>', encoding="utf-8")
            with patch.object(server, "ROOT", root):
                httpd = server.create_server(host="127.0.0.1", port=0)
                worker = threading.Thread(target=httpd.serve_forever, daemon=True)
                worker.start()
                try:
                    base = f"http://127.0.0.1:{httpd.server_port}"
                    with urllib.request.urlopen(base + "/api/catalog", timeout=3) as response:
                        catalog = json.load(response)
                    self.assertEqual(len(catalog["items"]), 2)
                    self.assertEqual({item["type"] for item in catalog["items"]}, {"Movies", "TV Shows"})
                    req = urllib.request.Request(base + "/media/Movies/Sample.Movie.mp4", headers={"Range": "bytes=0-4"})
                    with urllib.request.urlopen(req, timeout=3) as response:
                        self.assertEqual(response.status, 206)
                        self.assertEqual(response.read(), b"video")
                    with urllib.request.urlopen(base, timeout=3) as response:
                        self.assertIn(b'lang="en"', response.read())
                finally:
                    httpd.shutdown()
                    httpd.server_close()
                    worker.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
