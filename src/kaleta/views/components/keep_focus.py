# SPDX-License-Identifier: AGPL-3.0-or-later
"""Keep the keyboard focus on a control that its own handler redraws."""

from __future__ import annotations

import json


def emit_and_refocus(selector: str) -> str:
    """A ``js_handler`` that emits the event, then focuses the redrawn control.

    A handler that refreshes the zone it sits in replaces the control the
    keyboard was on, and the focus falls back to the page: the next Tab starts
    from the top. ``selector`` names the control in the redrawn zone; the
    handler waits, up to a second, for an element that matches it and is not
    the one that was pressed, and focuses that.
    """
    target = json.dumps(selector)
    return (
        "(e) => { const old = e.currentTarget; emit();"
        " (function refocus(n) {"
        f" const el = document.querySelector({target});"
        " if (el && el !== old) { el.focus(); }"
        " else if (n > 0) { setTimeout(() => refocus(n - 1), 20); }"
        " })(50); }"
    )
