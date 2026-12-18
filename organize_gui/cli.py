"""CLI entrypoint for organize-gui (launches native GUI)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable

from organize_gui import __version__
from organize_gui.config import discover_config_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="organize-gui",
        description="Lightweight native GUI editor for tfeldmann/organize",
    )
    parser.add_argument(
        "-c",
        "--config",
        type=str,
        default=None,
        help="Path to organize config.yaml (auto-detected if omitted)",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Check the runtime (Python, Tk, PyYAML, harness, organize engine) and exit",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def self_test() -> int:
    """Print one line per runtime dependency; non-zero exit if any is broken.

    Used by ``scripts/build_release.py`` to verify the self-contained .app
    from inside its own launcher, and handy for bug reports.
    """
    failures = 0

    def check(name: str, probe: Callable[[], str]) -> None:
        nonlocal failures
        try:
            print(f"ok    {name}: {probe()}")
        except Exception as exc:  # noqa: BLE001 — report every failure
            failures += 1
            print(f"FAIL  {name}: {type(exc).__name__}: {exc}")

    def python_info() -> str:
        return f"{sys.version.split()[0]} ({sys.prefix})"

    def yaml_info() -> str:
        import yaml

        return yaml.__version__

    def harness_info() -> str:
        from organize_gui.harness_runtime import verify_builtin_harness

        package_dir, manifest = verify_builtin_harness()
        return f"{manifest.get('version', '?')} verified ({package_dir})"

    def tk_info() -> str:
        import tkinter

        root = tkinter.Tk()
        try:
            root.withdraw()
            return f"{tkinter.TkVersion} ({root.tk.call('tk', 'windowingsystem')})"
        finally:
            root.destroy()

    def engine_info() -> str:
        from organize_gui.engine import resolve_engine

        engine = resolve_engine().engine
        if engine is None:
            raise RuntimeError("no usable organize engine found")
        return f"{engine.version} [{engine.source.value}] {engine.path}"

    print(f"organize-gui {__version__} self-test")
    for name, probe in (
        ("python", python_info),
        ("pyyaml", yaml_info),
        ("harness", harness_info),
        ("tk", tk_info),
        ("engine", engine_info),
    ):
        check(name, probe)
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    config_path: Path = discover_config_path(args.config)

    from organize_gui.gui import run_gui

    return run_gui(config_path=config_path)


if __name__ == "__main__":
    sys.exit(main())
