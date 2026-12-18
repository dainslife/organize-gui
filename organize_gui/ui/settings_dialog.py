"""Settings / About dialog and engine (binary path) helpers.

Mixed into :class:`organize_gui.gui.OrganizeGUI`; methods use its widgets
and state through ``self``.
"""

from __future__ import annotations

import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from organize_gui import __version__
from organize_gui.engine import (
    EngineInfo,
    EngineSource,
    inspect_engine,
    load_custom_engine_path,
    pin_active_engine,
    resolve_engine,
    save_custom_engine_path,
)
from organize_gui.i18n import (
    DONATE_URL,
    REPO_URL,
    SUPPORTED_LANGUAGES,
    tr,
    UPSTREAM_URL,
)
from organize_gui.scheduler_launchd import (
    install_launchd_schedule,
    is_launchd_loaded,
    load_launchd_schedule,
)




class AppSettingsMixin:
    def _reload_engine(self) -> None:
        """Re-resolve after the user changes/resets the custom path."""
        self.engine_resolution = resolve_engine()
        self.engine = self.engine_resolution.engine
        pin_active_engine(self.engine)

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
                tr(self.lang, "engine_launchd_resync_failed", err=self._schedule_message(result)),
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
            frm, text=tr(self.lang, "settings_lang_note"), foreground=self._palette.muted, font=("SF Pro Text", 10)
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
            foreground=self._palette.muted,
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
            frm, text=tr(self.lang, "settings_privacy"), foreground=self._palette.muted, font=("SF Pro Text", 10)
        ).grid(row=14, column=0, columnspan=2, sticky=tk.W, pady=(6, 6))

        attribution = ttk.Label(
            frm,
            text=tr(self.lang, "settings_attribution"),
            foreground=self._palette.link,
            cursor="hand2",
            font=("SF Pro Text", 10, "underline"),
        )
        attribution.grid(row=15, column=0, columnspan=2, sticky=tk.W, pady=(2, 2))
        attribution.bind("<Button-1>", lambda _e: webbrowser.open(UPSTREAM_URL))

        refresh_engine_ui()
        ttk.Label(
            frm, textvariable=var_versions, foreground=self._palette.muted, font=("SF Pro Text", 10)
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
