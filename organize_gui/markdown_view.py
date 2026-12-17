"""Small, dependency-free Markdown renderer for the Tk manual tab.

Supports the subset used by the built-in manual: ``#``/``##``/``###`` headings,
``**bold**`` (also ``__bold__``), inline ``code``, fenced code blocks, ``>``
quotes, ``-``/``*`` bullet lists (two indentation levels), numbered lists, and
``---`` rules. Single ``*``/``_`` are left literal so wildcard patterns such
as ``"*"`` or ``".*"`` are never mistaken for emphasis.
"""

from __future__ import annotations

import re
import tkinter as tk
from dataclasses import dataclass

from organize_gui.theme import palette_for

DEFAULT_FAMILY = "SF Pro Text"
DEFAULT_MONO = "Menlo"


@dataclass(frozen=True)
class InlineSegment:
    text: str
    bold: bool = False
    code: bool = False


def parse_inline(text: str) -> list[InlineSegment]:
    """Split one line into bold/code/plain runs without touching wildcards."""
    segments: list[InlineSegment] = []
    buffer: list[str] = []
    bold_marker: str | None = None

    def flush() -> None:
        if buffer:
            segments.append(InlineSegment("".join(buffer), bold=bold_marker is not None))
            buffer.clear()

    i = 0
    length = len(text)
    while i < length:
        char = text[i]
        if char == "`":
            end = text.find("`", i + 1)
            if end != -1:
                flush()
                segments.append(
                    InlineSegment(text[i + 1 : end], bold=bold_marker is not None, code=True)
                )
                i = end + 1
                continue
        if text.startswith("**", i) or text.startswith("__", i):
            marker = text[i : i + 2]
            if bold_marker is None:
                if text.find(marker, i + 2) != -1:
                    flush()
                    bold_marker = marker
                    i += 2
                    continue
            elif marker == bold_marker:
                flush()
                bold_marker = None
                i += 2
                continue
        buffer.append(char)
        i += 1
    flush()
    return segments


def _font_style(*, bold: bool, italic: bool) -> str:
    if bold and italic:
        return "bold italic"
    if bold:
        return "bold"
    if italic:
        return "italic"
    return "normal"


def render_markdown(
    widget: tk.Text,
    markdown: str,
    *,
    family: str = DEFAULT_FAMILY,
    mono: str = DEFAULT_MONO,
    base_size: int = 12,
) -> None:
    """Render ``markdown`` into a Tk Text widget using styled tags."""
    palette = palette_for(widget)
    widget.configure(
        background=palette.bg,
        foreground=palette.text,
        insertbackground=palette.text,
        selectbackground=palette.selection_bg,
        selectforeground=palette.selection_fg,
    )
    widget.delete("1.0", tk.END)

    base_styles: dict[str, dict[str, object]] = {
        "md_h1": {"size": base_size + 8, "bold": True, "fg": palette.heading, "spacing1": 2, "spacing3": 8},
        "md_h2": {"size": base_size + 3, "bold": True, "fg": palette.heading, "spacing1": 10, "spacing3": 4},
        "md_h3": {"size": base_size + 1, "bold": True, "fg": palette.heading, "spacing1": 6, "spacing3": 2},
        "md_body": {"size": base_size, "fg": palette.text, "spacing1": 1, "spacing3": 1},
        "md_body_indent": {"size": base_size, "fg": palette.text, "lmargin1": 18, "lmargin2": 18, "spacing1": 1, "spacing3": 1},
        "md_body_deep": {"size": base_size, "fg": palette.text, "lmargin1": 52, "lmargin2": 52, "spacing1": 1, "spacing3": 1},
        "md_bullet": {"size": base_size, "fg": palette.text, "lmargin1": 18, "lmargin2": 30, "spacing1": 1, "spacing3": 1},
        "md_bullet2": {"size": base_size, "fg": palette.text, "lmargin1": 38, "lmargin2": 50, "spacing1": 1, "spacing3": 1},
        "md_num": {"size": base_size, "fg": palette.text, "lmargin1": 20, "lmargin2": 34, "spacing1": 1, "spacing3": 1},
        "md_quote": {"size": base_size, "italic": True, "fg": palette.muted, "lmargin1": 18, "lmargin2": 18, "spacing1": 2, "spacing3": 2},
        "md_codeblock": {"size": base_size - 1, "family": mono, "fg": palette.text, "bg": palette.code_bg, "lmargin1": 18, "lmargin2": 18, "rmargin": 12, "spacing1": 0, "spacing3": 0},
        "md_hr": {"size": base_size - 2, "fg": palette.rule, "spacing1": 6, "spacing3": 6},
    }
    for name, style in base_styles.items():
        options: dict[str, object] = {
            "font": (style.get("family", family), style["size"], _font_style(bold=bool(style.get("bold")), italic=bool(style.get("italic")))),
            "foreground": style["fg"],
        }
        if "bg" in style:
            options["background"] = style["bg"]
        for opt in ("spacing1", "spacing3"):
            if opt in style:
                options[opt] = style[opt]
        for opt in ("lmargin1", "lmargin2", "rmargin"):
            if opt in style:
                options[opt] = style[opt]
        widget.tag_configure(name, **options)

    inline_tags: dict[tuple[str, bool, bool], str] = {}
    inline_counter = 0

    def inline_tag(block: str, *, bold: bool, code: bool) -> str:
        nonlocal inline_counter
        key = (block, bold, code)
        cached = inline_tags.get(key)
        if cached is not None:
            return cached
        style = base_styles[block]
        block_bold = bool(style.get("bold"))
        block_italic = bool(style.get("italic"))
        if code:
            code_size = max(base_size - 1, int(style["size"]) - 2)
            if block in {"md_h1", "md_h2", "md_h3"}:
                code_size = max(base_size + 1, int(style["size"]) - 3)
            font = (mono, code_size, _font_style(bold=block_bold or bold, italic=False))
            fg = palette.text
            bg = palette.code_bg
        else:
            font = (style.get("family", family), style["size"], _font_style(bold=block_bold or bold, italic=block_italic))
            fg = style["fg"]
            bg = style.get("bg")
        inline_counter += 1
        tag = f"md_inline_{inline_counter}"
        options: dict[str, object] = {"font": font, "foreground": fg}
        if bg:
            options["background"] = bg
        widget.tag_configure(tag, **options)
        widget.tag_raise(tag)
        inline_tags[key] = tag
        return tag

    def insert_line(block: str, content: str) -> None:
        if block == "md_codeblock" or block == "md_hr":
            widget.insert(tk.END, content, (block,))
            widget.insert(tk.END, "\n", (block,))
            return
        segments = parse_inline(content)
        if not segments:
            segments = [InlineSegment("")]
        for segment in segments:
            tags: tuple[str, ...]
            if segment.bold or segment.code:
                tags = (block, inline_tag(block, bold=segment.bold, code=segment.code))
            else:
                tags = (block,)
            widget.insert(tk.END, segment.text, tags)
        widget.insert(tk.END, "\n", (block,))

    in_fence = False
    for raw_line in markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            insert_line("md_codeblock", raw_line.rstrip("\n") or " ")
            continue
        if not stripped:
            widget.insert(tk.END, "\n", ("md_body",))
            continue
        if stripped in {"---", "***", "___"}:
            insert_line("md_hr", "─" * 64)
            continue
        if stripped.startswith(">"):
            insert_line("md_quote", stripped[1:].lstrip())
            continue
        heading = stripped.startswith("#")
        if heading:
            hashes = len(stripped) - len(stripped.lstrip("#"))
            if 1 <= hashes <= 3 and len(stripped) > hashes and stripped[hashes] == " ":
                if hashes == 2 and widget.index("end-1c") != "1.0":
                    # Separator line before each major section for readability.
                    if widget.get("end-2c", "end-1c") != "\n":
                        widget.insert(tk.END, "\n", ("md_body",))
                    insert_line("md_hr", "─" * 64)
                insert_line(f"md_h{hashes}", stripped[hashes + 1 :].strip())
                continue
        indent = len(line) - len(line.lstrip(" "))
        bullet = None
        if stripped[:2] in {"- ", "* ", "+ "}:
            bullet = stripped[2:].strip()
        if bullet is not None:
            block = "md_bullet" if indent <= 2 else "md_bullet2"
            insert_line(block, "• " + bullet if block == "md_bullet" else "◦ " + bullet)
            continue
        numbered = re.match(r"^(\d+)[.)]\s+(.*)$", stripped)
        if numbered:
            insert_line("md_num", f"{numbered.group(1)}. {numbered.group(2)}")
            continue
        if stripped.startswith("• "):
            insert_line("md_bullet", stripped)
            continue
        if indent >= 6:
            insert_line("md_body_deep", stripped)
        elif indent >= 2:
            insert_line("md_body_indent", stripped)
        else:
            insert_line("md_body", stripped)
