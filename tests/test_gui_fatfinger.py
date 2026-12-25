"""Tk GUI tests for the 3-step fat-finger guard (skipped without a display)."""

from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, MagicMock, patch

import yaml

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:  # pragma: no cover
    tk = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]

from tk_support import skip_without_display  # noqa: E402

from organize_gui.config import CommandResult
from organize_gui.engine import EngineResolution
from organize_gui.i18n import tr
from organize_gui.ui import schedule_dialog
from organize_gui.scheduler_launchd import LaunchdSchedule, ScheduleActionResult


@unittest.skipIf(tk is None, "tkinter not available")
class FatFingerGuardGuiTest(unittest.TestCase):
    def setUp(self) -> None:
        skip_without_display(self)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        self.cfg = self.home / "config.yaml"
        self.safe_rule = {
            "name": "Safe PDF trash",
            "enabled": True,
            "locations": ["~/Downloads"],
            "filters": [{"extension": "pdf"}],
            "actions": ["trash"],
        }
        self.cfg.write_text(
            yaml.safe_dump({"rules": [self.safe_rule]}, allow_unicode=True, sort_keys=False),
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

    def _pump_until(self, predicate, timeout: float = 5.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self.app.update()
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def _danger_rule(self, *, name: str = "Danger delete") -> dict:
        return {
            "name": name,
            "enabled": True,
            "locations": ["~/Downloads"],
            "filters": [{"extension": "pdf"}],
            "actions": ["delete"],
        }

    def _assert_three_step_calls(self, ask: MagicMock) -> None:
        self.assertEqual(ask.call_count, 3)
        for call in ask.call_args_list:
            self.assertEqual(call.args[0], tr("ko", "danger_title"))
            self.assertEqual(call.kwargs.get("icon"), self.gui.messagebox.WARNING)
            self.assertEqual(call.kwargs.get("default"), self.gui.messagebox.NO)
        joined = "\n".join(call.args[1] for call in ask.call_args_list)
        self.assertIn("(1/3)", joined)
        self.assertIn("(2/3)", joined)
        self.assertIn("(3/3)", joined)

    def test_raw_yaml_delete_creation_requires_three_confirmations(self) -> None:
        raw = yaml.safe_dump({"rules": [self._danger_rule()]}, sort_keys=False)
        self.app.txt_raw.delete("1.0", tk.END)
        self.app.txt_raw.insert("1.0", raw)

        ask_cancel = MagicMock(side_effect=[True, False])
        with patch.object(self.gui.messagebox, "askyesno", ask_cancel):
            self.assertFalse(self.app._apply_raw_yaml())
        self.assertEqual(ask_cancel.call_count, 2)
        self.assertEqual([r["name"] for r in self.app.rules], ["Safe PDF trash"])
        self.assertIn(tr("ko", "danger_cancelled"), self.app.console_text.get("1.0", "end"))

        ask_ok = MagicMock(side_effect=[True, True, True])
        with patch.object(self.gui.messagebox, "askyesno", ask_ok):
            self.assertTrue(self.app._apply_raw_yaml())
        self._assert_three_step_calls(ask_ok)
        self.assertEqual([r["name"] for r in self.app.rules], ["Danger delete"])
        self.assertIn("'delete'", ask_ok.call_args_list[0].args[1])

    def test_preset_adding_permanent_delete_requires_three_confirmations(self) -> None:
        app = self.app
        ask = MagicMock(side_effect=[True, True, True])
        with patch.object(self.gui.messagebox, "askyesno", ask):
            app._insert_preset("actions", "delete", None)
        self._assert_three_step_calls(ask)
        self.assertIn("delete", app.rules[0]["actions"])

        # Cancelling on the very first warning leaves the rule unchanged.
        app.rules[0]["actions"] = ["trash"]
        app._load_selected_rule_to_form()
        ask_cancel = MagicMock(return_value=False)
        with patch.object(self.gui.messagebox, "askyesno", ask_cancel):
            app._insert_preset("actions", "delete", None)
        self.assertEqual(ask_cancel.call_count, 1)
        self.assertEqual(app.rules[0]["actions"], ["trash"])

    def test_duplicating_a_dangerous_rule_warns_three_times(self) -> None:
        self.app.rules[0]["actions"] = ["delete"]
        self.app._load_selected_rule_to_form()
        ask = MagicMock(side_effect=[True, True, True])
        with patch.object(self.gui.messagebox, "askyesno", ask):
            self.app._duplicate_rule()
        self._assert_three_step_calls(ask)
        self.assertEqual(len(self.app.rules), 2)
        self.assertEqual(self.app.rules[1]["name"], "Safe PDF trash (copy)")

    def test_generated_dangerous_rule_requires_three_confirmations(self) -> None:
        result = SimpleNamespace(
            rule={
                "name": "Generated overwrite move",
                "enabled": True,
                "locations": ["~/Downloads"],
                "filters": [{"extension": "pdf"}],
                "actions": [{"move": {"dest": "~/Documents/Out/", "on_conflict": "overwrite"}}],
            },
            warnings=[],
            notes="LLM",
        )
        ask_cancel = MagicMock(return_value=False)
        with patch.object(self.gui.messagebox, "askyesno", ask_cancel):
            self.app._apply_generated_rule(result)
        self.assertEqual(ask_cancel.call_count, 1)
        self.assertEqual(len(self.app.rules), 1)

        ask_ok = MagicMock(side_effect=[True, True, True])
        with patch.object(self.gui.messagebox, "askyesno", ask_ok):
            self.app._apply_generated_rule(result)
        self._assert_three_step_calls(ask_ok)
        self.assertEqual(len(self.app.rules), 2)
        self.assertEqual(self.app.rules[1]["name"], "Generated overwrite move")
        details = ask_ok.call_args_list[0].args[1]
        self.assertIn("on_conflict: overwrite", details)

    def test_manual_form_edit_to_delete_warns_on_save(self) -> None:
        app = self.app
        app.dirty = False
        original = self.cfg.read_text(encoding="utf-8")
        app.txt_actions.delete("1.0", tk.END)
        app.txt_actions.insert("1.0", "- delete")

        ask_cancel = MagicMock(return_value=False)
        with patch.object(self.gui.messagebox, "askyesno", ask_cancel):
            self.assertFalse(app._save())
        self.assertEqual(ask_cancel.call_count, 1)
        self.assertEqual(self.cfg.read_text(encoding="utf-8"), original)
        self.assertTrue(app.dirty)

        ask_ok = MagicMock(side_effect=[True, True, True])
        with patch.object(self.gui.messagebox, "askyesno", ask_ok):
            self.assertTrue(app._save())
        self._assert_three_step_calls(ask_ok)
        saved = yaml.safe_load(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(saved["rules"][0]["actions"], ["delete"])
        self.assertFalse(app.dirty)

    def test_full_run_of_dangerous_rule_uses_exactly_three_warnings(self) -> None:
        self.app.rules[0]["actions"] = ["delete"]
        self.app._load_selected_rule_to_form()
        self.app._clear_rule_selection()
        self.app.dirty = False
        fake = MagicMock(
            return_value=CommandResult(True, 0, "RAN", "", ["organize", "run", "config.yaml"])
        )

        ask_cancel = MagicMock(return_value=False)
        with (
            patch.object(self.gui.messagebox, "askyesno", ask_cancel),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
        self.assertEqual(ask_cancel.call_count, 1)
        fake.assert_not_called()

        ask_ok = MagicMock(side_effect=[True, True, True])
        with (
            patch.object(self.gui.messagebox, "askyesno", ask_ok),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        self._assert_three_step_calls(ask_ok)
        fake.assert_called_once_with("run", self.cfg, cancel=ANY)
        self.assertIsInstance(fake.call_args.kwargs["cancel"], threading.Event)
        self.assertIn(tr("ko", "danger_title").split(" — ")[0], ask_ok.call_args_list[0].args[0])

    def test_selected_run_of_dangerous_rule_uses_three_warnings_and_snapshot(self) -> None:
        self.app.rules[0]["actions"] = ["delete"]
        self.app._load_selected_rule_to_form()
        self.app.dirty = False
        fake = MagicMock(
            return_value=CommandResult(True, 0, "RAN", "", ["organize", "run", "--stdin"])
        )
        ask = MagicMock(side_effect=[True, True, True])
        with (
            patch.object(self.gui.messagebox, "askyesno", ask),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        self._assert_three_step_calls(ask)
        fake.assert_called_once()
        args, kwargs = fake.call_args
        self.assertEqual(args, ("run",))
        self.assertEqual(
            yaml.safe_load(kwargs["config_text"])["rules"][0]["actions"], ["delete"]
        )

    def test_simulation_with_code_execution_hazard_warns(self) -> None:
        self.app.rules[0]["filters"] = [{"python": "return True"}]
        self.app.rules[0]["actions"] = ["echo"]
        self.app._load_selected_rule_to_form()
        self.app.dirty = False
        fake = MagicMock(
            return_value=CommandResult(True, 0, "SIM", "", ["organize", "sim", "--stdin"])
        )
        ask = MagicMock(side_effect=[True, True, True])
        with (
            patch.object(self.gui.messagebox, "askyesno", ask),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("sim")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        self._assert_three_step_calls(ask)
        self.assertIn("python", ask.call_args_list[0].args[1])
        fake.assert_called_once()

    def test_simulation_with_unsafe_template_warns_and_can_be_cancelled(self) -> None:
        self.app.rules[0]["filters"] = [{"extension": "pdf"}]
        self.app.rules[0]["actions"] = [{"echo": "{path.unlink()}"}]
        self.app._load_selected_rule_to_form()
        self.app.dirty = False
        fake = MagicMock()
        ask = MagicMock(return_value=False)
        with (
            patch.object(self.gui.messagebox, "askyesno", ask),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("sim")
        self.assertIn(tr("ko", "danger_reason_unsafe_template"), ask.call_args_list[0].args[1])
        fake.assert_not_called()

    def test_plain_delete_simulation_does_not_warn(self) -> None:
        self.app.rules[0]["actions"] = ["delete"]
        self.app._load_selected_rule_to_form()
        self.app.dirty = False
        fake = MagicMock(
            return_value=CommandResult(True, 0, "SIM", "", ["organize", "sim", "--stdin"])
        )
        ask = MagicMock(return_value=False)
        with (
            patch.object(self.gui.messagebox, "askyesno", ask),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("sim")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        ask.assert_not_called()
        fake.assert_called_once()

    def test_safe_full_run_keeps_single_generic_confirmation(self) -> None:
        self.app._clear_rule_selection()
        self.app.dirty = False
        fake = MagicMock(return_value=CommandResult(True, 0, "RAN", "", []))
        ask = MagicMock(return_value=False)
        with (
            patch.object(self.gui.messagebox, "askyesno", ask),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(ask.call_args.args[0], tr("ko", "confirm_run_title"))
        fake.assert_not_called()

    def test_run_guard_only_for_enabled_dangerous_rules(self) -> None:
        self.app.rules[0]["actions"] = ["delete"]
        self.app.rules[0]["enabled"] = False
        self.app._load_selected_rule_to_form()
        self.app._clear_rule_selection()
        self.app.dirty = False
        fake = MagicMock(return_value=CommandResult(True, 0, "RAN", "", []))
        ask = MagicMock(return_value=False)
        with (
            patch.object(self.gui.messagebox, "askyesno", ask),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
        # Disabled rule does not run: only the ordinary single confirmation.
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(ask.call_args.args[0], tr("ko", "confirm_run_title"))
        self.assertIsInstance(self.app._simulation_hazard_rules([self.app.rules[0]]), list)

    def test_approved_after_run_gets_tag_and_skips_future_guards(self) -> None:
        from organize_gui.fatfinger import rule_signature

        self.app.rules[0]["actions"] = ["delete"]
        self.app._load_selected_rule_to_form()
        self.app._clear_rule_selection()
        self.app.dirty = False
        fake = MagicMock(return_value=CommandResult(True, 0, "RAN", "", []))
        ask = MagicMock(side_effect=[True, True, True])
        with (
            patch.object(self.gui.messagebox, "askyesno", ask),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        self._assert_three_step_calls(ask)
        rule = self.app.rules[0]
        self.assertIn(rule_signature(rule), self.app.approvals)
        self.assertIn(tr("ko", "approved_tag"), self.app.rule_listbox.get(0))
        self.assertTrue(self.app._approvals_path.is_file())
        fake.reset_mock()

        # Approved: no fat-finger 3-step warning; only the normal single run
        # confirmation remains for a full run.
        ask_one = MagicMock(return_value=False)
        with (
            patch.object(self.gui.messagebox, "askyesno", ask_one),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
        self.assertEqual(ask_one.call_count, 1)
        self.assertEqual(ask_one.call_args.args[0], tr("ko", "confirm_run_title"))
        fake.assert_not_called()

        # Approved rule re-applied via raw YAML: no creation warning.
        raw = yaml.safe_dump({"rules": [rule]}, allow_unicode=True, sort_keys=False)
        self.app.txt_raw.delete("1.0", tk.END)
        self.app.txt_raw.insert("1.0", raw)
        ask_raw = MagicMock(return_value=False)
        with patch.object(self.gui.messagebox, "askyesno", ask_raw):
            self.assertTrue(self.app._apply_raw_yaml())
        ask_raw.assert_not_called()
        self.assertEqual(self.app.rules[0]["actions"], ["delete"])

        # Editing the approved rule invalidates the content-hash approval.
        self.app.rules[0] = dict(rule, name="Danger delete edited")
        self.app._load_selected_rule_to_form()
        self.app._refresh_rule_list()
        self.assertNotIn(tr("ko", "approved_tag"), self.app.rule_listbox.get(0))
        self.app._clear_rule_selection()
        self.app.dirty = False
        ask_again = MagicMock(return_value=False)
        with (
            patch.object(self.gui.messagebox, "askyesno", ask_again),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
        self.assertEqual(ask_again.call_count, 1)
        self.assertEqual(ask_again.call_args.args[0], tr("ko", "danger_title"))
        fake.assert_not_called()

    def test_approval_also_applies_to_selected_run_and_schedule(self) -> None:
        self.app.rules[0]["actions"] = ["delete"]
        self.app._load_selected_rule_to_form()
        self.app.dirty = False
        # Approve through the selected-run path (default selection is rule 0).
        ask = MagicMock(side_effect=[True, True, True])
        with patch.object(self.gui.messagebox, "askyesno", ask):
            allowed, had_danger = self.app._confirm_for_run([self.app.rules[0]])
        self.assertTrue(allowed)
        self.assertTrue(had_danger)
        self.assertIn(tr("ko", "approved_tag"), self.app.rule_listbox.get(0))
        # Selected run on the now-approved rule asks only the generic confirm.
        fake = MagicMock(return_value=CommandResult(True, 0, "RAN", "", []))
        ask_one = MagicMock(side_effect=[False])
        with (
            patch.object(self.gui.messagebox, "askyesno", ask_one),
            patch.object(self.gui, "run_organize_command", fake),
        ):
            self.app._run_organize("run")
        self.assertEqual(ask_one.call_count, 1)
        self.assertEqual(ask_one.call_args.args[0], tr("ko", "confirm_run_selected_title"))
        fake.assert_not_called()

        # Routine registration of the approved rule has no fat-finger guard.
        def find_button(widget, text: str):
            for child in widget.winfo_children():
                if isinstance(child, ttk.Button) and child.cget("text") == text:
                    return child
                found = find_button(child, text)
                if found is not None:
                    return found
            return None

        with (
            patch.object(schedule_dialog, "load_launchd_schedule", return_value=LaunchdSchedule()),
            patch.object(schedule_dialog, "is_launchd_loaded", return_value=False),
            patch.object(
                schedule_dialog,
                "install_launchd_schedule",
                return_value=ScheduleActionResult(ok=True, message="registered"),
            ) as install,
        ):
            self.app._open_schedule_dialog()
            self.app.update()
            dialog = next(
                child for child in self.app.winfo_children() if isinstance(child, tk.Toplevel)
            )
            button = find_button(dialog, tr("ko", "sched_enable"))
            ask_sched = MagicMock(return_value=False)
            with patch.object(self.gui.messagebox, "askyesno", ask_sched):
                button.invoke()
                self.app.update()
        ask_sched.assert_not_called()
        install.assert_called_once()
        self.assertFalse(dialog.winfo_exists())

    def test_approval_tag_and_exemption_persist_across_restart(self) -> None:
        from organize_gui.fatfinger import approve_rule, save_approvals

        rule = self._danger_rule()
        cfg2 = self.home / "config2.yaml"
        cfg2.write_text(
            yaml.safe_dump({"rules": [rule]}, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        approvals_path = self.home / ".config" / "organize-gui" / "approved_rules.json"
        approvals: dict = {}
        self.assertTrue(approve_rule(rule, approvals))
        save_approvals(approvals_path, approvals)
        with patch.dict(os.environ, {"HOME": str(self.home)}):
            app2 = self.gui.OrganizeGUI(config_path=cfg2)
        self.addCleanup(app2.destroy)
        app2.lang = "ko"
        app2._refresh_rule_list()
        self.assertIn(tr("ko", "approved_tag"), app2.rule_listbox.get(0))
        ask = MagicMock(return_value=False)
        with patch.object(self.gui.messagebox, "askyesno", ask):
            allowed, had_danger = app2._confirm_for_run(list(app2.rules))
        self.assertTrue(allowed)
        self.assertFalse(had_danger)
        ask.assert_not_called()

    def test_creation_and_save_warn_unconditionally_until_approved(self) -> None:
        rule = self._danger_rule()
        raw = yaml.safe_dump({"rules": [rule]}, allow_unicode=True, sort_keys=False)
        self.app.txt_raw.delete("1.0", tk.END)
        self.app.txt_raw.insert("1.0", raw)
        ask_raw = MagicMock(side_effect=[True, True, True] * 2)
        with patch.object(self.gui.messagebox, "askyesno", ask_raw):
            self.assertTrue(self.app._apply_raw_yaml())
            self.assertTrue(self.app._apply_raw_yaml())
        self.assertEqual(ask_raw.call_count, 6)
        self.assertEqual(self.app.approvals, {})
        self.assertNotIn(tr("ko", "approved_tag"), self.app.rule_listbox.get(0))

        # Saving with an unapproved dangerous rule warns 3 times on every save.
        self.app.txt_actions.delete("1.0", tk.END)
        self.app.txt_actions.insert("1.0", "- delete")
        self.app.dirty = False
        ask_save = MagicMock(side_effect=[True, True, True] * 2)
        with patch.object(self.gui.messagebox, "askyesno", ask_save):
            self.assertTrue(self.app._save())
            self.assertTrue(self.app._save())
        self.assertEqual(ask_save.call_count, 6)
        self.assertEqual(self.app.approvals, {})

    def test_scheduling_dangerous_rule_requires_three_confirmations(self) -> None:
        app = self.app
        app.rules[0]["actions"] = ["delete"]
        app._load_selected_rule_to_form()
        app.dirty = False

        def find_button(widget, text: str):
            for child in widget.winfo_children():
                if isinstance(child, ttk.Button) and child.cget("text") == text:
                    return child
                found = find_button(child, text)
                if found is not None:
                    return found
            return None

        with (
            patch.object(schedule_dialog, "load_launchd_schedule", return_value=LaunchdSchedule()),
            patch.object(schedule_dialog, "is_launchd_loaded", return_value=False),
            patch.object(
                schedule_dialog,
                "install_launchd_schedule",
                return_value=ScheduleActionResult(ok=True, message="registered"),
            ) as install,
        ):
            app._open_schedule_dialog()
            app.update()
            dialog = next(
                child for child in app.winfo_children() if isinstance(child, tk.Toplevel)
            )
            button = find_button(dialog, tr("ko", "sched_enable"))
            self.assertIsNotNone(button)

            ask_cancel = MagicMock(side_effect=[True, False])
            with patch.object(self.gui.messagebox, "askyesno", ask_cancel):
                button.invoke()
                app.update()
            self.assertEqual(ask_cancel.call_count, 2)
            install.assert_not_called()
            self.assertIn(tr("ko", "danger_cancelled"), app.console_text.get("1.0", "end"))

            ask_ok = MagicMock(side_effect=[True, True, True])
            with patch.object(self.gui.messagebox, "askyesno", ask_ok):
                button.invoke()
                app.update()
        self._assert_three_step_calls(ask_ok)
        install.assert_called_once()
        self.assertFalse(dialog.winfo_exists())


if __name__ == "__main__":
    unittest.main()
