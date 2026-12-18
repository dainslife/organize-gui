"""Runtime loader for the external ``organize-harness`` dependency.

The harness itself lives in the separate ``organize-harness`` distribution,
developed in its own repository (https://github.com/dainslife/organize-harness)
and installed from PyPI with an exact version pin. This module only:

* verifies the built-in dependency against the pinned SHA-256 manifest
  (tamper-evidence against version drift and corruption; it is not a security
  boundary against someone who can already write to site-packages),
* optionally loads a user-authored harness (explicit opt-in, not pinned),
* exposes a small adapter used by ``nl_parser`` and the fat-finger guard,
* keeps the app-side ``organize check`` cross-validation (it needs app config).

The built-in digest lives in ``organize_gui/harness_manifest.json``; regenerate
it with ``python3 scripts/update_harness_integrity.py`` after an intentional
harness change. Custom harnesses are trusted local Python code selected by the
user; they are intentionally not integrity-checked.
"""

from __future__ import annotations

import hashlib
import hmac
import importlib
import importlib.util
import json
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import yaml

from organize_gui.config import find_organize_binary, migrated_config_path, run_organize_command
from organize_gui.fsutil import atomic_write_text

HARNESS_PACKAGE = "organize-harness"
HARNESS_MODULE = "organize_harness"
HARNESS_API_VERSION = 1
HARNESS_MANIFEST_PATH = Path(__file__).with_name("harness_manifest.json")
HARNESS_SETTINGS_PATH = migrated_config_path("harness.json")


class HarnessError(RuntimeError):
    """Base error for loading/using a harness."""


class HarnessIntegrityError(HarnessError):
    """The built-in harness does not match the pinned manifest digest."""


class HarnessLoadError(HarnessError):
    """A harness could not be imported or does not satisfy the API contract."""


@dataclass
class HarnessSettings:
    mode: str = "builtin"  # "builtin" | "custom"
    custom_path: str = ""


def load_harness_settings(path: Path | None = None) -> HarnessSettings:
    settings_path = Path(path) if path is not None else HARNESS_SETTINGS_PATH
    if not settings_path.exists():
        return HarnessSettings()
    try:
        raw = json.loads(settings_path.read_text(encoding="utf-8"))
        mode = raw.get("mode", "builtin")
        if mode not in {"builtin", "custom"}:
            mode = "builtin"
        custom_path = raw.get("custom_path", "")
        return HarnessSettings(mode=mode, custom_path=str(custom_path or ""))
    except Exception:
        return HarnessSettings()


def save_harness_settings(settings: HarnessSettings, path: Path | None = None) -> None:
    if settings.mode not in {"builtin", "custom"}:
        raise ValueError(f"지원하지 않는 하네스 모드입니다: {settings.mode!r}")
    settings_path = Path(path) if path is not None else HARNESS_SETTINGS_PATH
    payload = {
        "mode": settings.mode,
        "custom_path": settings.custom_path.strip(),
    }
    atomic_write_text(
        settings_path,
        json.dumps(payload, ensure_ascii=False, indent=2),
        mode=0o600,
    )


def compute_harness_digest(package_dir: Path) -> str:
    """Content digest of a harness package: sorted ``*.py`` relative paths + bytes."""
    root = Path(package_dir)
    files = sorted(
        (
            path
            for path in root.rglob("*.py")
            if path.is_file() and "__pycache__" not in path.parts
        ),
        key=lambda path: path.relative_to(root).as_posix(),
    )
    if not files:
        raise HarnessLoadError(f"하네스 패키지에 Python 파일이 없습니다: {root}")
    digest = hashlib.sha256()
    for path in files:
        rel = path.relative_to(root).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def load_harness_manifest(path: Path | None = None) -> dict[str, Any]:
    manifest_path = Path(path) if path is not None else HARNESS_MANIFEST_PATH
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise HarnessIntegrityError(f"하네스 무결성 매니페스트를 읽을 수 없습니다: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("sha256"), str):
        raise HarnessIntegrityError("하네스 무결성 매니페스트 형식이 올바르지 않습니다.")
    return data


def _find_builtin_package_dir() -> Path:
    spec = importlib.util.find_spec(HARNESS_MODULE)
    if spec is None or not spec.origin:
        raise HarnessLoadError(
            "외부 하네스 의존성(organize-harness)을 찾을 수 없습니다. "
            "`pip install organize-harness==1.0.0`으로 설치하거나 앱을 재빌드해 주세요."
        )
    return Path(spec.origin).resolve().parent


#: (package_dir, expected sha256) -> file stat fingerprint that last hashed OK.
_verified_fingerprints: dict[tuple[Path, str], tuple[tuple[str, int, int], ...]] = {}


def _stat_fingerprint(root: Path) -> tuple[tuple[str, int, int], ...]:
    """Cheap change detector: relative path, size and mtime of every ``*.py``."""
    entries = []
    for path in root.rglob("*.py"):
        if "__pycache__" in path.parts or not path.is_file():
            continue
        st = path.stat()
        entries.append((path.relative_to(root).as_posix(), st.st_size, st.st_mtime_ns))
    return tuple(sorted(entries))


def verify_builtin_harness(
    *, package_dir: Path | None = None, manifest_path: Path | None = None
) -> tuple[Path, dict[str, Any]]:
    """Verify the built-in package digest against the pinned manifest.

    Returns ``(package_dir, manifest)`` or raises ``HarnessIntegrityError``.
    """
    manifest = load_harness_manifest(manifest_path)
    root = Path(package_dir) if package_dir is not None else _find_builtin_package_dir()
    # The fat-finger guard verifies once per rule on every save/run; re-hash
    # only when a file's size or mtime changed since the last good check.
    cache_key = (root, manifest["sha256"])
    fingerprint = _stat_fingerprint(root)
    if fingerprint and _verified_fingerprints.get(cache_key) == fingerprint:
        return root, manifest
    actual = compute_harness_digest(root)
    if not hmac.compare_digest(actual, manifest["sha256"]):
        _verified_fingerprints.pop(cache_key, None)
        raise HarnessIntegrityError(
            "내장 하네스 무결성 검증에 실패했습니다. 외부 하네스 패키지가 변경되었거나 손상되었습니다.\n"
            f"예상: {manifest['sha256']}\n실제: {actual}\n"
            "공식 버전을 재설치하거나, 신뢰하는 사용자 정의 하네스를 명시적으로 선택해 주세요."
        )
    _verified_fingerprints[cache_key] = fingerprint
    return root, manifest


def _verified_builtin_module(manifest_path: Path | None = None) -> tuple[ModuleType, dict[str, Any]]:
    package_dir, manifest = verify_builtin_harness(manifest_path=manifest_path)
    module = importlib.import_module(HARNESS_MODULE)
    module_dir = Path(str(getattr(module, "__file__", ""))).resolve().parent
    if module_dir != package_dir:
        raise HarnessIntegrityError(
            "검증된 하네스 경로와 실제로 로드된 모듈 경로가 다릅니다: "
            f"{package_dir} != {module_dir}"
        )
    return module, manifest


class HarnessAdapter:
    """Uniform interface over the built-in or a user-authored harness module."""

    def __init__(self, target: Any, *, kind: str, origin: str, version: str | None = None) -> None:
        self.kind = kind
        self.origin = origin
        self.version = version
        api_version = getattr(target, "HARNESS_API_VERSION", None)
        if api_version != HARNESS_API_VERSION:
            raise HarnessLoadError(
                f"하네스 API 버전이 맞지 않습니다: {api_version!r} (필요: {HARNESS_API_VERSION})"
            )
        sanitize = getattr(target, "sanitize_and_validate_rule", None)
        generation_errors = getattr(target, "generation_safety_errors", None)
        extract_refusal = getattr(target, "extract_refusal", None)
        for name, fn in (
            ("sanitize_and_validate_rule", sanitize),
            ("generation_safety_errors", generation_errors),
            ("extract_refusal", extract_refusal),
        ):
            if not callable(fn):
                raise HarnessLoadError(f"하네스에 필요한 함수가 없습니다: {name}()")
        prompt = getattr(target, "SYSTEM_PROMPT", None) or getattr(target, "ORGANIZE_V3_SYSTEM_PROMPT", None)
        if not isinstance(prompt, str) or not prompt.strip():
            raise HarnessLoadError("하네스에 SYSTEM_PROMPT 문자열이 필요합니다.")
        max_chars = getattr(target, "MAX_REPLY_CHARS", getattr(target, "GENERATION_MAX_REPLY_CHARS", 32_000))
        if isinstance(max_chars, bool) or not isinstance(max_chars, int) or max_chars <= 0:
            raise HarnessLoadError("하네스의 MAX_REPLY_CHARS는 양의 정수여야 합니다.")
        self._sanitize = sanitize
        self._generation_errors = generation_errors
        self._extract_refusal = extract_refusal
        self.system_prompt = prompt
        self.max_reply_chars = max_chars

    def sanitize_and_validate_rule(self, raw: Any) -> tuple[dict[str, Any], list[str], list[str]]:
        return self._sanitize(raw)

    def generation_safety_errors(self, rule: dict[str, Any], *, home: Path | None = None) -> list[str]:
        return self._generation_errors(rule, home=home)

    def extract_refusal(self, text: str) -> str | None:
        return self._extract_refusal(text)


def _load_builtin_harness(manifest_path: Path | None = None) -> HarnessAdapter:
    module, manifest = _verified_builtin_module(manifest_path)
    return HarnessAdapter(
        module,
        kind="builtin",
        origin=str(Path(module.__file__).resolve().parent),
        version=str(manifest.get("version") or getattr(module, "__version__", "")),
    )


def _load_custom_harness(path_text: str) -> HarnessAdapter:
    raw_path = (path_text or "").strip()
    if not raw_path:
        raise HarnessLoadError("사용자 정의 하네스 파일 경로가 비어 있습니다.")
    path = Path(raw_path).expanduser()
    if not path.is_file():
        raise HarnessLoadError(f"사용자 정의 하네스 파일을 찾을 수 없습니다: {path}")
    module_name = "organize_gui_custom_harness_" + hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:10]
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise HarnessLoadError(f"사용자 정의 하네스를 Python 모듈로 읽을 수 없습니다: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001
        sys.modules.pop(module_name, None)
        raise HarnessLoadError(f"사용자 정의 하네스 로드 실패 ({path}): {exc}") from exc
    target = getattr(module, "HARNESS", module)
    return HarnessAdapter(
        target,
        kind="custom",
        origin=str(path.resolve()),
        version=str(getattr(target, "__version__", "custom")),
    )


def load_harness(settings: HarnessSettings | None = None, *, manifest_path: Path | None = None) -> HarnessAdapter:
    active = settings if settings is not None else load_harness_settings()
    if active.mode == "custom":
        return _load_custom_harness(active.custom_path)
    return _load_builtin_harness(manifest_path)


def get_active_harness() -> HarnessAdapter:
    return load_harness(load_harness_settings())


@dataclass(frozen=True)
class _UnverifiedRisk:
    """Fail-closed assessment when the built-in harness cannot be verified."""

    permanent_loss: tuple[str, ...] = ()
    other_catastrophic: tuple[str, ...] = ("integrity_unverified",)

    @property
    def catastrophic(self) -> bool:
        return True

    @property
    def reasons(self) -> tuple[str, ...]:
        return self.permanent_loss + self.other_catastrophic


def assess_rule_risk(rule: dict[str, Any], *, home: Path | None = None):
    """Fat-finger risk check from the *verified built-in* harness.

    This deliberately never uses a user-authored harness: selecting a custom
    generator harness must not be able to disable the app's 3-step irreversible
    action warning. Returns an object with ``permanent_loss``,
    ``other_catastrophic``, ``catastrophic``, and ``reasons``. If the built-in
    harness cannot be verified (missing/corrupted), fail closed and report the
    rule as catastrophic with the ``integrity_unverified`` reason.
    """
    try:
        module, _manifest = _verified_builtin_module()
        return module.assess_rule_risk(rule, home=home)
    except Exception:  # noqa: BLE001 — fail closed for the fat-finger guard
        return _UnverifiedRisk()


def create_custom_harness_file(directory: Path | None = None) -> Path:
    """Write a starter custom harness template and return its path.

    Files go under ``~/.config/organize-gui/harnesses/`` by default (the app's
    OrGui config area) with a unique name so an existing user harness is never
    overwritten. The template comes from the verified built-in harness package.
    """
    module, _manifest = _verified_builtin_module()
    template = getattr(module, "CUSTOM_HARNESS_TEMPLATE", None)
    if not isinstance(template, str) or not template.strip():
        raise HarnessError("사용자 정의 하네스 템플릿을 내장 하네스에서 찾을 수 없습니다.")
    base = Path(directory).expanduser() if directory is not None else migrated_config_path("harnesses")
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise HarnessLoadError(f"하네스 생성 폴더를 만들 수 없습니다: {base} ({exc})") from exc
    for index in range(1, 1000):
        name = "custom_harness.py" if index == 1 else f"custom_harness_{index}.py"
        path = base / name
        if path.exists():
            continue
        try:
            atomic_write_text(path, template, mode=0o600)
        except OSError as exc:
            raise HarnessLoadError(f"하네스 파일을 생성할 수 없습니다: {path} ({exc})") from exc
        return path.resolve()
    raise HarnessLoadError("사용자 정의 하네스 파일 이름을 만들 수 없습니다.")


def validate_with_organize_cli(rule: dict[str, Any]) -> str | None:
    """App-side cross-check: run `organize check` on a temp config. Returns error or None."""
    if not find_organize_binary():
        return None
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", prefix="organize-gui-harness-", delete=False, encoding="utf-8"
    ) as tmp:
        yaml.safe_dump({"rules": [rule]}, tmp, allow_unicode=True, sort_keys=False)
        tmp_path = Path(tmp.name)
    try:
        res = run_organize_command("check", tmp_path)
        return None if res.ok else res.combined_output
    finally:
        tmp_path.unlink(missing_ok=True)
