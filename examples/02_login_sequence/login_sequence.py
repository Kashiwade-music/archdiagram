"""A sign-in sequence between two parties, read top to bottom: Page.ladder.

Run: uv run python examples/02_login_sequence/login_sequence.py
"""

from pathlib import Path

import archdiagram as ad

OUT = Path(__file__).with_suffix(".drawio")


def build() -> ad.Diagram:
    d = ad.Diagram()
    p = d.page("login", "Sign-in sequence")

    title = p.text("title", "Signing in with a session cookie", (0, 0), 640, size=16, bold=True)
    box = p.ladder(
        "seq",
        ad.below(title, 10, align="start"),
        ("Browser", "blue"),
        ("Server", "green"),
        [
            (">", "GET /login"),
            ("<", "200 login form"),
            (">", "POST /login (user, password)"),
            ("<", "302 to /home + Set-Cookie: session"),
            None,  # an empty row: a pause in the sequence
            (">", "GET /home (Cookie: session)"),
            ("<", "200 home page"),
        ],
        width=640,
        lane_w=160,
        row=40,
    )
    p.text(
        "note",
        "The server keeps the session; the browser only holds its id in the cookie.",
        ad.below(box, 10, align="start"),
        640,
        size=11,
        color="#666666",
    )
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
