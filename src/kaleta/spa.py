# SPDX-License-Identifier: AGPL-3.0-or-later
"""The single-page app: which paths it answers, and how they are served (ADR-42).

A screen that moved to the SPA keeps its URL. The server answers it with one
HTML shell, behind the same page guard as every NiceGUI page, and the browser
loads the hashed scripts and styles from :data:`ASSETS_URL`. The frontend is
built by Vite from ``web/`` into :data:`BUILD_DIR`; a checkout without a build
runs as before, because nothing here is registered until a path is ported.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from nicegui import app as nicegui_app
from starlette.routing import compile_path
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from kaleta.i18n import available_languages
from kaleta.pwa import GROUND_DARK, GROUND_LIGHT

log = logging.getLogger(__name__)

#: The paths the SPA answers instead of a NiceGUI page: the one list. A path
#: may hold parameters, written as the router does: ``/funds/{fund_id}``.
#: ``scripts/export_web.py`` hands it to the frontend, whose tests refuse a
#: path without a screen.
PORTED_PATHS: tuple[str, ...] = (
    "/",
    "/accounts",
    "/budgets",
    "/categories",
    "/credit",
    "/credit-calculator",
    "/forecast",
    "/housekeeping",
    "/import",
    "/institutions",
    "/investments",
    "/net-worth",
    "/payees",
    "/payment-calendar",
    "/planned",
    "/reports",
    "/reports/budget-variance",
    "/reports/builder",
    "/reports/income-statement",
    "/reports/largest-transactions",
    "/reports/money-flow",
    "/reports/savings-rate",
    "/reports/spending-by-category",
    "/reports/top-merchants",
    "/reports/yoy",
    "/reports/ytd-summary",
    "/rules",
    "/settings/{tab}",
    "/tags",
    "/transactions",
    "/wizard",
    "/wizard/annual-review",
    "/wizard/budget-builder",
    "/wizard/gifts",
    "/wizard/monthly-readiness",
    "/wizard/pay-yourself",
    "/wizard/personal-loans",
    "/wizard/safety-funds",
    "/wizard/safety-funds/{fund_id}",
    "/wizard/scenarios",
    "/wizard/subscriptions",
    "/wizard/unplanned-radar",
)

#: Old addresses of ported pages, answered with a 302 for one release.
MOVED_PATHS: dict[str, str] = {
    # The owner merged the Budget Plan into Budgets (2026-12-23).
    "/budget-plan": "/budgets?tab=plan",
    # The owner merged the cash-flow statement into the income statement (2026-12-29).
    "/reports/cash-flow": "/reports/income-statement",
    # The owner merged the net-worth statement into Net Worth (2026-12-29).
    "/reports/net-worth-statement": "/net-worth",
}

#: The tabs of Settings, in the order they stand, with their icons.
SETTINGS_TABS: tuple[tuple[str, str], ...] = (
    ("general", "tune"),
    ("appearance", "palette"),
    ("features", "toggle_on"),
    ("notifications", "notifications"),
    ("privacy", "shield"),
    ("import", "upload_file"),
    ("data", "storage"),
    ("security", "security"),
    ("household", "group"),
    ("history", "history"),
    ("about", "info"),
)

#: The tabs the SPA shows at ``/settings/{tab}``, one per line. The others stay on
#: NiceGUI's ``/settings?tab=<name>`` until they are ported (plans spa-identity-wave-a
#: and spa-identity-wave-b).
SETTINGS_PORTED_TABS: frozenset[str] = frozenset(
    {
        "general",
        "appearance",
        "features",
        "import",
        "history",
        "notifications",
        "data",
        "privacy",
        "about",
        "security",
        "household",
    }
)

#: The tab an unknown name opens, as ``?tab=`` always did.
SETTINGS_FIRST_TAB = SETTINGS_TABS[0][0]


def settings_tab(tab: str) -> str:
    """The tab a name opens: a bare or unknown one the first, as it always did."""
    return tab if any(name == tab for name, _icon in SETTINGS_TABS) else SETTINGS_FIRST_TAB


def settings_tab_path(tab: str) -> str | None:
    """Where ``/settings?tab=<tab>`` goes now: the SPA's path, or ``None`` for NiceGUI."""
    name = settings_tab(tab)
    return f"/settings/{name}" if name in SETTINGS_PORTED_TABS else None


#: Where ``npm run build`` puts the frontend (``build.outDir`` in
#: ``web/vite.config.ts``). Ignored by git; the container build copies it in.
BUILD_DIR = Path(__file__).parent / "web_dist"

#: Vite's ``base`` plus its asset folder. Every file name in it has a hash.
ASSETS_URL = "/spa/assets"
_ASSET_MAX_AGE_SECONDS = 365 * 24 * 60 * 60

MISSING_BUILD = (
    "This page is part of Kaleta's web frontend, which is not built.\n"
    "Build it with: cd web && npm ci && npm run build\n"
)

# The three places in web/index.html that depend on who is asking. A script
# would need an exception in the page's policy; the server knows the answers.
_LANG = '<html lang="en">'
_THEME_COLOR = f'<meta name="theme-color" content="{GROUND_LIGHT}" />'
_BODY = "<body>"


class _AssetFiles(StaticFiles):
    """Files whose names change with their content, so a browser may keep them."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = f"private, max-age={_ASSET_MAX_AGE_SECONDS}, immutable"
        return response


@lru_cache(maxsize=8)
def _patterns(paths: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    return tuple(compile_path(path)[0] for path in paths)


def is_spa_path(path: str) -> bool:
    """Is ``path`` answered by the SPA: a ported page, or one of its files?"""
    if path.startswith(f"{ASSETS_URL}/"):
        return True
    return any(pattern.match(path) for pattern in _patterns(PORTED_PATHS))


def shell_html(template: str, *, language: str, dark: bool) -> str:
    """The built page in the member's language and mode, before any script runs.

    The mode is here so that a dark page does not start with a white flash, and
    the language so that a failure to load can be told in it.
    """
    lang = language if language in available_languages() else "en"
    page = template.replace(_LANG, f'<html lang="{lang}">')
    if dark:
        page = page.replace(_THEME_COLOR, _THEME_COLOR.replace(GROUND_LIGHT, GROUND_DARK))
        page = page.replace(_BODY, '<body class="body--dark">')
    return page


async def _shell() -> Response:
    index = BUILD_DIR / "index.html"
    if not index.is_file():
        log.error("No built frontend at %s; run `npm ci && npm run build` in web/", index)
        return PlainTextResponse(MISSING_BUILD, status_code=503)
    preferences = nicegui_app.storage.user
    page = shell_html(
        index.read_text(encoding="utf-8"),
        language=str(preferences.get("language", "en")),
        dark=bool(preferences.get("dark_mode", False)),
    )
    # Asked for every time: a release changes the names of the scripts in it.
    return HTMLResponse(page, headers={"Cache-Control": "no-cache"})


async def _settings_tab(tab: str) -> Response:
    """A ported tab is the SPA's; another is NiceGUI's; an unknown one is the first."""
    if tab in SETTINGS_PORTED_TABS:
        return await _shell()
    name = settings_tab(tab)
    target = settings_tab_path(name) or f"/settings?tab={name}"
    return RedirectResponse(target, status_code=302)


#: Ported paths that answer more than the shell.
_HANDLERS: dict[str, Callable[..., Awaitable[Response]]] = {"/settings/{tab}": _settings_tab}


def _moved_to(path: str) -> Callable[[], Awaitable[RedirectResponse]]:
    """A 302, so that nothing keeps the move as permanent."""

    async def moved() -> RedirectResponse:
        return RedirectResponse(path, status_code=302)

    return moved


def register_spa(app: FastAPI | None = None) -> None:
    """Serve the ported paths and the frontend's files.

    Before the NiceGUI views, so that a path held by both goes to the SPA.
    """
    if not PORTED_PATHS:
        return
    target = app or nicegui_app
    if not (BUILD_DIR / "index.html").is_file():
        log.error(
            "%d page(s) need the web frontend, and it is not built: they will answer 503. "
            "Run `npm ci && npm run build` in web/.",
            len(PORTED_PATHS),
        )
    for path in PORTED_PATHS:
        target.get(path, include_in_schema=False)(_HANDLERS.get(path, _shell))
    for old, new in MOVED_PATHS.items():
        target.get(old, include_in_schema=False)(_moved_to(new))
    # Not checked now: a build made while the app runs is picked up.
    target.mount(ASSETS_URL, _AssetFiles(directory=BUILD_DIR / "assets", check_dir=False))
