"""Export the pages of a .drawio file to PNG with the draw.io desktop app (its command line)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .drawio import load

_INSTALLS: tuple[str, ...] = (
    r"C:\Program Files\draw.io\draw.io.exe",
    "/Applications/draw.io.app/Contents/MacOS/draw.io",
    "/opt/drawio/drawio",
    "/snap/bin/drawio",
)


def _installs() -> list[str]:
    """The usual install places, absolute only; the per-user Windows one only where LOCALAPPDATA is set."""
    places = list(_INSTALLS)
    if local := os.environ.get("LOCALAPPDATA"):
        places.insert(1, os.path.join(local, "Programs", "draw.io", "draw.io.exe"))
    return places


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def drawio_executable() -> str:
    """The draw.io desktop executable: $DRAWIO_EXE, `draw.io` / `drawio` on PATH, or a usual install place."""
    if env := os.environ.get("DRAWIO_EXE"):
        if Path(env).is_file():
            return env
        raise FileNotFoundError(f"DRAWIO_EXE is set to {env!r}, which does not exist")
    for c in (shutil.which("draw.io"), shutil.which("drawio"), *_installs()):
        if c and Path(c).is_file():
            return c
    raise FileNotFoundError("draw.io desktop was not found; install it or set DRAWIO_EXE")


def png_name(stem: str, index: int, total: int, key: str) -> str:
    """`<stem>-<NN>-<key>.png`: NN is the 1-based page index, two digits or as many as the page count needs."""
    return f"{stem}-{index:0{max(2, len(str(total)))}d}-{key}.png"


def render(
    path: str | os.PathLike[str],
    out_dir: str | os.PathLike[str] | None = None,
    *,
    pages: Iterable[int] | None = None,
    scale: float = 1.0,
    border: int = 10,
    jobs: int | None = None,
    timeout: float = 300,
) -> list[Path]:
    """Write one PNG per page (see png_name) and return their paths, in page order.

    out_dir: defaults to the directory of the .drawio file.
    pages: 1-based page indices to export; None exports every page and also deletes this file's PNGs of pages
           that no longer exist (e.g. after a page was removed).
    jobs: draw.io processes run at once (default: up to 4).
    """
    src = Path(path)
    out = Path(out_dir) if out_dir is not None else src.parent
    keys = [p.key for p in load(src)]
    total = len(keys)
    wanted = list(range(1, total + 1)) if pages is None else sorted(set(pages))
    if bad := [i for i in wanted if not 1 <= i <= total]:
        raise ValueError(f"{src.name} has {total} page(s); there is no page {bad[0]}")
    exe = drawio_executable()
    out.mkdir(parents=True, exist_ok=True)
    targets = {i: out / png_name(src.stem, i, total, keys[i - 1] or str(i)) for i in wanted}
    if pages is None:
        own = re.compile(rf"{re.escape(src.stem)}-\d{{2,}}-.+\.png")
        for old in out.iterdir():
            if own.fullmatch(old.name) and old not in targets.values():
                old.unlink()

    def export(i: int) -> Path:
        dst = targets[i]
        dst.unlink(missing_ok=True)  # so a stale file cannot pass for this export
        cmd = [
            exe,
            "-x",
            "-f",
            "png",
            "--border",
            str(border),
            "-s",
            f"{scale:g}",
            "-p",
            str(i),
            "-o",
            str(dst),
            str(src),
        ]
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)
        if r.returncode != 0 or not dst.is_file():
            err = r.stderr.decode(errors="replace").strip()
            raise RuntimeError(f"draw.io failed on page {i} of {src} (exit {r.returncode}): {err[-1000:]}")
        return dst

    n = min(jobs or 4, len(wanted)) or 1
    if n == 1:
        return [export(i) for i in wanted]
    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(export, wanted))
