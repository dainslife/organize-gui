"""Shared Tk display probe for the GUI tests.

Creating and destroying a ``Tk()`` root is not free on macOS: Tk's aqua
backend crashes the interpreter (SIGSEGV / SIGBUS) after enough root
create/destroy cycles in one process. The GUI tests used to create a throwaway
probe root in every ``setUp`` just to see whether a display exists, doubling
the number of roots. Probe once per process instead.
"""

from __future__ import annotations

from functools import lru_cache

try:
    import tkinter as tk
except ImportError:  # pragma: no cover - depends on the Python build
    tk = None  # type: ignore[assignment]


@lru_cache(maxsize=1)
def display_error() -> str | None:
    """Return why Tk cannot open a window here, or ``None`` if it can."""
    if tk is None:
        return "tkinter not available"
    try:
        probe = tk.Tk()
    except tk.TclError as exc:
        return f"no display: {exc}"
    probe.destroy()
    return None


def skip_without_display(test) -> None:
    """``skipTest`` when no Tk display is available (probed once per process)."""
    reason = display_error()
    if reason is not None:
        test.skipTest(reason)
