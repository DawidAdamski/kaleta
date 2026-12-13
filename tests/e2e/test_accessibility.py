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

from tests.e2e.seed_helpers import (
    delete_account,
    delete_category,
    delete_planned_transaction,
    delete_transaction,
    seed_account,
    seed_budget,
    seed_category,
    seed_planned_transaction,
    seed_transaction,
    update_account,
)

DESKTOP = 1360
PHONE = 390

ACCOUNT = "Axe account"
CATEGORY = "Axe category"
PURCHASE = "Axe purchase"
PLAN = "Axe plan"

#: (path, viewport width, an element that only the finished page has). Without
#: the last one the check would pass on a page that is still empty.
PAGES: list[tuple[str, int, str]] = [
    # The widgets arrive one by one; this is the last of the default set.
    ("/", DESKTOP, '#dash-grid [data-widget-id="net_worth_trend"] canvas'),
    ("/transactions", DESKTOP, f'main >> text="{PURCHASE}"'),
    ("/budgets", DESKTOP, f'main >> text="{CATEGORY}"'),
    ("/payment-calendar", DESKTOP, f'main >> text="{PLAN}"'),
    ("/reports", DESKTOP, 'main >> text="Open Builder"'),
    ("/net-worth", DESKTOP, f'main >> text="{ACCOUNT}"'),
    ("/accounts", DESKTOP, f'main >> text="{ACCOUNT}"'),
    ("/categories", DESKTOP, f'main >> text="{CATEGORY}"'),
    ("/settings", DESKTOP, "main .q-tab-panel"),
    ("/import", DESKTOP, '[data-step-panel="1"]'),
    ("/wizard", DESKTOP, '[data-section="setup"]'),
    ("/", PHONE, '[data-band="latest"]'),
    ("/transactions", PHONE, f'main >> text="{PURCHASE}"'),
]

RULE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]
FAILING_IMPACTS = {"serious", "critical"}

_PAGE_SHELL = "docs/plans/page-shell-semantics.md"
_ICON_BUTTONS = "docs/plans/icon-button-names.md"
_CHORE_TABS = "docs/plans/chores.md: inactive tabs are too pale"
_CHORE_ACCENT = "docs/plans/chores.md: accent text on the page ground"
_CHORE_SPLIT = "docs/plans/chores.md: split bar segments have a label and no role"
_CHORE_CHECKBOX = "docs/plans/chores.md: row checkbox has no name"

#: (path, width, axe rule id) -> the plan or chore that fixes it.
KNOWN: dict[tuple[str, int, str], str] = {
    ("/login", DESKTOP, "html-has-lang"): _PAGE_SHELL,
    **{(path, width, "html-has-lang"): _PAGE_SHELL for path, width, _ready in PAGES},
    **{(path, width, "button-name"): _ICON_BUTTONS for path, width, _ready in PAGES},
    ("/budgets", DESKTOP, "color-contrast"): _CHORE_TABS,
    ("/categories", DESKTOP, "color-contrast"): _CHORE_ACCENT,
    ("/reports", DESKTOP, "color-contrast"): _CHORE_ACCENT,
    ("/", PHONE, "aria-prohibited-attr"): _CHORE_SPLIT,
    ("/net-worth", DESKTOP, "aria-prohibited-attr"): _CHORE_SPLIT,
    ("/transactions", DESKTOP, "aria-toggle-field-name"): _CHORE_CHECKBOX,
    ("/transactions", PHONE, "aria-toggle-field-name"): _CHORE_CHECKBOX,
}


@pytest.fixture(scope="module")
def small_ledger(e2e_server: str) -> Generator[None]:
    """One of each row, so the tables are checked with something in them."""
    today = datetime.date.today()
    account_id = seed_account(ACCOUNT)
    update_account(account_id, balance="1000.00")
    category_id = seed_category(CATEGORY)
    transaction_id = seed_transaction(account_id, category_id, 12.50, description=PURCHASE)
    seed_budget(category_id, 100.00, today.month, today.year)
    planned_id = seed_planned_transaction(PLAN, 20.00, account_id, category_id=category_id)
    yield
    # The suite shares one ledger. The budget goes with its category.
    delete_planned_transaction(planned_id)
    delete_transaction(transaction_id)
    delete_category(category_id)
    delete_account(account_id)


def _serious_violations(page: Page) -> dict[str, dict[str, Any]]:
    """What axe reports on the page as it stands, by rule id."""
    results = Axe().run(
        page,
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
    page.wait_for_function("() => window.did_handshake === true", timeout=20000)
    expect(ready).to_be_visible(timeout=20000)
    # Quasar's loading bar is a progressbar only while something is loading.
    expect(page.locator(".q-loading-bar[role=progressbar]")).to_have_count(0, timeout=20000)


def _check(page: Page, path: str, width: int) -> None:
    found = _serious_violations(page)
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


def test_login_page_has_no_new_accessibility_problem(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-UIX-002"""
    page_no_auth.set_viewport_size({"width": DESKTOP, "height": 900})
    page_no_auth.goto(f"{base_url}/login")
    _wait_until_finished(page_no_auth, page_no_auth.get_by_role("button", name="Log in"))

    _check(page_no_auth, "/login", DESKTOP)
