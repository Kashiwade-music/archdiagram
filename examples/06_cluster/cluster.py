"""A frame of a fixed size drawn first: children placed inside it, and an edge routed along its margin.

Run: uv run python examples/06_cluster/cluster.py
"""

from pathlib import Path

import archdiagram as ad

OUT = Path(__file__).with_suffix(".drawio")


def build() -> ad.Diagram:
    d = ad.Diagram()
    p = d.page("cluster", "Cluster")

    cluster = p.frame("cluster", "Cluster", (0, 0), 500, 300, kind="blue")
    # The first child goes inside the frame, below its title; its siblings are placed next to it.
    ingress = p.node("ingress", "Ingress", ad.inside(cluster, left=30, top=50), 120, 40, parent=cluster)
    web = p.node("web", "Web", ad.right_of(ingress), 120, 40, parent=cluster)
    api = p.node("api", "API", ad.right_of(web), 120, 40, parent=cluster)
    jobs = p.node("jobs", "Jobs", ad.below(api, 60), 120, 40, parent=cluster)
    metrics = p.node("metrics", "Metrics", ad.below(ingress, 60), 120, 40, parent=cluster, kind="green")
    user = p.actor("user", "User", ad.left_of(cluster, on=ingress))

    p.edge(user, ingress, "HTTPS")
    p.edge(ingress, web)
    p.edge(web, api)
    p.edge(api, jobs, "enqueue", kind="dashed")
    # A detour along the frame's bottom margin: waypoints computed from the shapes. The edge is stored under the
    # frame, relative to it, so the detour moves with the frame when it is dragged in draw.io.
    margin = cluster.bottom - 30
    p.edge(
        jobs,
        metrics,
        "report",
        kind="dotted",
        exit=(0.5, 1),
        entry=(0.5, 1),
        points=[(jobs.cx, margin), (metrics.cx, margin)],
    )

    key = p.legend("calls", "request", ad.below(cluster, 20, align="start"), kind="solid")
    key = p.legend("jobs", "background job", ad.right_of(key, 20), kind="dashed")
    p.legend("report", "metrics report", ad.right_of(key, 20), kind="dotted")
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
