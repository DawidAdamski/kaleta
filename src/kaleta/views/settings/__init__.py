# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings page — tabbed structure with per-feature knobs."""

from __future__ import annotations

from fastapi.responses import RedirectResponse
from nicegui import ui

from kaleta.spa import settings_tab_path
from kaleta.views.settings.page import settings_page


def register() -> None:
    @ui.page("/settings")
    async def _route(tab: str = "") -> RedirectResponse | None:
        # A tab the SPA shows is answered there (plan spa-identity-wave-a).
        moved = settings_tab_path(tab)
        if moved is not None:
            return RedirectResponse(moved, status_code=302)
        await settings_page(tab=tab)
        return None
