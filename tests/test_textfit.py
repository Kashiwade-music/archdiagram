import math

import pytest

from archdiagram import Cell, Font, PageData, lint, measure
from archdiagram.drawio import parse_style
from archdiagram.textfit import char_em, line_count, line_width, text_block, usable_width


def test_char_widths():
    assert char_em("一") == 1.0  # Wide
    assert char_em("（") == 1.0  # Fullwidth
    assert char_em("→") == 1.0  # Ambiguous counts as wide
    assert (char_em(" "), char_em("A"), char_em("a"), char_em("1")) == (0.28, 0.67, 0.56, 0.56)
    assert line_width("ABC", Font(10)) == pytest.approx(0.67 * 3 * 10)
    assert line_width("ABC", Font(10, bold=True)) == pytest.approx(0.67 * 3 * 10 * 1.06)


def test_font_of_style():
    assert Font.of(parse_style("fontSize=11;fontStyle=3;whiteSpace=wrap;")) == Font(11, True, True)
    assert Font.of({}) == Font(12, False, False)


def test_line_count():
    wrap = Font(10, wrap=True)
    assert line_count("a\nb", 100, wrap) == 2
    assert line_count("", 100, wrap) == 1
    assert line_count("一二三", 25, wrap) == 2
    assert line_count("一二三", 12, wrap) == 3
    assert line_count("hello world", 30, wrap) == 2  # breaks at the space
    assert line_count("hello", 30, wrap) == 1
    assert line_count("abcdefghijklmnop", 30, wrap) == 4  # a word longer than the line is broken inside
    assert line_count("一二三四五六", 1, Font(10)) == 1  # no wrap: only \n breaks


def test_measure():
    w, h = measure("abc", Font(10))
    assert (w, h) == pytest.approx((3 * 0.56 * 10 + 8, 12 + 6))
    assert measure("一二三", Font(10, wrap=True), 20) == pytest.approx((20, 3 * 12 + 6))
    assert measure("一二三", Font(10), pad=False) == (30.0, 12.0)
    with pytest.raises(ValueError):
        measure("x", Font(wrap=True))


def test_usable_width_and_text_block():
    assert usable_width(60, 40, 14.4, "ellipse") == pytest.approx(60 * math.sqrt(1 - (14.4 / 40) ** 2))
    assert usable_width(60, 40, 14.4, "rhombus") == pytest.approx(60 * (1 - 14.4 / 40))
    assert usable_width(60, 40, 14.4) == 60
    assert usable_width(60, 40, 40, "ellipse") == 0.0
    # wrapped in an ellipse: more lines leave less width, until the count settles
    n, _, avail = text_block("一二三四五六七八", Font(12, wrap=True), 60, 80, "ellipse")
    assert n == line_count("一二三四五六七八", avail, Font(12, wrap=True))


def fit(style, value, w, h):
    cells = [
        *PageData.base_cells(),
        Cell(id="t.a.b", parent="1", value=value, style=parse_style(style), vertex=True, w=w, h=h),
    ]
    return [i for i in lint([PageData("t", "t", cells)]) if i.rule == "text-fit"]


def test_text_fit_warnings():
    assert fit("rounded=1;fontSize=12;", "一二三", 200, 40) == []
    (i,) = fit("rounded=1;fontSize=12;fontStyle=1;", "一二三四五", 40, 40)
    assert i.level == "warning" and "width needs" in i.message
    (i,) = fit("rounded=1;whiteSpace=wrap;fontSize=12;", "一二三四五六七八九十", 50, 20)
    assert "height needs" in i.message


def test_text_fit_containers_outside_labels_and_borderless_text():
    assert len(fit("container=1;spacingLeft=10;fontSize=13;fontStyle=1;", "長い題名の図形", 60, 40)) == 1
    assert fit("container=1;spacingLeft=10;fontSize=13;", "A", 100, 5) == []
    assert fit("shape=umlActor;verticalLabelPosition=bottom;", "長い文章が図形の外に出る", 10, 10) == []
    (i,) = fit("text;fontSize=12;", "長い文章が枠より大きい", 20, 20)
    assert "text without a border" in i.message


def test_text_fit_has_no_padding_and_five_percent_tolerance():
    assert fit("rounded=1;fontSize=10;", "一二三", 30, 40) == []
    assert fit("rounded=1;fontSize=10;", "一二三", 28.8, 40) == []  # 28.8 * 1.05 = 30.24
    assert len(fit("rounded=1;fontSize=10;", "一二三", 28.2, 40)) == 1  # 28.2 * 1.05 = 29.61


def test_text_fit_ellipse_and_rhombus():
    assert fit("ellipse;fontSize=12;", "一二", 60, 40) == []
    assert len(fit("ellipse;fontSize=12;", "一二三四", 30, 40)) == 1
    (i,) = fit("ellipse;fontSize=12;", "一\n二\n三\n四", 60, 40)
    assert "height needs" in i.message and "width" not in i.message
    assert fit("rhombus;fontSize=12;", "一二三", 60, 40) == []
    assert len(fit("rhombus;fontSize=12;", "一二三四", 60, 40)) == 1
