# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: each page states its language, its name and its colour scheme.

Covers: KAL-UIX-003, KAL-UIX-004, KAL-UIX-005

Language and dark mode are stored on the server per sign-in, so the tests that
change them sign in with a browser of their own and leave the shared one alone.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Browser, Page, expect

from tests.e2e.conftest import login


def _ready(page: Page) -> None:
    """The page is live: a NiceGUI page's socket is up, or the SPA's shell is drawn."""
    page.wait_for_function(
        """() => window.did_handshake === true
            || document.querySelector('[data-testid="spa-shell"]') !== null""",
        timeout=20000,
    )


def test_the_page_says_which_language_it_is_in(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-UIX-003"""
    page = page_no_auth
    html = page.locator("html")
    page.goto(f"{base_url}/login")
    expect(html).to_have_attribute("lang", "en")

    login(page, base_url)
    page.goto(f"{base_url}/transactions")
    expect(html).to_have_attribute("lang", "en")

    page.goto(f"{base_url}/settings")
    _ready(page)
    page.get_by_label("Select language", exact=True).click()
    page.get_by_role("option", name="Polski", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Ustawienia", timeout=15000)
    expect(html).to_have_attribute("lang", "pl")
    page.goto(f"{base_url}/transactions")
    expect(html).to_have_attribute("lang", "pl")


@pytest.mark.parametrize("width", [1360, 390])
def test_the_page_has_one_main_heading(page: Page, base_url: str, width: int) -> None:
    """Covers: KAL-UIX-004"""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/transactions")
    _ready(page)

    # By role: a heading hidden from a screen reader would not be found.
    expect(page.get_by_role("heading", level=1)).to_have_count(1)
    expect(page.get_by_role("heading", level=1, name="Transactions", exact=True)).to_have_count(1)


def test_the_login_page_has_one_main_heading(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-UIX-004"""
    page_no_auth.goto(f"{base_url}/login")
    _ready(page_no_auth)

    heading = page_no_auth.get_by_role("heading", level=1)
    expect(heading).to_have_count(1)
    expect(heading).to_have_class("k-auth-title")


def test_a_dark_page_never_starts_light(browser: Browser, base_url: str) -> None:
    """Covers: KAL-UIX-005"""
    # A worker would fetch the script itself, past `page.route`.
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    login(page, base_url)
    # A page NiceGUI still draws (the e2e login runs the instance): the claim is about
    # its first paint.
    page.goto(f"{base_url}/admin")
    _ready(page)
    page.locator(".q-btn").filter(has=page.locator("i", has_text="dark_mode")).click()
    expect(page.locator("body.body--dark")).to_have_count(1, timeout=10000)

    # Without NiceGUI's script the page stays as the server sent it.
    page.route("**/nicegui.js", lambda route: route.abort())
    page.reload()

    expect(page.locator("body.body--dark")).to_have_count(0)
    expect(page.locator("body")).to_have_css("background-color", "rgb(23, 22, 19)")
    expect(page.locator('meta[name="color-scheme"]')).to_have_attribute("content", "dark")
    expect(page.locator('meta[name="theme-color"]')).to_have_attribute("content", "#171613")
    context.close()
