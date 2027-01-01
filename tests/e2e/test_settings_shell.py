# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings, ported to the SPA (plans spa-identity-wave-a and -wave-b).

The SPA serves ``/settings/<tab>`` for every tab; NiceGUI's ``/settings?tab=<name>``
sends the browser there.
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


def test_security_and_household_open_in_the_spa(page: Page) -> None:
    """Wave B: both tabs are the SPA's; their panels fill as the lanes land."""
    page.goto("/settings/general")
    page.locator(".k-tabs").get_by_role("tab", name="Security").click()
    expect(page).to_have_url(re.compile(r"/settings/security$"))
    expect(page.get_by_test_id("security-panel")).to_be_attached()
    page.locator(".k-tabs").get_by_role("tab", name="Household").click()
    expect(page).to_have_url(re.compile(r"/settings/household$"))
    expect(page.get_by_test_id("household-panel")).to_be_attached()


def test_old_addresses_of_security_and_household_lead_to_the_spa(page: Page) -> None:
    page.goto("/settings?tab=security")
    expect(page).to_have_url(re.compile(r"/settings/security$"))
    expect(page.get_by_test_id("security-panel")).to_be_attached()
    page.goto("/settings?tab=household")
    expect(page).to_have_url(re.compile(r"/settings/household$"))
    expect(page.get_by_test_id("household-panel")).to_be_attached()
