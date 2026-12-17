"""Tests for the manual's Markdown rendering."""

from __future__ import annotations

import unittest

from organize_gui.markdown_view import InlineSegment, parse_inline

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

        code = self.text.search("code", "1.0", stopindex="end")
        code_tag = [t for t in self.text.tag_names(code) if t.startswith("md_inline_")][0]
        self.assertIn("Menlo", str(self.text.tag_cget(code_tag, "font")))
        self.assertEqual(str(self.text.tag_cget(code_tag, "background")), "#eef2f7")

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


if __name__ == "__main__":
    unittest.main()
