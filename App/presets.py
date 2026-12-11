"""Read Plezy's Windows settings and journal changes while it is open."""

import copy
import json
import os
import tempfile
from datetime import datetime, timezone


ACTIVE = "mpv_config_text"
PRESETS = "mpv_config_presets"
LEGACY = "mpv_config_entries"
FAVORITE_COUNT = 6
MIN_SWITCHER_OPACITY = 20
MAX_SWITCHER_OPACITY = 100


def legacy_text(entries):
    return "\n".join(
        ("" if item.get("isEnabled", True) else "#") + item["key"] + "=" + item.get("value", "")
        for item in entries if isinstance(item, dict) and item.get("key")
    )


def read_json(raw):
    return json.loads(raw.decode("utf-8-sig"))


def read_mpv(raw):
    prefs = read_json(raw)
    if not isinstance(prefs, dict):
        raise ValueError("Plezy’s preferences must contain a JSON object.")
    active = prefs.get(ACTIVE)
    if active is None:
        active = legacy_text(json.loads(prefs.get(LEGACY) or "[]"))
    presets = json.loads(prefs.get(PRESETS) or "[]")
    if not isinstance(active, str) or not isinstance(presets, list):
        raise ValueError("Plezy’s MPV settings use an unrecognized format.")
    for preset in presets:
        if not isinstance(preset, dict) or not isinstance(preset.get("name"), str):
            raise ValueError("Plezy’s MPV preset library contains an invalid entry.")
        if "text" not in preset and "entries" in preset:
            preset["text"] = legacy_text(preset["entries"])
        if not isinstance(preset.get("text"), str):
            raise ValueError("A Plezy preset is missing its configuration text.")
    return {"active": active, "presets": presets}


def atomic_write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def new_preset(name, text):
    created = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return {"name": name, "text": text, "createdAt": created}


def preset_reference(preset):
    return {"name": preset["name"], "createdAt": preset.get("createdAt")}


def preset_row(presets, reference):
    if reference:
        return next((i for i, preset in enumerate(presets)
                     if preset["name"] == reference["name"] and preset.get("createdAt") == reference.get("createdAt")),
                    None)
    return None


def switcher_references(switcher):
    for section in ("favorites", "comparison", "shows", "defaults"):
        yield from switcher.get(section, {}).values()


def option_line(line):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    key, value = (part.strip() for part in line.split("=", 1))
    if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
        value = value[1:-1]
    return (key, value) if key else None


def option_lines(text):
    """Mirror Plezy's key=value parser, including quoted values and last-wins."""
    options = {}
    for line in text.split("\n"):
        option = option_line(line)
        if option is not None:
            key, value = option
            options[key] = value
    return options


def update_options(text, updates):
    """Edit only the requested options. A missing value restores the default."""
    lines = text.split("\n") if text else []
    for key, value in updates.items():
        matches = [index for index, line in enumerate(lines)
                   if (option := option_line(line)) and option[0] == key]
        if value is None:
            for index in reversed(matches):
                del lines[index]
        elif matches:
            index = matches[-1]
            left = lines[index].split("=", 1)[0]
            lines[index] = f"{left}={value}"
        else:
            insert_at = len(lines) - 1 if lines and lines[-1] == "" else len(lines)
            lines.insert(insert_at, f"{key}={value}")
    return "\n".join(lines)


def text_key(text):
    # The Windows text widget can normalize newlines in imported presets.
    return text.replace("\r\n", "\n").replace("\r", "\n")


class Conflict(ValueError):
    pass


class Store:
    def __init__(self, preferences, journal, is_running):
        self.preferences = preferences
        self.journal = journal
        self.is_running = is_running
        self.reload()

    def reload(self):
        self.disk = read_mpv(self.preferences.read_bytes())
        self.local = read_json(self.journal.read_bytes()) if self.journal.exists() else {}

    def set_theme(self, choice):
        self._save_local({**self.local, "appearance_theme": choice})

    @property
    def pending(self):
        return self.local.get("pending")

    @property
    def current(self):
        return copy.deepcopy(self.pending["after"] if self.pending else self.disk)

    @property
    def selected_name(self):
        active = self.pending["after"]["active"] if self.pending else self.disk["active"]
        if "active_text" in self.local and self.local["active_text"] != active:
            return None
        return self.local.get("active_name")

    @property
    def shortcuts_enabled(self):
        return self.local.get("switcher", {}).get("shortcuts", False)

    @property
    def comparison_key(self):
        return self.local.get("switcher", {}).get("comparison_key", "Off")

    @property
    def compact_mode(self):
        return self.local.get("switcher", {}).get("compact_mode") is True

    @property
    def switcher_opacity(self):
        value = self.local.get("switcher", {}).get("opacity", MAX_SWITCHER_OPACITY)
        if type(value) is not int:
            return MAX_SWITCHER_OPACITY
        return max(MIN_SWITCHER_OPACITY, min(value, MAX_SWITCHER_OPACITY))

    @property
    def launch_options(self):
        return self.local.get("launch_options", {})

    @property
    def subtitles(self):
        return self.local.get("subtitles", {})

    @property
    def global_subtitles(self):
        return self.local.get("global_subtitles", {})

    @property
    def preset_override(self):
        return self.local.get("switcher", {}).get("preset_override", False)

    def configure_global_subtitles(self, enabled, settings):
        self._save_local({**self.local, "global_subtitles": {"enabled": enabled, "settings": settings}})

    def save_subtitles(self, show, settings):
        entries = self.subtitles.copy()
        if settings is None:
            entries.pop(show, None)
        else:
            entries[show] = settings
        self._save_local({**self.local, "subtitles": entries})

    def configure_screenshots(self, host, folder):
        self._save_local({**self.local, "screenshots": {**self.local.get("screenshots", {}), "host": host, "folder": folder}})

    def configure_screenshot_deletion(self, enabled):
        settings = {**self.local.get("screenshots", {}), "delete_after_sending": enabled}
        self._save_local({**self.local, "screenshots": settings})

    def configure_launch(self, option, enabled):
        self._save_local({**self.local, "launch_options": {**self.launch_options, option: enabled}})

    def favorite_rows(self, presets):
        """Resolve favorite slots to saved presets."""
        favorites = self.local.get("switcher", {}).get("favorites", {})
        rows = {}
        for slot in range(1, FAVORITE_COUNT + 1):
            row = preset_row(presets, favorites.get(str(slot)))
            if row is not None and row not in rows.values():
                rows[slot] = row
        return rows

    def comparison_rows(self, presets):
        choices = self.local.get("switcher", {}).get("comparison", {})
        return {side: row for side in ("A", "B") if (row := preset_row(presets, choices.get(side))) is not None}

    def default_row(self, presets):
        reference = self.local.get("switcher", {}).get("defaults", {}).get("preset")
        return preset_row(presets, reference)

    def set_default_preset(self, preset):
        self._set_switcher_preset("defaults", "preset", preset)

    def remember_titles(self, titles):
        known = self.local.get("show_titles", {})
        if any(known.get(key) != name for key, name in titles.items()):
            self._save_local({**self.local, "show_titles": {**known, **titles}})

    def set_show_preset(self, key, preset):
        self._set_switcher_preset("shows", key, preset)

    def show_row(self, show_key, presets):
        reference = self.local.get("switcher", {}).get("shows", {}).get(show_key)
        return preset_row(presets, reference)

    def configure_switcher(self, **updates):
        switcher = {**self.local.get("switcher", {}), **updates}
        self._save_local({**self.local, "switcher": switcher})

    def set_favorite(self, slot, preset):
        self._set_switcher_preset("favorites", str(slot), preset)

    def set_comparison_preset(self, side, preset):
        self._set_switcher_preset("comparison", side, preset)

    def _set_switcher_preset(self, section, key, preset):
        references = dict(self.local.get("switcher", {}).get(section, {}))
        if preset is None:
            references.pop(key, None)
        else:
            reference = preset_reference(preset)
            if self.pending:
                for saved in switcher_references(self.local.get("switcher", {})):
                    if preset_row([preset], saved) == 0 and "previous_name" in saved:
                        reference["previous_name"] = saved["previous_name"]
                        break
            references[key] = reference
        self.configure_switcher(**{section: references})

    def _save_local(self, local):
        atomic_write(self.journal, json_bytes(local))
        self.local = local

    def stage(self, before, after, active_name, renamed_row=None, show_choice=None):
        if before != self.current:
            raise Conflict("The preset library changed. Reload it and try again.")
        base = self.pending["before"] if self.pending else self.disk
        local = {**self.local, "active_name": active_name, "active_text": after["active"]}
        local.pop("pending", None)
        if after != base:
            local["pending"] = {"before": base, "after": after}
        if renamed_row is not None and "switcher" in local:
            switcher = copy.deepcopy(local["switcher"])
            for reference in switcher_references(switcher):
                if preset_row(before["presets"], reference) == renamed_row:
                    reference.setdefault("previous_name", reference["name"])
                    reference["name"] = after["presets"][renamed_row]["name"]
            local["switcher"] = switcher
        if show_choice:
            show_key, row = show_choice
            switcher = dict(local.get("switcher", {}))
            reference = preset_reference(after["presets"][row])
            for saved in switcher_references(switcher):
                if preset_row(after["presets"], saved) == row and "previous_name" in saved:
                    reference["previous_name"] = saved["previous_name"]
                    break
            switcher["shows"] = {**switcher.get("shows", {}), show_key: reference}
            local["switcher"] = switcher
        self._save_local(local)

    def discard(self):
        local = copy.deepcopy({key: value for key, value in self.local.items()
                               if key in ("switcher", "launch_options", "subtitles", "global_subtitles",
                                          "screenshots", "show_titles", "appearance_theme", "theme")})
        for reference in switcher_references(local.get("switcher", {})):
            reference["name"] = reference.pop("previous_name", reference["name"])
        self._save_local(local)
        self.reload()

    def flush(self):
        if not self.pending or self.is_running():
            return False
        raw = self.preferences.read_bytes()
        disk = read_mpv(raw)
        before, after = self.pending["before"], self.pending["after"]
        updates = {}
        for key in before:
            if before[key] == after[key] or disk[key] == after[key]:
                continue
            if disk[key] != before[key]:
                raise Conflict("Plezy changed the same MPV settings. Queued changes were kept.")
            updates[key] = after[key]
        if updates:
            prefs = read_json(raw)
            if "active" in updates:
                prefs[ACTIVE] = updates["active"]
            if "presets" in updates:
                prefs[PRESETS] = json_bytes(updates["presets"]).decode("utf-8")
            # Back up only the MPV fields, keeping unrelated preferences out of the backup.
            backup = {key: prefs_value for key, prefs_value in read_json(raw).items()
                      if key in (ACTIVE, PRESETS, LEGACY)}
            atomic_write(self.journal.with_name("previous-mpv-settings.json"), json_bytes(backup))
            if self.is_running():
                return False
            if self.preferences.read_bytes() != raw:
                raise Conflict("Plezy’s preferences changed during the save. Queued changes were kept.")
            atomic_write(self.preferences, json_bytes(prefs))
            verified = read_mpv(self.preferences.read_bytes())
            if any(verified[key] != value for key, value in updates.items()):
                raise Conflict("The saved settings could not be verified. Queued changes were kept.")
            disk = verified
        name = self.selected_name if disk["active"] == after["active"] else None
        self.disk = disk
        local = copy.deepcopy(self.local)
        local.update(active_name=name, active_text=disk["active"])
        del local["pending"]
        for reference in switcher_references(local.get("switcher", {})):
            reference.pop("previous_name", None)
        switcher = local.get("switcher", {})
        if "shows" in switcher:
            switcher["shows"] = {key: ref for key, ref in switcher["shows"].items()
                                 if preset_row(disk["presets"], ref) is not None}
        self._save_local(local)
        return True
