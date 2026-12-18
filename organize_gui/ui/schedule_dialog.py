"""macOS launchd auto-run schedule dialog.

Mixed into :class:`organize_gui.gui.OrganizeGUI`; methods use its widgets
and state through ``self``.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk
from typing import Any

from organize_gui.i18n import tr, weekday_names
from organize_gui.scheduler_launchd import (
    extract_rule_locations,
    install_launchd_schedule,
    is_launchd_loaded,
    LaunchdSchedule,
    load_launchd_schedule,
    read_schedule_logs,
    uninstall_launchd_schedule,
)




class ScheduleMixin:
    def _refresh_schedule_button(self) -> None:
        active = is_launchd_loaded()
        self.var_sched_btn.set(tr(self.lang, "sched_on" if active else "sched_off"))

    def _schedule_message(self, result: Any) -> str:
        """Translate a ScheduleActionResult (falls back to its Korean text)."""
        code = getattr(result, "code", "")
        if not code:
            return result.message
        return tr(self.lang, f"sched_res_{code}", **getattr(result, "params", {}))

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
            self._write_console(
                read_schedule_logs(
                    stdout_title=tr(self.lang, "sched_log_stdout"),
                    stderr_title=tr(self.lang, "sched_log_stderr"),
                    omitted=tr(self.lang, "sched_log_omitted"),
                    empty=tr(self.lang, "sched_log_empty"),
                ),
                title=tr(self.lang, "sched_view_logs"),
            )

        def on_disable() -> None:
            if not messagebox.askyesno(
                tr(self.lang, "sched_disable"), tr(self.lang, "confirm_sched_off_body")
            ):
                return
            res = uninstall_launchd_schedule()
            self._refresh_schedule_button()
            self._write_console(self._schedule_message(res), title=tr(self.lang, "sched_disable"))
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
            if not self._confirm_for_schedule(self.rules):
                self._write_console(
                    tr(self.lang, "danger_cancelled"), title=tr(self.lang, "danger_title")
                )
                return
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
            message = self._schedule_message(res)
            self._write_console(message, title=tr(self.lang, "sched_title"))
            if res.ok:
                dlg.destroy()
            else:
                messagebox.showerror(tr(self.lang, "err_generic_title"), message)

        ttk.Button(btns, text=tr(self.lang, "sched_view_logs"), command=on_logs).pack(side=tk.LEFT)
        ttk.Button(btns, text=tr(self.lang, "sched_disable"), command=on_disable).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(btns, text=tr(self.lang, "btn_close"), command=dlg.destroy).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btns, text=tr(self.lang, "sched_enable"), command=on_apply).pack(side=tk.RIGHT)
