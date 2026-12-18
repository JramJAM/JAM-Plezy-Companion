"""Non-recursive polling for new MPV screenshots. All filesystem work runs off Tk."""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
from threading import Event
import time

from capture_files import file_capture


DEFAULT_TEMPLATE = "mpv-shot%n"
EXTENSIONS = r"\.(?:jpe?g|png|webp)"
TOKENS = {
    "%{media-title}": r".+", "%F": r".+", "%f": r".+",
    "%wH": r"[0-9]{2,}", "%wM": r"[0-5][0-9]", "%wS": r"[0-5][0-9]", "%wT": r"[0-9]{3}",
    "%n": r"[0-9]{4,}", "%04n": r"[0-9]{4,}",
}


def capture_pattern(template):
    """Support numbered shots or media names with full timestamps, never a bare wildcard."""
    if len(template) > 255 or "/" in template or "\\" in template:
        return None
    parts = re.split(r"(%\{media-title\}|%[Ff]|%w[HMST]|%04n|%n)", template)
    tokens = parts[1::2]
    if any("%" in part for part in parts[::2]) or len(tokens) != len(set(tokens)):
        return None
    if sum(token in tokens for token in ("%{media-title}", "%F", "%f")) > 1:
        return None
    numbered = ("%n" in tokens or "%04n" in tokens) and any(c.isalpha() for c in parts[0])
    timed = all(key in tokens for key in ("%wH", "%wM", "%wS", "%wT"))
    if not numbered and not timed:
        return None
    pattern = "".join(TOKENS[part] if i % 2 else re.escape(part) for i, part in enumerate(parts))
    return re.compile(pattern + EXTENSIONS, re.IGNORECASE)


@dataclass
class Candidate:
    info: os.stat_result | None
    context: tuple | None
    changed: float
    attempts: int = 0


class Watcher:
    """One watch session. Never backfill files on startup or after a directory swap."""

    def __init__(self, source, destination, nested, identify):
        self.source, self.destination = Path(source), Path(destination)
        self.nested, self.identify = nested, identify
        self.stopped = Event()
        self.pending = {}
        self.previous = None
        self.last = "Waiting for a new screenshot."
        self.count = 0

    def start(self):
        if not self.source.is_absolute() or not self.destination.is_absolute():
            raise ValueError("Choose both folders using full paths.")
        source, destination = (folder.resolve(strict=True) for folder in (self.source, self.destination))
        if not source.is_dir() or not destination.is_dir():
            raise ValueError("Choose two existing folders.")
        if source.is_relative_to(destination) or source.samefile(destination):
            raise ValueError("Choose a destination separate from the source or inside it.")
        if not os.access(destination, os.W_OK):
            raise ValueError("Choose a writable destination.")
        self.source, self.destination = source, destination
        self.roots = source.stat(), destination.stat()
        self.names = self._names()
        self.started = time.time_ns()

    def _names(self):
        # Include unrecognized names in the baseline so changing a preset can't import old shots.
        with os.scandir(self.source) as entries:
            return {entry.name for entry in entries if entry.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))}

    def _context(self, pids, previous, wall):
        # The preceding scan must have seen this same session before the file appeared.
        if not previous or not self.previous or previous[0] != self.previous[0]:
            return None
        if not wall - 3_000_000_000 <= previous[1] <= self.previous[1] <= wall:
            return None
        context = self.identify(pids)
        return context if context and context[0] == previous[0] else None

    def scan(self, pids, playback, sampled, template):
        for root, original in zip((self.source, self.destination), self.roots):
            if not os.path.samestat(root.lstat(), original) or root.resolve(strict=True) != root:
                raise OSError("A folder changed.")
        pattern = capture_pattern(template)
        names = self._names()
        new = names - self.names
        self.names = names
        now = time.monotonic()
        wall = time.time_ns()
        previous = self.previous
        self.previous = (playback, sampled) if playback and len(pids) == 1 else None
        if pids and pattern:
            for name in new:
                if pattern.fullmatch(name):
                    self.pending.setdefault(name, Candidate(None, None, now))

        # Share a fresh lookup across bursts, without querying the player on idle scans.
        context = self._context(pids, previous, wall) if self.pending else None
        for name, item in list(self.pending.items()):
            if self.stopped.is_set():
                break
            try:
                info = (self.source / name).lstat()
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mtime_ns < self.started
                        or (item.info and not os.path.samestat(info, item.info))):
                    del self.pending[name]
                    continue
                if item.info is None:
                    if not item.attempts and context and previous[1] <= info.st_mtime_ns <= wall:
                        item.context = context
                elif context != item.context:
                    item.context = None
                if (item.info is None or info.st_size != item.info.st_size
                        or info.st_mtime_ns != item.info.st_mtime_ns):
                    item.info, item.changed, item.attempts = info, now, 0
                    continue
                if now - item.changed < 1 or self.stopped.is_set():
                    continue
                result = file_capture(self.source / name, self.destination, item.context, self.nested, info)
                self.count += 1
                self.last = f"Last copy  ·  {result.relative_to(self.destination)}"
                del self.pending[name]
            except FileNotFoundError:
                del self.pending[name]
                self.last = "A file or folder disappeared. Check the source and destination."
            except (OSError, ValueError):
                item.attempts += 1
                if item.attempts >= 8:
                    del self.pending[name]
                    self.last = "Could not copy a screenshot. Check the original and folder permissions."

        if not pattern:
            return "Unsupported screenshot template. Use MPV’s default or a title with a full timestamp."
        if self.pending:
            return "Waiting for screenshots to finish saving…"
        if not pids:
            return "Waiting for Plezy to open."
        return self.last
