"""Exercise copy safety with disposable images and folders."""

from base64 import b64decode
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from capture_files import file_capture


PNG = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAAXNSR0IArs4c6QAAAARnQU1BAACxjwv8"
                "YQUAAAAJcEhZcwAADsMAAA7DAcdvqGQAAAALSURBVBhXY2AAAgAABQABqtXIUQAAAABJRU5ErkJggg==")
SHOW = ("playing", "key", "Café: Spring", 0, 7)


class CaptureFileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "mpv-shot0001.png"
        self.source.write_bytes(PNG)
        self.destination = self.root / "Organized"
        self.destination.mkdir()

    def save(self, context=SHOW, nested=True):
        return file_capture(self.source, self.destination, context, nested, self.source.lstat())

    def test_new_copy_without_overwriting_any_names(self):
        folder = self.destination / "Café_ Spring" / "Season 00" / "Episode 07"
        folder.mkdir(parents=True)
        existing = folder / self.source.name
        existing.write_bytes(b"unrelated")
        self.assertEqual(self.save(), folder / "mpv-shot0001 (2).png")
        self.assertEqual(self.save(), folder / "mpv-shot0001 (3).png")
        self.assertEqual(existing.read_bytes(), b"unrelated")
        self.assertEqual(self.source.read_bytes(), PNG)
        self.source.write_bytes(b"changed")
        self.assertEqual((folder / "mpv-shot0001 (2).png").read_bytes(), PNG)
        self.assertEqual(list(folder.glob("*.tmp")), [])

    def test_fallback_paths_and_portable_names(self):
        self.assertEqual(self.save(None).parent, self.destination / "Unsorted")
        self.assertEqual(self.save(nested=False).parent, self.destination / "Café_ Spring")
        for title, expected in [("..", "Unsorted"), ("Unsorted", "_Unsorted"), ("NUL.txt", "_NUL.txt"),
                                ("../Top\\Name. ", "_Top_Name"), ("界" * 200, "界" * 40)]:
            with self.subTest(title=title):
                filed = self.save(("playing", "key", title, 1, None))
                self.assertEqual(filed.parent, self.destination / expected)

    def test_require_matching_container_boundaries(self):
        jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00\x60\x00\x60\x00\x00\xff\xd9"
        webp = b"RIFF\x10\x00\x00\x00WEBPVP8L\x04\x00\x00\x00test"
        for extension, data in [(".png", PNG), (".jpg", jpeg), (".JPEG", jpeg), (".webp", webp)]:
            with self.subTest(extension=extension):
                self.source = self.source.with_suffix(extension)
                for partial in [b"", b"wrong image", data[:-1], data + b"trailing data"]:
                    self.source.write_bytes(partial)
                    with self.assertRaises(ValueError):
                        self.save(None)
                self.source.write_bytes(data)
                self.assertEqual(self.save(None).read_bytes(), data)

    def test_source_replaced_after_observation(self):
        observed = self.source.lstat()
        replacement = self.root / "replacement.png"
        replacement.write_bytes(PNG)
        os.utime(replacement, ns=(observed.st_atime_ns, observed.st_mtime_ns))
        replacement.replace(self.source)
        with self.assertRaises(ValueError):
            file_capture(self.source, self.destination, None, False, observed)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_in_progress_and_failed_writes_do_not_publish_or_leave_debris(self):
        with patch("capture_files.os.fsync", side_effect=OSError("full")), self.assertRaises(OSError):
            self.save(None)
        self.assertEqual(self.source.read_bytes(), PNG)
        with patch("capture_files.os.fsync", side_effect=lambda _: self.source.write_bytes(PNG + b"more")):
            with self.assertRaises(ValueError):
                self.save(None)
        self.assertEqual(list((self.destination / "Unsorted").iterdir()), [])

    def test_do_not_follow_redirected_paths(self):
        outside = self.root / "Outside"
        outside.mkdir()
        try:
            (self.destination / "Café_ Spring").symlink_to(outside, target_is_directory=True)
        except OSError as error:
            if os.name == "nt" and error.winerror == 1314:
                self.skipTest("Windows symlink privilege unavailable")
            raise
        with self.assertRaises(ValueError):
            self.save()
        self.assertEqual(list(outside.iterdir()), [])
        original = self.source.rename(outside / self.source.name)
        self.source.symlink_to(original)
        with self.assertRaises(ValueError):
            self.save(None)
        self.assertEqual(original.read_bytes(), PNG)

    def test_hard_link_is_not_a_new_capture(self):
        os.link(self.source, self.root / "original.png")
        with self.assertRaises(ValueError):
            self.save(None)

    @unittest.skipIf(os.name == "nt", "Windows locks open staging files")
    def test_do_not_publish_or_remove_a_replaced_staging_file(self):
        folder = self.destination / "Unsorted"

        def replace_folder(_):
            staged = next(folder.glob("*.tmp"))
            folder.rename(self.root / "moved")
            folder.mkdir()
            staged.write_bytes(b"unrelated")

        with patch("capture_files.os.fsync", side_effect=replace_folder), self.assertRaises(ValueError):
            self.save(None)
        self.assertEqual([p.read_bytes() for p in folder.iterdir()], [b"unrelated"])
        self.assertEqual(self.source.read_bytes(), PNG)


if __name__ == "__main__":
    unittest.main()
