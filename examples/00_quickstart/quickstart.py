"""The smallest useful diagram: a user, an application frame, two parts inside it, and arrows.

Run: uv run python examples/00_quickstart/quickstart.py
"""

from pathlib import Path

import archdiagram as ad

OUT = Path(__file__).with_suffix(".drawio")


def build() -> ad.Diagram:
    d = ad.Diagram()
    p = d.page("quickstart", "Quickstart")

    user = p.actor("user", "User", 20, 75)
    app = p.frame("app", "Application", 100, 0, 420, 200, kind="blue")
    api = p.node("api", "API", 130, 80, 120, parent=app, kind="blue")  # h omitted: fits the label
    db = p.cylinder("db", "Database", 360, 60, 120, 80, parent=app)

    p.edge(user, api, "request")
    p.edge(api, db, "query")
    return d


def main() -> None:
    build().save(OUT)
    issues = ad.lint(OUT)
    for issue in issues:
        print(issue)
    if any(i.level == "error" for i in issues):
        raise SystemExit(1)
    for png in ad.render(OUT):
        print(png)


if __name__ == "__main__":
    main()
