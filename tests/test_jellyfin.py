import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import jellyfin_portable
import server


class JellyfinIntegrationTests(unittest.TestCase):
    def test_jellyfin_status_endpoint(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'Movies').mkdir()
            (root / 'TV-Shows').mkdir()
            with patch.object(server, 'ROOT', root), patch.object(server, 'jellyfin_status', return_value={'online': True, 'name': 'My Jellyfin', 'portableInstalled': False}):
                httpd = server.create_server(host='127.0.0.1', port=0)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    with urlopen('http://127.0.0.1:' + str(httpd.server_port) + '/api/jellyfin/status', timeout=3) as response:
                        data = json.load(response)
                    self.assertTrue(data['online'])
                    self.assertEqual(data['name'], 'My Jellyfin')
                finally:
                    httpd.shutdown()
                    httpd.server_close()
                    thread.join(timeout=3)

    def test_portable_missing_on_macos(self):
        with patch.object(jellyfin_portable.sys, 'platform', 'darwin'):
            self.assertIsNone(jellyfin_portable.start_portable())


if __name__ == '__main__':
    unittest.main()
