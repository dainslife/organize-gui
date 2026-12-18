"""Configuration discovery, YAML read/write, and organize CLI runner."""

from __future__ import annotations

import copy
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

from organize_gui.fsutil import atomic_write_text

#: Shown when no usable ``organize`` engine exists (GUI runs and launchd).
ENGINE_NOT_FOUND_MESSAGE = (
    "`organize` CLI를 찾을 수 없습니다.\n"
    "Homebrew 설치라면 `brew reinstall organize-gui`로 번들 엔진을 복구하거나,\n"
    "설정 / 정보 → 엔진 / 실행 파일 경로에서 직접 지정해 주세요.\n"
    "설치 예시: uv tool install organize-tool  또는  pip install organize-tool"
)

#: ``organize check`` only parses the config, so it gets a hard time limit.
#: ``sim``/``run`` walk real folders (hashing for ``duplicate`` can take a long
#: time) and must never be killed half-way through moving files; they run
#: until done or until the user presses Stop.
COMMAND_TIMEOUTS: dict[str, float | None] = {"check": 120.0, "sim": None, "run": None}

#: How often the runner checks the cancel flag while ``organize`` is running.
_CANCEL_POLL_SECONDS = 0.2


COMMON_FILTERS: list[tuple[str, str, Any]] = [
    ("extension", "파일 확장자 (예: pdf, dmg, jpg)", ["pdf"]),
    ("name", "파일명 조건 (startswith/contains/endswith)", {"startswith": "Screenshot"}),
    ("lastmodified", "마지막 수정일 (예: 7일 이상 경과)", {"days": 7, "mode": "older"}),
    ("created", "생성일 조건 (예: 7일 이상 경과)", {"days": 7, "mode": "older"}),
    ("size", "파일 크기 (예: > 10MB)", "> 10MB"),
    ("regex", "정규식 매칭", r"(?P<name>.+)"),
    ("duplicate", "중복 파일 감지", None),
    ("empty", "빈 파일/폴더", None),
]

COMMON_ACTIONS: list[tuple[str, str, Any]] = [
    ("move", "폴더로 이동", {"dest": "~/Downloads/Sorted/", "on_conflict": "rename_new"}),
    ("copy", "폴더로 복사", {"dest": "~/Downloads/Backup/", "on_conflict": "skip"}),
    ("rename", "파일명 변경", "{path.stem}_sorted{path.suffix}"),
    ("trash", "휴지통으로 이동 (안전)", None),
    ("delete", "영구 삭제 (복구 불가, 주의)", None),
    ("echo", "로그 출력 (테스트용)", "Matched: {path}"),
    ("macos_tags", "macOS Finder 태그 추가", ["Organized"]),
    ("shell", "셸 명령 실행", "echo {path}"),
]


@dataclass
class CommandResult:
    ok: bool
    returncode: int
    stdout: str
    stderr: str
    command: list[str]
    #: Machine-readable failure reason the GUI translates
    #: (``engine_not_found`` | ``timeout`` | ``cancelled`` | ``os_error``).
    error_code: str | None = None

    @property
    def combined_output(self) -> str:
        parts = []
        if self.stdout.strip():
            parts.append(self.stdout.strip())
        if self.stderr.strip():
            parts.append(self.stderr.strip())
        return "\n".join(parts) if parts else "(출력 없음)"


def migrated_config_path(
    filename: str,
    *,
    config_home: Path | None = None,
    legacy_dir: Path | None = None,
) -> Path:
    """Return the organize-gui settings path, migrating legacy otui files once.

    ~/.config/organize-gui/<filename> is the new location. If it does not exist
    yet and ~/.config/otui/<filename> does (pre-rename install), copy the legacy
    file into place (original preserved) with mode 0o600. Never overwrites an
    existing new-path file and never raises on a missing legacy file.
    """
    home = Path.home()
    new_dir = config_home if config_home is not None else home / ".config" / "organize-gui"
    legacy = legacy_dir if legacy_dir is not None else home / ".config" / "otui"
    new_path = new_dir / filename
    legacy_path = legacy / filename
    if not new_path.exists() and legacy_path.is_file():
        # Migration is best-effort, like the launchd legacy cleanup: a failed
        # copy loses nothing (files are untouched), but an exception here would
        # propagate through module-level SETTINGS_PATH/UI_SETTINGS_PATH and
        # crash app startup. Swallow it and return the path as-is.
        try:
            new_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(legacy_path, new_path)
            new_path.chmod(0o600)
        except Exception:  # noqa: BLE001 — never block startup on migration
            pass
    return new_path


def subprocess_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for organize subprocesses, with PYTHON* vars stripped.

    organize-gui's .app launcher sets PYTHONHOME/PYTHONPATH for its own embedded
    interpreter. organize (e.g. a uv tool install) runs its own Python and
    crashes at interpreter init if it inherits a foreign PYTHONHOME. organize-gui
    never needs to pass PYTHON* variables down, so drop them.
    """
    env = dict(base if base is not None else os.environ)
    return {key: value for key, value in env.items() if not key.startswith("PYTHON")}


def find_organize_binary() -> str | None:
    """Return the active `organize` executable, or None if no engine is usable.

    Resolution lives in :mod:`organize_gui.engine` so the GUI, the CLI, and
    launchd all agree on exactly one binary: user custom path first, then the
    venv bundled by Homebrew (``libexec/bin/organize``), then PATH.
    """
    # Imported lazily: engine.py needs subprocess_env/migrated_config_path from
    # this module, and a top-level import here would create a cycle.
    from organize_gui.engine import active_engine_path

    return active_engine_path()


def discover_config_path(explicit_path: str | None = None) -> Path:
    """Resolve the active organize config.yaml path."""
    if explicit_path:
        return Path(explicit_path).expanduser().resolve()

    env_path = os.environ.get("ORGANIZE_CONFIG")
    if env_path:
        return Path(env_path).expanduser().resolve()

    binary = find_organize_binary()
    if binary:
        try:
            proc = subprocess.run(
                [binary, "show", "--path"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
                env=subprocess_env(),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                candidate = Path(proc.stdout.strip().splitlines()[-1]).expanduser()
                return candidate
        except (OSError, subprocess.TimeoutExpired):
            # A hung engine must not block or crash app startup; fall back
            # to the standard config locations below.
            pass

    xdg_home = os.environ.get("XDG_CONFIG_HOME")
    candidates = []
    if xdg_home:
        candidates.append(Path(xdg_home).expanduser() / "organize" / "config.yaml")
    candidates.extend(
        [
            Path.home() / "Library" / "Application Support" / "organize" / "config.yaml",
            Path.home() / ".config" / "organize" / "config.yaml",
            Path.home() / ".organize" / "config.yaml",
        ]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate

    return candidates[0]


def default_config() -> dict[str, Any]:
    """Return a clean starter organize v3 config."""
    return {
        "rules": [
            {
                "name": "Sort Downloads PDFs",
                "enabled": True,
                "locations": ["~/Downloads"],
                "subfolders": False,
                "filters": [{"extension": ["pdf"]}],
                "actions": [{"echo": "Found PDF: {path}"}],
            }
        ]
    }


def load_config(path: Path) -> tuple[dict[str, Any], bool]:
    """Load organize YAML config. Returns (data, existed)."""
    if not path.exists():
        return default_config(), False

    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {"rules": []}, True

    data = yaml.safe_load(raw)
    if data is None:
        data = {"rules": []}
    if not isinstance(data, dict):
        raise ValueError(f"config.yaml 최상위는 YAML 매핑이어야 합니다: {path}")
    if "rules" not in data or data["rules"] is None:
        data["rules"] = []
    if not isinstance(data["rules"], list):
        raise ValueError("config.yaml의 'rules' 항목은 리스트여야 합니다.")
    for index, rule in enumerate(data["rules"], start=1):
        if not isinstance(rule, dict):
            # normalize_rule() would crash the GUI on startup otherwise.
            raise ValueError(f"config.yaml의 {index}번째 규칙이 YAML 매핑이 아닙니다: {rule!r}")
    return data, True


def load_config_safely(path: Path) -> tuple[dict[str, Any], bool, str | None]:
    """`load_config` that never raises: returns (data, existed, error_message).

    On a malformed config the app still starts with a fresh starter config;
    the corrupt file is left untouched (the next save will copy it to .bak).
    """
    try:
        data, existed = load_config(path)
        return data, existed, None
    except Exception as exc:
        return default_config(), False, str(exc)


def dump_yaml(data: Any) -> str:
    """Serialize Python data to readable YAML."""
    return yaml.safe_dump(
        data,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        indent=2,
    )


def _is_loadable(path: Path) -> bool:
    try:
        load_config(path)
        return True
    except Exception:  # noqa: BLE001 — any parse/shape error means "not loadable"
        return False


def save_config(path: Path, data: dict[str, Any], create_backup: bool = True) -> Path | None:
    """Save config.yaml safely with optional .bak backup.

    * A symlinked config (dotfiles repo, iCloud) is written through to its
      target instead of being replaced by a regular file.
    * ``config.yaml.bak`` is rotated on every save. If the file on disk could
      not be loaded (the GUI started on a starter config), it is also kept as
      ``config.yaml.broken-<timestamp>.bak`` so the next save cannot rotate the
      user's only copy away.
    """
    target = path.resolve() if path.is_symlink() else path
    target.parent.mkdir(parents=True, exist_ok=True)
    backup_path: Path | None = None
    if create_backup and target.exists():
        if not _is_loadable(target):
            stamp = time.strftime("%Y%m%d-%H%M%S")
            shutil.copy2(target, path.with_name(f"{path.name}.broken-{stamp}.bak"))
        backup_path = path.with_suffix(path.suffix + ".bak")
        shutil.copy2(target, backup_path)

    # Atomic write so readers never observe a half-written config.yaml.
    atomic_write_text(target, dump_yaml(data))
    return backup_path


def normalize_rule(rule: dict[str, Any]) -> dict[str, Any]:
    """Ensure a rule dict has standard keys for display/editing."""
    out = dict(rule)
    out.setdefault("name", "Untitled Rule")
    if "enabled" not in out:
        out["enabled"] = True
    if "locations" not in out:
        if "folders" in out:
            out["locations"] = out["folders"]
        else:
            out["locations"] = ["~/Downloads"]
    # `folders` is invalid in organize v3 — drop it after migration so saved
    # configs don't contain a key organize-gui's own harness rejects.
    out.pop("folders", None)
    if isinstance(out["locations"], str):
        out["locations"] = [out["locations"]]
    out.setdefault("filters", [])
    out.setdefault("actions", [])
    return out


def build_rules_config_text(data: dict[str, Any], indices: Iterable[int]) -> str:
    """Serialize a config snapshot containing only the selected rules.

    Top-level keys other than ``rules`` are preserved so engine-wide options
    keep working. Rules stay in config order (not click order). The snapshot
    is passed to ``organize --stdin`` and never touches config.yaml on disk.
    """
    rules = data.get("rules", [])
    if not isinstance(rules, list):
        raise ValueError("config.yaml의 'rules' 항목은 리스트여야 합니다.")
    chosen = sorted({int(index) for index in indices if 0 <= int(index) < len(rules)})
    if not chosen:
        raise ValueError("No rules selected")
    subset = {key: copy.deepcopy(value) for key, value in data.items() if key != "rules"}
    subset["rules"] = [copy.deepcopy(rules[index]) for index in chosen]
    return dump_yaml(subset)


def _terminate(proc: subprocess.Popen[str]) -> tuple[str, str]:
    """Stop ``proc`` (SIGTERM, then SIGKILL) and collect what it printed."""
    proc.terminate()
    try:
        return proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        return proc.communicate()


def run_organize_command(
    action: str,
    config_path: Path | None = None,
    *,
    config_text: str | None = None,
    cancel: threading.Event | None = None,
) -> CommandResult:
    """Run `organize check|sim|run` against a config file or stdin config.

    When ``config_text`` is supplied, the snapshot is piped with ``--stdin``
    instead of reading a file; ``config_path`` is then optional. This is how
    selected rules are checked/simulated/run without saving the whole config.

    Only ``check`` has a time limit (:data:`COMMAND_TIMEOUTS`). Setting
    ``cancel`` stops the process; the result then has ``error_code="cancelled"``
    and keeps the output printed so far, so the user sees what already happened.
    """
    if action not in COMMAND_TIMEOUTS:
        raise ValueError(f"Unsupported organize action: {action}")
    if config_text is None and config_path is None:
        raise ValueError("Either config_path or config_text is required")

    use_stdin = config_text is not None
    display_cmd = ["organize", action, "--stdin" if use_stdin else str(config_path)]
    binary = find_organize_binary()
    if not binary:
        return CommandResult(
            ok=False,
            returncode=127,
            stdout="",
            stderr=ENGINE_NOT_FOUND_MESSAGE,
            command=display_cmd,
            error_code="engine_not_found",
        )

    cmd = [binary, action, "--stdin" if use_stdin else str(config_path)]
    timeout = COMMAND_TIMEOUTS[action]
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if use_stdin else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=subprocess_env(),
        )
    except OSError as exc:
        return CommandResult(
            ok=False, returncode=1, stdout="", stderr=str(exc), command=cmd, error_code="os_error"
        )

    deadline = None if timeout is None else time.monotonic() + timeout
    pending_input = config_text if use_stdin else None
    while True:
        try:
            stdout, stderr = proc.communicate(input=pending_input, timeout=_CANCEL_POLL_SECONDS)
            break
        except subprocess.TimeoutExpired:
            # communicate() already sent stdin on the first call.
            pending_input = None
        if cancel is not None and cancel.is_set():
            stdout, stderr = _terminate(proc)
            return CommandResult(
                ok=False,
                returncode=proc.returncode if proc.returncode is not None else -15,
                stdout=stdout or "",
                stderr=stderr or "",
                command=cmd,
                error_code="cancelled",
            )
        if deadline is not None and time.monotonic() >= deadline:
            stdout, stderr = _terminate(proc)
            message = f"실행 시간이 {timeout:g}초를 초과해 중단되었습니다."
            return CommandResult(
                ok=False,
                returncode=124,
                stdout=stdout or "",
                stderr=((stderr or "") + "\n" + message).strip(),
                command=cmd,
                error_code="timeout",
            )

    return CommandResult(
        ok=proc.returncode == 0,
        returncode=proc.returncode,
        stdout=stdout or "",
        stderr=stderr or "",
        command=cmd,
    )
