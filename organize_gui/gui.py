"""Native macOS Tkinter/ttk GUI editor for tfeldmann/organize."""

from __future__ import annotations

import copy
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any

import yaml

from organize_gui import __version__

from organize_gui.config import (
    COMMON_ACTIONS,
    COMMON_FILTERS,
    dump_yaml,
    load_config,
    load_config_safely,
    normalize_rule,
    run_organize_command,
    save_config,
)
from organize_gui.nl_parser import (
    DEFAULT_MODELS,
    LLMSettings,
    PROVIDER_CATALOG,
    generate_with_llm,
    load_llm_settings,
    parse_local_nl,
    save_llm_settings,
)
from organize_gui.i18n import (
    DONATE_URL,
    REPO_URL,
    SUPPORTED_LANGUAGES,
    UPSTREAM_URL,
    get_manual,
    load_language,
    save_language,
    tr,
)
from organize_gui.scheduler_launchd import (
    WEEKDAY_LABELS,
    LaunchdSchedule,
    extract_rule_locations,
    install_launchd_schedule,
    is_launchd_loaded,
    load_launchd_schedule,
    read_schedule_logs,
    uninstall_launchd_schedule,
)

RECIPE_TEMPLATES: list[tuple[str, dict[str, Any]]] = [
    (
        "7일 지난 DMG 제거",
        {
            "name": "다운받은 지 7일 지난 DMG 제거",
            "enabled": True,
            "locations": ["~/Downloads"],
            "subfolders": False,
            "targets": "files",
            "filter_mode": "all",
            "filters": [
                {"extension": "dmg"},
                {"lastmodified": {"days": 7, "mode": "older"}},
            ],
            "actions": ["trash"],
        },
    ),
    (
        "데스크톱 스크린샷 정리",
        {
            "name": "데스크톱 스크린샷 폴더로 이동",
            "enabled": True,
            "locations": ["~/Desktop"],
            "subfolders": False,
            "targets": "files",
            "filter_mode": "all",
            "filters": [
                {"extension": ["png", "jpg"]},
                {"name": {"startswith": "Screenshot"}},
            ],
            "actions": [
                {"move": {"dest": "~/Desktop/Screenshots/", "on_conflict": "rename_new"}}
            ],
        },
    ),
    (
        "30일 지난 압축파일 정리",
        {
            "name": "30일 지난 다운로드 압축파일 휴지통",
            "enabled": True,
            "locations": ["~/Downloads"],
            "subfolders": False,
            "targets": "files",
            "filter_mode": "all",
            "filters": [
                {"extension": ["zip", "tar", "gz", "7z"]},
                {"lastmodified": {"days": 30, "mode": "older"}},
            ],
            "actions": ["trash"],
        },
    ),
]

KOREAN_MANUAL = """[Organize GUI 한글 사용 매뉴얼 — organize v3 기준]

1. 기본 사용 순서
  ① 왼쪽 상단 [+ 새 규칙] 버튼으로 규칙을 추가하거나, 상단의 [예제 규칙 바로 추가] 버튼을 누릅니다.
  ② [규칙 편집기] 탭에서 감시 폴더(locations), 필터(filters), 액션(actions)을 설정합니다.
  ③ 상단 [시뮬레이션] 버튼을 눌러 실제 파일이 어떻게 처리될지 안전하게 먼저 확인합니다.
     (시뮬레이션은 파일을 실제로 옮기거나 지우지 않습니다.)
  ④ 결과가 의도한 대로 맞으면 [실제 실행] 버튼을 눌러 적용합니다.
  ⑤ 저장(⌘S) 시 기존 config.yaml은 같은 폴더에 config.yaml.bak으로 자동 백업됩니다.

2. 대표 예제: 다운받은 지 7일 지난 .dmg 파일 제거
  - 감시 폴더(locations): ~/Downloads
  - 필터 모드(filter_mode): all (아래 두 조건을 모두 만족할 때만 실행)
  - 필터(filters):
      - extension: dmg
      - lastmodified:
          days: 7
          mode: older
  - 액션(actions):
      - trash          # 휴지통으로 이동 (안전, 추천)
      # - delete       # 휴지통을 거치지 않고 영구 삭제 (복구 불가, 주의)

  ※ 참고: 파일이 생성(다운로드)된 시점 기준으로 자르고 싶다면 lastmodified 대신 created를 써도 됩니다.

3. 자주 쓰는 필터 (filters)
  - extension: pdf              # 단일 확장자 또는 [pdf, dmg, zip] 리스트
  - name:
      startswith: Screenshot    # 파일명 시작/포함(contains)/끝(endswith)
  - lastmodified:
      days: 7                   # 7일 이상(older) / 이내(newer) 수정된 파일
      mode: older
  - created:
      days: 7                   # 생성일 기준 7일 이상 경과
      mode: older
  - size: "> 100MB"             # 파일 크기 조건 (>, <, >=, <= 지원)
  - duplicate                   # 내용이 동일한 중복 파일 감지
  - empty                       # 크기가 0인 빈 파일/폴더

4. 자주 쓰는 액션 (actions)
  - move:
      dest: ~/Downloads/Sorted/ # 대상 폴더로 이동
      on_conflict: rename_new   # 이름 충돌 시 처리 (skip | overwrite | trash | rename_new)
  - copy:
      dest: ~/Downloads/Backup/
      on_conflict: skip
  - rename: "{path.stem}_backup{path.suffix}"
  - trash                       # macOS 휴지통으로 이동 (안전)
  - delete                      # 영구 삭제 (복구 불가)
  - macos_tags: ["정리됨"]      # Finder 태그 추가
  - echo: "대상 발견: {path}"   # 실제 작업 없이 로그만 출력 (테스트용)

5. 자주 쓰는 플레이스홀더 (rename / move / echo 등에서 사용)
  - {path}                      # 전체 파일 경로
  - {path.stem}                 # 확장자를 제외한 파일명
  - {path.suffix}               # 점(.) 포함 확장자 (예: .dmg)
  - {created.strftime('%Y-%m-%d')}  # 생성 날짜 (예: 2026-12-07)
  - {now().strftime('%Y-%m-%d')}    # 현재 날짜

6. 안전 수칙
  - 새 규칙을 만든 뒤에는 반드시 [문법 검사] → [시뮬레이션] 순서로 먼저 확인하세요.
  - 삭제 작업은 가급적 delete 대신 trash(휴지통 이동)를 사용하세요.
  - 필터 모드(filter_mode)가 all이면 모든 필터를 만족해야 실행되고, any이면 하나만 만족해도 실행됩니다.
"""


class OrganizeGUI(tk.Tk):
    def __init__(self, config_path: Path) -> None:
        super().__init__()
        self.title("Organize GUI")
        self.geometry("1240x820")
        self.minsize(1020, 680)

        self.config_path = config_path
        self.data, self.file_existed, self.load_error = load_config_safely(config_path)
        self.data["rules"] = [normalize_rule(r) for r in self.data.get("rules", [])]
        self.selected_index: int | None = 0 if self.data["rules"] else None
        self.dirty = not self.file_existed
        self._loading_form = False
        self._running_cmd = False
        self.lang = load_language()
        self.llm_settings = load_llm_settings()

        self._setup_style()
        self._build_ui()
        self._bind_shortcuts()
        self._refresh_rule_list()
        self._load_selected_rule_to_form()
        self._update_header()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if self.load_error:
            messagebox.showerror(
                "설정 파일 오류",
                "설정 파일을 불러오는 데 실패해 새 시작 설정으로 진행합니다.\n"
                f"파일: {self.config_path}\n오류: {self.load_error}\n\n"
                "저장하면 기존 파일이 config.yaml.bak으로 백업된 뒤 새로 기록됩니다.",
            )

    @property
    def rules(self) -> list[dict[str, Any]]:
        return self.data.setdefault("rules", [])

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        for theme in ("aqua", "clam", "default"):
            if theme in style.theme_names():
                style.theme_use(theme)
                break
        style.configure("Title.TLabel", font=("SF Pro Text", 13, "bold"))
        style.configure("Path.TLabel", font=("Menlo", 11))
        style.configure("Section.TLabel", font=("SF Pro Text", 11, "bold"))

    def _build_ui(self) -> None:
        # Top toolbar (2 rows so buttons never clip on narrower windows)
        top_wrap = ttk.Frame(self, padding=(12, 10, 12, 6))
        top_wrap.pack(fill=tk.X)

        top_file = ttk.Frame(top_wrap)
        top_file.pack(fill=tk.X, pady=(0, 6))

        self.lbl_config_file = ttk.Label(top_file, text=tr(self.lang, "config_file"), style="Section.TLabel")
        self.lbl_config_file.pack(side=tk.LEFT)
        self.path_var = tk.StringVar()
        ttk.Label(top_file, textvariable=self.path_var, style="Path.TLabel").pack(
            side=tk.LEFT, padx=(6, 8)
        )
        self.btn_open = ttk.Button(top_file, text=tr(self.lang, "btn_open"), command=self._open_config_dialog)
        self.btn_open.pack(side=tk.LEFT, padx=2)
        self.btn_save_as = ttk.Button(top_file, text=tr(self.lang, "btn_save_as"), command=self._save_as_dialog)
        self.btn_save_as.pack(side=tk.LEFT, padx=2)
        self.btn_app_settings = ttk.Button(
            top_file, text=tr(self.lang, "btn_app_settings"), command=self._open_app_settings_dialog
        )
        self.btn_app_settings.pack(side=tk.RIGHT, padx=2)

        top_actions = ttk.Frame(top_wrap)
        top_actions.pack(fill=tk.X)

        self.btn_save = ttk.Button(top_actions, text=tr(self.lang, "btn_save"), command=self._save)
        self.btn_save.pack(side=tk.LEFT, padx=(0, 4))
        self.btn_check = ttk.Button(
            top_actions, text=tr(self.lang, "btn_check"), command=lambda: self._run_organize("check")
        )
        self.btn_check.pack(side=tk.LEFT, padx=4)
        self.btn_sim = ttk.Button(
            top_actions, text=tr(self.lang, "btn_sim"), command=lambda: self._run_organize("sim")
        )
        self.btn_sim.pack(side=tk.LEFT, padx=4)
        self.btn_run = ttk.Button(
            top_actions, text=tr(self.lang, "btn_run"), command=lambda: self._run_organize("run")
        )
        self.btn_run.pack(side=tk.LEFT, padx=4)
        self.var_sched_btn = tk.StringVar()
        self._refresh_schedule_button()
        ttk.Button(
            top_actions, textvariable=self.var_sched_btn, command=self._open_schedule_dialog
        ).pack(side=tk.RIGHT, padx=(4, 0))

        ttk.Separator(self, orient=tk.HORIZONTAL).pack(fill=tk.X)

        # Cal366-style Natural Language + LLM Rule Bar
        nl_bar = ttk.Frame(self, padding=(12, 8, 12, 8))
        nl_bar.pack(fill=tk.X)

        self.lbl_nl = ttk.Label(nl_bar, text=tr(self.lang, "nl_label"), style="Section.TLabel")
        self.lbl_nl.pack(side=tk.LEFT, padx=(0, 6))
        self.var_nl_prompt = tk.StringVar()
        self.ent_nl = ttk.Entry(nl_bar, textvariable=self.var_nl_prompt)
        self.ent_nl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self.ent_nl.insert(0, tr(self.lang, "nl_placeholder"))
        self._nl_placeholder_active = True
        self.ent_nl.bind("<FocusIn>", self._on_nl_focus_in)
        self.ent_nl.bind("<Return>", lambda _e: self._generate_rule_from_nl())

        self.var_nl_mode = tk.StringVar(value=tr(self.lang, "nl_mode_local"))
        self.cb_nl_mode = ttk.Combobox(
            nl_bar,
            textvariable=self.var_nl_mode,
            values=(tr(self.lang, "nl_mode_local"), tr(self.lang, "nl_mode_llm")),
            state="readonly",
            width=18,
        )
        self.cb_nl_mode.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_nl_go = ttk.Button(nl_bar, text=tr(self.lang, "btn_nl_go"), command=self._generate_rule_from_nl)
        self.btn_nl_go.pack(side=tk.LEFT, padx=(0, 4))
        self.var_llm_btn = tk.StringVar()
        self._update_llm_button_label()
        ttk.Button(nl_bar, textvariable=self.var_llm_btn, command=self._open_llm_settings_dialog).pack(
            side=tk.LEFT
        )

        ttk.Separator(self, orient=tk.HORIZONTAL).pack(fill=tk.X)

        # Vertical paned window: main editor (top) + console output (bottom)
        v_pane = ttk.PanedWindow(self, orient=tk.VERTICAL)
        v_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        # Horizontal paned window: rule list (left) + editor tabs (right)
        h_pane = ttk.PanedWindow(v_pane, orient=tk.HORIZONTAL)
        v_pane.add(h_pane, weight=4)

        # Left pane: rule list
        left_frame = ttk.Frame(h_pane, padding=(0, 0, 8, 0))
        h_pane.add(left_frame, weight=1)

        list_header = ttk.Frame(left_frame)
        list_header.pack(fill=tk.X, pady=(0, 6))
        self.rule_count_var = tk.StringVar(value=tr(self.lang, "rules_count", n=0))
        ttk.Label(list_header, textvariable=self.rule_count_var, style="Title.TLabel").pack(
            side=tk.LEFT
        )
        self.btn_new_rule = ttk.Button(list_header, text=tr(self.lang, "btn_new_rule"), command=self._add_rule)
        self.btn_new_rule.pack(side=tk.RIGHT)

        list_wrap = ttk.Frame(left_frame)
        list_wrap.pack(fill=tk.BOTH, expand=True)

        self.rule_listbox = tk.Listbox(
            list_wrap,
            exportselection=False,
            font=("SF Pro Text", 12),
            activestyle="none",
            selectmode=tk.SINGLE,
            width=28,
        )
        list_scroll = ttk.Scrollbar(list_wrap, orient=tk.VERTICAL, command=self.rule_listbox.yview)
        self.rule_listbox.configure(yscrollcommand=list_scroll.set)
        self.rule_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        list_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.rule_listbox.bind("<<ListboxSelect>>", self._on_rule_select)

        list_btns = ttk.Frame(left_frame, padding=(0, 6, 0, 0))
        list_btns.pack(fill=tk.X)
        self.btn_on_off = ttk.Button(list_btns, text=tr(self.lang, "btn_on_off"), command=self._toggle_enabled)
        self.btn_on_off.pack(side=tk.LEFT, padx=(0, 2))
        ttk.Button(list_btns, text="▲", width=2, command=lambda: self._move_rule(-1)).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(list_btns, text="▼", width=2, command=lambda: self._move_rule(1)).pack(
            side=tk.LEFT, padx=2
        )
        self.btn_duplicate = ttk.Button(list_btns, text=tr(self.lang, "btn_duplicate"), command=self._duplicate_rule)
        self.btn_duplicate.pack(side=tk.LEFT, padx=2)
        self.btn_delete = ttk.Button(list_btns, text=tr(self.lang, "btn_delete"), command=self._delete_rule)
        self.btn_delete.pack(side=tk.RIGHT, padx=(2, 0))

        # Right pane: Notebook (Form Editor / Full YAML / Manual)
        right_frame = ttk.Frame(h_pane)
        h_pane.add(right_frame, weight=3)

        self.notebook = ttk.Notebook(right_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self.tab_form = ttk.Frame(self.notebook, padding=10)
        self.tab_raw = ttk.Frame(self.notebook, padding=10)
        self.tab_manual = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.tab_form, text=tr(self.lang, "tab_form"))
        self.notebook.add(self.tab_raw, text=tr(self.lang, "tab_raw"))
        self.notebook.add(self.tab_manual, text=tr(self.lang, "tab_manual"))

        self._build_form_tab()
        self._build_raw_tab()
        self._build_manual_tab()

        # Bottom console pane
        console_frame = ttk.Frame(v_pane, padding=(0, 6, 0, 0))
        v_pane.add(console_frame, weight=1)

        console_bar = ttk.Frame(console_frame)
        console_bar.pack(fill=tk.X, pady=(0, 4))
        self.console_title_var = tk.StringVar(value=tr(self.lang, "console_title"))
        ttk.Label(console_bar, textvariable=self.console_title_var, style="Section.TLabel").pack(
            side=tk.LEFT
        )
        self.btn_clear_console = ttk.Button(console_bar, text=tr(self.lang, "btn_clear_console"), command=self._clear_console)
        self.btn_clear_console.pack(side=tk.RIGHT)

        self.console_text = scrolledtext.ScrolledText(
            console_frame,
            height=8,
            font=("Menlo", 11),
            wrap=tk.WORD,
            state=tk.DISABLED,
        )
        self.console_text.pack(fill=tk.BOTH, expand=True)
        self._write_console(
            "준비됨. 왼쪽에서 규칙을 선택해 편집하고, 상단의 '시뮬레이션' 버튼으로 안전하게 테스트해 보세요.\n"
            "처음이시라면 오른쪽 '사용 매뉴얼' 탭에서 한글 가이드와 원클릭 예제 규칙을 확인할 수 있습니다."
        )

    def _build_form_tab(self) -> None:
        # Row 1: toggles
        row_flags = ttk.Frame(self.tab_form)
        row_flags.pack(fill=tk.X, pady=(0, 8))

        self.var_enabled = tk.BooleanVar(value=True)
        self.var_subfolders = tk.BooleanVar(value=False)
        self.chk_enabled_btn = ttk.Checkbutton(
            row_flags,
            text=tr(self.lang, "chk_enabled"),
            variable=self.var_enabled,
            command=self._sync_form_to_state,
        )
        self.chk_enabled_btn.pack(side=tk.LEFT, padx=(0, 16))
        self.chk_subfolders_btn = ttk.Checkbutton(
            row_flags,
            text=tr(self.lang, "chk_subfolders"),
            variable=self.var_subfolders,
            command=self._sync_form_to_state,
        )
        self.chk_subfolders_btn.pack(side=tk.LEFT)

        # Row 2: name, tags, targets, filter_mode
        meta_grid = ttk.Frame(self.tab_form)
        meta_grid.pack(fill=tk.X, pady=(0, 8))
        meta_grid.columnconfigure(1, weight=2)
        meta_grid.columnconfigure(3, weight=1)

        self.lbl_rule_name = ttk.Label(meta_grid, text=tr(self.lang, "lbl_rule_name"))
        self.lbl_rule_name.grid(row=0, column=0, sticky=tk.W, padx=(0, 6), pady=3)
        self.var_name = tk.StringVar()
        ent_name = ttk.Entry(meta_grid, textvariable=self.var_name)
        ent_name.grid(row=0, column=1, sticky=tk.EW, padx=(0, 14), pady=3)
        ent_name.bind("<FocusOut>", lambda _e: self._sync_form_to_state())
        ent_name.bind("<Return>", lambda _e: self._sync_form_to_state())

        self.lbl_tags = ttk.Label(meta_grid, text=tr(self.lang, "lbl_tags"))
        self.lbl_tags.grid(row=0, column=2, sticky=tk.W, padx=(0, 6), pady=3)
        self.var_tags = tk.StringVar()
        ent_tags = ttk.Entry(meta_grid, textvariable=self.var_tags)
        ent_tags.grid(row=0, column=3, sticky=tk.EW, pady=3)
        ent_tags.bind("<FocusOut>", lambda _e: self._sync_form_to_state())

        self.lbl_targets = ttk.Label(meta_grid, text=tr(self.lang, "lbl_targets"))
        self.lbl_targets.grid(row=1, column=0, sticky=tk.W, padx=(0, 6), pady=3)
        self.var_targets = tk.StringVar(value="files")
        cb_targets = ttk.Combobox(
            meta_grid, textvariable=self.var_targets, values=("files", "dirs"), state="readonly", width=12
        )
        cb_targets.grid(row=1, column=1, sticky=tk.W, pady=3)
        cb_targets.bind("<<ComboboxSelected>>", lambda _e: self._sync_form_to_state())

        self.lbl_filter_mode = ttk.Label(meta_grid, text=tr(self.lang, "lbl_filter_mode"))
        self.lbl_filter_mode.grid(row=1, column=2, sticky=tk.W, padx=(0, 6), pady=3)
        self.var_filter_mode = tk.StringVar(value="all")
        cb_fmode = ttk.Combobox(
            meta_grid,
            textvariable=self.var_filter_mode,
            values=("all", "any", "none"),
            state="readonly",
            width=12,
        )
        cb_fmode.grid(row=1, column=3, sticky=tk.W, pady=3)
        cb_fmode.bind("<<ComboboxSelected>>", lambda _e: self._sync_form_to_state())

        # Row 3: locations + browse folder button
        loc_header = ttk.Frame(self.tab_form)
        loc_header.pack(fill=tk.X, pady=(4, 2))
        self.lbl_locations = ttk.Label(loc_header, text=tr(self.lang, "lbl_locations"), style="Section.TLabel")
        self.lbl_locations.pack(side=tk.LEFT)
        self.btn_add_folder = ttk.Button(loc_header, text=tr(self.lang, "btn_add_folder"), command=self._browse_add_folder)
        self.btn_add_folder.pack(side=tk.RIGHT)

        self.txt_locations = scrolledtext.ScrolledText(self.tab_form, height=3, font=("Menlo", 11))
        self.txt_locations.pack(fill=tk.X, pady=(0, 8))
        self.txt_locations.bind("<FocusOut>", lambda _e: self._sync_form_to_state())

        # Row 4: Filters & Actions side-by-side
        fa_pane = ttk.PanedWindow(self.tab_form, orient=tk.HORIZONTAL)
        fa_pane.pack(fill=tk.BOTH, expand=True)

        # Filters box
        f_frame = ttk.Frame(fa_pane, padding=(0, 0, 6, 0))
        fa_pane.add(f_frame, weight=1)
        self.lbl_filters = ttk.Label(f_frame, text=tr(self.lang, "lbl_filters"), style="Section.TLabel")
        self.lbl_filters.pack(anchor=tk.W)
        f_preset_bar = ttk.Frame(f_frame)
        f_preset_bar.pack(fill=tk.X, pady=(3, 4))
        for idx, (name, _desc, sample) in enumerate(COMMON_FILTERS[:5]):
            ttk.Button(
                f_preset_bar,
                text=f"+{name}",
                command=lambda n=name, s=sample: self._insert_preset("filters", n, s),
            ).grid(row=idx // 3, column=idx % 3, sticky=tk.W, padx=(0, 4), pady=2)

        self.txt_filters = scrolledtext.ScrolledText(f_frame, height=10, font=("Menlo", 11))
        self.txt_filters.pack(fill=tk.BOTH, expand=True)
        self.txt_filters.bind("<FocusOut>", lambda _e: self._sync_form_to_state())

        # Actions box
        a_frame = ttk.Frame(fa_pane, padding=(6, 0, 0, 0))
        fa_pane.add(a_frame, weight=1)
        self.lbl_actions = ttk.Label(a_frame, text=tr(self.lang, "lbl_actions"), style="Section.TLabel")
        self.lbl_actions.pack(anchor=tk.W)
        a_preset_bar = ttk.Frame(a_frame)
        a_preset_bar.pack(fill=tk.X, pady=(3, 4))
        for idx, (name, _desc, sample) in enumerate(COMMON_ACTIONS[:5]):
            ttk.Button(
                a_preset_bar,
                text=f"+{name}",
                command=lambda n=name, s=sample: self._insert_preset("actions", n, s),
            ).grid(row=idx // 3, column=idx % 3, sticky=tk.W, padx=(0, 4), pady=2)

        self.txt_actions = scrolledtext.ScrolledText(a_frame, height=10, font=("Menlo", 11))
        self.txt_actions.pack(fill=tk.BOTH, expand=True)
        self.txt_actions.bind("<FocusOut>", lambda _e: self._sync_form_to_state())

    def _build_raw_tab(self) -> None:
        raw_bar = ttk.Frame(self.tab_raw)
        raw_bar.pack(fill=tk.X, pady=(0, 6))
        self.lbl_raw_yaml = ttk.Label(raw_bar, text=tr(self.lang, "lbl_raw_yaml"), style="Section.TLabel")
        self.lbl_raw_yaml.pack(side=tk.LEFT)
        self.btn_apply_raw = ttk.Button(raw_bar, text=tr(self.lang, "btn_apply_raw"), command=self._apply_raw_yaml)
        self.btn_apply_raw.pack(side=tk.RIGHT)

        self.txt_raw = scrolledtext.ScrolledText(self.tab_raw, font=("Menlo", 11))
        self.txt_raw.pack(fill=tk.BOTH, expand=True)

    def _build_manual_tab(self) -> None:
        recipe_bar = ttk.Frame(self.tab_manual)
        recipe_bar.pack(fill=tk.X, pady=(0, 8))
        self.lbl_recipes = ttk.Label(recipe_bar, text=tr(self.lang, "lbl_recipes"), style="Section.TLabel")
        self.lbl_recipes.pack(side=tk.LEFT, padx=(0, 8))
        for label, template in RECIPE_TEMPLATES:
            ttk.Button(
                recipe_bar,
                text=f"+ {label}",
                command=lambda tpl=template: self._add_recipe_rule(tpl),
            ).pack(side=tk.LEFT, padx=(0, 6))

        self.manual_box = scrolledtext.ScrolledText(
            self.tab_manual,
            font=("SF Pro Text", 12),
            wrap=tk.WORD,
            padx=10,
            pady=10,
        )
        self.manual_box.pack(fill=tk.BOTH, expand=True)
        self.manual_box.insert("1.0", get_manual(self.lang))
        self.manual_box.configure(state=tk.DISABLED)

    def _bind_shortcuts(self) -> None:
        self.bind("<Command-s>", lambda _e: self._save())
        self.bind("<Control-s>", lambda _e: self._save())

    def _update_header(self) -> None:
        mark = " *" if self.dirty else ""
        self.path_var.set(f"{self.config_path}{mark}")
        self.title(f"Organize GUI v{__version__} — {self.config_path.name}{mark}")

    def _set_dirty(self, dirty: bool = True) -> None:
        self.dirty = dirty
        self._update_header()

    def _refresh_rule_list(self) -> None:
        self.rule_listbox.delete(0, tk.END)
        for idx, rule in enumerate(self.rules):
            enabled = rule.get("enabled", True) is not False
            prefix = "[ON]  " if enabled else "[OFF] "
            name = str(rule.get("name") or f"Rule #{idx + 1}")
            self.rule_listbox.insert(tk.END, prefix + name)
            if not enabled:
                self.rule_listbox.itemconfig(idx, foreground="#888888")

        self.rule_count_var.set(tr(self.lang, "rules_count", n=len(self.rules)))
        if self.selected_index is not None and 0 <= self.selected_index < len(self.rules):
            self.rule_listbox.selection_clear(0, tk.END)
            self.rule_listbox.selection_set(self.selected_index)
            self.rule_listbox.see(self.selected_index)

    def _load_selected_rule_to_form(self) -> None:
        self._loading_form = True
        try:
            if self.selected_index is None or not (0 <= self.selected_index < len(self.rules)):
                self.var_name.set("")
                self.var_tags.set("")
                self.var_enabled.set(True)
                self.var_subfolders.set(False)
                self.var_targets.set("files")
                self.var_filter_mode.set("all")
                for box in (self.txt_locations, self.txt_filters, self.txt_actions):
                    box.delete("1.0", tk.END)
                return

            rule = normalize_rule(self.rules[self.selected_index])
            self.var_name.set(str(rule.get("name", "")))
            self.var_enabled.set(rule.get("enabled", True) is not False)
            self.var_subfolders.set(bool(rule.get("subfolders", False)))
            self.var_targets.set(str(rule.get("targets", "files")))
            self.var_filter_mode.set(str(rule.get("filter_mode", "all")))

            tags = rule.get("tags", [])
            self.var_tags.set(", ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags))

            locs = rule.get("locations", [])
            locs_text = "\n".join(str(x) for x in locs) if isinstance(locs, list) else str(locs)
            self.txt_locations.delete("1.0", tk.END)
            self.txt_locations.insert("1.0", locs_text)

            self.txt_filters.delete("1.0", tk.END)
            self.txt_filters.insert("1.0", dump_yaml(rule.get("filters", [])))

            self.txt_actions.delete("1.0", tk.END)
            self.txt_actions.insert("1.0", dump_yaml(rule.get("actions", [])))
        finally:
            self._loading_form = False

    def _sync_form_to_state(self) -> bool:
        if self._loading_form or self.selected_index is None:
            return True
        if not (0 <= self.selected_index < len(self.rules)):
            return True

        rule = self.rules[self.selected_index]
        rule["name"] = self.var_name.get().strip() or f"Rule #{self.selected_index + 1}"
        rule["enabled"] = bool(self.var_enabled.get())
        rule["subfolders"] = bool(self.var_subfolders.get())
        rule["targets"] = self.var_targets.get() or "files"
        rule["filter_mode"] = self.var_filter_mode.get() or "all"

        tags = [t.strip() for t in self.var_tags.get().split(",") if t.strip()]
        if tags:
            rule["tags"] = tags
        else:
            rule.pop("tags", None)

        loc_lines = [
            line.strip()
            for line in self.txt_locations.get("1.0", tk.END).splitlines()
            if line.strip()
        ]
        rule["locations"] = loc_lines or ["~/Downloads"]

        try:
            filters_raw = self.txt_filters.get("1.0", tk.END).strip()
            filters_val = yaml.safe_load(filters_raw) if filters_raw else []
            if filters_val is None:
                filters_val = []
            if not isinstance(filters_val, list):
                raise ValueError("filters는 YAML 리스트(- ...) 형식이어야 합니다.")

            actions_raw = self.txt_actions.get("1.0", tk.END).strip()
            actions_val = yaml.safe_load(actions_raw) if actions_raw else []
            if actions_val is None:
                actions_val = []
            if not isinstance(actions_val, list):
                raise ValueError("actions는 YAML 리스트(- ...) 형식이어야 합니다.")
        except Exception as exc:
            self._write_console(f"YAML 형식 오류: {exc}", title="입력 오류")
            return False

        rule["filters"] = filters_val
        rule["actions"] = actions_val
        self._set_dirty(True)
        self._refresh_rule_list()
        return True

    def _on_rule_select(self, _event: Any = None) -> None:
        sel = self.rule_listbox.curselection()
        if not sel:
            return
        next_idx = int(sel[0])
        if next_idx == self.selected_index:
            return
        if not self._sync_form_to_state():
            if self.selected_index is not None:
                self.rule_listbox.selection_clear(0, tk.END)
                self.rule_listbox.selection_set(self.selected_index)
            return
        self.selected_index = next_idx
        self._load_selected_rule_to_form()

    def _on_tab_changed(self, _event: Any = None) -> None:
        current = self.notebook.index(self.notebook.select())
        if current == 1:
            self._sync_form_to_state()
            self.txt_raw.delete("1.0", tk.END)
            self.txt_raw.insert("1.0", dump_yaml(self.data))
        elif current == 0:
            self._load_selected_rule_to_form()

    def _apply_raw_yaml(self) -> bool:
        try:
            parsed = yaml.safe_load(self.txt_raw.get("1.0", tk.END))
            if not isinstance(parsed, dict) or not isinstance(parsed.get("rules"), list):
                raise ValueError("최상위에 'rules' 리스트가 있어야 합니다.")
            parsed["rules"] = [normalize_rule(r) for r in parsed["rules"]]
            self.data = parsed
            if self.rules:
                self.selected_index = min(self.selected_index or 0, len(self.rules) - 1)
            else:
                self.selected_index = None
            self._set_dirty(True)
            self._refresh_rule_list()
            self._load_selected_rule_to_form()
            self._write_console("전체 YAML을 규칙 목록에 반영했습니다.", title="YAML 반영 완료")
            return True
        except Exception as exc:
            messagebox.showerror("YAML 오류", str(exc))
            return False

    def _browse_add_folder(self) -> None:
        folder = filedialog.askdirectory(title="감시할 폴더 선택")
        if not folder:
            return
        home = str(Path.home())
        if folder.startswith(home):
            folder = "~" + folder[len(home) :]
        existing = self.txt_locations.get("1.0", tk.END).strip()
        new_text = f"{existing}\n{folder}" if existing else folder
        self.txt_locations.delete("1.0", tk.END)
        self.txt_locations.insert("1.0", new_text)
        self._sync_form_to_state()

    def _insert_preset(self, field: str, name: str, sample: Any) -> None:
        if self.selected_index is None:
            return
        if not self._sync_form_to_state():
            return
        rule = self.rules[self.selected_index]
        entry: Any = name if sample is None else {name: copy.deepcopy(sample)}
        rule.setdefault(field, []).append(entry)
        self._set_dirty(True)
        self._load_selected_rule_to_form()

    def _add_recipe_rule(self, template: dict[str, Any]) -> None:
        self.rules.append(copy.deepcopy(template))
        self.selected_index = len(self.rules) - 1
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()
        self.notebook.select(0)
        self._write_console(
            f"예제 규칙이 추가되었습니다: {template['name']}\n먼저 '시뮬레이션' 버튼으로 결과를 확인해 보세요.",
            title="예제 규칙 추가됨",
        )

    def _add_rule(self) -> None:
        if not self._sync_form_to_state():
            return
        self.rules.append(
            {
                "name": f"New Rule {len(self.rules) + 1}",
                "enabled": True,
                "locations": ["~/Downloads"],
                "subfolders": False,
                "targets": "files",
                "filter_mode": "all",
                "filters": [{"extension": ["pdf"]}],
                "actions": [{"echo": "Matched: {path}"}],
            }
        )
        self.selected_index = len(self.rules) - 1
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()

    def _toggle_enabled(self) -> None:
        if self.selected_index is None or not self.rules:
            return
        rule = self.rules[self.selected_index]
        rule["enabled"] = not (rule.get("enabled", True) is not False)
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()

    def _duplicate_rule(self) -> None:
        if self.selected_index is None or not self.rules:
            return
        if not self._sync_form_to_state():
            return
        cloned = copy.deepcopy(self.rules[self.selected_index])
        cloned["name"] = f"{cloned.get('name', 'Rule')} (copy)"
        self.rules.insert(self.selected_index + 1, cloned)
        self.selected_index += 1
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()

    def _delete_rule(self) -> None:
        if self.selected_index is None or not self.rules:
            return
        name = self.rules[self.selected_index].get("name", f"Rule #{self.selected_index + 1}")
        if not messagebox.askyesno("규칙 삭제", f"'{name}' 규칙을 삭제할까요?"):
            return
        self.rules.pop(self.selected_index)
        self.selected_index = min(self.selected_index, len(self.rules) - 1) if self.rules else None
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()

    def _move_rule(self, delta: int) -> None:
        if self.selected_index is None:
            return
        nxt = self.selected_index + delta
        if not (0 <= nxt < len(self.rules)):
            return
        self._sync_form_to_state()
        self.rules[self.selected_index], self.rules[nxt] = (
            self.rules[nxt],
            self.rules[self.selected_index],
        )
        self.selected_index = nxt
        self._set_dirty(True)
        self._refresh_rule_list()

    def _open_config_dialog(self) -> None:
        if self.dirty and not messagebox.askyesno(
            "저장되지 않은 변경사항", "저장하지 않은 변경사항을 버리고 다른 파일을 열까요?"
        ):
            return
        chosen = filedialog.askopenfilename(
            title="organize config.yaml 열기",
            initialdir=str(self.config_path.parent) if self.config_path.parent.exists() else str(Path.home()),
            filetypes=[("YAML files", "*.yaml *.yml"), ("All files", "*.*")],
        )
        if not chosen:
            return
        try:
            new_path = Path(chosen)
            data, existed = load_config(new_path)
            data["rules"] = [normalize_rule(r) for r in data.get("rules", [])]
            self.config_path = new_path
            self.data = data
            self.file_existed = existed
            self.selected_index = 0 if self.rules else None
            self._set_dirty(False)
            self._refresh_rule_list()
            self._load_selected_rule_to_form()
            self._write_console(f"불러옴: {new_path}", title="파일 열기 완료")
        except Exception as exc:
            messagebox.showerror("파일 열기 오류", str(exc))

    def _save_as_dialog(self) -> None:
        chosen = filedialog.asksaveasfilename(
            title="config.yaml 다른 이름으로 저장",
            defaultextension=".yaml",
            initialfile=self.config_path.name,
            filetypes=[("YAML files", "*.yaml *.yml"), ("All files", "*.*")],
        )
        if not chosen:
            return
        self.config_path = Path(chosen)
        self._save()

    def _save(self) -> bool:
        current_tab = self.notebook.index(self.notebook.select())
        if current_tab == 1:
            if not self._apply_raw_yaml():
                return False
        elif current_tab == 0:
            if not self._sync_form_to_state():
                return False
        try:
            backup = save_config(self.config_path, self.data, create_backup=True)
            self.file_existed = True
            self._set_dirty(False)
            msg = f"저장 완료: {self.config_path}"
            if backup:
                msg += f"\n백업 생성됨: {backup}"
            self._write_console(msg, title="저장 완료")
            return True
        except Exception as exc:
            messagebox.showerror("저장 실패", str(exc))
            return False

    def _run_organize(self, action: str) -> None:
        if self._running_cmd:
            return
        if self.dirty:
            if not self._save():
                return
        if action == "run" and not messagebox.askyesno(
            "실제 실행 확인",
            "실제로 `organize run`을 실행할까요?\n규칙에 따라 파일이 이동되거나 휴지통으로 옮겨질 수 있습니다.",
        ):
            return

        self._running_cmd = True
        self._set_cmd_buttons_state(tk.DISABLED)
        self._write_console("실행 중...", title=f"organize {action} 실행 중")

        def worker() -> None:
            result = run_organize_command(action, self.config_path)
            self.after(0, lambda: self._on_organize_done(action, result))

        threading.Thread(target=worker, daemon=True).start()

    def _on_organize_done(self, action: str, result: Any) -> None:
        self._running_cmd = False
        self._set_cmd_buttons_state(tk.NORMAL)
        status = "성공" if result.ok else f"오류 (code={result.returncode})"
        self._write_console(result.combined_output, title=f"organize {action} — {status}")

    def _set_cmd_buttons_state(self, state: str) -> None:
        for btn in (self.btn_save, self.btn_check, self.btn_sim, self.btn_run):
            btn.configure(state=state)

    def _write_console(self, text: str, title: str | None = None) -> None:
        if title:
            self.console_title_var.set(title)
        self.console_text.configure(state=tk.NORMAL)
        self.console_text.delete("1.0", tk.END)
        self.console_text.insert("1.0", text)
        self.console_text.configure(state=tk.DISABLED)

    def _clear_console(self) -> None:
        self._write_console("", title="실행 출력 콘솔")

    def _on_nl_focus_in(self, _event: Any = None) -> None:
        if self._nl_placeholder_active:
            self.ent_nl.delete(0, tk.END)
            self._nl_placeholder_active = False

    def _generate_rule_from_nl(self) -> None:
        if self._running_cmd:
            return
        prompt = "" if self._nl_placeholder_active else self.var_nl_prompt.get().strip()
        if not prompt:
            messagebox.showinfo("입력 필요", "자연어로 원하는 규칙을 입력해 주세요.\n예: 다운로드에서 7일 지난 dmg 제거")
            return

        use_llm = self.var_nl_mode.get().startswith("LLM")
        if not use_llm:
            # Run in a worker thread too: the local parser cross-checks with an
            # `organize check` subprocess, which must not block the UI thread.
            self._running_cmd = True
            self.btn_nl_go.configure(state=tk.DISABLED)
            self._write_console("로컬 파서로 규칙 생성 중...", title="자연어 규칙 생성 중")

            def worker() -> None:
                try:
                    res = parse_local_nl(prompt)
                    self.after(0, lambda: self._on_nl_done(res, None))
                except Exception as exc:
                    self.after(0, lambda e=exc: self._on_nl_done(None, e, "로컬 파서 오류"))

            threading.Thread(target=worker, daemon=True).start()
            return

        self._running_cmd = True
        self.btn_nl_go.configure(state=tk.DISABLED)
        self._write_console(
            f"LLM({self.llm_settings.provider}/{self.llm_settings.model})으로 규칙 생성 및 organize v3 문법 하네스 검증 중...",
            title="LLM 규칙 생성 중",
        )

        def worker() -> None:
            try:
                res = generate_with_llm(prompt, self.llm_settings)
                self.after(0, lambda: self._on_nl_done(res, None))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_nl_done(None, e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_nl_done(self, result: Any, error: Exception | None, error_title: str = "LLM 규칙 생성 오류") -> None:
        self._running_cmd = False
        self.btn_nl_go.configure(state=tk.NORMAL)
        if error is not None:
            self._write_console(str(error), title=error_title)
            messagebox.showerror(error_title, str(error))
            return
        self._apply_generated_rule(result)

    def _apply_generated_rule(self, result: Any) -> None:
        self.rules.append(result.rule)
        self.selected_index = len(self.rules) - 1
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()
        self.notebook.select(0)
        lines = [result.notes]
        if result.warnings:
            lines.append("\n[하네스 자동 보정 / 경고]")
            lines.extend(f"- {w}" for w in result.warnings)
        lines.append("\n상단의 '시뮬레이션' 버튼으로 결과를 먼저 확인해 보세요.")
        self._write_console("\n".join(lines), title="자연어 규칙 생성 완료")

    def _update_llm_button_label(self) -> None:
        model = self.llm_settings.resolved_model()
        short_model = model if len(model) <= 22 else model[:19] + "..."
        self.var_llm_btn.set(f"LLM: {self.llm_settings.provider}/{short_model}")

    def _open_llm_settings_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title(tr(self.lang, "llm_title"))
        dlg.geometry("540x330")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)
        frm.columnconfigure(1, weight=1)

        provider_keys = list(PROVIDER_CATALOG.keys())
        provider_labels = [f"{PROVIDER_CATALOG[k]['label']} ({k})" for k in provider_keys]
        label_to_key = dict(zip(provider_labels, provider_keys))
        key_to_label = dict(zip(provider_keys, provider_labels))

        cur_prov = self.llm_settings.provider if self.llm_settings.provider in PROVIDER_CATALOG else "gemini"
        var_prov_label = tk.StringVar(value=key_to_label[cur_prov])
        var_model = tk.StringVar(value=self.llm_settings.resolved_model())
        var_key = tk.StringVar(value=self.llm_settings.api_key)
        var_base = tk.StringVar(value=self.llm_settings.resolved_base_url())
        var_show_key = tk.BooleanVar(value=False)
        var_hint = tk.StringVar()

        ttk.Label(frm, text=tr(self.lang, "llm_provider")).grid(row=0, column=0, sticky=tk.W, pady=5, padx=(0, 8))
        cb_prov = ttk.Combobox(
            frm,
            textvariable=var_prov_label,
            values=provider_labels,
            state="readonly",
        )
        cb_prov.grid(row=0, column=1, sticky=tk.EW, pady=5)

        ttk.Label(frm, text=tr(self.lang, "llm_model")).grid(row=1, column=0, sticky=tk.W, pady=5, padx=(0, 8))
        cb_model = ttk.Combobox(
            frm,
            textvariable=var_model,
            values=PROVIDER_CATALOG[cur_prov]["models"],
            state="normal",
        )
        cb_model.grid(row=1, column=1, sticky=tk.EW, pady=5)

        ttk.Label(frm, text=tr(self.lang, "llm_endpoint")).grid(row=2, column=0, sticky=tk.W, pady=5, padx=(0, 8))
        ttk.Entry(frm, textvariable=var_base).grid(row=2, column=1, sticky=tk.EW, pady=5)

        ttk.Label(frm, text=tr(self.lang, "llm_api_key")).grid(row=3, column=0, sticky=tk.W, pady=5, padx=(0, 8))
        key_row = ttk.Frame(frm)
        key_row.grid(row=3, column=1, sticky=tk.EW, pady=5)
        ent_key = ttk.Entry(key_row, textvariable=var_key, show="*")
        ent_key.pack(side=tk.LEFT, fill=tk.X, expand=True)

        def toggle_key_visibility() -> None:
            ent_key.configure(show="" if var_show_key.get() else "*")

        ttk.Checkbutton(key_row, text=tr(self.lang, "llm_show"), variable=var_show_key, command=toggle_key_visibility).pack(
            side=tk.LEFT, padx=(6, 0)
        )

        def refresh_hint(prov_key: str) -> None:
            meta = PROVIDER_CATALOG[prov_key]
            env_name = meta["env_var"]
            if not meta["requires_key"]:
                key_note = "No API key required for local/custom servers." if self.lang == "en" else ("ローカル/カスタムサーバーは API キー不要です。" if self.lang == "ja" else "로컬/커스텀 서버는 API 키 없이도 동작합니다.")
            else:
                key_note = f"Falls back to {env_name}." if self.lang == "en" else (f"空欄時は環境変数 {env_name} を使用します。" if self.lang == "ja" else f"키를 비워 두면 환경변수 {env_name}를 자동으로 사용합니다.")
            var_hint.set(
                f"~/.config/organize-gui/settings.json (chmod 600)\n"
                f"{key_note}\n"
                f"Default: {meta['default_base_url']}"
            )

        def on_prov_change(_e: Any = None) -> None:
            prov_key = label_to_key[var_prov_label.get()]
            meta = PROVIDER_CATALOG[prov_key]
            cb_model.configure(values=meta["models"])
            var_model.set(meta["models"][0])
            var_base.set(meta["default_base_url"])
            refresh_hint(prov_key)

        cb_prov.bind("<<ComboboxSelected>>", on_prov_change)
        refresh_hint(cur_prov)

        ttk.Label(
            frm,
            textvariable=var_hint,
            foreground="#666666",
            font=("SF Pro Text", 10),
        ).grid(row=4, column=0, columnspan=2, sticky=tk.W, pady=(8, 12))

        btns = ttk.Frame(frm)
        btns.grid(row=5, column=0, columnspan=2, sticky=tk.E)

        def on_reset_url() -> None:
            prov_key = label_to_key[var_prov_label.get()]
            var_base.set(PROVIDER_CATALOG[prov_key]["default_base_url"])

        def on_save() -> None:
            prov_key = label_to_key[var_prov_label.get()]
            default_url = PROVIDER_CATALOG[prov_key]["default_base_url"].rstrip("/")
            entered_url = var_base.get().strip().rstrip("/")
            self.llm_settings = LLMSettings(
                provider=prov_key,
                api_key=var_key.get().strip(),
                model=var_model.get().strip() or DEFAULT_MODELS.get(prov_key, ""),
                base_url="" if entered_url == default_url else entered_url,
            )
            save_llm_settings(self.llm_settings)
            self._update_llm_button_label()
            self.var_nl_mode.set(tr(self.lang, "nl_mode_llm"))
            self._write_console(
                f"{self.llm_settings.provider} / {self.llm_settings.resolved_model()}\n"
                f"{self.llm_settings.resolved_base_url()}",
                title=tr(self.lang, "llm_title"),
            )
            dlg.destroy()

        ttk.Button(btns, text=tr(self.lang, "llm_reset_url"), command=on_reset_url).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text=tr(self.lang, "btn_cancel"), command=dlg.destroy).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text=tr(self.lang, "btn_save_plain"), command=on_save).pack(side=tk.LEFT)

    def _refresh_schedule_button(self) -> None:
        active = is_launchd_loaded()
        self.var_sched_btn.set(tr(self.lang, "sched_on" if active else "sched_off"))

    def _apply_language(self, new_lang: str) -> None:
        was_llm = self.var_nl_mode.get().startswith("LLM")
        self.lang = new_lang
        save_language(new_lang)

        self.lbl_config_file.configure(text=tr(self.lang, "config_file"))
        self.btn_open.configure(text=tr(self.lang, "btn_open"))
        self.btn_save_as.configure(text=tr(self.lang, "btn_save_as"))
        self.btn_save.configure(text=tr(self.lang, "btn_save"))
        self.btn_check.configure(text=tr(self.lang, "btn_check"))
        self.btn_sim.configure(text=tr(self.lang, "btn_sim"))
        self.btn_run.configure(text=tr(self.lang, "btn_run"))
        self.btn_app_settings.configure(text=tr(self.lang, "btn_app_settings"))
        self._refresh_schedule_button()

        self.lbl_nl.configure(text=tr(self.lang, "nl_label"))
        self.cb_nl_mode.configure(
            values=(tr(self.lang, "nl_mode_local"), tr(self.lang, "nl_mode_llm"))
        )
        self.var_nl_mode.set(tr(self.lang, "nl_mode_llm" if was_llm else "nl_mode_local"))
        self.btn_nl_go.configure(text=tr(self.lang, "btn_nl_go"))
        if self._nl_placeholder_active:
            self.ent_nl.delete(0, tk.END)
            self.ent_nl.insert(0, tr(self.lang, "nl_placeholder"))

        self.btn_new_rule.configure(text=tr(self.lang, "btn_new_rule"))
        self.btn_on_off.configure(text=tr(self.lang, "btn_on_off"))
        self.btn_duplicate.configure(text=tr(self.lang, "btn_duplicate"))
        self.btn_delete.configure(text=tr(self.lang, "btn_delete"))
        self.btn_clear_console.configure(text=tr(self.lang, "btn_clear_console"))
        self.chk_enabled_btn.configure(text=tr(self.lang, "chk_enabled"))
        self.chk_subfolders_btn.configure(text=tr(self.lang, "chk_subfolders"))
        self.lbl_rule_name.configure(text=tr(self.lang, "lbl_rule_name"))
        self.lbl_tags.configure(text=tr(self.lang, "lbl_tags"))
        self.lbl_targets.configure(text=tr(self.lang, "lbl_targets"))
        self.lbl_filter_mode.configure(text=tr(self.lang, "lbl_filter_mode"))
        self.lbl_locations.configure(text=tr(self.lang, "lbl_locations"))
        self.btn_add_folder.configure(text=tr(self.lang, "btn_add_folder"))
        self.lbl_filters.configure(text=tr(self.lang, "lbl_filters"))
        self.lbl_actions.configure(text=tr(self.lang, "lbl_actions"))
        self.lbl_raw_yaml.configure(text=tr(self.lang, "lbl_raw_yaml"))
        self.btn_apply_raw.configure(text=tr(self.lang, "btn_apply_raw"))
        self.notebook.tab(0, text=tr(self.lang, "tab_form"))
        self.notebook.tab(1, text=tr(self.lang, "tab_raw"))
        self.notebook.tab(2, text=tr(self.lang, "tab_manual"))
        self.lbl_recipes.configure(text=tr(self.lang, "lbl_recipes"))
        self.rule_count_var.set(tr(self.lang, "rules_count", n=len(self.rules)))

        self.manual_box.configure(state=tk.NORMAL)
        self.manual_box.delete("1.0", tk.END)
        self.manual_box.insert("1.0", get_manual(self.lang))
        self.manual_box.configure(state=tk.DISABLED)
        self._write_console(tr(self.lang, "lang_applied"), title=tr(self.lang, "settings_title"))

    def _open_app_settings_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title(tr(self.lang, "settings_title"))
        dlg.geometry("560x370")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        frm = ttk.Frame(dlg, padding=16)
        frm.pack(fill=tk.BOTH, expand=True)
        frm.columnconfigure(1, weight=1)

        lang_labels = [label for _, label in SUPPORTED_LANGUAGES]
        label_to_code = {label: code for code, label in SUPPORTED_LANGUAGES}
        code_to_label = {code: label for code, label in SUPPORTED_LANGUAGES}
        var_lang_label = tk.StringVar(value=code_to_label.get(self.lang, lang_labels[0]))

        ttk.Label(frm, text=tr(self.lang, "settings_lang"), style="Section.TLabel").grid(
            row=0, column=0, sticky=tk.W, pady=5, padx=(0, 10)
        )
        ttk.Combobox(frm, textvariable=var_lang_label, values=lang_labels, state="readonly").grid(
            row=0, column=1, sticky=tk.EW, pady=5
        )
        ttk.Label(
            frm, text=tr(self.lang, "settings_lang_note"), foreground="#666666", font=("SF Pro Text", 10)
        ).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=(0, 10))

        ttk.Label(frm, text=tr(self.lang, "settings_version"), style="Section.TLabel").grid(
            row=2, column=0, sticky=tk.W, pady=4, padx=(0, 10)
        )
        ttk.Label(frm, text=f"Organize GUI v{__version__}", style="Path.TLabel").grid(
            row=2, column=1, sticky=tk.W, pady=4
        )

        ttk.Label(frm, text=tr(self.lang, "settings_repo"), style="Section.TLabel").grid(
            row=3, column=0, sticky=tk.W, pady=4, padx=(0, 10)
        )
        repo_row = ttk.Frame(frm)
        repo_row.grid(row=3, column=1, sticky=tk.EW, pady=4)
        ttk.Label(repo_row, text=REPO_URL, style="Path.TLabel").pack(side=tk.LEFT)
        ttk.Button(
            repo_row, text=tr(self.lang, "btn_open_repo"), command=lambda: webbrowser.open(REPO_URL)
        ).pack(side=tk.RIGHT)

        ttk.Label(frm, text=tr(self.lang, "settings_upstream"), style="Section.TLabel").grid(
            row=4, column=0, sticky=tk.W, pady=4, padx=(0, 10)
        )
        up_row = ttk.Frame(frm)
        up_row.grid(row=4, column=1, sticky=tk.EW, pady=4)
        ttk.Label(up_row, text=UPSTREAM_URL, style="Path.TLabel").pack(side=tk.LEFT)
        ttk.Button(
            up_row, text=tr(self.lang, "btn_open_upstream"), command=lambda: webbrowser.open(UPSTREAM_URL)
        ).pack(side=tk.RIGHT)

        ttk.Label(frm, text=tr(self.lang, "settings_donate"), style="Section.TLabel").grid(
            row=5, column=0, sticky=tk.W, pady=4, padx=(0, 10)
        )
        donate_row = ttk.Frame(frm)
        donate_row.grid(row=5, column=1, sticky=tk.EW, pady=4)
        ttk.Label(donate_row, text=DONATE_URL, style="Path.TLabel").pack(side=tk.LEFT)
        ttk.Button(
            donate_row, text=tr(self.lang, "btn_open_donate"), command=lambda: webbrowser.open(DONATE_URL)
        ).pack(side=tk.RIGHT)

        ttk.Separator(frm, orient=tk.HORIZONTAL).grid(
            row=6, column=0, columnspan=2, sticky=tk.EW, pady=10
        )
        ttk.Label(
            frm, text=tr(self.lang, "settings_privacy"), foreground="#666666", font=("SF Pro Text", 10)
        ).grid(row=7, column=0, columnspan=2, sticky=tk.W, pady=(0, 12))

        btns = ttk.Frame(frm)
        btns.grid(row=8, column=0, columnspan=2, sticky=tk.E)

        def on_apply() -> None:
            chosen_code = label_to_code.get(var_lang_label.get(), "ko")
            self._apply_language(chosen_code)
            dlg.destroy()

        ttk.Button(btns, text=tr(self.lang, "btn_close"), command=dlg.destroy).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text=tr(self.lang, "btn_apply"), command=on_apply).pack(side=tk.LEFT)

    def _open_schedule_dialog(self) -> None:
        current = load_launchd_schedule()
        loaded = is_launchd_loaded()

        dlg = tk.Toplevel(self)
        dlg.title(tr(self.lang, "sched_title"))
        dlg.geometry("540x430")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)
        frm.columnconfigure(1, weight=1)

        status_text = tr(self.lang, "sched_status_on" if loaded else "sched_status_off")
        ttk.Label(frm, text=status_text, style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 10)
        )

        var_mode = tk.StringVar(value=current.mode)
        var_interval = tk.StringVar(value=str(current.interval_minutes))
        var_hour = tk.StringVar(value=f"{current.hour:02d}")
        var_min = tk.StringVar(value=f"{current.minute:02d}")
        weekday_names = [label for _, label in WEEKDAY_LABELS]
        cur_wd_label = dict(WEEKDAY_LABELS).get(current.weekday, "월요일")
        var_weekday = tk.StringVar(value=cur_wd_label)
        var_run_at_load = tk.BooleanVar(value=current.run_at_load)

        mode_frame = ttk.LabelFrame(frm, text=tr(self.lang, "sched_mode_frame"), padding=8)
        mode_frame.grid(row=1, column=0, columnspan=2, sticky=tk.EW, pady=(0, 10))
        for val, key in (
            ("interval", "sched_mode_interval"),
            ("daily", "sched_mode_daily"),
            ("weekly", "sched_mode_weekly"),
            ("watch", "sched_mode_watch"),
        ):
            ttk.Radiobutton(mode_frame, text=tr(self.lang, key), value=val, variable=var_mode).pack(anchor=tk.W, pady=2)

        opt_frame = ttk.Frame(frm)
        opt_frame.grid(row=2, column=0, columnspan=2, sticky=tk.EW, pady=(0, 8))

        ttk.Label(opt_frame, text=tr(self.lang, "sched_interval")).grid(row=0, column=0, sticky=tk.W, padx=(0, 4), pady=3)
        ttk.Entry(opt_frame, textvariable=var_interval, width=6).grid(row=0, column=1, sticky=tk.W, padx=(0, 12))

        ttk.Label(opt_frame, text=tr(self.lang, "sched_time")).grid(row=0, column=2, sticky=tk.W, padx=(0, 4))
        time_box = ttk.Frame(opt_frame)
        time_box.grid(row=0, column=3, sticky=tk.W, padx=(0, 12))
        ttk.Entry(time_box, textvariable=var_hour, width=4).pack(side=tk.LEFT)
        ttk.Label(time_box, text=":").pack(side=tk.LEFT, padx=2)
        ttk.Entry(time_box, textvariable=var_min, width=4).pack(side=tk.LEFT)

        ttk.Label(opt_frame, text=tr(self.lang, "sched_weekday")).grid(row=0, column=4, sticky=tk.W, padx=(0, 4))
        ttk.Combobox(opt_frame, textvariable=var_weekday, values=weekday_names, state="readonly", width=8).grid(
            row=0, column=5, sticky=tk.W
        )

        watch_hdr = ttk.Frame(frm)
        watch_hdr.grid(row=3, column=0, columnspan=2, sticky=tk.EW, pady=(4, 2))
        ttk.Label(watch_hdr, text=tr(self.lang, "sched_watch_lbl")).pack(side=tk.LEFT)

        txt_watch = scrolledtext.ScrolledText(frm, height=4, font=("Menlo", 11))
        txt_watch.grid(row=4, column=0, columnspan=2, sticky=tk.EW, pady=(0, 6))
        txt_watch.insert("1.0", "\n".join(current.watch_paths))

        def fill_from_rules() -> None:
            locs = extract_rule_locations(self.data)
            txt_watch.delete("1.0", tk.END)
            txt_watch.insert("1.0", "\n".join(locs))

        ttk.Button(watch_hdr, text=tr(self.lang, "sched_fill_rules"), command=fill_from_rules).pack(side=tk.RIGHT)

        ttk.Checkbutton(frm, text=tr(self.lang, "sched_run_at_load"), variable=var_run_at_load).grid(
            row=5, column=0, columnspan=2, sticky=tk.W, pady=(0, 10)
        )

        btns = ttk.Frame(frm)
        btns.grid(row=6, column=0, columnspan=2, sticky=tk.EW)

        def on_logs() -> None:
            self._write_console(read_schedule_logs(), title=tr(self.lang, "sched_view_logs"))

        def on_disable() -> None:
            res = uninstall_launchd_schedule()
            self._refresh_schedule_button()
            self._write_console(res.message, title=tr(self.lang, "sched_disable"))
            dlg.destroy()

        def on_apply() -> None:
            if self.dirty and not self._save():
                return
            try:
                interval_min = max(1, int(var_interval.get().strip()))
                hour = max(0, min(23, int(var_hour.get().strip())))
                minute = max(0, min(59, int(var_min.get().strip())))
            except ValueError:
                messagebox.showerror("Error", "Interval, hour, and minute must be numbers.")
                return

            wd_map = {label: num for num, label in WEEKDAY_LABELS}
            watch_lines = [ln.strip() for ln in txt_watch.get("1.0", tk.END).splitlines() if ln.strip()]
            sched = LaunchdSchedule(
                enabled=True,
                mode=var_mode.get(),
                interval_minutes=interval_min,
                hour=hour,
                minute=minute,
                weekday=wd_map.get(var_weekday.get(), 1),
                watch_paths=watch_lines or extract_rule_locations(self.data),
                run_at_load=bool(var_run_at_load.get()),
            )
            res = install_launchd_schedule(sched, self.config_path)
            self._refresh_schedule_button()
            self._write_console(res.message, title=tr(self.lang, "sched_title"))
            if res.ok:
                dlg.destroy()
            else:
                messagebox.showerror("Error", res.message)

        ttk.Button(btns, text=tr(self.lang, "sched_view_logs"), command=on_logs).pack(side=tk.LEFT)
        ttk.Button(btns, text=tr(self.lang, "btn_close"), command=dlg.destroy).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btns, text=tr(self.lang, "sched_enable"), command=on_apply).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btns, text=tr(self.lang, "sched_disable"), command=on_disable).pack(side=tk.RIGHT)

    def _on_close(self) -> None:
        if self.dirty:
            ans = messagebox.askyesnocancel(
                "저장 확인", "저장하지 않은 변경사항이 있습니다. 저장하고 종료할까요?"
            )
            if ans is None:
                return
            if ans and not self._save():
                return
        self.destroy()


def run_gui(config_path: Path) -> int:
    app = OrganizeGUI(config_path=config_path)
    app.mainloop()
    return 0
