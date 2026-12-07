"""Unit tests for organize_gui config management."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from organize_gui.config import load_config, normalize_rule, save_config


class TestConfig(unittest.TestCase):
    def test_load_missing_returns_default_and_save_creates_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.yaml"
            data, existed = load_config(cfg)
            self.assertFalse(existed)
            self.assertEqual(len(data["rules"]), 1)

            backup1 = save_config(cfg, data)
            self.assertIsNone(backup1)
            self.assertTrue(cfg.exists())

            data["rules"].append(
                {
                    "name": "Clean Screenshots",
                    "enabled": False,
                    "locations": ["~/Desktop"],
                    "filters": [{"filename": {"startswith": "Screenshot"}}],
                    "actions": [{"trash": True}],
                }
            )
            backup2 = save_config(cfg, data)
            self.assertIsNotNone(backup2)
            self.assertTrue(backup2.exists())

            reloaded, existed2 = load_config(cfg)
            self.assertTrue(existed2)
            self.assertEqual(len(reloaded["rules"]), 2)
            self.assertEqual(reloaded["rules"][1]["name"], "Clean Screenshots")
            self.assertFalse(reloaded["rules"][1]["enabled"])

    def test_normalize_rule_handles_legacy_folders_key(self) -> None:
        rule = normalize_rule({"folders": "~/Downloads"})
        self.assertEqual(rule["locations"], ["~/Downloads"])
        self.assertTrue(rule["enabled"])
        self.assertEqual(rule["filters"], [])
        self.assertEqual(rule["actions"], [])
        # The deprecated key must not survive normalization: it is an invalid
        # organize v3 key that organize_gui's own harness rejects.
        self.assertNotIn("folders", rule)

    def test_subprocess_env_strips_python_vars(self) -> None:
        """The .app launcher sets PYTHONHOME/PYTHONPATH for organize_gui's own interpreter.

        Subprocesses (uv-installed `organize` runs its own Python) must NOT
        inherit them: a 3.14 PYTHONHOME crashes a 3.12 interpreter at startup
        (ModuleNotFoundError: No module named 'encodings').
        """
        from organize_gui.config import subprocess_env

        base = {
            "PATH": "/usr/bin:/bin",
            "HOME": "/Users/example",
            "PYTHONHOME": "/Library/Frameworks/Python.framework/Versions/3.14",
            "PYTHONPATH": "/Applications/otui.app/Contents/Resources/app",
            "PYTHONSTARTUP": "whatever.py",
        }
        clean = subprocess_env(base)
        for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP"):
            self.assertNotIn(key, clean)
        self.assertEqual(clean["PATH"], "/usr/bin:/bin")
        self.assertEqual(clean["HOME"], "/Users/example")
        # The input dict must not be mutated.
        self.assertIn("PYTHONHOME", base)


if __name__ == "__main__":
    unittest.main()
