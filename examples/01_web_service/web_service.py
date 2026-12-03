"""A web service: a custom Theme that colours by meaning, a legend, a planned part, and a frame drawn afterwards.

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

    browser = p.node("browser", "Browser", 0, 130, 120, 40, kind="client", fill=True)
    cloud = p.frame("cloud", "Cloud", 170, 0, 720, 390, kind="zone")
    lb = p.node("lb", "Load balancer", 190, 130, 130, 40, parent=cloud)
    api = p.node("api", "API", 360, 130, 120, 40, parent=cloud)
    queue = p.cylinder("queue", "Job queue", 360, 215, 120, 70, parent=cloud, kind="store")
    worker = p.node("worker", "Worker", 360, 320, 120, 40, parent=cloud)

    # Draw the data stores first, then the frame around them: adopt() makes them its children.
    cache = p.cylinder("cache", "Cache", 560, 75, 100, 70, parent=cloud, kind="store")
    db = p.cylinder("db", "Database", 560, 185, 100, 70, parent=cloud, kind="store")
    tier = p.frame("data", "Data tier", 530, 35, 160, 245, parent=cloud, kind="store", dashed=True)
    p.adopt(tier)

    search = p.node("search", "Search (planned)", 730, 200, 140, 40, parent=cloud, proposed=True)
    payment = p.node("payment", "Payment provider", 340, 430, 160, 40, kind="external", fill=True)

    p.edge(browser, lb, "HTTPS")
    p.edge(lb, api)
    p.edge(api, cache, kind="data")
    p.edge(api, db, kind="data")
    p.edge(api, queue, "enqueue", kind="async")
    p.edge(queue, worker, kind="async")
    p.edge(worker, db, kind="data", exit=(1, 0.5), entry=(0.5, 1))
    p.edge(worker, payment, "charge")
    p.edge(db, search, "index", kind="async")

    p.legend("sync", "request / response", 0, 510, kind="sync")
    p.legend("async", "message (asynchronous)", 220, 510, kind="async")
    p.legend("data", "reads and writes data", 460, 510, kind="data")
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
