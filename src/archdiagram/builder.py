"""Build .drawio diagrams in code.

A shape goes at `at`: its top-left corner (x, y) in page coordinates, or a place next to or inside a shape already
drawn (right_of / left_of / below / above / inside, see layout). Inside a container the builder stores coordinates
relative to the parent, so the container can be dragged in draw.io together with its contents. Edges are stored
the same way, under the innermost shape that holds both their ends, so their waypoints move with that shape.

Every shape has a `name`; its id is `<page key>.<name>`, or `<parent id>.<name>` inside a parent. Shape methods
return a `Shape` (its id and absolute box), which you pass on as `parent=` or as an edge end.

All shape methods share one form:

    page.<shape>(name, label, at, w, h=None, *, parent=None, kind=None, style="", ...)

h=None sizes the shape to its label (see textfit). `kind` picks the colours from the theme. `style` is a draw.io
style string applied last, so it overrides everything else. `group` draws a frame around shapes already drawn.
"""

from __future__ import annotations

import math
import os
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Literal, NamedTuple, TypedDict, Unpack

from .drawio import LAYER_ID, Box, Cell, PageData, Point, Style, dumps, parse_style, save
from .layout import At, Place
from .textfit import Font, measure
from .theme import Theme

type HeadingLevel = Literal[1, 2, 3]  # 1: the diagram's title, 2: a section, 3: a part of a section

KEY_RE = re.compile(r"[a-z][a-z0-9-]*")  # a page key: the first part of every id on the page
NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")  # one part of an id
LEGEND = "legend"  # edges whose id has `.legend.` are free sample lines (lint does not ask them to connect)

_FRAME = parse_style(
    "rounded=1;arcSize=3;container=1;collapsible=0;recursiveResize=0;verticalAlign=top;"
    "spacingLeft=10;spacingTop=4;fontSize=13;fontStyle=1;"
)
_NODE = parse_style("rounded=1;arcSize=12;fontSize=12;")
_BADGE = parse_style("rounded=1;arcSize=40;fontSize=11;")
_RULE = parse_style("rounded=1;fontSize=11;")
_MARK = parse_style("ellipse;fontSize=12;fontStyle=1;fillColor=#ffffff;strokeWidth=2;")
_ELLIPSE = parse_style("ellipse;fontSize=13;strokeWidth=2;")
_DIAMOND = parse_style("rhombus;fontSize=11;")
_CYLINDER = parse_style("shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=8;fontSize=11;")
_DOCUMENT = parse_style("shape=document;boundedLbl=1;size=0.18;fontSize=11;")
_WINDOW = parse_style(
    "swimlane;startSize=18;fontSize=10;fontStyle=1;swimlaneFillColor=#ffffff;rounded=0;collapsible=0;"
)
_ACTOR = parse_style(
    "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;outlineConnect=0;fontSize=12;strokeWidth=2;"
)
_TEXT = parse_style("text;verticalAlign=middle;strokeColor=none;fillColor=none;")
_HEAD = "fontStyle=1;"  # the column / lane titles of table and lanes: bold, over regular-weight rows and steps
HEADING_SIZES: Mapping[HeadingLevel, float] = MappingProxyType({1: 18, 2: 15, 3: 13})  # headings are bold
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


def step_number(n: int) -> str:
    """①…⑳, then (21), (22), …"""
    return _CIRCLED[n - 1] if 1 <= n <= len(_CIRCLED) else f"({n})"


@dataclass(frozen=True, slots=True)
class Shape(Box):
    """A placed shape: its id and its box in page coordinates."""

    id: str = field(kw_only=True)

    def __str__(self) -> str:
        return self.id


type End = Shape | str  # an edge end: a Shape, or the id of a cell


class Column(NamedTuple):
    """A column of `table`, or a lane of `lanes`."""

    key: str
    title: str
    width: float
    kind: str | None = None


class Row(NamedTuple):
    """A row of `table`: a label, then one (text, kind) cell per column after the first. h=None fits the text."""

    key: str
    label: str
    cells: Sequence[tuple[str, str | None]]
    h: float | None = None


type ColumnSpec = Column | tuple[str, str, float] | tuple[str, str, float, str | None]
type Cells = Sequence[tuple[str, str | None]]
type RowSpec = Row | tuple[str, str, Cells] | tuple[str, str, Cells, float | None]
type Message = tuple[Literal[">", "<"], str]


class ShapeOptions(TypedDict, total=False):
    """Keywords of ellipse, diamond, cylinder, document and window (for Stack)."""

    kind: str | None
    fill: bool
    dashed: bool
    proposed: bool
    style: str


class FrameOptions(ShapeOptions, total=False):
    align: str


class NodeOptions(ShapeOptions, total=False):
    wrap: bool


class TextOptions(TypedDict, total=False):
    size: float
    bold: bool
    color: str | None
    align: str
    wrap: bool
    style: str


class HeadingOptions(TypedDict, total=False):
    level: HeadingLevel
    color: str | None
    align: str
    wrap: bool
    style: str


class BadgeOptions(TypedDict, total=False):
    kind: str | None
    wrap: bool
    dashed: bool
    style: str


class RuleOptions(TypedDict, total=False):
    good: bool
    wrap: bool
    mark_dy: float
    style: str


def _column(c: ColumnSpec) -> Column:
    if isinstance(c, Column):
        return c
    if len(c) == 3:
        return Column(c[0], c[1], c[2])
    return Column(c[0], c[1], c[2], c[3])


def _row(r: RowSpec) -> Row:
    if isinstance(r, Row):
        return r
    if len(r) == 3:
        return Row(r[0], r[1], r[2])
    return Row(r[0], r[1], r[2], r[3])


def _ref(end: End) -> str:
    return end.id if isinstance(end, Shape) else end


def _num(v: float) -> str:
    return str(v) if isinstance(v, int) else repr(float(v)).removesuffix(".0")


def _fit_height(label: str, style: Style, w: float) -> float:
    """The height a box w wide in this style needs for the label, padding included."""
    return measure(label, Font.of(style), w)[1]


class Page:
    """One page of a Diagram. Make it with `Diagram.page`."""

    def __init__(self, key: str, name: str, theme: Theme) -> None:
        self.key = key
        self.name = name
        self.theme = theme
        self._vertices: list[Cell] = []  # in drawing order (later is on top)
        self._edges: list[Cell] = []  # drawn above every vertex
        self._cells: dict[str, Cell] = {}
        self._shapes: dict[str, Shape] = {}
        self._legend_labels: dict[str, str] = {}  # legend line id -> its label's id: the line goes where the label is

    def __repr__(self) -> str:
        return f"Page({self.key!r}, {self.name!r}, {len(self._vertices)} shapes, {len(self._edges)} edges)"

    # ------------------------------------------------------------ queries
    def __getitem__(self, cid: str) -> Shape:
        """The shape with this id."""
        return self._shapes[cid]

    def __contains__(self, cid: object) -> bool:
        return cid in self._cells

    @property
    def shapes(self) -> list[Shape]:
        """Every shape, in drawing order."""
        return [self._shapes[c.id] for c in self._vertices]

    def bounds(self) -> Box | None:
        """The box around every shape, or None on an empty page."""
        if not self._shapes:
            return None
        s = self._shapes.values()
        x, y = min(b.x for b in s), min(b.y for b in s)
        return Box(x, y, max(b.right for b in s) - x, max(b.bottom for b in s) - y)

    def data(self) -> PageData:
        """The page as draw.io cells: the root and layer, the shapes, then the edges (so lines are drawn on top).

        Each edge goes under the innermost shape holding both its ends (one end itself, when it holds the other;
        the layer when nothing does), with its points relative to that shape, as draw.io does when you connect
        shapes. It is decided here, not when the edge is drawn, because `group` can change parents later.
        """
        edges = [self._edge_cell(c) for c in self._edges]
        return PageData(self.key, self.name, [*PageData.base_cells(), *self._vertices, *edges])

    def _chain(self, cid: str | None) -> list[str]:
        """The id and the ids of the shapes above it, then the layer. Just the layer for an id not on the page."""
        out: list[str] = []
        c = self._cells.get(cid or "")
        while c is not None and c.vertex:
            out.append(c.id)
            c = self._cells.get(c.parent or "")
        out.append(LAYER_ID)
        return out

    def _edge_cell(self, c: Cell) -> Cell:
        """An edge as stored: under its parent (see data), with geometry relative to it. `c` is in page coordinates."""
        if c.id in self._legend_labels:
            parent = self._cells[self._legend_labels[c.id]].parent or LAYER_ID
        else:
            holds_target = set(self._chain(c.target))
            parent = next(p for p in self._chain(c.source) if p in holds_target)
        if parent == LAYER_ID:
            return c
        ox, oy = self._shapes[parent].x, self._shapes[parent].y

        def move(p: Point) -> Point:
            return p[0] - ox, p[1] - oy

        return replace(
            c,
            parent=parent,
            points=[move(p) for p in c.points],
            source_point=c.source_point and move(c.source_point),
            target_point=c.target_point and move(c.target_point),
        )

    # ------------------------------------------------------------ the core
    def _new_id(self, name: str, parent: Shape | None) -> str:
        if not NAME_RE.fullmatch(name):
            raise ValueError(f"name {name!r} must be lowercase ASCII letters, digits, '-' or '_'")
        cid = f"{parent.id if parent else self.key}.{name}"
        if cid in self._cells:
            raise ValueError(f"id {cid!r} is already used on page {self.key!r}")
        return cid

    def _point(self, at: At, w: float, h: float) -> Point:
        """The top-left corner of a w x h shape placed at `at`."""
        return at.point(w, h, self.theme.gap) if isinstance(at, Place) else at

    def _check_parent(self, parent: Shape | None) -> None:
        if parent is not None and self._shapes.get(parent.id) != parent:
            raise ValueError(f"parent {parent.id!r} is not a shape of page {self.key!r}")

    def _colors(self, kind: str | None, fill: bool) -> Style:
        fill_color, stroke = self.theme.color(kind)
        return {"fillColor": fill_color if fill else "#ffffff", "strokeColor": stroke}

    def _style(
        self, base: Style, *, wrap: bool = False, dashed: bool = False, proposed: bool = False, style: str = ""
    ) -> Style:
        """base, then the flags, then the theme's proposed style, then `style` (which overrides everything)."""
        s = dict(base)
        if wrap:
            s["whiteSpace"] = "wrap"
        if dashed:
            s["dashed"] = "1"
        if proposed:
            s |= parse_style(self.theme.proposed)
        return s | parse_style(style)

    def _vertex(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None,
        style: Style,
        parent: Shape | None,
        min_h: float = 0.0,
    ) -> Shape:
        self._check_parent(parent)
        cid = self._new_id(name, parent)
        if h is None:
            h = max(min_h, _fit_height(label, style, w))
        x, y = self._point(at, w, h)
        px, py = (parent.x, parent.y) if parent else (0.0, 0.0)
        cell = Cell(
            id=cid,
            parent=parent.id if parent else LAYER_ID,
            value=label,
            style=style,
            vertex=True,
            x=x - px,
            y=y - py,
            w=w,
            h=h,
        )
        shape = Shape(x, y, w, h, id=cid)
        self._vertices.append(cell)
        self._cells[cid] = cell
        self._shapes[cid] = shape
        return shape

    # ------------------------------------------------------------ shapes
    def frame(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        fill: bool = True,
        align: str = "left",
        dashed: bool = False,
        proposed: bool = False,
        style: str = "",
    ) -> Shape:
        """A container with its title at the top. Shapes made with parent=<the frame> move with it."""
        base = {**_FRAME, "align": align, **self._colors(kind, fill)}
        st = self._style(base, dashed=dashed, proposed=proposed, style=style)
        return self._vertex(name, label, at, w, h, st, parent)

    def node(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        fill: bool = False,
        wrap: bool = False,
        dashed: bool = False,
        proposed: bool = False,
        style: str = "",
    ) -> Shape:
        """A rounded box. fill=True fills it with the kind's colour (otherwise white)."""
        st = self._style(
            {**_NODE, **self._colors(kind, fill)}, wrap=wrap, dashed=dashed, proposed=proposed, style=style
        )
        return self._vertex(name, label, at, w, h, st, parent)

    def text(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        size: float = 12,
        bold: bool = False,
        color: str | None = None,
        align: str = "left",
        wrap: bool = False,
        style: str = "",
    ) -> Shape:
        """A label without a border."""
        base = {
            **_TEXT,
            "align": align,
            "fontSize": _num(size),
            "fontStyle": "1" if bold else "0",
            "fontColor": color or self.theme.text_color,
        }
        return self._vertex(name, label, at, w, h, self._style(base, wrap=wrap, style=style), parent)

    def heading(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        level: HeadingLevel = 1,
        color: str | None = None,
        align: str = "left",
        wrap: bool = False,
        style: str = "",
    ) -> Shape:
        """A bold title without a border, sized by level (HEADING_SIZES): 1 for the diagram, 2 for a section, 3 for
        a part of a section. Shape labels are regular weight and frame titles are 13 bold, between levels 2 and 3."""
        if level not in HEADING_SIZES:
            raise ValueError(f"heading level must be 1, 2 or 3, not {level!r}")
        size = HEADING_SIZES[level]
        return self.text(
            name, label, at, w, h, parent=parent, size=size, bold=True, color=color, align=align, wrap=wrap, style=style
        )

    def badge(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        wrap: bool = False,
        dashed: bool = False,
        style: str = "",
    ) -> Shape:
        """A filled, round-cornered tag. At least 30 high."""
        st = self._style({**_BADGE, **self._colors(kind, True)}, wrap=wrap, dashed=dashed, style=style)
        return self._vertex(name, label, at, w, h, st, parent, min_h=30)

    def rule(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        good: bool = True,
        wrap: bool = False,
        mark_dy: float = 9,
        style: str = "",
    ) -> Shape:
        """A ✓ (good) or ✕ mark, then a box w - 30 wide that is at least 40 high. Returns the box.

        `at` places the whole rule (w wide). The mark is `<name>-mark`, mark_dy below the box's top edge.
        A ✕ box is dashed.
        """
        color = self.theme.good if good else self.theme.bad
        box = self._style(
            {**_RULE, "fillColor": "#ffffff", "strokeColor": color}, wrap=wrap, dashed=not good, style=style
        )
        box_h = max(40.0, _fit_height(label, box, w - 30)) if h is None else h
        x, y = self._point(at, w, box_h)
        mark = {**_MARK, "strokeColor": color, "fontColor": color}
        self._new_id(name, parent)  # fail before drawing the mark when the box's name is taken
        self._vertex(f"{name}-mark", "✓" if good else "✕", (x, y + mark_dy), 22, 22, mark, parent)
        return self._vertex(name, label, (x + 30, y), w - 30, box_h, box, parent)

    def ellipse(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        fill: bool = True,
        dashed: bool = False,
        proposed: bool = False,
        style: str = "",
    ) -> Shape:
        st = self._style({**_ELLIPSE, **self._colors(kind, fill)}, dashed=dashed, proposed=proposed, style=style)
        return self._vertex(name, label, at, w, h, st, parent)

    def diamond(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        fill: bool = False,
        dashed: bool = False,
        proposed: bool = False,
        style: str = "",
    ) -> Shape:
        """A decision (rhombus)."""
        st = self._style({**_DIAMOND, **self._colors(kind, fill)}, dashed=dashed, proposed=proposed, style=style)
        return self._vertex(name, label, at, w, h, st, parent)

    def cylinder(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        fill: bool = False,
        dashed: bool = False,
        proposed: bool = False,
        style: str = "",
    ) -> Shape:
        """A store (database, queue, buffer)."""
        st = self._style({**_CYLINDER, **self._colors(kind, fill)}, dashed=dashed, proposed=proposed, style=style)
        return self._vertex(name, label, at, w, h, st, parent)

    def document(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        fill: bool = False,
        dashed: bool = False,
        proposed: bool = False,
        style: str = "",
    ) -> Shape:
        """A file or document."""
        st = self._style({**_DOCUMENT, **self._colors(kind, fill)}, dashed=dashed, proposed=proposed, style=style)
        return self._vertex(name, label, at, w, h, st, parent)

    def window(
        self,
        name: str,
        label: str,
        at: At,
        w: float,
        h: float | None = None,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        fill: bool = True,
        dashed: bool = False,
        proposed: bool = False,
        style: str = "",
    ) -> Shape:
        """A window: a title bar in the kind's colour over a white body. It is a container."""
        st = self._style({**_WINDOW, **self._colors(kind, fill)}, dashed=dashed, proposed=proposed, style=style)
        return self._vertex(name, label, at, w, h, st, parent)

    def actor(
        self,
        name: str,
        label: str,
        at: At,
        w: float = 26,
        h: float | None = 50,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        style: str = "",
    ) -> Shape:
        """A person, with the label below the figure."""
        return self._vertex(
            name, label, at, w, h, self._style({**_ACTOR, **self._colors(kind, False)}, style=style), parent
        )

    # ------------------------------------------------------------ edges
    def edge(
        self,
        src: End,
        dst: End,
        label: str = "",
        *,
        kind: str | None = None,
        exit: Point | None = None,
        entry: Point | None = None,
        points: Iterable[Point] = (),
        both: bool = False,
        straight: bool = False,
        style: str = "",
    ) -> str:
        """An arrow from src to dst. Returns its id, `<page key>.edge.<src>--<dst>` (with -2, -3, … if repeated).

        exit / entry: where it leaves src / enters dst, as fractions of the shape's (width, height).
        points: waypoints in page coordinates, e.g. (frame.x + 16, src.cy). They are stored relative to the shape
        the edge goes under (see data), so they move with it in draw.io.
        both: arrowheads at both ends. straight: no orthogonal routing.
        """
        s, d = _ref(src), _ref(dst)
        local = s.removeprefix(f"{self.key}.") + "--" + d.removeprefix(f"{self.key}.")
        base = cid = f"{self.key}.edge.{local}"
        n = 1
        while cid in self._cells:
            n += 1
            cid = f"{base}-{n}"
        st = {**parse_style(self.theme.edge_base), **parse_style(self.theme.edge(kind))}
        if both:
            st |= {"startArrow": "block", "startFill": "1"}
        if straight:
            st["edgeStyle"] = "none"
        if exit:
            st |= {"exitX": _num(exit[0]), "exitY": _num(exit[1])}
        if entry:
            st |= {"entryX": _num(entry[0]), "entryY": _num(entry[1])}
        st |= parse_style(style)
        cell = Cell(id=cid, parent=LAYER_ID, value=label, style=st, edge=True, source=s, target=d, points=list(points))
        self._edges.append(cell)
        self._cells[cid] = cell
        return cid

    def legend(
        self,
        name: str,
        label: str,
        at: At,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        style: str = "",
    ) -> Box:
        """A legend entry, 18 high: a 40 px sample line of an edge kind, then its label. Returns its box.

        The line is `<page key>.legend.<name>` (lint does not ask it to connect); the label is `legend-<name>`.
        The line goes under the label's parent, so it moves with it.
        """
        cid = f"{self.key}.{LEGEND}.{name}"
        if not NAME_RE.fullmatch(name) or cid in self._cells:
            raise ValueError(f"legend name {name!r} is invalid or already used")
        st = {**parse_style(self.theme.edge_base), **parse_style(self.theme.edge(kind)), **parse_style(style)}
        text_w = max(120.0, math.ceil(measure(label, Font(11), pad=False)[0]))
        x, y = self._point(at, 46 + text_w, 18)
        text = self.text(f"legend-{name}", label, (x + 46, y), text_w, 18, parent=parent, size=11)
        cell = Cell(id=cid, parent=LAYER_ID, style=st, edge=True, source_point=(x, y + 9), target_point=(x + 40, y + 9))
        self._edges.append(cell)
        self._cells[cid] = cell
        self._legend_labels[cid] = text.id
        return Box(x, y, 46 + text_w, 18)

    # ------------------------------------------------------------ figures
    def stack(self, at: At, w: float, *, gap: float = 6, parent: Shape | None = None) -> Stack:
        """Shapes placed one below another from `at`, w wide and `gap` apart. See Stack.

        A Place puts the stack's top-left corner as if the stack had no height yet.
        """
        x, y = self._point(at, w, 0)
        return Stack(self, x, y, w, gap=gap, parent=parent)

    def table(
        self,
        name: str,
        at: At,
        columns: Sequence[ColumnSpec],
        rows: Sequence[RowSpec],
        *,
        parent: Shape | None = None,
        head_h: float = 30,
        gap: float = 6,
        inset: float = 4,
        vpad: float = 5,
    ) -> Box:
        """A header row, then one row per entry: a label in the first column and badges in the others.

        columns: Column(key, title, width, kind); the header cells are filled nodes of `kind`.
        rows: Row(key, label, cells, h=None); cells: one (text, kind) per column after the first. A row with
              h=None is as tall as its tallest label or cell (cells get vpad above and below, inset at the sides).
        Ids: <name>-col-<key> (header), <name>-<key> (row label), <name>-<key>-<column key> (cell).
        """
        cols = [_column(c) for c in columns]
        rws = [_row(r) for r in rows]
        if not cols:
            raise ValueError("a table needs at least one column")
        for r in rws:
            if len(r.cells) != len(cols) - 1:
                raise ValueError(f"row {r.key!r} has {len(r.cells)} cells for {len(cols) - 1} columns")
        self._check_parent(parent)
        label_style = {**_NODE, "whiteSpace": "wrap"}
        heights: list[float] = []
        for r in rws:
            row_h = r.h
            if row_h is None:
                row_h = _fit_height(r.label, label_style, cols[0].width)
                for c, (text, _) in zip(cols[1:], r.cells, strict=True):
                    row_h = max(row_h, _fit_height(text, _BADGE, c.width - 2 * inset) + 2 * vpad)
            heights.append(row_h)
        width = sum(c.width for c in cols)
        height = head_h + sum(h + gap for h in heights)
        x, y = self._point(at, width, height)
        lefts = [x + sum(c.width for c in cols[:i]) for i in range(len(cols))]
        for c, cx in zip(cols, lefts, strict=True):
            self.node(
                f"{name}-col-{c.key}",
                c.title,
                (cx, y),
                c.width,
                head_h,
                parent=parent,
                kind=c.kind,
                fill=True,
                style=_HEAD,
            )
        top = y + head_h + gap
        for r, row_h in zip(rws, heights, strict=True):
            label_w, kind0 = cols[0].width, cols[0].kind
            self.node(f"{name}-{r.key}", r.label, (x, top), label_w, row_h, parent=parent, kind=kind0, wrap=True)
            for c, cx, (text, kind) in zip(cols[1:], lefts[1:], r.cells, strict=True):
                cell_at = (cx + inset, top + vpad)
                cell_w, cell_h = c.width - 2 * inset, row_h - 2 * vpad
                self.badge(f"{name}-{r.key}-{c.key}", text, cell_at, cell_w, cell_h, parent=parent, kind=kind)
            top += row_h + gap
        return Box(x, y, width, (top - gap if rws else y + head_h) - y)

    def lanes(
        self,
        name: str,
        at: At,
        lanes: Sequence[ColumnSpec],
        steps: Sequence[tuple[str, str]],
        *,
        parent: Shape | None = None,
        gap: float = 24,
        head_h: float = 34,
        col_gap: float = 20,
        step_pad: float = 8,
        edge_kind: str | None = None,
    ) -> Box:
        """A swimlane diagram: one column per lane, one row per step, read top to bottom.

        lanes: Column(key, title, width, kind); each title is a filled node, the lanes are col_gap apart.
        steps: (lane key, text). Step n is numbered (①…⑳, (21), …), wrapped to its lane's width, step_pad
               above and below; consecutive steps are joined by an edge of edge_kind: straight down within a
               lane, and to another lane from the side of the step, turning once into the top of the next.
        Ids: <name>-lane-<key> (titles), <name>-step-<n> (steps).
        """
        cols = {c.key: c for c in map(_column, lanes)}
        for key, _ in steps:
            if key not in cols:
                raise ValueError(f"step in unknown lane {key!r}")
        self._check_parent(parent)
        wrap = {**_NODE, "whiteSpace": "wrap"}
        labels = [(cols[key], f"{step_number(n)} {text}") for n, (key, text) in enumerate(steps, start=1)]
        heights = [_fit_height(label, wrap, lane.width) + 2 * step_pad for lane, label in labels]
        width = sum(c.width for c in cols.values()) + col_gap * max(0, len(cols) - 1)
        height = head_h + sum(gap + h for h in heights)
        x, y = self._point(at, width, height)
        lefts: dict[str, float] = {}
        cx = x
        for lane in cols.values():
            lefts[lane.key] = cx
            title = f"{name}-lane-{lane.key}"
            self.node(
                title, lane.title, (cx, y), lane.width, head_h, parent=parent, kind=lane.kind, fill=True, style=_HEAD
            )
            cx += lane.width + col_gap
        top = y + head_h + gap
        prev: Shape | None = None
        for n, ((lane, label), h) in enumerate(zip(labels, heights, strict=True), start=1):
            step_at = (lefts[lane.key], top)
            step = self.node(
                f"{name}-step-{n}", label, step_at, lane.width, h, parent=parent, kind=lane.kind, wrap=True
            )
            if prev is not None:
                side = 0.5 if step.x == prev.x else 1.0 if step.x > prev.x else 0.0
                self.edge(prev, step, kind=edge_kind, exit=(side, 1 if side == 0.5 else 0.5), entry=(0.5, 0))
            prev = step
            top = step.bottom + gap
        return Box(x, y, width, height)

    def ladder(
        self,
        name: str,
        at: At,
        left: tuple[str, str | None],
        right: tuple[str, str | None],
        messages: Sequence[Message | None],
        *,
        parent: Shape | None = None,
        row: float = 34,
        width: float = 900,
        lane_w: float = 200,
        head_h: float = 34,
        edge_kind: str | None = None,
    ) -> Box:
        """Two tall lanes, left and right, with horizontal messages between them, read top to bottom.

        left / right: (title, kind); the lanes are lane_w wide at the two ends of `width`.
        messages: (">" or "<", label), one per row; ">" goes left to right. None leaves the row empty.
        Ids: <name>-left and <name>-right.
        """
        for m in messages:
            if m is not None and m[0] not in ("<", ">"):
                raise ValueError(f"direction must be '>' or '<', not {m[0]!r}")
        h = head_h + len(messages) * row + 10
        x, y = self._point(at, width, h)
        lf = self.frame(f"{name}-left", left[0], (x, y), lane_w, h, parent=parent, kind=left[1], align="center")
        right_at = (x + width - lane_w, y)
        rf = self.frame(f"{name}-right", right[0], right_at, lane_w, h, parent=parent, kind=right[1], align="center")
        for i, m in enumerate(messages):
            if m is None:
                continue
            f = (head_h + i * row + row / 2) / h  # the same fraction on both lanes keeps the arrow horizontal
            if m[0] == ">":
                self.edge(lf, rf, m[1], kind=edge_kind, exit=(1, f), entry=(0, f))
            else:
                self.edge(rf, lf, m[1], kind=edge_kind, exit=(0, f), entry=(1, f))
        return Box(x, y, width, h)

    # ------------------------------------------------------------ groups
    def group(
        self,
        name: str,
        label: str,
        members: Sequence[Shape],
        *,
        pad: float = 20,
        kind: str | None = None,
        fill: bool = True,
        align: str = "left",
        dashed: bool = False,
        proposed: bool = False,
        style: str = "",
    ) -> Shape:
        """A frame around shapes already drawn, which become its children (they move with it in draw.io).

        The frame is `pad` larger than the members on every side, with room for its title above them, and at
        least as wide as the title. The members must share one parent, which becomes the frame's parent; they
        keep their places and their ids. The frame is drawn behind them.
        """
        if not members:
            raise ValueError("a group needs at least one member")
        for m in members:
            self._check_parent(m)
        parents = {self._cells[m.id].parent for m in members}
        if len(parents) != 1:
            raise ValueError(
                f"the members of group {name!r} have different parents: {', '.join(sorted(map(str, parents)))}"
            )
        (parent_id,) = parents
        parent = self._shapes.get(parent_id or "")
        st = self._style(
            {**_FRAME, "align": align, **self._colors(kind, fill)}, dashed=dashed, proposed=proposed, style=style
        )
        bx, by = min(m.x for m in members), min(m.y for m in members)
        bw, bh = max(m.right for m in members) - bx, max(m.bottom for m in members) - by
        font = Font.of(st)
        title_w, title_h = measure(label, font, pad=False) if label.strip() else (0.0, 0.0)
        title_w += float(st.get("spacingLeft") or 0) + pad
        title_h += float(st.get("spacingTop") or 0) if title_h else 0.0
        frame = self._vertex(
            name, label, (bx - pad, by - pad - title_h), max(bw + 2 * pad, title_w), bh + 2 * pad + title_h, st, parent
        )
        fcell = self._vertices.pop()
        ids = {m.id for m in members}
        first = next(i for i, c in enumerate(self._vertices) if c.id in ids)
        self._vertices.insert(first, fcell)
        for m in members:
            c = self._cells[m.id]
            c.parent, c.x, c.y = frame.id, m.x - frame.x, m.y - frame.y
        return frame


class Stack:
    """Shapes placed one below another, at the same x and width.

    Each shape goes at `y`; after it, `y` moves to its bottom plus `gap`. Every method takes the Page method's
    (name, label) and h=None, then w (the width), dx (a shift of the left edge), gap (the space after this
    shape) and the Page method's other keywords. `bottom` is the bottom edge of the last shape (or the start y).
    take(h) reserves room for something placed by hand and returns its top; space(dy) adds room.
    """

    def __init__(self, page: Page, x: float, y: float, w: float, *, gap: float = 6, parent: Shape | None = None):
        self.page, self.parent = page, parent
        self.x, self.y, self.w, self.gap = x, y, w, gap
        self.bottom = y

    def take(self, h: float, *, gap: float | None = None) -> float:
        top = self.y
        self.bottom = top + h
        self.y = self.bottom + (self.gap if gap is None else gap)
        return top

    def space(self, dy: float) -> None:
        self.y += dy

    def _at(self, dx: float) -> Point:
        return self.x + dx, self.y

    def _w(self, w: float | None) -> float:
        return self.w if w is None else w

    def _placed(self, shape: Shape, gap: float | None) -> Shape:
        self.take(shape.bottom - self.y, gap=gap)
        return shape

    def node(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[NodeOptions],
    ) -> Shape:
        return self._placed(self.page.node(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def frame(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[FrameOptions],
    ) -> Shape:
        return self._placed(self.page.frame(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def text(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[TextOptions],
    ) -> Shape:
        return self._placed(self.page.text(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def heading(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[HeadingOptions],
    ) -> Shape:
        return self._placed(self.page.heading(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def badge(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[BadgeOptions],
    ) -> Shape:
        return self._placed(self.page.badge(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def rule(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[RuleOptions],
    ) -> Shape:
        return self._placed(self.page.rule(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def ellipse(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[ShapeOptions],
    ) -> Shape:
        return self._placed(self.page.ellipse(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def diamond(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[ShapeOptions],
    ) -> Shape:
        return self._placed(self.page.diamond(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def cylinder(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[ShapeOptions],
    ) -> Shape:
        return self._placed(self.page.cylinder(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def document(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[ShapeOptions],
    ) -> Shape:
        return self._placed(self.page.document(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)

    def window(
        self,
        name: str,
        label: str,
        h: float | None = None,
        *,
        w: float | None = None,
        dx: float = 0,
        gap: float | None = None,
        **kw: Unpack[ShapeOptions],
    ) -> Shape:
        return self._placed(self.page.window(name, label, self._at(dx), self._w(w), h, parent=self.parent, **kw), gap)


class Diagram:
    """A .drawio file being built: pages in order, all in one Theme."""

    def __init__(self, theme: Theme | None = None) -> None:
        self.theme = theme or Theme()
        self._pages: dict[str, Page] = {}

    def page(self, key: str, name: str | None = None) -> Page:
        """Add a page. `key` starts every id on it (lowercase ASCII, digits, '-'); `name` is its tab title."""
        name = key if name is None else name
        if not KEY_RE.fullmatch(key):
            raise ValueError(f"page key {key!r} must be lowercase ASCII letters, digits or '-', starting with a letter")
        if key in self._pages:
            raise ValueError(f"page key {key!r} is already used")
        if not name or any(p.name == name for p in self._pages.values()):
            raise ValueError(f"page name {name!r} is empty or already used")
        page = self._pages[key] = Page(key, name, self.theme)
        return page

    @property
    def pages(self) -> list[Page]:
        return list(self._pages.values())

    def data(self) -> list[PageData]:
        return [p.data() for p in self._pages.values()]

    def dumps(self) -> str:
        """The .drawio file as text."""
        return dumps(self.data())

    def save(self, path: str | os.PathLike[str]) -> None:
        """Write the .drawio file (plain XML, UTF-8, LF)."""
        save(path, self.data())
