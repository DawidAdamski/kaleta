# SPDX-License-Identifier: AGPL-3.0-or-later
"""Source surgery for the seeded defects (plan critic-calibration-coverage).

Pure functions from Python source to Python source: find the functions of a
module, cut some of them out, keep the ``Covers: KAL-…`` ids they carried, and
change how one API route is wired. No git and no model; ``seed_defects.py``
decides what to cut.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass

KAL_ID = re.compile(r"KAL-[A-Z]+-\d+")


@dataclass(frozen=True)
class Func:
    """A top-level function or a method, with its decorators (1-based, inclusive)."""

    name: str
    qualname: str
    start: int
    end: int
    text: str

    @property
    def is_test(self) -> bool:
        return self.name.startswith("test_")


def functions(source: str) -> list[Func]:
    """Top-level functions and methods of top-level classes; ``[]`` when it does not parse."""
    try:
        module = ast.parse(source)
    except SyntaxError:
        return []
    lines = source.splitlines(keepends=True)
    out: list[Func] = []

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                end = node.end_lineno or node.lineno
                text = "".join(lines[start - 1 : end])
                out.append(Func(node.name, prefix + node.name, start, end, text))
            elif isinstance(node, ast.ClassDef) and not prefix:
                visit(node.body, f"{node.name}.")

    visit(module.body, "")
    return out


def used_at_import(source: str, name: str) -> bool:
    """Is *name* used outside every function, so that importing the module runs it?"""
    inside = [(f.start, f.end) for f in functions(source)]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name):
            found = node.id == name
        elif isinstance(node, ast.Attribute):
            found = node.attr == name
        else:
            continue
        if found and not any(start <= node.lineno <= end for start, end in inside):
            return True
    return False


def mentions(text: str, name: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", text) is not None


def _drop_lines(source: str, spans: list[tuple[int, int]]) -> str:
    """*source* without the given line spans and the blank lines right above each."""
    lines = source.splitlines(keepends=True)
    gone: set[int] = set()
    for start, end in spans:
        gone.update(range(start, end + 1))
        above = start - 1
        while above >= 1 and not lines[above - 1].strip():
            gone.add(above)
            above -= 1
    return "".join(line for i, line in enumerate(lines, start=1) if i not in gone)


def cut_functions(source: str, qualnames: set[str]) -> str:
    """Remove the named functions; a class left without any method goes as a whole."""
    spans = [(f.start, f.end) for f in functions(source) if f.qualname in qualnames]
    for node in ast.parse(source).body:
        if not isinstance(node, ast.ClassDef):
            continue
        methods = [n for n in node.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
        if methods and all(f"{node.name}.{m.name}" in qualnames for m in methods):
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            spans.append((start, node.end_lineno or node.lineno))
    return _drop_lines(source, spans)


def drop_unused_imports(before: str, after: str) -> str:
    """Names *before* used and *after* only imports: taken out of the imports.

    Only names the cut orphaned go, so an import that was unused already stays.
    """

    def used(source: str) -> set[str]:
        tree = ast.parse(source)
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        # string annotations and mock.patch targets count as a use
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                names.update(re.findall(r"\w+", n.value))
        return names

    orphaned = used(before) - used(after)
    if not orphaned:
        return after
    lines = after.splitlines(keepends=True)
    edits: list[tuple[int, int, str]] = []
    for node in ast.parse(after).body:
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        keep = [a for a in node.names if (a.asname or a.name.split(".")[0]) not in orphaned]
        if len(keep) == len(node.names):
            continue
        names = [f"{a.name} as {a.asname}" if a.asname else a.name for a in keep]
        edits.append((node.lineno, node.end_lineno or node.lineno, _import_text(node, names)))
    for start, end, text in reversed(edits):
        lines[start - 1 : end] = [text] if text else []
    return "".join(lines)


def _import_text(node: ast.Import | ast.ImportFrom, names: list[str]) -> str:
    if not names:
        return ""
    if isinstance(node, ast.Import):
        return f"import {', '.join(names)}\n"
    head = f"from {'.' * node.level}{node.module or ''} import "
    line = head + ", ".join(names)
    if len(line) <= 100:
        return line + "\n"
    return head + "(\n" + "".join(f"    {n},\n" for n in names) + ")\n"


def add_import(source: str, module: str, name: str) -> str:
    """Import *name* from *module*, next to what the file already imports from it."""
    lines = source.splitlines(keepends=True)
    body = ast.parse(source).body
    for node in body:
        if isinstance(node, ast.ImportFrom) and node.module == module and node.level == 0:
            if any(a.name == name and a.asname is None for a in node.names):
                return source
            names = [f"{a.name} as {a.asname}" if a.asname else a.name for a in node.names]
            text = _import_text(node, sorted([*names, name]))
            lines[node.lineno - 1 : node.end_lineno or node.lineno] = [text]
            return "".join(lines)
    at = after_imports(source)
    lines.insert(at, f"from {module} import {name}\n")
    return "".join(lines)


def after_imports(source: str) -> int:
    """Index of the line after the last top-level import (0 = before everything)."""
    body = ast.parse(source).body
    ends = [n.end_lineno or n.lineno for n in body if isinstance(n, ast.Import | ast.ImportFrom)]
    if ends:
        return max(ends)
    first = body[0] if body else None
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
        return first.end_lineno or first.lineno  # the module docstring
    return 0


def add_covers(source: str, ids: list[str]) -> str | None:
    """Name *ids* in the docstring of the first test left; ``None`` when no test is left."""
    target = next((f for f in functions(source) if f.is_test), None)
    if target is None:
        return None
    wanted = f"Covers: {', '.join(ids)}"
    lines = source.splitlines(keepends=True)
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if node.name != target.name or (node.end_lineno or 0) != target.end:
            continue
        first = node.body[0]
        pad = " " * first.col_offset
        doc = ast.get_docstring(node, clean=False)
        if doc is None:
            lines.insert(first.lineno - 1, f'{pad}"""{wanted}"""\n')
        else:
            end = (first.end_lineno or first.lineno) - 1
            head, quote, tail = lines[end].rpartition('"""')
            if not quote:
                return None  # a docstring in another quote style: leave it alone
            lines[end] = f"{head.rstrip()}\n\n{pad}{wanted}\n{pad}{quote}{tail}"
        return "".join(lines)
    return None


# ── API routes ───────────────────────────────────────────────────────────
_ROUTE = re.compile(r"^@router\.(get|post|put|patch|delete)\(", re.M)


def routes(source: str) -> list[Func]:
    """The module's functions registered on its ``router``."""
    return [f for f in functions(source) if _ROUTE.search(f.text)]


def replace_in(source: str, func: Func, old: str, new: str) -> str:
    """Replace *old* by *new* inside one function only."""
    return source.replace(func.text, func.text.replace(old, new), 1)


def twin_router(source: str, func: Func, twin: str) -> str | None:
    """Register *func* on a second router *twin*, built like ``router`` but without its guards."""
    module = ast.parse(source)
    node = next(
        (
            n for n in module.body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "router" for t in n.targets)
            and isinstance(n.value, ast.Call)
        ),
        None,
    )  # fmt: skip
    if node is None or not isinstance(node.value, ast.Call):
        return None
    kept = [ast.unparse(a) for a in node.value.args]
    kept += [
        f"{k.arg}={ast.unparse(k.value)}"
        for k in node.value.keywords
        if k.arg and k.arg != "dependencies"
    ]
    text = f"{twin} = {ast.unparse(node.value.func)}({', '.join(kept)})\n".replace("'", '"')
    moved = replace_in(source, func, "@router.", f"@{twin}.")
    if moved == source:
        return None
    lines = moved.splitlines(keepends=True)
    lines.insert(node.end_lineno or node.lineno, text)
    return "".join(lines)
