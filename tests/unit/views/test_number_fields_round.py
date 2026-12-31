# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every formatted number field rounds what it stores, not only what it shows.

Since NiceGUI 4.2, ``ui.number(format=...)`` formats the displayed value only;
rounding the stored value takes ``precision``. A field with ``format='%.2f'``
and no ``precision`` shows 12.35 but sends 12.346, which an amount schema
refuses (``decimal_places=2``). This reads every view file, so a field copied
without ``precision`` fails here rather than in a user's dialog.

Covers: KAL-UIX-006 through the e2e cases in ``tests/e2e/test_dialog_enter.py``;
this test only keeps new fields from losing the rounding.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from nicegui import Client, core, ui

VIEWS = Path(__file__).resolve().parents[3] / "src" / "kaleta" / "views"

#: ``%.2f`` → 2 decimals; ``%d`` → whole numbers.
_FIXED = re.compile(r"^%\.(\d+)f$")


def precision_for(fmt: str) -> int:
    """The ``precision`` a ``format`` string implies."""
    if fmt == "%d":
        return 0
    match = _FIXED.match(fmt)
    if match is None:
        raise ValueError(f"no known precision for format {fmt!r}: extend precision_for")
    return int(match.group(1))


def _is_ui_number(call: ast.Call) -> bool:
    func = call.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "number"
        and isinstance(func.value, ast.Name)
        and func.value.id == "ui"
    )


def _formatted_fields(root: Path = VIEWS) -> list[tuple[str, ast.Call]]:
    fields: list[tuple[str, ast.Call]] = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        fields.extend(
            (f"{path.relative_to(root)}:{node.lineno}", node)
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and _is_ui_number(node)
            and any(k.arg == "format" for k in node.keywords)
        )
    return fields


def _keyword(call: ast.Call, name: str) -> object:
    node = next(k.value for k in call.keywords if k.arg == name)
    return ast.literal_eval(node)


@pytest.mark.parametrize(("fmt", "expected"), [("%.2f", 2), ("%.0f", 0), ("%.6f", 6), ("%d", 0)])
def test_precision_for_a_format(fmt: str, expected: int) -> None:
    assert precision_for(fmt) == expected


def test_an_unknown_format_is_refused() -> None:
    with pytest.raises(ValueError):
        precision_for("%e")


def test_the_scan_finds_a_formatted_number_field(tmp_path: Path) -> None:
    """A scan that matched nothing would pass every check below.

    There were 41 such fields in the views; the last one left with the Features and
    Data tabs of Settings (plan spa-identity-wave-a), so the views hold none today and
    the scan is proved on a sample instead. A field added to a view that is still
    NiceGUI's is checked by the test below.
    """
    (tmp_path / "sample.py").write_text(
        "from nicegui import ui\n"
        "ui.number(value=1, format='%.2f', precision=2)\n"
        "ui.number(value=1)\n",
        encoding="utf-8",
    )
    assert [where for where, _ in _formatted_fields(tmp_path)] == ["sample.py:2"]


def test_every_formatted_number_field_has_the_matching_precision() -> None:
    wrong = []
    for where, call in _formatted_fields():
        fmt = _keyword(call, "format")
        assert isinstance(fmt, str), where
        if not any(k.arg == "precision" for k in call.keywords):
            wrong.append(f"{where}: format={fmt!r} without precision")
        elif _keyword(call, "precision") != precision_for(fmt):
            wrong.append(f"{where}: format={fmt!r} but precision={_keyword(call, 'precision')}")
    assert wrong == []


def test_precision_rounds_the_stored_value() -> None:
    """The library behaviour the rule above relies on (NiceGUI ≥ 4.2)."""
    # A client of its own. Without one NiceGUI starts its script mode for the
    # whole process, and every later test in it runs with that on.
    client = Client(ui.page("/"))
    try:
        with client:
            with_format = ui.number(value=12.346, format="%.2f")
            with_precision = ui.number(value=12.346, format="%.2f", precision=2)
        with_format.sanitize()
        with_precision.sanitize()
        assert with_format.value == 12.346
        assert with_precision.value == 12.35
    finally:
        client.delete()
    assert not core.script_mode
