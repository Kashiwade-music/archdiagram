import base64
import urllib.parse
import zlib

import pytest

from archdiagram import RULES, Cell, Diagram, PageData, lint, load
from archdiagram.drawio import dumps, loads, parse_style


def errors(target, **kw) -> set[str]:
    return {i.rule for i in lint(target, **kw) if i.level == "error"}


def diagram(fn) -> Diagram:
    d = Diagram()
    fn(d.page("t", "test"))
    return d


def test_clean_page():
    def f(p):
        k = p.frame("box", "Box", (0, 0), 300, 200, kind="green")
        a = p.node("a", "A", (20, 40), 100, 40, parent=k)
        b = p.node("b", "B", (160, 40), 100, 40, parent=k)
        p.edge(a, b)
        p.legend("l", "sample", (0, 250))

    assert lint(diagram(f)) == []


def test_overlap_and_outside_parent():
    def f(p):
        k = p.frame("box", "Box", (0, 0), 200, 100)
        p.node("a", "A", (20, 40), 100, 40, parent=k)
        p.node("b", "B", (60, 50), 100, 40, parent=k)  # overlaps a
        p.node("c", "C", (150, 70), 100, 40, parent=k)  # sticks out of box (and overlaps b)

    assert errors(diagram(f)) == {"no-overlap", "inside-parent"}


def test_touching_shapes_do_not_overlap():
    def f(p):
        p.node("a", "A", (0, 0), 100, 40)
        p.node("b", "B", (100, 0), 100, 40)
        p.node("c", "C", (0, 40), 100, 40)

    assert errors(diagram(f)) == set()


def test_shape_inside_container_must_be_child_and_group_avoids_it():
    d = Diagram()
    p = d.page("t", "test")
    p.frame("box", "Box", (0, 0), 300, 200)
    p.node("loose", "Loose", (20, 40), 100, 40)
    assert errors(d) == {"container-child"}
    d = Diagram()
    p = d.page("t", "test")
    p.group("box", "Box", [p.node("member", "Member", (20, 40), 100, 40)])
    assert errors(d) == set()


def test_html_label_bad_id_and_dangling_edge():
    pages = diagram(lambda p: p.edge(p.node("a", "<b>A</b>", (0, 0), 100, 40), "t.missing")).data()
    pages[0].cells.append(Cell(id="Bad Id", parent="1", value="x", vertex=True, w=10, h=10, x=500))
    assert errors(pages) == {"plain-label", "id-format", "edge-connected"}


def test_ignore_and_unknown_rule():
    pages = diagram(lambda p: p.node("a", "<b>A</b>", (0, 0), 100, 40)).data()
    assert errors(pages, ignore=["plain-label"]) == set()
    with pytest.raises(ValueError):
        lint(pages, ignore=["nope"])
    assert "text-fit" in RULES


def test_page_names_and_duplicate_ids():
    pages = [
        PageData("a", "same", [*PageData.base_cells(), Cell(id="a.x.y", parent="1", vertex=True, w=10, h=10)]),
        PageData("b", "same", [*PageData.base_cells(), Cell(id="a.x.y", parent="1", vertex=True, w=10, h=10)]),
        PageData("c", ""),
    ]
    issues = lint(pages)
    assert {i.rule for i in issues} == {"page-name", "id-format"}
    assert any("page 'same'" in i.message for i in issues if i.rule == "id-format")


def test_parent_cycle_does_not_hang():
    cells = [
        *PageData.base_cells(),
        Cell(id="t.a.b", parent="t.a.c", vertex=True, w=10, h=10),
        Cell(id="t.a.c", parent="t.a.b", vertex=True, w=10, h=10),
    ]
    lint([PageData("t", "t", cells)])


def test_roundtrip(tmp_path):
    d = diagram(
        lambda p: p.edge(p.node("a", "A", (0, 0), 100, 40), p.node("b", "B", (0, 100), 100.25, 40), points=[(5, 70)])
    )
    f = tmp_path / "x.drawio"
    d.save(f)
    assert lint(f) == []
    loaded = load(f)
    assert [(c.id, c.parent, c.x, c.y, c.w, c.h, c.points) for c in loaded[0].cells] == [
        (c.id, c.parent, c.x, c.y, c.w, c.h, c.points) for c in d.data()[0].cells
    ]
    assert dumps(loaded) == d.dumps()


def _compressed(model_xml: str) -> str:
    c = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
    raw = c.compress(urllib.parse.quote(model_xml).encode()) + c.flush()
    return base64.b64encode(raw).decode()


def test_compressed_pages_are_read_and_reported():
    inner = (
        '<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
        '<mxCell id="t.a.b" value="Hi" style="rounded=1;" vertex="1" parent="1">'
        '<mxGeometry x="1" y="2" width="80" height="30" as="geometry"/></mxCell></root></mxGraphModel>'
    )
    pages = loads(f'<mxfile><diagram id="t" name="T">{_compressed(inner)}</diagram></mxfile>')
    assert pages[0].compressed and pages[0].cells[2].value == "Hi" and pages[0].cells[2].w == 80
    assert errors(pages) == {"uncompressed"}


def test_object_wrappers_and_edge_labels():
    xml = """<mxfile><diagram id="t" name="T"><mxGraphModel><root>
      <mxCell id="0"/><mxCell id="1" parent="0"/>
      <object id="t.a.a" label="A" link="https://example.com"><mxCell style="rounded=1;" vertex="1" parent="1">
        <mxGeometry x="0" y="0" width="80" height="30" as="geometry"/></mxCell></object>
      <mxCell id="t.a.b" value="B" vertex="1" parent="1">
        <mxGeometry x="200" y="0" width="80" height="30" as="geometry"/></mxCell>
      <mxCell id="t.a.e" edge="1" parent="1" source="t.a.a" target="t.a.b">
        <mxGeometry relative="1" as="geometry"/></mxCell>
      <mxCell id="t.a.lbl" value="label" style="edgeLabel;" vertex="1" connectable="0" parent="t.a.e">
        <mxGeometry x="-0.2" relative="1" as="geometry"><mxPoint as="offset"/></mxGeometry></mxCell>
    </root></mxGraphModel></diagram></mxfile>"""
    pages = loads(xml)
    a = pages[0].cells[2]
    assert (a.id, a.value) == ("t.a.a", "A")
    assert pages[0].cells[-1].relative
    assert errors(pages) == set()  # the edge label is not a shape of its own


def test_parse_style():
    assert parse_style("rounded=1;ellipse;fillColor=#fff;") == {"rounded": "1", "ellipse": None, "fillColor": "#fff"}
    assert parse_style(None) == {} and parse_style("") == {}
    s = parse_style("a=1;")
    s["a"] = "2"
    assert parse_style("a=1;") == {"a": "1"}  # the cache hands out copies


def test_duplicate_id_on_one_page():
    cells = [
        *PageData.base_cells(),
        *(Cell(id="t.a.b", parent="1", vertex=True, x=50 * i, w=10, h=10) for i in range(2)),
    ]
    (issue,) = lint([PageData("t", "t", cells)])
    assert issue.rule == "id-format" and "this page" in issue.message


def test_edge_must_be_under_the_innermost_shape_holding_both_ends():
    from archdiagram.drawio import Cell as C

    cells = [
        *PageData.base_cells(),
        C(id="t.f", parent="1", vertex=True, x=0, y=0, w=300, h=200, style=parse_style("container=1;")),
        C(id="t.f.a", parent="t.f", vertex=True, x=20, y=40, w=80, h=30),
        C(id="t.f.b", parent="t.f", vertex=True, x=180, y=40, w=80, h=30),
        C(id="t.edge.a--b", parent="1", edge=True, source="t.f.a", target="t.f.b"),
    ]
    issues = lint([PageData("t", "test", cells)])
    assert [(i.rule, i.cell) for i in issues] == [("edge-parent", "t.edge.a--b")]
    assert "'t.f'" in issues[0].message
    cells[-1].parent = "t.f"
    assert lint([PageData("t", "test", cells)]) == []
    # ends on different layers: the root holds both, which draw.io allows
    other = [*cells[:4], C(id="2", parent="0"), C(id="t.c", parent="2", vertex=True, x=400, y=0, w=50, h=50)]
    other.append(C(id="t.edge.a--c", parent="1", edge=True, source="t.f.a", target="t.c"))
    assert lint([PageData("t", "test", other)]) == []
