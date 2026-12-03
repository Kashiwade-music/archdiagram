# archdiagram

Build [draw.io](https://www.drawio.com/) diagrams in Python, check them against layout conventions, and export
them to PNG. No runtime dependencies; PNG export uses the draw.io desktop app.

```sh
uv add git+https://github.com/Kashiwade-music/archdiagram
```

```python
import archdiagram as ad

d = ad.Diagram()
p = d.page("overview", "Overview")
app = p.frame("app", "Application", 0, 0, 400, 200, kind="blue")
api = p.node("api", "API", 20, 40, 120, parent=app, kind="blue")  # h omitted: fits the label
db = p.cylinder("db", "Database", 240, 40, 120, 80, parent=app)
p.edge(api, db, "query")
d.save("overview.drawio")

for issue in ad.lint("overview.drawio"):
    print(issue)
ad.render("overview.drawio")  # overview-01-overview.png
```

## Examples

Each folder in [examples](examples) has a script, the .drawio file it writes, and the exported PNG:

| example | shows |
| --- | --- |
| [00_quickstart](examples/00_quickstart) | frames, nodes, a cylinder, edges, heights that fit the label |
| [01_web_service](examples/01_web_service) | a custom `Theme`, a legend, `proposed=True`, `adopt` |
| [02_login_sequence](examples/02_login_sequence) | `ladder`: messages between two parties |
| [03_order_flow](examples/03_order_flow) | `lanes`: numbered steps per role, with Japanese labels |
| [04_cache_strategies](examples/04_cache_strategies) | `table` of coloured badges, a `stack` |
| [05_api_guidelines](examples/05_api_guidelines) | two pages of ✓ / ✕ `rule`s placed with `stack` |

![web service example](examples/01_web_service/web_service-01-web-service.png)

Run one with `uv run python examples/01_web_service/web_service.py`: it saves the .drawio file, lints it, and
renders the PNG next to it.

## Building

`Diagram(theme=None)` holds pages; `d.page(key, name=None)` adds one. `d.save(path)` writes plain XML (UTF-8, LF),
`d.dumps()` returns it, `d.data()` returns the pages as `PageData`.

Every shape method has the same form and returns a `Shape` (its `id` and box in page coordinates: `x`, `y`,
`w`, `h`, `right`, `bottom`, `center`):

```python
page.<shape>(name, label, x, y, w, h=None, *, parent=None, kind=None, style="", ...)
```

- Coordinates are always page coordinates, also inside a parent; they are stored relative to the parent so the
  container drags with its contents in draw.io.
- The id is `<page key>.<name>`, or `<parent id>.<name>` under a parent. Names are lowercase ASCII, digits, `-`,
  `_`; reusing an id raises `ValueError`.
- `h=None` sizes the shape to its label (an estimate of draw.io's default font, see `archdiagram.textfit`).
- `kind` picks colours from the theme; `style` is a draw.io style string applied last.

| method | shape | extra keywords |
| --- | --- | --- |
| `frame` | container with a title | `fill=True`, `align`, `dashed`, `proposed` |
| `node` | rounded box, bold label | `fill=False`, `wrap`, `dashed`, `proposed` |
| `text` | label without a border | `size`, `bold`, `color`, `align`, `wrap` |
| `badge` | filled round tag, ≥ 30 high | `wrap`, `dashed` |
| `rule` | ✓ / ✕ mark and a box, ≥ 40 high | `good=True`, `wrap`, `mark_dy` |
| `ellipse`, `diamond`, `cylinder`, `document` | | `fill`, `dashed`, `proposed` |
| `window` | title bar over a white body (container) | `fill=True`, `dashed`, `proposed` |
| `actor` | person, label below (`w=26`, `h=50`) | |

Edges and legends:

```python
p.edge(src, dst, label="", *, kind=None, exit=None, entry=None, points=(), both=False, straight=False, style="")
p.legend(name, label, x, y, *, kind=None, parent=None, style="")   # a 40 px sample line and its label
```

`src` / `dst` are shapes or ids. `exit` / `entry` are `(fx, fy)` fractions of the shape. Edge ids are
`<page key>.edge.<src>--<dst>` (`-2`, `-3`, … when repeated).

Figures (each returns the `Box` it covers):

```python
p.table(name, x, y, columns, rows, *, parent=None, head_h=30, gap=6, inset=4, vpad=5)
p.lanes(name, x, y, lanes, steps, *, parent=None, gap=24, head_h=34, col_gap=20, step_pad=8, edge_kind=None)
p.ladder(name, x, y, left, right, messages, *, parent=None, row=34, width=900, lane_w=200, head_h=34, edge_kind=None)
```

- `columns` / `lanes`: `Column(key, title, width, kind=None)` or plain tuples.
- `rows`: `Row(key, label, cells, h=None)`; `cells` is one `(text, kind)` per column after the first.
- `steps`: `(lane key, text)`, numbered ①, ②, … and joined top to bottom.
- `left` / `right`: `(title, kind)`; `messages`: `(">" | "<", label)` or `None` for an empty row.

Layout helpers:

```python
s = p.stack(x, y, w, *, gap=6, parent=None)   # places shapes one below another
s.node("a", "First")                          # stack methods: (name, label, h=None, *, w=None, dx=0, gap=None, ...)
s.rule("b", "Second", good=False)
top = s.take(40); s.space(10); s.y; s.bottom

p.adopt(frame)       # make the siblings lying inside `frame` its children (draw a frame around existing shapes)
p["page.name"]       # the Shape with this id;  p.shapes, p.bounds()
```

### Themes

A `Theme` is plain data: `colors` (kind → `(fill, stroke)`), `edges` (kind → style), `edge_base`, `proposed`,
`text_color`, `good`, `bad`, `default_kind`, `default_edge`. The default kinds are `grey`, `blue`, `green`,
`orange`, `purple`, `yellow`, `teal`, `red`, `white`, and edges `solid`, `bold`, `dashed`, `dotted`, `flow`,
`dependency`, `association`. Use your own names for your own meanings:

```python
theme = ad.Theme(
    colors={"service": ("#eaf1fb", "#6c8ebf"), "store": ("#fffbe8", "#d6b656")},
    edges={"call": "strokeColor=#666666;strokeWidth=1.5;", "event": "strokeColor=#e07b00;dashed=1;"},
    default_kind="service",
    default_edge="call",
)
d = ad.Diagram(theme)
```

## Checking

`ad.lint(target, *, ignore=())` takes a path, a `Diagram` or loaded pages and returns `Issue`s (`level`, `page`,
`cell`, `rule`, `message`). `ad.RULES` lists the rules:

| rule | checks |
| --- | --- |
| `uncompressed` | pages are stored as plain XML |
| `page-name` | pages have unique, non-empty names |
| `id-format` | ids are `page.region.element`, share one prefix, are unique |
| `plain-label` | labels are plain text, not HTML |
| `edge-connected` | edges have an existing source and target (ids with `.legend.` are exempt) |
| `container-child` | a shape inside a container is its descendant |
| `inside-parent` | a child does not stick out of its parent |
| `no-overlap` | siblings do not overlap |
| `geometry` | shapes have a positive size |
| `text-fit` | (warning) the label fits its box, by estimate |

`ad.load(path)` reads any .drawio file (plain or compressed pages, `<object>` wrappers) into `PageData` / `Cell`.

## Exporting

`ad.render(path, out_dir=None, *, pages=None, scale=1.0, border=10, jobs=None, timeout=300)` writes
`<stem>-<NN>-<page key>.png` per page and returns the paths. With `pages=None` it also deletes this file's PNGs of
pages that no longer exist. Pages are exported in parallel (`jobs`, up to 4 by default). The draw.io desktop app is
found through `$DRAWIO_EXE`, `PATH`, or its usual install location.

## Command line

```sh
archdiagram lint   [PATH ...] [--ignore RULE]
archdiagram render [PATH ...] [--out DIR] [--scale N] [--jobs N]
archdiagram check  [PATH ...]          # lint, then render
archdiagram rules
```

A PATH is a .drawio file or a directory (searched recursively); the default is the current directory. `lint` and
`check` exit with 1 when there are errors. `python -m archdiagram` works the same way.

## License

archdiagram is licensed under either of

- MIT license ([LICENSE-MIT](LICENSE-MIT))
- Apache License, Version 2.0 ([LICENSE-APACHE](LICENSE-APACHE))

at your option.

These licenses cover archdiagram itself. Diagrams and images you make with it are yours: they carry no license
terms from archdiagram and need no attribution or credit. (Saved .drawio files name archdiagram in the `host` /
`agent` attributes of `<mxfile>`; that is file metadata, not a requirement.)

Unless you explicitly state otherwise, any contribution intentionally submitted for inclusion in the work by you,
as defined in the Apache-2.0 license, shall be dual licensed as above, without any additional terms or conditions.

## Development

```sh
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check
```
