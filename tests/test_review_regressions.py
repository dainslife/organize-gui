"""Regression tests for the 2026-12 code review fixes.

Each test pins one bug that was reproduced against 0.10.1:

* closing the window lost form edits that had not left their text box yet,
* a cancelled "Save As" left the app pointing at a file that was never written,
* ``organize sim/run`` were killed after 120 s and could not be stopped,
* temp files reused a leftover ``.tmp`` (and its permissions),
* OpenRouter requests identified as the upstream project,
* local-parser English keywords matched inside other words.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None  # type: ignore[assignment]

from organize_gui.config import CommandResult
from organize_gui.engine import EngineInfo, EngineResolution, EngineSource
from organize_gui.i18n import tr


def _tk_available() -> bool:
    if tk is None:
        return False
    try:
        probe = tk.Tk()
        probe.destroy()
        return True
    except tk.TclError:
        return False


# --- backend ------------------------------------------------------------------


class RunnerCancelAndTimeoutTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.script = self.dir / "organize"
        # Prints a line, then "works" for a long time like a big real run.
        self.script.write_text(
            "#!/bin/sh\necho started\nexec sleep 30\n", encoding="utf-8"
        )
        self.script.chmod(0o755)
        self.cfg = self.dir / "config.yaml"
        self.cfg.write_text("rules: []\n", encoding="utf-8")

    def _run(self, action: str, **kwargs) -> CommandResult:
        from organize_gui.config import run_organize_command

        with patch("organize_gui.config.find_organize_binary", return_value=str(self.script)):
            return run_organize_command(action, self.cfg, **kwargs)

    def test_sim_and_run_have_no_time_limit_but_check_does(self) -> None:
        from organize_gui.config import COMMAND_TIMEOUTS

        self.assertIsNone(COMMAND_TIMEOUTS["sim"])
        self.assertIsNone(COMMAND_TIMEOUTS["run"])
        self.assertIsNotNone(COMMAND_TIMEOUTS["check"])

    def test_cancel_stops_a_long_run_and_keeps_partial_output(self) -> None:
        cancel = threading.Event()
        threading.Timer(0.5, cancel.set).start()
        started = time.monotonic()
        result = self._run("run", cancel=cancel)
        self.assertLess(time.monotonic() - started, 10)
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "cancelled")
        self.assertIn("started", result.stdout)

    def test_check_timeout_is_reported_with_code(self) -> None:
        with patch.dict("organize_gui.config.COMMAND_TIMEOUTS", {"check": 0.5}):
            result = self._run("check")
        self.assertEqual(result.error_code, "timeout")
        self.assertEqual(result.returncode, 124)

    def test_missing_engine_has_code(self) -> None:
        from organize_gui.config import run_organize_command

        with patch("organize_gui.config.find_organize_binary", return_value=None):
            result = run_organize_command("sim", self.cfg)
        self.assertEqual(result.error_code, "engine_not_found")


class AtomicWriteHardeningTest(unittest.TestCase):
    def test_leftover_world_readable_tmp_cannot_leak_secret_mode(self) -> None:
        from organize_gui.fsutil import atomic_write_text

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "settings.json"
            stale = target.with_name("settings.json.tmp")
            stale.write_text("old", encoding="utf-8")
            stale.chmod(0o644)
            old_umask = os.umask(0)
            try:
                atomic_write_text(target, '{"api_key": "x"}', mode=0o600)
            finally:
                os.umask(old_umask)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            # Only the target and the untouched stale file remain.
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["settings.json", "settings.json.tmp"])


class EnginePinTest(unittest.TestCase):
    def tearDown(self) -> None:
        from organize_gui.engine import pin_active_engine

        pin_active_engine(None)

    def test_pinned_engine_is_reused_without_probing(self) -> None:
        from organize_gui.config import find_organize_binary
        from organize_gui.engine import pin_active_engine

        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "organize"
            binary.write_text("#!/bin/sh\n", encoding="utf-8")
            pin_active_engine(EngineInfo(binary, EngineSource.CUSTOM, version="3.4.0"))
            with patch("organize_gui.engine.resolve_engine") as resolve:
                self.assertEqual(find_organize_binary(), str(binary))
            resolve.assert_not_called()

    def test_pinned_engine_that_disappeared_is_resolved_again(self) -> None:
        from organize_gui.config import find_organize_binary
        from organize_gui.engine import pin_active_engine

        pin_active_engine(EngineInfo(Path("/nonexistent/organize"), version="3.4.0"))
        fresh = EngineInfo(Path("/tmp/fresh/organize"), version="3.4.0")
        with patch(
            "organize_gui.engine.resolve_engine", return_value=EngineResolution(engine=fresh)
        ):
            self.assertEqual(find_organize_binary(), "/tmp/fresh/organize")


class HarnessVerifyCacheTest(unittest.TestCase):
    def test_unchanged_package_is_hashed_once_and_tampering_is_still_caught(self) -> None:
        import organize_harness

        from organize_gui import harness_runtime as hr

        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "organize_harness"
            shutil.copytree(
                Path(organize_harness.__file__).resolve().parent,
                pkg,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
            real_digest = hr.compute_harness_digest
            with patch.object(hr, "compute_harness_digest", side_effect=real_digest) as digest:
                for _ in range(5):
                    hr.verify_builtin_harness(package_dir=pkg)
                self.assertEqual(digest.call_count, 1)
                with (pkg / "__init__.py").open("a", encoding="utf-8") as fp:
                    fp.write("\n# tampered\n")
                with self.assertRaises(hr.HarnessIntegrityError):
                    hr.verify_builtin_harness(package_dir=pkg)


class SchedulerCodesTest(unittest.TestCase):
    def test_results_carry_codes_and_logs_take_translated_headings(self) -> None:
        from organize_gui import scheduler_launchd as sl

        with patch.object(sl, "_launchctl"):
            with tempfile.TemporaryDirectory() as tmp:
                res = sl.uninstall_launchd_schedule(plist_path=Path(tmp) / "x.plist")
        self.assertEqual(res.code, "uninstalled")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.log"
            out.write_text("moved a.pdf\n", encoding="utf-8")
            with patch.object(sl, "LOG_STDOUT_PATH", out), patch.object(
                sl, "LOG_STDERR_PATH", Path(tmp) / "none.log"
            ):
                text = sl.read_schedule_logs(stdout_title="Standard output")
                self.assertIn("=== Standard output ===", text)
            with patch.object(sl, "LOG_STDOUT_PATH", Path(tmp) / "a"), patch.object(
                sl, "LOG_STDERR_PATH", Path(tmp) / "b"
            ):
                self.assertEqual(sl.read_schedule_logs(empty="nothing"), "nothing")


class LlmAndParserTest(unittest.TestCase):
    def test_openrouter_identifies_this_app_not_upstream(self) -> None:
        from organize_gui import nl_parser

        captured = {}

        def fake_post(url, headers, payload):
            captured.update(headers)
            return {"choices": [{"message": {"content": "x"}}]}

        settings = nl_parser.LLMSettings(provider="openrouter", api_key="k", model="m")
        with patch.object(nl_parser, "_http_post_json", side_effect=fake_post):
            nl_parser._call_llm_provider(settings, [{"role": "user", "content": "hi"}])
        self.assertEqual(captured["HTTP-Referer"], "https://github.com/dainslife/organize-gui")
        self.assertNotIn("tfeldmann", json.dumps(captured))

    def test_anthropic_defaults_are_current_models(self) -> None:
        from organize_gui.nl_parser import DEFAULT_MODELS, PROVIDER_CATALOG

        self.assertFalse(
            any("claude-3" in m for m in PROVIDER_CATALOG["anthropic"]["models"])
        )
        self.assertEqual(DEFAULT_MODELS["anthropic"], "claude-haiku-5-5")

    def test_ascii_keywords_need_whole_words(self) -> None:
        from organize_gui.nl_parser import _has_keyword

        self.assertFalse(_has_keyword("move pdfs from the stage folder", ("tag",)))
        self.assertFalse(_has_keyword("resort pdf files", ("sort",)))
        self.assertTrue(_has_keyword("tag them 'work'", ("tag",)))
        self.assertTrue(_has_keyword("tagged pdfs", ("tag",)))
        self.assertTrue(_has_keyword("스크린샷을 정리", ("스크린샷",)))


# --- GUI ------------------------------------------------------------------------


@unittest.skipUnless(_tk_available(), "Tk display not available")
class GuiReviewRegressionTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        self.cfg = self.home / "config.yaml"
        self.cfg.write_text(
            yaml.safe_dump(
                {
                    "rules": [
                        {
                            "name": "A",
                            "enabled": True,
                            "locations": ["~/Downloads"],
                            "filters": [{"extension": "pdf"}],
                            "actions": [{"echo": "hi"}],
                        }
                    ]
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )
        from organize_gui import gui

        self.gui = gui
        for name in ("showerror", "showwarning", "showinfo"):
            patcher = patch.object(gui.messagebox, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        for target, value in (
            ("organize_gui.gui.resolve_engine", EngineResolution(engine=None)),
            ("organize_gui.ui.schedule_dialog.is_launchd_loaded", False),
            ("organize_gui.ui.guard.is_launchd_loaded", False),
        ):
            patcher = patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        with patch.dict(os.environ, {"HOME": str(self.home)}):
            self.app = gui.OrganizeGUI(config_path=self.cfg)
        self.addCleanup(self._destroy)
        self.app.lang = "ko"
        self.app.notebook.select(0)
        self.app.update_idletasks()

    def _destroy(self) -> None:
        try:
            self.app.destroy()
        except tk.TclError:
            pass

    def _type_actions(self, text: str) -> None:
        # Simulates typing without the text box ever losing focus.
        self.app.txt_actions.delete("1.0", tk.END)
        self.app.txt_actions.insert("1.0", text)

    def _pump_until(self, predicate, timeout: float = 10.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self.app.update()
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def test_close_with_unsynced_form_edit_asks_to_save(self) -> None:
        self.assertFalse(self.app.dirty)
        self._type_actions("- echo: EDITED\n")
        ask = MagicMock(return_value=None)  # "Cancel" in the quit prompt
        with patch.object(self.gui.messagebox, "askyesnocancel", ask):
            self.app._on_close()
        ask.assert_called_once()
        self.assertTrue(self.app.dirty)
        self.assertEqual(self.app.rules[0]["actions"], [{"echo": "EDITED"}])

    def test_close_with_invalid_form_yaml_asks_before_discarding(self) -> None:
        self._type_actions("- echo: [unclosed\n")
        ask = MagicMock(return_value=False)
        destroy = MagicMock()
        with patch.object(self.gui.messagebox, "askyesno", ask), patch.object(
            self.app, "destroy", destroy
        ):
            self.app._on_close()
        ask.assert_called_once()
        self.assertEqual(ask.call_args.args[0], tr("ko", "quit_invalid_form_title"))
        destroy.assert_not_called()

    def test_check_uses_unsynced_form_edit_not_stale_file(self) -> None:
        self._type_actions("- echo: NEW\n")
        fake = MagicMock(return_value=CommandResult(True, 0, "ok", "", ["organize"]))
        with patch.object(self.gui, "run_organize_command", fake):
            self.app._run_organize("check")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        fake.assert_called_once()
        saved = yaml.safe_load(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(saved["rules"][0]["actions"], [{"echo": "NEW"}])

    def test_cancelled_save_as_keeps_previous_path(self) -> None:
        self._type_actions("- delete\n")
        other = self.home / "other.yaml"
        ask = MagicMock(return_value=False)  # cancel the fat-finger guard
        with patch.object(
            self.gui.filedialog, "asksaveasfilename", return_value=str(other)
        ), patch.object(self.gui.messagebox, "askyesno", ask):
            self.app._save_as_dialog()
        self.assertEqual(self.app.config_path, self.cfg)
        self.assertFalse(other.exists())
        self.assertIn(str(self.cfg), self.app.path_var.get())

    def test_successful_save_as_switches_path_and_header(self) -> None:
        other = self.home / "other.yaml"
        with patch.object(self.gui.filedialog, "asksaveasfilename", return_value=str(other)):
            self.app._save_as_dialog()
        self.assertEqual(self.app.config_path, other)
        self.assertTrue(other.exists())
        self.assertIn("other.yaml", self.app.path_var.get())

    def test_stop_button_cancels_a_running_job(self) -> None:
        seen: dict[str, threading.Event] = {}

        def slow(action, *args, cancel=None, **kwargs):
            seen["cancel"] = cancel
            cancel.wait(10)
            return CommandResult(False, -15, "moved 1 file", "", ["organize", action], "cancelled")

        self.assertEqual(str(self.app.btn_stop.cget("state")), "disabled")
        with patch.object(self.gui, "run_organize_command", side_effect=slow):
            self.app._clear_rule_selection()
            self.app._run_organize("sim")
            self.assertTrue(self._pump_until(lambda: "cancel" in seen))
            self.assertEqual(str(self.app.btn_stop.cget("state")), "normal")
            self.app._stop_organize()
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        self.assertTrue(seen["cancel"].is_set())
        self.assertEqual(str(self.app.btn_stop.cget("state")), "disabled")
        self.assertIn(tr("ko", "status_cancelled"), self.app.console_title_var.get())
        console = self.app.console_text.get("1.0", tk.END)
        self.assertIn("moved 1 file", console)
        self.assertIn(tr("ko", "cmd_err_cancelled"), console)

    def test_save_warning_mentions_active_schedule_and_stays_three_steps(self) -> None:
        self._type_actions("- delete\n")
        ask = MagicMock(return_value=True)
        from organize_gui.ui import guard

        with patch.object(guard, "is_launchd_loaded", return_value=True), patch.object(
            self.gui.messagebox, "askyesno", ask
        ):
            self.assertTrue(self.app._save())
        self.assertEqual(ask.call_count, 3)
        for call in ask.call_args_list:
            self.assertIn(tr("ko", "danger_schedule_note"), call.args[1])

    def test_backend_messages_follow_ui_language(self) -> None:
        self.app.lang = "en"
        result = CommandResult(False, 127, "", "한국어", ["organize"], "engine_not_found")
        self.assertEqual(self.app._command_output(result), tr("en", "cmd_err_engine_not_found"))
        from organize_gui.scheduler_launchd import ScheduleActionResult

        msg = self.app._schedule_message(ScheduleActionResult(True, "한국어", "uninstalled"))
        self.assertEqual(msg, tr("en", "sched_res_uninstalled"))

    def test_recipes_follow_ui_language(self) -> None:
        from organize_gui.ui.recipes import RECIPE_COUNT, recipe_rule

        self.app._apply_language("en")
        labels = [b.cget("text") for b in self.app.recipe_buttons]
        self.assertEqual(len(labels), RECIPE_COUNT)
        self.assertTrue(all(label.isascii() for label in labels), labels)
        before = len(self.app.rules)
        self.app.recipe_buttons[0].invoke()
        self.assertEqual(len(self.app.rules), before + 1)
        self.assertEqual(self.app.rules[-1]["name"], recipe_rule("en", 0)["name"])
        self.assertEqual(recipe_rule("ko", 1)["actions"], recipe_rule("ja", 1)["actions"])

    def test_dangerous_rule_is_marked_in_list_until_approved(self) -> None:
        self.assertEqual(self.app.danger_hint_var.get(), "")
        self.assertNotIn("⚠", self.app.rule_listbox.get(0))
        self.app.rules[0]["actions"] = ["delete"]
        self.app._refresh_rule_list()
        self.assertIn("⚠", self.app.rule_listbox.get(0))
        self.assertEqual(self.app.danger_hint_var.get(), tr("ko", "danger_marker_hint"))
        from organize_gui.fatfinger import approve_rule

        approve_rule(self.app.rules[0], self.app.approvals)
        self.app._refresh_rule_list()
        self.assertNotIn("⚠", self.app.rule_listbox.get(0))
        self.assertIn(tr("ko", "approved_tag"), self.app.rule_listbox.get(0))

    def test_command_period_stops_running_job(self) -> None:
        self.app._cancel_event = threading.Event()
        self.app._shortcut(self.app._stop_organize)
        self.assertTrue(self.app._cancel_event.is_set())
        self.app._cancel_event = None


if __name__ == "__main__":
    unittest.main()
