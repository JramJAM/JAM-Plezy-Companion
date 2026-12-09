"""Match the current MPV resource to episode metadata in Plezy's local cache."""

from contextlib import closing
import json
import ntpath
import re
import sqlite3
import time
from urllib.parse import parse_qs, unquote, urlsplit


def media_locator(raw):
    if not isinstance(raw, str) or not raw:
        return None
    if ntpath.isabs(raw):
        return "file", ntpath.normcase(raw), ""
    url = urlsplit(raw)
    path = unquote(url.path)
    if url.scheme == "file":
        path = "//" + url.netloc + path if url.netloc else path.lstrip("/")
        return "file", ntpath.normcase(path), ""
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


def resolve_show(database, locator):
    kind, value, host = locator
    machine = re.search(r"(?:^|\.)([0-9a-f]{40})\.plex\.direct$", host or "")
    matches = {}
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=.1)) as db:
        # Direct-play Plex URLs use a part key instead of the episode rating key.
        # Filter candidate JSON before decoding full records and verify exact matches.
        needle = ntpath.basename(value) if kind == "file" else value
        for cache_key, raw in db.execute(
            "SELECT cache_key, data FROM api_cache WHERE instr(lower(data), lower(?)) > 0", (needle,)
        ):
            scope, _, endpoint = cache_key.partition(":/")
            server = scope.split("/")[0]
            if machine and server.casefold() != machine[1]:
                continue
            data = json.loads(raw)
            if not isinstance(data, dict):
                continue
            if "MediaContainer" in data:
                for item in data["MediaContainer"].get("Metadata", []):
                    if kind == "plex":
                        hit = str(item.get("ratingKey")) == value
                    elif kind in ("file", "part"):
                        hit = any((part.get("key") == value if kind == "part" else
                                   ntpath.normcase(part.get("file") or "") == value)
                                  for media in item.get("Media", []) for part in media.get("Part", []))
                    else:
                        continue
                    if hit:
                        series = item.get("grandparentRatingKey") if item.get("type") == "episode" else None
                        matches[server, series] = item.get("grandparentTitle")
            elif kind == "item" and endpoint:
                for item in data.get("Items", [data]):
                    if str(item.get("Id", "")).casefold() == value.casefold():
                        series = item.get("SeriesId") if item.get("Type") == "Episode" else None
                        matches[server, series] = item.get("SeriesName")
        if kind == "file" and not matches:
            for server, series in db.execute(
                "SELECT server_id, grandparent_rating_key FROM downloaded_media "
                "WHERE type='episode' AND lower(replace(video_file_path,'/','\\'))=lower(?)", (value,)
            ):
                matches[server, series] = None
    if len(matches) == 1:
        (server, series), name = next(iter(matches.items()))
        if server and series:
            return json.dumps([server, str(series)], separators=(",", ":")), name or "Downloaded series"
    return None


def cached_show_titles(database, missing):
    """Recover names for associations written before JAM Plezy stored titles."""
    found = {}
    if not missing or not database.is_file():
        return found
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=.1)) as db:
        for key, raw in db.execute("SELECT cache_key, data FROM api_cache"):
            server = key.partition(":/")[0].split("/")[0]
            try:
                data = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            container = data.get("MediaContainer") or {}
            items = container.get("Metadata") or data.get("Items") or [data]
            for item in items:
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "show":
                    series, title = item.get("ratingKey"), item.get("title")
                elif item.get("Type") == "Series":
                    series, title = item.get("Id"), item.get("Name")
                elif item.get("SeriesId"):
                    series, title = item["SeriesId"], item.get("SeriesName")
                else:
                    series, title = item.get("grandparentRatingKey"), item.get("grandparentTitle")
                if series and title:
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
