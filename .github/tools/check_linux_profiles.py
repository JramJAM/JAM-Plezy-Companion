"""Supplement the pinned hooks with Linux Plezy and per-profile journal checks."""
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_privacy as guard


def values():
    pattern, texts = guard.private_values()
    patterns = [pattern.pattern]
    config, data = guard.profile_locations()[0]
    companion = config / "Plezy MPV Preset Editor"
    player = "com.edde746.plezy"
    roots = [data, Path.home() / ".var/app" / player / "data"]
    profiles = [folder / name for folder in roots for name in (player, "plezy")]
    if override := os.environ.get("JAM_PLEZY_PREFERENCES"):
        profiles.append(Path(override).parent)
    pairs = [(profile, companion) for profile in profiles]
    if companion.exists():
        pairs.extend((profiles[0], child) for child in companion.iterdir() if child.is_dir())
    for profile, local in pairs:
        extra, protected = guard.profile_values(profile, local)
        patterns.append(extra.pattern)
        texts.update(protected)
    return re.compile("|".join(patterns), re.MULTILINE), texts


def main(args):
    private = values()
    if args == ["--staged"]:
        guard.check_changes(private)
    elif len(args) == 2 and all(re.fullmatch("[a-f0-9]{40}", ref) for ref in args):
        base, tip = args
        for commit in guard.git("rev-list", base + ".." + tip).decode().splitlines():
            guard.check_text(guard.git("cat-file", "commit", commit).decode(), private)
            guard.check_changes(private, commit)
    else:
        raise SystemExit("Use --staged or the reviewed BASE TIP commit IDs.")
    print("Linux profile check passed.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception:
        raise SystemExit("Could not check Linux profiles. Review local files and Git state privately.") from None
