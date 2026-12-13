"""Assemble the Windows ZIP from a reviewed Git revision. Never publish or change refs."""
import argparse
from datetime import date
import hashlib
from io import BytesIO
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github/tools"))
from git_privacy import SCREENSHOTS, PRIVATE_TEXT

NAME = "JAM Plezy Companion"
LAUNCHER = NAME + ".cmd"
RUNTIME = (
    "appearance.py", "editor.py", "live.py", "presets.py", "screenshots.py",
    "settings_validation.py", "show_library.py", "shows.py", "switcher.py",
    "theme_dialogs.py", "theme_library.py", "theme_picker.py", "viewport.py",
    "windows.py", "modern-color-schemes.json", "TailShotsDeletion.cs", "Watch-PlezyScreenshots.ps1",
)


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT, timeout=30)


def collect(tree):
    def read(path):
        data = git("cat-file", "blob", f"{tree}:{path}")
        if path in SCREENSHOTS:
            if hashlib.sha256(data).hexdigest() != SCREENSHOTS[path]:
                raise ValueError("An image differs from the approved screenshot.")
        else:
            text = data.decode("utf-8-sig")
            if PRIVATE_TEXT.search(text) or "\0" in text:
                raise ValueError("Unexpected private or binary content in the distribution.")
            if path.endswith(".py"):
                compile(text, path, "exec")
            if path.endswith((".cmd", ".ps1", ".cs")):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        return data

    manual = read("README.md")
    images = re.findall(r"!\[[^]]*\]\(([^)]+)\)", manual.decode("utf-8"))
    if not images or set(images) != set(SCREENSHOTS):
        raise ValueError("The manual and reviewed screenshot list differ.")
    files = {LAUNCHER: read(LAUNCHER), "App/README.md": manual}
    for name in RUNTIME:
        files["App/" + name] = read("App/" + name)
    for path in sorted(SCREENSHOTS):
        files["App/" + path] = read(path)
    return {NAME + "/" + key: value for key, value in files.items()}


def build(revision, destination):
    tree = git("rev-parse", "--verify", "--end-of-options", revision + "^{tree}").decode().strip()
    files = collect(tree)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, data in sorted(files.items()):
            # Fixed attributes make repeat builds of the same revision comparable.
            entry = zipfile.ZipInfo(path)
            entry.create_system = 0
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(buffer) as archive:
        if (archive.testzip() or sorted(archive.namelist()) != sorted(files)
                or any(archive.read(name) != data for name, data in files.items())):
            raise ValueError("Archive validation failed.")
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"{NAME}-{date.today():%Y%m%d}.zip"
    with path.open("xb") as out:
        out.write(buffer.getvalue())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != hashlib.sha256(buffer.getvalue()).hexdigest():
        raise OSError("The written archive failed the checksum check.")
    print(f"{path.name}  {len(files)} files  tree {tree}  SHA256 {digest}")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="HEAD", help="Reviewed commit or a staged tree for pre-commit checks")
    parser.add_argument("--output", type=Path, default=ROOT / "dist", help="Use a fresh folder for a replacement")
    args = parser.parse_args()
    build(args.revision, args.output)
