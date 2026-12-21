#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check docs/architecture/screen-inventory.md against the pages in the code.

Usage: uv run python scripts/screen_inventory.py check

Fails when a ``@ui.page`` has no row, when a row still marked ``nicegui`` has no
page, when a row marked otherwise still has one, when the rows marked ``ported`` are
not the paths the SPA serves, or when a row's details are missing.
"""

from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TypeGuard

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "kaleta"
INVENTORY = ROOT / "docs" / "architecture" / "screen-inventory.md"

#: Views that nothing registers any more, kept until the owner decides about the
#: pilot (docs/plans/spa-pilot-tags.md). The app does not serve their pages.
KEPT_VIEWS = frozenset({SOURCE / "views" / "tags.py"})

VERDICTS = frozenset({"port", "merge", "drop"})
STATES = frozenset({"nicegui", "ported", "gone"})
#: | `/path` | [group](screens/group.md#anchor) | size | gaps | rules | artboard | verdict | state |
ROW = re.compile(
    r"^\| `(?P<path>/[^`]*)` \| \[[^\]]+\]\((?P<file>[^)#]+)#(?P<anchor>[^)]+)\) \|"
    r"(?:[^|]*\|){4} (?P<verdict>\w+) \| (?P<state>\w+) \|$"
)
ANCHOR = re.compile(r"^#{2,4} .*\{#(?P<anchor>[\w-]+)\}\s*$", re.MULTILINE)


@dataclass(frozen=True)
class Row:
    path: str
    file: str
    anchor: str
    verdict: str
    state: str


class PageFinder:
    """Finds the paths of all ``@ui.page`` functions without importing the app."""

    def __init__(self, source: Path) -> None:
        self._trees = {path: ast.parse(path.read_text("utf-8")) for path in source.rglob("*.py")}
        self._constants = self._collect_constants()

    def paths(self) -> dict[str, str]:
        """Page path → the file that registers it, relative to the repository."""
        found: dict[str, str] = {}
        for file, tree in self._trees.items():
            if file in KEPT_VIEWS:
                continue
            for node in ast.walk(tree):
                if self._is_page_call(node):
                    found[self._resolve(node.args[0], file)] = str(file.relative_to(ROOT))
        return found

    @staticmethod
    def _is_page_call(node: ast.AST) -> TypeGuard[ast.Call]:
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "page"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "ui"
            and bool(node.args)
        )

    def _collect_constants(self) -> dict[str, set[str]]:
        constants: dict[str, set[str]] = {}
        for tree in self._trees.values():
            for node in tree.body:
                if not isinstance(node, ast.Assign | ast.AnnAssign):
                    continue
                target = node.targets[0] if isinstance(node, ast.Assign) else node.target
                value = node.value.value if isinstance(node.value, ast.Constant) else None
                if isinstance(target, ast.Name) and isinstance(value, str):
                    constants.setdefault(target.id, set()).add(value)
        return constants

    def _resolve(self, node: ast.expr, file: Path) -> str:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.FormattedValue):
            return self._resolve(node.value, file)
        if isinstance(node, ast.JoinedStr):
            return "".join(self._resolve(part, file) for part in node.values)
        if isinstance(node, ast.Name) and len(self._constants.get(node.id, ())) == 1:
            return next(iter(self._constants[node.id]))
        sys.exit(f"{file}:{node.lineno}: cannot resolve this page's path")


def ported_paths() -> set[str]:
    """``PORTED_PATHS`` of ``kaleta.spa``, read without importing the app."""
    for node in ast.parse((SOURCE / "spa.py").read_text("utf-8")).body:
        match node:
            case ast.AnnAssign(target=ast.Name(id="PORTED_PATHS"), value=ast.Tuple() as paths):
                return set(ast.literal_eval(paths))
    sys.exit("spa.py: no PORTED_PATHS")


def read_rows() -> list[Row]:
    lines = INVENTORY.read_text("utf-8").splitlines()
    rows = [Row(**m.groupdict()) for m in map(ROW.match, lines) if m]
    unread = [line for line in lines if line.startswith("| `/")]
    if len(unread) != len(rows):
        sys.exit(f"{INVENTORY.name}: {len(unread) - len(rows)} row(s) are malformed")
    return rows


def problems(pages: dict[str, str], rows: list[Row]) -> list[str]:
    known = {row.path for row in rows}
    found = [
        f"{path}: page in {file} has no row" for path, file in pages.items() if path not in known
    ]
    if len(known) != len(rows):
        found.append("a path has more than one row")
    for row in rows:
        if row.verdict not in VERDICTS or row.state not in STATES:
            found.append(f"{row.path}: unknown verdict or state: {row.verdict}, {row.state}")
        if (row.state == "nicegui") != (row.path in pages):
            found.append(f"{row.path}: marked {row.state}, but the code says otherwise")
        details = INVENTORY.parent / row.file
        if not details.is_file() or row.anchor not in ANCHOR.findall(details.read_text("utf-8")):
            found.append(f"{row.path}: no details at {row.file}#{row.anchor}")
    return found


def not_served(ported: set[str], rows: list[Row]) -> list[str]:
    """Where the rows marked ``ported`` and the paths of the SPA disagree."""
    marked = {row.path for row in rows if row.state == "ported"}
    return [
        *(f"{path}: served by the SPA, but not marked ported" for path in sorted(ported - marked)),
        *(f"{path}: marked ported, but not in PORTED_PATHS" for path in sorted(marked - ported)),
    ]


def main() -> int:
    if sys.argv[1:] != ["check"]:
        print(__doc__)
        return 2
    pages, rows = PageFinder(SOURCE).paths(), read_rows()
    found = problems(pages, rows) + not_served(ported_paths(), rows)
    for problem in found:
        print(f"  - {problem}")
    left = sum(row.state == "nicegui" for row in rows)
    print(f"{len(pages)} pages in the code, {len(rows)} rows, {left} still on NiceGUI")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
