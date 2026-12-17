"""Light/dark appearance palette for widgets that cannot use native Tk colors.

Tk's own Text/Entry/Listbox widgets default to macOS semantic colors, which
follow the system appearance. A few of our widgets need explicit colors:
Markdown tags (headings, inline code, quotes, rules), secondary hint labels,
links and the harness selector. Those use this small palette instead of a
single light-only set of hex values, so dark mode stays readable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Palette:
    dark: bool
    bg: str
    text: str
    heading: str
    muted: str
    subtle: str
    link: str
    disabled: str
    field: str
    code_bg: str
    rule: str
    selection_bg: str
    selection_fg: str


LIGHT = Palette(
    dark=False,
    bg="#ffffff",
    text="#1f2328",
    heading="#0b3d77",
    muted="#57606a",
    subtle="#444444",
    link="#0b5cff",
    disabled="#999999",
    field="#222222",
    code_bg="#eef2f7",
    rule="#c8d1da",
    selection_bg="#cfe3ff",
    selection_fg="#1f2328",
)

DARK = Palette(
    dark=True,
    bg="#1e1e1e",
    text="#e8eaed",
    heading="#8ab4f8",
    muted="#a9b2bd",
    subtle="#c0c7cf",
    link="#6cb6ff",
    disabled="#8b949e",
    field="#e8eaed",
    code_bg="#2e3238",
    rule="#59616b",
    selection_bg="#3a4a5e",
    selection_fg="#ffffff",
)


def _luminance(rgb: tuple[int, int, int]) -> float:
    return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 65535.0


def is_dark(widget: Any = None) -> bool:
    """Return True when the active macOS/Tk appearance has a dark background."""
    if widget is not None:
        for color in ("systemTextBackgroundColor",):
            try:
                return _luminance(tuple(int(v) for v in widget.winfo_rgb(color))) < 0.5
            except Exception:
                pass
        try:
            background = widget.cget("background")
            if background:
                return _luminance(tuple(int(v) for v in widget.winfo_rgb(background))) < 0.5
        except Exception:
            pass
    return False


def palette_for(widget: Any = None) -> Palette:
    return DARK if is_dark(widget) else LIGHT
