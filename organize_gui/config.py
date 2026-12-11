"""Configuration discovery, YAML read/write, and organize CLI runner."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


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
    from organize_gui.engine import resolve_engine

    engine = resolve_engine().engine
    return str(engine.path) if engine is not None else None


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
        except OSError:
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


def save_config(path: Path, data: dict[str, Any], create_backup: bool = True) -> Path | None:
    """Save config.yaml safely with optional .bak backup."""
    path.parent.mkdir(parents=True, exist_ok=True)
    backup_path: Path | None = None
    if create_backup and path.exists():
        backup_path = path.with_suffix(path.suffix + ".bak")
        shutil.copy2(path, backup_path)

    rendered = dump_yaml(data)
    # Atomic write: write a sibling temp file, then os.replace so readers
    # never observe a half-written config.yaml after a crash or power loss.
    tmp_path = path.with_name(path.name + ".tmp")
    try:
        tmp_path.write_text(rendered, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)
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


def run_organize_command(action: str, config_path: Path) -> CommandResult:
    """Run `organize check|sim|run` against the specified config file."""
    if action not in {"check", "sim", "run"}:
        raise ValueError(f"Unsupported organize action: {action}")

    binary = find_organize_binary()
    if not binary:
        return CommandResult(
            ok=False,
            returncode=127,
            stdout="",
            stderr=(
                "`organize` CLI를 찾을 수 없습니다.\n"
                "Homebrew 설치라면 `brew reinstall organize-gui`로 번들 엔진을 복구하거나,\n"
                "설정 / 정보 → 엔진 / 실행 파일 경로에서 직접 지정해 주세요.\n"
                "설치 예시: uv tool install organize-tool  또는  pip install organize-tool"
            ),
            command=["organize", action, str(config_path)],
        )

    cmd = [binary, action, str(config_path)]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
            env=subprocess_env(),
        )
        return CommandResult(
            ok=proc.returncode == 0,
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            command=cmd,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(
            ok=False,
            returncode=124,
            stdout="",
            stderr="실행 시간이 120초를 초과해 중단되었습니다.",
            command=cmd,
        )
    except OSError as exc:
        return CommandResult(
            ok=False,
            returncode=1,
            stdout="",
            stderr=str(exc),
            command=cmd,
        )
