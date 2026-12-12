"""Robustness tests for launchd scheduling and shared path helpers."""

from __future__ import annotations

import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from organize_gui import scheduler_launchd as sched_mod
from organize_gui.fsutil import contract_home, read_tail
from organize_gui.scheduler_launchd import (
    LaunchdSchedule,
    install_launchd_schedule,
    is_launchd_loaded,
    load_launchd_schedule,
    uninstall_launchd_schedule,
)


class ContractHomeTest(unittest.TestCase):
    def test_contracts_only_whole_component(self) -> None:
        self.assertEqual(contract_home("/Users/me/Downloads", home="/Users/me"), "~/Downloads")
        self.assertEqual(contract_home("/Users/me", home="/Users/me"), "~")
        # Used to become "~2/Downloads".
        self.assertEqual(contract_home("/Users/me2/Downloads", home="/Users/me"), "/Users/me2/Downloads")


class LaunchctlFailureTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.plist = Path(self._tmp.name) / "agent.plist"

    def test_missing_launchctl_returns_failure_instead_of_raising(self) -> None:
        with patch.object(sched_mod, "find_organize_binary", return_value="/opt/homebrew/bin/organize"), \
             patch.object(sched_mod, "LOG_STDOUT_PATH", Path(self._tmp.name) / "logs" / "o.log"), \
             patch.object(sched_mod, "LEGACY_PLIST_PATH", Path(self._tmp.name) / "legacy.plist"), \
             patch("organize_gui.scheduler_launchd.subprocess.run", side_effect=FileNotFoundError("launchctl")):
            res = install_launchd_schedule(LaunchdSchedule(), Path("/tmp/c.yaml"), plist_path=self.plist)
            self.assertFalse(res.ok)
            self.assertIn("launchctl", res.message)
            self.assertFalse(is_launchd_loaded())
            self.assertTrue(uninstall_launchd_schedule(plist_path=self.plist).ok)

    def test_hung_launchctl_reports_timeout(self) -> None:
        with patch("organize_gui.scheduler_launchd.subprocess.run",
                   side_effect=subprocess.TimeoutExpired(cmd="launchctl", timeout=5)):
            self.assertFalse(is_launchd_loaded())

    def test_hand_edited_plist_with_bad_values_does_not_crash(self) -> None:
        with self.plist.open("wb") as fp:
            plistlib.dump({"Label": "x", "StartCalendarInterval": {"Hour": "nine"}, "RunAtLoad": True}, fp)
        loaded = load_launchd_schedule(self.plist)
        self.assertTrue(loaded.enabled)
        self.assertTrue(loaded.run_at_load)


class ReadTailTest(unittest.TestCase):
    def test_reads_only_the_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "big.log"
            log.write_text("가" * 10_000 + "END", encoding="utf-8")
            self.assertEqual(read_tail(log, 3), "END")
            self.assertTrue(read_tail(log, 50).endswith("가END"))


if __name__ == "__main__":
    unittest.main()
