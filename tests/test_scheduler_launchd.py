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

    def test_program_arguments_are_absolute_for_launchd(self) -> None:
        """launchd runs with a minimal PATH, so the engine must be absolute."""
        cfg = Path("/tmp/config.yaml")
        for raw in ("organize", "~/bin/organize", "../bin/organize"):
            payload = build_launchd_plist(LaunchdSchedule(mode="interval"), cfg, raw)
            engine_arg = payload["ProgramArguments"][0]
            self.assertTrue(Path(engine_arg).is_absolute(), engine_arg)

    def test_install_without_engine_returns_friendly_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plist_path = Path(tmp) / "agent.plist"
            with patch("organize_gui.scheduler_launchd.find_organize_binary", return_value=None):
                res = install_launchd_schedule(
                    LaunchdSchedule(enabled=True),
                    Path(tmp) / "config.yaml",
                    plist_path=plist_path,
                )
            self.assertFalse(res.ok)
            self.assertIn("엔진", res.message)
            self.assertFalse(plist_path.exists())

    def test_plist_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plist_path = Path(tmp) / "dev.organizegui.organize.plist"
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
            plist_path = Path(tmp) / "dev.organizegui.organize.plist"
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


class LegacyAgentCleanupTest(unittest.TestCase):
    """Installing the renamed agent must clean up the legacy dev.otui.organize label."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.legacy_plist = self.tmp / "dev.otui.organize.plist"
        self.legacy_plist.write_text("<plist/>", encoding="utf-8")
        self.plist_path = self.tmp / "dev.organizegui.organize.plist"
        self.ok_proc = MagicMock(returncode=0, stdout="", stderr="")

    def _install(self, run_mock):
        with (
            patch("organize_gui.scheduler_launchd.find_organize_binary", return_value="/opt/homebrew/bin/organize"),
            patch("organize_gui.scheduler_launchd.subprocess.run", run_mock),
            patch("organize_gui.scheduler_launchd.LEGACY_PLIST_PATH", self.legacy_plist),
        ):
            return install_launchd_schedule(
                LaunchdSchedule(enabled=True, mode="interval", interval_minutes=15),
                self.tmp / "config.yaml",
                plist_path=self.plist_path,
            )

    def test_install_removes_legacy_plist(self) -> None:
        res = self._install(MagicMock(return_value=self.ok_proc))
        self.assertTrue(res.ok)
        self.assertFalse(self.legacy_plist.exists())
        self.assertTrue(self.plist_path.exists())

    def test_install_survives_legacy_bootout_failure(self) -> None:
        # First subprocess.run (legacy bootout) raises; the install itself must
        # still succeed and the legacy plist must still be deleted.
        run_mock = MagicMock(side_effect=[RuntimeError("bootout failed"), self.ok_proc, self.ok_proc])
        res = self._install(run_mock)
        self.assertTrue(res.ok)
        self.assertFalse(self.legacy_plist.exists())
        self.assertTrue(self.plist_path.exists())


if __name__ == "__main__":
    unittest.main()
