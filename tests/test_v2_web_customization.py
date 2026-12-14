import tempfile
import unittest
from pathlib import Path
from v2.portable import DriveError, DriveLayout
from v2.runtime import LaunchPlan
from v2.web_customization import patched_index, prepare_web_plan


class WebCustomizationTests(unittest.TestCase):
    def test_patch_once(self):
        original = "<html><head><title>Jellyfin</title></head><body></body></html>"
        modified = patched_index(original)
        self.assertIn("sp-library-refresh.js", modified)
        self.assertIn("sp-library-refresh.css", modified)
        with self.assertRaises(DriveError):
            patched_index(modified)
        with self.assertRaises(DriveError):
            patched_index("<html></html>")

    def test_separate_copy_and_idempotence(self):
        with tempfile.TemporaryDirectory() as td:
            layout = DriveLayout(Path(td))
            target = "macos-arm64"
            runtime = layout.runtime(target, "Jellyfin")
            source = runtime / "jellyfin-web"
            source.mkdir(parents=True)
            index = source / "index.html"
            original = "<html><head></head><body></body></html>"
            index.write_text(original, encoding="utf-8")
            (source / "existing.js").write_text("original", encoding="utf-8")
            (runtime / ".streaming-platform-component.json").write_text(
                '{"sha256":"' + "a" * 64 + '"}', encoding="utf-8")
            plan = LaunchPlan(runtime / "jellyfin", ("jellyfin",), runtime, runtime, runtime / "ffmpeg")
            result = prepare_web_plan(layout, target, plan)
            dest = Path(result.args[-1])
            self.assertEqual(result.args[-2], "--webdir")
            self.assertEqual(index.read_text(encoding="utf-8"), original)
            self.assertEqual((dest / "existing.js").read_text(encoding="utf-8"), "original")
            self.assertIn("sp-library-refresh.js", (dest / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(prepare_web_plan(layout, target, plan), result)
            (dest / "sp-library-refresh.js").write_text("unexpected", encoding="utf-8")
            with self.assertRaises(DriveError):
                prepare_web_plan(layout, target, plan)
