"""Exercise TailShots in disposable profiles. Never start Plezy or transfer a file."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import Mock, patch
import uuid

APP = Path(__file__).resolve().parents[1] / "App"
sys.path.insert(0, str(APP))
from editor import Editor
from presets import Store
from screenshots import Screenshots, watch_settings


class WatcherTests(unittest.TestCase):
    def test_reject_invalid_destinations_and_paths(self):
        host = f"{uuid.uuid4().hex}.invalid"
        self.assertEqual(watch_settings(host.upper() + ":", ""), (host, ""))
        for invalid in ("", "a b", "-a", "b-", "c..d", "a" * 64):
            with self.assertRaises(ValueError):
                watch_settings(invalid, "")
        invalid_paths = ["relative", str(APP / "bad\x00path")]
        if os.name == "nt":
            invalid_paths.append(str(APP / "invalid?path"))
        else:
            folder = str(APP / "valid?path")
            self.assertEqual(watch_settings(host, folder), (host, folder))
        for folder in invalid_paths:
            with self.assertRaises(ValueError):
                watch_settings(host, folder)

    def test_hung_watcher_is_reaped(self):
        process = Mock()
        process.wait.side_effect = [subprocess.TimeoutExpired("watcher", 75), 1]
        Screenshots.wait_for_exit(process)
        process.kill.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell watcher")
    def test_watcher_uses_the_same_directory_alias_order_as_live_playback(self):
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefs = root / "com.edde746" / "Plezy" / "shared_preferences.json"
            prefs.parent.mkdir(parents=True)
            expected = root / "expected"
            expected.mkdir()
            (expected / "Fixture [0-12-34.567].png").write_bytes(b"demo")
            entries = [{"key": "screenshot-dir", "value": str(root)},
                       {"key": "screenshot-directory", "value": str(expected)},
                       {"key": "screenshot-dir", "value": str(root / "missing")}]
            args = [str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                    str(APP / "Watch-PlezyScreenshots.ps1"), "-Device", "demo.invalid", "-DryRun"]
            for settings in ({"mpv_config_entries": json.dumps(entries)},
                             {"mpv_config_text": "\n".join(i["key"] + "=" + i["value"] for i in entries)}):
                prefs.write_text(json.dumps(settings))
                with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      env={**os.environ, "APPDATA": tmp, "USERPROFILE": tmp},
                                      creationflags=subprocess.CREATE_NO_WINDOW) as watcher:
                    try:
                        time.sleep(2)
                        output, _ = watcher.communicate(timeout=8)
                    finally:
                        if watcher.poll() is None:
                            watcher.kill()
                            watcher.wait(timeout=5)
                    self.assertEqual(watcher.returncode, 0)
                    self.assertIn(b"Skipped 1 existing", output)

    @unittest.skipUnless(os.name == "nt", "Windows file handle deletion")
    def test_scheduled_deletion_requires_boolean_and_unchanged_file(self):
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        script = r"""
            $ErrorActionPreference = 'Stop'
            Add-Type -LiteralPath $env:DELETION_SOURCE
            $tasks = @()
            $setting = ('{"flag":true}' | ConvertFrom-Json).flag
            foreach ($name in 'sent', 'changed', 'replaced', 'sameLength') {
                $path = Join-Path $PWD $name
                [IO.File]::WriteAllText($path, 'demo')
                $stream = [IO.File]::Open($path, 'Open', 'Read', 'Read')
                try {
                    $handle = $stream.SafeFileHandle
                    foreach ($value in @('false', 'true', 1, $false, $null)) {
                        if ([TailShotsDeletion]::AfterSend($path, $handle, $value)) { throw 'Invalid opt-in' }
                    }
                    $task = [TailShotsDeletion]::AfterSend($path, $handle, $setting)
                    if (-not $task -or $task.IsCompleted) { throw 'Expected a pending deletion' }
                    $tasks += $task
                }
                finally { $stream.Dispose() }
                if ($name -eq 'changed') { [IO.File]::AppendAllText($path, ' changed') }
                if ($name -eq 'sameLength') {
                    $written = [IO.File]::GetLastWriteTimeUtc($path)
                    [IO.File]::WriteAllText($path, 'edit')
                    [IO.File]::SetLastWriteTimeUtc($path, $written)
                }
                if ($name -eq 'replaced') {
                    [IO.File]::Move($path, ($path + '.old'))
                    [IO.File]::WriteAllText($path, 'demo')
                }
            }
            foreach ($task in $tasks) { $task.GetAwaiter().GetResult() }
        """
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [shell, "-NoProfile", "-NonInteractive", "-Command", script],
                cwd=tmp, capture_output=True, text=True, errors="replace",
                env={**os.environ, "DELETION_SOURCE": str(APP / "TailShotsDeletion.cs")},
                timeout=25, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((Path(tmp) / "sent").exists(), result.stdout)
            self.assertEqual((Path(tmp) / "sameLength").read_text(), "edit")
            self.assertEqual((Path(tmp) / "changed").read_text(), "demo changed")
            self.assertEqual((Path(tmp) / "replaced").read_text(), "demo")
            self.assertEqual((Path(tmp) / "replaced.old").read_text(), "demo")
        self.assertFalse(Path(tmp).exists())


class TailShotsTests(unittest.TestCase):
    def create_fixture(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        prefs = self.base / "prefs.json"
        prefs.write_text("{}")
        self.journal = self.base / "changes.json"
        root = tk.Tk()
        root.withdraw()
        self.app = Editor(root, Store(prefs, self.journal, set), prefs.with_name("unused.exe"), fixture=True)
        self.shots = self.app.screenshots
        self.addCleanup(self.close_fixture)
        self.shots.host.set(f"{uuid.uuid4().hex}.invalid")

    def close_fixture(self):
        process = self.shots.process
        self.app.close()
        self.app.pool.shutdown(wait=True)
        if process:
            process.wait(timeout=10)

    def wait_for(self, condition, timeout=10):
        until = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > until:
                self.fail(self.shots.log.get("1.0", "end") or self.shots.status.cget("text"))
            self.app.root.update()
            time.sleep(.03)

    def test_cancel_or_failed_save_does_not_enable_deletion(self):
        self.create_fixture()
        with patch("screenshots.theme_dialogs.askyesno", return_value=False):
            self.shots.delete_after.set(True)
            self.shots.save_deletion()
        self.assertFalse(self.shots.delete_after.get())
        with patch("screenshots.theme_dialogs.askyesno", return_value=True):
            with patch.object(self.app.store, "configure_screenshot_deletion", side_effect=PermissionError):
                self.shots.delete_after.set(True)
                self.shots.save_deletion()
            self.assertFalse(self.shots.delete_after.get())
            self.shots.delete_after.set(True)
            self.shots.save_deletion()
            self.app.store.reload()
            self.assertIs(self.app.store.local["screenshots"]["delete_after_sending"], True)

    def test_watcher_refuses_stale_fields_or_external_journal_change(self):
        self.create_fixture()
        self.shots.folder.set(str(self.base))
        self.assertTrue(self.shots.save_settings())
        saved = self.shots.host.get()
        with patch("screenshots.subprocess.Popen") as spawn:
            self.shots.host.set("other.invalid")
            self.shots.start_watching(automatic=True)
            self.shots.host.set(saved)
            self.shots.delete_after.set(True)
            self.shots.start_watching()
            self.shots.delete_after.set(False)
            self.journal.write_text("{}")
            self.shots.start_watching(automatic=True)
            spawn.assert_not_called()

    def test_fixture_rejects_live_folders_even_on_auto_start(self):
        self.create_fixture()
        with patch("screenshots.subprocess.Popen") as spawn:
            for folder in ("", str(self.base.parent), str(self.base / "..")):
                self.shots.folder.set(folder)
                self.assertTrue(self.shots.save_settings())
                self.shots.start_watching(automatic=True)
            spawn.assert_not_called()

    def test_dry_run_ignores_backlog_and_stops_cleanly(self):
        self.create_fixture()
        shots = self.shots
        folder = self.base / "Démo [captures]"
        folder.mkdir()
        shots.folder.set(str(folder))
        old = folder / "Prior [0-12-34.567].png"
        old.write_bytes(b"demo")
        shots.start_watching()
        process = shots.process
        self.assertIsNotNone(process)
        self.assertIn("-DryRun", process.args)
        self.wait_for(lambda: "Watching" in shots.status.cget("text"))
        shots.start_watching()
        self.assertIs(shots.process, process)
        new = folder / "New [0-12-36.567].png"
        new.write_bytes(b"demo")
        (folder / "ignored.png").write_bytes(b"demo")
        self.wait_for(lambda: "Would send" in shots.log.get("1.0", "end"))
        shots.stop_watching()
        self.wait_for(lambda: shots.process is None)
        self.assertEqual(process.returncode, 0)
        self.assertEqual(shots.status.cget("text"), "Stopped")
        log = shots.log.get("1.0", "end")
        self.assertIn(new.name, log)
        self.assertNotIn(old.name, log)
        self.assertNotIn("ignored.png", log)
        self.assertNotIn(shots.host.get(), log)
        self.assertNotIn(str(folder), log)
        self.assertTrue(new.exists())
        self.assertTrue(old.exists())
        shots.folder.set(str(self.base / "missing"))
        shots.start_watching()
        self.wait_for(lambda: "Waiting" in shots.status.cget("text"))
        shots.stop_watching()
        self.wait_for(lambda: shots.process is None)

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
                    if os.name == "nt":
                        self.assertEqual(args[args.index("-Device") + 1], host)
                    else:
                        self.assertIn("-Send", args)
                        self.assertNotIn(host, args)
                        values = json.loads(spawn.call_args.kwargs["env"]["JAM_TAILSHOTS"])
                        self.assertEqual(values, [str(journal), str(prefs), host, ""])
            finally:
                app.close()
                app.pool.shutdown(wait=True)
