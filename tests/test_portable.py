"""Portable layouts must work with no source checkout beside them."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("portable", ROOT / "tools/package.py")
portable = importlib.util.module_from_spec(spec)
spec.loader.exec_module(portable)


class PortableTests(unittest.TestCase):
    def test_stage_each_platform(self):
        def read_tree(command, *args):
            if command == "ls-tree":
                return args[-1].encode() if (ROOT / args[-1]).is_file() else b""
            return (ROOT / args[-1].split(":", 1)[1]).read_bytes()

        for linux in (False, True):
            with self.subTest(linux=linux), tempfile.TemporaryDirectory() as tmp:
                with patch.object(portable, "git", read_tree):
                    files = portable.collect("tree", linux)
                folder = portable.stage(files, Path(tmp))
                launcher = portable.NAME + (".sh" if linux else ".cmd")
                self.assertEqual({f.name for f in folder.iterdir()}, {"app", launcher})
                content = (folder / launcher).read_text()
                self.assertIn(")/app" if linux else "%~dp0app", content)
                self.assertNotIn("src", content)
                app = folder / "app"
                self.assertEqual((app / "linux_start.py").exists(), linux)
                self.assertEqual((app / "windows.py").exists(), not linux)
                for name in ("editor.py", "organizer.py", "organizer_view.py", "capture_files.py",
                             "modern-color-schemes.json", "README.md"):
                    self.assertTrue((app / name).is_file())
                self.assertIn("`app/README.md`", (app / "README.md").read_text(encoding="utf-8"))
                self.assertEqual((app / "README.md").read_bytes(), (ROOT / "README.md").read_bytes())
                self.assertFalse((app / "docs/screenshots/themes.png").exists())
                loader = importlib.util.spec_from_file_location("staged_themes", app / "theme_library.py")
                themes = importlib.util.module_from_spec(loader)
                loader.loader.exec_module(themes)
                self.assertEqual(themes.BUNDLE, app / "modern-color-schemes.json")
                source = (ROOT / "assets/modern-color-schemes.json").read_bytes()
                self.assertEqual(themes.BUNDLE.read_bytes(), source)
                ids = [item["id"] for item in json.loads(source)["themes"]]
                self.assertTrue(ids)
                self.assertEqual(list(themes.load_themes()), ids)
                with self.assertRaises(FileExistsError):
                    portable.stage(files, Path(tmp))
