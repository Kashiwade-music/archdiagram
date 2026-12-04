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
api = p.node("api", "API", (0, 0), 120, kind="blue")  # h omitted: fits the label
db = p.cylinder("db", "Database", ad.right_of(api, 100), 120, 80)
app = p.group("app", "Application", [api, db], kind="blue")  # a frame sized to its members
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
| [00_quickstart](examples/00_quickstart) | `right_of` / `left_of`, a `group`, edges, heights that fit the label |
| [01_web_service](examples/01_web_service) | a custom `Theme`, placement relative to other shapes, nested groups, a legend, `proposed=True` |
| [02_login_sequence](examples/02_login_sequence) | `ladder`: messages between two parties |
| [03_order_flow](examples/03_order_flow) | `lanes`: numbered steps per role, with Japanese labels |
| [04_cache_strategies](examples/04_cache_strategies) | `table` of coloured badges, a `stack` |
| [05_api_guidelines](examples/05_api_guidelines) | two pages of `heading`s and ✓ / ✕ `rule`s placed with `stack` |
| [06_cluster](examples/06_cluster) | a fixed-size frame first: children placed with `inside`, an edge routed along its margin |

![web service example](examples/01_web_service/web_service-01-web-service.png)

Run one with `uv run python examples/01_web_service/web_service.py`: it saves the .drawio file, lints it, and
renders the PNG next to it.

## Building

`Diagram(theme=None)` holds pages; `d.page(key, name=None)` adds one. `d.save(path)` writes plain XML (UTF-8, LF),
`d.dumps()` returns it, `d.data()` returns the pages as `PageData`.

Every shape method has the same form and returns a `Shape` (its `id` and box in page coordinates: `x`, `y`,
`w`, `h`, `right`, `bottom`, `cx`, `cy`, `center`):

```python
page.<shape>(name, label, at, w, h=None, *, parent=None, kind=None, style="", ...)
```

- `at` is where the shape goes: its top-left corner `(x, y)`, or a place next to another shape (see
  [Placing shapes](#placing-shapes)).
- Coordinates are always page coordinates, also inside a parent; they are stored relative to the parent so the
  container drags with its contents in draw.io.
- The id is `<page key>.<name>`, or `<parent id>.<name>` under a parent. Names are lowercase ASCII, digits, `-`,
  `_`; reusing an id raises `ValueError`.
- `h=None` sizes the shape to its label (an estimate of draw.io's default font, see `archdiagram.textfit`).
- `kind` picks colours from the theme; `style` is a draw.io style string applied last.

| method | shape | extra keywords |
| --- | --- | --- |
| `frame` | container with a title | `fill=True`, `align`, `dashed`, `proposed` |
| `node` | rounded box | `fill=False`, `wrap`, `dashed`, `proposed` |
| `text` | label without a border | `size`, `bold`, `color`, `align`, `wrap` |
| `heading` | bold title without a border: `level` 1, 2, 3 (size 18, 15, 13) | `level=1`, `color`, `align`, `wrap` |
| `badge` | filled round tag, ≥ 30 high | `wrap`, `dashed` |
| `rule` | ✓ / ✕ mark and a box, ≥ 40 high | `good=True`, `wrap`, `mark_dy` |
| `ellipse`, `diamond`, `cylinder`, `document` | | `fill`, `dashed`, `proposed` |
| `window` | title bar over a white body (container) | `fill=True`, `dashed`, `proposed` |
| `actor` | person, label below (`w=26`, `h=50`) | |

Shape labels are regular weight; frame and window titles (13 and 10), table and lane headers, and headings are
bold. To make one label bold, pass `style="fontStyle=1;"`; to make a shape stand out, a `kind` (colour) usually
says more.

Edges and legends:

```python
p.edge(src, dst, label="", *, kind=None, exit=None, entry=None, points=(), both=False, straight=False, style="")
p.legend(name, label, at, *, kind=None, parent=None, style="")   # a 40 px sample line and its label; returns its Box
```

`src` / `dst` are shapes or ids. `exit` / `entry` are `(fx, fy)` fractions of the shape. Edge ids are
`<page key>.edge.<src>--<dst>` (`-2`, `-3`, … when repeated).

`points` are waypoints in page coordinates, computed from shapes already drawn:

```python
p.edge(src, dst, exit=(0, 0.5), entry=(0.5, 0), points=[(frame.x + 16, src.cy), (frame.x + 16, dst.cy)])
```

Like shapes, edges are stored relative to their parent, so they move with their shapes when you drag a frame in
draw.io. An edge's parent is the innermost shape holding both ends (one end itself, when it holds the other), or
the layer when no shape does. This is the rule draw.io uses when you connect shapes, and it is applied when the
page is written, after any `group`. A legend line goes under its label's parent. An edge between two different
frames goes under a frame holding both, or the layer: dragging only one of the frames leaves its waypoints behind,
as it does in draw.io.

Figures (each returns the `Box` it covers):

```python
p.table(name, at, columns, rows, *, parent=None, head_h=30, gap=6, inset=4, vpad=5)
p.lanes(name, at, lanes, steps, *, parent=None, gap=24, head_h=34, col_gap=20, step_pad=8, edge_kind=None)
p.ladder(name, at, left, right, messages, *, parent=None, row=34, width=900, lane_w=200, head_h=34, edge_kind=None)
```

- `columns` / `lanes`: `Column(key, title, width, kind=None)` or plain tuples.
- `rows`: `Row(key, label, cells, h=None)`; `cells` is one `(text, kind)` per column after the first.
- `steps`: `(lane key, text)`, numbered ①, ②, … and joined top to bottom.
- `left` / `right`: `(title, kind)`; `messages`: `(">" | "<", label)` or `None` for an empty row.

### Placing shapes

Give the first shape coordinates and place the others next to or inside shapes already drawn. There is no
automatic layout: you say where each shape goes, relative to another.

```python
lb = p.node("lb", "Load balancer", (0, 0), 130, 40)
api = p.node("api", "API", ad.right_of(lb), 120, 40)  # theme.gap (40) right of lb, centred on it
db = p.cylinder("db", "Database", ad.below(api, 30), 120, 70)  # 30 below api, centred under it
web = p.node("web", "Web", ad.left_of(cloud, 50, on=lb), 120, 40)  # left of cloud, level with lb
note = p.text("note", "...", ad.below(box, 10, align="start"), 400)  # box: what p.table returned
```

`right_of`, `left_of`, `below`, `above` take `(ref, gap=None, *, on=None, align="center")`, where `ref` is any
`Shape` or `Box` (figures and legends return one). The side fixes one axis; on the other, the new shape is aligned
with `on` (default `ref`): `"center"`, `"start"` (top / left edges) or `"end"` (bottom / right edges). A shape
with `h=None` is sized first, then placed.

```python
item = p.node("item", "Item", ad.inside(frame, left=16, top=44), 110, parent=frame)
key = p.legend("key", "data flow", ad.inside(frame, right=10, bottom=10), parent=frame)
```

`inside(ref, *, left=None, top=None, right=None, bottom=None)` measures each axis from one edge of `ref`, or
centres the shape on an axis given neither; giving both `left` and `right` (or `top` and `bottom`) is an error.
Offsets start at `ref`'s edges: a frame's title is not left out, so `top` must clear it. `inside` does not make
the shape a child: pass `parent=` as well (lint's `container-child` reports a shape left out).

```python
tier = p.group("data", "Data tier", [cache, db], pad=20, kind="yellow", dashed=True)
```

`group(name, label, members, *, pad=20, kind=None, fill=True, align="left", dashed=False, proposed=False,
style="")` draws a frame around shapes already drawn, `pad` larger on every side with room for its title, and
makes them its children: they keep their places and ids and move with the frame in draw.io. The members must
share one parent. Groups nest: a group can be a member of another group.

```python
s = p.stack(ad.below(title, 20, align="start"), 400, gap=6)  # shapes one below another, 400 wide
s.node("a", "First")  # stack methods: (name, label, h=None, *, w=None, dx=0, gap=None, ...)
s.rule("b", "Second", good=False)
top = s.take(40)  # reserve 40 px for something placed by hand; returns its top
s.space(10)  # add room; s.y is where the next shape goes, s.bottom the last one's bottom edge

p["page.name"]  # the Shape with this id;  p.shapes, p.bounds()
```

### Themes

A `Theme` is plain data: `colors` (kind → `(fill, stroke)`), `edges` (kind → style), `edge_base`, `proposed`,
`text_color`, `good`, `bad`, `default_kind`, `default_edge`, and `gap` (the space `right_of` / `below` / … leave
when no gap is given, 40 by default). The default kinds are `grey`, `blue`, `green`,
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
| `edge-parent` | an edge is under the innermost shape holding both its ends |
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
