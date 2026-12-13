"""Linux TailShots worker. A closed parent input pipe ends the session."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time

from presets import option_lines, read_json, read_mpv
from settings_validation import validate_local


SCREENSHOT = re.compile(r"[^\x00-\x1f]+ \[[0-9]+-[0-5][0-9]-[0-5][0-9]\.[0-9]{3}\]\.(jpe?g|png|webp|jxl|avif)",
                        re.I | re.ASCII)
RETRY = 15


def report(message):
    print("TailShots: " + message, flush=True)


def stopped(timeout=0):
    return bool(select.select([sys.stdin], [], [], timeout)[0])


def screenshot_folder(preferences):
    active = read_mpv(preferences.read_bytes())["active"]
    folder = "~/Pictures"  # Plezy's explicit desktop default, including on Linux.
    for option, value in option_lines(active).items():
        if option in ("screenshot-dir", "screenshot-directory"):
            folder = value
    if folder.startswith("~/"):
        return Path(folder).expanduser()
    if not Path(folder).is_absolute():
        # A relative path depends on the player's actual working directory.
        raise ValueError("Choose a screenshot folder with Browse.")
    return Path(folder)


def identity(info):
    return info.st_dev, info.st_ino


def signature(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
        return None
    return (*identity(info), info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@contextmanager
def directory(path, parent=None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def fingerprint(folder, name, expected, copy=None):
    # Never ask Taildrop to open a pathname that may have been replaced.
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    with os.fdopen(fd, "rb") as source:
        before = signature(os.fstat(fd))
        if before != expected:
            return None
        digest = hashlib.sha256()
        while chunk := source.read(256 * 1024):
            digest.update(chunk)
            if copy is not None:
                copy.write(chunk)
        if signature(os.fstat(fd)) == before:
            return digest.digest()
    return None


def remove_verified(folder, name, sent, digest):
    # Linux has no unlink-by-open-handle. Atomically move the entry into
    # private storage on the same volume, then verify what actually moved.
    if signature(os.stat(name, dir_fd=folder, follow_symlinks=False)) != sent:
        return False
    staging = ".tailshots-" + secrets.token_hex(12)
    os.mkdir(staging, 0o700, dir_fd=folder)
    try:
        with directory(staging, folder) as private:
            os.rename(name, name, src_dir_fd=folder, dst_dir_fd=private)
            try:
                current = signature(os.stat(name, dir_fd=private, follow_symlinks=False))
                # Rename can change ctime. The inode, mtime, size and hash must match.
                if current and current[:-1] == sent[:-1] and fingerprint(private, name, current) == digest:
                    os.unlink(name, dir_fd=private)
                    return True
            except OSError:
                pass
            # Restore without overwriting anything created in the meantime.
            os.link(name, name, src_dir_fd=private, dst_dir_fd=folder, follow_symlinks=False)
            os.unlink(name, dir_fd=private)
            return False
    finally:
        try:
            os.rmdir(staging, dir_fd=folder)
        except OSError:
            report(f"Check the hidden recovery folder {staging} inside your screenshot folder.")


def delete_after_send(deadline, path, name, sent, digest):
    time.sleep(max(0, deadline - time.monotonic()))
    try:
        with directory(path) as folder:
            if remove_verified(folder, name, sent, digest):
                report("Deleted local screenshot after successful transfer.")
                return
    except OSError:
        pass
    report("Kept screenshot. The file changed or could not be verified or removed.")


class Watcher:
    def __init__(self, journal, preferences, host, folder, dry, deletions):
        self.journal, self.host, self.folder = journal, host, folder
        self.path = Path(folder) if folder else screenshot_folder(preferences)
        if not self.path.is_absolute() or self.path.is_symlink() or self.path.is_file():
            raise ValueError("Select the actual screenshot directory.")
        self.dry, self.deletions = dry, deletions
        self.tailscale = None if dry else shutil.which("tailscale")
        self.known = set()
        self.pending = {}
        self.baseline = None

    def check_settings(self):
        try:
            local = read_json(self.journal.read_bytes())
            validate_local(local)
            settings = local.get("screenshots", {})
            if settings.get("host") == self.host and settings.get("folder") == self.folder:
                return settings.get("delete_after_sending") is True
        except (OSError, ValueError):
            pass
        raise ValueError("Check TailShots settings.")

    def transfer(self, folder, name, sent):
        if self.dry:
            if fingerprint(folder, name, sent) is not None:
                report(f"Would send '{name}'.")
            return
        delete_enabled = self.check_settings()
        # A private, unnamed snapshot isolates the transfer from concurrent
        # writes. Pass it as stdin and keep the original name on the receiver.
        with tempfile.TemporaryFile() as snapshot:
            digest = fingerprint(folder, name, sent, snapshot)
            if digest is None or stopped():
                return
            snapshot.seek(0)
            subprocess.run([self.tailscale, "file", "cp", "--update-interval=0", "--name=" + name,
                            "-", self.host + ":"], stdin=snapshot, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=60, check=True)
        report("Screenshot sent.")
        # Turning deletion on during a transfer applies to future transfers.
        if self.check_settings() and delete_enabled:
            self.deletions.submit(delete_after_send, time.monotonic() + 5, self.path, name, sent, digest)

    def scan(self):
        with directory(self.path) as folder:
            with os.scandir(folder) as entries:
                names = [item.name for item in entries if SCREENSHOT.fullmatch(item.name)]
            location = identity(os.fstat(folder))
            if self.baseline != location:
                self.baseline = location
                self.known.update(names)
                self.pending.clear()
                mode = "Dry run only." if self.dry else "Sending enabled."
                report(f"Watching for new screenshots. {mode}")
                report(f"Skipped {len(names)} existing screenshot(s). Use Stop watching to finish.")
                report("Looking for names like Episode [0-12-34.567].png. See TailShots in the manual.")
                return
            for name in self.pending.keys() - names:
                self.pending.pop(name)
            for name in names:
                if name in self.known and name not in self.pending:
                    continue
                if stopped():
                    break
                try:
                    current = signature(os.stat(name, dir_fd=folder, follow_symlinks=False))
                except FileNotFoundError:
                    # A concurrent deletion is not a disconnect. Retire this name
                    # without dropping unrelated captures waiting for a stable size.
                    self.known.add(name)
                    self.pending.pop(name, None)
                    continue
                if name not in self.known:
                    self.known.add(name)
                    if current:
                        self.pending[name] = (current, 0)
                    continue
                previous, retry = self.pending[name]
                if not current or current[:2] != previous[:2] or (retry and current != previous):
                    del self.pending[name]
                    report("Skipped a reused filename. Kept for manual handling.")
                elif current != previous:
                    self.pending[name] = (current, 0)
                elif current[2] and time.monotonic() >= retry:
                    del self.pending[name]
                    try:
                        self.transfer(folder, name, current)
                    except subprocess.TimeoutExpired:
                        report("Transfer timed out. File kept. Check delivery before trying again manually.")
                    except (OSError, subprocess.CalledProcessError):
                        self.pending[name] = (current, time.monotonic() + RETRY)
                        action = "Cannot read the screenshot." if self.dry else "Transfer failed. Check Tailscale."
                        report(f"{action} Check file access. Retrying in {RETRY} seconds.")

    def run(self):
        self.check_settings()
        if not self.dry and not self.tailscale:
            report("Tailscale was not found. Install the Tailscale CLI or use Dry run.")
            return 1
        while not stopped():
            try:
                self.scan()
                delay = 1
            except OSError:
                self.baseline = None  # A reconnected drive may contain unrelated files.
                delay = RETRY
                report(f"Waiting for folder access. Retrying in {delay} seconds.")
            if stopped(delay):
                break
        return 0


def main():
    try:
        journal, preferences, host, folder = json.loads(os.environ.pop("JAM_TAILSHOTS"))
        if sys.argv[1:] not in (["-DryRun"], ["-Send"]):
            raise ValueError("Choose a watcher mode.")
        dry = sys.argv[1:] == ["-DryRun"]
        with socket.socket(socket.AF_UNIX) as lock:
            try:
                # An abstract socket has no filesystem entry to clean up after a crash.
                lock.bind(f"\0jam-plezy-tailshots-{os.getuid()}-{dry}")
            except OSError:
                report("Could not start another screenshot watcher. Check for a running copy.")
                return 1
            with ThreadPoolExecutor(max_workers=1) as deletions:
                return Watcher(Path(journal), Path(preferences), host, folder, dry, deletions).run()
    except (KeyError, OSError, ValueError):
        report("Check the saved settings and use Browse to select the actual screenshot folder.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
