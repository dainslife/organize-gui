"""Native macOS Tkinter/ttk GUI editor for tfeldmann/organize."""

from __future__ import annotations

import copy
import queue
import threading
import tkinter as tk
import webbrowser
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Callable

import yaml

from organize_gui import __version__

from organize_gui.config import (
    COMMON_ACTIONS,
    CommandResult,
    COMMON_FILTERS,
    dump_yaml,
    load_config,
    load_config_safely,
    normalize_rule,
    run_organize_command,
    save_config,
)
from organize_gui.fsutil import contract_home
from organize_gui.engine import (
    EngineInfo,
    EngineSource,
    inspect_engine,
    load_custom_engine_path,
    resolve_engine,
    save_custom_engine_path,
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
    weekday_names,
)
from organize_gui.scheduler_launchd import (
    LaunchdSchedule,
    extract_rule_locations,
    install_launchd_schedule,
    is_launchd_loaded,
    load_launchd_schedule,
    read_schedule_logs,
    uninstall_launchd_schedule,
)

#: How often the Tk thread checks for a finished background job.
BACKGROUND_POLL_MS = 50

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
        # Resolve once at startup so every code path (GUI runs and launchd)
        # shares the same binary. Invalid custom paths fall back gracefully.
        self.engine_resolution = resolve_engine()
        self.engine = self.engine_resolution.engine

        self._setup_style()
        self._build_ui()
        self._bind_shortcuts()
        self._refresh_rule_list()
        self._load_selected_rule_to_form()
        self._update_header()
        self._refresh_footer()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if self.load_error:
            messagebox.showerror(
                tr(self.lang, "err_config_title"),
                tr(self.lang, "err_config_body", path=self.config_path, err=self.load_error),
            )
        # Let the main window paint before showing a modal engine warning.
        self.after(150, self._report_engine_startup_status)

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

        # Persistent attribution footer. The upstream engine is MIT licensed;
        # the link is clickable and both versions are always visible.
        footer = ttk.Frame(self, padding=(12, 2, 12, 6))
        footer.pack(side=tk.BOTTOM, fill=tk.X)
        self.footer_versions_var = tk.StringVar()
        ttk.Label(
            footer,
            textvariable=self.footer_versions_var,
            foreground="#666666",
            font=("SF Pro Text", 10),
        ).pack(side=tk.LEFT)
        self.footer_link = ttk.Label(
            footer,
            text=tr(self.lang, "settings_attribution"),
            foreground="#0b5cff",
            cursor="hand2",
            font=("SF Pro Text", 10, "underline"),
        )
        self.footer_link.pack(side=tk.RIGHT)
        self.footer_link.bind("<Button-1>", lambda _e: webbrowser.open(UPSTREAM_URL))

        # Vertical paned window: main editor (top) + console output (bottom)
        v_pane = ttk.PanedWindow(self, orient=tk.VERTICAL)
        v_pane.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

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
        self.btn_up = ttk.Button(list_btns, text="▲", width=2, command=lambda: self._move_rule(-1))
        self.btn_up.pack(side=tk.LEFT, padx=2)
        self.btn_down = ttk.Button(list_btns, text="▼", width=2, command=lambda: self._move_rule(1))
        self.btn_down.pack(side=tk.LEFT, padx=2)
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
            bg="#1e1e1e",
            fg="#e8e8e8",
            insertbackground="#e8e8e8",
            selectbackground="#39517a",
            relief=tk.FLAT,
            borderwidth=0,
            highlightthickness=0,
        )
        self.console_text.pack(fill=tk.BOTH, expand=True)
        self._write_console(tr(self.lang, "console_ready"))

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

        if not self.rules:
            self.rule_listbox.insert(tk.END, tr(self.lang, "list_empty_hint"))
            self.rule_listbox.itemconfig(0, foreground="#999999")

        self.rule_count_var.set(tr(self.lang, "rules_count", n=len(self.rules)))
        if self.selected_index is not None and 0 <= self.selected_index < len(self.rules):
            self.rule_listbox.selection_clear(0, tk.END)
            self.rule_listbox.selection_set(self.selected_index)
            self.rule_listbox.see(self.selected_index)

        # No rules → list mutations are no-ops; show that instead of silent clicks.
        state = tk.NORMAL if self.rules else tk.DISABLED
        for btn in (self.btn_on_off, self.btn_up, self.btn_down, self.btn_duplicate, self.btn_delete):
            btn.configure(state=state)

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
        before = copy.deepcopy(rule)
        # Defaults the form always writes back; filling them is not an edit.
        before.setdefault("subfolders", False)
        before.setdefault("targets", "files")
        before.setdefault("filter_mode", "all")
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
                raise ValueError(tr(self.lang, "err_filters_list"))

            actions_raw = self.txt_actions.get("1.0", tk.END).strip()
            actions_val = yaml.safe_load(actions_raw) if actions_raw else []
            if actions_val is None:
                actions_val = []
            if not isinstance(actions_val, list):
                raise ValueError(tr(self.lang, "err_actions_list"))
        except Exception as exc:
            self._write_console(tr(self.lang, "err_yaml_form", err=exc), title=tr(self.lang, "err_yaml_title"))
            return False

        rule["filters"] = filters_val
        rule["actions"] = actions_val
        # Switching tabs or rules syncs the form too; only a real edit should
        # mark the file unsaved (and trigger the quit/auto-save prompts).
        if rule != before:
            self._set_dirty(True)
            self._refresh_rule_list()
        return True

    def _on_rule_select(self, _event: Any = None) -> None:
        sel = self.rule_listbox.curselection()
        if not sel or not self.rules:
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
                raise ValueError(tr(self.lang, "err_rules_list"))
            parsed["rules"] = [normalize_rule(r) for r in parsed["rules"]]
            self.data = parsed
            if self.rules:
                self.selected_index = min(self.selected_index or 0, len(self.rules) - 1)
            else:
                self.selected_index = None
            self._set_dirty(True)
            self._refresh_rule_list()
            self._load_selected_rule_to_form()
            self._write_console(tr(self.lang, "raw_applied"), title=tr(self.lang, "raw_applied_title"))
            return True
        except Exception as exc:
            messagebox.showerror(tr(self.lang, "err_raw_title"), str(exc))
            return False

    def _browse_add_folder(self) -> None:
        folder = filedialog.askdirectory(title=tr(self.lang, "dlg_pick_folder"))
        if not folder:
            return
        folder = contract_home(folder)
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
            tr(self.lang, "recipe_added", name=template["name"]),
            title=tr(self.lang, "recipe_added_title"),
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
        if not messagebox.askyesno(tr(self.lang, "confirm_del_title"), tr(self.lang, "confirm_del_body", name=name)):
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
            tr(self.lang, "confirm_discard_title"), tr(self.lang, "confirm_discard_body")
        ):
            return
        chosen = filedialog.askopenfilename(
            title=tr(self.lang, "dlg_open_config"),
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
            self._write_console(tr(self.lang, "loaded", path=new_path), title=tr(self.lang, "loaded_title"))
        except Exception as exc:
            messagebox.showerror(tr(self.lang, "err_open_title"), str(exc))

    def _save_as_dialog(self) -> None:
        chosen = filedialog.asksaveasfilename(
            title=tr(self.lang, "dlg_save_as"),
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
            msg = tr(self.lang, "saved", path=self.config_path)
            if backup:
                msg += "\n" + tr(self.lang, "saved_backup", path=backup)
            self._write_console(msg, title=tr(self.lang, "saved_title"))
            return True
        except Exception as exc:
            messagebox.showerror(tr(self.lang, "err_save_title"), str(exc))
            return False

    def _run_organize(self, action: str) -> None:
        if self._running_cmd:
            return
        if self.dirty:
            if not self._save():
                return
        if action == "run" and not messagebox.askyesno(
            tr(self.lang, "confirm_run_title"), tr(self.lang, "confirm_run_body")
        ):
            return

        self._running_cmd = True
        self._set_cmd_buttons_state(tk.DISABLED)
        self._write_console(tr(self.lang, "cmd_running"), title=tr(self.lang, "cmd_running_title", action=action))

        def on_done(result: CommandResult | None, error: BaseException | None) -> None:
            if error is not None or result is None:
                result = CommandResult(
                    ok=False, returncode=1, stdout="", stderr=str(error), command=["organize", action]
                )
            self._on_organize_done(action, result)

        self._run_in_background(partial(run_organize_command, action, self.config_path), on_done)

    def _run_in_background(
        self,
        job: Callable[[], Any],
        on_done: Callable[[Any, BaseException | None], None],
    ) -> None:
        """Run ``job`` in a worker thread and call ``on_done`` on the Tk thread.

        Tk is only safe to touch from the main thread (calling ``after()`` from a
        worker is silently dropped by non-threaded Tcl builds, which left the
        buttons disabled forever). The worker only puts its outcome on a queue;
        the main thread polls it. Any exception from ``job`` reaches ``on_done``
        so the UI is always re-enabled.
        """
        outcome: queue.Queue[tuple[Any, BaseException | None]] = queue.Queue(maxsize=1)

        def worker() -> None:
            try:
                outcome.put((job(), None))
            except BaseException as exc:  # noqa: BLE001 — must always report back
                outcome.put((None, exc))

        def poll() -> None:
            try:
                value, error = outcome.get_nowait()
            except queue.Empty:
                self.after(BACKGROUND_POLL_MS, poll)
                return
            on_done(value, error)

        threading.Thread(target=worker, daemon=True).start()
        self.after(BACKGROUND_POLL_MS, poll)

    def _on_organize_done(self, action: str, result: Any) -> None:
        self._running_cmd = False
        self._set_cmd_buttons_state(tk.NORMAL)
        status = tr(self.lang, "status_ok") if result.ok else tr(self.lang, "status_err", code=result.returncode)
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
        self._write_console("", title=tr(self.lang, "console_title"))

    def _on_nl_focus_in(self, _event: Any = None) -> None:
        if self._nl_placeholder_active:
            self.ent_nl.delete(0, tk.END)
            self._nl_placeholder_active = False

    def _generate_rule_from_nl(self) -> None:
        if self._running_cmd:
            return
        prompt = "" if self._nl_placeholder_active else self.var_nl_prompt.get().strip()
        if not prompt:
            messagebox.showinfo(tr(self.lang, "nl_need_title"), tr(self.lang, "nl_need_body"))
            return

        use_llm = self.var_nl_mode.get().startswith("LLM")
        self._running_cmd = True
        self.btn_nl_go.configure(state=tk.DISABLED)
        # Both paths run off the UI thread: the local parser cross-checks with
        # an `organize check` subprocess and the LLM path does network I/O.
        if use_llm:
            settings = self.llm_settings
            self._write_console(
                tr(self.lang, "nl_llm_running", provider=settings.provider, model=settings.model),
                title=tr(self.lang, "nl_running_title"),
            )
            job: Callable[[], Any] = partial(generate_with_llm, prompt, settings)
            error_title = None
        else:
            self._write_console(tr(self.lang, "nl_local_running"), title=tr(self.lang, "nl_running_title"))
            job = partial(parse_local_nl, prompt)
            error_title = tr(self.lang, "err_local_title")

        self._run_in_background(job, lambda res, err: self._on_nl_done(res, err, error_title))

    def _on_nl_done(self, result: Any, error: Exception | None, error_title: str | None = None) -> None:
        self._running_cmd = False
        self.btn_nl_go.configure(state=tk.NORMAL)
        if error is not None:
            error_title = error_title or tr(self.lang, "err_llm_title")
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
            lines.append("\n" + tr(self.lang, "nl_harness_warnings"))
            lines.extend(f"- {w}" for w in result.warnings)
        lines.append("\n" + tr(self.lang, "nl_check_first"))
        self._write_console("\n".join(lines), title=tr(self.lang, "nl_done_title"))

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
                key_note = tr(self.lang, "llm_hint_nokey")
            else:
                key_note = tr(self.lang, "llm_hint_env", env=env_name)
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
        self._refresh_rule_list()

        self.manual_box.configure(state=tk.NORMAL)
        self.manual_box.delete("1.0", tk.END)
        self.manual_box.insert("1.0", get_manual(self.lang))
        self.manual_box.configure(state=tk.DISABLED)
        self._refresh_footer()
        self._write_console(tr(self.lang, "lang_applied"), title=tr(self.lang, "settings_title"))

    # --- engine resolution helpers ---------------------------------------

    def _reload_engine(self) -> None:
        """Re-resolve after the user changes/resets the custom path."""
        self.engine_resolution = resolve_engine()
        self.engine = self.engine_resolution.engine

    def _engine_error_text(self, info: EngineInfo) -> str:
        if info.error is None:
            return str(info.path)
        return tr(
            self.lang,
            f"engine_err_{info.error.value}",
            path=str(info.path),
            detail=info.detail or "",
        )

    def _engine_status_text(self) -> str:
        if self.engine is None:
            return tr(self.lang, "engine_status_missing")
        source = tr(self.lang, f"engine_source_{self.engine.source.value}")
        return tr(self.lang, "engine_status", source=source, version=self.engine.version)

    def _engine_path_text(self) -> str:
        if self.engine is None:
            return tr(self.lang, "engine_status_missing")
        return str(self.engine.path)

    def _refresh_footer(self) -> None:
        """Keep the attribution/version footer in sync with the active engine."""
        if self.engine is not None:
            text = tr(self.lang, "settings_versions", gui=__version__, engine=self.engine.version)
        else:
            text = tr(self.lang, "settings_versions_no_engine", gui=__version__)
        self.footer_versions_var.set(text)
        self.footer_link.configure(text=tr(self.lang, "settings_attribution"))

    def _report_engine_startup_status(self) -> None:
        """Show a friendly dialog for invalid/missing engines instead of crashing."""
        resolution = self.engine_resolution
        if resolution.engine is None:
            detail = ""
            if resolution.custom_error is not None:
                detail = self._engine_error_text(resolution.custom_error)
            elif resolution.bundled_errors:
                detail = self._engine_error_text(resolution.bundled_errors[-1])
            messagebox.showerror(
                tr(self.lang, "engine_validation_title"),
                tr(self.lang, "engine_startup_missing", err=detail or "-"),
            )
        elif resolution.custom_error is not None:
            messagebox.showwarning(
                tr(self.lang, "engine_validation_title"),
                tr(
                    self.lang,
                    "engine_startup_fallback",
                    err=self._engine_error_text(resolution.custom_error),
                ),
            )

    def _resync_launchd_engine(self) -> None:
        """Re-register launchd so background jobs use the new absolute path."""
        if not is_launchd_loaded():
            return
        result = install_launchd_schedule(load_launchd_schedule(), self.config_path)
        if result.ok:
            self._write_console(
                tr(self.lang, "engine_launchd_resynced"), title=tr(self.lang, "settings_title")
            )
        else:
            messagebox.showwarning(
                tr(self.lang, "settings_engine"),
                tr(self.lang, "engine_launchd_resync_failed", err=result.message),
            )

    def _open_app_settings_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title(tr(self.lang, "settings_title"))
        dlg.geometry("760x700")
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
        ).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=(0, 8))

        ttk.Separator(frm, orient=tk.HORIZONTAL).grid(
            row=2, column=0, columnspan=2, sticky=tk.EW, pady=8
        )

        # --- Engine / Binary Path ----------------------------------------
        ttk.Label(frm, text=tr(self.lang, "settings_engine"), style="Section.TLabel").grid(
            row=3, column=0, columnspan=2, sticky=tk.W, pady=(2, 4)
        )
        var_engine_status = tk.StringVar(value=self._engine_status_text())
        var_engine_path = tk.StringVar(value=load_custom_engine_path())
        var_versions = tk.StringVar()

        ttk.Label(frm, text=tr(self.lang, "settings_engine_status")).grid(
            row=4, column=0, sticky=tk.W, pady=3, padx=(0, 10)
        )
        ttk.Label(frm, textvariable=var_engine_status, style="Path.TLabel").grid(
            row=4, column=1, sticky=tk.W, pady=3
        )

        var_engine_active = tk.StringVar(value=self._engine_path_text())
        ttk.Label(frm, text=tr(self.lang, "settings_engine_active")).grid(
            row=5, column=0, sticky=tk.NW, pady=3, padx=(0, 10)
        )
        ttk.Label(
            frm,
            textvariable=var_engine_active,
            style="Path.TLabel",
            wraplength=560,
            justify=tk.LEFT,
        ).grid(row=5, column=1, sticky=tk.W, pady=3)

        ttk.Label(frm, text=tr(self.lang, "settings_engine_path")).grid(
            row=6, column=0, sticky=tk.W, pady=3, padx=(0, 10)
        )
        path_row = ttk.Frame(frm)
        path_row.grid(row=6, column=1, sticky=tk.EW, pady=3)
        ttk.Entry(path_row, textvariable=var_engine_path, font=("Menlo", 11)).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )

        def on_browse_engine() -> None:
            current = Path(var_engine_path.get()).expanduser() if var_engine_path.get().strip() else None
            if current is not None:
                initial_dir = str(current.parent)
            else:
                homebrew_bin = Path("/opt/homebrew/bin")
                initial_dir = str(homebrew_bin if homebrew_bin.is_dir() else Path.home())
            chosen = filedialog.askopenfilename(
                title=tr(self.lang, "settings_engine_browse"),
                initialdir=initial_dir,
            )
            if chosen:
                var_engine_path.set(chosen)

        ttk.Button(
            path_row, text=tr(self.lang, "settings_engine_browse"), command=on_browse_engine
        ).pack(side=tk.RIGHT, padx=(6, 0))

        ttk.Label(
            frm,
            text=tr(self.lang, "settings_engine_note"),
            foreground="#666666",
            font=("SF Pro Text", 10),
            wraplength=610,
            justify=tk.LEFT,
        ).grid(row=7, column=0, columnspan=2, sticky=tk.W, pady=(2, 6))

        engine_btns = ttk.Frame(frm)
        engine_btns.grid(row=8, column=0, columnspan=2, sticky=tk.E, pady=(0, 6))

        def refresh_engine_ui() -> None:
            self._reload_engine()
            var_engine_status.set(self._engine_status_text())
            var_engine_active.set(self._engine_path_text())
            self._refresh_footer()
            var_versions.set(self.footer_versions_var.get())

        def save_engine(show_success: bool = True) -> bool:
            raw = var_engine_path.get().strip()
            if not raw:
                save_custom_engine_path(None)
                refresh_engine_ui()
                self._resync_launchd_engine()
                if show_success:
                    messagebox.showinfo(
                        tr(self.lang, "engine_reset_title"),
                        tr(self.lang, "engine_reset_body"),
                    )
                return True

            inspected = inspect_engine(raw, source=EngineSource.CUSTOM)
            if not inspected.ok:
                messagebox.showerror(
                    tr(self.lang, "engine_validation_title"), self._engine_error_text(inspected)
                )
                return False

            save_custom_engine_path(str(inspected.path))
            var_engine_path.set(str(inspected.path))
            refresh_engine_ui()
            if self.engine is None:
                messagebox.showerror(
                    tr(self.lang, "engine_validation_title"),
                    tr(self.lang, "engine_status_missing"),
                )
                return False
            self._resync_launchd_engine()
            if show_success:
                messagebox.showinfo(
                    tr(self.lang, "engine_saved_title"),
                    tr(
                        self.lang,
                        "engine_saved_body",
                        path=str(inspected.path),
                        version=inspected.version,
                    ),
                )
            return True

        def on_engine_reset() -> None:
            var_engine_path.set("")
            save_engine(show_success=True)

        ttk.Button(
            engine_btns, text=tr(self.lang, "settings_engine_reset"), command=on_engine_reset
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            engine_btns, text=tr(self.lang, "settings_engine_save"), command=save_engine
        ).pack(side=tk.LEFT)

        ttk.Separator(frm, orient=tk.HORIZONTAL).grid(
            row=9, column=0, columnspan=2, sticky=tk.EW, pady=8
        )

        # --- About / versions / attribution ------------------------------
        ttk.Label(frm, text=tr(self.lang, "settings_version"), style="Section.TLabel").grid(
            row=10, column=0, sticky=tk.W, pady=4, padx=(0, 10)
        )
        ttk.Label(frm, text=f"Organize GUI v{__version__}", style="Path.TLabel").grid(
            row=10, column=1, sticky=tk.W, pady=4
        )

        ttk.Label(frm, text=tr(self.lang, "settings_repo"), style="Section.TLabel").grid(
            row=11, column=0, sticky=tk.W, pady=4, padx=(0, 10)
        )
        repo_row = ttk.Frame(frm)
        repo_row.grid(row=11, column=1, sticky=tk.EW, pady=4)
        ttk.Label(repo_row, text=REPO_URL, style="Path.TLabel").pack(side=tk.LEFT)
        ttk.Button(
            repo_row, text=tr(self.lang, "btn_open_repo"), command=lambda: webbrowser.open(REPO_URL)
        ).pack(side=tk.RIGHT)

        ttk.Label(frm, text=tr(self.lang, "settings_upstream"), style="Section.TLabel").grid(
            row=12, column=0, sticky=tk.W, pady=4, padx=(0, 10)
        )
        up_row = ttk.Frame(frm)
        up_row.grid(row=12, column=1, sticky=tk.EW, pady=4)
        ttk.Label(up_row, text=UPSTREAM_URL, style="Path.TLabel").pack(side=tk.LEFT)
        ttk.Button(
            up_row, text=tr(self.lang, "btn_open_upstream"), command=lambda: webbrowser.open(UPSTREAM_URL)
        ).pack(side=tk.RIGHT)

        ttk.Label(frm, text=tr(self.lang, "settings_donate"), style="Section.TLabel").grid(
            row=13, column=0, sticky=tk.W, pady=4, padx=(0, 10)
        )
        donate_row = ttk.Frame(frm)
        donate_row.grid(row=13, column=1, sticky=tk.EW, pady=4)
        ttk.Label(donate_row, text=DONATE_URL, style="Path.TLabel").pack(side=tk.LEFT)
        ttk.Button(
            donate_row, text=tr(self.lang, "btn_open_donate"), command=lambda: webbrowser.open(DONATE_URL)
        ).pack(side=tk.RIGHT)

        ttk.Label(
            frm, text=tr(self.lang, "settings_privacy"), foreground="#666666", font=("SF Pro Text", 10)
        ).grid(row=14, column=0, columnspan=2, sticky=tk.W, pady=(6, 6))

        attribution = ttk.Label(
            frm,
            text=tr(self.lang, "settings_attribution"),
            foreground="#0b5cff",
            cursor="hand2",
            font=("SF Pro Text", 10, "underline"),
        )
        attribution.grid(row=15, column=0, columnspan=2, sticky=tk.W, pady=(2, 2))
        attribution.bind("<Button-1>", lambda _e: webbrowser.open(UPSTREAM_URL))

        refresh_engine_ui()
        ttk.Label(
            frm, textvariable=var_versions, foreground="#666666", font=("SF Pro Text", 10)
        ).grid(row=16, column=0, columnspan=2, sticky=tk.W, pady=(0, 8))

        btns = ttk.Frame(frm)
        btns.grid(row=17, column=0, columnspan=2, sticky=tk.E)

        def on_apply() -> None:
            # Persist a changed engine path too, so "Apply" never silently
            # discards typed input.
            if var_engine_path.get().strip() != load_custom_engine_path():
                if not save_engine(show_success=False):
                    return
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
        # The schedule dialog used the Korean names in every language.
        day_names = list(weekday_names(self.lang))
        cur_wd = current.weekday if 0 <= current.weekday < len(day_names) else 1
        var_weekday = tk.StringVar(value=day_names[cur_wd])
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
        ttk.Combobox(opt_frame, textvariable=var_weekday, values=day_names, state="readonly", width=8).grid(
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
            if not messagebox.askyesno(
                tr(self.lang, "sched_disable"), tr(self.lang, "confirm_sched_off_body")
            ):
                return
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
                messagebox.showerror(tr(self.lang, "err_sched_nums_title"), tr(self.lang, "err_sched_nums"))
                return

            wd_map = {label: num for num, label in enumerate(day_names)}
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
                messagebox.showerror(tr(self.lang, "err_generic_title"), res.message)

        ttk.Button(btns, text=tr(self.lang, "sched_view_logs"), command=on_logs).pack(side=tk.LEFT)
        ttk.Button(btns, text=tr(self.lang, "sched_disable"), command=on_disable).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(btns, text=tr(self.lang, "btn_close"), command=dlg.destroy).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btns, text=tr(self.lang, "sched_enable"), command=on_apply).pack(side=tk.RIGHT)

    def _on_close(self) -> None:
        if self.dirty:
            ans = messagebox.askyesnocancel(
                tr(self.lang, "confirm_quit_title"), tr(self.lang, "confirm_quit_body")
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
