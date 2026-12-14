# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every icon-only button in the views has a name a screen reader can say.

The browser test sees the pages it opens; this reads every view file, so a new
unnamed button fails wherever it is.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from nicegui import Client, core, ui

from kaleta.views.components.icon_button import icon_button

VIEWS = Path(__file__).resolve().parents[3] / "src" / "kaleta" / "views"

#: One opening tag. A ``>`` inside quotes does not end it.
_QUOTED = r"\"[^\"]*\"|'[^']*'"
_Q_BTN = re.compile(rf"<q-btn\b(?:{_QUOTED}|[^>\"'])*>")
_NAMING = {"label", ":label", "aria-label", ":aria-label"}


def _is_icon_only(call: ast.Call) -> bool:
    """``ui.button(icon=…)`` with no text."""
    func = call.func
    keywords = {k.arg for k in call.keywords}
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "button"
        and isinstance(func.value, ast.Name)
        and func.value.id == "ui"
        and not call.args
        and "icon" in keywords
        and "text" not in keywords
    )


def _chain(call: ast.Call, parents: dict[ast.AST, ast.AST]) -> ast.AST:
    """The whole of ``ui.button(…).props(…).classes(…)``."""
    top: ast.AST = call
    while isinstance(attribute := parents.get(top), ast.Attribute) and isinstance(
        outer := parents.get(attribute), ast.Call
    ):
        top = outer
    return top


def _bound_name(chain: ast.AST, parents: dict[ast.AST, ast.AST]) -> str | None:
    """``name`` in ``name = ui.button(…)`` and in ``with ui.button(…) as name``."""
    parent = parents.get(chain)
    if isinstance(parent, ast.Assign):
        return ast.unparse(parent.targets[0])
    if isinstance(parent, ast.withitem) and parent.optional_vars is not None:
        return ast.unparse(parent.optional_vars)
    return None


def _enclosing_function(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> ast.AST:
    while node in parents and not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        node = parents[node]
    return node


def _is_named(call: ast.Call, parents: dict[ast.AST, ast.AST]) -> bool:
    chain = _chain(call, parents)
    if any(
        isinstance(n, ast.Constant) and isinstance(n.value, str) and "aria-label" in n.value
        for n in ast.walk(chain)
    ):
        return True
    name = _bound_name(chain, parents)
    return name is not None and any(
        isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == f"{name}.props['aria-label']"
        for n in ast.walk(_enclosing_function(call, parents))
    )


def _templates(tree: ast.AST) -> list[tuple[int, str]]:
    """Every string with a ``<q-btn``; an f-string is its constant parts joined."""
    inside_f_string = {
        id(part) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for part in n.values
    }
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            parts = [v.value for v in node.values if isinstance(v, ast.Constant)]
            text = "".join(str(p) for p in parts)
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in inside_f_string
        ):
            text = node.value
        else:
            continue
        if "<q-btn" in text:
            found.append((node.lineno, text))
    return found


def unnamed_icon_buttons(source: str) -> list[str]:
    """What is wrong in one view file, as ``line: problem``."""
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    problems = [
        f"{node.lineno}: ui.button(icon=…) without a name, use icon_button"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _is_icon_only(node) and not _is_named(node, parents)
    ]
    for line, text in _templates(tree):
        tags = _Q_BTN.findall(text)
        if len(tags) != text.count("<q-btn"):
            problems.append(f"{line}: a <q-btn> tag that does not end in the same string")
        for tag in tags:
            names = set(re.findall(r"[\w:@.-]+(?==)", re.sub(_QUOTED, "", tag)))
            if names & {"icon", ":icon"} and not names & _NAMING:
                problems.append(f"{line}: {tag}")
    return problems


@pytest.mark.parametrize("path", sorted(VIEWS.rglob("*.py")), ids=lambda p: str(p.name))
def test_every_icon_button_has_a_name(path: Path) -> None:
    problems = unnamed_icon_buttons(path.read_text(encoding="utf-8"))
    assert not problems, f"{path.relative_to(VIEWS)}\n" + "\n".join(problems)


@pytest.mark.parametrize(
    "source",
    [
        'ui.button(icon="edit", on_click=f).props("flat")',
        'ui.button(icon="edit").tooltip(t("common.edit"))',
        'b = ui.button(icon="edit")\nother.props["aria-label"] = "x"',
        # A name in another function is another button's.
        'def a():\n  b = ui.button(icon="x")\ndef c():\n  b.props["aria-label"] = "x"',
        # One named button does not excuse its neighbour.
        """s = '<q-btn icon="a" aria-label="A" /><q-btn icon="b" />'""",
        """s = '<q-btn icon="a" :disable="n > 1" /><q-btn icon="b" label="B" />'""",
        """s = f'<q-btn icon="a" {extra} />'""",
        # `label=` inside another attribute's value is not a name.
        """s = '<q-btn icon="a" @click="label=1" />'""",
    ],
)
def test_the_check_finds_an_unnamed_button(source: str) -> None:
    assert len(unnamed_icon_buttons(source)) == 1


@pytest.mark.parametrize(
    "source",
    [
        'ui.button("Edit", icon="edit")',
        'ui.button(text="Edit", icon="edit")',
        """ui.button(icon="edit").props(f'flat aria-label="{x}"')""",
        'b = ui.button(icon="edit")\nb.props["aria-label"] = "Edit"',
        'with ui.button(icon="edit") as b:\n  b.props["aria-label"] = "Edit"',
        """s = f'<q-btn icon="a" :disable="n > 1" aria-label="{x}" />'""",
        """s = '<q-btn :label="row.name" :icon-right="i" />'""",
    ],
)
def test_the_check_accepts_a_named_button(source: str) -> None:
    assert unnamed_icon_buttons(source) == []


def test_a_quote_in_the_label_stays_in_the_label() -> None:
    """The name is one value, whatever the translation holds."""
    # A client of its own. Without one NiceGUI starts its script mode for the
    # whole process, and every later test in it runs with that on.
    client = Client(ui.page("/"))
    try:
        with client:
            button = icon_button("edit", 'Edit "Groceries" disable')
        assert button.props["aria-label"] == 'Edit "Groceries" disable'
        assert "disable" not in button.props
    finally:
        client.delete()
    assert not core.script_mode
