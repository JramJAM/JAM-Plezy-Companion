"""Local Git safeguards for JAM Plezy Companion. Run with --install in a trusted checkout."""

from collections import Counter
from functools import lru_cache
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shlex
import subprocess
import sys


# The last reviewed shared commit. New branches can include this history.
REVIEWED = "d5e8c749d62953dca068f495b2ce2e3a1f9b36a6"
EVENTS = ("pre-commit", "commit-msg", "pre-push")
PRIVATE_TEXT = re.compile(
    r"\b[a-z]:[\\/]+users[\\/]+|https?://[^/\s]+@|"
    r"\b(?:gh[pousr]_|github_pat_)[a-z0-9_]{20,}|-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
    re.IGNORECASE,
)


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], stderr=subprocess.PIPE)


def install():
    # Pin a reviewed copy outside the worktree, even when switching branches.
    directory = Path(os.fsdecode(git("rev-parse", "--git-common-dir").strip())).resolve()
    script = directory / "jam-git-privacy.py"
    script.write_bytes(Path(__file__).read_bytes())
    for event in EVENTS:
        key = f"hook.jam-privacy-{event}"
        command = shlex.join([Path(sys.executable).as_posix(), "-I", "-B", script.as_posix(), event])
        git("config", "--local", key + ".command", command)
        git("config", "--local", key + ".event", event)
        if f"jam-privacy-{event}".encode() not in git("hook", "list", event).splitlines():
            raise SystemExit("Git did not enable the privacy hooks. Check Git and local hook settings.")


def read_settings(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}


def normalize(value):
    return value.replace("\r\n", "\n").replace("\r", "\n").strip().casefold()


def private_values():
    """Read only local profile files. Never use private values as Git arguments."""
    profile = Path(os.environ["APPDATA"]) / "com.edde746/Plezy"
    editor = Path(os.environ["LOCALAPPDATA"]) / "Plezy MPV Preset Editor"
    journal = read_settings(editor / "changes.json")
    screenshots = journal.get("screenshots", {})
    host = screenshots.get("host", "").strip().rstrip(":")
    names = {journal.get("active_name")}
    settings = {journal.get("active_text")}
    folder = PureWindowsPath(screenshots.get("folder") or "")
    if folder.is_absolute() and folder.name:
        settings.update((str(folder), folder.as_posix()))
    records = []
    for path in (profile / "shared_preferences.json", editor / "previous-mpv-settings.json"):
        prefs = read_settings(path)
        settings.add(prefs.get("mpv_config_text"))
        records.extend(json.loads(prefs.get("mpv_config_presets") or "[]"))
    for library in (journal.get("pending") or {}).values():
        settings.add(library.get("active"))
        records.extend(library.get("presets", []))
    for section in ("favorites", "comparison", "defaults", "shows"):
        records.extend(journal.get("switcher", {}).get(section, {}).values())
    for record in records:
        names.update((record.get("name"), record.get("previous_name")))
        settings.update((record.get("createdAt"), record.get("text")))
        if "entries" in record and "text" not in record:
            settings.add("\n".join(
                ("" if item.get("isEnabled", True) else "#") + item["key"] + "=" + item.get("value", "")
                for item in record["entries"] if item.get("key")
            ))

    tokens = {normalize(n) for n in names if n and n.strip()}
    # Short labels can also be everyday words in source and documentation.
    patterns = []
    for name in tokens:
        literal = re.escape(name)
        if len(name) <= 4:
            patterns.append(rf"""(?:^|["']|\bpreset\s+){literal}(?:$|["']|\s+preset\b)""")
        else:
            patterns.append(rf"(?<!\w){literal}(?!\w)")
    if host:
        host = host.casefold()
        if not re.fullmatch(r"\d+(\.\d+){3}", host):
            host = host.split(".")[0]
        patterns.append(rf"(?<![a-z0-9]){re.escape(host)}(?![a-z0-9])")
    texts = set()
    for setting in settings:
        if setting and setting.strip():
            texts.add(normalize(setting))
            lf = setting.replace("\r\n", "\n").replace("\r", "\n")
            for value in {setting, lf, lf.replace("\n", "\r\n")}:
                for ascii_only in (True, False):
                    encoded = value.strip()
                    for _ in range(2):  # JSON and the nested JSON in Plezy preferences
                        encoded = json.dumps(encoded, ensure_ascii=ascii_only)[1:-1]
                        texts.add(encoded.casefold())
    return re.compile("|".join(patterns) or r"(?!)", re.MULTILINE), texts


def check_text(text, values, previous=""):
    pattern, texts = values
    content = normalize(text)
    if any(value in content for value in texts):
        raise SystemExit("Git blocked possible private preset or screenshot settings.")
    # Only grandfather unchanged lines, never a new copy of the same line.
    if previous:
        added = Counter(text.splitlines()) - Counter(previous.splitlines())
        content = normalize("\n".join(added))
    if PRIVATE_TEXT.search(content):
        raise SystemExit("Git blocked a possible credential or local profile path.")
    if pattern.search(content):
        raise SystemExit("Git blocked a possible private preset or TailShots destination.")


def is_settings(value):
    if isinstance(value, list):
        return any(is_settings(child) for child in value)
    if not isinstance(value, dict):
        return False
    fields = {"mpv_config_presets", "mpv_config_text", "mpv_config_entries", "active_text",
              "screenshots", "show_titles", "switcher", "pending"}
    return (bool(fields.intersection(value))
            or ("host" in value and ("folder" in value or "delete_after_sending" in value))
            or ("name" in value and ("text" in value or "entries" in value))
            or any(is_settings(child) for child in value.values()))


@lru_cache(maxsize=32)
def blob(oid):
    raw = git("cat-file", "blob", oid)
    if b"\0" in raw:
        raise SystemExit("Git blocked a binary file that could contain private data.")
    return raw.decode("utf-8-sig")


def check_changes(values, commit=None):
    command = (["diff-tree", "--root", "-r", "-m", "--no-commit-id", commit]
               if commit else ["diff", "--cached"])
    raw = git(*command, "--raw", "--no-abbrev", "-z", "--no-renames", "--diff-filter=AMT")
    if not raw:
        return
    # Ignore rules alone do not stop forced adds or changes to an already tracked file.
    # With renames disabled the raw diff alternates headers and paths, even for merges.
    fields = raw.rstrip(b"\0").split(b"\0")
    ignored = subprocess.run(["git", "--no-replace-objects", "check-ignore", "--no-index", "-z", "--stdin"],
                             input=b"\0".join(fields[1::2]) + b"\0", capture_output=True)
    if ignored.returncode == 0:
        raise SystemExit("Git blocked a file covered by local ignore rules.")
    if ignored.returncode != 1:
        raise SystemExit("Git could not check ignored paths.")
    fields = iter(fields)
    for header in fields:
        path = next(fields).decode()
        if path != "App/modern-color-schemes.json" and re.search(
                r"\.(?:json|conf)(?:[.~]|$)|\.(?:bak|old)$", path, re.I):
            raise SystemExit("Git blocked a settings or backup file.")
        _, _, old, new, _ = header.decode().split()
        content = blob(new)
        # A renamed profile should still be caught on a computer with no settings.
        try:
            structured = json.loads(content)
        except json.JSONDecodeError:
            pass
        else:
            if is_settings(structured):
                raise SystemExit("Git blocked a possible copy of application settings.")
        if not old.strip("0"):
            check_text(path, values)
        check_text(content, values, blob(old) if old.strip("0") else "")


def check_push(values):
    reviewed = git("rev-list", "--ignore-missing", "--no-walk", REVIEWED).decode().strip()
    for line in sys.stdin:
        _, oid, ref, remote = line.split()
        if not oid.strip("0"):
            continue
        check_text(ref, values)
        while git("cat-file", "-t", oid).strip() == b"tag":
            tag = git("cat-file", "tag", oid).decode()
            check_text(tag, values)
            oid = tag.splitlines()[0].split()[1]
        tip = git("rev-parse", "--verify", oid + "^{commit}").decode().strip()
        exclusions = ["^" + rev for rev in (reviewed, remote) if rev.strip("0")]
        for commit in git("rev-list", tip, *exclusions).decode().splitlines():
            check_text(git("cat-file", "commit", commit).decode(), values)
            check_changes(values, commit)


def main():
    event = sys.argv[1]
    if event == "--install":
        install()
        return
    values = private_values()
    if event == "pre-commit":
        check_changes(values)
    elif event == "commit-msg":
        check_text(Path(sys.argv[2]).read_text(encoding="utf-8-sig"), values)
    elif event == "pre-push":
        check_push(values)
    else:
        raise SystemExit("Unknown privacy check.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Underlying errors may contain a path, an argument or private data.
        raise SystemExit("Git privacy check failed. Check Git, local settings and hook installation.") from None
