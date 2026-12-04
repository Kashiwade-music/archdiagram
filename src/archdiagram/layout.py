"""Relative placement: put a shape next to one that is already placed, or inside one, instead of writing its
coordinates.

    api = p.node("api", "API", ad.right_of(lb), 120, 40)          # theme.gap to the right of lb, centred on it
    db = p.cylinder("db", "Database", ad.below(api, 30), 120, 70)
    web = p.node("web", "Web", ad.left_of(cloud, 50, on=lb), 120, 40)   # left of cloud, level with lb
    item = p.node("item", "Item", ad.inside(frame, left=16, top=44), 110, parent=frame)

right_of / left_of / below / above: the side decides one axis (right_of: x = ref.right + gap). The other axis
aligns the new shape with `on` (default: ref): align="center" centres it, "start" lines up the top / left edges,
"end" the bottom / right edges.

inside: each axis is measured from one edge of ref (left or right, top or bottom); an axis given neither is
centred. The shape's own size is known when it is placed, so right=, bottom= and centring work for shapes sized
to their label (h=None) too.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .drawio import Box, Point

type Align = Literal["start", "center", "end"]

_FRACTION = {"start": 0.0, "center": 0.5, "end": 1.0}


@dataclass(frozen=True, slots=True)
class Axis:
    """One coordinate of a placed shape: start + at * length - own * size + shift + toward * gap.

    start, length  the reference span: a box's x and w, or its y and h
    at             where on the span: 0 its start, 1 its end
    own            how much of the shape's own size lies before that point: 0 none, 0.5 half, 1 all
    shift          a fixed offset
    toward         -1, 0 or 1: the direction in which the gap is added
    """

    start: float
    length: float
    at: float
    own: float
    shift: float = 0.0
    toward: Literal[-1, 0, 1] = 0

    def resolve(self, size: float, gap: float) -> float:
        return self.start + self.at * self.length - self.own * size + self.shift + self.toward * gap


@dataclass(frozen=True, slots=True)
class Place:
    """Where to put a shape relative to placed boxes. Made by right_of / left_of / below / above / inside."""

    x: Axis
    y: Axis
    gap: float | None = None  # None: the theme's gap

    def point(self, w: float, h: float, default_gap: float) -> Point:
        """The top-left corner of a w x h shape at this place."""
        gap = default_gap if self.gap is None else self.gap
        return self.x.resolve(w, gap), self.y.resolve(h, gap)


type At = Point | Place  # where a shape goes: its top-left corner (x, y), or a Place


def _span(box: Box, horizontal: bool) -> tuple[float, float]:
    return (box.x, box.w) if horizontal else (box.y, box.h)


def _after(box: Box, horizontal: bool) -> Axis:
    return Axis(*_span(box, horizontal), at=1, own=0, toward=1)


def _before(box: Box, horizontal: bool) -> Axis:
    return Axis(*_span(box, horizontal), at=0, own=1, toward=-1)


def _aligned(box: Box, horizontal: bool, align: Align) -> Axis:
    f = _FRACTION[align]
    return Axis(*_span(box, horizontal), at=f, own=f)


def _inset(box: Box, horizontal: bool, near: float | None, far: float | None) -> Axis:
    if near is not None and far is not None:
        sides = "left and right" if horizontal else "top and bottom"
        raise ValueError(f"inside() takes one of {sides}, not both")
    span = _span(box, horizontal)
    if near is not None:
        return Axis(*span, at=0, own=0, shift=near)
    if far is not None:
        return Axis(*span, at=1, own=1, shift=-far)
    return Axis(*span, at=0.5, own=0.5)


def right_of(ref: Box, gap: float | None = None, *, on: Box | None = None, align: Align = "center") -> Place:
    return Place(_after(ref, True), _aligned(on or ref, False, align), gap)


def left_of(ref: Box, gap: float | None = None, *, on: Box | None = None, align: Align = "center") -> Place:
    return Place(_before(ref, True), _aligned(on or ref, False, align), gap)


def below(ref: Box, gap: float | None = None, *, on: Box | None = None, align: Align = "center") -> Place:
    return Place(_aligned(on or ref, True, align), _after(ref, False), gap)


def above(ref: Box, gap: float | None = None, *, on: Box | None = None, align: Align = "center") -> Place:
    return Place(_aligned(on or ref, True, align), _before(ref, False), gap)


def inside(
    ref: Box,
    *,
    left: float | None = None,
    top: float | None = None,
    right: float | None = None,
    bottom: float | None = None,
) -> Place:
    """Inside ref: `left` px from its left edge or `right` px from its right edge (neither: centred), and likewise
    `top` or `bottom`. Offsets are measured from ref's edges: a frame's title band is not left out, so a top
    inset clears the title only if it is large enough. inside() does not set the parent: pass parent= as well.
    """
    return Place(_inset(ref, True, left, right), _inset(ref, False, top, bottom))
