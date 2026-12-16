# SPDX-License-Identifier: AGPL-3.0-or-later
"""Keep the keyboard focus on the page when a control's handler moves it."""

from __future__ import annotations

import json


def emit_and_refocus(selector: str, *, redrawn: bool = True) -> str:
    """A ``js_handler`` that emits the event, then focuses ``selector``.

    A handler that refreshes the zone it sits in replaces the control the
    keyboard was on, and one that hides or deletes its own control takes it
    away; either way the focus falls back to the page and the next Tab starts
    from the top. With ``redrawn`` the handler waits, up to a second, for an
    element that matches ``selector`` and was not on the page when the key
    was pressed, so an element about to be replaced is never the one focused.
    Without it, the element is there already and is focused at once.
    """
    target = json.dumps(selector)
    if not redrawn:
        return (
            "() => { emit();"
            f" const el = document.querySelector({target}); if (el) {{ el.focus(); }} }}"
        )
    return (
        "() => {"
        f" const before = new Set(document.querySelectorAll({target})); emit();"
        " (function refocus(n) {"
        f" const el = Array.from(document.querySelectorAll({target}))"
        ".find((x) => !before.has(x));"
        " if (el) { el.focus(); }"
        " else if (n > 0) { setTimeout(() => refocus(n - 1), 20); }"
        " })(50); }"
    )
