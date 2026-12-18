"""Native macOS Tkinter/ttk GUI editor for tfeldmann/organize."""

from __future__ import annotations

import copy
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk
from typing import Any, Callable

import yaml

from organize_gui import __version__

from organize_gui.config import (
    COMMON_ACTIONS,
    CommandResult,
    COMMON_FILTERS,
    build_rules_config_text,
    dump_yaml,
    load_config,
    load_config_safely,
    migrated_config_path,
    normalize_rule,
    run_organize_command,
    save_config,
)
from organize_gui.fsutil import contract_home
from organize_gui.fatfinger import (
    is_approved,
    load_approvals,
)
from organize_gui.markdown_view import render_markdown
from organize_gui.theme import palette_for
from organize_gui.harness_runtime import (
    assess_rule_risk,
    load_harness_settings,
)
from organize_gui.engine import (
    pin_active_engine,
    resolve_engine,
)
from organize_gui.rule_selection import (
    RuleSelection,
    bulk_enabled_value,
    click as selection_click,
    duplicate_plan,
    focus_index,
    move_focus,
    move_order,
    right_click as selection_right_click,
    select_all,
    selection_after_delete,
    selection_after_duplicate,
)
from organize_gui.nl_parser import (
    generate_with_llm,
    load_llm_settings,
    parse_local_nl,
)
from organize_gui.i18n import (
    UPSTREAM_URL,
    get_manual,
    load_language,
    save_language,
    tr,
)
from organize_gui.ui.guard import FatFingerGuardMixin
from organize_gui.ui.recipes import RECIPE_COUNT, recipe_label, recipe_rule
from organize_gui.ui.llm_dialog import LlmDialogMixin
from organize_gui.ui.schedule_dialog import ScheduleMixin
from organize_gui.ui.settings_dialog import AppSettingsMixin

#: How often the Tk thread checks for a finished background job.
BACKGROUND_POLL_MS = 50

class OrganizeGUI(
    FatFingerGuardMixin,
    LlmDialogMixin,
    AppSettingsMixin,
    ScheduleMixin,
    tk.Tk,
):
    """Main window: rule list, editor tabs, console and the top toolbar.

    Dialogs and the fat-finger guard live in :mod:`organize_gui.ui` mixins.
    """

    def __init__(self, config_path: Path) -> None:
        super().__init__()
        self.title("Organize GUI")
        self.geometry("1240x820")
        self.minsize(1020, 680)

        self.config_path = config_path
        self.data, self.file_existed, self.load_error = load_config_safely(config_path)
        self.data["rules"] = [normalize_rule(r) for r in self.data.get("rules", [])]
        has_rules = bool(self.data["rules"])
        # selected_indices = rows highlighted in the list (empty -> whole config).
        # selected_index  = primary rule shown in the form / shift anchor.
        self.selected_index: int | None = 0 if has_rules else None
        self.selected_indices: list[int] = [0] if has_rules else []
        self.selection_anchor: int | None = 0 if has_rules else None
        self._context_rule_index: int | None = None
        self.dirty = not self.file_existed
        self._loading_form = False
        # Fat-finger approvals are content-addressed and persisted outside
        # config.yaml. Only an actual confirmed execution marks a rule
        # "[허가 됨]"; approved rules skip later fat-finger warnings.
        self._approvals_path = migrated_config_path("approved_rules.json")
        self.approvals: dict[str, dict[str, Any]] = load_approvals(self._approvals_path)
        # Custom harness templates are generated under the app's config area
        # (~/.config/organize-gui/harnesses/).
        self._custom_harness_dir = migrated_config_path("harnesses")
        self._running_cmd = False
        self.lang = load_language()
        self.llm_settings = load_llm_settings()
        # Resolve once at startup so every code path (GUI runs and launchd)
        # shares the same binary. Invalid custom paths fall back gracefully.
        self.engine_resolution = resolve_engine()
        self.engine = self.engine_resolution.engine
        pin_active_engine(self.engine)
        #: Set by the Stop button while organize sim/run is in flight.
        self._cancel_event: threading.Event | None = None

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
        # Follow the active system appearance for the hand-colored labels,
        # links, hints and Markdown tag palette (native ttk widgets follow it
        # on their own).
        self._palette = palette_for(self)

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
        self.btn_stop = ttk.Button(
            top_actions, text=tr(self.lang, "btn_stop"), command=self._stop_organize, state=tk.DISABLED
        )
        self.btn_stop.pack(side=tk.LEFT, padx=4)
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
            foreground=self._palette.muted,
            font=("SF Pro Text", 10),
        ).pack(side=tk.LEFT)
        self.footer_link = ttk.Label(
            footer,
            text=tr(self.lang, "settings_attribution"),
            foreground=self._palette.link,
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
            selectmode=tk.EXTENDED,
            width=28,
        )
        list_scroll = ttk.Scrollbar(list_wrap, orient=tk.VERTICAL, command=self.rule_listbox.yview)
        self.rule_listbox.configure(yscrollcommand=list_scroll.set)
        self.rule_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        list_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Selection is owned by RuleSelection (not Tk's built-in bindings) so
        # clicking immediately repaints the highlight, Command/Shift work the
        # same on every Tk build, and right-click can preserve a multi-select.
        self.rule_listbox.bind("<Button-1>", self._on_rule_click)
        self.rule_listbox.bind("<Shift-Button-1>", self._on_rule_shift_click)
        self.rule_listbox.bind("<Command-Button-1>", self._on_rule_toggle_click)
        if sys.platform == "darwin":
            # macOS: Control-click is the traditional secondary click.
            self.rule_listbox.bind("<Control-Button-1>", self._on_rule_context_menu)
        else:
            self.rule_listbox.bind("<Control-Button-1>", self._on_rule_toggle_click)
        self.rule_listbox.bind("<Button-2>", self._on_rule_context_menu)
        self.rule_listbox.bind("<Button-3>", self._on_rule_context_menu)
        self.rule_listbox.bind("<Command-a>", self._select_all_rules)
        self.rule_listbox.bind("<Control-a>", self._select_all_rules)
        self.rule_listbox.bind("<Escape>", lambda _e: self._clear_rule_selection())
        self.rule_listbox.bind("<Up>", lambda _e: self._move_focus(-1, extend=False))
        self.rule_listbox.bind("<Down>", lambda _e: self._move_focus(1, extend=False))
        self.rule_listbox.bind("<Shift-Up>", lambda _e: self._move_focus(-1, extend=True))
        self.rule_listbox.bind("<Shift-Down>", lambda _e: self._move_focus(1, extend=True))
        self.rule_listbox.bind("<Home>", lambda _e: self._focus_rule(0))
        self.rule_listbox.bind("<End>", lambda _e: self._focus_rule(len(self.rules) - 1))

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

        # Legend for the ⚠ marker; empty (no height) while no rule is marked.
        self.danger_hint_var = tk.StringVar()
        ttk.Label(
            left_frame,
            textvariable=self.danger_hint_var,
            foreground=self._palette.muted,
            font=("SF Pro Text", 10),
            wraplength=220,
            justify=tk.LEFT,
        ).pack(fill=tk.X, pady=(4, 0))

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
        self.recipe_buttons: list[ttk.Button] = []
        for index in range(RECIPE_COUNT):
            button = ttk.Button(
                recipe_bar,
                text=f"+ {recipe_label(self.lang, index)}",
                command=lambda i=index: self._add_recipe_rule(recipe_rule(self.lang, i)),
            )
            button.pack(side=tk.LEFT, padx=(0, 6))
            self.recipe_buttons.append(button)

        self.manual_box = scrolledtext.ScrolledText(
            self.tab_manual,
            font=("SF Pro Text", 12),
            wrap=tk.WORD,
            padx=10,
            pady=10,
        )
        self.manual_box.pack(fill=tk.BOTH, expand=True)
        self._render_manual()

    def _render_manual(self) -> None:
        """Render the Markdown manual into the read-only Tk text widget."""
        self.manual_box.configure(state=tk.NORMAL)
        render_markdown(self.manual_box, get_manual(self.lang))
        self.manual_box.configure(state=tk.DISABLED)
        self.manual_box.yview_moveto(0.0)

    def _bind_shortcuts(self) -> None:
        self.bind("<Command-s>", lambda _e: self._save())
        self.bind("<Control-s>", lambda _e: self._save())
        # Standard macOS menu shortcuts. Control-o/n are Tk Text editing keys,
        # so the extra ones are bound to Command only.
        self.bind("<Command-o>", lambda _e: self._shortcut(self._open_config_dialog))
        self.bind("<Command-S>", lambda _e: self._shortcut(self._save_as_dialog))
        self.bind("<Command-Shift-s>", lambda _e: self._shortcut(self._save_as_dialog))
        self.bind("<Command-n>", lambda _e: self._shortcut(self._add_rule))
        self.bind("<Command-period>", lambda _e: self._shortcut(self._stop_organize))

    def _shortcut(self, action: Callable[[], Any]) -> str:
        action()
        return "break"

    def _update_header(self) -> None:
        mark = " *" if self.dirty else ""
        self.path_var.set(f"{self.config_path}{mark}")
        self.title(f"Organize GUI v{__version__} — {self.config_path.name}{mark}")

    def _set_dirty(self, dirty: bool = True) -> None:
        self.dirty = dirty
        self._update_header()

    # --- rule list selection / highlight ---------------------------------

    def _selection_state(self) -> RuleSelection:
        return RuleSelection(
            tuple(self.selected_indices),
            self.selection_anchor,
            self.selected_index,
        ).sanitized(len(self.rules))

    def _apply_selection_state(self, selection: RuleSelection) -> None:
        state = selection.sanitized(len(self.rules))
        self.selected_indices = list(state.selected)
        self.selection_anchor = state.anchor
        self.selected_index = state.primary

    def _render_rule_selection(self) -> None:
        """Make the Listbox highlight match our selection state immediately."""
        self.rule_listbox.selection_clear(0, tk.END)
        for index in self.selected_indices:
            if 0 <= index < len(self.rules):
                self.rule_listbox.selection_set(index)
        if self.selected_index is not None and 0 <= self.selected_index < len(self.rules):
            self.rule_listbox.activate(self.selected_index)
            self.rule_listbox.see(self.selected_index)

    def _refresh_list_buttons(self) -> None:
        # With no selection the list buttons are no-ops; disable them visibly.
        state = tk.NORMAL if self.selected_indices else tk.DISABLED
        for btn in (self.btn_on_off, self.btn_up, self.btn_down, self.btn_duplicate, self.btn_delete):
            btn.configure(state=state)

    def _refresh_action_labels(self) -> None:
        """Simulate/Run buttons say whether they target selected rules or all."""
        if not hasattr(self, "btn_sim"):
            return
        count = len(self.selected_indices)
        if count:
            self.btn_sim.configure(text=tr(self.lang, "btn_sim_selected", n=count))
            self.btn_run.configure(text=tr(self.lang, "btn_run_selected", n=count))
        else:
            self.btn_sim.configure(text=tr(self.lang, "btn_sim_all"))
            self.btn_run.configure(text=tr(self.lang, "btn_run_all"))

    def _refresh_rule_list(self) -> None:
        # Rules may have been replaced/removed; drop stale indices first.
        self._apply_selection_state(self._selection_state())
        self.rule_listbox.delete(0, tk.END)
        any_marked = False
        for idx, rule in enumerate(self.rules):
            enabled = rule.get("enabled", True) is not False
            prefix = "[ON]  " if enabled else "[OFF] "
            if is_approved(rule, self.approvals):
                prefix += tr(self.lang, "approved_tag") + " "
            elif assess_rule_risk(rule, home=Path.home()).catastrophic:
                # Visible before the user runs/saves: this rule will trigger
                # the 3-step fat-finger warning.
                prefix += "⚠ "
                any_marked = True
            name = str(rule.get("name") or f"Rule #{idx + 1}")
            self.rule_listbox.insert(tk.END, prefix + name)
            if not enabled:
                self.rule_listbox.itemconfig(idx, foreground=self._palette.disabled)

        if not self.rules:
            self.rule_listbox.insert(tk.END, tr(self.lang, "list_empty_hint"))
            self.rule_listbox.itemconfig(0, foreground=self._palette.disabled)

        self.rule_count_var.set(tr(self.lang, "rules_count", n=len(self.rules)))
        self.danger_hint_var.set(tr(self.lang, "danger_marker_hint") if any_marked else "")
        self._render_rule_selection()
        self._refresh_list_buttons()
        self._refresh_action_labels()

    def _rule_index_at(self, y: int) -> int | None:
        """Map a widget y coordinate to a rule row, or None for empty space."""
        if not self.rules:
            return None
        index = self.rule_listbox.nearest(y)
        if not (0 <= index < len(self.rules)):
            return None
        bbox = self.rule_listbox.bbox(index)
        if not bbox:
            return None
        _x, top, _width, height = bbox
        return index if top <= y < top + height else None

    def _apply_click_selection(self, new_selection: RuleSelection) -> bool:
        """Sync the old form, apply the new selection and repaint immediately.

        The old code let a list rebuild from ``_sync_form_to_state`` reselect
        the previous index, which is why the highlight trailed the click.
        Rebuilding here happens only after the new selection state is set.
        """
        old_primary = self.selected_index
        if not self._sync_form_to_state(refresh=False):
            self._render_rule_selection()
            return False
        self._apply_selection_state(new_selection)
        self._refresh_rule_list()
        if self.selected_index != old_primary:
            self._load_selected_rule_to_form()
        return True

    def _on_rule_click(self, event: Any) -> str:
        self.rule_listbox.focus_set()
        index = self._rule_index_at(event.y)
        if index is None:
            self._clear_rule_selection()
            return "break"
        current = self._selection_state()
        self._apply_click_selection(selection_click(current, index, len(self.rules)))
        return "break"

    def _on_rule_shift_click(self, event: Any) -> str:
        self.rule_listbox.focus_set()
        index = self._rule_index_at(event.y)
        if index is None:
            return "break"
        current = self._selection_state()
        self._apply_click_selection(
            selection_click(current, index, len(self.rules), extend=True)
        )
        return "break"

    def _on_rule_toggle_click(self, event: Any) -> str:
        self.rule_listbox.focus_set()
        index = self._rule_index_at(event.y)
        if index is None:
            return "break"
        current = self._selection_state()
        self._apply_click_selection(
            selection_click(current, index, len(self.rules), toggle=True)
        )
        return "break"

    def _select_all_rules(self, _event: Any = None) -> str:
        if self.rules:
            self._apply_click_selection(select_all(self._selection_state(), len(self.rules)))
        return "break"

    def _clear_rule_selection(self) -> str:
        # Clearing the selection is how you run the whole config from the
        # top buttons: the forms clear and the buttons switch to "전체 …".
        self._apply_click_selection(RuleSelection())
        return "break"

    def _move_focus(self, delta: int, *, extend: bool) -> str:
        if self.rules:
            state = move_focus(
                self._selection_state(), delta, len(self.rules), extend=extend
            )
            self._apply_click_selection(state)
        return "break"

    def _focus_rule(self, index: int, *, extend: bool = False) -> str:
        if self.rules:
            state = focus_index(
                self._selection_state(), index, len(self.rules), extend=extend
            )
            self._apply_click_selection(state)
        return "break"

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

    def _sync_form_to_state(self, *, refresh: bool = True) -> bool:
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
            if refresh:
                self._refresh_rule_list()
        return True

    # --- rule context menu ----------------------------------------------

    def _rule_display_name(self, index: int) -> str:
        if 0 <= index < len(self.rules):
            return str(self.rules[index].get("name") or f"Rule #{index + 1}")
        return f"Rule #{index + 1}"

    def _rule_names_summary(self, indices: list[int], limit: int = 5) -> str:
        names = [self._rule_display_name(i) for i in indices if 0 <= i < len(self.rules)]
        if len(names) > limit:
            names = names[:limit] + ["…"]
        return "\n".join(f"• {name}" for name in names)

    def _on_rule_context_menu(self, event: Any) -> str:
        self.rule_listbox.focus_set()
        index = self._rule_index_at(event.y)
        if index is None or not self.rules:
            return "break"
        current = self._selection_state()
        if index not in current.selected:
            # Right-clicking outside a multi-selection targets just that row;
            # inside it, keep the whole selection for batch menu commands.
            if not self._apply_click_selection(
                selection_right_click(current, index, len(self.rules))
            ):
                return "break"
        menu = self._build_rule_context_menu(index)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def _build_rule_context_menu(self, context_index: int) -> tk.Menu:
        menu = tk.Menu(self, tearoff=False)
        state = self._selection_state()
        batch = list(state.selected) or [context_index]
        count = len(batch)
        total = len(self.rules)

        run_state = tk.DISABLED if self._running_cmd else tk.NORMAL
        menu.add_command(
            label=tr(self.lang, "menu_check_rule"),
            state=run_state,
            command=lambda: self._run_organize_rules("check", [context_index]),
        )
        menu.add_command(
            label=tr(self.lang, "menu_sim_rule"),
            state=run_state,
            command=lambda: self._run_organize_rules("sim", [context_index]),
        )
        menu.add_command(
            label=tr(self.lang, "menu_run_rule"),
            state=run_state,
            command=lambda: self._run_organize_rules("run", [context_index]),
        )
        menu.add_separator()

        rename_state = tk.NORMAL if count == 1 else tk.DISABLED
        menu.add_command(
            label=tr(self.lang, "menu_rename"),
            state=rename_state,
            command=lambda: self._rename_rule(context_index),
        )
        menu.add_command(
            label=tr(self.lang, "menu_duplicate_many", n=count)
            if count > 1
            else tr(self.lang, "menu_duplicate"),
            command=self._duplicate_rule,
        )

        enabled_flags = [
            self.rules[i].get("enabled", True) is not False
            for i in batch
            if 0 <= i < len(self.rules)
        ]
        all_enabled = bool(enabled_flags) and all(enabled_flags)
        all_disabled = not any(enabled_flags)
        if count == 1:
            if all_enabled:
                menu.add_command(
                    label=tr(self.lang, "menu_deactivate"),
                    command=lambda: self._set_rules_enabled(batch, False),
                )
            else:
                menu.add_command(
                    label=tr(self.lang, "menu_activate"),
                    command=lambda: self._set_rules_enabled(batch, True),
                )
        else:
            if not all_disabled:
                menu.add_command(
                    label=tr(self.lang, "menu_deactivate_all"),
                    command=lambda: self._set_rules_enabled(batch, False),
                )
            if not all_enabled:
                menu.add_command(
                    label=tr(self.lang, "menu_activate_all"),
                    command=lambda: self._set_rules_enabled(batch, True),
                )
        menu.add_separator()

        identity = tuple(range(total))
        up_enabled = move_order(state, -1, total)[0] != identity
        down_enabled = move_order(state, 1, total)[0] != identity
        menu.add_command(
            label=tr(self.lang, "menu_move_up"),
            state=tk.NORMAL if up_enabled else tk.DISABLED,
            command=lambda: self._move_rule(-1),
        )
        menu.add_command(
            label=tr(self.lang, "menu_move_down"),
            state=tk.NORMAL if down_enabled else tk.DISABLED,
            command=lambda: self._move_rule(1),
        )
        menu.add_separator()

        menu.add_command(
            label=tr(self.lang, "menu_delete_many", n=count)
            if count > 1
            else tr(self.lang, "menu_delete"),
            command=self._delete_rule,
        )
        return menu

    def _set_rules_enabled(self, indices: list[int], enabled: bool) -> None:
        if not self._sync_form_to_state(refresh=False):
            return
        changed = False
        for index in indices:
            if not (0 <= index < len(self.rules)):
                continue
            rule = self.rules[index]
            if (rule.get("enabled", True) is not False) != enabled:
                rule["enabled"] = enabled
                changed = True
        if changed:
            self._set_dirty(True)
        # Always rebuild: the suppressed sync above may also have edited the
        # primary rule (name/tags) and the list labels need to follow.
        self._refresh_rule_list()
        if changed and self.selected_index is not None:
            self._load_selected_rule_to_form()

    def _rename_rule(self, index: int) -> None:
        if not (0 <= index < len(self.rules)):
            return
        if not self._sync_form_to_state(refresh=False):
            return
        old_name = self._rule_display_name(index)
        new_name = simpledialog.askstring(
            tr(self.lang, "rename_title"),
            tr(self.lang, "rename_prompt"),
            initialvalue=old_name,
            parent=self,
        )
        if new_name is None:
            self._refresh_rule_list()
            return
        new_name = new_name.strip()
        if not new_name:
            self._refresh_rule_list()
            messagebox.showwarning(tr(self.lang, "rename_title"), tr(self.lang, "rename_empty"))
            return
        if new_name == old_name:
            self._refresh_rule_list()
            return
        self.rules[index]["name"] = new_name
        if index == self.selected_index:
            self.var_name.set(new_name)
        self._set_dirty(True)
        self._refresh_rule_list()

    def _on_tab_changed(self, _event: Any = None) -> None:
        current = self.notebook.index(self.notebook.select())
        if current == 1:
            self._sync_form_to_state()
            self.txt_raw.delete("1.0", tk.END)
            self.txt_raw.insert("1.0", dump_yaml(self.data))
        elif current == 0:
            self._load_selected_rule_to_form()

    # --- fat-finger guard: 3-step warning for irreversible / ruinous rules ---

    def _apply_raw_yaml(self, *, confirm: bool = True) -> bool:
        try:
            parsed = yaml.safe_load(self.txt_raw.get("1.0", tk.END))
            if not isinstance(parsed, dict) or not isinstance(parsed.get("rules"), list):
                raise ValueError(tr(self.lang, "err_rules_list"))
            parsed["rules"] = [normalize_rule(r) for r in parsed["rules"]]
            if confirm and not self._guard_created_rules(parsed["rules"]):
                self._write_console(
                    tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
                )
                return False
            self.data = parsed
            if self.rules:
                primary = min(
                    self.selected_index if self.selected_index is not None else 0,
                    len(self.rules) - 1,
                )
                self._apply_selection_state(RuleSelection((primary,), primary, primary))
            else:
                self._apply_selection_state(RuleSelection())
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
        candidate = copy.deepcopy(rule)
        candidate.setdefault(field, []).append(copy.deepcopy(entry))
        if not self._guard_created_rules([candidate]):
            self._write_console(
                tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
            )
            return
        rule.setdefault(field, []).append(entry)
        self._set_dirty(True)
        self._load_selected_rule_to_form()

    def _add_recipe_rule(self, template: dict[str, Any]) -> None:
        candidate = copy.deepcopy(template)
        if not self._guard_created_rules([candidate]):
            self._write_console(
                tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
            )
            return
        self.rules.append(candidate)
        new_index = len(self.rules) - 1
        self._apply_selection_state(RuleSelection((new_index,), new_index, new_index))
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
        new_index = len(self.rules) - 1
        self._apply_selection_state(RuleSelection((new_index,), new_index, new_index))
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()

    def _effective_selection(self) -> list[int]:
        if self.selected_indices:
            return sorted(set(self.selected_indices))
        if self.selected_index is not None and 0 <= self.selected_index < len(self.rules):
            return [self.selected_index]
        return []

    def _toggle_enabled(self) -> None:
        if not self._sync_form_to_state(refresh=False):
            return
        indices = [i for i in self._effective_selection() if 0 <= i < len(self.rules)]
        if not indices:
            self._refresh_rule_list()
            return
        states = [self.rules[i].get("enabled", True) is not False for i in indices]
        self._set_rules_enabled(indices, bulk_enabled_value(states))

    def _duplicate_rule(self) -> None:
        if not self.rules:
            return
        if not self._sync_form_to_state(refresh=False):
            return
        indices = [i for i in self._effective_selection() if 0 <= i < len(self.rules)]
        if not indices:
            self._refresh_rule_list()
            return
        state = RuleSelection(tuple(indices), self.selection_anchor, self.selected_index)
        positions, copies = duplicate_plan(state, len(self.rules))
        clones: list[dict[str, Any]] = []
        for index in indices:
            cloned = copy.deepcopy(self.rules[index])
            cloned["name"] = f"{cloned.get('name', 'Rule')} (copy)"
            clones.append(cloned)
        if not self._guard_created_rules(clones):
            self._write_console(
                tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
            )
            return
        for position, cloned in zip(positions, clones):
            self.rules.insert(position, cloned)
        self._apply_selection_state(selection_after_duplicate(copies))
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()

    def _delete_rule(self) -> None:
        if not self.rules:
            return
        if not self._sync_form_to_state(refresh=False):
            return
        indices = [i for i in self._effective_selection() if 0 <= i < len(self.rules)]
        if not indices:
            self._refresh_rule_list()
            return
        if len(indices) == 1:
            body = tr(self.lang, "confirm_del_body", name=self._rule_display_name(indices[0]))
        else:
            body = tr(
                self.lang,
                "confirm_del_multi_body",
                n=len(indices),
                rules=self._rule_names_summary(indices),
            )
        if not messagebox.askyesno(tr(self.lang, "confirm_del_title"), body):
            # Reflect any form edits the suppressed sync may have made.
            self._refresh_rule_list()
            return
        total = len(self.rules)
        state = RuleSelection(tuple(indices), self.selection_anchor, self.selected_index)
        new_selection = selection_after_delete(state, total)
        for index in reversed(indices):
            self.rules.pop(index)
        self._apply_selection_state(new_selection)
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()

    def _move_rule(self, delta: int) -> None:
        if not self.rules:
            return
        if not self._sync_form_to_state(refresh=False):
            return
        state = self._selection_state()
        if state.empty:
            self._refresh_rule_list()
            return
        total = len(self.rules)
        order, new_selection = move_order(state, delta, total)
        if order == tuple(range(total)):
            self._refresh_rule_list()
            return
        self.data["rules"] = [self.rules[index] for index in order]
        self._apply_selection_state(new_selection)
        self._set_dirty(True)
        self._refresh_rule_list()
        self._load_selected_rule_to_form()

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
            self._apply_selection_state(
                RuleSelection((0,), 0, 0) if self.rules else RuleSelection()
            )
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
        previous = self.config_path
        self.config_path = Path(chosen)
        if not self._save():
            # Cancelled (fat-finger guard) or failed: keep working on the old
            # file so Run/Save/schedule never target a file that was not written.
            self.config_path = previous
        self._update_header()

    def _save(self) -> bool:
        current_tab = self.notebook.index(self.notebook.select())
        if current_tab == 1:
            # Creation warnings are handled below for all tabs; raw apply here
            # must not prompt a second time.
            if not self._apply_raw_yaml(confirm=False):
                return False
        elif current_tab == 0:
            if not self._sync_form_to_state():
                return False
        # Creation guard: every save that still has an unapproved dangerous
        # rule warns three times, unconditionally. Approved ("허가 됨") rules
        # are exempt; running a rule is what grants that approval.
        dangerous = self._unapproved_dangerous_rules(self.data.get("rules", []))
        if dangerous and not self._confirm_catastrophic_rules(
            dangerous, "danger_context_create", extra_note=self._schedule_note(dangerous)
        ):
            self._write_console(
                tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
            )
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

    def _raw_tab_has_edits(self) -> bool:
        """True when the Full YAML tab holds text that differs from the state."""
        if self.notebook.index(self.notebook.select()) != 1:
            return False
        try:
            parsed = yaml.safe_load(self.txt_raw.get("1.0", tk.END))
        except yaml.YAMLError:
            return True
        return parsed != self.data

    def _commit_editor(self) -> bool:
        """Push what is on screen (form or raw YAML) into ``self.data``.

        Form fields normally sync on FocusOut, but clicking a toolbar button
        or closing the window does not move focus, so every entry point that
        reads ``self.data``/``self.dirty`` must call this first.
        Creation warnings stay with save, so raw YAML is applied unconfirmed
        here exactly as ``_save`` does.
        """
        current_tab = self.notebook.index(self.notebook.select())
        if current_tab == 1:
            if not self._raw_tab_has_edits():
                return True
            return self._apply_raw_yaml(confirm=False)
        if current_tab == 0:
            return self._sync_form_to_state()
        return True

    def _run_scope_label(self, indices: list[int]) -> str:
        if len(indices) == 1:
            return tr(self.lang, "cmd_scope_rule", name=self._rule_display_name(indices[0]))
        return tr(self.lang, "cmd_scope_selected", n=len(indices))

    def _run_organize(self, action: str) -> None:
        if self._running_cmd:
            return
        # Simulate/Run target the highlighted rules when there is a selection;
        # with no selection they keep the original whole-config behavior.
        if action in ("sim", "run") and self.selected_indices:
            self._run_organize_rules(action, list(self.selected_indices))
            return
        # Unsynced form edits would otherwise be ignored and the stale file on
        # disk checked/run instead of what the user is looking at.
        if not self._commit_editor():
            return
        if self.dirty:
            if not self._save():
                return
        if action == "run":
            allowed, had_danger = self._confirm_for_run(list(self.rules))
            if not allowed:
                self._write_console(
                    tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
                )
                return
            if not had_danger and not messagebox.askyesno(
                tr(self.lang, "confirm_run_title"), tr(self.lang, "confirm_run_body")
            ):
                return
        elif action == "sim":
            hazards = self._simulation_hazard_rules(list(self.rules))
            if hazards and not self._confirm_catastrophic_rules(
                hazards, "danger_context_run"
            ):
                self._write_console(
                    tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
                )
                return

        self._begin_organize_job()
        self._write_console(tr(self.lang, "cmd_running"), title=tr(self.lang, "cmd_running_title", action=action))

        def on_done(result: CommandResult | None, error: BaseException | None) -> None:
            if error is not None or result is None:
                result = CommandResult(
                    ok=False, returncode=1, stdout="", stderr=str(error), command=["organize", action]
                )
            self._on_organize_done(action, result)

        self._run_in_background(
            partial(run_organize_command, action, self.config_path, cancel=self._cancel_event),
            on_done,
        )

    def _run_organize_rules(self, action: str, indices: list[int]) -> None:
        """Check/simulate/run only ``indices`` via a stdin config snapshot.

        No config.yaml write and no .bak rotation: unsaved editor contents are
        used as-is, and the config on disk is left untouched. Used by the
        selection-aware Simulate/Run buttons and by the rule context menu.
        """
        if self._running_cmd:
            return
        current_tab = self.notebook.index(self.notebook.select())
        if current_tab == 1:
            # Creation warnings belong to creation/save; this execution path
            # handles the 3-step use warning below instead of double-prompting.
            if not self._apply_raw_yaml(confirm=False):
                return
        elif not self._sync_form_to_state():
            return
        valid = sorted({i for i in indices if 0 <= i < len(self.rules)})
        if not valid:
            return
        selected_rules = [self.rules[i] for i in valid]
        extra_note = tr(self.lang, "confirm_run_unsaved_note") if self.dirty else ""
        if action == "run":
            allowed, had_danger = self._confirm_for_run(selected_rules, extra_note=extra_note)
            if not allowed:
                self._write_console(
                    tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
                )
                return
            if not had_danger:
                if len(valid) == 1:
                    body = tr(
                        self.lang,
                        "confirm_run_rule_body",
                        name=self._rule_display_name(valid[0]),
                    )
                else:
                    body = tr(
                        self.lang,
                        "confirm_run_selected_body",
                        n=len(valid),
                        rules=self._rule_names_summary(valid),
                    )
                if self.dirty:
                    body += "\n\n" + tr(self.lang, "confirm_run_unsaved_note")
                if not messagebox.askyesno(tr(self.lang, "confirm_run_selected_title"), body):
                    return
        elif action == "sim":
            hazards = self._simulation_hazard_rules(selected_rules)
            if hazards and not self._confirm_catastrophic_rules(
                hazards, "danger_context_run", extra_note=extra_note
            ):
                self._write_console(
                    tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
                )
                return
        scope = self._run_scope_label(valid)
        try:
            payload = build_rules_config_text(self.data, valid)
        except ValueError as exc:
            messagebox.showerror(tr(self.lang, "err_generic_title"), str(exc))
            return

        self._begin_organize_job()
        self._write_console(
            tr(self.lang, "cmd_running"),
            title=f"{tr(self.lang, 'cmd_running_title', action=action)} · {scope}",
        )

        def on_done(result: CommandResult | None, error: BaseException | None) -> None:
            if error is not None or result is None:
                result = CommandResult(
                    ok=False,
                    returncode=1,
                    stdout="",
                    stderr=str(error),
                    command=["organize", action, "--stdin"],
                )
            self._on_organize_done(action, result, scope=scope)

        self._run_in_background(
            partial(run_organize_command, action, config_text=payload, cancel=self._cancel_event),
            on_done,
        )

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

        self._job_thread = threading.Thread(target=worker, daemon=True)
        self._job_thread.start()
        self.after(BACKGROUND_POLL_MS, poll)

    def _begin_organize_job(self) -> None:
        self._running_cmd = True
        self._cancel_event = threading.Event()
        self._set_cmd_buttons_state(tk.DISABLED)
        self.btn_stop.configure(state=tk.NORMAL)

    def _stop_organize(self) -> None:
        """Stop the running organize sim/run (the process is terminated)."""
        if self._cancel_event is None or self._cancel_event.is_set():
            return
        self._cancel_event.set()
        self.btn_stop.configure(state=tk.DISABLED)
        self._write_console(tr(self.lang, "cmd_stopping"))

    def _command_output(self, result: Any) -> str:
        """Console text for a result, with backend error codes translated."""
        code = getattr(result, "error_code", None)
        if code == "engine_not_found":
            return tr(self.lang, "cmd_err_engine_not_found")
        output = result.combined_output
        if code in {"timeout", "cancelled"}:
            # The backend's Korean timeout line is replaced by the translation.
            lines = [line for line in output.splitlines() if "초과해 중단" not in line]
            body = "\n".join(lines).strip()
            note = tr(self.lang, f"cmd_err_{code}")
            return f"{body}\n\n{note}" if body and body != "(출력 없음)" else note
        return output

    def _on_organize_done(self, action: str, result: Any, scope: str | None = None) -> None:
        self._running_cmd = False
        self._cancel_event = None
        self._set_cmd_buttons_state(tk.NORMAL)
        self.btn_stop.configure(state=tk.DISABLED)
        self._refresh_action_labels()
        if getattr(result, "error_code", None) == "cancelled":
            status = tr(self.lang, "status_cancelled")
        elif result.ok:
            status = tr(self.lang, "status_ok")
        else:
            status = tr(self.lang, "status_err", code=result.returncode)
        suffix = f" · {scope}" if scope else ""
        self._write_console(self._command_output(result), title=f"organize {action}{suffix} — {status}")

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

        # A user-authored harness is arbitrary Python code executed in-process;
        # apply the app's own fat-finger guard before every generation with it.
        harness_settings = load_harness_settings()
        if harness_settings.mode == "custom":
            if not self._confirm_custom_harness(harness_settings.custom_path):
                self._write_console(
                    tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
                )
                return

        use_llm = self.var_nl_mode.get().startswith("LLM")
        self._running_cmd = True
        self.btn_nl_go.configure(state=tk.DISABLED)
        self._set_cmd_buttons_state(tk.DISABLED)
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
        self._set_cmd_buttons_state(tk.NORMAL)
        if error is not None:
            error_title = error_title or tr(self.lang, "err_llm_title")
            self._write_console(str(error), title=error_title)
            messagebox.showerror(error_title, str(error))
            return
        self._apply_generated_rule(result)

    def _apply_generated_rule(self, result: Any) -> None:
        if not self._guard_created_rules([result.rule]):
            self._write_console(
                tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
            )
            return
        self.rules.append(result.rule)
        new_index = len(self.rules) - 1
        self._apply_selection_state(RuleSelection((new_index,), new_index, new_index))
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

    def _apply_language(self, new_lang: str) -> None:
        was_llm = self.var_nl_mode.get().startswith("LLM")
        self.lang = new_lang
        save_language(new_lang)

        self.lbl_config_file.configure(text=tr(self.lang, "config_file"))
        self.btn_open.configure(text=tr(self.lang, "btn_open"))
        self.btn_save_as.configure(text=tr(self.lang, "btn_save_as"))
        self.btn_save.configure(text=tr(self.lang, "btn_save"))
        self.btn_check.configure(text=tr(self.lang, "btn_check"))
        self.btn_stop.configure(text=tr(self.lang, "btn_stop"))
        self._refresh_action_labels()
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
        for index, button in enumerate(self.recipe_buttons):
            button.configure(text=f"+ {recipe_label(self.lang, index)}")
        self._refresh_rule_list()

        self._render_manual()
        self._refresh_footer()
        self._write_console(tr(self.lang, "lang_applied"), title=tr(self.lang, "settings_title"))

    # --- engine resolution helpers ---------------------------------------

    def _refresh_footer(self) -> None:
        """Keep the attribution/version footer in sync with the active engine."""
        if self.engine is not None:
            text = tr(self.lang, "settings_versions", gui=__version__, engine=self.engine.version)
        else:
            text = tr(self.lang, "settings_versions_no_engine", gui=__version__)
        self.footer_versions_var.set(text)
        self.footer_link.configure(text=tr(self.lang, "settings_attribution"))

    def _on_close(self) -> None:
        if self._cancel_event is not None and not self._cancel_event.is_set():
            if not messagebox.askyesno(
                tr(self.lang, "quit_running_title"),
                tr(self.lang, "quit_running_body"),
                icon=messagebox.WARNING,
                default=messagebox.NO,
            ):
                return
        # Closing the window does not fire FocusOut, so text still being typed
        # in the form (or raw YAML) must be committed before checking dirty.
        if not self._commit_editor():
            if not messagebox.askyesno(
                tr(self.lang, "quit_invalid_form_title"),
                tr(self.lang, "quit_invalid_form_body"),
                icon=messagebox.WARNING,
                default=messagebox.NO,
            ):
                return
            self.destroy()
            return
        if self.dirty:
            ans = messagebox.askyesnocancel(
                tr(self.lang, "confirm_quit_title"), tr(self.lang, "confirm_quit_body")
            )
            if ans is None:
                return
            if ans and not self._save():
                return
        self.destroy()

    def destroy(self) -> None:
        if getattr(self, "_cancel_event", None) is not None:
            # Never leave an organize run going after the window is gone.
            self._cancel_event.set()
        pin_active_engine(None)
        self._cancel_pending_after_callbacks()
        super().destroy()

    def _cancel_pending_after_callbacks(self) -> None:
        """Drop every scheduled ``after()`` callback before tearing Tk down.

        Callbacks such as the startup engine check or the background-job poll
        would otherwise fire into a deleted interpreter ("invalid command
        name ..."), which Tk 9 can turn into a segmentation fault.
        """
        try:
            pending = self.tk.splitlist(self.tk.call("after", "info"))
        except tk.TclError:
            return
        for after_id in pending:
            try:
                self.after_cancel(after_id)
            except (tk.TclError, ValueError):
                pass


def run_gui(config_path: Path) -> int:
    app = OrganizeGUI(config_path=config_path)
    app.mainloop()
    # destroy() asked a running organize job to stop; give the worker time to
    # terminate the process instead of orphaning it when the interpreter exits.
    job = getattr(app, "_job_thread", None)
    if job is not None and job.is_alive():
        job.join(timeout=10)
    return 0
