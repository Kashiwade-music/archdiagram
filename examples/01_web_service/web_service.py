"""A web service: a custom Theme that colours by meaning, relative placement, nested groups, a legend.

Run: uv run python examples/01_web_service/web_service.py
"""

from pathlib import Path

import archdiagram as ad

OUT = Path(__file__).with_suffix(".drawio")

# Kinds named by what they mean in this diagram, not by colour.
THEME = ad.Theme(
    colors={
        "zone": ("#f7f7f7", "#888888"),
        "client": ("#eaf1fb", "#6c8ebf"),
        "service": ("#eef7ec", "#82b366"),
        "store": ("#fffbe8", "#d6b656"),
        "external": ("#f4eef8", "#9673a6"),
    },
    edges={
        "sync": "strokeColor=#666666;strokeWidth=1.5;",
        "async": "strokeColor=#e07b00;strokeWidth=2;dashed=1;dashPattern=6 3;",
        "data": "strokeColor=#1f6fd1;strokeWidth=2;",
    },
    default_kind="service",
    default_edge="sync",
)


def build() -> ad.Diagram:
    d = ad.Diagram(THEME)
    p = d.page("web-service", "Web service")

    # Each shape is placed next to one drawn before it; only the first one has coordinates.
    lb = p.node("lb", "Load balancer", (0, 0), 130, 40)
    api = p.node("api", "API", ad.right_of(lb), 120, 40)
    queue = p.cylinder("queue", "Job queue", ad.below(api, 45), 120, 70, kind="store")
    worker = p.node("worker", "Worker", ad.below(queue, 35), 120, 40)
    cache = p.cylinder("cache", "Cache", ad.right_of(api, 100), 100, 70, kind="store")
    db = p.cylinder("db", "Database", ad.below(cache), 100, 70, kind="store")
    search = p.node("search", "Search (planned)", ad.right_of(db, 70), 140, 40, proposed=True)

    # Frames around what is already drawn: the members become their children.
    tier = p.group("data", "Data tier", [cache, db], kind="store", dashed=True)
    cloud = p.group("cloud", "Cloud", [lb, api, queue, worker, tier, search], kind="zone")

    browser = p.node("browser", "Browser", ad.left_of(cloud, 50, on=lb), 120, 40, kind="client", fill=True)
    payment = p.node("payment", "Payment provider", ad.below(cloud, on=worker), 160, 40, kind="external", fill=True)

    p.edge(browser, lb, "HTTPS")
    p.edge(lb, api)
    p.edge(api, cache, kind="data")
    p.edge(api, db, kind="data", entry=(0, 0.5))
    p.edge(api, queue, "enqueue", kind="async")
    p.edge(queue, worker, kind="async")
    p.edge(worker, db, kind="data", exit=(1, 0.5), entry=(0.5, 1))
    p.edge(worker, payment, "charge")
    p.edge(db, search, "index", kind="async")

    key = p.legend("sync", "request / response", ad.below(payment, on=browser, align="start"), kind="sync")
    key = p.legend("async", "message (asynchronous)", ad.right_of(key, 20), kind="async")
    p.legend("data", "reads and writes data", ad.right_of(key, 20), kind="data")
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
