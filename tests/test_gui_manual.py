"""Tk test that the manual tab actually renders Markdown, including language switch."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None  # type: ignore[assignment]

from organize_gui.engine import EngineResolution
from organize_gui.i18n import tr


@unittest.skipIf(tk is None, "tkinter not available")
class ManualTabRenderTest(unittest.TestCase):
    def setUp(self) -> None:
        try:
            probe = tk.Tk()
            probe.destroy()
        except tk.TclError as exc:
            self.skipTest(f"no display: {exc}")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        home = Path(self._tmp.name)
        cfg = home / "config.yaml"
        cfg.write_text(yaml.safe_dump({"rules": []}), encoding="utf-8")
        from organize_gui import gui

        self.gui = gui
        for name in ("showerror", "showwarning", "showinfo"):
            patcher = patch.object(gui.messagebox, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        engine_patcher = patch(
            "organize_gui.gui.resolve_engine", return_value=EngineResolution(engine=None)
        )
        engine_patcher.start()
        self.addCleanup(engine_patcher.stop)
        with patch.dict(os.environ, {"HOME": str(home)}):
            self.app = gui.OrganizeGUI(config_path=cfg)
        self.addCleanup(self.app.destroy)
        self.app.lang = "ko"
        self.app._refresh_rule_list()
        self.app._render_manual()
        self.app.update()

    def test_initial_manual_is_rendered_not_raw_markdown(self) -> None:
        box = self.app.manual_box
        content = box.get("1.0", "end")
        self.assertTrue(content.startswith("Organize GUI 한글 사용 매뉴얼"))
        for marker in ("## ", "**", "```"):
            self.assertNotIn(marker, content)
        self.assertIn("팻핑거 가드", content)
        self.assertIn("허가 됨", content)
        self.assertIn("──", content)  # section separator rules
        self.assertIn("md_h1", box.tag_names("1.0"))
        self.assertEqual(str(box.cget("state")), "disabled")
        heading = box.search("기본 사용 순서", "1.0", stopindex="end")
        self.assertIn("md_h2", box.tag_names(heading))
        # Inline bold from `**...**` becomes a bold inline tag (heading text).
        bold = box.search("허가 됨", "1.0", stopindex="end")
        tags = box.tag_names(bold)
        self.assertIn("md_h2", tags)
        self.assertTrue(any(t.startswith("md_inline_") for t in tags), tags)

    def test_language_switch_rerenders_markdown(self) -> None:
        with patch.object(self.gui, "save_language"):
            self.app._apply_language("en")
        self.app.update()
        content = self.app.manual_box.get("1.0", "end")
        self.assertTrue(content.startswith("Organize GUI User Manual"))
        self.assertNotIn("**", content)
        self.assertIn("Fat-finger guard", content)
        self.assertIn(tr("en", "approved_tag"), content)

        with patch.object(self.gui, "save_language"):
            self.app._apply_language("ja")
        self.app.update()
        content = self.app.manual_box.get("1.0", "end")
        self.assertTrue(content.startswith("Organize GUI ユーザーマニュアル"))
        self.assertNotIn("**", content)
        self.assertIn("誤操作ガード", content)


if __name__ == "__main__":
    unittest.main()
