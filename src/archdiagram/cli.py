"""archdiagram: check and export .drawio files.

  archdiagram lint   [PATH ...] [--ignore RULE ...]       check the conventions (exit 1 on errors)
  archdiagram render [PATH ...] [--out DIR] [--scale N] [--jobs N]
                                                         export every page to PNG (default: next to each file)
  archdiagram check  [PATH ...] [options of both]          lint, then render
  archdiagram rules                                       list the lint rules

A PATH is a .drawio file or a directory (searched recursively). Without PATH, the current directory is used.
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

from .checks import RULES, lint
from .export import render


def _files(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for a in paths or ["."]:
        p = Path(a)
        if p.is_dir():
            files += sorted(f for f in p.rglob("*.drawio") if f.is_file())
        elif p.is_file():
            files.append(p)
        else:
            raise SystemExit(f"archdiagram: {a}: no such file or directory")
    if not files:
        raise SystemExit("archdiagram: no .drawio files")
    return files


def _lint(files: list[Path], ignore: list[str]) -> int:
    errors = 0
    for f in files:
        issues = lint(f, ignore=ignore)
        for i in issues:
            print(f"{f}: {i}")
        n = sum(i.level == "error" for i in issues)
        errors += n
        print(f"{f}: {n} error(s), {len(issues) - n} warning(s)")
    return 1 if errors else 0


def _render(files: list[Path], a: argparse.Namespace) -> None:
    for f in files:
        for png in render(f, a.out, scale=a.scale, jobs=a.jobs):
            print(png)


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if isinstance(s, io.TextIOWrapper):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(
        prog="archdiagram", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("rules", help="list the lint rules")
    for name in ("lint", "render", "check"):
        sp = sub.add_parser(name)
        sp.add_argument("paths", nargs="*", metavar="PATH")
        if name != "render":
            sp.add_argument("--ignore", action="append", default=[], choices=sorted(RULES), metavar="RULE")
        if name != "lint":
            sp.add_argument("--out", default=None, metavar="DIR")
            sp.add_argument("--scale", type=float, default=1.0)
            sp.add_argument("--jobs", type=int, default=None)
    a = ap.parse_args(argv)
    if a.cmd == "rules":
        for rule, text in RULES.items():
            print(f"{rule:16} {text}")
        return 0
    files = _files(a.paths)
    rc = _lint(files, a.ignore) if a.cmd != "render" else 0
    if a.cmd != "lint":
        _render(files, a)
    return rc


if __name__ == "__main__":
    sys.exit(main())
