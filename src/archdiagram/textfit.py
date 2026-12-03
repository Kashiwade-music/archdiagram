"""Estimate how much room a label needs, in px. The builder sizes boxes with it and lint checks them with it.

These are estimates for draw.io's default font (a Latin sans-serif and a CJK font), not measurements.

Character widths, in em (the font size):
  WIDE_EM   East Asian Wide, Fullwidth and Ambiguous characters (CJK text is about 1 em per character)
  SPACE_EM  the space character
  UPPER_EM  ASCII capitals (A-Z)
  HALF_EM   every other half-width character (lowercase, digits, Latin punctuation)
Bold half-width text is BOLD_FACTOR wider; wide characters keep their 1 em advance in bold.
"""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from .drawio import Style

WIDE_EM = 1.0
SPACE_EM = 0.28
UPPER_EM = 0.67
HALF_EM = 0.56
BOLD_FACTOR = 1.06
LINE_FACTOR = 1.2  # line height = font size x 1.2
PAD_X = 4.0  # room the builder keeps on each side of a label, px (lint checks the text alone)
PAD_Y = 3.0
DEFAULT_SIZE = 12.0  # draw.io's default fontSize


@dataclass(frozen=True, slots=True)
class Font:
    size: float = DEFAULT_SIZE
    bold: bool = False
    wrap: bool = False  # whiteSpace=wrap: the text wraps at the box width

    @property
    def line_height(self) -> float:
        return self.size * LINE_FACTOR

    @classmethod
    def of(cls, style: Style) -> Font:
        """The font a draw.io style asks for (fontSize, the bold bit of fontStyle, whiteSpace)."""
        return cls(
            size=float(style.get("fontSize") or DEFAULT_SIZE),
            bold=bool(int(style.get("fontStyle") or 0) & 1),
            wrap=style.get("whiteSpace") == "wrap",
        )


@lru_cache(maxsize=4096)
def _wide(ch: str) -> bool:
    return ch != " " and unicodedata.east_asian_width(ch) in ("W", "F", "A")


@lru_cache(maxsize=8192)
def char_em(ch: str, bold: bool = False) -> float:
    """Width of one character, in em."""
    if _wide(ch):
        return WIDE_EM
    em = SPACE_EM if ch == " " else UPPER_EM if "A" <= ch <= "Z" else HALF_EM
    return em * BOLD_FACTOR if bold else em


def line_width(text: str, font: Font) -> float:
    """Width of one line (no line breaks inside), in px."""
    return sum(char_em(ch, font.bold) for ch in text) * font.size


def _line_count(line: str, width: float, font: Font) -> int:
    """Lines one \\n-free line takes when wrapped to `width` px.

    It breaks at spaces (the space is dropped) and between wide characters. A run of half-width characters
    longer than the line is broken inside.
    """
    size, bold = font.size, font.bold
    lines, cur = 1, 0.0
    run: list[float] = []  # widths of the pending half-width run (a word)

    def flush() -> None:
        nonlocal lines, cur
        w = sum(run)
        if cur + w > width and cur > 0:
            lines, cur = lines + 1, 0.0  # move the word to the next line
        if cur + w <= width:
            cur += w
        else:
            for cw in run:  # the word is longer than a line
                if cur + cw > width and cur > 0:
                    lines, cur = lines + 1, 0.0
                cur += cw
        run.clear()

    for ch in line:
        cw = char_em(ch, bold) * size
        if ch == " ":
            if run:
                flush()
            if cur + cw > width and cur > 0:
                lines, cur = lines + 1, 0.0
            else:
                cur += cw
        elif _wide(ch):
            if run:
                flush()
            if cur + cw > width and cur > 0:
                lines, cur = lines + 1, 0.0
            cur += cw
        else:
            run.append(cw)
    if run:
        flush()
    return lines


def line_count(label: str, width: float, font: Font) -> int:
    """Lines the label takes. With font.wrap it wraps at `width` px; every \\n starts a new line."""
    if not font.wrap:
        return label.count("\n") + 1
    return sum(_line_count(line, width, font) for line in label.split("\n"))


def measure(label: str, font: Font, width: float | None = None, *, pad: bool = True) -> tuple[float, float]:
    """(width, height) in px that the label needs.

    Without wrap the width is the widest line. With wrap the text wraps at `width` (required), which is also
    the width returned. pad=True adds PAD_X / PAD_Y on each side (box sizes); pad=False is the text alone.
    """
    px, py = (PAD_X, PAD_Y) if pad else (0.0, 0.0)
    if font.wrap:
        if width is None:
            raise ValueError("a wrapped label needs a width")
        return width, line_count(label, width - 2 * px, font) * font.line_height + 2 * py
    lines = label.split("\n")
    return max(line_width(s, font) for s in lines) + 2 * px, len(lines) * font.line_height + 2 * py


def usable_width(w: float, h: float, text_h: float, shape: str | None = None) -> float:
    """The width a text block text_h high can use inside a w x h shape.

    A rectangle gives its full width. An ellipse gives the chord at the top and bottom of the block,
    w * sqrt(1 - (text_h / h)^2); a rhombus gives w * (1 - text_h / h). Text as tall as the shape gets 0.
    """
    if shape == "ellipse":
        return 0.0 if text_h >= h else w * math.sqrt(1 - (text_h / h) ** 2)
    if shape == "rhombus":
        return max(0.0, w * (1 - text_h / h))
    return w


def text_block(label: str, font: Font, w: float, h: float, shape: str | None = None) -> tuple[int, float, float]:
    """(lines, text height, usable width) of an unpadded label in a w x h shape.

    When wrapped in an ellipse or rhombus, the usable width shrinks as the text grows taller. More lines never
    give more width, so counting again from one line grows monotonically to the first stable count.
    """
    n = line_count(label, w, font)
    if font.wrap and shape is not None:
        while True:
            m = line_count(label, usable_width(w, h, n * font.line_height, shape), font)
            if m <= n:
                break
            n = m
    th = n * font.line_height
    return n, th, usable_width(w, h, th, shape)
