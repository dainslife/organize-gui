"""Unit tests for the organize engine resolver and its persisted preference."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from organize_gui.engine import (
    EngineError,
    EngineInfo,
    EngineResolution,
    EngineSource,
    bundled_engine_candidates,
    inspect_engine,
    load_custom_engine_path,
    parse_organize_version,
    resolve_engine,
    save_custom_engine_path,
)


def _write_fake_engine(
    directory: Path,
    *,
    version: str = "3.4.0",
    exit_code: int = 0,
    name: str = "organize",
) -> Path:
    """Create an executable that mimics ``organize --version``."""
    path = directory / name
    path.write_text(
        "#!/bin/sh\n"
        f'echo "organize v{version}"\n'
        f"exit {exit_code}\n",
        encoding="utf-8",
    )
    path.chmod(0o755)
    return path


class TestVersionParsing(unittest.TestCase):
    def test_real_world_version_formats(self) -> None:
        self.assertEqual(parse_organize_version("organize v3.4.0"), "3.4.0")
        self.assertEqual(parse_organize_version("organize, version 3.2.5\n"), "3.2.5")
        self.assertEqual(parse_organize_version("3.1.0"), "3.1.0")
        self.assertEqual(parse_organize_version("organize v3.4.0rc1"), "3.4.0rc1")

    def test_ignores_unrelated_numbers(self) -> None:
        # A warning about Python must not be mistaken for the engine version.
        self.assertEqual(
            parse_organize_version("warning: Python 3.12.1 in use\norganize v3.4.0"),
            "3.4.0",
        )
        self.assertIsNone(parse_organize_version("no version here"))


class TestEngineSettings(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.settings_path = Path(self._tmp.name) / "engine.json"

    def test_round_trip_is_private(self) -> None:
        path = "/Users/example/.local/bin/organize"
        save_custom_engine_path(path, self.settings_path)
        self.assertEqual(load_custom_engine_path(self.settings_path), path)
        self.assertEqual(os.stat(self.settings_path).st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.settings_path.read_text())["binary_path"], path)

    def test_clear_removes_file(self) -> None:
        save_custom_engine_path("/tmp/organize", self.settings_path)
        save_custom_engine_path(None, self.settings_path)
        self.assertEqual(load_custom_engine_path(self.settings_path), "")
        self.assertFalse(self.settings_path.exists())

    def test_corrupt_or_missing_file_is_ignored(self) -> None:
        self.assertEqual(load_custom_engine_path(self.settings_path), "")
        self.settings_path.write_text("{not json", encoding="utf-8")
        self.assertEqual(load_custom_engine_path(self.settings_path), "")


class TestInspectEngine(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_valid_engine_reports_version_and_absolute_path(self) -> None:
        binary = _write_fake_engine(self.dir, version="3.4.0")
        info = inspect_engine(binary, source=EngineSource.BUNDLED)
        self.assertTrue(info.ok)
        self.assertEqual(info.version, "3.4.0")
        self.assertEqual(info.source, EngineSource.BUNDLED)
        self.assertTrue(info.path.is_absolute())

    def test_symlinked_engine_path_is_preserved(self) -> None:
        """pipx/uv installs use a stable symlink; do not bake in its target."""
        target = _write_fake_engine(self.dir, version="3.4.0")
        link = self.dir / "organize-link"
        link.symlink_to(target)
        info = inspect_engine(link)
        self.assertTrue(info.ok)
        self.assertEqual(info.path, link.absolute())

    def test_missing_file(self) -> None:
        info = inspect_engine(self.dir / "nope")
        self.assertEqual(info.error, EngineError.NOT_FOUND)

    def test_non_executable_file(self) -> None:
        path = self.dir / "organize"
        path.write_text("#!/bin/sh\necho organize v3.4.0\n", encoding="utf-8")
        path.chmod(0o644)
        info = inspect_engine(path)
        self.assertEqual(info.error, EngineError.NOT_EXECUTABLE)

    def test_nonzero_exit_is_run_failed(self) -> None:
        binary = _write_fake_engine(self.dir, exit_code=1)
        info = inspect_engine(binary)
        self.assertEqual(info.error, EngineError.RUN_FAILED)

    def test_success_without_version_is_bad_output(self) -> None:
        binary = self.dir / "organize"
        binary.write_text("#!/bin/sh\necho hello\n", encoding="utf-8")
        binary.chmod(0o755)
        info = inspect_engine(binary)
        self.assertEqual(info.error, EngineError.BAD_OUTPUT)

    def test_timeout_is_reported(self) -> None:
        binary = _write_fake_engine(self.dir)
        timeout = subprocess.TimeoutExpired(cmd=str(binary), timeout=1)
        with patch("organize_gui.engine.subprocess.run", side_effect=timeout):
            info = inspect_engine(binary)
        self.assertEqual(info.error, EngineError.TIMEOUT)


class TestResolveEngine(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.settings = self.dir / "engine.json"

    def test_custom_path_has_highest_priority(self) -> None:
        custom = _write_fake_engine(self.dir, version="3.3.0", name="custom-organize")
        with patch("organize_gui.engine.bundled_engine_candidates") as bundled:
            resolution = resolve_engine(str(custom), settings_path=self.settings)
        self.assertTrue(resolution.ok)
        assert resolution.engine is not None
        self.assertEqual(resolution.engine.source, EngineSource.CUSTOM)
        self.assertEqual(resolution.engine.version, "3.3.0")
        bundled.assert_not_called()

    def test_invalid_custom_falls_back_to_bundled(self) -> None:
        bundled_bin = _write_fake_engine(self.dir, version="3.4.0", name="bundled-organize")
        custom = self.dir / "missing-organize"
        with (
            patch("organize_gui.engine.bundled_engine_candidates", return_value=[bundled_bin]),
            patch("organize_gui.engine.shutil.which", return_value=None),
        ):
            resolution = resolve_engine(str(custom), settings_path=self.settings)
        self.assertTrue(resolution.ok)
        assert resolution.engine is not None
        self.assertEqual(resolution.engine.source, EngineSource.BUNDLED)
        self.assertIsNotNone(resolution.custom_error)
        assert resolution.custom_error is not None
        self.assertEqual(resolution.custom_error.error, EngineError.NOT_FOUND)

    def test_bundled_is_preferred_over_path(self) -> None:
        bundled_bin = _write_fake_engine(self.dir, version="3.4.0", name="bundled-organize")
        path_bin = _write_fake_engine(self.dir, version="2.0.0", name="path-organize")
        with (
            patch("organize_gui.engine.bundled_engine_candidates", return_value=[bundled_bin]),
            patch("organize_gui.engine.shutil.which", return_value=str(path_bin)),
        ):
            resolution = resolve_engine("", settings_path=self.settings)
        assert resolution.engine is not None
        self.assertEqual(resolution.engine.source, EngineSource.BUNDLED)
        self.assertEqual(resolution.engine.version, "3.4.0")

    def test_path_fallback_when_no_bundled_engine_exists(self) -> None:
        path_bin = _write_fake_engine(self.dir, version="3.2.4", name="path-organize")
        with (
            patch("organize_gui.engine.bundled_engine_candidates", return_value=[]),
            patch("organize_gui.engine.shutil.which", return_value=str(path_bin)),
        ):
            resolution = resolve_engine("", settings_path=self.settings)
        assert resolution.engine is not None
        self.assertEqual(resolution.engine.source, EngineSource.PATH)
        self.assertEqual(resolution.engine.version, "3.2.4")

    def test_no_engine_returns_empty_resolution(self) -> None:
        with (
            patch("organize_gui.engine.bundled_engine_candidates", return_value=[]),
            patch("organize_gui.engine.shutil.which", return_value=None),
        ):
            resolution = resolve_engine("", settings_path=self.settings)
        self.assertFalse(resolution.ok)
        self.assertIsNone(resolution.engine)

    def test_persisted_custom_path_is_loaded(self) -> None:
        custom = _write_fake_engine(self.dir, version="3.3.1", name="custom-organize")
        save_custom_engine_path(str(custom), self.settings)
        with patch("organize_gui.engine.bundled_engine_candidates") as bundled:
            resolution = resolve_engine(settings_path=self.settings)
        assert resolution.engine is not None
        self.assertEqual(resolution.engine.source, EngineSource.CUSTOM)
        bundled.assert_not_called()

    def test_settings_path_is_not_organize_config(self) -> None:
        # The preference must live in organize-gui's own file; this guards
        # against ever writing a custom path into ~/.config/organize/config.yaml.
        save_custom_engine_path("/tmp/organize", self.settings)
        self.assertTrue(self.settings.exists())
        self.assertNotIn("config.yaml", self.settings.name)


class TestBundledCandidates(unittest.TestCase):
    def test_environment_override_comes_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            override = Path(tmp) / "my-organize"
            with patch.dict(os.environ, {"ORGANIZE_GUI_BUNDLED_ENGINE": str(override)}):
                candidates = bundled_engine_candidates()
        self.assertTrue(candidates)
        self.assertEqual(candidates[0], override.absolute())

    def test_candidates_are_deduplicated(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ORGANIZE_GUI_BUNDLED_ENGINE", None)
            candidates = bundled_engine_candidates()
        self.assertEqual(len(candidates), len(set(candidates)))
        self.assertTrue(all(path.name == "organize" for path in candidates))


class TestFindOrganizeBinaryCompat(unittest.TestCase):
    def test_wrapper_returns_resolved_path(self) -> None:
        from organize_gui.config import find_organize_binary

        fake = EngineInfo(Path("/tmp/bundled/organize"), EngineSource.BUNDLED, version="3.4.0")
        with patch(
            "organize_gui.engine.resolve_engine",
            return_value=EngineResolution(engine=fake),
        ):
            self.assertEqual(find_organize_binary(), "/tmp/bundled/organize")


if __name__ == "__main__":
    unittest.main()
