"""The draw.io file model: cells, pages, styles, and reading / writing .drawio files.

`load` reads plain and compressed pages, `<object>` / `<UserObject>` wrappers and bare `<mxGraphModel>` files.
`dumps` / `save` always write plain (uncompressed) XML, which diffs well in version control.
"""

from __future__ import annotations

import base64
import os
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

type Style = dict[str, str | None]
type Point = tuple[float, float]

ROOT_ID = "0"
LAYER_ID = "1"
EPS = 0.5  # px; geometry closer than this counts as touching, not overlapping or sticking out


@lru_cache(maxsize=1024)
def _parse_style(s: str) -> tuple[tuple[str, str | None], ...]:
    out: dict[str, str | None] = {}
    for part in s.split(";"):
        part = part.strip()
        if part:
            k, eq, v = part.partition("=")
            out[k] = v if eq else None
    return tuple(out.items())


def parse_style(s: str | None) -> Style:
    """'rounded=1;ellipse;fillColor=#fff' -> {'rounded': '1', 'ellipse': None, 'fillColor': '#fff'}"""
    return dict(_parse_style(s)) if s else {}


def format_style(style: Style) -> str:
    """The inverse of parse_style."""
    return "".join(f"{k};" if v is None else f"{k}={v};" for k, v in style.items())


@dataclass(frozen=True, slots=True)
class Box:
    """An axis-aligned rectangle in page coordinates."""

    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        """The x of the centre."""
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        """The y of the centre."""
        return self.y + self.h / 2

    @property
    def center(self) -> Point:
        return self.cx, self.cy

    def contains(self, other: Box, eps: float = EPS) -> bool:
        return (
            self.x - eps <= other.x
            and self.y - eps <= other.y
            and other.right <= self.right + eps
            and other.bottom <= self.bottom + eps
        )

    def overlaps(self, other: Box, eps: float = EPS) -> bool:
        return (
            min(self.right, other.right) - max(self.x, other.x) > eps
            and min(self.bottom, other.bottom) - max(self.y, other.y) > eps
        )


@dataclass(slots=True)
class Cell:
    """One mxCell. Geometry (a vertex's x / y, an edge's points and end points) is relative to the parent
    vertex's top-left corner; under a layer it is in page coordinates."""

    id: str
    parent: str | None = None
    value: str = ""
    style: Style = field(default_factory=dict[str, str | None])
    vertex: bool = False
    edge: bool = False
    source: str | None = None
    target: str | None = None
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    relative: bool = False  # relative geometry: an edge label placed along its edge, not a shape of its own
    points: list[Point] = field(default_factory=list[Point])
    source_point: Point | None = None
    target_point: Point | None = None

    @property
    def structural(self) -> bool:
        """The root cell and the layers: neither a vertex nor an edge."""
        return not self.vertex and not self.edge

    @property
    def container(self) -> bool:
        return self.style.get("container") == "1" or "swimlane" in self.style


@dataclass(slots=True)
class PageData:
    """One page (a `<diagram>` element) of a .drawio file."""

    key: str
    name: str
    cells: list[Cell] = field(default_factory=list[Cell])
    compressed: bool = False  # stored compressed in the file it was loaded from

    @staticmethod
    def base_cells() -> list[Cell]:
        """The root cell and the default layer that every page starts with."""
        return [Cell(id=ROOT_ID), Cell(id=LAYER_ID, parent=ROOT_ID)]


# ---------------------------------------------------------------- reading


def _num(v: str | None) -> float:
    return float(v) if v else 0.0


def _point(el: ET.Element) -> Point:
    return _num(el.get("x")), _num(el.get("y"))


def _cell(el: ET.Element, wrapper: ET.Element | None) -> Cell:
    # <object id=".." label=".."><mxCell .../></object>: id and label live on the wrapper
    c = Cell(
        id=(wrapper if wrapper is not None else el).get("id", ""),
        parent=el.get("parent"),
        value=wrapper.get("label", "") if wrapper is not None else el.get("value", ""),
        style=parse_style(el.get("style")),
        vertex=el.get("vertex") == "1",
        edge=el.get("edge") == "1",
        source=el.get("source"),
        target=el.get("target"),
    )
    g = el.find("mxGeometry")
    if g is not None:
        c.x, c.y, c.w, c.h = (_num(g.get(k)) for k in ("x", "y", "width", "height"))
        c.relative = g.get("relative") == "1"
        for p in g:
            if p.tag == "Array" and p.get("as") == "points":
                c.points = [_point(q) for q in p.iter("mxPoint")]
            elif p.tag == "mxPoint":
                if p.get("as") == "sourcePoint":
                    c.source_point = _point(p)
                elif p.get("as") == "targetPoint":
                    c.target_point = _point(p)
    return c


def _cells(model: ET.Element) -> list[Cell]:
    root = model.find("root")
    out: list[Cell] = []
    for el in root if root is not None else ():
        if el.tag == "mxCell":
            out.append(_cell(el, None))
        elif el.tag in ("object", "UserObject"):
            inner = el.find("mxCell")
            if inner is not None:
                out.append(_cell(inner, el))
    return out


def _inflate(text: str) -> ET.Element:
    """A compressed page: base64, then raw deflate, then URL encoding."""
    raw = zlib.decompress(base64.b64decode(text), -zlib.MAX_WBITS)
    return ET.fromstring(urllib.parse.unquote(raw.decode("utf-8")))


def loads(xml: str) -> list[PageData]:
    """Parse the text of a .drawio file."""
    root = ET.fromstring(xml)
    if root.tag == "mxGraphModel":
        return [PageData(key="page-1", name="Page-1", cells=_cells(root))]
    pages: list[PageData] = []
    for d in root.iter("diagram"):
        page = PageData(key=d.get("id", ""), name=d.get("name", ""))
        model = d.find("mxGraphModel")
        text = (d.text or "").strip()
        if model is None and text:
            page.compressed = True
            model = _inflate(text)
        if model is not None:
            page.cells = _cells(model)
        pages.append(page)
    return pages


def load(path: str | os.PathLike[str]) -> list[PageData]:
    """Read every page of a .drawio file."""
    return loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- writing

_MODEL_ATTRS = {
    "grid": "1",
    "gridSize": "10",
    "guides": "1",
    "tooltips": "1",
    "connect": "1",
    "arrows": "1",
    "fold": "1",
    "page": "0",
    "pageScale": "1",
    "math": "0",
    "shadow": "0",
}


def _fmt(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def _pt(parent: ET.Element, p: Point, **attrs: str) -> None:
    ET.SubElement(parent, "mxPoint", {"x": _fmt(p[0]), "y": _fmt(p[1]), **attrs})


def _write_cell(root: ET.Element, c: Cell) -> None:
    attrs = {"id": c.id}
    if c.value or not c.structural:
        attrs["value"] = c.value
    if c.style:
        attrs["style"] = format_style(c.style)
    if c.vertex:
        attrs["vertex"] = "1"
    if c.edge:
        attrs["edge"] = "1"
    if c.parent is not None:
        attrs["parent"] = c.parent
    if c.source:
        attrs["source"] = c.source
    if c.target:
        attrs["target"] = c.target
    el = ET.SubElement(root, "mxCell", attrs)
    if c.vertex:
        geo = {"x": _fmt(c.x), "y": _fmt(c.y), "width": _fmt(c.w), "height": _fmt(c.h)}
        if c.relative:
            geo["relative"] = "1"
        ET.SubElement(el, "mxGeometry", {**geo, "as": "geometry"})
    elif c.edge:
        g = ET.SubElement(el, "mxGeometry", {"relative": "1", "as": "geometry"})
        if c.source_point:
            _pt(g, c.source_point, **{"as": "sourcePoint"})
        if c.target_point:
            _pt(g, c.target_point, **{"as": "targetPoint"})
        if c.points:
            a = ET.SubElement(g, "Array", {"as": "points"})
            for p in c.points:
                _pt(a, p)


def dumps(pages: Iterable[PageData]) -> str:
    """The text of a .drawio file with these pages, uncompressed."""
    root = ET.Element("mxfile", {"host": "archdiagram", "agent": "archdiagram"})
    for p in pages:
        d = ET.SubElement(root, "diagram", {"id": p.key, "name": p.name})
        cells = ET.SubElement(ET.SubElement(d, "mxGraphModel", _MODEL_ATTRS), "root")
        for c in p.cells:
            _write_cell(cells, c)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n"


def save(path: str | os.PathLike[str], pages: Iterable[PageData]) -> None:
    """Write a .drawio file (UTF-8, LF line endings)."""
    Path(path).write_text(dumps(pages), encoding="utf-8", newline="\n")
