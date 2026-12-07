"""CLI entrypoint for organize-gui (launches native GUI by default)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from organize_gui import __version__
from organize_gui.config import discover_config_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="organize-gui",
        description="Lightweight GUI (and optional TUI) editor for tfeldmann/organize",
    )
    parser.add_argument(
        "-c",
        "--config",
        type=str,
        default=None,
        help="Path to organize config.yaml (auto-detected if omitted)",
    )
    parser.add_argument(
        "--tui",
        action="store_true",
        help="Launch terminal TUI instead of the default GUI window",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config_path: Path = discover_config_path(args.config)

    if args.tui:
        from organize_gui.tui import run_tui

        return run_tui(config_path=config_path)

    from organize_gui.gui import run_gui

    return run_gui(config_path=config_path)


if __name__ == "__main__":
    sys.exit(main())
