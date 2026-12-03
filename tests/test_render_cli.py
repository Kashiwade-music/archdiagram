import subprocess

import pytest

from archdiagram import Diagram, render
from archdiagram import export as render_module
from archdiagram.cli import main
from archdiagram.export import png_name


def test_png_names():
    assert png_name("overview", 1, 15, "overview") == "overview-01-overview.png"
    assert png_name("overview", 9, 9, "blocks") == "overview-09-blocks.png"
    assert png_name("big", 5, 100, "x") == "big-005-x.png"
    assert png_name("big", 7, 1000, "x") == "big-0007-x.png"


@pytest.fixture
def drawio(tmp_path):
    d = Diagram()
    for key in ("one", "two"):
        d.page(key).node("a", "A", (0, 0), 40, 20)
    f = tmp_path / "x.drawio"
    d.save(f)
    return f


@pytest.fixture
def fake_drawio(monkeypatch):
    """Stands in for the draw.io executable: writes the output file and records the command."""
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        out = cmd[cmd.index("-o") + 1]
        with open(out, "wb") as f:
            f.write(b"png")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(render_module, "drawio_executable", lambda: "drawio")
    monkeypatch.setattr(render_module.subprocess, "run", run)
    return calls


def test_render_writes_each_page_and_removes_only_its_own_stale_pngs(drawio, fake_drawio):
    keep = [drawio.parent / n for n in ("x-notes.png", "x-other-01-a.png", "y-01-one.png")]
    stale = drawio.parent / "x-03-gone.png"
    for f in [*keep, stale]:
        f.write_bytes(b"")
    out = render(drawio, jobs=2)
    assert [p.name for p in out] == ["x-01-one.png", "x-02-two.png"]
    assert sorted(c[c.index("-p") + 1] for c in fake_drawio) == ["1", "2"]
    assert all(f.exists() for f in keep) and not stale.exists()


def test_render_selected_pages_keeps_the_others(drawio, fake_drawio):
    other = drawio.parent / "x-01-one.png"
    other.write_bytes(b"old")
    assert [p.name for p in render(drawio, pages=[2])] == ["x-02-two.png"]
    assert other.read_bytes() == b"old"
    with pytest.raises(ValueError):
        render(drawio, pages=[3])


def test_render_reports_draw_io_errors(drawio, monkeypatch):
    monkeypatch.setattr(render_module, "drawio_executable", lambda: "drawio")
    monkeypatch.setattr(
        render_module.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, b"", b"boom")
    )
    with pytest.raises(RuntimeError, match="boom"):
        render(drawio, jobs=1)


def test_install_places_are_absolute(monkeypatch, tmp_path):
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    assert render_module._installs() == list(render_module._INSTALLS)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert render_module._installs()[1] == str(tmp_path / "Programs" / "draw.io" / "draw.io.exe")


def test_drawio_executable_lookup(monkeypatch, tmp_path):
    exe = tmp_path / "draw.io.exe"
    exe.write_text("")
    monkeypatch.setenv("DRAWIO_EXE", str(exe))
    assert render_module.drawio_executable() == str(exe)
    monkeypatch.setenv("DRAWIO_EXE", str(tmp_path / "missing.exe"))
    with pytest.raises(FileNotFoundError, match="DRAWIO_EXE"):
        render_module.drawio_executable()
    monkeypatch.delenv("DRAWIO_EXE")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(render_module, "_INSTALLS", ())
    monkeypatch.setattr(render_module.shutil, "which", lambda name: None)
    local = tmp_path / "Programs" / "draw.io" / "draw.io.exe"
    with pytest.raises(FileNotFoundError, match="not found"):
        render_module.drawio_executable()
    local.parent.mkdir(parents=True)
    local.write_text("")
    assert render_module.drawio_executable() == str(local)


def test_cli_lint_exit_codes(tmp_path, capsys):
    good = Diagram()
    good.page("g").node("a", "A", (0, 0), 40, 20)
    good.save(tmp_path / "good.drawio")
    assert main(["lint", str(tmp_path)]) == 0
    bad = Diagram()
    bad.page("b").node("a", "<b>A</b>", (0, 0), 40, 20)
    (tmp_path / "sub").mkdir()
    bad.save(tmp_path / "sub" / "bad.drawio")
    assert main(["lint", str(tmp_path)]) == 1
    assert main(["lint", str(tmp_path), "--ignore", "plain-label"]) == 0
    assert "plain-label" in capsys.readouterr().out


def test_cli_rules(capsys):
    assert main(["rules"]) == 0
    assert "no-overlap" in capsys.readouterr().out
