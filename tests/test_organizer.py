"""Poll real temporary folders with simulated Plezy sessions."""
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from organizer import DEFAULT_TEMPLATE, Watcher, capture_pattern
from organizer_view import suggested_source
from presets import Store
from test_capture_files import PNG


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name).resolve()
        self.destination = self.source / "Organized"
        self.destination.mkdir()
        self.shot = self.source / "mpv-shot0001.png"
        self.old = self.source / "mpv-shot0002.png"
        self.old.write_bytes(PNG)
        self.context = ("video", "id", "Series", 2, 9)
        self.identify = Mock(return_value=self.context)
        self.watch = Watcher(self.source, self.destination, True, self.identify)
        self.watch.start()
        self.clock = 1
        self.sample = time.time_ns() - 100_000_000
        self.scan()

    def scan(self, playback="video", pids=(42,), template=DEFAULT_TEMPLATE):
        self.clock += 2
        with patch("organizer.time.monotonic", return_value=self.clock):
            return self.watch.scan(pids, playback, self.sample, template)

    def test_only_new_matching_finished_files_and_no_backfill(self):
        self.old.write_bytes(PNG)
        (self.source / "holiday.png").write_bytes(PNG)
        self.shot.write_bytes(PNG[:-12])
        self.scan()
        self.scan()
        self.assertEqual(list(self.destination.iterdir()), [])
        self.shot.write_bytes(PNG)
        self.scan()
        self.assertEqual(list(self.destination.iterdir()), [])
        self.scan()
        self.scan()
        self.watch = Watcher(self.source, self.destination, False, self.identify)
        self.watch.start()
        self.scan()
        self.scan()
        copy = self.destination / "Series" / "Season 02" / "Episode 09" / self.shot.name
        self.assertEqual(list(self.destination.rglob("*.png")), [copy])
        self.assertEqual(copy.read_bytes(), self.shot.read_bytes())

    def test_change_during_write_cannot_reassign(self):
        self.shot.write_bytes(PNG)
        self.scan()
        self.identify.return_value = ("next", "other", "Other", 1, 1)
        self.scan("next")
        self.assertEqual((self.destination / "Unsorted" / self.shot.name).read_bytes(), PNG)

    def test_stale_or_missing_playback_and_bursts(self):
        self.sample = 1
        self.scan()
        for i in range(3, 9):
            (self.source / f"mpv-shot{i:04}.png").write_bytes(PNG)
        self.scan()
        self.scan()
        self.assertEqual(len(list((self.destination / "Unsorted").iterdir())), 6)
        self.assertEqual(self.identify.call_count, 0)

    def test_no_import_when_player_closed_or_watcher_stopped(self):
        self.shot.write_bytes(PNG)
        self.scan(pids=())
        self.scan()
        self.scan()
        self.assertEqual(self.watch.count, 0)
        (self.source / "mpv-shot0003.png").write_bytes(PNG)
        self.scan()
        self.watch.stopped.set()
        self.scan()
        self.assertEqual(self.watch.count, 0)

    def test_matching_preset_and_reject_broad_patterns(self):
        template = "%{media-title}" + " [%wH-%wM-%wS.%wT]"
        shot = self.source / "My Show [01-23-45.678].png"
        shot.write_bytes(PNG)
        self.scan(template=template)
        self.scan(template=template)
        self.assertEqual(len(list(self.destination.rglob("*.png"))), 1)
        for invalid in ("%F", "%{media-title}", "x%q", "../shot%n", "%F%F%n", "%n"):
            self.assertIsNone(capture_pattern(invalid))
        self.assertFalse(capture_pattern(template).fullmatch("My Show [01-67-00.1].jpg"))
        self.assertTrue(capture_pattern("Still-%n").fullmatch("Still-00123.webp"))
        self.assertEqual(suggested_source({"screenshot-directory": str(self.source)}), str(self.source))

    def test_directory_validation_and_replacement(self):
        for source, dest in ((self.destination, self.source), (self.source, self.source), ("", self.destination)):
            with self.assertRaises(ValueError):
                Watcher(source, dest, False, self.identify).start()
        self.destination.rename(self.source / "previous")
        self.destination.mkdir()
        with self.assertRaises(OSError):
            self.scan()

    def test_journal_compatibility_and_validation(self):
        prefs = self.source / "prefs.json"
        prefs.write_text("{}")
        journal = self.source / "changes.json"
        journal.write_text('{"screenshots":{"legacy":true}}')
        store = Store(prefs, journal, set)
        self.assertFalse(store.organizer)
        store.save_organizer(enabled=True, source=str(self.source), destination=str(self.destination), nested=False)
        store.discard()
        for invalid in (dict(enabled=1), dict(nested="yes"), dict(source="relative")):
            with self.assertRaises(OSError):
                store.save_organizer(**invalid)
        reopened = Store(prefs, journal, set)
        self.assertTrue(reopened.organizer["enabled"])
        self.assertTrue(reopened.local["screenshots"]["legacy"])
        self.assertEqual(prefs.read_text(), "{}")
