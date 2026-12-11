import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import updater


class UpdaterTests(unittest.TestCase):
    def test_numeric_version_ordering(self):
        self.assertTrue(updater.is_newer('2', '1'))
        self.assertTrue(updater.is_newer('v1.10', '1.9'))
        self.assertFalse(updater.is_newer('v1.0', '1'))
        self.assertFalse(updater.is_newer('0.9', '1'))
        self.assertFalse(updater.is_newer('latest', '1'))

    def test_preserves_local_media_and_config(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'Movies').mkdir()
            (root / 'Movies' / 'my-movie.mp4').write_bytes(b'VIDEO')
            (root / 'online.json').write_text('MY ONLINE CONFIG')
            (root / '_runtime').mkdir()
            (root / '_runtime' / 'setup.flag').write_text('yes')
            (root / 'scripts').mkdir()
            (root / 'scripts' / 'version.txt').write_text('1')
            (root / 'scripts' / 'launcher.py').write_text('old')
            with patch.object(updater, 'ROOT', root):
                updater.install_files({'scripts/version.txt': b'2', 'scripts/launcher.py': b'new'})
            self.assertEqual((root / 'scripts' / 'version.txt').read_text(), '2')
            self.assertEqual((root / 'scripts' / 'launcher.py').read_text(), 'new')
            self.assertEqual((root / 'Movies' / 'my-movie.mp4').read_bytes(), b'VIDEO')
            self.assertEqual((root / 'online.json').read_text(), 'MY ONLINE CONFIG')
            self.assertEqual((root / '_runtime' / 'setup.flag').read_text(), 'yes')

    def test_zip_requires_version_and_core_files(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w') as z:
            for name in updater.REQUIRED_FILES:
                z.writestr('Streaming-Platform-2/' + name, '2' if name == 'scripts/version.txt' else 'file contents')
            z.writestr('Streaming-Platform-2/Movies/my.mkv', 'user file should not be installed')
        payload = updater.source_files_from_zip(output.getvalue(), '2')
        self.assertTrue(updater.REQUIRED_FILES.issubset(payload))
        self.assertNotIn('Movies/my.mkv', payload)
        with self.assertRaises(ValueError):
            updater.source_files_from_zip(output.getvalue(), '3')

    def test_tags_from_api_choose_numeric_highest(self):
        def fake_request(url, **kwargs):
            self.assertIn('tags?',url)
            return b'[{' + b'"name":"1"},{"name":"2"},{"name":"1.10"},{"name":"latest"}]'
        with patch.object(updater, 'request_bytes', fake_request):
            self.assertEqual(updater.latest_tag(), '2')


if __name__ == '__main__':
    unittest.main()
