"""`organize-gui --self-test` reports every runtime dependency."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from organize_gui.cli import main
from organize_gui.engine import EngineInfo, EngineResolution, EngineSource


class SelfTestTest(unittest.TestCase):
    def _run(self, resolution: EngineResolution) -> tuple[int, str]:
        out = io.StringIO()
        with patch("organize_gui.engine.resolve_engine", return_value=resolution), patch(
            "organize_gui.cli.discover_config_path"
        ) as discover, redirect_stdout(out):
            code = main(["--self-test"])
        discover.assert_not_called()  # must not start the engine or the GUI
        return code, out.getvalue()

    def test_reports_each_dependency(self) -> None:
        engine = EngineInfo(Path("/app/organize"), EngineSource.BUNDLED, version="3.4.0")
        code, text = self._run(EngineResolution(engine=engine))
        for name in ("python", "pyyaml", "harness", "tk", "engine"):
            self.assertRegex(text, rf"(?m)^(ok|FAIL) +{name}:")
        self.assertIn("3.4.0 [bundled] /app/organize", text)
        if "FAIL" not in text:
            self.assertEqual(code, 0)

    def test_missing_engine_fails(self) -> None:
        code, text = self._run(EngineResolution(engine=None))
        self.assertEqual(code, 1)
        self.assertRegex(text, r"(?m)^FAIL +engine:")


if __name__ == "__main__":
    unittest.main()
