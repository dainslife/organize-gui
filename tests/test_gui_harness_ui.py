"""Tk tests for harness selection UI, custom harness creation, and its guard."""

from __future__ import annotations

import os
import py_compile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:  # pragma: no cover
    tk = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]

from organize_gui.engine import EngineResolution
from organize_gui.harness_runtime import HarnessSettings
from organize_gui.i18n import tr
from organize_gui.ui import llm_dialog


def _probe_harness(path: Path, marker: Path) -> None:
    path.write_text(
        f'''\
from pathlib import Path

Path({str(marker)!r}).write_text("executed", encoding="utf-8")

HARNESS_API_VERSION = 1
__version__ = "probe-1"
SYSTEM_PROMPT = "PROBE HARNESS"
MAX_REPLY_CHARS = 2000


def sanitize_and_validate_rule(raw):
    return (
        {{"name": "Probe rule", "locations": ["~/Downloads"],
          "filters": [{{"extension": "pdf"}}], "actions": ["trash"]}},
        [],
        [],
    )


def generation_safety_errors(rule, *, home=None):
    return []


def extract_refusal(text):
    return None
''',
        encoding="utf-8",
    )


@unittest.skipIf(tk is None, "tkinter not available")
class HarnessSettingsUiTest(unittest.TestCase):
    def setUp(self) -> None:
        try:
            probe = tk.Tk()
            probe.destroy()
        except tk.TclError as exc:
            self.skipTest(f"no display: {exc}")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        self.cfg = self.home / "config.yaml"
        self.cfg.write_text(
            yaml.safe_dump({"rules": []}, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        from organize_gui import gui

        self.gui = gui
        for name in ("showerror", "showwarning", "showinfo"):
            patcher = patch.object(gui.messagebox, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        engine_patcher = patch(
            "organize_gui.gui.resolve_engine", return_value=EngineResolution(engine=None)
        )
        engine_patcher.start()
        self.addCleanup(engine_patcher.stop)
        with patch.dict(os.environ, {"HOME": str(self.home)}):
            self.app = gui.OrganizeGUI(config_path=self.cfg)
        self.addCleanup(self.app.destroy)
        self.app.lang = "ko"
        self.app._refresh_rule_list()
        self.app.update_idletasks()

    def _open_dialog(self, settings: HarnessSettings | None = None) -> tk.Toplevel:
        with patch.object(
            llm_dialog, "load_harness_settings", return_value=settings or HarnessSettings()
        ):
            self.app._open_llm_settings_dialog()
        self.app.update()
        return next(child for child in self.app.winfo_children() if isinstance(child, tk.Toplevel))

    def _find(self, parent, cls, text: str):
        for child in parent.winfo_children():
            if isinstance(child, cls):
                try:
                    if child.cget("text") == text:
                        return child
                except Exception:
                    pass
            found = self._find(child, cls, text)
            if found is not None:
                return found
        return None

    @staticmethod
    def _font(widget) -> str:
        return str(widget.cget("font"))

    def test_builtin_selection_disables_and_strikes_through_custom_area(self) -> None:
        dialog = self._open_dialog()
        controls = dialog._harness_controls
        palette = self.app._palette
        self.assertEqual(controls["mode_var"].get(), "builtin")
        self.assertIn("무결성 확인됨", controls["status_var"].get())

        def assert_custom_disabled() -> None:
            entry = controls["path_entry"]
            self.assertEqual(str(entry.cget("state")), "disabled")
            self.assertIn("overstrike", self._font(entry))
            self.assertEqual(str(entry.cget("foreground")), palette.disabled)
            for key in ("browse_button", "create_button"):
                btn = controls[key]
                self.assertEqual(str(btn.cget("state")), "disabled")
                self.assertIn("overstrike", self._font(btn))
                self.assertEqual(str(btn.cget("fg")), palette.disabled)
            self.assertIn("overstrike", self._font(controls["custom_note"]))
            self.assertEqual(str(controls["custom_note"].cget("foreground")), palette.disabled)
            self.assertIn("overstrike", self._font(controls["path_label"]))

        assert_custom_disabled()

        # The custom radio remains usable so the user can switch modes.
        custom_radio = self._find(dialog, ttk.Radiobutton, tr("ko", "harness_custom_radio"))
        builtin_radio = self._find(dialog, ttk.Radiobutton, tr("ko", "harness_builtin_radio"))
        self.assertIsNotNone(custom_radio)
        self.assertIsNotNone(builtin_radio)
        self.assertEqual(str(custom_radio.cget("state")), "normal")
        custom_radio.invoke()
        self.app.update()
        self.assertEqual(controls["mode_var"].get(), "custom")
        entry = controls["path_entry"]
        self.assertEqual(str(entry.cget("state")), "normal")
        self.assertNotIn("overstrike", self._font(entry))
        self.assertEqual(str(entry.cget("foreground")), palette.field)
        for key in ("browse_button", "create_button"):
            self.assertEqual(str(controls[key].cget("state")), "normal")
            self.assertNotIn("overstrike", self._font(controls[key]))
        self.assertNotIn("overstrike", self._font(controls["custom_note"]))
        self.assertEqual(controls["status_var"].get(), tr("ko", "harness_custom_no_path"))

        builtin_radio.invoke()
        self.app.update()
        self.assertEqual(controls["mode_var"].get(), "builtin")
        assert_custom_disabled()

    def test_custom_path_refresh_does_not_execute_the_file(self) -> None:
        marker = self.home / "executed.marker"
        harness = self.home / "probe.py"
        _probe_harness(harness, marker)
        dialog = self._open_dialog()
        controls = dialog._harness_controls
        self._find(dialog, ttk.Radiobutton, tr("ko", "harness_custom_radio")).invoke()
        self.app.update()
        controls["path_var"].set(str(harness))
        controls["path_entry"].event_generate("<FocusOut>")
        self.app.update()
        self.assertIn(str(harness), controls["status_var"].get())
        self.assertFalse(marker.exists(), "custom harness ran before its fat-finger guard")

    def test_find_and_create_buttons_set_custom_mode_and_path(self) -> None:
        marker = self.home / "unused.marker"
        chosen = self.home / "chosen_harness.py"
        _probe_harness(chosen, marker)
        dialog = self._open_dialog()
        controls = dialog._harness_controls
        custom_radio = self._find(dialog, ttk.Radiobutton, tr("ko", "harness_custom_radio"))
        custom_radio.invoke()
        self.app.update()

        with patch.object(
            self.gui.filedialog, "askopenfilename", return_value=str(chosen)
        ) as ask_file:
            controls["browse_button"].invoke()
            self.app.update()
        ask_file.assert_called_once()
        self.assertIs(ask_file.call_args.kwargs.get("parent"), dialog)
        self.assertEqual(controls["path_var"].get(), str(chosen))
        self.assertEqual(controls["mode_var"].get(), "custom")
        self.assertIn(str(chosen), controls["status_var"].get())
        self.assertFalse(marker.exists())

        controls["create_button"].invoke()
        self.app.update()
        created = self.app._custom_harness_dir / "custom_harness.py"
        self.assertTrue(created.is_file())
        self.assertEqual(Path(controls["path_var"].get()), created.resolve())
        self.assertEqual(controls["mode_var"].get(), "custom")
        self.assertIn("custom_harness.py", controls["status_var"].get())
        py_compile.compile(str(created), doraise=True)
        self.assertIn("HARNESS_API_VERSION", created.read_text(encoding="utf-8"))
        self.assertFalse(marker.exists(), "creating/selecting must not execute the template")

        # A second Create never overwrites the first file.
        controls["create_button"].invoke()
        self.app.update()
        second = self.app._custom_harness_dir / "custom_harness_2.py"
        self.assertTrue(second.is_file())
        self.assertEqual(Path(controls["path_var"].get()), second.resolve())

    def test_save_custom_harness_warns_three_times_before_executing(self) -> None:
        marker = self.home / "executed.marker"
        harness = self.home / "probe.py"
        _probe_harness(harness, marker)
        dialog = self._open_dialog()
        controls = dialog._harness_controls
        self._find(dialog, ttk.Radiobutton, tr("ko", "harness_custom_radio")).invoke()
        self.app.update()
        controls["path_var"].set(str(harness))
        save_button = self._find(dialog, ttk.Button, tr("ko", "btn_save_plain"))
        self.assertIsNotNone(save_button)

        with (
            patch.object(llm_dialog, "save_llm_settings") as save_llm,
            patch.object(llm_dialog, "save_harness_settings") as save_harness,
        ):
            ask_cancel = MagicMock(side_effect=[True, False])
            with patch.object(self.gui.messagebox, "askyesno", ask_cancel):
                save_button.invoke()
                self.app.update()
            self.assertEqual(ask_cancel.call_count, 2)
            self.assertEqual(ask_cancel.call_args.args[0], tr("ko", "danger_title"))
            self.assertEqual(ask_cancel.call_args.kwargs.get("default"), self.gui.messagebox.NO)
            self.assertFalse(marker.exists(), "custom harness executed before confirmation")
            save_llm.assert_not_called()
            save_harness.assert_not_called()
            self.assertTrue(dialog.winfo_exists())

            ask_ok = MagicMock(side_effect=[True, True, True])
            with patch.object(self.gui.messagebox, "askyesno", ask_ok):
                save_button.invoke()
                self.app.update()
            self.assertEqual(ask_ok.call_count, 3)
            self.assertTrue(marker.exists(), "custom harness should run only after confirmation")
            save_llm.assert_called_once()
            save_harness.assert_called_once()
            self.assertEqual(
                save_harness.call_args.args[0],
                HarnessSettings(mode="custom", custom_path=str(harness)),
            )
            self.assertIn(str(harness), self.app.console_text.get("1.0", "end"))
            self.assertFalse(dialog.winfo_exists())

    def test_save_builtin_harness_does_not_execute_custom_file(self) -> None:
        marker = self.home / "executed.marker"
        harness = self.home / "probe.py"
        _probe_harness(harness, marker)
        dialog = self._open_dialog(HarnessSettings(mode="builtin", custom_path=str(harness)))
        controls = dialog._harness_controls
        self.assertEqual(controls["mode_var"].get(), "builtin")
        save_button = self._find(dialog, ttk.Button, tr("ko", "btn_save_plain"))
        with (
            patch.object(llm_dialog, "save_llm_settings") as save_llm,
            patch.object(llm_dialog, "save_harness_settings") as save_harness,
            patch.object(self.gui.messagebox, "askyesno") as ask,
        ):
            save_button.invoke()
            self.app.update()
        ask.assert_not_called()
        self.assertFalse(marker.exists())
        save_llm.assert_called_once()
        save_harness.assert_called_once()
        self.assertEqual(
            save_harness.call_args.args[0],
            HarnessSettings(mode="builtin", custom_path=str(harness)),
        )
        self.assertIn("무결성 확인됨", self.app.console_text.get("1.0", "end"))

    def test_generation_with_custom_harness_warns_three_times_every_time(self) -> None:
        self.app._nl_placeholder_active = False
        self.app.var_nl_prompt.set("다운로드에서 오래된 pdf 정리")
        custom = HarnessSettings(mode="custom", custom_path=str(self.home / "probe.py"))
        with patch.object(self.app, "_run_in_background") as run_bg:
            with patch.object(self.gui, "load_harness_settings", return_value=custom):
                ask_cancel = MagicMock(side_effect=[True, False])
                with patch.object(self.gui.messagebox, "askyesno", ask_cancel):
                    self.app._generate_rule_from_nl()
                self.assertEqual(ask_cancel.call_count, 2)
                self.assertFalse(self.app._running_cmd)
                run_bg.assert_not_called()
                self.assertIn(tr("ko", "danger_cancelled"), self.app.console_text.get("1.0", "end"))

            for attempt in range(2):
                with patch.object(self.gui, "load_harness_settings", return_value=custom):
                    ask_ok = MagicMock(side_effect=[True, True, True])
                    with patch.object(self.gui.messagebox, "askyesno", ask_ok):
                        self.app._generate_rule_from_nl()
                self.assertEqual(ask_ok.call_count, 3, f"attempt {attempt}")
                self.assertTrue(self.app._running_cmd)
                self.assertEqual(run_bg.call_count, attempt + 1)
                self.app._running_cmd = False

        with (
            patch.object(self.app, "_run_in_background") as run_bg,
            patch.object(
                self.gui, "load_harness_settings", return_value=HarnessSettings(mode="builtin")
            ),
            patch.object(self.gui.messagebox, "askyesno") as ask,
        ):
            self.app._generate_rule_from_nl()
        ask.assert_not_called()
        self.assertTrue(self.app._running_cmd)
        run_bg.assert_called_once()


if __name__ == "__main__":
    unittest.main()
