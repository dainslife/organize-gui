#!/usr/bin/env python3
"""Run the test-suite with every Tk GUI test in its own process.

Why: the app is one ``tk.Tk`` root, so every GUI test creates and destroys a
root. Tk's macOS (aqua) backend crashes the whole interpreter with SIGSEGV or
SIGBUS after enough root create/destroy cycles in one process, at a random
test, which made the macOS CI jobs fail about half the time even though no
test was wrong. The shipped app only ever creates one root, so it is not
affected. Giving each GUI test a fresh interpreter keeps every test and every
assertion while removing the accumulated Tk state.

Non-GUI test modules still run together in one process. Without a display
(e.g. Linux CI) the GUI tests all skip, so they also run in one process.

Usage: ``python3 scripts/run_tests.py`` (exit status 0 only if all passed).
``python3 -m unittest discover -s tests -v`` still works for a quick local run.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"

_LIST_IDS = """
import sys, unittest
suite = unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:])
def walk(s):
    for t in s:
        if isinstance(t, unittest.TestSuite):
            yield from walk(t)
        else:
            yield t.id()
print("\\n".join(walk(suite)))
"""

_DISPLAY_CHECK = "import tk_support, sys; r = tk_support.display_error(); print(r or ''); sys.exit(0 if r is None else 1)"


def _env() -> dict[str, str]:
    env = dict(os.environ)
    parts = [str(TESTS), str(ROOT)]
    if env.get("PYTHONPATH"):
        parts.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(parts)
    return env


def _python(*args: str) -> list[str]:
    # faulthandler prints the Python stack if a test still crashes natively.
    return [sys.executable, "-X", "faulthandler", *args]


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        env=_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )


def _describe(returncode: int) -> str:
    if returncode < 0:
        try:
            return f"crashed ({signal.Signals(-returncode).name})"
        except ValueError:
            return f"crashed (signal {-returncode})"
    return f"exit {returncode}"


def _modules() -> tuple[list[str], list[str]]:
    gui, plain = [], []
    for path in sorted(TESTS.glob("test_*.py")):
        (gui if "tkinter" in path.read_text(encoding="utf-8") else plain).append(path.stem)
    return gui, plain


def main() -> int:
    gui, plain = _modules()
    failures: list[str] = []

    def batch(label: str, modules: list[str]) -> None:
        if not modules:
            return
        print(f"== {label}: {len(modules)} modules in one process", flush=True)
        result = _run(_python("-m", "unittest", "-v", *modules))
        print(result.stdout, end="", flush=True)
        if result.returncode != 0:
            failures.append(f"{label} ({_describe(result.returncode)})")

    batch("non-GUI tests", plain)

    display = _run(_python("-c", _DISPLAY_CHECK))
    if display.returncode != 0:
        print(f"== GUI tests will skip: {display.stdout.strip() or 'no Tk display'}", flush=True)
        batch("GUI tests", gui)
    else:
        listed = _run(_python("-c", _LIST_IDS, *gui))
        if listed.returncode != 0:
            print(listed.stdout, flush=True)
            failures.append(f"listing GUI tests ({_describe(listed.returncode)})")
            ids: list[str] = []
        else:
            ids = [line for line in listed.stdout.splitlines() if line.strip()]
        print(f"== GUI tests: {len(ids)} tests, one process each", flush=True)
        start = time.monotonic()
        for test_id in ids:
            result = _run(_python("-m", "unittest", "-v", test_id))
            if result.returncode == 0:
                status = "skipped" if "skipped" in result.stdout else "ok"
                print(f"{test_id} ... {status}", flush=True)
            else:
                print(f"{test_id} ... FAILED, {_describe(result.returncode)}", flush=True)
                print(result.stdout, flush=True)
                failures.append(f"{test_id} ({_describe(result.returncode)})")
        print(f"== GUI tests took {time.monotonic() - start:.1f}s", flush=True)

    if failures:
        print("\nFAILED:", flush=True)
        for item in failures:
            print(f"  {item}", flush=True)
        return 1
    print("\nAll tests passed.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
