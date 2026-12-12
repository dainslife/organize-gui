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
