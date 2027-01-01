# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: Settings → Security in the SPA, the API tokens section (plan spa-identity-wave-b, L3).

The shared e2e login has no second factor, so no code is asked for. Only the
token this test creates is revoked: the suite's own bearer token stays.

Covers: KAL-AUTH-049
"""

from __future__ import annotations

import re

import httpx
from playwright.sync_api import Browser, Page, expect

from tests.e2e import seed_helpers
from tests.e2e.conftest import login

LABEL = "Home Assistant on the shelf"


def test_a_token_is_shown_once_works_and_can_be_revoked(page: Page, base_url: str) -> None:
    """Covers: KAL-AUTH-049"""
    page.goto("/settings/security")
    tokens = page.get_by_test_id("api-tokens-section")
    tokens.get_by_label("Label").fill(LABEL)
    tokens.get_by_role("button", name="Create token").click()

    shown = page.get_by_role("dialog").get_by_test_id("api-token-value")
    expect(shown).to_have_value(re.compile(r"^kt_\d+_"), timeout=15000)
    raw = shown.input_value()
    page.get_by_role("dialog").get_by_role("button", name="Close").click()

    row = tokens.get_by_role("row").filter(has_text=LABEL)
    expect(row).to_contain_text("Active")
    expect(tokens).not_to_contain_text(raw)
    bearer = {"Authorization": f"Bearer {raw}"}
    assert httpx.get(f"{base_url}/api/v1/accounts/", headers=bearer).status_code == 200

    row.get_by_role("button", name="Revoke token").click()
    expect(row).to_contain_text("Revoked", timeout=15000)
    assert httpx.get(f"{base_url}/api/v1/accounts/", headers=bearer).status_code == 401


def test_an_empty_label_stands_at_its_field(page: Page) -> None:
    """Covers: KAL-AUTH-049"""
    page.goto("/settings/security")
    tokens = page.get_by_test_id("api-tokens-section")
    tokens.get_by_role("button", name="Create token").click()
    expect(tokens.get_by_text("Enter a label for the token.")).to_be_visible()


def test_signing_out_everywhere_asks_for_a_code_first(
    browser: Browser, base_url: str, renew_shared_login: None
) -> None:
    """Covers: KAL-AUTH-029, KAL-AUTH-046"""
    context = browser.new_context()
    try:
        page = context.new_page()
        login(page, base_url)
        seed_helpers.disable_mfa_for_all()
        codes = seed_helpers.enrol_mfa_keeping_sessions()

        page.goto(f"{base_url}/settings/security")
        page.get_by_role("button", name="Sign out everywhere").click()
        page.get_by_role("dialog").get_by_role("button", name="Sign out everywhere").click()

        code = page.get_by_test_id("step-up-code")
        expect(code).to_be_visible(timeout=10000)
        expect(page).to_have_url(f"{base_url}/settings/security")
        code.fill(codes[0])
        page.get_by_role("dialog").get_by_role("button", name="Confirm").click()

        expect(page).to_have_url(f"{base_url}/login", timeout=15000)
    finally:
        seed_helpers.disable_mfa_for_all()
        context.close()
