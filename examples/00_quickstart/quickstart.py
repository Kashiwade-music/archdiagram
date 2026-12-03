"""The smallest useful diagram: two parts placed next to each other, a frame around them, a user, and arrows.

Run: uv run python examples/00_quickstart/quickstart.py
"""

from pathlib import Path

import archdiagram as ad

OUT = Path(__file__).with_suffix(".drawio")


def build() -> ad.Diagram:
    d = ad.Diagram()
    p = d.page("quickstart", "Quickstart")

    api = p.node("api", "API", (0, 0), 120, kind="blue")  # h omitted: fits the label
    db = p.cylinder("db", "Database", ad.right_of(api, 110), 120, 80)  # 110 px right of api, centred on it
    app = p.group("app", "Application", [api, db], pad=30, kind="blue")  # a frame sized to its members
    user = p.actor("user", "User", ad.left_of(app, on=api))  # left of the frame, level with api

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
