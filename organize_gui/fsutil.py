"""Small filesystem helpers shared by the config, engine, LLM and launchd modules."""

from __future__ import annotations

import os
from pathlib import Path


def atomic_write_bytes(path: Path, data: bytes, *, mode: int | None = None) -> None:
    """Write ``data`` to ``path`` atomically.

    The payload goes to a sibling ``<name>.tmp`` file first and then replaces
    the target with :func:`os.replace`, so readers (launchd, organize, the GUI
    on next start) never observe a half-written file after a crash.

    ``mode`` (e.g. ``0o600`` for files holding API keys) is applied when the
    temp file is created, so the secret is never briefly world-readable. With
    ``mode=None`` the usual umask-derived permissions apply.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    try:
        fd = os.open(tmp_path, flags, 0o666 if mode is None else mode)
        with os.fdopen(fd, "wb") as fp:
            fp.write(data)
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def atomic_write_text(path: Path, text: str, *, mode: int | None = None) -> None:
    """UTF-8 text variant of :func:`atomic_write_bytes`."""
    atomic_write_bytes(path, text.encode("utf-8"), mode=mode)


def contract_home(path: str, home: str | None = None) -> str:
    """Show ``/Users/me/Downloads`` as ``~/Downloads`` (display only).

    Only a real path-component match counts: ``/Users/me2`` is left alone
    instead of becoming ``~2``.
    """
    home_dir = (home if home is not None else str(Path.home())).rstrip("/")
    if not home_dir:
        return path
    if path == home_dir:
        return "~"
    if path.startswith(home_dir + "/"):
        return "~" + path[len(home_dir) :]
    return path


def read_tail(path: Path, max_chars: int) -> str:
    """Return roughly the last ``max_chars`` characters of a text file.

    Reads only the end of the file, so an ever-growing launchd log does not
    get loaded into memory whole.
    """
    max_bytes = max(0, max_chars) * 4  # UTF-8 is at most 4 bytes per char
    with path.open("rb") as fp:
        fp.seek(0, os.SEEK_END)
        size = fp.tell()
        fp.seek(max(0, size - max_bytes))
        data = fp.read()
    text = data.decode("utf-8", errors="replace")
    return text[-max_chars:] if max_chars > 0 else ""
