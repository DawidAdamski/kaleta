# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings in two halves while it is ported (plan spa-identity-wave-a).

The SPA serves ``/settings/<tab>`` for the ported tabs; NiceGUI keeps
``/settings?tab=<name>`` for the others, and each half links to the other.
"""

from __future__ import annotations

import re

from playwright.sync_api import Page, expect

from kaleta.spa import SETTINGS_TABS


def test_the_old_address_opens_the_first_tab_in_the_spa(page: Page) -> None:
    page.goto("/settings")
    expect(page).to_have_url(re.compile(r"/settings/general$"))
    tabs = page.locator(".k-tabs").get_by_role("tab")
    expect(tabs).to_have_count(len(SETTINGS_TABS))


def test_an_unknown_tab_opens_the_first(page: Page) -> None:
    page.goto("/settings?tab=nonsense")
    expect(page).to_have_url(re.compile(r"/settings/general$"))
    page.goto("/settings/nonsense")
    expect(page).to_have_url(re.compile(r"/settings/general$"))


def test_the_halves_link_to_each_other(page: Page) -> None:
    page.goto("/settings/general")
    # Security stays on NiceGUI until wave B; the tabs of this wave move one by one.
    page.locator(".k-tabs").get_by_role("tab", name="Security").click()
    expect(page).to_have_url(re.compile(r"/settings\?tab=security$"))
    # NiceGUI's tab bar sends a ported tab back to the SPA.
    page.get_by_role("tab", name="General").click()
    expect(page).to_have_url(re.compile(r"/settings/general$"))
