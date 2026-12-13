"""Exercise the desktop interface using only isolated settings and local messages."""
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "App"))
sys.path.insert(0, str(ROOT / ".github/tools"))

if sys.platform.startswith("linux"):
    import check_linux_profiles
    import linux_desktop as desktop
    import linux_start


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop")
class DesktopTests(unittest.TestCase):
    def test_nearest_monitor(self):
        a = 0, 24, 1200, 800
        b = 1200, 0, 3000, 1000
        self.assertEqual(desktop.nearest_area([a, b], (900, 0, 1400, 800)), a)
        self.assertEqual(desktop.nearest_area([a, b], (3400, 20, 4200, 620)), b)
        self.assertEqual(desktop.nearest_area([a], (3400, 20, 4200, 620)), a)

    def test_shortcut_events_and_duplicate_instance(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        field = tk.Entry(root)
        field.pack()
        root.update()
        field.focus_force()
        keys = desktop.PresetHotkeys(root)
        self.addCleanup(keys.close)
        pair = (desktop.MOD_CONTROL | desktop.MOD_SHIFT, "F1")
        self.assertEqual(keys.update({1: pair, 7: pair}), {7})
        field.event_generate("<Control-Shift-F1>")
        root.update()
        self.assertEqual(keys.take_events(), [1])
        original = desktop.address
        with tempfile.TemporaryDirectory() as tmp, patch.object(desktop, "address", return_value=original(tmp)):
            server = desktop.single_instance()
            with server:
                self.assertIsNone(desktop.single_instance())
                desktop.listen(server, SimpleNamespace(root=root, hotkeys=keys))
                desktop.send_shortcut(1)
                desktop.send_shortcut(3)
                root.update()
                self.assertEqual(keys.take_events(), [1])
                keys.update({})
                desktop.send_shortcut(1)
                root.update()
                self.assertEqual(keys.take_events(), [])
                root.tk.deletefilehandler(server)
            with desktop.single_instance() as reopened:
                self.assertIsNotNone(reopened)

    def test_record_and_restore(self):
        event = SimpleNamespace(keysym="a", state=4 | 2 | 8)
        key = desktop.KeyboardShortcut(*desktop.recorded_key(event))
        self.assertEqual(key.label, "Ctrl+Alt+A")
        self.assertEqual(desktop.KeyboardShortcut.from_saved(key.saved()), key)
        for bad in (None, "Off", {"keysym": "Alt_L", "modifiers": 8}, {"keysym": "q", "modifiers": -1}):
            self.assertIsNone(desktop.KeyboardShortcut.from_saved(bad))

    def test_menu_paths_and_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            launcher = Path(tmp) / 'Film été $1 50% "new".sh'
            launcher.touch(mode=0o700)
            entry = Path(tmp) / "example.desktop"
            with patch.object(linux_start, "LAUNCHER", launcher), patch.object(linux_start, "MENU", entry):
                linux_start.menu()
                self.assertIn('50%%', entry.read_text())
                self.assertIn('Terminal=false', entry.read_text())
                linux_start.menu(remove=True)
                self.assertFalse(entry.exists())
                entry.write_text("other")
                with self.assertRaises(ValueError):
                    linux_start.menu(remove=True)
                self.assertEqual(entry.read_text(), "other")

    def test_additional_local_profiles(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"HOME": tmp}, clear=True):
            data = Path(tmp) / ".local/share/plezy"
            flatpak = Path(tmp) / ".var/app/com.edde746.plezy/data/com.edde746.plezy"
            editor = Path(tmp) / ".config/Plezy MPV Preset Editor/example"
            for directory in (data, flatpak, editor):
                directory.mkdir(parents=True)
            (data / "shared_preferences.json").write_text('{"mpv_config_text":"private-demo-one"}')
            (flatpak / "shared_preferences.json").write_text('{"mpv_config_text":"private-demo-two"}')
            (editor / "changes.json").write_text('{"active_name":"private-demo-three"}')
            protected = check_linux_profiles.values()
            for secret in ("private-demo-one", "private-demo-two", "private-demo-three"):
                with self.assertRaises(SystemExit):
                    check_linux_profiles.guard.check_text(secret, protected)
