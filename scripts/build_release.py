#!/usr/bin/env python3
"""Build the self-contained release DMG: ``dist/organize-gui-<ver>-macos-<arch>.dmg``.

The DMG holds ``Organize GUI.app`` with **every runtime dependency inside it**,
so dragging the app to /Applications is the whole installation:

* a relocatable CPython (python-build-standalone, fetched with ``uv``) with
  Tcl/Tk, in ``Contents/Resources/python``,
* PyYAML and the ``organize`` engine (``organize-tool``) installed into it,
* the pinned ``organize-harness`` copy (SHA-256 checked by build_app.py),
* the app's own runtime modules.

Only what is needed to run is shipped: headers, static libraries, pip,
IDLE/turtle/test packages, Tk demos, man pages, unused launch scripts and
``__pycache__`` folders are left out. Bytecode is precompiled with
``unchecked-hash`` so the read-only, code-signed bundle never needs writes.

Python 3.12 is used on purpose: the 3.13+ standalone builds ship Tk 9.0,
which crashed the GUI test-suite (SIGSEGV) where Tk 8.6 passes all tests.

Requirements: macOS, ``uv``, Xcode command line tools (clang, codesign),
``organize-harness`` installed in the interpreter running this script.

Usage: ``python3 scripts/build_release.py``
"""

from __future__ import annotations

import os
import platform
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build_app  # noqa: E402  (scripts/ is this file's own directory)

from organize_gui import __version__  # noqa: E402

PYTHON_SERIES = "3.12"
TCL_DIR = "tcl8.6"
TK_DIR = "tk8.6"
#: The engine the GUI drives. Kept in step with the Homebrew formula pin.
#: ``pyobjc-framework-Cocoa`` is the only part of PyObjC that is used: it
#: provides ``Foundation`` for send2trash's native macOS backend.
RUNTIME_REQUIREMENTS = ("organize-tool==3.4.0", "PyYAML>=6.0.4", "pyobjc-framework-Cocoa")
#: organize-tool requires ``send2trash[nativelib]``, which pulls the full
#: ``pyobjc`` meta package (~150 framework bindings, none imported). A marker
#: that never matches removes it; the Cocoa binding above stays.
RUNTIME_OVERRIDES = ("pyobjc; sys_platform == 'never'",)

DIST = ROOT / "dist"
BUILD = ROOT / "build" / "release"

# --- pruning rules: everything here is not needed to run the app -------------

#: Top-level folders of the standalone runtime that are dropped.
PRUNE_TOP = ("include", "share")
#: Entries under ``lib/``.
PRUNE_LIB = ("pkgconfig", "itcl4.2.4")
#: Stdlib packages that only serve development/teaching.
PRUNE_STDLIB = (
    "test",
    "idlelib",
    "ensurepip",
    "turtledemo",
    "lib2to3",
    "pydoc_data",
    "tkinter/test",
    f"config-{PYTHON_SERIES}-darwin",
    "turtle.py",
    "__phello__",
)
#: Tk/Tcl folders not used by a running app.
PRUNE_TCLTK = (f"{TK_DIR}/demos", f"{TK_DIR}/images")
#: Installer tooling removed from site-packages once dependencies are in.
PRUNE_SITE_PREFIXES = ("pip", "setuptools", "_distutils_hack", "distutils-precedence.pth", "wheel")
#: Only these stay in ``bin/`` (plus the generated ``organize`` wrapper).
KEEP_BIN = (f"python{PYTHON_SERIES}", "python3", "python")

ORGANIZE_WRAPPER = """#!/bin/sh
# organize engine bundled with Organize GUI.app (relocatable wrapper).
# The GUI and the launchd auto-run job both call this file by absolute path.
DIR="$(cd "$(dirname "$0")" && pwd -P)"
export PYTHONDONTWRITEBYTECODE=1
export TCL_LIBRARY="$DIR/../lib/{tcl}"
export TK_LIBRARY="$DIR/../lib/{tk}"
exec "$DIR/python{series}" -I -c 'import sys
from organize.cli import cli
sys.argv[0] = "organize"
sys.exit(cli())' "$@"
"""


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], check=True, text=True, **kwargs)


def standalone_python() -> Path:
    """Install (if needed) and return the uv-managed standalone CPython prefix."""
    if shutil.which("uv") is None:
        raise SystemExit("uv is required: https://docs.astral.sh/uv/")
    run(["uv", "python", "install", PYTHON_SERIES])
    found = subprocess.run(
        ["uv", "python", "find", "--managed-python", PYTHON_SERIES],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    prefix = Path(found).resolve().parent.parent
    for required in (f"lib/libpython{PYTHON_SERIES}.dylib", f"lib/{TCL_DIR}/init.tcl", f"include/python{PYTHON_SERIES}/Python.h"):
        if not (prefix / required).exists():
            raise SystemExit(f"Not a usable standalone CPython (missing {required}): {prefix}")
    return prefix


def _remove(path: Path) -> int:
    """Delete a file/dir/symlink; return the bytes freed."""
    if not path.exists() and not path.is_symlink():
        return 0
    if path.is_dir() and not path.is_symlink():
        size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())
        shutil.rmtree(path)
        return size
    size = path.lstat().st_size
    path.unlink()
    return size


def install_runtime(source: Path, runtime: Path) -> None:
    shutil.copytree(source, runtime, symlinks=True)
    py = runtime / "bin" / f"python{PYTHON_SERIES}"
    overrides = BUILD / "overrides.txt"
    overrides.parent.mkdir(parents=True, exist_ok=True)
    overrides.write_text("\n".join(RUNTIME_OVERRIDES) + "\n", encoding="utf-8")
    run([
        "uv", "pip", "install", "--python", py, "--no-cache",
        "--break-system-packages", "--override", overrides, *RUNTIME_REQUIREMENTS,
    ])


def write_engine_wrapper(runtime: Path) -> Path:
    wrapper = runtime / "bin" / "organize"
    wrapper.write_text(
        ORGANIZE_WRAPPER.format(tcl=TCL_DIR, tk=TK_DIR, series=PYTHON_SERIES), encoding="utf-8"
    )
    wrapper.chmod(0o755)
    return wrapper


def prune_runtime(runtime: Path) -> int:
    freed = 0
    stdlib = runtime / "lib" / f"python{PYTHON_SERIES}"
    site = stdlib / "site-packages"
    for name in PRUNE_TOP:
        freed += _remove(runtime / name)
    for name in PRUNE_LIB:
        freed += _remove(runtime / "lib" / name)
    for name in PRUNE_STDLIB:
        freed += _remove(stdlib / name)
    for name in PRUNE_TCLTK:
        freed += _remove(runtime / "lib" / name)
    for path in list(site.iterdir()):
        if path.name.startswith(PRUNE_SITE_PREFIXES):
            freed += _remove(path)
    for path in list((runtime / "bin").iterdir()):
        if path.name not in KEEP_BIN and path.name != "organize":
            freed += _remove(path)
    for pattern in ("*.a", "*.pyc", "*.pyo"):
        for path in list(runtime.rglob(pattern)):
            freed += _remove(path)
    for path in sorted(runtime.rglob("__pycache__"), reverse=True):
        freed += _remove(path)
    # Third-party test suites are never imported at runtime.
    for path in sorted(site.rglob("tests"), reverse=True):
        if path.is_dir():
            freed += _remove(path)
    return freed


def relink_launcher(app: Path, source: Path) -> None:
    """Rebuild the Mach-O launcher against the bundled libpython."""
    launcher = app / "Contents" / "MacOS" / build_app.APP_NAME
    launcher.unlink()
    dylib = source / "lib" / f"libpython{PYTHON_SERIES}.dylib"
    ok = build_app._compile_macho_launcher(
        launcher,
        include_dir=str(source / "include" / f"python{PYTHON_SERIES}"),
        py_prefix=source,
        py_dylib=dylib,
        rpath_dir="@executable_path/../Resources/python/lib",
        tcl_dir=TCL_DIR,
        tk_dir=TK_DIR,
    )
    if not ok:
        raise SystemExit("Could not compile the native launcher (is clang installed?)")
    # uv rewrites the dylib's install name to its absolute path; point the
    # launcher at the copy inside the bundle instead.
    install_name = subprocess.run(
        ["otool", "-D", str(dylib)], check=True, capture_output=True, text=True
    ).stdout.strip().splitlines()[-1]
    run([
        "install_name_tool", "-change", install_name,
        f"@executable_path/../Resources/python/lib/libpython{PYTHON_SERIES}.dylib",
        launcher,
    ])
    bundled = app / "Contents" / "Resources" / "python" / "lib" / dylib.name
    run(["install_name_tool", "-id", f"@rpath/{dylib.name}", bundled])
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    linked = subprocess.run(["otool", "-L", str(launcher)], check=True, capture_output=True, text=True).stdout
    if str(source) in linked:
        raise SystemExit(f"Launcher still links the build machine's Python:\n{linked}")


def precompile(app: Path) -> None:
    """Compile bytecode with the *bundled* interpreter (its own magic number).

    ``unchecked-hash`` pycs are used without stat()ing sources, so startup is
    fast and Python never tries to rewrite them inside the signed bundle.
    """
    resources = app / "Contents" / "Resources"
    py = resources / "python" / "bin" / f"python{PYTHON_SERIES}"
    run([
        py, "-I", "-W", "ignore", "-m", "compileall", "-q", "-j", "0",
        "--invalidation-mode", "unchecked-hash",
        resources / "python" / "lib" / f"python{PYTHON_SERIES}", resources / "app",
    ])
    tag = f"cpython-{PYTHON_SERIES.replace('.', '')}"
    foreign = [p for p in resources.rglob("*.pyc") if f".{tag}" not in p.name]
    if foreign:
        raise SystemExit(f"Bytecode for another interpreter was found: {foreign[:3]}")


def verify(app: Path) -> None:
    """Run the app's own self-test through its launcher, isolated from the host."""
    launcher = app / "Contents" / "MacOS" / build_app.APP_NAME
    clean_env = {
        "HOME": os.environ.get("HOME", "/tmp"),
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",  # no Homebrew/pyenv/user tools
        "LANG": "en_US.UTF-8",
    }
    proc = subprocess.run(
        [str(launcher), "--self-test"], capture_output=True, text=True, env=clean_env, timeout=120
    )
    print(proc.stdout, proc.stderr, sep="")
    if proc.returncode != 0:
        raise SystemExit("Self-test of the built app failed")
    if "[bundled]" not in proc.stdout or str(app.resolve()) not in proc.stdout:
        raise SystemExit("The built app did not use its bundled organize engine")
    leaked = [line for line in proc.stdout.splitlines() if "/Library/Frameworks/" in line or "/.local/" in line]
    if leaked:
        raise SystemExit("The built app touched host Python installs:\n" + "\n".join(leaked))
    engine = app / "Contents" / "Resources" / "python" / "bin" / "organize"
    out = subprocess.run([str(engine), "--version"], capture_output=True, text=True, env=clean_env, check=True)
    print(f"bundled engine: {out.stdout.strip()}")
    verify_engine_end_to_end(app, engine, clean_env)


def verify_engine_end_to_end(app: Path, engine: Path, env: dict[str, str]) -> None:
    """Simulate and run a real rule with the bundled engine in a temp folder."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        inbox = base / "inbox"
        inbox.mkdir()
        (inbox / "report.pdf").write_bytes(b"%PDF-1.4\n")
        (inbox / "notes.txt").write_text("keep", encoding="utf-8")
        config = base / "config.yaml"
        config.write_text(
            "rules:\n"
            "  - locations: [" + str(inbox) + "]\n"
            "    filters: [{extension: pdf}]\n"
            "    actions: [{move: {dest: " + str(base / "sorted") + "/}}]\n",
            encoding="utf-8",
        )
        for action in ("check", "sim", "run"):
            subprocess.run([str(engine), action, str(config)], env=env, check=True, capture_output=True, text=True)
        if not (base / "sorted" / "report.pdf").is_file() or not (inbox / "notes.txt").is_file():
            raise SystemExit("Bundled engine end-to-end run did not move exactly the PDF")
    py = app / "Contents" / "Resources" / "python" / "bin" / f"python{PYTHON_SERIES}"
    # trash action: the native NSFileManager backend must load (no file is trashed).
    subprocess.run(
        [str(py), "-I", "-c", "import send2trash.mac.modern, macos_tags, pdfminer.pdfdocument"],
        env=env, check=True,
    )
    print("bundled engine end-to-end: check/sim/run OK, native trash backend OK")


def codesign(app: Path) -> None:
    """Ad-hoc signature (required for arm64 code; no Developer ID is used)."""
    run(["codesign", "--force", "--deep", "--sign", "-", app])
    run(["codesign", "--verify", "--deep", "--strict", app])


def make_dmg(app: Path, arch: str) -> Path:
    staging = BUILD / "dmg"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    run(["ditto", app, staging / app.name])
    (staging / "Applications").symlink_to("/Applications")
    DIST.mkdir(exist_ok=True)
    dmg = DIST / f"organize-gui-{__version__}-macos-{arch}.dmg"
    dmg.unlink(missing_ok=True)
    run([
        "hdiutil", "create", "-volname", f"Organize GUI {__version__}",
        "-srcfolder", staging, "-ov", "-format", "UDZO", "-imagekey", "zlib-level=9", dmg,
    ])
    run(["hdiutil", "verify", dmg])
    shutil.rmtree(staging)
    return dmg


def _size(path: Path) -> str:
    total = sum(p.lstat().st_size for p in path.rglob("*")) if path.is_dir() else path.stat().st_size
    return f"{total / 1024 / 1024:.1f} MB"


def main() -> int:
    if sys.platform != "darwin":
        raise SystemExit("The release DMG can only be built on macOS.")
    arch = platform.machine()  # arm64 | x86_64: the runtime matches this Mac
    source = standalone_python()

    app = build_app.build_app()  # app modules + verified harness + icon + Info.plist
    runtime = app / "Contents" / "Resources" / "python"
    install_runtime(source, runtime)
    write_engine_wrapper(runtime)
    freed = prune_runtime(runtime)
    print(f"pruned {freed / 1024 / 1024:.1f} MB of build/dev-only files")
    relink_launcher(app, source)
    precompile(app)
    codesign(app)
    verify(app)
    dmg = make_dmg(app, arch)
    print(f"\napp: {app} ({_size(app)})\ndmg: {dmg} ({_size(dmg)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
