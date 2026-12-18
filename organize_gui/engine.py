"""Resolve, validate, and persist the ``organize`` engine binary.

The GUI never hard-codes a single engine location. Resolution follows this
priority order:

1. **Custom path** -- a path stored by the user in
   ``~/.config/organize-gui/engine.json`` (Settings -> Engine / Binary Path).
   This is for power users who already manage ``organize`` with pipx, uv, or
   a system Python installation.
2. **Bundled virtualenv** -- the isolated venv created by the Homebrew
   formula (``<libexec>/bin/organize``) or shipped inside a packaged
   ``Organize GUI.app`` (``Contents/Resources/venv/bin/organize``).
3. **System PATH** -- ``shutil.which("organize")``, used only when no usable
   bundled engine exists.

Every candidate is validated by running ``<binary> --version``; the parsed
version is what the Settings window and the About footer display. An invalid
custom path is reported to the caller and the resolver falls back to the
bundled engine, so a stale preference can never make the app silent or
unusable.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from organize_gui.config import migrated_config_path, subprocess_env
from organize_gui.fsutil import atomic_write_text

#: Environment override used by packagers/tests to point at a bundled engine.
BUNDLED_ENGINE_ENV = "ORGANIZE_GUI_BUNDLED_ENGINE"

#: ``organize --version`` must answer quickly; it is only an import check.
VERSION_TIMEOUT_SECONDS = 5

#: User preference file. Kept separate from organize's own config.yaml so the
#: GUI never writes into ``~/.config/organize/``.
ENGINE_SETTINGS_PATH = migrated_config_path("engine.json")

_VERSION_BODY = r"\d+\.\d+(?:\.\d+)?(?:[-+]?[0-9A-Za-z][0-9A-Za-z.+-]*)?"
_ORGANIZE_VERSION_RE = re.compile(
    rf"organize\b[^\d]{{0,20}}v?({_VERSION_BODY})",
    re.IGNORECASE,
)
_ANY_VERSION_RE = re.compile(rf"\bv?({_VERSION_BODY})\b")


class EngineSource(str, Enum):
    """Where the active executable came from."""

    CUSTOM = "custom"
    BUNDLED = "bundled"
    PATH = "path"


class EngineError(str, Enum):
    """Machine-readable validation failures, translated by the GUI."""

    NOT_FOUND = "not_found"
    NOT_EXECUTABLE = "not_executable"
    TIMEOUT = "timeout"
    RUN_FAILED = "run_failed"
    BAD_OUTPUT = "bad_output"


@dataclass(frozen=True)
class EngineInfo:
    """A candidate engine plus the result of its ``--version`` probe."""

    path: Path
    source: EngineSource = EngineSource.PATH
    version: str = ""
    error: EngineError | None = None
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.version)


@dataclass(frozen=True)
class EngineResolution:
    """The best usable engine (if any) and any validation warnings."""

    engine: EngineInfo | None
    custom_path: str = ""
    custom_error: EngineInfo | None = None
    bundled_errors: tuple[EngineInfo, ...] = ()

    @property
    def ok(self) -> bool:
        return self.engine is not None


def parse_organize_version(output: str) -> str | None:
    """Extract ``3.4.0`` from ``organize v3.4.0`` (or a plain version line).

    Older organize releases printed ``organize, version 3.x.x``; some package
    managers print a bare version. The "organize" prefix is preferred so a
    warning line containing a Python version cannot win the match.
    """
    for pattern in (_ORGANIZE_VERSION_RE, _ANY_VERSION_RE):
        match = pattern.search(output)
        if match:
            return match.group(1)
    return None


def _normalize_binary_path(raw: str | os.PathLike[str]) -> Path:
    """Expand ``~``/relative input into an absolute path.

    A bare command name (``organize``) is accepted as a convenience and is
    resolved through PATH, mirroring what a terminal would do.
    """
    text = os.fspath(raw).strip()
    candidate = Path(text).expanduser()
    if not candidate.is_absolute():
        located = shutil.which(text)
        if located:
            candidate = Path(located)
    try:
        # Keep symlinks (e.g. ~/.local/bin/organize -> pipx venv): an absolute
        # symlink keeps working across pipx/uv upgrades, whereas the resolved
        # versioned target can disappear. launchd only needs an absolute path.
        return candidate.absolute()
    except OSError:
        return candidate


def inspect_engine(path: str | os.PathLike[str], *, source: EngineSource = EngineSource.PATH) -> EngineInfo:
    """Validate one executable by running ``<path> --version``.

    Never raises: missing files, permission errors, timeouts, and bad output
    are returned as an :class:`EngineInfo` carrying an :class:`EngineError`.
    """
    candidate = _normalize_binary_path(path)

    try:
        if not candidate.is_file():
            return EngineInfo(candidate, source, error=EngineError.NOT_FOUND)
        if not os.access(candidate, os.X_OK):
            return EngineInfo(candidate, source, error=EngineError.NOT_EXECUTABLE)
    except OSError as exc:
        return EngineInfo(candidate, source, error=EngineError.NOT_FOUND, detail=str(exc))

    try:
        proc = subprocess.run(
            [str(candidate), "--version"],
            capture_output=True,
            text=True,
            timeout=VERSION_TIMEOUT_SECONDS,
            check=False,
            env=subprocess_env(),
        )
    except subprocess.TimeoutExpired:
        return EngineInfo(candidate, source, error=EngineError.TIMEOUT)
    except OSError as exc:
        return EngineInfo(candidate, source, error=EngineError.NOT_EXECUTABLE, detail=str(exc))

    output = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()
    if proc.returncode != 0:
        detail = output[-800:] if output else f"exit code {proc.returncode}"
        return EngineInfo(candidate, source, error=EngineError.RUN_FAILED, detail=detail)

    version = parse_organize_version(output)
    if not version:
        return EngineInfo(candidate, source, error=EngineError.BAD_OUTPUT, detail=output[-800:])
    return EngineInfo(candidate, source, version=version)


def _app_contents_dir() -> Path | None:
    """Return the enclosing ``.app/Contents`` directory, if running in one."""
    roots = [Path(sys.executable).resolve(), Path(__file__).resolve()]
    for root in roots:
        for parent in root.parents:
            if parent.name == "Contents":
                return parent
    return None


def _candidate_venv_roots() -> list[Path]:
    """All plausible isolated environments that may contain the engine."""
    roots: list[Path] = []

    def add(candidate: Path) -> None:
        try:
            normalized = candidate.expanduser().resolve()
        except OSError:
            normalized = candidate.expanduser().absolute()
        if normalized not in roots:
            roots.append(normalized)

    # Running from an activated/installed venv (including formula libexec).
    # This also covers pip/uv installs where organize lives beside the GUI.
    add(Path(sys.prefix))

    # Source checkouts / editable installs.
    module_path = Path(__file__).resolve()
    for parent in module_path.parents:
        if (parent / "pyvenv.cfg").is_file():
            add(parent)
            break
    for parent in module_path.parents[:4]:
        add(parent / ".venv")

    # Packaged .app payloads. The Homebrew formula uses libexec instead, but
    # third-party .app builders can bundle a venv under Resources.
    contents = _app_contents_dir()
    if contents is not None:
        add(contents / "Resources" / "venv")
        add(contents / "Resources" / "app" / "venv")

    return roots


def bundled_engine_candidates() -> list[Path]:
    """Return bundled engine paths in priority order (deduplicated)."""
    candidates: list[Path] = []

    override = os.environ.get(BUNDLED_ENGINE_ENV, "").strip()
    if override:
        candidates.append(_normalize_binary_path(override))

    for root in _candidate_venv_roots():
        candidates.append(root / "bin" / "organize")

    deduped: list[Path] = []
    for candidate in candidates:
        if candidate not in deduped:
            deduped.append(candidate)
    return deduped


def load_custom_engine_path(path: Path | None = None) -> str:
    """Read the persisted custom engine path (empty string when unset)."""
    settings_path = path or ENGINE_SETTINGS_PATH
    try:
        raw = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(raw, dict):
        return ""
    value = raw.get("binary_path", "")
    return str(value).strip() if value is not None else ""


def save_custom_engine_path(binary_path: str | None, path: Path | None = None) -> None:
    """Persist (or clear) the custom engine path atomically with mode 0600.

    This file is owned by organize-gui. It is deliberately not organize's
    ``config.yaml`` and is never written unless the user saves the setting.
    """
    settings_path = path or ENGINE_SETTINGS_PATH
    value = str(binary_path or "").strip()
    if not value:
        settings_path.unlink(missing_ok=True)
        return

    payload = json.dumps({"binary_path": value}, ensure_ascii=False, indent=2)
    atomic_write_text(settings_path, payload, mode=0o600)


def resolve_engine(
    custom_path: str | None = None,
    *,
    settings_path: Path | None = None,
) -> EngineResolution:
    """Resolve the engine using custom -> bundled -> PATH priority.

    ``custom_path`` overrides the persisted preference when provided. Pass an
    empty string to explicitly ignore it (useful for tests); pass ``None`` to
    read ``engine.json``.
    """
    wanted_custom = (
        load_custom_engine_path(settings_path) if custom_path is None else str(custom_path).strip()
    )

    custom_error: EngineInfo | None = None
    if wanted_custom:
        inspected = inspect_engine(wanted_custom, source=EngineSource.CUSTOM)
        if inspected.ok:
            return EngineResolution(engine=inspected, custom_path=wanted_custom)
        custom_error = inspected

    bundled_errors: list[EngineInfo] = []
    for candidate in bundled_engine_candidates():
        inspected = inspect_engine(candidate, source=EngineSource.BUNDLED)
        if inspected.ok:
            return EngineResolution(
                engine=inspected,
                custom_path=wanted_custom,
                custom_error=custom_error,
                bundled_errors=tuple(bundled_errors),
            )
        # Missing candidate paths are expected (not every layout applies), so
        # only remember candidates that existed but failed validation.
        if inspected.error is not EngineError.NOT_FOUND:
            bundled_errors.append(inspected)

    on_path = shutil.which("organize")
    if on_path:
        inspected = inspect_engine(on_path, source=EngineSource.PATH)
        if inspected.ok:
            return EngineResolution(
                engine=inspected,
                custom_path=wanted_custom,
                custom_error=custom_error,
                bundled_errors=tuple(bundled_errors),
            )
        bundled_errors.append(inspected)

    return EngineResolution(
        engine=None,
        custom_path=wanted_custom,
        custom_error=custom_error,
        bundled_errors=tuple(bundled_errors),
    )


# --- process-wide active engine --------------------------------------------
#
# Resolving runs ``<candidate> --version`` for every candidate (each a fresh
# Python interpreter start). The GUI resolves once at startup and again only
# when the user changes the engine setting, then pins the result here so every
# check/sim/run, rule generation and launchd registration reuses it instead of
# re-probing, and always uses the same engine the Settings window shows.

_pinned_engine: EngineInfo | None = None


def pin_active_engine(engine: EngineInfo | None) -> None:
    """Pin (or with ``None`` un-pin) the engine :func:`active_engine_path` returns."""
    global _pinned_engine
    _pinned_engine = engine


def active_engine_path() -> str | None:
    """Return the pinned engine if it still exists, else resolve afresh."""
    pinned = _pinned_engine
    if pinned is not None and pinned.ok:
        try:
            if pinned.path.is_file():
                return str(pinned.path)
        except OSError:
            pass
    engine = resolve_engine().engine
    return str(engine.path) if engine is not None else None
