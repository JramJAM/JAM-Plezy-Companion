"""Check Workbench controls with temporary profiles and no player or watcher."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "App"))
from editor import Editor
from presets import Store


class ModuleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        prefs = Path(folder.name) / "prefs.json"
        prefs.write_text("{}")
        self.store = Store(prefs, prefs.with_name("changes.json"), set)
        self.root = tk.Tk()
        self.root.withdraw()
        self.editor = Editor(self.root, self.store, None, fixture=True)
        self.addCleanup(self.editor.pool.shutdown)
        self.addCleanup(self.editor.close)
        self.root.update()

    def test_position_buttons_and_scope(self):
        editor = self.editor
        editor.open_page("Subtitles")
        selector = editor.subtitle_position
        self.assertTrue(all(button.instate(["disabled"]) for button in selector.buttons))
        editor.global_override.set(True)
        editor.toggle_global_subtitles()
        selector.buttons[1].invoke()
        editor.subtitle_size.set(125)
        editor.select_theme("copper-night")
        self.assertEqual(editor.subtitle_controls(), {"position": "center", "size": 125})
        self.assertTrue(selector.buttons[1].instate(["selected"]))
        editor.subtitle_save.invoke()
        self.assertEqual(self.store.global_subtitles["settings"], editor.subtitle_controls())
        editor.global_override.set(False)
        editor.toggle_global_subtitles()
        self.assertTrue(editor.subtitle_save.instate(["disabled"]))

    def test_series_inspector_tracks_search_and_selection(self):
        self.store.remember_titles({"one": "Demo One", "two": "Demo Two"})
        self.editor.open_page("Per-Show Settings")
        library = self.editor.show_library
        library.search.set("two")
        self.assertEqual(library.title["text"], "Demo Two")
        library.position.set("Middle")
        library.size.set(110)
        library.buttons[2].invoke()
        self.assertEqual(self.store.subtitles["two"], {"position": "center", "size": 110})
        library.search.set("missing")
        self.assertEqual(library.title["text"], "No show selected")
        self.assertTrue(all(button.instate(["disabled"]) for button in library.buttons))

    def test_activity_log_placeholder_is_not_a_log_entry(self):
        shots = self.editor.screenshots
        self.assertEqual(shots.log.get("1.0", "end-1c"), "")
        self.assertEqual(shots.empty.winfo_manager(), "place")
        shots.output.append("Fixture message")
        shots.refresh()
        self.assertFalse(shots.empty.winfo_manager())
        self.assertEqual(shots.log.get("1.0", "end-1c"), "Fixture message")
