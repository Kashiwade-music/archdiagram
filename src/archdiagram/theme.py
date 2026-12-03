"""Colours and line styles, by name ("kind"). A Theme is plain data: make your own to use your own kinds."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

type Colors = tuple[str, str]  # (fill, stroke)


def _frozen[K, V](d: Mapping[K, V]) -> Mapping[K, V]:
    return MappingProxyType(dict(d))


DEFAULT_COLORS: Mapping[str, Colors] = _frozen(
    {
        "grey": ("#f7f7f7", "#888888"),
        "blue": ("#eaf1fb", "#6c8ebf"),
        "green": ("#eef7ec", "#82b366"),
        "orange": ("#fff7ec", "#e07b00"),
        "purple": ("#f4eef8", "#9673a6"),
        "yellow": ("#fffbe8", "#d6b656"),
        "teal": ("#e8f6f4", "#3f9f8f"),
        "red": ("#fdecec", "#d64545"),
        "white": ("#ffffff", "#cccccc"),
    }
)

DEFAULT_EDGES: Mapping[str, str] = _frozen(
    {
        "solid": "strokeColor=#666666;strokeWidth=1.5;",
        "bold": "strokeColor=#1f6fd1;strokeWidth=2.5;",
        "dashed": "strokeColor=#0f9d8a;strokeWidth=2;dashed=1;dashPattern=6 3;",
        "dotted": "strokeColor=#e07b00;strokeWidth=2;dashed=1;dashPattern=1 3;",
        "flow": "strokeColor=#222222;strokeWidth=1;endArrow=open;endSize=7;",
        "dependency": "strokeColor=#aaaaaa;strokeWidth=1.2;endArrow=open;",
        "association": "strokeColor=#666666;strokeWidth=1.5;endArrow=none;dashed=1;",
    }
)


@dataclass(frozen=True, slots=True)
class Theme:
    """The look of a diagram.

    colors        kind -> (fill, stroke), for every shape that takes `kind`
    edges         kind -> line style, for `edge` and `legend`
    edge_base     the style every edge starts from (the kind's style is applied over it)
    proposed      the style of a shape drawn with proposed=True (something planned, not built yet)
    text_color    the default colour of `text`
    good / bad    the colours of a ✓ / ✕ rule
    default_kind / default_edge   the kinds used when none is given
    gap           the space between shapes placed with right_of / below / ... when no gap is given
    """

    colors: Mapping[str, Colors] = field(default_factory=lambda: DEFAULT_COLORS)
    edges: Mapping[str, str] = field(default_factory=lambda: DEFAULT_EDGES)
    edge_base: str = (
        "edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;jettySize=auto;"
        "endArrow=block;endFill=1;fontSize=10;labelBackgroundColor=#ffffff;"
    )
    proposed: str = "dashed=1;strokeColor=#e07b00;strokeWidth=2;"
    text_color: str = "#333333"
    good: str = "#2e9e5b"
    bad: str = "#d64545"
    default_kind: str = "grey"
    default_edge: str = "solid"
    gap: float = 40

    def __post_init__(self) -> None:
        object.__setattr__(self, "colors", _frozen(self.colors))
        object.__setattr__(self, "edges", _frozen(self.edges))
        if self.default_kind not in self.colors:
            raise ValueError(f"default_kind {self.default_kind!r} is not in colors")
        if self.default_edge not in self.edges:
            raise ValueError(f"default_edge {self.default_edge!r} is not in edges")

    def color(self, kind: str | None) -> Colors:
        try:
            return self.colors[kind or self.default_kind]
        except KeyError:
            raise ValueError(f"unknown kind {kind!r}; the theme has {', '.join(self.colors)}") from None

    def edge(self, kind: str | None) -> str:
        try:
            return self.edges[kind or self.default_edge]
        except KeyError:
            raise ValueError(f"unknown edge kind {kind!r}; the theme has {', '.join(self.edges)}") from None
