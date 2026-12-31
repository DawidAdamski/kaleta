# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: axe, the standard accessibility checker, on the main pages.

Covers: KAL-UIX-002

axe-core comes inside the ``axe-playwright-python`` package, so nothing here
needs the network. Each case compares what axe reports on one page with that
page's own entries in ``KNOWN``, in both directions: a new problem fails, and so
does an entry whose problem is gone. The list can only shrink.

What axe cannot see: an element that only reacts to a click, or a page without a
heading. The plans that fix those carry their own tests.
"""

from __future__ import annotations

import datetime
from collections.abc import Generator
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Locator, Page, expect

from tests.e2e.accounts_page import AccountsPage
from tests.e2e.planned_page import PlannedPage
from tests.e2e.seed_helpers import (
    clear_gifts,
    clear_holdings,
    delete_account,
    delete_category,
    delete_institution,
    delete_payee,
    delete_personal_loan,
    delete_planned_transaction,
    delete_reserve_fund,
    delete_subscription,
    delete_tag,
    delete_transaction,
    seed_account,
    seed_budget,
    seed_category,
    seed_gift,
    seed_holding,
    seed_institution,
    seed_irregular_charges,
    seed_irregular_item,
    seed_payee,
    seed_personal_loan,
    seed_planned_transaction,
    seed_reserve_fund,
    seed_rule,
    seed_subscription,
    seed_tag,
    seed_transaction,
    update_account,
)

DESKTOP = 1360
PHONE = 390

ACCOUNT = "Axe account"
CATEGORY = "Axe category"
PURCHASE = "Axe purchase"
PLAN = "Axe plan"
TAG = "Axe tag"
PAYEE = "Axe payee"
RULE = "Axe rule"
INSTITUTION = "Axe institution"

#: (path, viewport width, an element that only the finished page has). Without
#: the last one the check would pass on a page that is still empty.
PAGES: list[tuple[str, int, str]] = [
    # The last widget of the default set.
    ("/", DESKTOP, '#dash-grid [data-widget-id="net_worth_trend"] canvas'),
    ("/transactions", DESKTOP, f'main >> text="{PURCHASE}"'),
    ("/budgets", DESKTOP, f'main >> text="{CATEGORY}"'),
    ("/payment-calendar", DESKTOP, f'main >> text="{PLAN}"'),
    ("/reports", DESKTOP, 'main >> text="Open Builder"'),
    ("/reports/budget-variance", DESKTOP, f'main td:text-is("{CATEGORY}")'),
    ("/reports/builder", DESKTOP, "main >> text=/transactions? in the ledger/"),
    ("/reports/income-statement", DESKTOP, f'main td:text-is("{CATEGORY}")'),
    ("/reports/largest-transactions", DESKTOP, 'main th:text-is("Amount")'),
    ("/reports/money-flow", DESKTOP, "main canvas"),
    ("/reports/savings-rate", DESKTOP, 'main >> text="Month by Month"'),
    ("/reports/spending-by-category", DESKTOP, f'main td:text-is("{CATEGORY}")'),
    ("/reports/top-merchants", DESKTOP, "main >> text=/Nothing in this period|Payee/"),
    ("/reports/yoy", DESKTOP, "main .spa-chart canvas"),
    ("/reports/ytd-summary", DESKTOP, "main .spa-chart canvas"),
    ("/net-worth", DESKTOP, f'main >> text="{ACCOUNT}"'),
    ("/accounts", DESKTOP, f'main >> text="{ACCOUNT}"'),
    ("/categories", DESKTOP, f'main >> text="{CATEGORY}"'),
    ("/credit", DESKTOP, "main >> text=/No credit cards yet/"),
    ("/credit-calculator", DESKTOP, 'main td:text-is("1")'),
    ("/forecast", DESKTOP, "main [data-page-eyebrow]:not(:empty)"),
    ("/housekeeping", DESKTOP, f'main >> text="{PAYEE} 12"'),
    ("/institutions", DESKTOP, f'main >> text="{INSTITUTION}"'),
    ("/investments", DESKTOP, "main >> text=/No holdings yet|Purchases \\(/"),
    ("/payees", DESKTOP, f'main td:text-is("{PAYEE}")'),
    ("/planned", DESKTOP, f'main td:text-is("{PLAN}")'),
    ("/rules", DESKTOP, f'main td:text-is("{RULE}")'),
    ("/tags", DESKTOP, f'main >> text="{TAG}"'),
    ("/settings/general", DESKTOP, 'main >> text="Weekly grouping"'),
    ("/settings/data", DESKTOP, 'main >> text="Seed everything"'),
    ("/settings/data", PHONE, 'main >> text="Seed everything"'),
    ("/import", DESKTOP, '[data-step-panel="1"]'),
    ("/import", PHONE, '[data-step-panel="1"]'),
    ("/wizard", DESKTOP, '[data-section="setup"]'),
    ("/wizard/annual-review", DESKTOP, 'main >> text="3 · Commitments"'),
    ("/wizard/budget-builder", DESKTOP, f'main >> text="{PLAN}"'),
    ("/wizard/gifts", DESKTOP, 'main [data-testid="gift-grid-total"]'),
    ("/wizard/monthly-readiness", DESKTOP, 'main >> text="Close last month"'),
    ("/wizard/pay-yourself", DESKTOP, 'main >> text="Look-back window"'),
    ("/wizard/personal-loans", DESKTOP, "main .loans-screen .q-card"),
    ("/wizard/safety-funds", DESKTOP, "main .funds"),
    ("/wizard/scenarios", DESKTOP, "main >> text=/What changes|Insufficient transaction history/"),
    ("/wizard/subscriptions", DESKTOP, 'main >> text="All subscriptions"'),
    ("/wizard/unplanned-radar", DESKTOP, 'main >> text="Detected irregular costs"'),
    ("/", PHONE, '[data-band="latest"]'),
    ("/accounts", PHONE, f'main >> text="{ACCOUNT}"'),
    ("/budgets", PHONE, f'main >> text="{CATEGORY}"'),
    ("/transactions", PHONE, f'main >> text="{PURCHASE}"'),
    ("/categories", PHONE, f'main >> text="{CATEGORY}"'),
    ("/credit", PHONE, "main >> text=/No credit cards yet/"),
    ("/credit-calculator", PHONE, 'main td:text-is("1")'),
    ("/forecast", PHONE, "main [data-page-eyebrow]:not(:empty)"),
    ("/housekeeping", PHONE, f'main >> text="{PAYEE} 12"'),
    ("/institutions", PHONE, f'main >> text="{INSTITUTION}"'),
    ("/investments", PHONE, "main >> text=/No holdings yet|Purchases \\(/"),
    ("/net-worth", PHONE, f'main >> text="{ACCOUNT}"'),
    ("/payees", PHONE, f'main td:text-is("{PAYEE}")'),
    ("/payment-calendar", PHONE, f'main >> text="{PLAN}"'),
    ("/planned", PHONE, f'main td:text-is("{PLAN}")'),
    ("/reports", PHONE, 'main >> text="Open Builder"'),
    ("/reports/budget-variance", PHONE, f'main td:text-is("{CATEGORY}")'),
    ("/reports/builder", PHONE, "main >> text=/transactions? in the ledger/"),
    ("/reports/income-statement", PHONE, f'main td:text-is("{CATEGORY}")'),
    ("/reports/largest-transactions", PHONE, 'main th:text-is("Amount")'),
    ("/reports/money-flow", PHONE, "main canvas"),
    ("/reports/savings-rate", PHONE, 'main >> text="Month by Month"'),
    ("/reports/spending-by-category", PHONE, f'main td:text-is("{CATEGORY}")'),
    ("/reports/top-merchants", PHONE, "main >> text=/Nothing in this period|Payee/"),
    ("/reports/yoy", PHONE, "main .spa-chart canvas"),
    ("/reports/ytd-summary", PHONE, "main .spa-chart canvas"),
    ("/rules", PHONE, f'main td:text-is("{RULE}")'),
    ("/tags", PHONE, f'main >> text="{TAG}"'),
    ("/wizard", PHONE, '[data-section="setup"]'),
    ("/wizard/annual-review", PHONE, 'main >> text="3 · Commitments"'),
    ("/wizard/budget-builder", PHONE, f'main >> text="{PLAN}"'),
    ("/wizard/gifts", PHONE, 'main [data-testid="gift-grid-total"]'),
    ("/wizard/monthly-readiness", PHONE, 'main >> text="Close last month"'),
    ("/wizard/pay-yourself", PHONE, 'main >> text="Look-back window"'),
    ("/wizard/personal-loans", PHONE, "main .loans-screen .q-card"),
    ("/wizard/safety-funds", PHONE, "main .funds"),
    ("/wizard/scenarios", PHONE, "main >> text=/What changes|Insufficient transaction history/"),
    ("/wizard/subscriptions", PHONE, 'main >> text="All subscriptions"'),
    ("/wizard/unplanned-radar", PHONE, 'main >> text="Detected irregular costs"'),
]

RULE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]
FAILING_IMPACTS = {"serious", "critical"}

#: (path, width, axe rule id) -> the plan or chore that fixes it.
KNOWN: dict[tuple[str, int, str], str] = {}


@pytest.fixture(scope="module")
def small_ledger(e2e_server: str) -> Generator[None]:
    """One of each row, so the tables are checked with something in them."""
    today = datetime.date.today()
    account_id = seed_account(ACCOUNT)
    update_account(account_id, balance="1000.00")
    category_id = seed_category(CATEGORY)
    transaction_id = seed_transaction(account_id, category_id, 12.50, description=PURCHASE)
    seed_budget(category_id, 100.00, today.month, today.year)
    seed_rule(RULE, category_id)
    planned_id = seed_planned_transaction(PLAN, 20.00, account_id, category_id=category_id)
    tag_id = seed_tag(TAG, description="With a description")
    institution_id = seed_institution(
        INSTITUTION, website="https://example.com", description="With a description"
    )
    # Two that look alike, so that the merge suggestions are on the page too.
    payee_ids = [seed_payee(PAYEE, notes="With a note"), seed_payee(f"{PAYEE} 12")]
    yield
    delete_tag(tag_id)
    delete_institution(institution_id)
    for payee_id in payee_ids:
        delete_payee(payee_id)
    # The suite shares one ledger. The budget and the rule go with their category.
    delete_planned_transaction(planned_id)
    delete_transaction(transaction_id)
    delete_category(category_id)
    delete_account(account_id)


def _serious_violations(page: Page, within: str | None = None) -> dict[str, dict[str, Any]]:
    """What axe reports on the page as it stands, or inside one selector, by rule id."""
    results = Axe().run(
        page,
        context=within,
        options={
            "runOnly": {"type": "tag", "values": RULE_TAGS},
            "resultTypes": ["violations"],
            # axe would fetch the stylesheets again, which makes Quasar show its
            # loading bar in the middle of the run. No rule used here needs them.
            "preload": False,
        },
    )
    return {
        violation["id"]: violation
        for violation in results.response["violations"]
        if violation["impact"] in FAILING_IMPACTS
    }


def _wait_until_finished(page: Page, ready: Locator) -> None:
    # A NiceGUI page is alive after its handshake, a page of the SPA once it is drawn.
    page.wait_for_function(
        "() => window.did_handshake === true || document.querySelector('#app[data-spa]') !== null",
        timeout=20000,
    )
    expect(ready).to_be_visible(timeout=20000)
    # Quasar's loading bar is a progressbar only while something is loading.
    expect(page.locator(".q-loading-bar[role=progressbar]")).to_have_count(0, timeout=20000)


def _check(page: Page, path: str, width: int, within: str | None = None) -> None:
    found = _serious_violations(page, within)
    known = {rule for (p, w, rule) in KNOWN if (p, w) == (path, width)}

    new = [
        f"{rule}: {len(violation['nodes'])} element(s), first {violation['nodes'][0]['target']}"
        f" {violation['nodes'][0]['html'][:200]}"
        for rule, violation in found.items()
        if rule not in known
    ]
    assert not new, f"axe found new problems on {path} at {width}px:\n" + "\n".join(new)

    gone = sorted(known - found.keys())
    assert not gone, f"fixed on {path} at {width}px, so take it out of KNOWN: {gone}"


@pytest.mark.parametrize(("path", "width", "ready"), PAGES)
def test_main_page_has_no_new_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, path: str, width: int, ready: str
) -> None:
    """Covers: KAL-UIX-002"""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}{path}")
    _wait_until_finished(page, page.locator(ready))

    _check(page, path, width)


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_tag_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the form with an error in it, the icon list, the confirmation.

    Only the dialogs: the page behind them is dimmed, and nobody can reach it then.
    """
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/tags")
    _wait_until_finished(page, page.locator(f'main >> text="{TAG}"'))

    page.get_by_role("button", name="Add Tag").click()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Tag name is required.")).to_be_visible()
    _check(page, "/tags", width, within=".q-dialog")

    page.get_by_role("button", name="Pick icon").click()
    expect(page.get_by_role("button", name="flight", exact=True)).to_be_visible()
    _check(page, "/tags", width, within=".q-dialog")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)

    card = page.get_by_role("main").locator(".q-card").filter(has_text=TAG)
    card.get_by_role("button", name="Delete").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    _check(page, "/tags", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_calendar_quick_add_has_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the quick add with an error in it."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/payment-calendar")
    _wait_until_finished(page, page.locator(f'main >> text="{PLAN}"'))

    page.locator(".k-day-panel").get_by_role("button", name="Add for").click()
    page.get_by_role("dialog").get_by_role("button", name="Save").click()
    expect(page.get_by_text("Give the plan a name.")).to_be_visible()
    _check(page, "/payment-calendar", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_radar_and_review_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the radar's plan form with an error in it, the review's
    adjust form and its question before a drop."""
    account_id = seed_account(f"Radar A11y E2E {width}")
    category_id = seed_category(f"Radar A11y Car E2E {width}")
    seed_irregular_charges(
        account_id, category_id, f"Serwis A11y E2E {width}", [(730, 900.0), (365, 900.0)]
    )
    sub_id = seed_subscription(f"Prasa A11y E2E {width}", 9.00, cadence_days=30)
    try:
        page.set_viewport_size({"width": width, "height": 900})
        page.goto(f"{base_url}/wizard/unplanned-radar")
        row = page.get_by_role("listitem").filter(has_text=f"Serwis A11y E2E {width}")
        _wait_until_finished(page, row)
        row.get_by_role("button", name="Plan it").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Name").fill("")
        dialog.get_by_role("button", name="Plan it").click()
        expect(dialog.get_by_text("This must not be blank.")).to_be_visible()
        _check(page, "/wizard/unplanned-radar", width, within=".q-dialog")
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)

        page.goto(f"{base_url}/wizard/annual-review")
        line = page.locator('[data-testid^="anr-commitment-"]').filter(
            has_text=f"Prasa A11y E2E {width}"
        )
        _wait_until_finished(page, line)
        line.get_by_role("button", name="Adjust", exact=True).click()
        expect(dialog).to_be_visible()
        _check(page, "/wizard/annual-review", width, within=".q-dialog")
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        line.get_by_role("button", name="Drop", exact=True).click()
        expect(dialog).to_be_visible()
        _check(page, "/wizard/annual-review", width, within=".q-dialog")
    finally:
        delete_subscription(sub_id)


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_subscription_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the form with an error in it, and the cancel and delete questions."""
    sub_id = seed_subscription("Dostęp A11y E2E", 12.00, cadence_days=30)
    try:
        _subscription_dialogs(page, base_url, width)
    finally:
        delete_subscription(sub_id)


def _subscription_dialogs(page: Page, base_url: str, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/wizard/subscriptions")
    _wait_until_finished(page, page.locator('main >> text="Dostęp A11y E2E"'))

    page.get_by_role("button", name="Add subscription").click()
    page.get_by_role("dialog").get_by_role("button", name="Save").click()
    expect(page.get_by_text("A subscription needs a name.")).to_be_visible()
    _check(page, "/wizard/subscriptions", width, within=".q-dialog")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)

    row = (
        page.get_by_role("main")
        .locator("div")
        .filter(has=page.get_by_text("Dostęp A11y E2E", exact=True))
        .filter(has=page.get_by_role("button", name="Edit"))
        .last
    )
    row.get_by_role("button", name="Cancel", exact=True).click()
    expect(page.get_by_role("dialog")).to_be_visible()
    _check(page, "/wizard/subscriptions", width, within=".q-dialog")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    row.get_by_role("button", name="Delete").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    _check(page, "/wizard/subscriptions", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_account_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the form with errors in it, its hint, and the question."""
    page.set_viewport_size({"width": width, "height": 900})
    accounts = AccountsPage(page, base_url)
    accounts.open_edit(ACCOUNT)
    accounts.field("Name").fill("")
    accounts.save()
    expect(page.get_by_text("Name is required.")).to_be_visible()
    _check(page, "/accounts", width, within=".q-dialog")
    page.keyboard.press("Escape")
    expect(accounts.dialog).to_have_count(0)

    accounts.open_delete(ACCOUNT)
    _check(page, "/accounts", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_category_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the form with an error in it, the templates and their preview."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/categories")
    _wait_until_finished(page, page.locator(f'main >> text="{CATEGORY}"'))

    page.get_by_role("button", name="Add Category").click()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Name is required.")).to_be_visible()
    _check(page, "/categories", width, within=".q-dialog")
    page.get_by_role("button", name="Cancel").click()
    expect(page.get_by_role("dialog")).to_have_count(0)

    page.get_by_role("button", name="Load template").click()
    page.get_by_role("checkbox", name="Single", exact=True).click()
    _check(page, "/categories", width, within=".q-dialog")
    page.get_by_role("button", name="Preview").click()
    expect(page.get_by_role("dialog")).to_have_count(1)
    expect(page.get_by_text("Preview changes")).to_be_visible()
    _check(page, "/categories", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_payee_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — an open row, an identity's editor, the form and both questions."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/payees")
    _wait_until_finished(page, page.locator(f'main td:text-is("{PAYEE}")'))
    row = page.get_by_role("row").filter(has=page.get_by_role("cell", name=PAYEE, exact=True))

    row.get_by_role("button", name="Identities (1)").click()
    page.locator("[data-identity-pattern]").click()
    editor = page.locator(".q-popup-edit")
    expect(editor.get_by_role("textbox")).to_be_focused()
    _check(page, "/payees", width)
    page.keyboard.press("Escape")
    expect(editor).to_have_count(0)

    page.get_by_role("button", name="Add Payee").click()
    page.get_by_text("Contact details", exact=True).click()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Payee name is required.")).to_be_visible()
    _check(page, "/payees", width, within=".q-dialog")
    page.get_by_role("button", name="Cancel").click()
    expect(page.get_by_role("dialog")).to_have_count(0)

    row.get_by_role("button", name="Delete").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    _check(page, "/payees", width, within=".q-dialog")
    page.get_by_role("button", name="Cancel").click()
    expect(page.get_by_role("dialog")).to_have_count(0)

    suggestion = page.locator("[data-merge-suggestion]").filter(has_text=PAYEE)
    suggestion.get_by_role("button", name="Merge").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    _check(page, "/payees", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_planned_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the form with errors in it, and the question before a delete."""
    page.set_viewport_size({"width": width, "height": 900})
    planned = PlannedPage(page, base_url)
    planned.open_add()
    planned.save()
    expect(page.get_by_text("Give the plan a name.")).to_be_visible()
    _check(page, "/planned", width, within=".q-dialog")
    page.keyboard.press("Escape")
    expect(planned.dialog).to_have_count(0)

    planned.press(PLAN, "Delete")
    expect(planned.dialog).to_be_visible()
    _check(page, "/planned", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_ledger_and_its_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — a filter set, a row ticked, the form with a refusal and
    split lines, the edit form, the planned row's dialog and the delete question.
    """
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/transactions?search={PURCHASE}")
    _wait_until_finished(page, page.locator(f'main >> text="{PURCHASE}"'))
    row = page.locator("tbody tr.ledger-row").filter(has_text=PURCHASE)
    row.get_by_role("checkbox").click()
    expect(page.get_by_text("1 selected", exact=True)).to_be_visible()
    _check(page, "/transactions", width)

    page.get_by_role("button", name="Delete", exact=True).click()
    expect(page.get_by_role("dialog")).to_be_visible()
    _check(page, "/transactions", width, within=".q-dialog")
    page.get_by_role("button", name="Cancel").click()
    expect(page.get_by_role("dialog")).to_have_count(0)

    page.get_by_role("button", name="New transaction").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Save", exact=True).click()
    expect(dialog.get_by_role("alert").first).to_be_visible()
    dialog.get_by_role("switch", name="Split").click()
    expect(dialog.get_by_test_id("split-editor")).to_be_visible()
    _check(page, "/transactions", width, within=".q-dialog")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)

    row.get_by_role("button", name="Edit", exact=True).click()
    expect(dialog.get_by_role("heading", name="Edit Transaction")).to_be_visible()
    _check(page, "/transactions", width, within=".q-dialog")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)

    page.goto(f"{base_url}/transactions?search={PLAN}")
    planned = page.locator("tbody tr.ledger-row").filter(has_text=PLAN).first
    planned.get_by_role("button", name="Open the plan").click()
    expect(dialog.get_by_role("button", name="Record it")).to_be_visible()
    _check(page, "/transactions", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_rule_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the form with an error in it, the open picker, the question."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/rules")
    _wait_until_finished(page, page.locator(f'main td:text-is("{RULE}")'))

    page.get_by_role("button", name="Add Rule").click()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Pattern is required.")).to_be_visible()
    _check(page, "/rules", width, within=".q-dialog")

    page.get_by_role("combobox", name="Category").press_sequentially("axe")
    expect(page.get_by_role("option", name=CATEGORY)).to_be_visible()
    _check(page, "/rules", width, within=".q-menu")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Cancel").click()
    expect(page.get_by_role("dialog")).to_have_count(0)

    row = page.get_by_role("row").filter(has=page.get_by_role("cell", name=RULE, exact=True))
    row.get_by_role("button", name="Delete").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    _check(page, "/rules", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_institution_form_has_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — with a refused name and a refused logo in it."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/institutions")
    _wait_until_finished(page, page.locator(f'main >> text="{INSTITUTION}"'))
    page.get_by_role("button", name="Add Institution").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Save").click()
    expect(dialog.get_by_text("Name is required.")).to_be_visible()
    dialog.locator('input[type="file"]').set_input_files(
        {"name": "notes.txt", "mimeType": "text/plain", "buffer": b"notes"}
    )
    expect(dialog.locator(".spa-file").get_by_role("alert")).to_be_visible()
    _check(page, "/institutions", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_credit_forms_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the new card with a refused name, and the new loan."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/credit")
    _wait_until_finished(page, page.locator("main >> text=/No credit cards yet/"))
    page.get_by_role("button", name="New card").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Save").click()
    expect(dialog.get_by_text("Name is required.")).to_be_visible()
    _check(page, "/credit", width, within=".q-dialog")
    dialog.get_by_role("button", name="Cancel").click()
    expect(dialog).to_have_count(0)
    page.get_by_role("tab", name="Loans").click()
    page.get_by_role("button", name="New loan").click()
    expect(dialog.get_by_label("Principal", exact=True)).to_be_visible()
    _check(page, "/credit", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_asset_form_has_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the physical asset form with a refused name in it."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/net-worth")
    _wait_until_finished(page, page.locator(f'main >> text="{ACCOUNT}"'))
    page.get_by_role("button", name="Add asset").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Save").click()
    expect(dialog.get_by_text("This must not be blank.")).to_be_visible()
    _check(page, "/net-worth", width, within=".q-dialog")


def test_login_page_has_no_new_accessibility_problem(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-UIX-002"""
    page_no_auth.set_viewport_size({"width": DESKTOP, "height": 900})
    page_no_auth.goto(f"{base_url}/login")
    _wait_until_finished(page_no_auth, page_no_auth.get_by_role("button", name="Log in"))

    _check(page_no_auth, "/login", DESKTOP)


def _contrast_problems(page: Page, selector: str) -> list[str]:
    """axe's colour-contrast findings inside *selector*, as HTML snippets."""
    results = Axe().run(
        page,
        context=selector,
        options={
            "runOnly": {"type": "rule", "values": ["color-contrast"]},
            "resultTypes": ["violations"],
            "preload": False,
        },
    )
    violations = results.response["violations"]
    return [node["html"][:200] for violation in violations for node in violation["nodes"]]


def test_the_stale_account_badge_has_enough_contrast(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-002

    The "Needs attention" badge shows only for an account with no recent
    transactions, so the page check above saw it only when an earlier file
    had left one behind. This account has none, so the badge is always there.
    """
    account_id = seed_account("Konto Bez Ruchu Axe E2E")
    try:
        page.set_viewport_size({"width": DESKTOP, "height": 900})
        page.goto(f"{base_url}/import")
        _wait_until_finished(page, page.locator('[data-step-panel="1"]'))
        row = page.locator(".import-coverage__row").filter(
            has=page.get_by_text("Konto Bez Ruchu Axe E2E", exact=True)
        )
        expect(row.get_by_text("Needs attention", exact=True).first).to_be_visible(timeout=10000)
        assert _contrast_problems(page, ".q-badge") == []
    finally:
        delete_account(account_id)


def test_the_more_count_on_the_actions_banner_has_enough_contrast(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-UIX-002

    The desktop banner lists twelve actions and says "+N more" for the rest,
    so the count shows only when something has piled up. Thirteen overdue
    loans make it show.
    """
    overdue = datetime.date.today() - datetime.timedelta(days=1)
    loan_ids = [
        seed_personal_loan(f"Pozyczka Axe {n:02d} E2E", 100.0 + n, due_at=overdue)
        for n in range(13)
    ]
    try:
        page.set_viewport_size({"width": DESKTOP, "height": 900})
        page.goto(f"{base_url}/")
        more = page.locator(".wizard-actions-list").get_by_text("more", exact=False).last
        expect(more).to_be_visible(timeout=20000)
        assert _contrast_problems(page, ".wizard-actions-list") == []
    finally:
        for loan_id in loan_ids:
            delete_personal_loan(loan_id)


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_budget_builder_diff_has_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the diff before Apply. It writes nothing."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/wizard/budget-builder")
    _wait_until_finished(page, page.locator(f'main >> text="{PLAN}"'))

    section = page.locator(".q-card").filter(has=page.get_by_text("Variable expenses", exact=True))
    section.get_by_role("button", name="Add line").click()
    section.get_by_label("Yearly amount").last.fill("1234.56")
    page.get_by_role("button", name="Apply plan").click()
    expect(page.get_by_role("dialog")).to_contain_text("Review changes")
    _check(page, "/wizard/budget-builder", width, within=".q-dialog")


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_an_irregular_fund_and_its_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the fund's page, its item form with an error, the payment
    form and the question before an item goes."""
    account_id = seed_account("Axe fund account")
    fund_id = seed_reserve_fund(
        "Axe fund", 0.0, account_id, kind="irregular", emergency_multiplier=None
    )
    seed_irregular_item(fund_id, "Axe item", "1200.00", due_month=3)
    path = f"/wizard/safety-funds/{fund_id}"
    try:
        page.set_viewport_size({"width": width, "height": 900})
        page.goto(f"{base_url}{path}")
        _wait_until_finished(page, page.get_by_test_id("irregular-balance"))
        _check(page, "/wizard/safety-funds/{fund_id}", width)

        page.get_by_role("button", name="Add item").click()
        page.get_by_role("dialog").get_by_role("button", name="Save").click()
        expect(page.get_by_role("dialog").locator(".q-field--error").first).to_be_visible()
        _check(page, "/wizard/safety-funds/{fund_id}", width, within=".q-dialog")
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).to_have_count(0)

        page.get_by_role("button", name="Record a payment").click()
        expect(page.get_by_role("dialog")).to_be_visible()
        _check(page, "/wizard/safety-funds/{fund_id}", width, within=".q-dialog")
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).to_have_count(0)

        row = page.locator('[data-testid^="irregular-item-"]').filter(has_text="Axe item")
        row.get_by_role("button", name="Delete").click()
        expect(page.get_by_role("dialog")).to_be_visible()
        _check(page, "/wizard/safety-funds/{fund_id}", width, within=".q-dialog")
    finally:
        delete_reserve_fund(fund_id)
        delete_account(account_id)


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_gift_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the bought picker with an error in it, and the question."""
    clear_gifts()
    seed_gift("Axe Mama", "Axe birthday", 200)
    try:
        page.set_viewport_size({"width": width, "height": 900})
        page.goto(f"{base_url}/wizard/gifts")
        _wait_until_finished(page, page.locator('main >> text="Axe Mama"'))

        page.get_by_role("button", name="Options: Axe Mama, Axe birthday").click()
        page.locator(".q-menu").get_by_text("Mark as bought", exact=True).click()
        page.get_by_role("dialog").get_by_role("button", name="Link").click()
        expect(page.get_by_text("Pick the transaction that paid for the gift.")).to_be_visible()
        _check(page, "/wizard/gifts", width, within=".q-dialog")
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).to_have_count(0)

        cell = page.get_by_role("textbox", name="Axe Mama, Axe birthday", exact=True)
        cell.fill("")
        cell.press("Tab")
        expect(page.get_by_role("dialog")).to_be_visible()
        _check(page, "/wizard/gifts", width, within=".q-dialog")
    finally:
        clear_gifts()


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_investment_dialogs_have_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the new holding with an error in it, and the delete question."""
    clear_holdings()
    holding_id, _ = seed_holding("Axe holding", "AXE", "1", "10.00")
    try:
        page.set_viewport_size({"width": width, "height": 900})
        page.goto(f"{base_url}/investments")
        _wait_until_finished(page, page.locator('main >> text="Axe holding"'))

        page.get_by_role("button", name="Add holding").click()
        page.get_by_role("dialog").get_by_role("button", name="Save").click()
        expect(page.get_by_text("Give the holding a name.")).to_be_visible()
        _check(page, "/investments", width, within=".q-dialog")
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).to_have_count(0)

        card = page.get_by_test_id(f"holding-{holding_id}")
        card.get_by_role("button", name="Actions").click()
        page.locator(".q-menu").get_by_text("Delete holding", exact=True).click()
        expect(page.get_by_role("dialog")).to_be_visible()
        _check(page, "/investments", width, within=".q-dialog")
    finally:
        clear_holdings()


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
def test_the_dashboard_customize_dialog_has_no_accessibility_problem(
    page: Page, base_url: str, small_ledger: None, width: int
) -> None:
    """Covers: KAL-UIX-002 — the Customize dialog, and the grid in Edit layout."""
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{base_url}/")
    _wait_until_finished(page, page.get_by_role("button", name="Customize"))

    if width == DESKTOP:
        page.get_by_role("button", name="Edit layout").click()
        expect(page.get_by_role("button", name="Done")).to_be_visible()
        _check(page, "/ (Edit layout)", width, within="#dash-grid")
        page.get_by_role("button", name="Done").click()

    page.get_by_role("button", name="Customize").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    _check(page, "/ (Customize)", width, within=".q-dialog")
