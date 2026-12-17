"""Unit tests for organize_gui config management."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from organize_gui.config import load_config, normalize_rule, save_config


class MigratedConfigPathTest(unittest.TestCase):
    """One-shot migration of ~/.config/otui files into ~/.config/organize-gui."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.new_home = self.base / "new"
        self.legacy_home = self.base / "old"

    def test_returns_new_path_without_legacy(self) -> None:
        from organize_gui.config import migrated_config_path

        p = migrated_config_path(
            "settings.json", config_home=self.new_home, legacy_dir=self.legacy_home
        )
        self.assertEqual(p, self.new_home / "settings.json")
        self.assertFalse(p.exists())

    def test_copies_legacy_when_new_absent(self) -> None:
        from organize_gui.config import migrated_config_path

        self.legacy_home.mkdir(parents=True)
        legacy_file = self.legacy_home / "settings.json"
        legacy_file.write_text('{"api_key": "secret"}', encoding="utf-8")
        os.chmod(legacy_file, 0o600)

        p = migrated_config_path(
            "settings.json", config_home=self.new_home, legacy_dir=self.legacy_home
        )
        self.assertTrue(p.exists())
        self.assertEqual(p.read_text(encoding="utf-8"), '{"api_key": "secret"}')
        self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)
        # legacy original is preserved (copy, not move)
        self.assertTrue(legacy_file.exists())

    def test_does_not_overwrite_existing(self) -> None:
        from organize_gui.config import migrated_config_path

        self.legacy_home.mkdir(parents=True)
        (self.legacy_home / "settings.json").write_text("OLD", encoding="utf-8")
        self.new_home.mkdir(parents=True)
        (self.new_home / "settings.json").write_text("NEW", encoding="utf-8")

        p = migrated_config_path(
            "settings.json", config_home=self.new_home, legacy_dir=self.legacy_home
        )
        self.assertEqual(p.read_text(encoding="utf-8"), "NEW")

    def test_missing_legacy_is_noop(self) -> None:
        from organize_gui.config import migrated_config_path

        p = migrated_config_path(
            "ui.json", config_home=self.new_home, legacy_dir=self.legacy_home
        )
        self.assertEqual(p, self.new_home / "ui.json")
        self.assertFalse(self.new_home.exists())  # no dirs created when not copying

    def test_migration_failure_never_raises(self) -> None:
        """A pathological environment must not crash app startup at import time.

        config_home existing as a regular file makes mkdir(parents=True,
        exist_ok=True) raise FileExistsError; migration is best-effort, so it
        must be swallowed and the path returned regardless.
        """
        from organize_gui.config import migrated_config_path

        self.legacy_home.mkdir(parents=True)
        (self.legacy_home / "settings.json").write_text("LEGACY", encoding="utf-8")
        file_as_home = self.base / "new_home_is_a_file"
        file_as_home.write_text("not a directory", encoding="utf-8")

        p = migrated_config_path(
            "settings.json", config_home=file_as_home, legacy_dir=self.legacy_home
        )
        self.assertEqual(p, file_as_home / "settings.json")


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
            "PYTHONPATH": "/Applications/Organize GUI.app/Contents/Resources/app",
            "PYTHONSTARTUP": "whatever.py",
        }
        clean = subprocess_env(base)
        for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP"):
            self.assertNotIn(key, clean)
        self.assertEqual(clean["PATH"], "/usr/bin:/bin")
        self.assertEqual(clean["HOME"], "/Users/example")
        # The input dict must not be mutated.
        self.assertIn("PYTHONHOME", base)



class ConfigRobustnessTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_non_mapping_rule_is_reported_not_crashing(self) -> None:
        from organize_gui.config import load_config_safely

        cfg = self.base / "config.yaml"
        cfg.write_text("rules:\n  - just a string\n", encoding="utf-8")
        data, existed, err = load_config_safely(cfg)
        self.assertIsNotNone(err)
        self.assertIn("1번째", err)
        # The starter config is safe to normalize (this used to raise in the GUI).
        [normalize_rule(r) for r in data["rules"]]

    def test_broken_config_survives_two_saves(self) -> None:
        cfg = self.base / "config.yaml"
        cfg.write_text("rules: [unclosed\n", encoding="utf-8")
        save_config(cfg, {"rules": []})
        save_config(cfg, {"rules": []})
        broken = list(self.base.glob("config.yaml.broken-*.bak"))
        self.assertEqual(len(broken), 1)
        self.assertEqual(broken[0].read_text(encoding="utf-8"), "rules: [unclosed\n")

    def test_valid_config_gets_no_broken_copy(self) -> None:
        cfg = self.base / "config.yaml"
        save_config(cfg, {"rules": []})
        save_config(cfg, {"rules": []})
        self.assertEqual(list(self.base.glob("*.broken-*")), [])
        self.assertTrue((self.base / "config.yaml.bak").exists())

    def test_symlinked_config_is_written_through(self) -> None:
        real = self.base / "dotfiles" / "organize.yaml"
        real.parent.mkdir()
        real.write_text("rules: []\n", encoding="utf-8")
        link = self.base / "config.yaml"
        link.symlink_to(real)
        save_config(link, {"rules": [{"name": "x"}]})
        self.assertTrue(link.is_symlink())
        self.assertIn("name: x", real.read_text(encoding="utf-8"))

    def test_hanging_engine_does_not_block_discovery(self) -> None:
        import subprocess
        from unittest.mock import patch

        from organize_gui.config import discover_config_path

        with patch.dict(os.environ, {"ORGANIZE_CONFIG": "", "XDG_CONFIG_HOME": str(self.base)}), \
             patch("organize_gui.config.find_organize_binary", return_value="/bin/organize"), \
             patch("organize_gui.config.subprocess.run",
                   side_effect=subprocess.TimeoutExpired(cmd="organize", timeout=5)):
            path = discover_config_path(None)
        self.assertEqual(path.name, "config.yaml")


class RulesSubsetTest(unittest.TestCase):
    def test_snapshot_contains_only_selected_rules_in_config_order(self) -> None:
        import yaml

        from organize_gui.config import build_rules_config_text

        data = {
            "settings": {"dry_run": True},
            "rules": [{"name": "A"}, {"name": "B"}, {"name": "C"}],
        }
        parsed = yaml.safe_load(build_rules_config_text(data, [2, 0, 2]))
        self.assertEqual([rule["name"] for rule in parsed["rules"]], ["A", "C"])
        self.assertEqual(parsed["settings"], {"dry_run": True})
        # Snapshot is a deep copy; editing it must never touch GUI state.
        parsed["rules"][0]["name"] = "changed"
        self.assertEqual(data["rules"][0]["name"], "A")

    def test_snapshot_requires_at_least_one_valid_rule(self) -> None:
        from organize_gui.config import build_rules_config_text

        data = {"rules": [{"name": "A"}]}
        with self.assertRaises(ValueError):
            build_rules_config_text(data, [])
        with self.assertRaises(ValueError):
            build_rules_config_text(data, [5])


class RunOrganizeStdinTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.script = self.dir / "organize"
        self.script.write_text(
            "#!/bin/sh\nprintf 'ARGS:%s\\n' \"$*\"\ncat\n", encoding="utf-8"
        )
        self.script.chmod(0o755)

    def test_config_text_is_piped_with_stdin_flag(self) -> None:
        from unittest.mock import patch

        from organize_gui.config import run_organize_command

        snapshot = "rules:\n- name: Selected\n"
        with patch("organize_gui.config.find_organize_binary", return_value=str(self.script)):
            result = run_organize_command("sim", config_text=snapshot)
        self.assertTrue(result.ok, result.stderr)
        self.assertEqual(result.command, [str(self.script), "sim", "--stdin"])
        self.assertIn("ARGS:sim --stdin", result.stdout)
        self.assertIn("name: Selected", result.stdout)

    def test_file_path_invocation_is_unchanged(self) -> None:
        from unittest.mock import patch

        from organize_gui.config import run_organize_command

        cfg = self.dir / "config.yaml"
        cfg.write_text("rules: []\n", encoding="utf-8")
        with patch("organize_gui.config.find_organize_binary", return_value=str(self.script)):
            result = run_organize_command("check", cfg)
        self.assertTrue(result.ok, result.stderr)
        self.assertIn(f"ARGS:check {cfg}", result.stdout)
        self.assertEqual(result.command, [str(self.script), "check", str(cfg)])

    def test_missing_config_source_raises(self) -> None:
        from organize_gui.config import run_organize_command

        with self.assertRaises(ValueError):
            run_organize_command("sim")


if __name__ == "__main__":
    unittest.main()
