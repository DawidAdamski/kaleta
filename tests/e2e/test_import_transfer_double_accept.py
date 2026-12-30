# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: a double click on "Accept" of a suggested transfer pair links it once.

Covers: KAL-TRF-004

The second click lands while the first is still on its way to the server.
Without the page's one-at-a-time guard both clicks reach the service: today
the second link then succeeds too and the success toast counts "2"; a refused
one would show a negative toast. Either fails this test.
Page URL: /import (Confirm step)
"""

from __future__ import annotations

import datetime
import re
import uuid

from playwright.sync_api import Page, expect

from tests.e2e.import_wizard import (
    STEP_CONFIRM,
    STEP_PREVIEW,
    STEP_SETTINGS,
    STEP_UPLOAD,
    account_option,
    invented_account_number,
    mbank_statement,
    pick,
    step,
    upload,
    wait_for_file,
)
from tests.e2e.seed_helpers import (
    get_transaction,
    list_transactions,
    seed_account,
    seed_category,
    seed_income_category,
    seed_transaction,
)


def test_double_click_on_accept_links_the_pair_once(page: Page, base_url: str) -> None:
    """Covers: KAL-TRF-004"""
    tag = uuid.uuid4().hex[:8]
    source, target = f"AAA TRF004 mBank {tag}", f"AAA TRF004 PKO {tag}"
    expense, income = f"AAA TRF004 Expense {tag}", f"AAA TRF004 Income {tag}"
    source_id = seed_account(source)
    target_id = seed_account(target)
    seed_category(expense)
    income_id = seed_income_category(income)
    # The other leg is already on the PKO account, a day after the file's row.
    incoming = seed_transaction(
        target_id,
        income_id,
        731.17,
        tx_type="income",
        date=datetime.date(2017, 5, 12),
        description=f"Z mBanku {tag}",
    )
    filename = f"trf004-{tag}.csv"

    page.goto(f"{base_url}/import")
    step(page, STEP_UPLOAD)
    upload(
        page,
        mbank_statement(
            filename,
            number=invented_account_number(),
            rows=[f"2017-05-11;2017-05-11;Przelew wychodzący;Oszczędności {tag};;;-731.17"],
        ),
    )
    wait_for_file(page, filename)
    step(page, STEP_SETTINGS)
    pick(page, "Target account", account_option(source))
    pick(page, "Default expense category", expense)
    pick(page, "Default income category", income)
    step(page, STEP_PREVIEW)
    page.locator("[data-import-run]").click()

    confirm = page.locator(f'[data-step-panel="{STEP_CONFIRM}"]')
    expect(confirm).to_contain_text(re.compile(r"\b1 imported"), timeout=10000)
    pair = confirm.locator("[data-transfer-pair]").filter(has_text=f"{source} → {target}")
    expect(pair).to_have_count(1, timeout=10000)

    pair.locator("[data-transfer-accept]").dblclick()

    expect(page.get_by_text("Linked as one transfer.")).to_be_visible(timeout=10000)
    expect(pair).to_have_count(0, timeout=10000)
    # The second click's handler returns at once; give a refused one, which
    # would toast after the first is done, time to show before saying none did.
    page.wait_for_timeout(1500)
    expect(page.locator(".q-notification.bg-negative")).to_have_count(0)
    # Quasar folds a repeated toast into one with a counter badge: a second
    # successful link would show "Linked as one transfer." with a "2".
    linked = page.locator(".q-notification").filter(has_text="Linked as one transfer.")
    expect(linked).to_have_count(1)
    expect(linked.locator(".q-notification__badge")).to_have_count(0)

    [outgoing] = list_transactions(source_id)
    linked_in = get_transaction(incoming)
    assert (outgoing["type"], outgoing["linked_transaction_id"]) == ("transfer", incoming)
    assert (linked_in["type"], linked_in["linked_transaction_id"]) == ("transfer", outgoing["id"])
    assert len(list_transactions(target_id)) == 1
