"""Publish a complete, non-destructive copy of a new Plezy screenshot."""

import os
from pathlib import Path
import re
import stat
import tempfile


def _portable(text):
    # Treat titles and stems as single path components on both desktops.
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", text)
    text = text.strip(" .").encode("utf-8")[:120].decode("utf-8", "ignore").rstrip(" .")
    device = text.partition(".")[0].rstrip().upper()
    if re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]", device):
        return "_" + text
    return text


def _folders(context, nested):
    if context:
        _, _, title, season, episode = context
        name = _portable(title or "")
        if name:
            yield "_Unsorted" if name.casefold() == "unsorted" else name
            if nested and all(type(n) is int and n >= 0 for n in (season, episode)):
                yield f"Season {season:02d}"
                yield f"Episode {episode:02d}"
            return
    yield "Unsorted"


def _is_link(info):
    # Includes Windows junctions on Python versions without Path.is_junction().
    return stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _directory(root, folders):
    if _is_link(root.lstat()):
        raise ValueError("Choose a destination folder without links.")
    directory = root
    for name in folders:
        directory = directory / name
        directory.mkdir(exist_ok=True)
        if _is_link(directory.lstat()):
            raise ValueError("A screenshot folder is a link.")
    return directory


def _check_source(info, expected):
    if (_is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not os.path.samestat(info, expected) or info.st_size != expected.st_size
            or info.st_mtime_ns != expected.st_mtime_ns):
        raise ValueError("The screenshot changed or is not a regular file.")


def _complete(stream, extension, size):
    # Check the container boundaries without decoding arbitrary images.
    header = stream.read(16)
    if extension == ".png" and header == b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" and size >= 57:
        stream.seek(-12, os.SEEK_END)
        return stream.read(12) == b"\0\0\0\0IEND\xaeB\x60\x82"
    if extension in (".jpg", ".jpeg") and header.startswith(b"\xff\xd8\xff") and size > 16:
        stream.seek(-2, os.SEEK_END)
        return stream.read(2) == b"\xff\xd9"
    if extension == ".webp" and header[:4] == b"RIFF" and size > 20:
        return (header[8:] in (b"WEBPVP8 ", b"WEBPVP8L", b"WEBPVP8X")
                and int.from_bytes(header[4:8], "little") == size - 8)
    return False


def _publish(temporary, source):
    stem = _portable(source.stem) or "Screenshot"
    for number in range(1, 10001):
        suffix = f" ({number})" if number > 1 else ""
        target = temporary.with_name(stem + suffix + source.suffix)
        try:
            # Both operations fail atomically if another file wins this name.
            # POSIX rename would silently replace an existing target.
            if os.name == "nt":
                temporary.rename(target)
            else:
                os.link(temporary, target)
            return target
        except FileExistsError:
            continue
    raise FileExistsError("Too many screenshots have this name.")


def _our_file(path, identity):
    try:
        return os.path.samestat(path.lstat(), identity)
    except FileNotFoundError:
        return False


def file_capture(source: Path, destination: Path, context, nested: bool, expected: os.stat_result) -> Path:
    """Copy only the observed file. Keep the original even on a successful save."""
    _check_source(source.lstat(), expected)
    with source.open("rb") as stream:
        _check_source(os.fstat(stream.fileno()), expected)
        if not _complete(stream, source.suffix.lower(), expected.st_size):
            raise ValueError("The screenshot is incomplete or unsupported.")
        stream.seek(0)
        directory = _directory(destination, _folders(context, nested))
        folder = directory.lstat()
        output = tempfile.NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False)
        temporary = Path(output.name)
        identity = None
        try:
            with output:
                identity = os.fstat(output.fileno())
                remaining = expected.st_size
                while remaining:
                    data = stream.read(min(remaining, 1024 * 1024))
                    if not data:
                        raise ValueError("The screenshot was truncated.")
                    output.write(data)
                    remaining -= len(data)
                output.flush()
                os.fsync(output.fileno())
            _check_source(os.fstat(stream.fileno()), expected)
            _check_source(source.lstat(), expected)
            if (not _our_file(directory, folder) or not _our_file(temporary, identity)
                    or not directory.resolve(strict=True).is_relative_to(destination.resolve(strict=True))):
                raise ValueError("The screenshot destination changed.")
            return _publish(temporary, source)
        finally:
            # A replaced folder or staging name may now point at unrelated data.
            if identity is not None and _our_file(temporary, identity):
                temporary.unlink(missing_ok=True)
