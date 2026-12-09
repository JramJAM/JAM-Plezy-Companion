"""Check that a TailShots destination comes from the local journal."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from editor import Editor
from presets import Store


class TailShotsTests(unittest.TestCase):
    def test_destination_is_local_to_the_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefs = Path(tmp) / "prefs.json"
            journal = Path(tmp) / "changes.json"
            prefs.write_text("{}")
            host = f"{uuid.uuid4().hex}.invalid"
            root = tk.Tk()
            app = Editor(root, Store(prefs, journal, set), prefs.with_name("unused.exe"))
            try:
                shots = app.screenshots
                self.assertEqual(shots.host.get(), "")
                with patch("screenshots.subprocess.Popen", side_effect=OSError("fixture")) as spawn:
                    shots.start_watching(automatic=True)
                    shots.start_watching()
                    spawn.assert_not_called()
                    shots.host.set(host)
                    self.assertTrue(shots.save_settings())
                    self.assertEqual(Store(prefs, journal, set).local["screenshots"]["host"], host)
                    shots.start_watching(automatic=True)
                    args = spawn.call_args.args[0]
                    self.assertEqual(args[args.index("-Device") + 1], host)
            finally:
                app.close()
                app.pool.shutdown(wait=True)
