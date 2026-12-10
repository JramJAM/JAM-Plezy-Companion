"""Exercise catalog choices through the same Tk controls used in the app."""
from dataclasses import replace
import ctypes
import json
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from appearance import WinRTColors, contrast, read_resources
from editor import Editor
from presets import Store
from theme_library import BUNDLE, SYSTEM, ThemeLibrary
import theme_dialogs


class ThemeTests(unittest.TestCase):
    def test_catalog_and_variants(self):
        catalog = json.loads(BUNDLE.read_text(encoding="utf-8"))
        lib = ThemeLibrary()
        ids = [item["id"] for item in catalog["themes"]]
        self.assertEqual(len(ids), 22)
        self.assertEqual(list(lib.palettes), ids)
        self.assertEqual((ids[0], ids[-1]), ("concrete-sage", "apricot-ink"))
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "collection.json"
            sample = dict(catalog["themes"][0], id="companion", familyId=ids[0], appearance="dark")
            catalog["themes"].append(sample)
            bundle.write_text(json.dumps(catalog))
            paired = ThemeLibrary(bundle)
            self.assertEqual(paired.resolve("family:" + ids[0], True)["id"], "companion")
            self.assertEqual(paired.resolve("family:" + ids[0], False)["id"], ids[0])
            sample["roles"] = dict(sample["roles"], inputBackground="missing-swatch")
            bundle.write_text(json.dumps(catalog))
            self.assertEqual(list(ThemeLibrary(bundle).palettes), ids)
            self.assertIsNone(ThemeLibrary(Path(tmp) / "missing.json").resolve("missing", True))

    def test_picker_windows_and_restart(self):
        source = WinRTColors()
        try:
            system = replace(read_resources(source), high_contrast=False)
        finally:
            source.close()
        with tempfile.TemporaryDirectory() as tmp, patch("appearance.read_resources", return_value=system) as provider:
            prefs, journal = Path(tmp) / "prefs.json", Path(tmp) / "journal.json"
            prefs.write_text("{}")

            def start():
                root = tk.Tk()
                root.withdraw()
                app = Editor(root, Store(prefs, journal, set), prefs)
                root.deiconify()
                root.update()
                return app

            def stop(app):
                app.close()
                app.pool.shutdown(wait=True)

            editor = start()
            try:
                self.assertEqual(editor.appearance.choice, SYSTEM)
                self.assertTrue(editor.appearance_notifications.hwnd)
                provider.return_value = replace(system, dark=not system.dark, background=system.foreground,
                                                foreground=system.background)
                ctypes.windll.user32.SendMessageW(editor.appearance_notifications.hwnd, 0x1a, 0, 0)
                editor.root.update_idletasks()
                self.assertEqual(editor.appearance.resources, provider.return_value)
                provider.return_value = system
                editor.apply_appearance()
                editor.open_switcher()
                sw = editor.switcher
                sw.open_key_recorder()
                dialog = sw.key_recorder.window
                editor.theme_button.invoke()
                editor.root.update()
                picker = editor.theme_picker
                library = editor.appearance.library
                self.assertEqual(len(picker.cards), len(library.palettes) + 1)
                style = ttk.Style(editor.root)
                for key, palette in library.palettes.items():
                    _, preview, button = picker.cards[key]
                    button.invoke()
                    editor.root.update()
                    tokens = {role: palette["swatches"][ref] for role, ref in palette["roles"].items()}
                    self.assertEqual(button["text"], "✓ Selected")
                    self.assertEqual([preview.itemcget(i, "fill") for i in preview.find_all()
                                      if preview.type(i) == "oval"], list(palette["swatches"].values()))
                    self.assertTrue(editor.mode_button.instate(["disabled"]))
                    self.assertEqual(editor.appearance.resources.dark, palette["appearance"] == "dark")
                    for name, page in editor.pages.items():
                        editor.open_page(name)
                        self.assertEqual(page["bg"], tokens["appBackground"])
                        if name == "Select Module":
                            editor.root.update_idletasks()
                            cards = [w for w in page.winfo_children() if isinstance(w, tk.Frame)]
                            first, middle, last = (card["bg"] for card in cards)
                            self.assertEqual(first, tokens["surface"], key)
                            self.assertEqual(first, last, key)
                            self.assertGreaterEqual(contrast(first, middle), 1.25, key)
                            if contrast(first, tokens["alternateSurface"]) >= 1.25:
                                self.assertEqual(middle, tokens["alternateSurface"], key)
                            for card in cards:
                                for label in card.winfo_children():
                                    if isinstance(label, tk.Label):
                                        self.assertEqual(label["bg"], card["bg"], key)
                                        self.assertGreaterEqual(contrast(label["fg"], card["bg"]), 4.5, key)
                    self.assertEqual(picker.window["bg"], tokens["appBackground"])
                    self.assertEqual(editor.switcher.window["bg"], tokens["appBackground"])
                    self.assertEqual(sw.compact["bg"], tokens["appBackground"])
                    self.assertEqual(dialog["bg"], tokens["appBackground"])
                    self.assertEqual(editor.config["bg"], tokens["inputBackground"])
                    self.assertEqual(style.lookup("Treeview", "background", ["selected"]), tokens["selectedBackground"])
                    self.assertEqual(style.lookup("Accent.TButton", "background", ["pressed"]), tokens["primaryPressed"])
                    self.assertEqual(style.lookup("Treeview", "foreground", ["selected"]), tokens["selectedForeground"])
                    self.assertEqual(style.lookup("Accent.TButton", "foreground", ["pressed"]), tokens["onPrimaryPressed"])
                    self.assertEqual(style.lookup("Accent.TButton", "foreground", ["active"]), tokens["onPrimaryHover"])
                    self.assertEqual(style.lookup("Sidebar.TCheckbutton", "foreground"), tokens["navigationText"])
                    self.assertEqual(editor.config["fg"], tokens["inputText"])
                    self.assertEqual(json.loads(journal.read_text())["appearance_theme"], key)
                provider.return_value = replace(system, dark=not system.dark)
                editor.apply_appearance()
                self.assertEqual(editor.root["bg"], tokens["appBackground"])
                provider.return_value = replace(system, high_contrast=True)
                editor.apply_appearance()
                self.assertEqual(editor.root["bg"], system.system[0])
                provider.return_value = system
                editor.apply_appearance()
                self.assertEqual(editor.root["bg"], tokens["appBackground"])
                sw.finish_key_recorder(False)
                sw.set_compact(True)
                editor.root.update_idletasks()
                self.assertTrue(sw.compact.winfo_ismapped())
                def cancel_prompt():
                    dialog = next(w for w in editor.root.winfo_children()
                                  if isinstance(w, tk.Toplevel) and w.title() == "Test prompt")
                    dialog.winfo_children()[-1].winfo_children()[-1].invoke()
                editor.root.after(150, cancel_prompt)
                self.assertIsNone(theme_dialogs.askyesnocancel("Test prompt", "Save changes?", parent=editor.root))
            finally:
                stop(editor)
            editor = start()
            try:
                self.assertEqual(editor.appearance.choice, key)
                self.assertEqual(editor.root["bg"], tokens["appBackground"])
                editor.theme_button.invoke()
                editor.theme_picker.cards[SYSTEM][2].invoke()
                self.assertEqual(editor.appearance.choice, SYSTEM)
                self.assertIsNone(editor.appearance.palette)
                self.assertEqual(json.loads(journal.read_text())["appearance_theme"], SYSTEM)
            finally:
                stop(editor)
            saved = json.loads(journal.read_text())
            saved["appearance_theme"] = "midnight-circuit"
            journal.write_text(json.dumps(saved))
            editor = start()
            try:
                self.assertEqual(editor.appearance.choice, SYSTEM)
                self.assertIsNone(editor.appearance.palette)
            finally:
                stop(editor)
