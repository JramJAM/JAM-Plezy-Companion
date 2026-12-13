"""Match the current MPV resource to episode metadata in Plezy's local cache."""

from contextlib import closing
import json
import ntpath
import posixpath
import re
import sqlite3
import sys
import time
from urllib.parse import parse_qs, unquote, urlsplit

from settings_validation import valid_text


def _file_path(path):
    if sys.platform.startswith("linux") and path.startswith("/"):
        return posixpath.normpath(path)
    return ntpath.normcase(path)


def media_locator(raw):
    if not isinstance(raw, str) or not raw:
        return None
    if (sys.platform.startswith("linux") and raw.startswith("/")) or ntpath.isabs(raw):
        return "file", _file_path(raw), ""
    try:
        url = urlsplit(raw)
    except ValueError:
        return None
    path = unquote(url.path)
    if url.scheme == "file":
        if url.netloc and (sys.platform == "win32" or url.netloc.lower() != "localhost"):
            path = "//" + url.netloc + path
        elif sys.platform == "win32" or re.match(r"^/[A-Za-z]:/", path):
            path = path.lstrip("/")
        return "file", _file_path(path), ""
    if url.scheme not in ("http", "https"):
        return None
    if match := re.search(r"(/library/parts/\d+/.*)$", path):
        return "part", match[1], url.hostname
    if "/transcode/universal/" in path:
        metadata = parse_qs(url.query).get("path", [""])[0]
        if match := re.fullmatch(r"/library/metadata/(\d+)", metadata):
            return "plex", match[1], url.hostname
    if match := re.search(r"/videos/([\w-]+)/", path, re.I):
        return "item", match[1], url.hostname
    return None


def _cache_object(raw):
    try:
        data = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _records(items):
    if isinstance(items, list):
        yield from (item for item in items if isinstance(item, dict))


def _identity(value):
    return (valid_text(value) and bool(value)) or type(value) is int


def _title(value):
    return value if valid_text(value) else None


def _part_matches(part, value, kind):
    if kind == "part":
        return part.get("key") == value
    path = part.get("file")
    return isinstance(path, str) and _file_path(path) == value


def _download_matches(db, database, value):
    if not value.startswith("/"):
        yield from db.execute(
            "SELECT server_id, grandparent_rating_key FROM downloaded_media "
            "WHERE type='episode' AND lower(replace(video_file_path,'/','\\'))=lower(?)", (value,))
        return
    # Plezy stores its own downloads relative to the application support
    # folder alongside the database. Custom download locations stay absolute.
    prefix = posixpath.join(str(database.parent), "")
    relative = value.removeprefix(prefix)
    yield from db.execute(
        "SELECT server_id, grandparent_rating_key FROM downloaded_media "
        "WHERE type='episode' AND video_file_path COLLATE BINARY IN (?, ?)", (value, relative))

    # Newer caches keep later parts of stacked episodes in a JSON array.
    if not any(row[1] == "additional_part_paths" for row in db.execute("PRAGMA table_info(downloaded_media)")):
        return
    for server, series, raw in db.execute(
        "SELECT server_id, grandparent_rating_key, additional_part_paths FROM downloaded_media "
        "WHERE type='episode' AND additional_part_paths IS NOT NULL"
    ):
        try:
            parts = json.loads(raw)
        except (ValueError, TypeError, RecursionError):
            continue
        if isinstance(parts, list) and (value in parts or relative in parts):
            yield server, series


def resolve_show(database, locator):
    kind, value, host = locator
    machine = re.search(r"(?:^|\.)([0-9a-f]{40})\.plex\.direct$", host or "")
    matches = {}
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=.1)) as db:
        deadline = time.monotonic() + 2
        db.set_progress_handler(lambda: time.monotonic() >= deadline, 5000)
        # Direct-play Plex URLs use a part key instead of the episode rating key.
        # Filter candidate JSON before decoding full records and verify exact matches.
        needle = ntpath.basename(value) if kind == "file" else value
        for cache_key, raw in db.execute(
            "SELECT cache_key, data FROM api_cache WHERE instr(lower(data), lower(?)) > 0", (needle,)
        ):
            if not isinstance(cache_key, str):
                continue
            scope, _, endpoint = cache_key.partition(":/")
            server = scope.split("/")[0]
            if machine and server.casefold() != machine[1]:
                continue
            data = _cache_object(raw)
            if isinstance(data.get("MediaContainer"), dict):
                for item in _records(data["MediaContainer"].get("Metadata")):
                    if kind == "plex":
                        hit = str(item.get("ratingKey")) == value
                    elif kind in ("file", "part"):
                        hit = any(_part_matches(part, value, kind)
                                  for media in _records(item.get("Media")) for part in _records(media.get("Part")))
                    else:
                        continue
                    if hit:
                        series = item.get("grandparentRatingKey") if item.get("type") == "episode" else None
                        matches[server, series if _identity(series) else None] = _title(item.get("grandparentTitle"))
            elif kind == "item" and endpoint:
                for item in _records(data.get("Items", [data])):
                    if str(item.get("Id", "")).casefold() == value.casefold():
                        series = item.get("SeriesId") if item.get("Type") == "Episode" else None
                        matches[server, series if _identity(series) else None] = _title(item.get("SeriesName"))
        if kind == "file" and not matches:
            for server, series in _download_matches(db, database, value):
                matches[server, series] = None
    if len(matches) == 1:
        (server, series), name = next(iter(matches.items()))
        if _identity(server) and _identity(series):
            return json.dumps([server, str(series)], separators=(",", ":")), name or "Downloaded series"
    return None


def cached_show_titles(database, missing, stop=None):
    """Recover names for older associations saved without show titles."""
    found = {}
    if not missing or not database.is_file():
        return found
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=.1)) as db:
        if stop is not None:
            db.set_progress_handler(stop.is_set, 5000)
        for key, raw in db.execute("SELECT cache_key, data FROM api_cache"):
            if stop is not None and stop.is_set():
                break
            if not isinstance(key, str):
                continue
            server = key.partition(":/")[0].split("/")[0]
            data = _cache_object(raw)
            container = data.get("MediaContainer")
            if not isinstance(container, dict):
                container = {}
            items = container.get("Metadata") or data.get("Items") or [data]
            for item in _records(items):
                if item.get("type") == "show":
                    series, title = item.get("ratingKey"), item.get("title")
                elif item.get("Type") == "Series":
                    series, title = item.get("Id"), item.get("Name")
                elif item.get("SeriesId"):
                    series, title = item["SeriesId"], item.get("SeriesName")
                else:
                    series, title = item.get("grandparentRatingKey"), item.get("grandparentTitle")
                if _identity(series) and _title(title):
                    identity = json.dumps([server, str(series)], separators=(",", ":"))
                    if identity in missing:
                        found[identity] = title
            if len(found) == len(missing):
                break
    return found


class ShowDetector:
    def __init__(self, preferences):
        self.database = preferences.with_name("plezy_downloads.db")
        self.locator = self.show = None
        self.retry = 0

    def detect(self, locator):
        if locator != self.locator or (locator and not self.show and time.monotonic() >= self.retry):
            self.locator, self.show = locator, None
            self.retry = time.monotonic() + 8
            if locator:
                try:
                    self.show = resolve_show(self.database, locator)
                except (sqlite3.Error, ValueError, TypeError, AttributeError):
                    pass  # Playback and manual switching still work without a readable cache.
        return self.show
