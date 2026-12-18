"""Tests for the shared atomic-write helper."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from organize_gui.fsutil import atomic_write_bytes, atomic_write_text


class AtomicWriteTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_creates_parents_and_writes(self) -> None:
        target = self.base / "a" / "b" / "file.txt"
        atomic_write_text(target, "안녕")
        self.assertEqual(target.read_text(encoding="utf-8"), "안녕")
        self.assertEqual([p.name for p in target.parent.iterdir()], ["file.txt"])

    def test_secret_mode_is_applied(self) -> None:
        target = self.base / "secret.json"
        atomic_write_text(target, "{}", mode=0o600)
        self.assertEqual(stat.S_IMODE(os.stat(target).st_mode), 0o600)

    def test_failed_replace_keeps_original_and_cleans_tmp(self) -> None:
        target = self.base / "keep.txt"
        target.write_text("original", encoding="utf-8")
        with patch("organize_gui.fsutil.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                atomic_write_bytes(target, b"new")
        self.assertEqual(target.read_text(encoding="utf-8"), "original")
        self.assertEqual([p.name for p in self.base.iterdir()], ["keep.txt"])


if __name__ == "__main__":
    unittest.main()
