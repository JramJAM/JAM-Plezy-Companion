"""Exercise the Git safeguards with synthetic settings and a local-only remote."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


GUARD = Path(__file__).resolve().with_name("git_privacy.py")


class GitPrivacyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.repo = root / "working copy"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(APPDATA=str(root), LOCALAPPDATA=str(root), GIT_ALLOW_PROTOCOL="file",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(root / "empty-config"))

        self.device = "fixture-receiver.invalid"
        self.preset = {"name": "Fixture playback choice", "text": "contrast=17\r\nsaturation=-19\nhue=7"}
        self.queued = {"name": "Fixture queued choice", "text": "hue=-11\nbrightness=16"}
        self.previous = {"name": "Fixture previous choice", "text": "gamma=-21\nhue=18"}
        self.preferences = root / "com.edde746" / "Plezy" / "shared_preferences.json"
        self.preferences.parent.mkdir(parents=True)
        self.preferences.write_text(json.dumps({"mpv_config_presets": json.dumps([self.preset])}))
        journal = root / "Plezy MPV Preset Editor" / "changes.json"
        journal.parent.mkdir()
        journal.write_text(json.dumps({"screenshots": {"host": self.device},
                                       "pending": {"after": {"presets": [self.queued]}}}))
        journal.with_name("previous-mpv-settings.json").write_text(
            json.dumps({"mpv_config_presets": json.dumps([self.previous])}))

        self.git("init", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("init", "--bare", "-b", "main", str(root / "remote.git"))
        self.git("remote", "add", "origin", str(root / "remote.git"))
        (self.repo / ".gitignore").write_bytes((GUARD.parents[1] / ".gitignore").read_bytes())
        self.git("add", ".gitignore")
        self.git("commit", "-m", "Initial snapshot")
        subprocess.run([sys.executable, "-I", "-B", GUARD, "--install"],
                       cwd=self.repo, env=self.env, check=True)

    def git(self, *args, blocked=False):
        result = subprocess.run(["git", *args], cwd=self.repo, env=self.env, capture_output=True,
                                text=True, encoding="utf-8", errors="replace")
        output = result.stdout + result.stderr
        if blocked:
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn("Git blocked", output)
            for secret in (self.device, self.preset["name"], self.queued["name"], self.previous["name"],
                           *self.preset["text"].splitlines()):
                self.assertNotIn(secret.casefold(), output.casefold())
        else:
            self.assertEqual(result.returncode, 0, output)
        return result.stdout.strip()

    def test_ignored_exports_and_renamed_settings(self):
        ignored = ["shared_preferences.json", "App/changes.json.bak", "previous-mpv-settings.json",
                   "copy/renamed.json", "mpv.conf", "App/modern-color-schemes.json.old"]
        result = self.git("check-ignore", "--no-index", *ignored, "App/modern-color-schemes.json")
        self.assertEqual(result.splitlines(), ignored)
        self.env.update(APPDATA=str(self.repo), LOCALAPPDATA=str(self.repo))
        (self.repo / "notes.txt").write_text(self.preferences.read_text())
        self.git("add", "notes.txt")
        self.git("commit", "-m", "Add notes", blocked=True)

    def test_staged_copies_and_commit_message(self):
        for path, text in (("changes.json", "{}"), ("copy.txt", self.preferences.read_text()),
                           ("notes.md", self.device.upper()), ("notes.md", self.preset["text"]),
                           ("notes.md", json.dumps(json.dumps(self.preset["text"]))),
                           ("notes.md", self.queued["name"]), ("notes.md", self.previous["name"])):
            with self.subTest(path=path):
                (self.repo / path).write_bytes(text.encode())
                self.git("add", "-f", path)
                self.git("commit", "-m", "Add notes", blocked=True)
                self.git("restore", "--staged", "--", path)
        self.git("commit", "--allow-empty", "-m", self.preset["name"], blocked=True)

    def test_push_checks_tags_and_intermediate_commits(self):
        notes = self.repo / "notes.md"
        notes.write_text("Ordinary project notes")
        self.git("add", "notes.md")
        self.git("commit", "-m", "Add notes")
        self.git("push", "origin", "main")
        baseline = self.git("ls-remote", "origin")
        self.git("tag", "-a", "sample", "-m", self.device)
        self.git("push", "origin", "refs/tags/sample", blocked=True)
        notes.write_text(self.device)
        self.git("commit", "--no-verify", "-am", "Add detail")
        notes.write_text("Ordinary project notes")
        self.git("commit", "--no-verify", "-am", "Remove detail")
        self.git("push", "origin", "main", blocked=True)
        self.assertEqual(self.git("ls-remote", "origin"), baseline)


if __name__ == "__main__":
    unittest.main()
