"""Tests for the manual's Markdown rendering."""

from __future__ import annotations

import unittest

from organize_gui.markdown_view import InlineSegment, parse_inline
from organize_gui.theme import DARK, LIGHT, palette_for

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None  # type: ignore[assignment]

from organize_gui.i18n import get_manual
from organize_gui.markdown_view import render_markdown


class ParseInlineTest(unittest.TestCase):
    def test_bold_and_code_runs(self) -> None:
        self.assertEqual(
            parse_inline("plain **bold** and `code`"),
            [
                InlineSegment("plain "),
                InlineSegment("bold", bold=True),
                InlineSegment(" and "),
                InlineSegment("code", code=True),
            ],
        )

    def test_code_inside_bold_and_adjacent_bold_runs(self) -> None:
        self.assertEqual(
            parse_inline("**a `b` c** **d**"),
            [
                InlineSegment("a ", bold=True),
                InlineSegment("b", bold=True, code=True),
                InlineSegment(" c", bold=True),
                InlineSegment(" "),
                InlineSegment("d", bold=True),
            ],
        )

    def test_wildcards_are_not_mistaken_for_emphasis(self) -> None:
        segments = parse_inline('name "*" / regex ".*" and **bold**')
        self.assertEqual(
            "".join(s.text for s in segments),
            'name "*" / regex ".*" and bold',
        )
        self.assertIn('name "*" / regex ".*" and ', [s.text for s in segments if not s.bold])

    def test_unmatched_and_single_markers_stay_literal(self) -> None:
        self.assertEqual(parse_inline("unmatched ** stay"), [InlineSegment("unmatched ** stay")])
        self.assertEqual(parse_inline("snake_case _x_ stays"), [InlineSegment("snake_case _x_ stays")])


@unittest.skipIf(tk is None, "tkinter not available")
class RenderMarkdownTest(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
            self.root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"no display: {exc}")
        self.addCleanup(self.root.destroy)
        self.text = tk.Text(self.root)
        self.addCleanup(self.text.destroy)

    def test_blocks_and_inline_styles_render_without_markers(self) -> None:
        markdown = """# Title
Intro **bold** and `code` plus "*" wildcard.

## Section One
  - first **item**
      - nested item
  - last

> quoted note

```python
print("hi")
```

1. numbered step
---
"""
        render_markdown(self.text, markdown)
        content = self.text.get("1.0", "end")
        self.assertTrue(content.startswith("Title\n"))
        self.assertIn("Section One", content)
        self.assertNotIn("# ", content)
        self.assertNotIn("**", content)
        self.assertNotIn("`", content)
        self.assertIn('print("hi")', content)
        self.assertIn('"*"', content)

        # Heading tags and automatic separator before the second heading.
        self.assertEqual(self.text.tag_names("1.0"), ("md_h1",))
        sec = self.text.search("Section One", "1.0", stopindex="end")
        self.assertIn("md_h2", self.text.tag_names(sec))

        bold = self.text.search("bold", "1.0", stopindex="end")
        self.assertIn("md_body", self.text.tag_names(bold))
        self.assertTrue(any(t.startswith("md_inline_") for t in self.text.tag_names(bold)))
        self.assertEqual(str(self.text.tag_cget(self.text.tag_names(bold)[-1], "font")).split()[-1], "bold")

        palette = palette_for(self.text)
        code = self.text.search("code", "1.0", stopindex="end")
        code_tag = [t for t in self.text.tag_names(code) if t.startswith("md_inline_")][0]
        self.assertIn("Menlo", str(self.text.tag_cget(code_tag, "font")))
        self.assertEqual(str(self.text.tag_cget(code_tag, "background")), palette.code_bg)
        self.assertEqual(str(self.text.tag_cget(code_tag, "foreground")), palette.text)
        self.assertEqual(str(self.text.tag_cget("md_h1", "foreground")), palette.heading)
        self.assertEqual(str(self.text.tag_cget("md_hr", "foreground")), palette.rule)
        self.assertEqual(str(self.text.cget("background")), palette.bg)
        self.assertEqual(str(self.text.cget("foreground")), palette.text)

        bullet = self.text.search("• first", "1.0", stopindex="end")
        self.assertIn("md_bullet", self.text.tag_names(bullet))
        nested = self.text.search("◦ nested", "1.0", stopindex="end")
        self.assertIn("md_bullet2", self.text.tag_names(nested))
        quote = self.text.search("quoted note", "1.0", stopindex="end")
        self.assertIn("md_quote", self.text.tag_names(quote))
        codeblock = self.text.search('print("hi")', "1.0", stopindex="end")
        self.assertIn("md_codeblock", self.text.tag_names(codeblock))
        self.assertGreater(content.count("──"), 0)

    def test_manual_is_markdown_and_renders_in_all_languages(self) -> None:
        for lang in ("ko", "en", "ja"):
            with self.subTest(lang=lang):
                raw = get_manual(lang)
                self.assertTrue(raw.startswith("# "))
                self.assertIn("\n## 8. ", raw)
                self.assertIn("**", raw)
                render_markdown(self.text, raw)
                content = self.text.get("1.0", "end")
                self.assertNotIn("## ", content)
                self.assertNotIn("**", content)
                self.assertIn("──", content)
                self.assertIn("organize-harness", content)

        raw_ko = get_manual("ko")
        for phrase in ("3회 경고", "허가 됨", "취소선", "찾기…", "생성", "OrGui", "3회"):
            self.assertIn(phrase, raw_ko)
        self.assertIn("approved_rules.json", raw_ko)
        self.assertIn("~/.config/organize-gui/harnesses/", raw_ko)
        self.assertIn("Gemini Neon", get_manual("en"))
        self.assertIn("Gemini Neon", get_manual("ja"))


def _relative_luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(fg: str, bg: str) -> float:
    a, b = _relative_luminance(fg), _relative_luminance(bg)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)


class PaletteContrastTest(unittest.TestCase):
    """Dark-mode regression guard: both palettes must stay readable."""

    def test_light_and_dark_palettes_have_accessible_text(self) -> None:
        for palette in (LIGHT, DARK):
            with self.subTest(dark=palette.dark):
                self.assertGreaterEqual(_contrast(palette.text, palette.bg), 12.0)
                self.assertGreaterEqual(_contrast(palette.heading, palette.bg), 4.5)
                self.assertGreaterEqual(_contrast(palette.muted, palette.bg), 4.5)
                self.assertGreaterEqual(_contrast(palette.link, palette.bg), 4.5)
                self.assertGreaterEqual(_contrast(palette.text, palette.code_bg), 7.0)
                self.assertGreaterEqual(_contrast(palette.field, palette.bg), 7.0)
                self.assertGreaterEqual(_contrast(palette.disabled, palette.bg), 2.5)

    def test_dark_palette_is_light_on_dark_and_light_palette_is_dark_on_light(self) -> None:
        self.assertTrue(DARK.dark)
        self.assertFalse(LIGHT.dark)
        self.assertLess(_relative_luminance(DARK.bg), 0.1)
        self.assertGreater(_relative_luminance(LIGHT.bg), 0.9)
        self.assertGreater(_relative_luminance(DARK.text), 0.7)
        self.assertLess(_relative_luminance(LIGHT.text), 0.1)
        self.assertGreater(_contrast(DARK.heading, DARK.bg), 4.5)
        self.assertGreater(_contrast(LIGHT.heading, LIGHT.bg), 4.5)

    def test_dark_theme_tags_use_dark_palette_in_a_real_tk_widget(self) -> None:
        # The test display's appearance may be light or dark; the renderer must
        # pick whichever palette matches the actual widget background.
        if tk is None:
            self.skipTest("tkinter not available")
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"no display: {exc}")
        self.addCleanup(root.destroy)
        text = tk.Text(root)
        self.addCleanup(text.destroy)
        render_markdown(text, "# 제목\n본문 **강조** `코드`\n\n> 인용\n")
        palette = palette_for(text)
        self.assertEqual(str(text.tag_cget("md_body", "foreground")), palette.text)
        self.assertEqual(str(text.tag_cget("md_h1", "foreground")), palette.heading)
        self.assertEqual(str(text.tag_cget("md_quote", "foreground")), palette.muted)
        self.assertEqual(str(text.cget("background")), palette.bg)


if __name__ == "__main__":
    unittest.main()
