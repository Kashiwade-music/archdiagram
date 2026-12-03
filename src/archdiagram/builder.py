"""Build .drawio diagrams in code.

Coordinates are page coordinates (absolute), also for shapes inside a container: the builder stores them relative
to the parent, so the container can be dragged in draw.io together with its contents.

Every shape has a `name`; its id is `<page key>.<name>`, or `<parent id>.<name>` inside a parent. Shape methods
return a `Shape` (its id and absolute box), which you pass on as `parent=` or as an edge end.

All shape methods share one form:

    page.<shape>(name, label, x, y, w, h=None, *, parent=None, kind=None, style="", ...)

h=None sizes the shape to its label (see textfit). `kind` picks the colours from the theme. `style` is a draw.io
style string applied last, so it overrides everything else.
"""

from __future__ import annotations

import math
import os
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal, NamedTuple, TypedDict, Unpack

from .drawio import LAYER_ID, Box, Cell, PageData, Point, Style, dumps, parse_style, save
from .textfit import Font, measure
from .theme import Theme

KEY_RE = re.compile(r"[a-z][a-z0-9-]*")  # a page key: the first part of every id on the page
NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")  # one part of an id
LEGEND = "legend"  # edges whose id has `.legend.` are free sample lines (lint does not ask them to connect)

_FRAME = parse_style(
    "rounded=1;arcSize=3;container=1;collapsible=0;recursiveResize=0;verticalAlign=top;"
    "spacingLeft=10;spacingTop=4;fontSize=13;fontStyle=1;"
)
_NODE = parse_style("rounded=1;arcSize=12;fontSize=12;fontStyle=1;")
_BADGE = parse_style("rounded=1;arcSize=40;fontSize=11;")
_RULE = parse_style("rounded=1;fontSize=11;")
_MARK = parse_style("ellipse;fontSize=12;fontStyle=1;fillColor=#ffffff;strokeWidth=2;")
_ELLIPSE = parse_style("ellipse;fontSize=13;fontStyle=1;strokeWidth=2;")
_DIAMOND = parse_style("rhombus;fontSize=11;")
_CYLINDER = parse_style("shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=8;fontSize=11;fontStyle=1;")
_DOCUMENT = parse_style("shape=document;boundedLbl=1;size=0.18;fontSize=11;fontStyle=1;")
_WINDOW = parse_style(
    "swimlane;startSize=18;fontSize=10;fontStyle=1;swimlaneFillColor=#ffffff;rounded=0;collapsible=0;"
)
_ACTOR = parse_style(
    "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;outlineConnect=0;fontSize=12;fontStyle=1;"
    "strokeWidth=2;"
)
_TEXT = parse_style("text;verticalAlign=middle;strokeColor=none;fillColor=none;")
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
        """The page as draw.io cells: the root and layer, the shapes, then the edges (so lines are drawn on top)."""
        return PageData(self.key, self.name, [*PageData.base_cells(), *self._vertices, *self._edges])

    # ------------------------------------------------------------ the core
    def _new_id(self, name: str, parent: Shape | None) -> str:
        if not NAME_RE.fullmatch(name):
            raise ValueError(f"name {name!r} must be lowercase ASCII letters, digits, '-' or '_'")
        cid = f"{parent.id if parent else self.key}.{name}"
        if cid in self._cells:
            raise ValueError(f"id {cid!r} is already used on page {self.key!r}")
        return cid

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
        x: float,
        y: float,
        w: float,
        h: float | None,
        style: Style,
        parent: Shape | None,
        min_h: float = 0.0,
    ) -> Shape:
        if parent is not None and self._shapes.get(parent.id) != parent:
            raise ValueError(f"parent {parent.id!r} is not a shape of page {self.key!r}")
        cid = self._new_id(name, parent)
        if h is None:
            h = max(min_h, _fit_height(label, style, w))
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
        x: float,
        y: float,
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
        return self._vertex(name, label, x, y, w, h, st, parent)

    def node(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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
        """A rounded box with a bold label. fill=True fills it with the kind's colour (otherwise white)."""
        st = self._style(
            {**_NODE, **self._colors(kind, fill)}, wrap=wrap, dashed=dashed, proposed=proposed, style=style
        )
        return self._vertex(name, label, x, y, w, h, st, parent)

    def text(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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
        return self._vertex(name, label, x, y, w, h, self._style(base, wrap=wrap, style=style), parent)

    def badge(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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
        return self._vertex(name, label, x, y, w, h, st, parent, min_h=30)

    def rule(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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

        The mark is `<name>-mark`, mark_dy below the box's top edge. A ✕ box is dashed.
        """
        color = self.theme.good if good else self.theme.bad
        box = self._style(
            {**_RULE, "fillColor": "#ffffff", "strokeColor": color}, wrap=wrap, dashed=not good, style=style
        )
        box_h = max(40.0, _fit_height(label, box, w - 30)) if h is None else h
        mark = {**_MARK, "strokeColor": color, "fontColor": color}
        self._new_id(name, parent)  # fail before drawing the mark when the box's name is taken
        self._vertex(f"{name}-mark", "✓" if good else "✕", x, y + mark_dy, 22, 22, mark, parent)
        return self._vertex(name, label, x + 30, y, w - 30, box_h, box, parent)

    def ellipse(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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
        return self._vertex(name, label, x, y, w, h, st, parent)

    def diamond(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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
        return self._vertex(name, label, x, y, w, h, st, parent)

    def cylinder(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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
        return self._vertex(name, label, x, y, w, h, st, parent)

    def document(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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
        return self._vertex(name, label, x, y, w, h, st, parent)

    def window(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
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
        return self._vertex(name, label, x, y, w, h, st, parent)

    def actor(
        self,
        name: str,
        label: str,
        x: float,
        y: float,
        w: float = 26,
        h: float | None = 50,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        style: str = "",
    ) -> Shape:
        """A person, with the label below the figure."""
        return self._vertex(
            name, label, x, y, w, h, self._style({**_ACTOR, **self._colors(kind, False)}, style=style), parent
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
        points: waypoints in page coordinates. both: arrowheads at both ends. straight: no orthogonal routing.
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
        x: float,
        y: float,
        *,
        parent: Shape | None = None,
        kind: str | None = None,
        style: str = "",
    ) -> Box:
        """A legend entry: a 40 px sample line of an edge kind at height y, then its label.

        The line is `<page key>.legend.<name>` (lint does not ask it to connect); the label is `legend-<name>`.
        Returns the box around both.
        """
        cid = f"{self.key}.{LEGEND}.{name}"
        if not NAME_RE.fullmatch(name) or cid in self._cells:
            raise ValueError(f"legend name {name!r} is invalid or already used")
        st = {**parse_style(self.theme.edge_base), **parse_style(self.theme.edge(kind)), **parse_style(style)}
        font = Font(11)
        w = max(120.0, math.ceil(measure(label, font, pad=False)[0]))
        text = self.text(f"legend-{name}", label, x + 46, y - 9, w, 18, parent=parent, size=11)
        cell = Cell(id=cid, parent=LAYER_ID, style=st, edge=True, source_point=(x, y), target_point=(x + 40, y))
        self._edges.append(cell)
        self._cells[cid] = cell
        return Box(x, text.y, text.right - x, text.h)

    # ------------------------------------------------------------ figures
    def stack(self, x: float, y: float, w: float, *, gap: float = 6, parent: Shape | None = None) -> Stack:
        """Shapes placed one below another from (x, y), w wide and `gap` apart. See Stack."""
        return Stack(self, x, y, w, gap=gap, parent=parent)

    def table(
        self,
        name: str,
        x: float,
        y: float,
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
        lefts = [x + sum(c.width for c in cols[:i]) for i in range(len(cols))]
        label_style = {**_NODE, "whiteSpace": "wrap"}
        for c, cx in zip(cols, lefts, strict=True):
            self.node(f"{name}-col-{c.key}", c.title, cx, y, c.width, head_h, parent=parent, kind=c.kind, fill=True)
        top = y + head_h + gap
        for r in rws:
            row_h = r.h
            if row_h is None:
                row_h = _fit_height(r.label, label_style, cols[0].width)
                for c, (text, _) in zip(cols[1:], r.cells, strict=True):
                    row_h = max(row_h, _fit_height(text, _BADGE, c.width - 2 * inset) + 2 * vpad)
            self.node(
                f"{name}-{r.key}", r.label, x, top, cols[0].width, row_h, parent=parent, kind=cols[0].kind, wrap=True
            )
            for c, cx, (text, kind) in zip(cols[1:], lefts[1:], r.cells, strict=True):
                self.badge(
                    f"{name}-{r.key}-{c.key}",
                    text,
                    cx + inset,
                    top + vpad,
                    c.width - 2 * inset,
                    row_h - 2 * vpad,
                    parent=parent,
                    kind=kind,
                )
            top += row_h + gap
        return Box(x, y, sum(c.width for c in cols), (top - gap if rws else y + head_h) - y)

    def lanes(
        self,
        name: str,
        x: float,
        y: float,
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
               above and below; consecutive steps are joined by an edge of edge_kind.
        Ids: <name>-lane-<key> (titles), <name>-step-<n> (steps).
        """
        cols: dict[str, tuple[float, Column]] = {}
        cx = x
        for lane in map(_column, lanes):
            cols[lane.key] = (cx, lane)
            cx += lane.width + col_gap
        for key, _ in steps:
            if key not in cols:
                raise ValueError(f"step in unknown lane {key!r}")
        for lx, lane in cols.values():
            self.node(
                f"{name}-lane-{lane.key}",
                lane.title,
                lx,
                y,
                lane.width,
                head_h,
                parent=parent,
                kind=lane.kind,
                fill=True,
            )
        top = y + head_h + gap
        prev: Shape | None = None
        for n, (key, text) in enumerate(steps, start=1):
            lx, lane = cols[key]
            label = f"{step_number(n)} {text}"
            h = _fit_height(label, {**_NODE, "whiteSpace": "wrap"}, lane.width) + 2 * step_pad
            step = self.node(
                f"{name}-step-{n}", label, lx, top, lane.width, h, parent=parent, kind=lane.kind, wrap=True
            )
            if prev is not None:
                self.edge(prev, step, kind=edge_kind, exit=(0.5, 1), entry=(0.5, 0))
            prev = step
            top = step.bottom + gap
        bottom = prev.bottom if prev else y + head_h
        return Box(x, y, cx - col_gap - x if cols else 0, bottom - y)

    def ladder(
        self,
        name: str,
        x: float,
        y: float,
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
        lf = self.frame(f"{name}-left", left[0], x, y, lane_w, h, parent=parent, kind=left[1], align="center")
        rf = self.frame(
            f"{name}-right", right[0], x + width - lane_w, y, lane_w, h, parent=parent, kind=right[1], align="center"
        )
        for i, m in enumerate(messages):
            if m is None:
                continue
            f = (head_h + i * row + row / 2) / h  # the same fraction on both lanes keeps the arrow horizontal
            if m[0] == ">":
                self.edge(lf, rf, m[1], kind=edge_kind, exit=(1, f), entry=(0, f))
            else:
                self.edge(rf, lf, m[1], kind=edge_kind, exit=(0, f), entry=(1, f))
        return Box(x, y, width, h)

    # ------------------------------------------------------------ restructuring
    def adopt(self, frame: Shape) -> list[Shape]:
        """Make the shapes lying inside `frame` its children, so they move with it. Returns them.

        Only the frame's siblings (shapes with the same parent) are taken; they keep their place and their ids.
        The frame is moved behind them. Use it to draw a frame around shapes after drawing them.
        """
        fcell = self._cells.get(frame.id)
        if fcell is None or not fcell.vertex or not fcell.container:
            raise ValueError(f"{frame.id!r} is not a container on page {self.key!r}")
        inside = [
            c
            for c in self._vertices
            if c is not fcell and c.parent == fcell.parent and frame.contains(self._shapes[c.id])
        ]
        if not inside:
            return []
        for c in inside:
            s = self._shapes[c.id]
            c.parent, c.x, c.y = frame.id, s.x - frame.x, s.y - frame.y
        self._vertices.remove(fcell)
        self._vertices.insert(self._vertices.index(inside[0]), fcell)
        return [self._shapes[c.id] for c in inside]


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

    def _at(self, w: float | None, dx: float) -> tuple[float, float, float]:
        return self.x + dx, self.y, self.w if w is None else w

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
        return self._placed(self.page.node(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.frame(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.text(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.badge(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.rule(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.ellipse(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.diamond(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.cylinder(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.document(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)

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
        return self._placed(self.page.window(name, label, *self._at(w, dx), h, parent=self.parent, **kw), gap)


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
