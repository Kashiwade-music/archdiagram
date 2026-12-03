"""Build, lint and render draw.io diagrams from Python.

import archdiagram as ad

d = ad.Diagram()
p = d.page("overview", "Overview")
app = p.frame("app", "Application", 0, 0, 400, 200, kind="blue")
api = p.node("api", "API", 20, 40, 120, parent=app, kind="blue")
db = p.cylinder("db", "Database", 240, 40, 120, 80, parent=app)
p.edge(api, db, "query")
d.save("overview.drawio")

ad.lint("overview.drawio")     # convention checks -> list[Issue]
ad.render("overview.drawio")   # one PNG per page (needs the draw.io desktop app)
"""

from .builder import Column, Diagram, Page, Row, Shape, Stack
from .checks import RULES, Issue, lint
from .drawio import Box, Cell, PageData, load
from .export import render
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
    "Row",
    "Shape",
    "Stack",
    "Theme",
    "lint",
    "load",
    "measure",
    "render",
]
