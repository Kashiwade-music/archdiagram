"""Relative placement: put a shape next to one that is already placed, instead of writing its coordinates.

    api = p.node("api", "API", ad.right_of(lb), 120, 40)          # theme.gap to the right of lb, centred on it
    db = p.cylinder("db", "Database", ad.below(api, 30), 120, 70)
    web = p.node("web", "Web", ad.left_of(cloud, 50, on=lb), 120, 40)   # left of cloud, level with lb

The side decides one axis (right_of: x = ref.right + gap). The other axis aligns the new shape with `on`
(default: ref): align="center" centres it, "start" lines up the top / left edges, "end" the bottom / right edges.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .drawio import Box, Point

type Side = Literal["right", "left", "below", "above"]
type Align = Literal["start", "center", "end"]

_FRACTION = {"start": 0.0, "center": 0.5, "end": 1.0}


@dataclass(frozen=True, slots=True)
class Place:
    """Where to put a shape relative to a placed box. Made by right_of / left_of / below / above."""

    ref: Box
    side: Side
    gap: float | None = None  # None: the theme's gap
    on: Box | None = None
    align: Align = "center"

    def point(self, w: float, h: float, default_gap: float) -> Point:
        """The top-left corner of a w x h shape at this place."""
        gap = default_gap if self.gap is None else self.gap
        r, a, f = self.ref, self.on or self.ref, _FRACTION[self.align]
        match self.side:
            case "right":
                return r.right + gap, a.y + (a.h - h) * f
            case "left":
                return r.x - gap - w, a.y + (a.h - h) * f
            case "below":
                return a.x + (a.w - w) * f, r.bottom + gap
            case "above":
                return a.x + (a.w - w) * f, r.y - gap - h


type At = Point | Place  # where a shape goes: its top-left corner (x, y), or a Place


def right_of(ref: Box, gap: float | None = None, *, on: Box | None = None, align: Align = "center") -> Place:
    return Place(ref, "right", gap, on, align)


def left_of(ref: Box, gap: float | None = None, *, on: Box | None = None, align: Align = "center") -> Place:
    return Place(ref, "left", gap, on, align)


def below(ref: Box, gap: float | None = None, *, on: Box | None = None, align: Align = "center") -> Place:
    return Place(ref, "below", gap, on, align)


def above(ref: Box, gap: float | None = None, *, on: Box | None = None, align: Align = "center") -> Place:
    return Place(ref, "above", gap, on, align)
