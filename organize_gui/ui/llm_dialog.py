"""LLM provider / rule-generation harness settings dialog.

Mixed into :class:`organize_gui.gui.OrganizeGUI`; methods use its widgets
and state through ``self``.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from organize_gui.harness_runtime import (
    create_custom_harness_file,
    HarnessError,
    HarnessSettings,
    load_harness,
    load_harness_settings,
    save_harness_settings,
)
from organize_gui.i18n import tr
from organize_gui.nl_parser import (
    DEFAULT_MODELS,
    LLMSettings,
    PROVIDER_CATALOG,
    save_llm_settings,
)




class LlmDialogMixin:
    def _update_llm_button_label(self) -> None:
        model = self.llm_settings.resolved_model()
        short_model = model if len(model) <= 22 else model[:19] + "..."
        self.var_llm_btn.set(f"LLM: {self.llm_settings.provider}/{short_model}")

    def _open_llm_settings_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title(tr(self.lang, "llm_title"))
        dlg.geometry("560x570")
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
        harness_settings = load_harness_settings()
        var_harness_mode = tk.StringVar(value=harness_settings.mode)
        var_harness_path = tk.StringVar(value=harness_settings.custom_path)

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
            foreground=self._palette.muted,
            font=("SF Pro Text", 10),
        ).grid(row=4, column=0, columnspan=2, sticky=tk.W, pady=(8, 8))

        # --- external harness dependency / optional user-authored harness ---
        harness_frame = ttk.LabelFrame(frm, text=tr(self.lang, "harness_section"), padding=8)
        harness_frame.grid(row=5, column=0, columnspan=2, sticky=tk.EW, pady=(0, 10))
        harness_frame.columnconfigure(1, weight=1)

        # Built-in (creator-provided) harness: loaded from the separate,
        # SHA-256-verified organize-harness dependency (never the custom file).
        ttk.Radiobutton(
            harness_frame,
            text=tr(self.lang, "harness_builtin_radio"),
            value="builtin",
            variable=var_harness_mode,
        ).grid(row=0, column=0, columnspan=4, sticky=tk.W, pady=2)
        ttk.Label(
            harness_frame,
            text=tr(self.lang, "harness_note_builtin"),
            foreground=self._palette.muted,
            font=("SF Pro Text", 10),
            wraplength=490,
            justify=tk.LEFT,
        ).grid(row=1, column=0, columnspan=4, sticky=tk.W, padx=(20, 0), pady=(0, 4))

        # Custom (user-authored) harness: when built-in is selected this whole
        # area is disabled with strikethrough gray text.
        ttk.Radiobutton(
            harness_frame,
            text=tr(self.lang, "harness_custom_radio"),
            value="custom",
            variable=var_harness_mode,
        ).grid(row=2, column=0, columnspan=4, sticky=tk.W, pady=(2, 2))

        lbl_harness_path = ttk.Label(harness_frame, text=tr(self.lang, "harness_path_label"))
        lbl_harness_path.grid(row=3, column=0, sticky=tk.W, pady=(4, 2), padx=(20, 6))
        ent_harness_path = ttk.Entry(harness_frame, textvariable=var_harness_path)
        ent_harness_path.grid(row=3, column=1, sticky=tk.EW, pady=(4, 2))
        btn_browse = tk.Button(
            harness_frame,
            text=tr(self.lang, "harness_browse"),
            command=lambda: browse_harness(),
            font=("SF Pro Text", 11),
            padx=8,
            pady=1,
            highlightthickness=0,
            bd=1,
        )
        btn_browse.grid(row=3, column=2, sticky=tk.W, padx=(6, 0), pady=(4, 2))
        btn_create = tk.Button(
            harness_frame,
            text=tr(self.lang, "harness_create"),
            command=lambda: create_harness(),
            font=("SF Pro Text", 11),
            padx=8,
            pady=1,
            highlightthickness=0,
            bd=1,
        )
        btn_create.grid(row=3, column=3, sticky=tk.W, padx=(4, 0), pady=(4, 2))

        lbl_custom_note = ttk.Label(
            harness_frame,
            text=tr(self.lang, "harness_note_custom"),
            foreground=self._palette.muted,
            font=("SF Pro Text", 10),
            wraplength=490,
            justify=tk.LEFT,
        )
        lbl_custom_note.grid(row=4, column=0, columnspan=4, sticky=tk.W, padx=(20, 0), pady=(2, 1))
        var_harness_status = tk.StringVar()
        ttk.Label(
            harness_frame,
            textvariable=var_harness_status,
            foreground=self._palette.subtle,
            font=("SF Pro Text", 10),
            wraplength=490,
            justify=tk.LEFT,
        ).grid(row=5, column=0, columnspan=4, sticky=tk.W, padx=(20, 0), pady=(2, 0))

        def apply_harness_mode_style(mode: str) -> None:
            custom_enabled = mode == "custom"
            state = tk.NORMAL if custom_enabled else tk.DISABLED
            normal = ("SF Pro Text", 11)
            struck = ("SF Pro Text", 11, "overstrike")
            normal_fg, muted_fg = self._palette.field, self._palette.disabled

            def ttk_state(widget: Any) -> None:
                widget.configure(state="normal" if custom_enabled else "disabled")

            ttk_state(ent_harness_path)
            ent_harness_path.configure(
                font=normal if custom_enabled else struck,
                foreground=normal_fg if custom_enabled else muted_fg,
            )
            lbl_harness_path.configure(
                font=normal if custom_enabled else struck,
                foreground=normal_fg if custom_enabled else muted_fg,
            )
            lbl_custom_note.configure(
                font=("SF Pro Text", 10) if custom_enabled else ("SF Pro Text", 10, "overstrike"),
                foreground=self._palette.muted if custom_enabled else muted_fg,
            )
            for button in (btn_browse, btn_create):
                button.configure(
                    state=state,
                    font=normal if custom_enabled else struck,
                    fg=normal_fg if custom_enabled else muted_fg,
                    disabledforeground=muted_fg,
                    activeforeground=normal_fg,
                )

        def refresh_harness_status(_event: Any = None) -> None:
            mode = var_harness_mode.get().strip() or "builtin"
            apply_harness_mode_style(mode)
            if mode == "builtin":
                try:
                    active = load_harness(HarnessSettings(mode="builtin"))
                except HarnessError as exc:
                    var_harness_status.set(tr(self.lang, "harness_status_error", err=str(exc)))
                else:
                    var_harness_status.set(
                        tr(self.lang, "harness_status_builtin", version=active.version or "?")
                    )
                return
            path_text = var_harness_path.get().strip()
            if not path_text:
                var_harness_status.set(tr(self.lang, "harness_custom_no_path"))
            elif not Path(path_text).expanduser().is_file():
                var_harness_status.set(
                    tr(self.lang, "harness_status_custom_missing", path=path_text)
                )
            else:
                var_harness_status.set(
                    tr(self.lang, "harness_status_custom", path=path_text)
                )

        def browse_harness() -> None:
            chosen = filedialog.askopenfilename(
                parent=dlg,
                title=tr(self.lang, "harness_custom_radio"),
                filetypes=[("Python files", "*.py"), ("All files", "*.*")],
            )
            if chosen:
                var_harness_path.set(chosen)
                var_harness_mode.set("custom")
                refresh_harness_status()

        def create_harness() -> None:
            try:
                created = create_custom_harness_file(self._custom_harness_dir)
            except HarnessError as exc:
                messagebox.showerror(tr(self.lang, "harness_error_title"), str(exc))
                return
            var_harness_path.set(str(created))
            var_harness_mode.set("custom")
            refresh_harness_status()

        var_harness_mode.trace_add("write", lambda *_args: refresh_harness_status())
        ent_harness_path.bind("<FocusOut>", refresh_harness_status)
        # Exposed for layout/behaviour tests; no application logic reads this.
        dlg._harness_controls = {
            "mode_var": var_harness_mode,
            "path_var": var_harness_path,
            "path_entry": ent_harness_path,
            "path_label": lbl_harness_path,
            "browse_button": btn_browse,
            "create_button": btn_create,
            "custom_note": lbl_custom_note,
            "status_var": var_harness_status,
        }
        refresh_harness_status()

        btns = ttk.Frame(frm)
        btns.grid(row=6, column=0, columnspan=2, sticky=tk.E)

        def on_reset_url() -> None:
            prov_key = label_to_key[var_prov_label.get()]
            var_base.set(PROVIDER_CATALOG[prov_key]["default_base_url"])

        def on_save() -> None:
            prov_key = label_to_key[var_prov_label.get()]
            default_url = PROVIDER_CATALOG[prov_key]["default_base_url"].rstrip("/")
            entered_url = var_base.get().strip().rstrip("/")
            harness_choice = HarnessSettings(
                mode=var_harness_mode.get().strip() or "builtin",
                custom_path=var_harness_path.get().strip(),
            )
            if harness_choice.mode == "custom":
                # Validate existence before any warning/execution; then warn
                # 3 times BEFORE importing the user-authored Python file.
                if not Path(harness_choice.custom_path).expanduser().is_file():
                    messagebox.showerror(
                        tr(self.lang, "harness_error_title"),
                        tr(self.lang, "harness_status_custom_missing", path=harness_choice.custom_path),
                    )
                    return
                if not self._confirm_custom_harness(harness_choice.custom_path):
                    return
            try:
                active_harness = load_harness(harness_choice)
            except HarnessError as exc:
                messagebox.showerror(tr(self.lang, "harness_error_title"), str(exc))
                return
            self.llm_settings = LLMSettings(
                provider=prov_key,
                api_key=var_key.get().strip(),
                model=var_model.get().strip() or DEFAULT_MODELS.get(prov_key, ""),
                base_url="" if entered_url == default_url else entered_url,
            )
            save_llm_settings(self.llm_settings)
            save_harness_settings(harness_choice)
            self._update_llm_button_label()
            self.var_nl_mode.set(tr(self.lang, "nl_mode_llm"))
            harness_line = (
                tr(self.lang, "harness_status_builtin", version=active_harness.version or "?")
                if active_harness.kind == "builtin"
                else tr(self.lang, "harness_status_custom", path=active_harness.origin)
            )
            self._write_console(
                f"{self.llm_settings.provider} / {self.llm_settings.resolved_model()}\n"
                f"{self.llm_settings.resolved_base_url()}\n{harness_line}",
                title=tr(self.lang, "llm_title"),
            )
            dlg.destroy()

        ttk.Button(btns, text=tr(self.lang, "llm_reset_url"), command=on_reset_url).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text=tr(self.lang, "btn_cancel"), command=dlg.destroy).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text=tr(self.lang, "btn_save_plain"), command=on_save).pack(side=tk.LEFT)
