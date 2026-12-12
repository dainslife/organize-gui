"""GUI background-job tests. Skipped where Tk or a display is unavailable."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import tkinter as tk
except ImportError:  # pragma: no cover - e.g. Python built without Tk
    tk = None  # type: ignore[assignment]


def _make_app(home: Path):
    from organize_gui import gui

    with patch.dict(os.environ, {"HOME": str(home)}), \
         patch.object(gui.messagebox, "showerror"), patch.object(gui.messagebox, "showwarning"):
        return gui, gui.OrganizeGUI(config_path=home / "config.yaml")


@unittest.skipIf(tk is None, "tkinter not available")
class BackgroundJobTest(unittest.TestCase):
    def setUp(self) -> None:
        try:
            probe = tk.Tk()
            probe.destroy()
        except tk.TclError as exc:
            self.skipTest(f"no display: {exc}")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.gui, self.app = _make_app(Path(self._tmp.name))
        self.addCleanup(self.app.destroy)

    def _pump_until(self, predicate, timeout: float = 5.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self.app.update()
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def test_result_is_delivered_on_tk_thread(self) -> None:
        got = []
        self.app._run_in_background(lambda: 42, lambda value, err: got.append((value, err)))
        self.assertTrue(self._pump_until(lambda: got))
        self.assertEqual(got, [(42, None)])

    def test_job_exception_still_reports_back(self) -> None:
        got = []

        def boom():
            raise RuntimeError("engine exploded")

        self.app._run_in_background(boom, lambda value, err: got.append(err))
        self.assertTrue(self._pump_until(lambda: got))
        self.assertIsInstance(got[0], RuntimeError)

    def test_organize_run_failure_re_enables_buttons(self) -> None:
        self.app.dirty = False
        with patch.object(self.gui, "run_organize_command", side_effect=OSError("gone")):
            self.app._run_organize("check")
            self.assertTrue(self._pump_until(lambda: not self.app._running_cmd))
        self.assertEqual(str(self.app.btn_check.cget("state")), "normal")
        self.assertIn("gone", self.app.console_text.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
