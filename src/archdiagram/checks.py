"""Convention checks for .drawio files. RULES lists them; `lint(..., ignore=[...])` skips some."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from .builder import Diagram
from .drawio import Box, Cell, PageData, load
from .textfit import Font, line_width, measure, text_block

RULES: Mapping[str, str] = MappingProxyType(
    {
        "uncompressed": "every page is stored as plain XML, not compressed",
        "page-name": "pages have unique, non-empty names",
        "id-format": "ids are `page.region.element` (lowercase ASCII), share one prefix, unique in the file",
        "plain-label": "labels are plain text, not HTML",
        "edge-connected": "edges have an existing source and target (ids with `.legend.` are exempt)",
        "edge-parent": "an edge lies under the innermost shape holding both its ends, so its waypoints move with it",
        "container-child": "a shape lying entirely inside a container is that container's descendant",
        "inside-parent": "a child does not stick out of its parent",
        "no-overlap": "shapes with the same parent do not overlap",
        "geometry": "shapes have a positive size",
        "text-fit": "(warning) the label fits its box, by the estimate in archdiagram.textfit",
    }
)

ID_RE = re.compile(r"[a-z][a-z0-9-]*(\.[a-z0-9][a-z0-9_-]*)+")
HTML_RE = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")
TOLERANCE = 0.05  # text may exceed its box by this fraction: the widths are estimates, so a few % of error is expected

type Level = Literal["error", "warning"]


@dataclass(frozen=True, slots=True)
class Issue:
    level: Level
    page: str
    cell: str  # "" for the page itself
    rule: str
    message: str

    def __str__(self) -> str:
        where = self.page + (f" / {self.cell}" if self.cell else "")
        return f"{self.level}: [{self.rule}] {where}: {self.message}"


type Target = str | os.PathLike[str] | Diagram | Iterable[PageData]


def lint(target: Target, *, ignore: Iterable[str] = ()) -> list[Issue]:
    """Check a .drawio file (a path), a Diagram, or loaded pages. Rules named in `ignore` are skipped."""
    skip = frozenset(ignore)
    if unknown := skip - RULES.keys():
        raise ValueError(f"unknown rule(s): {', '.join(sorted(unknown))}")
    if isinstance(target, (str, os.PathLike)):
        pages = load(target)
    elif isinstance(target, Diagram):
        pages = target.data()
    else:
        pages = list(target)

    issues: list[Issue] = []
    seen: dict[str, tuple[int, str]] = {}  # id -> (index, title) of the first page that uses it
    names: dict[str, int] = {}
    for index, page in enumerate(pages):
        title = page.name or page.key or "?"

        def add(level: Level, cell: str, rule: str, msg: str, title: str = title) -> None:
            if rule not in skip:
                issues.append(Issue(level, title, cell, rule, msg))

        if page.name:
            names[page.name] = names.get(page.name, 0) + 1
        else:
            add("error", "", "page-name", "page has no name")
        if page.compressed:
            add("error", "", "uncompressed", "page is compressed; turn off File > Properties > Compressed in draw.io")
        _check_page(page, index, add, seen)
    for name, n in names.items():
        if n > 1 and "page-name" not in skip:
            issues.append(Issue("error", name, "", "page-name", f"{n} pages have this name"))
    return issues


def _check_page(
    page: PageData, index: int, add: Callable[[Level, str, str, str], None], seen: dict[str, tuple[int, str]]
) -> None:
    cells: dict[str, Cell] = {}
    for c in page.cells:
        cells.setdefault(c.id, c)
    items = [c for c in page.cells if not c.structural]

    # ids and labels
    prefixes = {c.id.split(".", 1)[0] for c in items if ID_RE.fullmatch(c.id)}
    if len(prefixes) > 1:
        add("error", "", "id-format", f"ids use different page prefixes: {', '.join(sorted(prefixes))}")
    for c in items:
        if not ID_RE.fullmatch(c.id):
            add("error", c.id, "id-format", "id must be `page.region.element` (lowercase ASCII, digits, '-', '_')")
        first = seen.setdefault(c.id, (index, page.name or page.key or "?"))
        if first[0] != index:
            add("error", c.id, "id-format", f"id is also used on page '{first[1]}'")
        elif cells[c.id] is not c:
            add("error", c.id, "id-format", "id is used more than once on this page")
        if HTML_RE.search(c.value):
            add("error", c.id, "plain-label", "label contains HTML; use plain text (turn off 'Formatted Text')")
        elif c.style.get("html") == "1" and "\n" in c.value:
            add("warning", c.id, "plain-label", "line breaks are ignored when html=1; remove html=1")

    # edges
    for c in items:
        if c.edge and ".legend." not in c.id:
            for end, ref in (("source", c.source), ("target", c.target)):
                if not ref:
                    add("error", c.id, "edge-connected", f"edge has no {end}; connect it to a shape")
                elif ref not in cells:
                    add("error", c.id, "edge-connected", f"{end} '{ref}' does not exist")
            ends = [cells[e] for e in (c.source, c.target) if e in cells]
            if len(ends) == 2 and all(e.vertex for e in ends):  # edges ending on edges are not checked
                holds_target = set(_chain(ends[1].id, cells))
                owner = next((p for p in _chain(ends[0].id, cells) if p in holds_target), None)
                # an owner without a parent is the root: the ends are on different layers, which draw.io allows
                if owner is not None and cells[owner].parent is not None and c.parent != owner:
                    add(
                        "error",
                        c.id,
                        "edge-parent",
                        f"edge is under '{c.parent}'; put it under '{owner}', the innermost cell holding both ends "
                        "(draw.io does this when you connect shapes), so its waypoints move with them",
                    )

    # geometry, once per id (a repeated id is reported above). Edge labels (vertices with relative geometry)
    # are placed along their edge and not checked.
    shapes = [c for c in items if c.vertex and not c.relative and cells[c.id] is c]
    boxes = _boxes(shapes, cells)
    ancestors = _ancestors(shapes, cells)
    containers = [c for c in shapes if c.container]
    by_parent: dict[str, list[Cell]] = {}
    for c in shapes:
        if c.w <= 0 or c.h <= 0:
            add("error", c.id, "geometry", "shape has no size")
        box, anc = boxes[c.id], ancestors[c.id]
        for k in containers:
            if k is not c and k.id not in anc and c.id not in ancestors[k.id] and boxes[k.id].contains(box):
                add("error", c.id, "container-child", f"lies inside container '{k.id}' but is not its child")
        parent = cells.get(c.parent or "")
        if parent is not None and parent.id in boxes and not boxes[parent.id].contains(box):
            add("error", c.id, "inside-parent", f"sticks out of its parent '{parent.id}'")
        by_parent.setdefault(c.parent or "", []).append(c)
        if problem := _text_fit(c):
            add("warning", c.id, "text-fit", problem)
    for siblings in by_parent.values():
        siblings.sort(key=lambda c: boxes[c.id].x)
        for i, a in enumerate(siblings):
            ba = boxes[a.id]
            for b in siblings[i + 1 :]:
                bb = boxes[b.id]
                if bb.x >= ba.right:
                    break  # sorted by x: no later sibling can reach back into a
                if not ba.overlaps(bb):
                    continue
                if (a.container and ba.contains(bb)) or (b.container and bb.contains(ba)):
                    continue  # a shape lying in a container it is not a child of: container-child reports it
                add("error", a.id, "no-overlap", f"overlaps '{b.id}'")


def _boxes(shapes: list[Cell], cells: dict[str, Cell]) -> dict[str, Box]:
    """Page-coordinate boxes. A vertex's geometry is relative to its parent vertex. Each box is computed once."""
    out: dict[str, Box] = {}
    for c in shapes:
        path: list[Cell] = []
        on_path: set[str] = set()
        cur: Cell | None = c
        while cur is not None and cur.vertex and cur.id not in out and cur.id not in on_path:
            path.append(cur)
            on_path.add(cur.id)
            cur = cells.get(cur.parent or "")
        top = out.get(cur.id) if cur is not None else None
        ox, oy = (top.x, top.y) if top else (0.0, 0.0)
        for q in reversed(path):
            ox, oy = ox + q.x, oy + q.y
            out[q.id] = Box(ox, oy, q.w, q.h)
    return out


def _chain(cid: str, cells: dict[str, Cell]) -> list[str]:
    """The id and the ids above it, innermost first, up to the root."""
    out: list[str] = []
    cur: str | None = cid
    while cur is not None and cur in cells and cur not in out:  # `not in out`: stop at a cycle
        out.append(cur)
        cur = cells[cur].parent
    return out


def _ancestors(shapes: list[Cell], cells: dict[str, Cell]) -> dict[str, frozenset[str]]:
    """The ids above each shape, up to the root. Each cell's set is computed once."""
    memo: dict[str, frozenset[str]] = {}
    for c in shapes:
        path: list[str] = []
        cur = c.id
        while cur not in memo:
            path.append(cur)
            parent = cells[cur].parent
            if parent is None or parent not in cells or parent in path:  # the top, or a cycle
                memo[cur] = frozenset()
                path.pop()
                break
            cur = parent
        acc = memo[cur]
        for child in reversed(path):  # `cur` is the parent of `child`
            acc = memo[child] = acc | {cur}
            cur = child
    return memo


def _text_fit(c: Cell) -> str | None:
    """Why the label needs more room than its box gives it (an estimate; see textfit), or None."""
    label, st = c.value, c.style
    if not label.strip() or st.get("verticalLabelPosition") in ("bottom", "top"):
        return None  # empty, or drawn outside the shape
    font = Font.of(st)
    prefix = (
        "text without a border (the box is smaller than the text, so overlaps are missed): " if "text" in st else ""
    )
    if c.container:  # the title sits on the top edge: only its width is checked
        need = measure(label, Font(font.size, font.bold), pad=False)[0]
        avail = c.w - float(st.get("spacingLeft") or 0)
        if need > avail * (1 + TOLERANCE):
            return f"{prefix}title needs {need:.0f} px, box has {avail:.0f} px after spacingLeft"
        return None
    shape = "ellipse" if "ellipse" in st else "rhombus" if "rhombus" in st else None
    _, th, avail = text_block(label, font, c.w, c.h, shape)
    problems: list[str] = []
    # in an ellipse or rhombus, text as tall as the shape has no usable width: only the height is reported
    if not font.wrap and (shape is None or th < c.h):
        need = max(line_width(line, font) for line in label.split("\n"))
        if need > avail * (1 + TOLERANCE):
            problems.append(
                f"width needs {need:.0f} px, the shape gives {avail:.0f} px at a text height of {th:.0f} px"
            )
    if th > c.h * (1 + TOLERANCE):
        problems.append(f"height needs {th:.0f} px, box has {c.h:.0f} px")
    if not problems:
        return None
    return f"{prefix}{'; '.join(problems)} ({'wrapped' if font.wrap else 'no wrap'}; estimate, no padding)"
