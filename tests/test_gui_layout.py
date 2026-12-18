"""Regression test: grid rows in the Settings/About dialog must not collide.

Two widgets sharing one grid row render on top of each other (the 0.8.1
bug where the privacy label and the Close button both sat on row 7).
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "organize_gui" / "ui" / "settings_dialog.py"


class SettingsDialogGridTest(unittest.TestCase):
    def test_grid_cells_in_settings_dialog_are_unique(self) -> None:
        source = SOURCE.read_text(encoding="utf-8")
        start = source.index('dlg.title(tr(self.lang, "settings_title"))')
        end = source.index("def on_apply", start)
        segment = source[start:end]
        cells: list[tuple[int, int]] = []
        for m in re.finditer(r"\.grid\(\s*row=(\d+),\s*column=(\d+)(?:,\s*columnspan=(\d+))?", segment):
            row, col, span = int(m.group(1)), int(m.group(2)), int(m.group(3) or 1)
            cells.extend((row, col + c) for c in range(span))
        self.assertTrue(cells, "no grid cells found in the settings dialog segment")
        self.assertEqual(len(cells), len(set(cells)), f"grid cell collision: {[c for c in cells if cells.count(c) > 1]}")


if __name__ == "__main__":
    unittest.main()
