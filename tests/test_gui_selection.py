"""Tk GUI tests for rule multi-selection, context menu, and scoped runs.

Skipped where Tk or a display is unavailable (headless Linux CI).
"""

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
except ImportError:  # pragma: no cover - Python built without Tk
    tk = None  # type: ignore[assignment]

from organize_gui.config import CommandResult
from organize_gui.engine import EngineResolution


@unittest.skipIf(tk is None, "tkinter not available")
class GuiSelectionTest(unittest.TestCase):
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
            yaml.safe_dump(
                {
                    "settings": {"dry_run": True},
                    "rules": [
                        {
                            "name": "A",
                            "locations": ["~/Downloads"],
                            "filters": [{"extension": "pdf"}],
                            "actions": ["trash"],
                        },
                        {
                            "name": "B",
                            "locations": ["~/Downloads"],
                            "filters": [{"extension": "zip"}],
                            "actions": ["trash"],
                        },
                        {
                            "name": "C",
                            "locations": ["~/Downloads"],
                            "filters": [{"extension": "txt"}],
                            "actions": ["trash"],
                        },
                        {
                            "name": "D",
                            "locations": ["~/Downloads"],
                            "filters": [{"extension": "md"}],
                            "actions": ["trash"],
                        },
                    ],
                },
                allow_unicode=True,
                sort_keys=False,
            ),
            encoding="utf-8",
        )
        from organize_gui import gui

        self.gui = gui
        self._patches = [
            patch.object(gui.messagebox, "showerror"),
            patch.object(gui.messagebox, "showwarning"),
            patch.object(gui.messagebox, "showinfo"),
            patch(
                "organize_gui.gui.resolve_engine",
                return_value=EngineResolution(engine=None),
            ),
        ]
        for patcher in self._patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        with patch.dict(os.environ, {"HOME": str(self.home)}):
            self.app = gui.OrganizeGUI(config_path=self.cfg)
        self.addCleanup(self.app.destroy)
        # Deterministic language regardless of the developer's ui.json.
        self.app.lang = "ko"
        self.app._refresh_rule_list()
        self.app.update_idletasks()

    def _y(self, index: int) -> int:
        self.app.rule_listbox.see(index)
        self.app.update_idletasks()
        bbox = self.app.rule_listbox.bbox(index)
        self.assertIsNotNone(bbox, f"rule row {index} is not visible")
        return bbox[1] + max(1, bbox[3] // 2)

    def _click(self, index: int) -> None:
        self.app._on_rule_click(SimpleNamespace(y=self._y(index)))
        self.app.update_idletasks()

    def _shift_click(self, index: int) -> None:
        self.app._on_rule_shift_click(SimpleNamespace(y=self._y(index)))
        self.app.update_idletasks()

    def _toggle_click(self, index: int) -> None:
        self.app._on_rule_toggle_click(SimpleNamespace(y=self._y(index)))
        self.app.update_idletasks()

    def _click_empty_area(self) -> None:
        bbox = self.app.rule_listbox.bbox(len(self.app.rules) - 1)
        self.app._on_rule_click(SimpleNamespace(y=bbox[1] + bbox[3] + 12))
        self.app.update_idletasks()

    def _pump_until(self, predicate, timeout: float = 5.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self.app.update()
            if predicate():
                return True
            time.sleep(0.01)
        return False

    # --- highlight / selection --------------------------------------------

    def test_click_moves_highlight_immediately_even_when_form_edit_syncs(self) -> None:
        """Regression: a sync-triggered list rebuild reselected the old row."""
        self.app.dirty = False
        self.app.var_name.set("A edited")  # forces _sync_form_to_state to refresh

        self._click(1)

        self.assertEqual(self.app.rules[0]["name"], "A edited")
        self.assertEqual(self.app.selected_indices, [1])
        self.assertEqual(self.app.selected_index, 1)
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (1,))
        self.assertEqual(self.app.var_name.get(), "B")
        self.assertTrue(self.app.dirty)

    def test_bound_click_events_drive_highlight_and_modifiers(self) -> None:
        """Exercise the real Tk bindings, not just the handler methods."""
        self.app.update()
        self.app.rule_listbox.event_generate("<Button-1>", x=8, y=self._y(1))
        self.app.update()
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (1,))
        self.assertEqual(self.app.selected_indices, [1])

        self.app.rule_listbox.event_generate(
            "<Shift-Button-1>", x=8, y=self._y(2)
        )
        self.app.update()
        self.assertEqual(self.app.selected_indices, [1, 2])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (1, 2))

        self.app.rule_listbox.event_generate(
            "<Command-Button-1>", x=8, y=self._y(1)
        )
        self.app.update()
        self.assertEqual(self.app.selected_indices, [2])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (2,))

        with patch.object(tk.Menu, "tk_popup") as popup:
            self.app.rule_listbox.event_generate("<Button-2>", x=8, y=self._y(2))
            self.app.update()
        popup.assert_called_once()
        self.assertEqual(self.app.selected_indices, [2])

    def test_clicking_same_row_and_other_rows_keeps_highlight_in_sync(self) -> None:
        self._click(2)
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (2,))
        # Clicking the already-selected row must still leave its highlight on.
        self._click(2)
        self.assertEqual(self.app.selected_indices, [2])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (2,))
        self._click(0)
        self.assertEqual(self.app.selected_indices, [0])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (0,))

    def test_shift_and_command_click_select_multiple_and_update_button_labels(self) -> None:
        self.assertEqual(self.app.btn_sim.cget("text"), "선택된 1개의 시뮬레이션")
        self.assertEqual(self.app.btn_run.cget("text"), "선택된 1개의 실제 실행")

        self._click(0)
        self._shift_click(2)
        self.assertEqual(self.app.selected_indices, [0, 1, 2])
        self.assertEqual(self.app.selection_anchor, 0)
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (0, 1, 2))
        self.assertEqual(self.app.btn_sim.cget("text"), "선택된 3개의 시뮬레이션")
        self.assertEqual(self.app.btn_run.cget("text"), "선택된 3개의 실제 실행")

        self._toggle_click(1)
        self.assertEqual(self.app.selected_indices, [0, 2])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (0, 2))
        self.assertEqual(self.app.btn_sim.cget("text"), "선택된 2개의 시뮬레이션")

        self._toggle_click(0)
        self._toggle_click(2)
        self.assertEqual(self.app.selected_indices, [])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), ())
        self.assertEqual(self.app.btn_sim.cget("text"), "전체 시뮬레이션")
        self.assertEqual(self.app.btn_run.cget("text"), "전체 실제 실행")
        self.assertEqual(self.app.var_name.get(), "")
        self.assertEqual(str(self.app.btn_duplicate.cget("state")), "disabled")

    def test_clicking_empty_area_clears_selection_and_restores_whole_config_scope(self) -> None:
        self._click(1)
        self.assertTrue(self.app.selected_indices)
        self._click_empty_area()
        self.assertEqual(self.app.selected_indices, [])
        self.assertIsNone(self.app.selected_index)
        self.assertEqual(self.app.btn_sim.cget("text"), "전체 시뮬레이션")
        self.assertEqual(self.app.btn_run.cget("text"), "전체 실제 실행")

    def test_invalid_form_yaml_blocks_selection_change_and_keeps_highlight(self) -> None:
        self._click(0)
        self.app.txt_filters.delete("1.0", tk.END)
        self.app.txt_filters.insert("1.0", "- {broken: [yaml")
        self._click(1)
        self.assertEqual(self.app.selected_indices, [0])
        self.assertEqual(self.app.selected_index, 0)
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (0,))
        self.assertIn("YAML", self.app.console_text.get("1.0", "end"))

    # --- context menu ------------------------------------------------------

    def _menu_labels(self, menu: tk.Menu, *, commands_only: bool = True) -> list[str]:
        labels = []
        for i in range(menu.index("end") + 1):
            kind = menu.type(i)
            if commands_only and kind != "command":
                continue
            labels.append(menu.entrycget(i, "label"))
        return labels

    def test_context_menu_single_vs_multi_entries(self) -> None:
        self._click(1)
        menu = self.app._build_rule_context_menu(1)
        labels = self._menu_labels(menu)
        self.assertIn("이 규칙만 검사", labels)
        self.assertIn("이 규칙만 시뮬레이션", labels)
        self.assertIn("이 규칙만 실행…", labels)
        self.assertIn("이름 변경…", labels)
        self.assertIn("복제", labels)
        self.assertIn("비활성화", labels)
        self.assertIn("삭제…", labels)
        menu.destroy()

        self._click(0)
        self._shift_click(2)
        menu = self.app._build_rule_context_menu(2)
        labels = self._menu_labels(menu)
        self.assertIn("선택한 3개 복제", labels)
        self.assertIn("모두 비활성화", labels)
        self.assertIn("선택한 3개 삭제…", labels)
        self.assertNotIn("모두 활성화", labels)  # all enabled -> only disable
        rename_index = next(
            i for i in range(menu.index("end") + 1)
            if menu.type(i) == "command" and menu.entrycget(i, "label") == "이름 변경…"
        )
        self.assertEqual(str(menu.entrycget(rename_index, "state")), "disabled")
        menu.destroy()

    def test_right_click_outside_selection_collapses_and_inside_preserves(self) -> None:
        self._click(0)
        self._toggle_click(2)
        # Right-click inside the multi-selection keeps it.
        current = self.app._selection_state()
        from organize_gui.rule_selection import right_click

        preserved = right_click(current, 2, len(self.app.rules))
        self.assertEqual(preserved.selected, (0, 2))

    # --- selection-aware Simulate / Run -----------------------------------

    def _select_0_and_2(self) -> None:
        self._click(0)
        self._toggle_click(2)
        self.assertEqual(self.app.selected_indices, [0, 2])

    def test_simulate_selected_runs_only_selected_snapshot_without_saving(self) -> None:
        self._select_0_and_2()
        self.app.dirty = False
        original_file = self.cfg.read_text(encoding="utf-8")
        fake = MagicMock(
            return_value=CommandResult(True, 0, "SIM OK", "", ["organize", "sim", "--stdin"])
        )
        with patch.object(self.gui, "run_organize_command", fake):
            self.app._run_organize("sim")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))

        fake.assert_called_once()
        args, kwargs = fake.call_args
        self.assertEqual(args, ("sim",))
        self.assertEqual(set(kwargs), {"config_text", "cancel"})
        self.assertIsInstance(kwargs["cancel"], threading.Event)
        payload = yaml.safe_load(kwargs["config_text"])
        self.assertEqual([r["name"] for r in payload["rules"]], ["A", "C"])
        self.assertEqual(payload["settings"], {"dry_run": True})
        self.assertEqual(self.cfg.read_text(encoding="utf-8"), original_file)
        self.assertFalse(self.app.dirty)
        self.assertIn("선택된 2개 규칙", self.app.console_title_var.get())
        self.assertEqual(str(self.app.btn_sim.cget("state")), "normal")

    def test_run_selected_confirms_with_names_and_uses_snapshot(self) -> None:
        self._select_0_and_2()
        # Dirty state must not trigger an implicit save for a selected run.
        self.app.dirty = True
        original_file = self.cfg.read_text(encoding="utf-8")
        fake = MagicMock(
            return_value=CommandResult(True, 0, "RAN", "", ["organize", "run", "--stdin"])
        )
        ask = MagicMock(return_value=True)
        with (
            patch.object(self.gui, "run_organize_command", fake),
            patch.object(self.gui.messagebox, "askyesno", ask),
        ):
            self.app._run_organize("run")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))

        ask.assert_called_once()
        title, body = ask.call_args.args
        self.assertEqual(title, "선택 규칙 실제 실행")
        self.assertIn("2개", body)
        self.assertIn("• A", body)
        self.assertIn("• C", body)
        self.assertNotIn("• B", body)
        self.assertIn("저장하지 않은", body)
        self.assertEqual(self.cfg.read_text(encoding="utf-8"), original_file)
        self.assertTrue(self.app.dirty)
        args, kwargs = fake.call_args
        self.assertEqual(args, ("run",))
        self.assertEqual(
            [r["name"] for r in yaml.safe_load(kwargs["config_text"])["rules"]], ["A", "C"]
        )
        self.assertIn("선택된 2개 규칙", self.app.console_title_var.get())
        self.assertEqual(str(self.app.btn_run.cget("state")), "normal")

    def test_whole_config_run_when_nothing_is_selected(self) -> None:
        self._click_empty_area()
        self.app.dirty = False
        fake = MagicMock(
            return_value=CommandResult(True, 0, "OK", "", ["organize", "sim", "config.yaml"])
        )
        with patch.object(self.gui, "run_organize_command", fake):
            self.app._run_organize("sim")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        fake.assert_called_once_with("sim", self.cfg, cancel=ANY)
        self.assertIsInstance(fake.call_args.kwargs["cancel"], threading.Event)

    def test_context_single_rule_check_and_sim_use_only_that_rule(self) -> None:
        fake = MagicMock(
            return_value=CommandResult(True, 0, "OK", "", ["organize", "sim", "--stdin"])
        )
        with patch.object(self.gui, "run_organize_command", fake):
            self.app._run_organize_rules("sim", [1])
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        args, kwargs = fake.call_args
        self.assertEqual(args, ("sim",))
        self.assertEqual(
            [r["name"] for r in yaml.safe_load(kwargs["config_text"])["rules"]], ["B"]
        )
        self.assertIn("규칙 'B'", self.app.console_title_var.get())

    # --- batch edits / rename ---------------------------------------------

    def test_batch_duplicate_toggle_move_and_delete(self) -> None:
        self._select_0_and_2()
        self.app._duplicate_rule()
        self.assertEqual(
            [r["name"] for r in self.app.rules],
            ["A", "A (copy)", "B", "C", "C (copy)", "D"],
        )
        self.assertEqual(self.app.selected_indices, [1, 4])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (1, 4))
        self.assertTrue(self.app.dirty)

        # All selected are enabled -> bulk toggle disables all.
        self.app._toggle_enabled()
        self.assertFalse(self.app.rules[1]["enabled"])
        self.assertFalse(self.app.rules[4]["enabled"])
        self.assertTrue(self.app.rules[0]["enabled"])
        # Mixed selection -> enables all selected.
        self._click(1)
        self._toggle_click(2)  # B is still enabled
        self.app._toggle_enabled()
        self.assertTrue(self.app.rules[1]["enabled"])
        self.assertTrue(self.app.rules[2]["enabled"])

        self._click(0)
        self.app._move_rule(1)
        self.assertEqual(
            [r["name"] for r in self.app.rules],
            ["A (copy)", "A", "B", "C", "C (copy)", "D"],
        )
        self.assertEqual(self.app.selected_indices, [1])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (1,))

        self._click(0)
        self._toggle_click(4)
        ask = MagicMock(return_value=True)
        with patch.object(self.gui.messagebox, "askyesno", ask):
            self.app._delete_rule()
        ask.assert_called_once()
        self.assertIn("2개", ask.call_args.args[1])
        self.assertEqual([r["name"] for r in self.app.rules], ["A", "B", "C", "D"])
        self.assertEqual(self.app.selected_indices, [0])
        self.assertEqual(tuple(self.app.rule_listbox.curselection()), (0,))

    def test_rename_rule(self) -> None:
        self._click(1)
        with patch.object(self.gui.simpledialog, "askstring", return_value="  B renamed  "):
            self.app._rename_rule(1)
        self.assertEqual(self.app.rules[1]["name"], "B renamed")
        self.assertEqual(self.app.var_name.get(), "B renamed")
        self.assertIn("B renamed", self.app.rule_listbox.get(1))
        self.assertTrue(self.app.dirty)

        with patch.object(self.gui.simpledialog, "askstring", return_value="   "):
            self.app._rename_rule(1)
        self.assertEqual(self.app.rules[1]["name"], "B renamed")


if __name__ == "__main__":
    unittest.main()
