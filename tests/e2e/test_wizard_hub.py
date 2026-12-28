# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the Financial Wizard's hub: what needs attention, the suggestion, routines.

Covers: KAL-WAC-006, KAL-WAC-007, KAL-SET-009, KAL-SET-010, KAL-SET-011

The e2e family is shared, so counts are read from the page before and after,
and what a test dismisses is brought back through the API at the end.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e import seed_helpers as sh

DISMISSALS = "/api/v1/wizard/dismissals"


class HubPage:
    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open(self) -> None:
        self.page.goto(f"{self.base_url}/wizard")
        expect(self.page.locator('[data-section="setup"]')).to_be_visible(timeout=15000)

    def attention(self) -> Locator:
        return self.page.get_by_test_id("wizard-attention")

    def row(self, text: str | re.Pattern[str]) -> Locator:
        return self.attention().locator("[data-action-kind]").filter(has_text=text)

    def eyebrow(self) -> Locator:
        return self.page.locator("[data-page-eyebrow]")

    def restore_dismissals(self) -> None:
        """What a test dismissed: the login is shared by every test of the worker."""
        csrf = self.page.request.get(f"{self.base_url}/api/v1/session").json()["csrf_token"]
        response = self.page.request.delete(
            f"{self.base_url}{DISMISSALS}",
            headers={"X-Kaleta-CSRF": csrf, "Sec-Fetch-Site": "same-origin"},
        )
        assert response.status == 204, response.text()


@pytest.fixture
def hub(page: Page, base_url: str) -> Iterator[HubPage]:
    screen = HubPage(page, base_url)
    yield screen
    screen.restore_dismissals()


def test_the_banner_leads_to_why_a_fund_needs_attention(hub: HubPage) -> None:
    """Covers: KAL-WAC-006

    Three or more funds below target fold into one row (KAL-WAC-007), and the shared
    e2e database may hold other tests' funds: the fund is then named inside that row.
    """
    account = sh.seed_account("Reserve WAC6 E2E")
    fund = sh.seed_reserve_fund("Cushion WAC6 E2E", 100000.0, account)
    try:
        hub.page.goto(f"{hub.base_url}/")
        hub.page.get_by_role("button", name="Open financial wizard").click()
        expect(hub.page).to_have_url(re.compile(r"/wizard#attention$"), timeout=15000)

        own = hub.row("Cushion WAC6 E2E is below target")
        folded = hub.row(re.compile(r"Funds below target: \d+"))
        expect(own.or_(folded)).to_be_visible(timeout=15000)
        if folded.count():
            folded.get_by_role("button", name="Show all").click()
            folded.get_by_role("link", name="Cushion WAC6 E2E is below target").click()
        else:
            expect(own).to_contain_text(re.compile(r"\d+% funded — top it up to stay on plan\."))
            own.get_by_role("link", name="Open").click()
        expect(hub.page).to_have_url(re.compile(rf"/wizard/safety-funds\?focus={fund}$"))
    finally:
        sh.delete_reserve_fund(fund)
        sh.delete_account(account)


def test_three_renewals_are_one_row_that_opens_to_their_names(hub: HubPage) -> None:
    """Covers: KAL-WAC-007"""
    due = datetime.date.today() - datetime.timedelta(days=3)
    names = ("Alpha WAC7 E2E", "Beta WAC7 E2E", "Gamma WAC7 E2E")
    ids = [sh.seed_subscription(name, 20.0, next_expected_at=due) for name in names]
    try:
        hub.open()
        row = hub.row(re.compile(r"Subscription renewals due: \d+"))
        expect(row).to_be_visible()
        expect(row.get_by_role("link", name="Alpha WAC7 E2E renewal is due")).to_have_count(0)

        row.get_by_role("button", name="Show all").click()
        for name in names:
            expect(row.get_by_role("link", name=f"{name} renewal is due")).to_be_visible()
        row.get_by_role("button", name="Hide").click()
        expect(row.get_by_role("link", name=f"{names[0]} renewal is due")).to_have_count(0)
    finally:
        for subscription in ids:
            sh.delete_subscription(subscription)


def test_dismissing_the_suggestion_counts_one_fewer(hub: HubPage) -> None:
    """Covers: KAL-SET-009, KAL-SET-010"""
    # An institution without a logo: a suggestion that waits whatever else is seeded.
    institution = sh.seed_institution("No logo SET9 E2E")
    # Setup done, whatever ran before: the suggestion waits for it.
    account = sh.seed_account("Setup SET9 E2E", institution_id=institution)
    spend = sh.seed_category("Spend SET9 E2E")
    earn = sh.seed_income_category("Earn SET9 E2E")
    sh.seed_transaction(account, spend, 10.0, description="set9")
    try:
        hub.open()
        card = hub.page.locator(".mentor")
        expect(card.get_by_role("button", name="Dismiss")).to_be_visible()
        before = _waiting(hub.eyebrow())
        title = card.locator(".spa-text-heading").inner_text()

        card.get_by_role("button", name="Dismiss").click()

        expect(card).not_to_contain_text(title, timeout=10000)
        assert _waiting(hub.eyebrow()) == before - 1
        hub.open()
        assert _waiting(hub.eyebrow()) == before - 1
    finally:
        sh.delete_account(account)
        for category in (spend, earn):
            sh.delete_category(category)
        sh.delete_institution(institution)


def test_every_routine_opens_its_page(hub: HubPage) -> None:
    """Covers: KAL-SET-011"""
    hub.open()
    rows = hub.page.locator("[data-step]")
    expect(rows).to_have_count(14)
    expect(rows.get_by_role("link", name="Open")).to_have_count(14)

    hub.page.locator("[data-step='salary']").get_by_role("link", name="Open").click()
    expect(hub.page).to_have_url(f"{hub.base_url}/wizard/pay-yourself", timeout=10000)
    expect(hub.page.get_by_text("Look-back window")).to_be_visible(timeout=10000)


def _waiting(eyebrow: Locator) -> int:
    """`Setup complete · 2 suggestions waiting` -> 2; `nothing waiting` -> 0."""
    expect(eyebrow).not_to_be_empty()
    match = re.search(r"(\d+) suggestions? waiting", eyebrow.inner_text(), re.IGNORECASE)
    return int(match.group(1)) if match else 0
