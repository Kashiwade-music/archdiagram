import pytest

from archdiagram import Box, Column, Diagram, Row, Shape, Theme


def page():
    return Diagram().page("t", "test")


def cell(p, cid):
    return next(c for c in p.data().cells if c.id == cid)


def test_shapes_return_their_id_and_absolute_box():
    p = page()
    box = p.frame("box", "Box", 10, 20, 300, 200, kind="green")
    n = p.node("n", "x", 30, 60, 100, 40, parent=box)
    assert n == Shape(30, 60, 100, 40, id="t.box.n")
    assert n.bottom == 100 and n.right == 130
    assert (cell(p, "t.box.n").x, cell(p, "t.box.n").y) == (20, 40)  # stored relative to the parent
    assert p["t.box.n"] is n and "t.box.n" in p


def test_data_is_a_snapshot_without_side_effects():
    p = page()
    a, b = p.node("a", "A", 0, 0, 50, 20), p.node("b", "B", 100, 0, 50, 20)
    p.edge(a, b)
    first, second = p.data(), p.data()
    assert [c.id for c in first.cells] == [c.id for c in second.cells] == ["0", "1", "t.a", "t.b", "t.edge.a--b"]


def test_names_are_checked_and_ids_are_unique():
    p = page()
    p.node("a", "A", 0, 0, 10, 10)
    with pytest.raises(ValueError):
        p.node("a", "again", 0, 50, 10, 10)
    with pytest.raises(ValueError):
        p.node("Bad Name", "x", 0, 100, 10, 10)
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
    box = q.frame("box", "Box", 0, 0, 100, 100)
    with pytest.raises(ValueError):
        p.node("n", "x", 10, 30, 20, 20, parent=box)


def test_node_height_fits_the_label_unless_given():
    p = page()
    a = p.node("a", "x", 0, 0, 100)
    b = p.node("b", "x\ny", 0, 50, 100)
    c = p.node("c", "x\ny", 0, 100, 100, 30)
    assert a.h == pytest.approx(12 * 1.2 + 6)
    assert b.h == pytest.approx(2 * 12 * 1.2 + 6)
    assert c.h == 30


def test_node_style():
    p = page()
    p.node("a", "x", 0, 0, 100, 40, kind="blue", wrap=True)
    assert cell(p, "t.a").style == {
        "rounded": "1",
        "arcSize": "12",
        "fontSize": "12",
        "fontStyle": "1",
        "fillColor": "#ffffff",
        "strokeColor": "#6c8ebf",
        "whiteSpace": "wrap",
    }
    p.node("b", "x", 0, 50, 100, 40, kind="blue", fill=True, dashed=True, style="fillColor=#333333;")
    assert cell(p, "t.b").style["fillColor"] == "#333333" and cell(p, "t.b").style["dashed"] == "1"


def test_unknown_kind_names_the_known_ones():
    with pytest.raises(ValueError, match="grey"):
        page().node("a", "x", 0, 0, 10, 10, kind="nope")


def test_proposed_uses_the_theme_style():
    p = Diagram(Theme(proposed="dashed=1;strokeColor=#123456;")).page("t")
    p.node("a", "x", 0, 0, 10, 10, proposed=True)
    assert cell(p, "t.a").style["strokeColor"] == "#123456"


def test_custom_theme_kinds():
    theme = Theme(
        colors={"svc": ("#eeeeee", "#111111")},
        edges={"call": "strokeColor=#111111;"},
        default_kind="svc",
        default_edge="call",
    )
    p = Diagram(theme).page("t")
    a = p.node("a", "A", 0, 0, 40, 20)
    p.edge(a, a)
    assert cell(p, "t.a").style["strokeColor"] == "#111111"
    assert cell(p, "t.edge.a--a").style["strokeColor"] == "#111111"
    with pytest.raises(ValueError):
        Theme(default_kind="missing")


def test_badge_is_at_least_30_and_grows_with_lines():
    p = page()
    assert p.badge("a", "x", 0, 0, 50).h == 30
    assert p.badge("b", "x", 0, 40, 50, 44).h == 44
    assert p.badge("c", "1\n2\n3", 0, 100, 50).h == pytest.approx(3 * 11 * 1.2 + 6)


def test_rule_height_and_mark():
    p = page()
    assert p.rule("one", "a", 0, 0, 300).h == 40
    assert p.rule("two", "a\nb", 0, 100, 300).h == 40
    assert p.rule("three", "a\nb\nc", 0, 200, 300).h == pytest.approx(3 * 11 * 1.2 + 6)
    r = p.rule("r", "a", 0, 300, 300, 54, good=False, mark_dy=16)
    assert r.h == 54 and r.x == 30 and r.w == 270
    assert cell(p, "t.r-mark").y == 316 and cell(p, "t.r-mark").value == "✕"
    assert cell(p, "t.r").style["dashed"] == "1" and "dashed" not in cell(p, "t.one").style


def test_rule_wrap_counts_wrapped_lines():
    p = page()
    # box 60 - 30 = 30 wide; inner 30 - 8 = 22 px; a wide character is 11 px at 11 pt, so two per line
    w = p.rule("w", "一二三四五六七八九十", 0, 0, 60, wrap=True)
    assert w.h == pytest.approx(5 * 11 * 1.2 + 6)
    assert cell(p, "t.w").style["whiteSpace"] == "wrap"


def test_rule_with_taken_name_draws_nothing():
    p = page()
    p.node("r", "x", 0, 0, 10, 10)
    with pytest.raises(ValueError):
        p.rule("r", "a", 0, 100, 300)
    assert "t.r-mark" not in p


def test_text_style_and_fit():
    p = page()
    t = p.text("t1", "Title", 0, 0, 200, size=20, bold=True)
    st = cell(p, "t.t1").style
    assert st["fontSize"] == "20" and st["fontStyle"] == "1" and st["fontColor"] == "#333333"
    assert t.h == pytest.approx(20 * 1.2 + 6)


def test_edges_ids_ports_and_points():
    p = page()
    a, b = p.node("a", "A", 0, 0, 40, 20), p.node("b", "B", 100, 0, 40, 20)
    e1 = p.edge(a, b, "first", exit=(1, 0.5), entry=(0, 0.5))
    e2 = p.edge(a, b, kind="dashed", points=[(70, 50)], both=True, straight=True)
    assert (e1, e2) == ("t.edge.a--b", "t.edge.a--b-2")
    c1, c2 = cell(p, e1), cell(p, e2)
    assert c1.value == "first" and c1.style["exitX"] == "1" and c1.style["entryY"] == "0.5"
    assert c2.points == [(70, 50)] and c2.style["startArrow"] == "block" and c2.style["edgeStyle"] == "none"


def test_legend():
    p = page()
    box = p.legend("l", "a sample", 0, 50, kind="dependency", style="strokeColor=#d64545;")
    line = cell(p, "t.legend.l")
    assert line.style["strokeColor"] == "#d64545" and line.source_point == (0, 50) and line.target_point == (40, 50)
    assert box == Box(0, 41, 46 + 120, 18)


def test_stack_places_shapes_downwards():
    p = page()
    s = p.stack(0, 100, 300, gap=6)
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
    box = p.frame("box", "Box", 0, 0, 400, 300)
    n = p.stack(16, 30, 300, gap=8, parent=box).node("n", "x", 36)
    assert n == Shape(16, 30, 300, 36, id="t.box.n")


def test_table():
    p = page()
    cols = [Column("item", "項目", 180, "grey"), ("a", "A", 175, "blue"), ("b", "B", 175, "blue")]
    rows = [
        Row("one", "項目一", [("確認済み", "green"), ("0", "green")]),
        ("two", "項目二", [("1\n2\n3", "orange"), ("x", None)]),
    ]
    box = p.table("res", 0, 100, cols, rows)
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
        p.table("r", 0, 0, [("k", "K", 100, None), ("a", "A", 100, None)], [("x", "X", [])])
    assert p.shapes == []


def test_lanes():
    p = page()
    lanes = [("a", "A", 200, "blue"), Column("b", "B", 180, "green")]
    box = p.lanes("ln", 0, 100, lanes, [("a", "x"), ("b", "y"), ("a", "z")], gap=20, head_h=30)
    s1, s2, s3 = (p[f"t.ln-step-{n}"] for n in (1, 2, 3))
    assert p["t.ln-lane-b"].x == 220
    assert s1.y == 150 and s2.y == s1.bottom + 20 and s3.y == s2.bottom + 20
    assert (s1.x, s2.x, s3.x, s2.w) == (0, 220, 0, 180)
    assert box == Box(0, 100, 400, s3.bottom - 100)
    assert cell(p, "t.ln-step-1").value == "① x"
    arrows = [c for c in p.data().cells if c.edge]
    assert [(c.source, c.target) for c in arrows] == [("t.ln-step-1", "t.ln-step-2"), ("t.ln-step-2", "t.ln-step-3")]


def test_lanes_numbers_past_twenty_and_edge_kind():
    p = page()
    p.lanes("ln", 0, 0, [("a", "A", 200)], [("a", f"s{n}") for n in range(1, 22)], edge_kind="flow")
    assert cell(p, "t.ln-step-21").value == "(21) s21"
    arrows = [c for c in p.data().cells if c.edge]
    assert len(arrows) == 20 and all(c.style["endArrow"] == "open" for c in arrows)


def test_lanes_without_steps_and_unknown_lane():
    p = page()
    assert p.lanes("ln", 0, 10, [("a", "A", 200)], [], head_h=30).bottom == 40
    with pytest.raises(ValueError):
        p.lanes("bad", 0, 100, [("a", "A", 200)], [("zzz", "x")])
    assert "t.bad-lane-a" not in p


def test_ladder():
    p = page()
    box = p.ladder(
        "ld",
        0,
        100,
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
            p.ladder("ld", 0, 0, ("L", None), ("R", None), [(">", "ok"), (bad, "a")])
    assert p.shapes == []


def test_adopt_reparents_siblings_inside_and_moves_the_frame_behind():
    p = page()
    a = p.node("a", "A", 20, 40, 50, 20)
    b = p.node("b", "B", 500, 40, 50, 20)
    frame = p.frame("f", "F", 0, 0, 200, 100)
    assert p.adopt(frame) == [a]
    assert [c.id for c in p.data().cells][2:] == ["t.f", "t.a", "t.b"]
    ca = cell(p, "t.a")
    assert (ca.parent, ca.x, ca.y) == ("t.f", 20, 40)
    assert p["t.a"] == a and b.id == "t.b"
    with pytest.raises(ValueError):
        p.adopt(a)  # not a container


def test_bounds():
    p = page()
    assert p.bounds() is None
    p.node("a", "A", 10, 20, 50, 20)
    p.node("b", "B", 100, 5, 50, 100)
    assert p.bounds() == Box(10, 5, 140, 100)
