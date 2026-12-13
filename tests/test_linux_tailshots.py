"""Exercise the Linux watcher with only disposable files and a fake Tailscale CLI."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


APP = Path(__file__).resolve().parents[1] / "App"
sys.path.insert(0, str(APP))
if sys.platform == "linux":
    import linux_tailshots as shots


@unittest.skipUnless(sys.platform == "linux", "Linux screenshot watcher")
class LinuxTailShotsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.folder = self.base / "Démo [captures]"
        self.folder.mkdir()
        self.capture = self.folder / 'Episode "α" [0-12-34.567].png'
        self.journal = self.base / "changes.json"
        self.preferences = self.base / "prefs.json"
        self.settings = {"host": "fixture.invalid", "folder": str(self.folder), "delete_after_sending": False}
        self.save()
        self.deletions = Mock()
        self.watcher = shots.Watcher(self.journal, self.preferences, self.settings["host"], str(self.folder),
                                     False, self.deletions)
        # Even on a computer with Tailscale, no test can reach the real executable.
        self.watcher.tailscale = str(self.base / "tailscale")
        for name in ("report", "stopped"):
            context = patch.object(shots, name, return_value=False)
            setattr(self, name, context.start())
            self.addCleanup(context.stop)

    def save(self):
        self.journal.write_text(json.dumps({"screenshots": self.settings}))

    def test_typed_home_folder_matches_browsed_folder(self):
        from screenshots import watch_settings

        host = self.settings["host"]
        with patch.dict(os.environ, HOME=str(self.base)):
            self.assertEqual(watch_settings(host, "~/" + self.folder.name), (host, str(self.folder)))
            self.assertEqual(watch_settings(host, ""), (host, ""))
            for invalid in ("relative/path", "~someone/Pictures", "~/bad\x00path"):
                with self.assertRaises(ValueError):
                    watch_settings(host, invalid)

    def test_default_quoted_legacy_and_duplicate_directory_aliases(self):
        self.preferences.write_text("{}")
        self.assertEqual(shots.screenshot_folder(self.preferences), Path.home() / "Pictures")
        entries = [{"key": "screenshot-dir", "value": str(self.base)},
                   {"key": "screenshot-directory", "value": f'"{self.folder}"'},
                   {"key": "screenshot-dir", "value": str(self.base / "missing")}]
        for prefs in ({"mpv_config_entries": json.dumps(entries)},
                      {"mpv_config_text": "\n".join(i["key"] + "=" + i["value"] for i in entries)}):
            self.preferences.write_text(json.dumps(prefs))
            self.assertEqual(shots.screenshot_folder(self.preferences), self.folder)
        self.preferences.write_text(json.dumps({"mpv_config_text": "screenshot-dir=relative"}))
        with self.assertRaises(ValueError):
            shots.screenshot_folder(self.preferences)

    def test_stale_or_invalid_journal_fails_closed(self):
        self.assertFalse(self.watcher.check_settings())
        for key, value in (("host", "another.invalid"), ("folder", ""), ("delete_after_sending", "false"),
                           ("delete_after_sending", 1)):
            with self.subTest(key=key, value=value), patch.dict(self.settings, {key: value}):
                self.save()
                with self.assertRaises(ValueError):
                    self.watcher.check_settings()

    def test_missing_tailscale_explains_dry_run(self):
        self.watcher.tailscale = None
        self.assertEqual(self.watcher.run(), 1)
        self.assertIn("Dry run", self.report.call_args.args[0])

    def test_only_new_stable_regular_files_and_no_remount_backlog(self):
        self.capture.write_bytes(b"old")
        with patch.object(self.watcher, "transfer") as send:
            self.watcher.scan()
            self.folder.rename(self.base / "old folder")
            self.folder.mkdir()
            returned = self.folder / "Backlog [11-00-00.000].avif"
            returned.write_bytes(b"backlog")
            self.watcher.scan()
            self.capture.write_bytes(b"reused")
            new = self.folder / "New [1-00-00.000].JPEG"
            new.write_bytes(b"")
            (self.folder / "Link [1-00-00.100].webp").symlink_to(new)
            (self.folder / "Hardlink [1-00-00.100].webp").hardlink_to(returned)
            (self.folder / "Invalid [1-60-00.100].webp").write_bytes(b"test")
            (self.folder / "mpv-shot0001.png").write_bytes(b"ignored")
            self.watcher.scan()
            self.watcher.scan()
            new.write_bytes(b"screenshot")
            self.watcher.scan()
            send.assert_not_called()
            self.watcher.scan()
            self.watcher.scan()
            send.assert_called_once()
            self.assertEqual(send.call_args.args[1], new.name)

    def test_disappearing_file_does_not_reset_other_pending_screenshots(self):
        vanished = self.folder / "Temporary [0-12-35.678].png"
        scandir = os.scandir

        @contextmanager
        def concurrent_removal(folder):
            with scandir(folder) as entries:
                listed = list(entries)
                vanished.unlink()
                yield listed

        with patch.object(self.watcher, "transfer") as send:
            self.watcher.scan()
            self.capture.write_bytes(b"new")
            self.watcher.scan()
            vanished.write_bytes(b"temporary")
            with patch.object(shots.os, "scandir", concurrent_removal):
                self.watcher.scan()
            send.assert_called_once()
            self.assertEqual(send.call_args.args[1], self.capture.name)
            vanished.write_bytes(b"reused")
            self.watcher.scan()
            self.watcher.scan()
            send.assert_called_once()
            self.assertFalse(self.watcher.pending)

    def test_cli_receives_original_name_and_stable_snapshot_then_schedules_deletion(self):
        self.settings["delete_after_sending"] = True
        self.save()
        cli = Path(self.watcher.tailscale)
        cli.write_text(
            "#!/bin/sh\n"
            'printf "%s\\n" "$@" > "$0.args"\n'
            'cat > "$0.snapshot"\n'
        )
        cli.chmod(0o700)
        self.watcher.scan()
        self.capture.write_bytes(b"demo")
        self.watcher.scan()
        self.watcher.scan()
        self.assertEqual(cli.with_suffix(".snapshot").read_bytes(), b"demo")
        self.assertEqual(cli.with_suffix(".args").read_text().splitlines(),
                         ["file", "cp", "--update-interval=0", "--name=" + self.capture.name,
                          "-", "fixture.invalid:"])
        self.deletions.submit.assert_called_once()
        task, deadline, *args = self.deletions.submit.call_args.args
        self.assertTrue(self.capture.exists())
        with patch.object(shots.time, "sleep") as sleep:
            task(deadline, *args)
            self.assertAlmostEqual(sleep.call_args.args[0], 5, delta=.5)
        self.assertFalse(self.capture.exists())
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_deletion_requires_opt_in_before_and_after_transfer(self):
        def toggle_during_send(*args, **kwargs):
            self.settings["delete_after_sending"] = not self.settings["delete_after_sending"]
            self.save()

        self.watcher.scan()
        with patch.object(shots.subprocess, "run", side_effect=toggle_during_send) as send:
            for path in (self.capture, self.folder / "Next [0-12-36.567].png"):
                path.write_bytes(b"demo")
                self.watcher.scan()
                self.watcher.scan()
                self.deletions.submit.assert_not_called()
                self.assertTrue(path.exists())
            self.assertEqual(send.call_count, 2)

    def test_timeout_and_modified_retry_are_not_sent_again(self):
        self.watcher.scan()
        with patch.object(shots.subprocess, "run") as run:
            run.side_effect = [subprocess.TimeoutExpired("fixture", 60), subprocess.CalledProcessError(1, "fixture")]
            self.capture.write_bytes(b"demo")
            self.watcher.scan()
            self.watcher.scan()
            self.assertNotIn(self.capture.name, self.watcher.pending)
            retry = self.folder / "Retry [0-00-01.000].jxl"
            retry.write_bytes(b"retry")
            self.watcher.scan()
            self.watcher.scan()
            self.assertGreater(self.watcher.pending[retry.name][1], 0)
            retry.write_bytes(b"changed")
            self.watcher.scan()
            self.assertFalse(self.watcher.pending)
            self.assertEqual(run.call_count, 2)
            self.assertTrue(retry.exists() and self.capture.exists())
            self.deletions.submit.assert_not_called()

    def test_delayed_deletion_rejects_changed_hardlinked_and_swapped_entries(self):
        self.capture.write_bytes(b"demo")
        digest = hashlib.sha256(b"demo").digest()
        original = shots.signature(self.capture.stat())
        self.capture.write_bytes(b"edit")
        os.utime(self.capture, ns=(original[3], original[3]))
        shots.delete_after_send(0, self.folder, self.capture.name, original, digest)
        self.assertEqual(self.capture.read_bytes(), b"edit")
        self.capture.write_bytes(b"demo")
        original = shots.signature(self.capture.stat())
        linked = self.folder / "another"
        linked.hardlink_to(self.capture)
        shots.delete_after_send(0, self.folder, self.capture.name, original, digest)
        self.assertTrue(self.capture.exists())
        linked.unlink()
        original = shots.signature(self.capture.stat())
        rename = os.rename

        def swap(*args, **kwargs):
            rename(self.capture, linked)
            self.capture.write_bytes(b"replacement")
            rename(*args, **kwargs)

        with patch.object(shots.os, "rename", side_effect=swap):
            shots.delete_after_send(0, self.folder, self.capture.name, original, digest)
        self.assertEqual(self.capture.read_bytes(), b"replacement")
        self.assertEqual(linked.read_bytes(), b"demo")
        self.assertEqual(set(self.folder.iterdir()), {self.capture, linked})
