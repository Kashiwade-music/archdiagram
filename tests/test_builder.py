import pytest

import archdiagram as ad
from archdiagram import Box, Column, Diagram, Row, Shape, Theme, lint


def page():
    return Diagram().page("t", "test")


def cell(p, cid):
    return next(c for c in p.data().cells if c.id == cid)


def test_shapes_return_their_id_and_absolute_box():
    p = page()
    box = p.frame("box", "Box", (10, 20), 300, 200, kind="green")
    n = p.node("n", "x", (30, 60), 100, 40, parent=box)
    assert n == Shape(30, 60, 100, 40, id="t.box.n")
    assert n.bottom == 100 and n.right == 130
    assert (cell(p, "t.box.n").x, cell(p, "t.box.n").y) == (20, 40)  # stored relative to the parent
    assert p["t.box.n"] is n and "t.box.n" in p


def test_data_is_a_snapshot_without_side_effects():
    p = page()
    a, b = p.node("a", "A", (0, 0), 50, 20), p.node("b", "B", (100, 0), 50, 20)
    p.edge(a, b)
    first, second = p.data(), p.data()
    assert [c.id for c in first.cells] == [c.id for c in second.cells] == ["0", "1", "t.a", "t.b", "t.edge.a--b"]


def test_names_are_checked_and_ids_are_unique():
    p = page()
    p.node("a", "A", (0, 0), 10, 10)
    with pytest.raises(ValueError):
        p.node("a", "again", (0, 50), 10, 10)
    with pytest.raises(ValueError):
        p.node("Bad Name", "x", (0, 100), 10, 10)
    assert len(p.shapes) == 1


def test_pages_keys_and_names_are_unique():
    d = Diagram()
    d.page("a", "A")
    for key, name in (("a", "other"), ("b", "A"), ("Bad", "x"), ("c", "")):
        with pytest.raises(ValueError):
            d.page(key, name)
    assert d.page("b").name == "b"


def test_foreign_parent_is_rejected():
    p, q = page(), Diagram().page("q", "q")
    box = q.frame("box", "Box", (0, 0), 100, 100)
    with pytest.raises(ValueError):
        p.node("n", "x", (10, 30), 20, 20, parent=box)


def test_node_height_fits_the_label_unless_given():
    p = page()
    a = p.node("a", "x", (0, 0), 100)
    b = p.node("b", "x\ny", (0, 50), 100)
    c = p.node("c", "x\ny", (0, 100), 100, 30)
    assert a.h == pytest.approx(12 * 1.2 + 6)
    assert b.h == pytest.approx(2 * 12 * 1.2 + 6)
    assert c.h == 30


def test_node_style():
    p = page()
    p.node("a", "x", (0, 0), 100, 40, kind="blue", wrap=True)
    assert cell(p, "t.a").style == {
        "rounded": "1",
        "arcSize": "12",
        "fontSize": "12",
        "fillColor": "#ffffff",
        "strokeColor": "#6c8ebf",
        "whiteSpace": "wrap",
    }
    p.node("b", "x", (0, 50), 100, 40, kind="blue", fill=True, dashed=True, style="fillColor=#333333;")
    assert cell(p, "t.b").style["fillColor"] == "#333333" and cell(p, "t.b").style["dashed"] == "1"


def test_unknown_kind_names_the_known_ones():
    with pytest.raises(ValueError, match="grey"):
        page().node("a", "x", (0, 0), 10, 10, kind="nope")


def test_proposed_uses_the_theme_style():
    p = Diagram(Theme(proposed="dashed=1;strokeColor=#123456;")).page("t")
    p.node("a", "x", (0, 0), 10, 10, proposed=True)
    assert cell(p, "t.a").style["strokeColor"] == "#123456"


def test_custom_theme_kinds():
    theme = Theme(
        colors={"svc": ("#eeeeee", "#111111")},
        edges={"call": "strokeColor=#111111;"},
        default_kind="svc",
        default_edge="call",
    )
    p = Diagram(theme).page("t")
    a = p.node("a", "A", (0, 0), 40, 20)
    p.edge(a, a)
    assert cell(p, "t.a").style["strokeColor"] == "#111111"
    assert cell(p, "t.edge.a--a").style["strokeColor"] == "#111111"
    with pytest.raises(ValueError):
        Theme(default_kind="missing")


def test_badge_is_at_least_30_and_grows_with_lines():
    p = page()
    assert p.badge("a", "x", (0, 0), 50).h == 30
    assert p.badge("b", "x", (0, 40), 50, 44).h == 44
    assert p.badge("c", "1\n2\n3", (0, 100), 50).h == pytest.approx(3 * 11 * 1.2 + 6)


def test_rule_height_and_mark():
    p = page()
    assert p.rule("one", "a", (0, 0), 300).h == 40
    assert p.rule("two", "a\nb", (0, 100), 300).h == 40
    assert p.rule("three", "a\nb\nc", (0, 200), 300).h == pytest.approx(3 * 11 * 1.2 + 6)
    r = p.rule("r", "a", (0, 300), 300, 54, good=False, mark_dy=16)
    assert r.h == 54 and r.x == 30 and r.w == 270
    assert cell(p, "t.r-mark").y == 316 and cell(p, "t.r-mark").value == "✕"
    assert cell(p, "t.r").style["dashed"] == "1" and "dashed" not in cell(p, "t.one").style


def test_rule_wrap_counts_wrapped_lines():
    p = page()
    # box 60 - 30 = 30 wide; inner 30 - 8 = 22 px; a wide character is 11 px at 11 pt, so two per line
    w = p.rule("w", "一二三四五六七八九十", (0, 0), 60, wrap=True)
    assert w.h == pytest.approx(5 * 11 * 1.2 + 6)
    assert cell(p, "t.w").style["whiteSpace"] == "wrap"


def test_rule_with_taken_name_draws_nothing():
    p = page()
    p.node("r", "x", (0, 0), 10, 10)
    with pytest.raises(ValueError):
        p.rule("r", "a", (0, 100), 300)
    assert "t.r-mark" not in p


def test_text_style_and_fit():
    p = page()
    t = p.text("t1", "Title", (0, 0), 200, size=20, bold=True)
    st = cell(p, "t.t1").style
    assert st["fontSize"] == "20" and st["fontStyle"] == "1" and st["fontColor"] == "#333333"
    assert t.h == pytest.approx(20 * 1.2 + 6)


def test_edges_ids_ports_and_points():
    p = page()
    a, b = p.node("a", "A", (0, 0), 40, 20), p.node("b", "B", (100, 0), 40, 20)
    e1 = p.edge(a, b, "first", exit=(1, 0.5), entry=(0, 0.5))
    e2 = p.edge(a, b, kind="dashed", points=[(70, 50)], both=True, straight=True)
    assert (e1, e2) == ("t.edge.a--b", "t.edge.a--b-2")
    c1, c2 = cell(p, e1), cell(p, e2)
    assert c1.value == "first" and c1.style["exitX"] == "1" and c1.style["entryY"] == "0.5"
    assert c2.points == [(70, 50)] and c2.style["startArrow"] == "block" and c2.style["edgeStyle"] == "none"


def test_legend():
    p = page()
    box = p.legend("l", "a sample", (0, 41), kind="dependency", style="strokeColor=#d64545;")
    line = cell(p, "t.legend.l")
    assert line.style["strokeColor"] == "#d64545" and line.source_point == (0, 50) and line.target_point == (40, 50)
    assert box == Box(0, 41, 46 + 120, 18)
    nxt = p.legend("m", "next", ad.right_of(box, 30))
    assert (nxt.x, nxt.y) == (box.right + 30, 41)


def test_stack_places_shapes_downwards():
    p = page()
    s = p.stack((0, 100), 300, gap=6)
    a = s.rule("a", "x")
    b = s.rule("b", "x")
    assert (a.y, b.y) == (100, 146)
    assert s.bottom == 186 and s.y == 192
    n = s.node("n", "x", 50, gap=12, w=120, dx=30)
    assert (n.x, n.y, n.w) == (30, 192, 120) and s.y == 192 + 50 + 12
    top = s.take(40)
    s.space(4)
    assert top == 254 and s.y == 254 + 40 + 6 + 4


def test_stack_inside_a_parent():
    p = page()
    box = p.frame("box", "Box", (0, 0), 400, 300)
    n = p.stack((16, 30), 300, gap=8, parent=box).node("n", "x", 36)
    assert n == Shape(16, 30, 300, 36, id="t.box.n")


def test_table():
    p = page()
    cols = [Column("item", "項目", 180, "grey"), ("a", "A", 175, "blue"), ("b", "B", 175, "blue")]
    rows = [
        Row("one", "項目一", [("確認済み", "green"), ("0", "green")]),
        ("two", "項目二", [("1\n2\n3", "orange"), ("x", None)]),
    ]
    box = p.table("res", (0, 100), cols, rows)
    one, two = p["t.res-one"], p["t.res-two"]
    assert one.y == 136 and two.y == one.bottom + 6
    assert two.h == pytest.approx(3 * 11 * 1.2 + 6 + 10)  # the three-line cell decides, plus vpad above and below
    assert box == Box(0, 100, 530, two.bottom - 100)
    assert cell(p, "t.res-col-item").style["fillColor"] == "#f7f7f7"
    cell_two = p["t.res-two-a"]
    assert (cell_two.x, cell_two.w, cell_two.y, cell_two.h) == (184, 167, two.y + 5, two.h - 10)


def test_table_rejects_rows_of_the_wrong_length_before_drawing():
    p = page()
    with pytest.raises(ValueError):
        p.table("r", (0, 0), [("k", "K", 100, None), ("a", "A", 100, None)], [("x", "X", [])])
    assert p.shapes == []


def test_lanes():
    p = page()
    lanes = [("a", "A", 200, "blue"), Column("b", "B", 180, "green")]
    box = p.lanes("ln", (0, 100), lanes, [("a", "x"), ("b", "y"), ("a", "z")], gap=20, head_h=30)
    s1, s2, s3 = (p[f"t.ln-step-{n}"] for n in (1, 2, 3))
    assert p["t.ln-lane-b"].x == 220
    assert s1.y == 150 and s2.y == s1.bottom + 20 and s3.y == s2.bottom + 20
    assert (s1.x, s2.x, s3.x, s2.w) == (0, 220, 0, 180)
    assert box == Box(0, 100, 400, s3.bottom - 100)
    assert cell(p, "t.ln-step-1").value == "① x"
    arrows = [c for c in p.data().cells if c.edge]
    assert [(c.source, c.target) for c in arrows] == [("t.ln-step-1", "t.ln-step-2"), ("t.ln-step-2", "t.ln-step-3")]
    # to another lane: out of the side facing it, into the top of the next step (one bend)
    sides = [(c.style["exitX"], c.style["exitY"], c.style["entryX"], c.style["entryY"]) for c in arrows]
    assert sides == [("1", "0.5", "0.5", "0"), ("0", "0.5", "0.5", "0")]


def test_lanes_steps_in_one_lane_go_straight_down():
    p = page()
    p.lanes("ln", (0, 0), [("a", "A", 200)], [("a", "x"), ("a", "y")])
    (arrow,) = (c for c in p.data().cells if c.edge)
    assert (arrow.style["exitX"], arrow.style["exitY"], arrow.style["entryX"], arrow.style["entryY"]) == (
        "0.5",
        "1",
        "0.5",
        "0",
    )


def test_lanes_numbers_past_twenty_and_edge_kind():
    p = page()
    p.lanes("ln", (0, 0), [("a", "A", 200)], [("a", f"s{n}") for n in range(1, 22)], edge_kind="flow")
    assert cell(p, "t.ln-step-21").value == "(21) s21"
    arrows = [c for c in p.data().cells if c.edge]
    assert len(arrows) == 20 and all(c.style["endArrow"] == "open" for c in arrows)


def test_lanes_without_steps_and_unknown_lane():
    p = page()
    assert p.lanes("ln", (0, 10), [("a", "A", 200)], [], head_h=30).bottom == 40
    with pytest.raises(ValueError):
        p.lanes("bad", (0, 100), [("a", "A", 200)], [("zzz", "x")])
    assert "t.bad-lane-a" not in p


def test_ladder():
    p = page()
    box = p.ladder(
        "ld",
        (0, 100),
        ("L", "blue"),
        ("R", "green"),
        [(">", "a"), None, ("<", "b")],
        row=30,
        width=500,
        lane_w=100,
        head_h=20,
    )
    left, right = p["t.ld-left"], p["t.ld-right"]
    assert (left.x, right.x, left.h) == (0, 400, 20 + 3 * 30 + 10)
    assert box == Box(0, 100, 500, left.h)
    arrows = [c for c in p.data().cells if c.edge]
    assert [(c.source, c.target, c.value) for c in arrows] == [
        ("t.ld-left", "t.ld-right", "a"),
        ("t.ld-right", "t.ld-left", "b"),
    ]
    assert all(c.style["exitY"] == c.style["entryY"] for c in arrows)
    assert float(arrows[1].style["exitY"]) == pytest.approx((20 + 2 * 30 + 15) / left.h)


def test_ladder_rejects_unknown_direction_before_drawing():
    p = page()
    for bad in ("x", ""):
        with pytest.raises(ValueError):
            p.ladder("ld", (0, 0), ("L", None), ("R", None), [(">", "ok"), (bad, "a")])
    assert p.shapes == []


def test_place_sides_gaps_and_alignment():
    p = page()
    ref = p.node("ref", "R", (100, 100), 100, 40)
    assert p.node("r", "x", ad.right_of(ref, 10), 50, 20) == Shape(210, 110, 50, 20, id="t.r")
    assert p.node("l", "x", ad.left_of(ref, 10), 50, 20) == Shape(40, 110, 50, 20, id="t.l")
    assert p.node("b", "x", ad.below(ref, 10), 50, 20) == Shape(125, 150, 50, 20, id="t.b")
    assert p.node("a", "x", ad.above(ref, 10), 50, 20) == Shape(125, 70, 50, 20, id="t.a")
    assert p.node("bs", "x", ad.below(ref, 100, align="start"), 50, 20).x == 100
    assert p.node("be", "x", ad.below(ref, 200, align="end"), 50, 20).x == 150
    # `on` aligns the other axis with another shape: right of ref, level with `far`
    far = p.node("far", "F", (500, 400), 100, 60)
    assert p.node("o", "x", ad.right_of(ref, 10, on=far), 50, 20).y == 420
    # no gap: the theme's gap
    assert p.node("g", "x", ad.right_of(far), 50, 20).x == 600 + Theme().gap
    assert Diagram(Theme(gap=7)).page("q").node("g", "x", ad.below(Box(0, 0, 10, 10)), 10, 10).y == 17


def test_place_uses_the_fitted_height():
    p = page()
    ref = p.node("ref", "R", (0, 100), 100, 40)
    up = p.node("up", "a\nb\nc", ad.above(ref, 10), 100)  # h fitted first, then placed above
    assert up.bottom == pytest.approx(90)
    r = p.rule("r", "x", ad.below(ref, 5, align="start"), 200)  # the whole rule is placed: box 30 to the right
    assert (r.x, r.y) == (30, 145) and cell(p, "t.r-mark").x == 0


def test_figures_take_a_place():
    p = page()
    a = p.node("a", "A", (0, 0), 100, 40)
    t = p.table("t", ad.below(a, 20, align="start"), [("k", "K", 100), ("v", "V", 100)], [("r", "R", [("x", None)])])
    assert (t.x, t.y) == (0, 60)
    ln = p.lanes("ln", ad.right_of(t, 50, align="start"), [("a", "A", 100)], [("a", "x")])
    assert (ln.x, ln.y) == (t.right + 50, 60)
    ld = p.ladder("ld", ad.below(t, 20, align="start"), ("L", None), ("R", None), [(">", "m")], width=300, lane_w=80)
    assert (ld.x, ld.y) == (0, t.bottom + 20)
    s = p.stack(ad.below(ld, 10, align="start"), 200)
    assert s.node("n", "x", 30).y == ld.bottom + 10


def test_group_sizes_to_its_members_and_adopts_them():
    p = page()
    a = p.node("a", "A", (100, 100), 100, 40)
    b = p.node("b", "B", ad.right_of(a, 50), 100, 40)
    c = p.node("c", "C", (600, 100), 50, 40)  # not a member
    g = p.group("g", "Group", [a, b], pad=10)
    title_h = 13 * 1.2 + 4  # one 13 pt line, plus spacingTop
    assert g == Shape(90, pytest.approx(90 - title_h), 270, pytest.approx(60 + title_h), id="t.g")
    assert [x.id for x in p.data().cells][2:5] == ["t.g", "t.a", "t.b"]  # drawn behind its members
    ca = cell(p, "t.a")
    assert (ca.parent, ca.x, ca.y) == ("t.g", 10, pytest.approx(10 + title_h))
    assert p["t.a"] == a and cell(p, "t.c").parent == "1" and c.id == "t.c"
    outer = p.group("outer", "Outer", [g, c])  # groups nest
    assert cell(p, "t.g").parent == "t.outer" and outer.contains(g) and outer.contains(c)


def test_group_is_at_least_as_wide_as_its_title():
    p = page()
    a = p.node("a", "A", (0, 50), 20, 20)
    g = p.group("g", "A rather long group title", [a], pad=5)
    assert g.w > 30 and lint([p.data()]) == []


def test_group_checks_its_members():
    p, q = page(), Diagram().page("q")
    box = p.frame("box", "Box", (0, 0), 300, 200)
    inner = p.node("inner", "I", (20, 40), 50, 20, parent=box)
    outer = p.node("outer", "O", (400, 40), 50, 20)
    with pytest.raises(ValueError):
        p.group("g", "G", [])
    with pytest.raises(ValueError):
        p.group("g", "G", [inner, outer])  # different parents
    with pytest.raises(ValueError):
        p.group("g", "G", [q.node("x", "X", (0, 0), 10, 10)])  # another page
    assert p.group("g", "G", [inner]).id == "t.box.g"  # the members' parent is the group's parent


def test_bounds():
    p = page()
    assert p.bounds() is None
    p.node("a", "A", (10, 20), 50, 20)
    p.node("b", "B", (100, 5), 50, 100)
    assert p.bounds() == Box(10, 5, 140, 100)


def test_inside_measures_from_the_edges_of_its_box():
    for origin in ((300, 200), (-40, 15)):
        p = page()
        frame = p.frame("f", "Frame", origin, 260, 120)
        item = p.node("item", "Item", ad.inside(frame, left=16, top=44), 110, 36, parent=frame)
        assert (item.x - frame.x, item.y - frame.y) == (16, 44)
        assert (cell(p, "t.f.item").x, cell(p, "t.f.item").y) == (16, 44)  # stored relative to the frame
        nxt = p.node("next", "Next", ad.right_of(item, 10), 100, 36, parent=frame)  # siblings placed as usual
        assert nxt.x == item.right + 10


def test_inside_far_edges_centre_and_fitted_heights():
    p = page()
    f = p.frame("f", "F", (0, 0), 200, 100)
    corner = p.node("c", "a\nb", ad.inside(f, right=10, bottom=10), 50, parent=f)  # h fitted first
    assert (corner.right, corner.bottom) == (190, pytest.approx(90))
    assert p.node("m", "x", ad.inside(f), 40, 20, parent=f) == Shape(80, 40, 40, 20, id="t.f.m")
    assert p.node("t", "x", ad.inside(f, top=30), 40, 20, parent=f) == Shape(80, 30, 40, 20, id="t.f.t")
    legend = p.legend("l", "key", ad.inside(f, left=4, bottom=4), parent=f)
    assert (legend.x, legend.bottom) == (4, 96)
    with pytest.raises(ValueError, match="left and right"):
        ad.inside(f, left=1, right=1)
    with pytest.raises(ValueError, match="top and bottom"):
        ad.inside(f, top=1, bottom=1)


def test_box_centre():
    b = Box(10, 20, 30, 40)
    assert (b.cx, b.cy) == b.center == (25, 40)


def edge_cells(p):
    return {c.id: c for c in p.data().cells if c.edge}


def test_edges_go_under_the_innermost_shape_holding_both_ends():
    p = page()
    outer = p.frame("outer", "Outer", (100, 100), 600, 400)
    inner = p.frame("inner", "Inner", (120, 140), 300, 200, parent=outer)
    a = p.node("a", "A", (140, 180), 80, 30, parent=inner)
    b = p.node("b", "B", (300, 180), 80, 30, parent=inner)
    c = p.node("c", "C", (500, 180), 80, 30, parent=outer)
    out = p.node("out", "Out", (0, 600), 80, 30)
    p.edge(a, b, points=[(a.cx, 300), (b.cx, 300)])
    p.edge(a, c)
    p.edge(inner, a)  # a frame and its own child: the frame holds both
    p.edge(a, out)
    p.edge(a, "t.missing")
    e = {(c.source, c.target): c for c in edge_cells(p).values()}
    assert e[a.id, b.id].parent == inner.id
    assert e[a.id, b.id].points == [(a.cx - 120, 160), (b.cx - 120, 160)]  # relative to inner
    assert e[a.id, c.id].parent == outer.id
    assert e[inner.id, a.id].parent == inner.id
    assert e[a.id, out.id].parent == e[a.id, "t.missing"].parent == "1"
    assert lint([p.data()], ignore=["edge-connected"]) == []


def test_edge_parent_follows_a_later_group():
    p = page()
    a = p.node("a", "A", (0, 0), 80, 30)
    b = p.node("b", "B", (200, 0), 80, 30)
    p.edge(a, b, points=[(140, 100)])
    assert edge_cells(p)["t.edge.a--b"].parent == "1"
    g = p.group("g", "G", [a, b])
    edge = edge_cells(p)["t.edge.a--b"]
    assert edge.parent == "t.g" and edge.points == [(140 - g.x, 100 - g.y)]


def test_legend_line_goes_with_its_label():
    p = page()
    f = p.frame("f", "F", (50, 60), 300, 100)
    box = p.legend("l", "sample", (70, 100), parent=f)
    line = edge_cells(p)["t.legend.l"]
    assert line.parent == "t.f"
    assert (line.source_point, line.target_point) == ((20, 49), (60, 49))
    assert box == Box(70, 100, box.w, 18)
    assert lint([p.data()]) == []


def test_relative_edges_survive_a_round_trip():
    from archdiagram.drawio import loads

    d = Diagram()
    p = d.page("t", "test")
    a = p.node("a", "A", (40, 60), 80, 30)
    b = p.node("b", "B", (240, 60), 80, 30)
    p.edge(a, b, points=[(180, 150)])
    p.group("g", "G", [a, b])
    (loaded,) = loads(d.dumps())
    edge = next(c for c in loaded.cells if c.edge)
    assert edge.parent == "t.g" and edge.points == edge_cells(p)["t.edge.a--b"].points
    assert lint([loaded]) == []


def test_shape_labels_are_regular_and_titles_bold():
    p = page()
    f = p.frame("f", "Frame", (0, 0), 600, 300)
    p.window("w", "Window", (10, 40), 200, 100, parent=f)
    p.node("n", "x", (300, 40), 80, 30, parent=f)
    p.ellipse("e", "x", (300, 80), 80, 40, parent=f)
    p.cylinder("c", "x", (400, 40), 80, 60, parent=f)
    p.document("d", "x", (400, 120), 80, 60, parent=f)
    p.actor("a", "x", (500, 40), parent=f)
    p.node("strong", "x", (300, 200), 80, 30, parent=f, style="fontStyle=1;")  # one bold label: style
    weights = {c.id.rsplit(".", 1)[1]: c.style.get("fontStyle") for c in p.data().cells if c.vertex}
    assert weights == {"f": "1", "w": "1", "n": None, "e": None, "c": None, "d": None, "a": None, "strong": "1"}


def test_figure_headers_are_bold_over_regular_rows():
    p = page()
    p.table("t", (0, 0), [("k", "K", 100), ("v", "V", 100)], [("r", "Row", [("x", None)])])
    p.lanes("ln", (0, 200), [("a", "A", 100)], [("a", "step")])
    style = {c.id: c.style.get("fontStyle") for c in p.data().cells if c.vertex}
    assert style["t.t-col-k"] == style["t.t-col-v"] == style["t.ln-lane-a"] == "1"
    assert style["t.t-r"] is None and style["t.ln-step-1"] is None


def test_heading_levels():
    p = page()
    h1 = p.heading("h1", "Title", (0, 0), 300)
    h2 = p.heading("h2", "Section", ad.below(h1, 10, align="start"), 300, level=2)
    h3 = p.heading("h3", "Part", ad.below(h2, 10, align="start"), 300, level=3, align="center", color="#123456")
    sizes = [(cell(p, h.id).style["fontSize"], cell(p, h.id).style["fontStyle"]) for h in (h1, h2, h3)]
    assert sizes == [("18", "1"), ("15", "1"), ("13", "1")]
    assert h1.h > h2.h > h3.h  # fitted to the label at each size
    assert cell(p, "t.h3").style["align"] == "center" and cell(p, "t.h3").style["fontColor"] == "#123456"
    with pytest.raises(ValueError, match="1, 2 or 3"):
        p.heading("bad", "x", (0, 200), 100, level=4)  # type: ignore[arg-type]


def test_stack_heading():
    p = page()
    s = p.stack((0, 0), 300)
    h = s.heading("sec", "Section", 24, level=2, gap=8)
    n = s.node("n", "x", 30)
    assert (h.y, h.h, n.y) == (0, 24, 32)
    assert cell(p, "t.sec").style["fontSize"] == "15"
