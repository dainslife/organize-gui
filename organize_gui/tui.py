"""Lightweight curses-based TUI for tfeldmann/organize."""

from __future__ import annotations

import copy
import curses
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import yaml

from organize_gui.config import (
    COMMON_ACTIONS,
    COMMON_FILTERS,
    dump_yaml,
    load_config_safely,
    normalize_rule,
    run_organize_command,
    save_config,
)


def _safe_addstr(win: curses.window, y: int, x: int, text: str, attr: int = 0) -> None:
    """Safely draw text within window bounds without raising curses.error."""
    max_y, max_x = win.getmaxyx()
    if y < 0 or y >= max_y or x < 0 or x >= max_x:
        return
    avail = max_x - x - 1
    if avail <= 0:
        return
    clipped = text[:avail]
    try:
        win.addstr(y, x, clipped, attr)
    except curses.error:
        pass


class OrganizeTUI:
    def __init__(self, stdscr: curses.window, config_path: Path) -> None:
        self.stdscr = stdscr
        self.config_path = config_path
        self.data, self.file_existed, load_error = load_config_safely(config_path)
        self.selected = 0
        self.dirty = not self.file_existed
        self.right_mode = "rule"  # "rule" | "output"
        self.output_title = ""
        self.output_lines: list[str] = []
        self.scroll = 0
        if load_error:
            self.status_msg = (
                f"⚠ 설정 파일 오류({load_error}) — 새 시작 설정으로 진행. 저장 시 .bak 백업 후 기록됨"
            )
        elif self.file_existed:
            self.status_msg = f"불러옴: {config_path}"
        else:
            self.status_msg = f"새 설정 준비됨 (저장 시 생성): {config_path}"

    @property
    def rules(self) -> list[dict[str, Any]]:
        return self.data.setdefault("rules", [])

    def _clamp_selection(self) -> None:
        if not self.rules:
            self.selected = 0
        else:
            self.selected = max(0, min(self.selected, len(self.rules) - 1))

    def _init_colors(self) -> None:
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN)    # Header / selected
        curses.init_pair(2, curses.COLOR_GREEN, -1)                   # Enabled / OK
        curses.init_pair(3, curses.COLOR_YELLOW, -1)                  # Warning / dirty
        curses.init_pair(4, curses.COLOR_RED, -1)                     # Disabled / error
        curses.init_pair(5, curses.COLOR_CYAN, -1)                    # Accent

    def _prompt_line(self, prompt: str, initial: str = "") -> str | None:
        """Read a single line of input at the bottom bar. Returns None on ESC."""
        max_y, max_x = self.stdscr.getmaxyx()
        curses.curs_set(1)
        buf = list(initial)
        while True:
            self.stdscr.move(max_y - 1, 0)
            self.stdscr.clrtoeol()
            prefix = f"{prompt}: "
            _safe_addstr(self.stdscr, max_y - 1, 0, prefix + "".join(buf), curses.color_pair(3))
            cursor_x = min(max_x - 2, len(prefix) + len(buf))
            self.stdscr.move(max_y - 1, cursor_x)
            self.stdscr.refresh()

            ch = self.stdscr.get_wch()
            if ch in ("\n", "\r", curses.KEY_ENTER):
                curses.curs_set(0)
                return "".join(buf).strip()
            if ch == "\x1b":  # ESC
                curses.curs_set(0)
                return None
            if ch in ("\x7f", "\b", curses.KEY_BACKSPACE):
                if buf:
                    buf.pop()
            elif isinstance(ch, str) and ch.isprintable():
                buf.append(ch)

    def _confirm(self, question: str) -> bool:
        max_y, _ = self.stdscr.getmaxyx()
        self.stdscr.move(max_y - 1, 0)
        self.stdscr.clrtoeol()
        _safe_addstr(self.stdscr, max_y - 1, 0, f"{question} [y/N]: ", curses.color_pair(4) | curses.A_BOLD)
        self.stdscr.refresh()
        ch = self.stdscr.get_wch()
        return isinstance(ch, str) and ch.lower() == "y"

    def _edit_rule_in_external_editor(self, rule: dict[str, Any]) -> dict[str, Any] | None:
        editor = os.environ.get("EDITOR") or os.environ.get("VISUAL") or "vi"
        initial_yaml = dump_yaml(rule)

        with tempfile.NamedTemporaryFile(
            mode="w+", suffix=".yaml", prefix="organize-gui-rule-", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write(initial_yaml)
            tmp_path = Path(tmp.name)

        curses.endwin()
        try:
            subprocess.run([editor, str(tmp_path)], check=False)
            edited_raw = tmp_path.read_text(encoding="utf-8")
        finally:
            tmp_path.unlink(missing_ok=True)
            self.stdscr.refresh()
            curses.curs_set(0)

        try:
            parsed = yaml.safe_load(edited_raw)
        except yaml.YAMLError as exc:
            self.status_msg = f"YAML 문법 오류: {exc}"
            return None

        if not isinstance(parsed, dict):
            self.status_msg = "규칙은 YAML 매핑(dict) 형태여야 합니다."
            return None
        return parsed

    def _add_rule_wizard(self) -> None:
        name = self._prompt_line("새 규칙 이름", "New Rule")
        if name is None:
            self.status_msg = "규칙 추가 취소됨"
            return

        loc = self._prompt_line("대상 폴더 (쉼표로 여러 개 가능)", "~/Downloads")
        if loc is None:
            self.status_msg = "규칙 추가 취소됨"
            return
        locations = [item.strip() for item in loc.split(",") if item.strip()] or ["~/Downloads"]

        ext = self._prompt_line("확장자 필터 (비우면 모든 파일, 예: pdf,png)", "pdf")
        if ext is None:
            self.status_msg = "규칙 추가 취소됨"
            return
        filters: list[Any] = []
        if ext:
            exts = [e.strip().lstrip(".") for e in ext.split(",") if e.strip()]
            if exts:
                filters.append({"extension": exts})

        dest = self._prompt_line("이동할 대상 폴더 (비우면 echo 로그만 출력)", "")
        if dest is None:
            self.status_msg = "규칙 추가 취소됨"
            return
        if dest:
            actions: list[Any] = [{"move": {"dest": dest, "on_conflict": "rename_new"}}]
        else:
            actions = [{"echo": "Matched: {path}"}]

        new_rule = {
            "name": name or "Untitled Rule",
            "enabled": True,
            "locations": locations,
            "subfolders": False,
            "filters": filters,
            "actions": actions,
        }
        self.rules.append(new_rule)
        self.selected = len(self.rules) - 1
        self.dirty = True
        self.right_mode = "rule"
        self.scroll = 0
        self.status_msg = f"규칙 추가됨: {new_rule['name']} (s로 저장, E로 상세 YAML 편집)"

    def _quick_edit_rule(self) -> None:
        if not self.rules:
            self.status_msg = "편집할 규칙이 없습니다. 'a'를 눌러 추가하세요."
            return
        rule = normalize_rule(self.rules[self.selected])
        name = self._prompt_line("규칙 이름", str(rule.get("name", "")))
        if name is None:
            self.status_msg = "편집 취소됨"
            return

        current_locs = ", ".join(str(x) for x in rule.get("locations", []))
        locs = self._prompt_line("대상 폴더 (쉼표 구분)", current_locs)
        if locs is None:
            self.status_msg = "편집 취소됨"
            return

        sub_default = "y" if rule.get("subfolders") else "n"
        sub = self._prompt_line("하위 폴더 포함 (y/n)", sub_default)
        if sub is None:
            self.status_msg = "편집 취소됨"
            return

        rule["name"] = name or rule["name"]
        rule["locations"] = [x.strip() for x in locs.split(",") if x.strip()] or rule["locations"]
        rule["subfolders"] = sub.lower() in {"y", "yes", "true", "1"}
        self.rules[self.selected] = rule
        self.dirty = True
        self.right_mode = "rule"
        self.status_msg = "규칙 기본 정보 수정됨 (필터/액션 세부 수정은 'E')"

    def _save(self) -> bool:
        try:
            backup = save_config(self.config_path, self.data, create_backup=True)
            self.dirty = False
            self.file_existed = True
            if backup:
                self.status_msg = f"저장 완료 (백업: {backup.name})"
            else:
                self.status_msg = f"저장 완료: {self.config_path}"
            return True
        except Exception as exc:
            self.status_msg = f"저장 실패: {exc}"
            return False

    def _run_organize(self, action: str) -> None:
        if self.dirty:
            if self._confirm("저장되지 않은 변경사항이 있습니다. 먼저 저장할까요?"):
                if not self._save():
                    return
            else:
                self.status_msg = "실행 취소됨"
                return

        if action == "run" and not self._confirm("실제로 organize run을 실행할까요? (파일이 이동/삭제될 수 있음)"):
            self.status_msg = "실행 취소됨"
            return

        self.status_msg = f"organize {action} 실행 중..."
        self._render()
        result = run_organize_command(action, self.config_path)
        self.right_mode = "output"
        self.scroll = 0
        status_label = "성공" if result.ok else f"오류 (code={result.returncode})"
        self.output_title = f"organize {action} 결과 — {status_label}"
        self.output_lines = result.combined_output.splitlines()
        self.status_msg = f"organize {action} 완료 ({status_label}) — 규칙 보기로 돌아가려면 Tab"

    def _render(self) -> None:
        self.stdscr.erase()
        max_y, max_x = self.stdscr.getmaxyx()

        # Header
        dirty_mark = " [수정됨*]" if self.dirty else ""
        header = f" organize-gui — {self.config_path}{dirty_mark} "
        _safe_addstr(self.stdscr, 0, 0, header.ljust(max_x - 1), curses.color_pair(1) | curses.A_BOLD)

        body_top = 1
        body_height = max(1, max_y - 3)
        left_w = max(24, min(40, max_x // 3))
        right_x = left_w + 1
        right_w = max(10, max_x - right_x)

        # Divider
        for y in range(body_top, body_top + body_height):
            _safe_addstr(self.stdscr, y, left_w, "│", curses.color_pair(5))

        # Left pane: rules list
        _safe_addstr(
            self.stdscr,
            body_top,
            1,
            f"규칙 목록 ({len(self.rules)})",
            curses.color_pair(5) | curses.A_BOLD,
        )

        visible_rows = max(1, body_height - 1)
        start_idx = max(0, self.selected - visible_rows + 1)
        for row_i in range(visible_rows):
            idx = start_idx + row_i
            if idx >= len(self.rules):
                break
            rule = normalize_rule(self.rules[idx])
            enabled = bool(rule.get("enabled", True))
            badge = "[ON] " if enabled else "[OFF]"
            title = str(rule.get("name", f"Rule #{idx + 1}"))
            line = f"{badge} {title}"
            is_sel = idx == self.selected
            if is_sel:
                attr = curses.color_pair(1) | curses.A_BOLD
                line = line.ljust(left_w - 2)
            else:
                attr = curses.color_pair(2) if enabled else curses.color_pair(4)
            _safe_addstr(self.stdscr, body_top + 1 + row_i, 1, line[: left_w - 2], attr)

        if not self.rules:
            _safe_addstr(self.stdscr, body_top + 2, 1, "(규칙 없음: 'a'로 추가)", curses.color_pair(3))

        # Right pane: rule detail or command output
        if self.right_mode == "output":
            _safe_addstr(
                self.stdscr,
                body_top,
                right_x + 1,
                self.output_title[: right_w - 2],
                curses.color_pair(3) | curses.A_BOLD,
            )
            lines = self.output_lines or ["(출력 없음)"]
        else:
            if self.rules:
                rule = normalize_rule(self.rules[self.selected])
                _safe_addstr(
                    self.stdscr,
                    body_top,
                    right_x + 1,
                    f"규칙 상세 (#{self.selected + 1}) — [Tab: 출력 전환]"[: right_w - 2],
                    curses.color_pair(5) | curses.A_BOLD,
                )
                lines = dump_yaml(rule).splitlines()
                lines.append("")
                lines.append("── 자주 쓰는 필터 예시 ──")
                for k, desc, _ in COMMON_FILTERS[:4]:
                    lines.append(f"  - {k}: {desc}")
                lines.append("── 자주 쓰는 액션 예시 ──")
                for k, desc, _ in COMMON_ACTIONS[:4]:
                    lines.append(f"  - {k}: {desc}")
            else:
                _safe_addstr(
                    self.stdscr,
                    body_top,
                    right_x + 1,
                    "안내",
                    curses.color_pair(5) | curses.A_BOLD,
                )
                lines = [
                    "규칙이 비어 있습니다.",
                    "'a'를 눌러 새 규칙을 추가하거나,",
                    "GUI(Organize GUI.app 또는 `python3 -m organize_gui`)로 열어 시각적으로 편집할 수 있습니다.",
                ]

        max_scroll = max(0, len(lines) - (body_height - 1))
        self.scroll = max(0, min(self.scroll, max_scroll))
        for i in range(body_height - 1):
            line_idx = self.scroll + i
            if line_idx >= len(lines):
                break
            _safe_addstr(self.stdscr, body_top + 1 + i, right_x + 1, lines[line_idx][: right_w - 2])

        # Footer help & status bar
        help_bar = (
            " j/k:이동  Space:ON/OFF  a:추가  e:간편편집  E:YAML편집  y:복제  d:삭제  "
            "K/J:순서  s:저장  c:검사  t:시뮬  r:실행  q:종료 "
        )
        _safe_addstr(self.stdscr, max_y - 2, 0, help_bar.ljust(max_x - 1), curses.A_REVERSE)
        _safe_addstr(self.stdscr, max_y - 1, 0, f" {self.status_msg}", curses.color_pair(3))
        self.stdscr.refresh()

    def run(self) -> int:
        curses.curs_set(0)
        self._init_colors()
        self.stdscr.keypad(True)

        while True:
            self._clamp_selection()
            self._render()
            ch = self.stdscr.get_wch()

            if ch in ("q", "Q"):
                if self.dirty and not self._confirm("저장하지 않은 변경사항이 있습니다. 정말 종료할까요?"):
                    self.status_msg = "종료 취소됨"
                    continue
                return 0
            elif ch in ("j", curses.KEY_DOWN):
                if self.rules and self.selected < len(self.rules) - 1:
                    self.selected += 1
                    self.scroll = 0
                    self.right_mode = "rule"
            elif ch in ("k", curses.KEY_UP):
                if self.rules and self.selected > 0:
                    self.selected -= 1
                    self.scroll = 0
                    self.right_mode = "rule"
            elif ch == " ":
                if self.rules:
                    rule = normalize_rule(self.rules[self.selected])
                    rule["enabled"] = not bool(rule.get("enabled", True))
                    self.rules[self.selected] = rule
                    self.dirty = True
                    state = "활성화" if rule["enabled"] else "비활성화"
                    self.status_msg = f"'{rule['name']}' {state}됨"
            elif ch == "a":
                self._add_rule_wizard()
            elif ch == "e":
                self._quick_edit_rule()
            elif ch == "E":
                if self.rules:
                    edited = self._edit_rule_in_external_editor(self.rules[self.selected])
                    if edited is not None:
                        self.rules[self.selected] = edited
                        self.dirty = True
                        self.right_mode = "rule"
                        self.status_msg = "YAML 편집 반영됨 (s로 저장)"
            elif ch == "y":
                if self.rules:
                    cloned = copy.deepcopy(self.rules[self.selected])
                    cloned["name"] = f"{cloned.get('name', 'Rule')} (copy)"
                    self.rules.insert(self.selected + 1, cloned)
                    self.selected += 1
                    self.dirty = True
                    self.status_msg = f"규칙 복제됨: {cloned['name']}"
            elif ch == "d":
                if self.rules:
                    name = self.rules[self.selected].get("name", f"Rule #{self.selected + 1}")
                    if self._confirm(f"'{name}' 규칙을 삭제할까요?"):
                        self.rules.pop(self.selected)
                        self.dirty = True
                        self.status_msg = f"삭제됨: {name}"
            elif ch == "K":
                if self.rules and self.selected > 0:
                    self.rules[self.selected - 1], self.rules[self.selected] = (
                        self.rules[self.selected],
                        self.rules[self.selected - 1],
                    )
                    self.selected -= 1
                    self.dirty = True
                    self.status_msg = "규칙 순서를 위로 이동했습니다"
            elif ch == "J":
                if self.rules and self.selected < len(self.rules) - 1:
                    self.rules[self.selected + 1], self.rules[self.selected] = (
                        self.rules[self.selected],
                        self.rules[self.selected + 1],
                    )
                    self.selected += 1
                    self.dirty = True
                    self.status_msg = "규칙 순서를 아래로 이동했습니다"
            elif ch == "s":
                self._save()
            elif ch == "c":
                self._run_organize("check")
            elif ch == "t":
                self._run_organize("sim")
            elif ch == "r":
                self._run_organize("run")
            elif ch == "\t":
                self.right_mode = "output" if self.right_mode == "rule" else "rule"
                self.scroll = 0
            elif ch in ("]", curses.KEY_NPAGE):
                self.scroll += 5
            elif ch in ("[", curses.KEY_PPAGE):
                self.scroll = max(0, self.scroll - 5)


def run_tui(config_path: Path) -> int:
    """Launch the curses TUI."""
    return curses.wrapper(lambda stdscr: OrganizeTUI(stdscr, config_path).run())
