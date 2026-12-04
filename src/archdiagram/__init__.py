"""Build, lint and render draw.io diagrams from Python.

Example::

    import archdiagram as ad

    d = ad.Diagram()
    p = d.page("overview", "Overview")
    api = p.node("api", "API", (0, 0), 120, 40, kind="blue")
    db = p.cylinder("db", "Database", ad.right_of(api, 60), 120, 80)  # placed next to api: no coordinates
    app = p.group("app", "Application", [api, db], kind="blue")       # a frame sized to its members
    p.edge(api, db, "query")
    d.save("overview.drawio")

    ad.lint("overview.drawio")    # convention checks -> list[Issue]
    ad.render("overview.drawio")  # one PNG per page (needs the draw.io desktop app)
"""

from .builder import Column, Diagram, Page, Row, Shape, Stack
from .checks import RULES, Issue, lint
from .drawio import Box, Cell, PageData, load
from .export import render
from .layout import Place, above, below, inside, left_of, right_of
from .textfit import Font, measure
from .theme import Theme

__all__ = [
    "RULES",
    "Box",
    "Cell",
    "Column",
    "Diagram",
    "Font",
    "Issue",
    "Page",
    "PageData",
    "Place",
    "Row",
    "Shape",
    "Stack",
    "Theme",
    "above",
    "below",
    "inside",
    "left_of",
    "lint",
    "load",
    "measure",
    "render",
    "right_of",
]
