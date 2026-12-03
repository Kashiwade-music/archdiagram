"""Do / don't guidelines on two pages: Page.stack with headings, ✓ / ✕ rules and badges.

Run: uv run python examples/05_api_guidelines/api_guidelines.py
"""

from pathlib import Path

import archdiagram as ad

OUT = Path(__file__).with_suffix(".drawio")
WIDTH = 620

type Rule = tuple[str, str, bool]  # (name, text, good)


def section(s: ad.Stack, name: str, title: str, rules: list[Rule]) -> None:
    s.text(name, title, 24, size=14, bold=True, gap=8)
    for rule_name, text, good in rules:
        s.rule(rule_name, text, good=good)
    s.space(16)


def build() -> ad.Diagram:
    d = ad.Diagram()

    p = d.page("naming", "Naming")
    title = p.text("title", "REST API guidelines: naming", (0, 0), WIDTH, size=18, bold=True)
    s = p.stack(ad.below(title, 20, align="start"), WIDTH)
    section(
        s,
        "paths",
        "Paths",
        [
            ("plural", "Plural nouns for collections: GET /orders", True),
            ("verbs", "Verbs in paths: GET /getOrders", False),
            ("shallow", "One level of nesting: GET /orders/42/items", True),
            ("deep", "Deep nesting: GET /users/7/orders/42/items/3/notes", False),
        ],
    )
    section(
        s,
        "params",
        "Parameters",
        [
            ("query", "Filter with query parameters: GET /orders?status=open", True),
            ("in-path", "Filters as path segments: GET /orders/open", False),
        ],
    )

    p = d.page("errors", "Errors")
    title = p.text("title", "REST API guidelines: errors", (0, 0), WIDTH, size=18, bold=True)
    s = p.stack(ad.below(title, 20, align="start"), WIDTH)
    section(
        s,
        "status",
        "Status codes",
        [
            ("right-code", "The status code says what happened: 404 when the order does not exist", True),
            ("always-200", 'Always 200, with {"error": "not found"} in the body', False),
        ],
    )
    section(
        s,
        "shape",
        "Error body",
        [
            ("one-shape", "One shape everywhere: {code, message, details}", True),
            ("many-shapes", "A different error format for each endpoint", False),
        ],
    )
    s.text("codes", "Common codes", 24, size=14, bold=True, gap=8)
    codes = [("400", "bad input", "orange"), ("401", "not signed in", "orange"), ("403", "not allowed", "red")]
    codes += [("404", "not found", "grey"), ("409", "conflict", "purple")]
    w = WIDTH / len(codes) - 8
    (code, meaning, kind), *rest = codes
    badge = s.badge(f"code-{code}", f"{code} {meaning}", w=w, kind=kind)
    for code, meaning, kind in rest:  # a row: each badge 8 px right of the one before
        badge = p.badge(f"code-{code}", f"{code} {meaning}", ad.right_of(badge, 8), w, kind=kind)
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
