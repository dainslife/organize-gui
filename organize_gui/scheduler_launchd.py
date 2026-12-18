"""macOS native launchd scheduler for zero-overhead background `organize run`."""

from __future__ import annotations

import os
import plistlib
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from organize_gui.config import ENGINE_NOT_FOUND_MESSAGE, find_organize_binary
from organize_gui.fsutil import atomic_write_bytes, contract_home, read_tail

AGENT_LABEL = "dev.organizegui.organize"
LEGACY_AGENT_LABEL = "dev.otui.organize"  # pre-rename label; cleaned up on install
DEFAULT_PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{AGENT_LABEL}.plist"
LEGACY_PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{LEGACY_AGENT_LABEL}.plist"
LOG_STDOUT_PATH = Path.home() / "Library" / "Logs" / "organize-gui-schedule.log"
LOG_STDERR_PATH = Path.home() / "Library" / "Logs" / "organize-gui-schedule.err.log"

WEEKDAY_LABELS: list[tuple[int, str]] = [
    (0, "일요일"),
    (1, "월요일"),
    (2, "화요일"),
    (3, "수요일"),
    (4, "목요일"),
    (5, "금요일"),
    (6, "토요일"),
]


@dataclass
class LaunchdSchedule:
    enabled: bool = False
    mode: str = "interval"  # "interval" | "daily" | "weekly" | "watch"
    interval_minutes: int = 60
    hour: int = 9
    minute: int = 0
    weekday: int = 1  # 0=Sun .. 6=Sat (launchd StartCalendarInterval convention)
    watch_paths: list[str] = field(default_factory=lambda: ["~/Downloads"])
    run_at_load: bool = False


@dataclass
class ScheduleActionResult:
    ok: bool
    message: str
    #: Machine-readable outcome the GUI translates (``installed`` |
    #: ``engine_not_found`` | ``bootstrap_failed`` | ``uninstalled``);
    #: ``params`` fills the translated template. ``message`` stays Korean
    #: for non-GUI callers.
    code: str = ""
    params: dict[str, str] = field(default_factory=dict)


def extract_rule_locations(config_data: dict[str, Any]) -> list[str]:
    """Collect unique location paths from enabled rules in config.yaml."""
    seen: list[str] = []
    for rule in config_data.get("rules", []):
        if not isinstance(rule, dict) or rule.get("enabled", True) is False:
            continue
        locs = rule.get("locations", [])
        if isinstance(locs, str):
            locs = [locs]
        for item in locs:
            if isinstance(item, dict):
                path_val = str(item.get("path", "")).strip()
            else:
                path_val = str(item).strip()
            if path_val and path_val not in seen:
                seen.append(path_val)
    return seen or ["~/Downloads"]


def build_launchd_plist(
    schedule: LaunchdSchedule,
    config_path: Path,
    organize_bin: str,
    label: str = AGENT_LABEL,
) -> dict[str, Any]:
    """Build a valid macOS LaunchAgent plist dictionary.

    launchd starts jobs with a minimal PATH, so the engine is stored as a fully
    resolved absolute path. ``organize_bin`` comes from the same resolver the
    GUI uses (custom override -> bundled venv -> PATH), which keeps interactive
    runs and background runs on exactly the same engine.
    """
    expanded_config = str(config_path.expanduser().resolve())
    # absolute(), not resolve(): preserve a pipx/uv symlink so the launchd job
    # survives upgrades of the engine's versioned venv target.
    absolute_bin = str(Path(organize_bin).expanduser().absolute())
    path_env = (
        f"/opt/homebrew/bin:/usr/local/bin:{Path.home() / '.local' / 'bin'}:"
        f"{Path.home() / '.pyenv' / 'shims'}:/usr/bin:/bin:/usr/sbin:/sbin"
    )
    plist: dict[str, Any] = {
        "Label": label,
        "ProgramArguments": [absolute_bin, "run", expanded_config],
        "EnvironmentVariables": {
            "PATH": path_env,
            "LANG": "en_US.UTF-8",
            "LC_ALL": "en_US.UTF-8",
        },
        "StandardOutPath": str(LOG_STDOUT_PATH),
        "StandardErrorPath": str(LOG_STDERR_PATH),
        "RunAtLoad": bool(schedule.run_at_load),
        "ProcessType": "Background",
    }

    if schedule.mode == "interval":
        seconds = max(60, int(schedule.interval_minutes) * 60)
        plist["StartInterval"] = seconds
    elif schedule.mode == "daily":
        plist["StartCalendarInterval"] = {
            "Hour": max(0, min(23, int(schedule.hour))),
            "Minute": max(0, min(59, int(schedule.minute))),
        }
    elif schedule.mode == "weekly":
        plist["StartCalendarInterval"] = {
            "Weekday": max(0, min(6, int(schedule.weekday))),
            "Hour": max(0, min(23, int(schedule.hour))),
            "Minute": max(0, min(59, int(schedule.minute))),
        }
    elif schedule.mode == "watch":
        resolved_paths: list[str] = []
        for raw in schedule.watch_paths:
            cleaned = str(raw).strip()
            if not cleaned:
                continue
            expanded = str(Path(cleaned).expanduser())
            if expanded not in resolved_paths:
                resolved_paths.append(expanded)
        if not resolved_paths:
            resolved_paths = [str(Path("~/Downloads").expanduser())]
        plist["WatchPaths"] = resolved_paths
        # Prevent burst downloads from spawning overlapping runs.
        plist["ThrottleInterval"] = 10
    else:
        raise ValueError(f"지원하지 않는 스케줄 모드입니다: {schedule.mode}")

    return plist


def load_launchd_schedule(plist_path: Path = DEFAULT_PLIST_PATH) -> LaunchdSchedule:
    """Parse an existing LaunchAgent plist back into a LaunchdSchedule."""
    if not plist_path.exists():
        return LaunchdSchedule(enabled=False)
    try:
        with plist_path.open("rb") as fp:
            data = plistlib.load(fp)
    except Exception:
        return LaunchdSchedule(enabled=False)

    if not isinstance(data, dict):
        return LaunchdSchedule(enabled=False)
    try:
        return _schedule_from_plist(data)
    except (TypeError, ValueError):
        # Hand-edited plist with e.g. Hour: "nine" — show defaults, don't crash.
        return LaunchdSchedule(enabled=True, run_at_load=bool(data.get("RunAtLoad", False)))


def _schedule_from_plist(data: dict[str, Any]) -> LaunchdSchedule:
    sched = LaunchdSchedule(
        enabled=True,
        run_at_load=bool(data.get("RunAtLoad", False)),
    )
    if "WatchPaths" in data and isinstance(data["WatchPaths"], list):
        sched.mode = "watch"
        sched.watch_paths = [contract_home(str(p)) for p in data["WatchPaths"]]
    elif "StartCalendarInterval" in data and isinstance(data["StartCalendarInterval"], dict):
        cal = data["StartCalendarInterval"]
        sched.hour = int(cal.get("Hour", 9))
        sched.minute = int(cal.get("Minute", 0))
        if "Weekday" in cal:
            sched.mode = "weekly"
            sched.weekday = int(cal["Weekday"])
        else:
            sched.mode = "daily"
    elif "StartInterval" in data:
        sched.mode = "interval"
        sched.interval_minutes = max(1, int(data["StartInterval"]) // 60)
    return sched


def write_plist_atomic(plist_path: Path, payload: dict[str, Any]) -> None:
    """Write a plist file atomically so launchd never sees a partial file."""
    atomic_write_bytes(plist_path, plistlib.dumps(payload))


def _gui_domain() -> str:
    return f"gui/{os.getuid()}"


def _launchctl(*args: str, timeout: float = 10) -> subprocess.CompletedProcess[str]:
    """Run ``launchctl <args>`` capturing output. Never raises.

    A missing ``launchctl`` (not macOS) or a hung call is reported as a failed
    process (exit 127 / 124) so callers show a message instead of an uncaught
    exception in a Tk callback.
    """
    cmd = ["launchctl", *args]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", f"launchctl timed out after {timeout:g}s")
    except OSError as exc:
        return subprocess.CompletedProcess(cmd, 127, "", str(exc))


def is_launchd_loaded(label: str = AGENT_LABEL) -> bool:
    """Check whether the LaunchAgent is currently loaded in macOS launchd."""
    return _launchctl("print", f"{_gui_domain()}/{label}", timeout=5).returncode == 0


def _remove_legacy_agent() -> None:
    """Best-effort cleanup of the pre-rename dev.otui.organize LaunchAgent.

    Tries `launchctl bootout` on the legacy label and deletes its plist.
    Any failure is swallowed: the old agent may not exist, launchctl may be
    unavailable, and none of that may prevent registering the new label.
    """
    try:
        _launchctl("bootout", f"{_gui_domain()}/{LEGACY_AGENT_LABEL}")
    except Exception:  # noqa: BLE001 — cleanup must never block registration
        pass
    try:
        LEGACY_PLIST_PATH.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass


def install_launchd_schedule(
    schedule: LaunchdSchedule,
    config_path: Path,
    plist_path: Path = DEFAULT_PLIST_PATH,
    label: str = AGENT_LABEL,
) -> ScheduleActionResult:
    """Write the LaunchAgent plist and register it with macOS launchd."""
    _remove_legacy_agent()
    organize_bin = find_organize_binary()
    if not organize_bin:
        return ScheduleActionResult(
            ok=False,
            message=ENGINE_NOT_FOUND_MESSAGE,
            code="engine_not_found",
        )

    LOG_STDOUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    plist_data = build_launchd_plist(schedule, config_path, organize_bin, label=label)
    write_plist_atomic(plist_path, plist_data)

    domain = _gui_domain()
    # Unload existing registration if present (ignore errors if not loaded yet).
    _launchctl("bootout", f"{domain}/{label}")

    proc = _launchctl("bootstrap", domain, str(plist_path))
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
        return ScheduleActionResult(
            ok=False,
            message=f"plist는 생성되었으나 launchctl 등록에 실패했습니다: {err}\n파일: {plist_path}",
            code="bootstrap_failed",
            params={"err": err, "plist": str(plist_path)},
        )

    return ScheduleActionResult(
        ok=True,
        message=f"macOS launchd 자동 실행이 등록되었습니다.\n파일: {plist_path}\n로그: {LOG_STDOUT_PATH}",
        code="installed",
        params={"plist": str(plist_path), "log": str(LOG_STDOUT_PATH)},
    )


def uninstall_launchd_schedule(
    plist_path: Path = DEFAULT_PLIST_PATH,
    label: str = AGENT_LABEL,
) -> ScheduleActionResult:
    """Unload and remove the LaunchAgent plist."""
    domain = _gui_domain()
    _launchctl("bootout", f"{domain}/{label}")
    plist_path.unlink(missing_ok=True)
    return ScheduleActionResult(
        ok=True, message="macOS launchd 자동 실행을 해제했습니다.", code="uninstalled"
    )


def read_schedule_logs(
    max_chars: int = 8000,
    *,
    stdout_title: str = "표준 출력 (organize-gui-schedule.log)",
    stderr_title: str = "오류 출력 (organize-gui-schedule.err.log)",
    omitted: str = "...(생략)...",
    empty: str = "아직 기록된 자동 실행 로그가 없습니다.",
) -> str:
    """Read recent stdout/stderr logs produced by the launchd job.

    The headings/placeholders are parameters so the GUI can pass translated
    text; the defaults keep the original Korean output.
    """
    parts: list[str] = []
    for title, path in ((stdout_title, LOG_STDOUT_PATH), (stderr_title, LOG_STDERR_PATH)):
        if path.exists():
            half = max_chars // 2
            text = read_tail(path, half + 1).strip()
            if text:
                if len(text) > half:
                    text = omitted + "\n" + text[-half:]
                parts.append(f"=== {title} ===\n{text}")
    return "\n\n".join(parts) if parts else empty
