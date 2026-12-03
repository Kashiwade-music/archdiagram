"""Comparing three caching strategies in a table of coloured badges: Page.table.

Run: uv run python examples/04_cache_strategies/cache_strategies.py
"""

from pathlib import Path

import archdiagram as ad

OUT = Path(__file__).with_suffix(".drawio")

GOOD, FAIR, POOR = "green", "orange", "red"


def build() -> ad.Diagram:
    d = ad.Diagram()
    p = d.page("cache", "Cache strategies")

    title = p.text("title", "Choosing a caching strategy", (0, 0), 750, size=16, bold=True)
    columns = [
        ad.Column("property", "", 170, "grey"),
        ad.Column("aside", "Cache-aside", 190, "blue"),
        ad.Column("through", "Write-through", 190, "blue"),
        ad.Column("back", "Write-back", 190, "blue"),
    ]
    rows = [
        ad.Row("read", "Read after a write", [("Slow: first read misses", FAIR), ("Fast", GOOD), ("Fast", GOOD)]),
        ad.Row("write", "Write latency", [("Database only", GOOD), ("Cache and database", FAIR), ("Cache only", GOOD)]),
        ad.Row(
            "consistency",
            "Consistency",
            [("May serve stale data\nuntil invalidated", FAIR), ("Always in sync", GOOD), ("Database lags", FAIR)],
        ),
        ad.Row("crash", "Data lost on a crash", [("None", GOOD), ("None", GOOD), ("Unflushed writes", POOR)]),
        ad.Row("effort", "Effort", [("Low", GOOD), ("Medium", FAIR), ("High", POOR)]),
    ]
    box = p.table("cmp", ad.below(title, 10, align="start"), columns, rows)

    s = p.stack(ad.below(box, 20, align="start"), 120, gap=4)
    s.text("key", "Key", 20, bold=True)
    for kind, label in ((GOOD, "good"), (FAIR, "a trade-off"), (POOR, "a risk")):
        s.badge(f"key-{label.replace(' ', '-')}", label, kind=kind)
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
