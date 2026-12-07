"""Build a self-contained macOS .app bundle (otui.app) with a native .icns icon."""

from __future__ import annotations

import math
import os
import plistlib
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from otui import __version__  # noqa: E402  (single source of truth for the version)

APP_NAME = "otui"
APP_BUNDLE = ROOT / f"{APP_NAME}.app"
VERSION = __version__


def _write_png(path: Path, width: int, height: int, rgba_rows: list[bytes]) -> None:
    """Write an RGBA PNG file using only the Python standard library."""

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    raw = b"".join(b"\x00" + row for row in rgba_rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, level=9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def _render_icon_png(path: Path, size: int = 512) -> None:
    """Render a crisp macOS squircle-style icon for otui."""
    rows: list[bytes] = []
    pad = size * 0.08
    inner = size - 2 * pad
    radius = inner * 0.22

    # Folder silhouette bounds
    f_left = size * 0.23
    f_right = size * 0.77
    f_top = size * 0.34
    f_bot = size * 0.72
    tab_right = size * 0.48
    tab_top = size * 0.27

    for y in range(size):
        row = bytearray(size * 4)
        fy = y + 0.5
        for x in range(size):
            fx = x + 0.5
            # Distance to rounded rect (macOS icon shape)
            dx = max(pad + radius - fx, 0.0, fx - (size - pad - radius))
            dy = max(pad + radius - fy, 0.0, fy - (size - pad - radius))
            dist = math.hypot(dx, dy) - radius

            if dist > 1.0:
                continue  # transparent

            alpha = 255 if dist <= 0.0 else int(max(0.0, min(1.0, 1.0 - dist)) * 255)

            # Deep indigo-to-blue vertical gradient
            t = max(0.0, min(1.0, (fy - pad) / inner))
            r = int(28 + t * 24)
            g = int(42 + t * 62)
            b = int(86 + t * 112)

            # Subtle inner highlight border
            if -3.0 <= dist <= 0.0:
                r = min(255, r + 35)
                g = min(255, g + 45)
                b = min(255, b + 55)

            # Clean white folder icon in the center
            in_tab = f_left <= fx <= tab_right and tab_top <= fy <= f_top + 4
            in_body = f_left <= fx <= f_right and f_top <= fy <= f_bot
            if in_tab or in_body:
                r, g, b = 242, 246, 255
                # Three tidy horizontal rule lines inside the folder
                for line_i, ly in enumerate((0.46, 0.55, 0.64)):
                    cy = size * ly
                    lx_end = size * (0.69 if line_i < 2 else 0.58)
                    if size * 0.32 <= fx <= lx_end and abs(fy - cy) <= size * 0.022:
                        r, g, b = 52, 118, 238
                        break

            off = x * 4
            row[off] = r
            row[off + 1] = g
            row[off + 2] = b
            row[off + 3] = alpha
        rows.append(bytes(row))

    _write_png(path, size, size, rows)


def _build_icns(dest_icns: Path) -> None:
    """Create a valid macOS AppIcon.icns directly in pure Python (PNG-backed ICNS)."""
    icon_specs = [
        (b"icp5", 32),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic09", 512),
    ]
    chunks: list[bytes] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for tag, px in icon_specs:
            png_path = tmp_path / f"icon_{px}.png"
            _render_icon_png(png_path, size=px)
            png_data = png_path.read_bytes()
            chunks.append(tag + struct.pack(">I", 8 + len(png_data)) + png_data)

    body = b"".join(chunks)
    dest_icns.write_bytes(b"icns" + struct.pack(">I", 8 + len(body)) + body)


def build_app() -> Path:
    if APP_BUNDLE.exists():
        shutil.rmtree(APP_BUNDLE)

    contents = APP_BUNDLE / "Contents"
    macos_dir = contents / "MacOS"
    resources_dir = contents / "Resources"
    bundled_app_dir = resources_dir / "app"

    macos_dir.mkdir(parents=True)
    resources_dir.mkdir(parents=True)

    # Bundle otui source package inside Contents/Resources/app/otui
    shutil.copytree(
        ROOT / "otui",
        bundled_app_dir / "otui",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )

    # Generate AppIcon.icns
    _build_icns(resources_dir / "AppIcon.icns")

    # Write Info.plist
    info_plist = {
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleIdentifier": "dev.otui.app",
        "CFBundleVersion": VERSION,
        "CFBundleShortVersionString": VERSION,
        "CFBundleExecutable": APP_NAME,
        "CFBundleIconFile": "AppIcon",
        "CFBundlePackageType": "APPL",
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "YAML Configuration",
                "CFBundleTypeRole": "Editor",
                "CFBundleTypeExtensions": ["yaml", "yml"],
            }
        ],
    }
    with (contents / "Info.plist").open("wb") as fp:
        plistlib.dump(info_plist, fp)

    # Write MacOS/otui launcher script
    python_exe = sys.executable
    launcher = macos_dir / APP_NAME
    launcher_code = f"""#!/bin/bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$HOME/.pyenv/shims:/usr/bin:/bin:/usr/sbin:/sbin:${{PATH:-}}"
APP_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
export PYTHONPATH="$APP_DIR/Contents/Resources/app${{PYTHONPATH:+:$PYTHONPATH}}"

PYTHON_BIN="{python_exe}"
if [ ! -x "$PYTHON_BIN" ]; then
  if [ -x "/opt/homebrew/bin/python3" ]; then
    PYTHON_BIN="/opt/homebrew/bin/python3"
  elif [ -x "/usr/local/bin/python3" ]; then
    PYTHON_BIN="/usr/local/bin/python3"
  else
    PYTHON_BIN="$(command -v python3)"
  fi
fi

LOG_FILE="$HOME/Library/Logs/otui.log"
mkdir -p "$(dirname "$LOG_FILE")"

if [ "$#" -ge 1 ] && [ -f "$1" ]; then
  exec "$PYTHON_BIN" -m otui -c "$1" 2>>"$LOG_FILE"
else
  exec "$PYTHON_BIN" -m otui 2>>"$LOG_FILE"
fi
"""
    launcher.write_text(launcher_code, encoding="utf-8")
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return APP_BUNDLE


if __name__ == "__main__":
    built = build_app()
    print(f"Built macOS app bundle: {built}")
