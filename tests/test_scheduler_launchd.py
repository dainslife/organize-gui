"""Unit tests for the macOS launchd scheduler."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from organize_gui.scheduler_launchd import (
    LaunchdSchedule,
    build_launchd_plist,
    extract_rule_locations,
    install_launchd_schedule,
    load_launchd_schedule,
    uninstall_launchd_schedule,
    write_plist_atomic,
)


class TestLaunchdScheduler(unittest.TestCase):
    def test_build_plist_all_four_modes(self) -> None:
        cfg = Path("/tmp/config.yaml")
        bin_path = "/opt/homebrew/bin/organize"

        p_int = build_launchd_plist(LaunchdSchedule(mode="interval", interval_minutes=30), cfg, bin_path)
        self.assertEqual(p_int["StartInterval"], 1800)
        self.assertEqual(p_int["ProgramArguments"][:2], [bin_path, "run"])

        p_day = build_launchd_plist(LaunchdSchedule(mode="daily", hour=9, minute=15), cfg, bin_path)
        self.assertEqual(p_day["StartCalendarInterval"], {"Hour": 9, "Minute": 15})

        p_wk = build_launchd_plist(LaunchdSchedule(mode="weekly", weekday=0, hour=22, minute=0), cfg, bin_path)
        self.assertEqual(p_wk["StartCalendarInterval"], {"Weekday": 0, "Hour": 22, "Minute": 0})

        p_watch = build_launchd_plist(
            LaunchdSchedule(mode="watch", watch_paths=["~/Downloads", "~/Downloads", "~/Desktop"]),
            cfg,
            bin_path,
        )
        self.assertEqual(len(p_watch["WatchPaths"]), 2)
        self.assertEqual(p_watch["ThrottleInterval"], 10)

    def test_plist_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plist_path = Path(tmp) / "dev.otui.organize.plist"
            sched = LaunchdSchedule(enabled=True, mode="weekly", weekday=3, hour=8, minute=30, run_at_load=True)
            payload = build_launchd_plist(sched, Path(tmp) / "config.yaml", "/opt/homebrew/bin/organize")
            write_plist_atomic(plist_path, payload)

            loaded = load_launchd_schedule(plist_path)
            self.assertTrue(loaded.enabled)
            self.assertEqual(loaded.mode, "weekly")
            self.assertEqual(loaded.weekday, 3)
            self.assertEqual(loaded.hour, 8)
            self.assertEqual(loaded.minute, 30)
            self.assertTrue(loaded.run_at_load)

    def test_extract_rule_locations_skips_disabled(self) -> None:
        data = {
            "rules": [
                {"name": "A", "enabled": True, "locations": ["~/Downloads", "~/Desktop"]},
                {"name": "B", "enabled": False, "locations": ["~/Documents"]},
                {"name": "C", "enabled": True, "locations": ["~/Downloads"]},
            ]
        }
        self.assertEqual(extract_rule_locations(data), ["~/Downloads", "~/Desktop"])

    def test_install_and_uninstall_mocked_launchctl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plist_path = Path(tmp) / "dev.otui.organize.plist"
            cfg_path = Path(tmp) / "config.yaml"
            ok_proc = MagicMock(returncode=0, stdout="", stderr="")
            with (
                patch("organize_gui.scheduler_launchd.find_organize_binary", return_value="/opt/homebrew/bin/organize"),
                patch("organize_gui.scheduler_launchd.subprocess.run", return_value=ok_proc),
            ):
                res = install_launchd_schedule(
                    LaunchdSchedule(enabled=True, mode="interval", interval_minutes=15),
                    cfg_path,
                    plist_path=plist_path,
                )
                self.assertTrue(res.ok)
                self.assertTrue(plist_path.exists())

                res2 = uninstall_launchd_schedule(plist_path=plist_path)
                self.assertTrue(res2.ok)
                self.assertFalse(plist_path.exists())


if __name__ == "__main__":
    unittest.main()
