"""Build a self-contained macOS .app bundle (Organize GUI.app) with a native .icns icon."""

from __future__ import annotations

import math
import plistlib
import shutil
import stat
import struct
import subprocess
import sys
import sysconfig
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organize_gui import __version__  # noqa: E402  (single source of truth for the version)
from organize_gui.harness_runtime import (  # noqa: E402
    HARNESS_MANIFEST_PATH,
    compute_harness_digest,
    load_harness_manifest,
)

APP_NAME = "Organize GUI"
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
    """Render a crisp macOS squircle-style icon for organize-gui."""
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


def _copy_runtime_package(source: Path, destination: Path, *, extra_files: tuple[str, ...] = ()) -> None:
    """Copy only runtime Python modules (and selected data) into the bundle.

    Tests, docs, caches, demo artifacts and packaging metadata never belong in
    the shipped app, even if they appear beside the source package.
    """
    if not source.is_dir():
        raise SystemExit(f"Runtime package directory is missing: {source}")
    destination.mkdir(parents=True, exist_ok=True)
    copied = 0
    for path in sorted(source.rglob("*.py")):
        relative = path.relative_to(source)
        if any(part in {"__pycache__", "tests", "test"} for part in relative.parts):
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        copied += 1
    for name in extra_files:
        origin = source / name
        if not origin.is_file():
            raise SystemExit(f"Required runtime file is missing: {origin}")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origin, target)
    if copied == 0:
        raise SystemExit(f"No runtime Python modules found in {source}")


def build_app() -> Path:
    if APP_BUNDLE.exists():
        shutil.rmtree(APP_BUNDLE)

    contents = APP_BUNDLE / "Contents"
    macos_dir = contents / "MacOS"
    resources_dir = contents / "Resources"
    bundled_app_dir = resources_dir / "app"

    macos_dir.mkdir(parents=True)
    resources_dir.mkdir(parents=True)

    # Bundle only runtime organize_gui modules + the pinned manifest. Tests,
    # docs, caches, demo material and packaging metadata are never copied.
    _copy_runtime_package(
        ROOT / "organize_gui",
        bundled_app_dir / "organize_gui",
        extra_files=("harness_manifest.json",),
    )
    for required in (
        "gui.py",
        "__main__.py",
        "harness_runtime.py",
        "harness_manifest.json",
        "ui/__init__.py",
        "ui/guard.py",
    ):
        if not (bundled_app_dir / "organize_gui" / required).is_file():
            raise SystemExit(f"Runtime package is incomplete: missing organize_gui/{required}")

    # The harness lives in a separate Git repository and is installed as an
    # external dependency. Locate the installed package (never a copy inside
    # this repo), ship it next to organize_gui, and verify the bundled copy
    # against the pinned manifest.
    try:
        import organize_harness
    except ImportError as exc:  # pragma: no cover - environment setup error
        raise SystemExit(
            "organize-harness is not installed. Run: python -m pip install organize-harness==1.0.0"
        ) from exc
    harness_src = Path(organize_harness.__file__).resolve().parent
    if harness_src == ROOT or ROOT in harness_src.parents:
        raise SystemExit(
            "organize_harness must come from the external dependency, not from this repo: "
            f"{harness_src}"
        )
    _copy_runtime_package(harness_src, bundled_app_dir / "organize_harness")
    manifest = load_harness_manifest(HARNESS_MANIFEST_PATH)
    bundled_digest = compute_harness_digest(bundled_app_dir / "organize_harness")
    if bundled_digest != manifest["sha256"]:
        raise SystemExit(
            "Bundled organize_harness digest does not match harness_manifest.json; "
            "run scripts/update_harness_integrity.py after intentional harness changes."
        )

    # Generate AppIcon.icns
    _build_icns(resources_dir / "AppIcon.icns")

    # Ship attribution alongside the binary. macOS app bundles are commonly
    # redistributed; keeping the upstream MIT notice inside the bundle makes
    # the attribution requirement explicit rather than implied.
    for legal_name in ("LICENSE", "THIRD_PARTY_LICENSES"):
        legal_source = ROOT / legal_name
        if legal_source.is_file():
            shutil.copy2(legal_source, resources_dir / legal_name)

    # Write Info.plist
    info_plist = {
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleIdentifier": "dev.organizegui.app",
        "CFBundleVersion": VERSION,
        "CFBundleShortVersionString": VERSION,
        "CFBundleExecutable": APP_NAME,
        "CFBundleIconFile": "AppIcon",
        "CFBundlePackageType": "APPL",
        "NSHumanReadableCopyright": (
            "MIT License. Powered by tfeldmann/organize (MIT License). "
            "See Contents/Resources/THIRD_PARTY_LICENSES."
        ),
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

    # Build native Mach-O launcher (shows 'Organize GUI' instead of 'Python' in menu bar/Dock)
    launcher = macos_dir / APP_NAME
    if not _compile_macho_launcher(launcher):
        _write_shell_launcher(launcher, sys.executable)
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return APP_BUNDLE


def _compile_macho_launcher(
    launcher: Path,
    *,
    include_dir: str | None = None,
    py_prefix: Path | None = None,
    py_dylib: Path | None = None,
    rpath_dir: str | None = None,
    tcl_dir: str = "tcl8.6",
    tk_dir: str = "tk8.6",
) -> bool:
    """Compile a tiny C Mach-O binary embedding libpython so macOS displays 'Organize GUI'.

    By default it links the interpreter running this script (developer build).
    ``scripts/build_release.py`` passes the bundled standalone runtime instead;
    at launch the binary prefers ``Contents/Resources/python`` when present.
    """
    if sys.platform != "darwin":
        return False
    clang = shutil.which("clang") or "/usr/bin/clang"
    if not Path(clang).exists():
        return False

    if include_dir is None:
        include_dir = sysconfig.get_path("include")
    if not include_dir or not (Path(include_dir) / "Python.h").exists():
        return False

    if py_prefix is None:
        py_prefix = Path(sys.prefix)
    if py_dylib is None:
        py_dylib = py_prefix / "Python"
    if not py_dylib.exists():
        return False

    if rpath_dir is None:
        rpath_dir = str(py_prefix.parent.parent)
    c_source = r'''
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <limits.h>
#include <libgen.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef PY_PREFIX
#error "PY_PREFIX must be defined"
#endif
#ifndef BUNDLED_TCL
#define BUNDLED_TCL "tcl8.6"
#endif
#ifndef BUNDLED_TK
#define BUNDLED_TK "tk8.6"
#endif

static void prepend_env_path(const char *name, const char *prefix) {
    const char *cur = getenv(name);
    if (!cur || !cur[0]) {
        setenv(name, prefix, 1);
        return;
    }
    size_t len = strlen(prefix) + 1 + strlen(cur) + 1;
    char *buf = (char *)malloc(len);
    if (!buf) return;
    snprintf(buf, len, "%s:%s", prefix, cur);
    setenv(name, buf, 1);
    free(buf);
}

static void ensure_dir(const char *path) {
    mkdir(path, 0755);
}

int main(int argc, char **argv) {
    char exe_raw[PATH_MAX];
    uint32_t size = sizeof(exe_raw);
    if (_NSGetExecutablePath(exe_raw, &size) != 0) {
        strncpy(exe_raw, argv[0], sizeof(exe_raw) - 1);
        exe_raw[sizeof(exe_raw) - 1] = '\0';
    }
    char exe_real[PATH_MAX];
    if (!realpath(exe_raw, exe_real)) {
        strncpy(exe_real, exe_raw, sizeof(exe_real) - 1);
        exe_real[sizeof(exe_real) - 1] = '\0';
    }

    /* Contents/MacOS/<executable> -> Contents -> app_dir */
    char *macos_dir = dirname(exe_real);
    char *contents_dir = dirname(macos_dir);
    char res_app[PATH_MAX];
    snprintf(res_app, sizeof(res_app), "%s/Resources/app", contents_dir);

    /* Self-contained release: Contents/Resources/python is a relocatable
       CPython with Tcl/Tk and every dependency installed. Developer builds
       have no such folder and use the build machine's interpreter. */
    char py_home[PATH_MAX];
    snprintf(py_home, sizeof(py_home), "%s/Resources/python", contents_dir);
    struct stat home_st;
    int bundled_runtime = stat(py_home, &home_st) == 0 && S_ISDIR(home_st.st_mode);

    const char *home = getenv("HOME");
    if (home && home[0]) {
        char path_prefix[2048];
        snprintf(path_prefix, sizeof(path_prefix),
                 "/opt/homebrew/bin:/usr/local/bin:%s/.local/bin:%s/.pyenv/shims:/usr/bin:/bin:/usr/sbin:/sbin",
                 home, home);
        prepend_env_path("PATH", path_prefix);

        if (!isatty(STDERR_FILENO)) {
            char log_dir[PATH_MAX];
            char log_file[PATH_MAX];
            snprintf(log_dir, sizeof(log_dir), "%s/Library/Logs", home);
            ensure_dir(log_dir);
            snprintf(log_file, sizeof(log_file), "%s/organize-gui.log", log_dir);
            freopen(log_file, "a", stderr);
        }
    }

    if (bundled_runtime) {
        char lib_path[PATH_MAX];
        setenv("PYTHONHOME", py_home, 1);
        /* Tcl looks for init.tcl next to the *executable*, which is this
           launcher, so point Tcl/Tk at the bundled scripts explicitly. */
        snprintf(lib_path, sizeof(lib_path), "%s/lib/" BUNDLED_TCL, py_home);
        setenv("TCL_LIBRARY", lib_path, 1);
        snprintf(lib_path, sizeof(lib_path), "%s/lib/" BUNDLED_TK, py_home);
        setenv("TK_LIBRARY", lib_path, 1);
        /* Never pick up ~/.local packages; never write .pyc into the
           (code-signed) bundle. */
        setenv("PYTHONNOUSERSITE", "1", 1);
        setenv("PYTHONDONTWRITEBYTECODE", "1", 1);
    } else {
        setenv("PYTHONHOME", PY_PREFIX, 1);
    }
    prepend_env_path("PYTHONPATH", res_app);

    /* Build arguments: [argv[0], "-m", "organize_gui", ...] */
    int max_args = argc + 4;
    wchar_t **wargv = (wchar_t **)calloc((size_t)max_args, sizeof(wchar_t *));
    if (!wargv) return 1;

    int py_argc = 0;
    wargv[py_argc++] = Py_DecodeLocale(exe_real, NULL);
    wargv[py_argc++] = Py_DecodeLocale("-m", NULL);
    wargv[py_argc++] = Py_DecodeLocale("organize_gui", NULL);

    if (argc >= 2) {
        struct stat st;
        if (argv[1][0] != '-' && stat(argv[1], &st) == 0 && S_ISREG(st.st_mode)) {
            wargv[py_argc++] = Py_DecodeLocale("-c", NULL);
            wargv[py_argc++] = Py_DecodeLocale(argv[1], NULL);
        } else {
            for (int i = 1; i < argc; i++) {
                wargv[py_argc++] = Py_DecodeLocale(argv[i], NULL);
            }
        }
    }

    return Py_Main(py_argc, wargv);
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        src_path = Path(tmp) / "launcher.c"
        src_path.write_text(c_source, encoding="utf-8")
        cmd = [
            clang,
            "-O2",
            f"-I{include_dir}",
            f"-DPY_PREFIX=\"{py_prefix}\"",
            f"-DBUNDLED_TCL=\"{tcl_dir}\"",
            f"-DBUNDLED_TK=\"{tk_dir}\"",
            str(src_path),
            str(py_dylib),
            f"-Wl,-rpath,{rpath_dir}",
            "-o",
            str(launcher),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            print(f"Warning: C launcher compile failed, falling back to shell script:\n{proc.stderr}")
            return False
    return True


def _write_shell_launcher(launcher: Path, python_exe: str) -> None:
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

LOG_FILE="$HOME/Library/Logs/organize-gui.log"
mkdir -p "$(dirname "$LOG_FILE")"

if [ "$#" -ge 1 ] && [ -f "$1" ]; then
  exec "$PYTHON_BIN" -m organize_gui -c "$1" 2>>"$LOG_FILE"
else
  exec "$PYTHON_BIN" -m organize_gui 2>>"$LOG_FILE"
fi
"""
    launcher.write_text(launcher_code, encoding="utf-8")


if __name__ == "__main__":
    built = build_app()
    print(f"Built macOS app bundle: {built}")
