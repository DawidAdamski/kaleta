# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests of the transaction form (``TransactionForm.vue``), opened from the ledger.

Covers: KAL-SPL-001, KAL-SPL-002

What the form shows comes from the server: the remainder of the split lines,
the other side of a transfer between currencies, the refusals at their field.
Each test goes through the ledger, as a member does, and reads the saved rows
back over the API.
Page URL: /transactions
"""

from __future__ import annotations

import uuid

from playwright.sync_api import Page, expect

from tests.e2e.ledger import ledger_row, open_edit_form, open_new_form, search_ledger
from tests.e2e.seed_helpers import (
    count_transactions,
    get_transaction,
    list_transactions,
    seed_account,
    seed_category,
    seed_tag,
    seed_transaction,
)


def _tag() -> str:
    """A suffix unique to this attempt, so that a rerun seeds names of its own."""
    return uuid.uuid4().hex[:6]


def test_an_expense_split_waits_for_its_remainder(page: Page, base_url: str) -> None:
    """Covers: KAL-SPL-001, KAL-SPL-002

    The scenarios' expense of 214.50: lines of 180.00 and 20.00 leave 14.50,
    Save waits, and "Fill last" puts the 34.50 that balances them on the last line.
    """
    tag = _tag()
    account_name = f"PKO Split Form {tag}"
    account_id = seed_account(account_name)
    groceries = f"Groceries {tag}"
    alcohol = f"Alcohol {tag}"
    seed_category(groceries)
    seed_category(alcohol)

    form = open_new_form(page, base_url)
    form.choose("Account", account_name)
    form.fill_amount("214.50")
    form.description.fill(f"Lidl {tag}")
    form.split_switch.click()
    expect(form.split_lines).to_have_count(2, timeout=5000)
    form.fill_split_line(0, groceries, "180.00")
    form.fill_split_line(1, alcohol, "20.00")

    # KAL-SPL-002: the remainder is shown, and Save waits for the lines.
    expect(form.remainder).to_have_text("14.50 remaining", timeout=5000)
    expect(form.remainder).to_have_class("split-remaining spa-text-body")
    expect(form.save_button).to_be_disabled()

    form.dialog.get_by_role("button", name="Fill last").click()
    last = form.split_line(1).get_by_role("textbox", name="Amount")
    expect(last).to_have_value("34.50")
    expect(form.remainder).to_contain_text("Balanced", timeout=5000)
    form.save_and_close()

    search_ledger(page, f"Lidl {tag}")
    row = ledger_row(page, f"Lidl {tag}")
    expect(row.get_by_text("Split (2)", exact=True)).to_be_visible(timeout=10000)
    expect(row.get_by_text("-214.50", exact=True)).to_be_visible()
    (saved,) = list_transactions(account_id)
    assert saved["amount"] == "214.50"
    assert sorted(line["amount"] for line in saved["splits"]) == ["180.00", "34.50"]


def test_a_transfer_between_two_currencies(page: Page, base_url: str) -> None:
    """The rate typed gives what arrives, as the server rounds it, and both legs say so."""
    tag = _tag()
    source = f"PKO PLN Form {tag}"
    target = f"Revolut EUR Form {tag}"
    source_id = seed_account(source)
    target_id = seed_account(target, currency="EUR")

    form = open_new_form(page, base_url)
    form.choose("Type", "Transfer")
    form.choose("Account", source)
    form.choose("To Account", target)
    form.fill_amount("400.00")
    rate = form.dialog.get_by_role("textbox", name="1 PLN = ? EUR")
    arrives = form.dialog.get_by_role("textbox", name="Amount in EUR")
    rate.fill("0.2345")
    expect(arrives).to_have_value("93.80", timeout=5000)
    form.description.fill(f"Exchange {tag}")
    form.save_and_close()

    search_ledger(page, f"Exchange {tag}")
    expect(ledger_row(page, source).get_by_text("-400.00", exact=True)).to_be_visible(timeout=10000)
    expect(ledger_row(page, target).get_by_text("+93.80", exact=True)).to_be_visible()
    (outgoing,) = list_transactions(source_id)
    (incoming,) = list_transactions(target_id)
    assert (outgoing["type"], outgoing["amount"]) == ("transfer", "400.00")
    assert (incoming["type"], incoming["amount"]) == ("transfer", "93.80")


def test_an_edit_keeps_the_tags(page: Page, base_url: str) -> None:
    """A save that changes something else sends the tags back as they were."""
    tag = _tag()
    account_id = seed_account(f"PKO Tags Form {tag}")
    category_id = seed_category(f"Travel Form {tag}")
    hotel = seed_tag(f"Hotel{tag}")
    trip = seed_tag(f"Trip{tag}")
    tx_id = seed_transaction(
        account_id, category_id, 320.00, description=f"Booking {tag}", tag_ids=[hotel, trip]
    )

    page.goto(f"{base_url}/transactions")
    search_ledger(page, f"Booking {tag}")
    form = open_edit_form(page, f"Booking {tag}")
    form.description.fill(f"Booking {tag} Krakow")
    form.save_and_close()

    row = ledger_row(page, f"Booking {tag} Krakow")
    expect(row.get_by_text(f"Hotel{tag}", exact=True)).to_be_visible(timeout=10000)
    expect(row.get_by_text(f"Trip{tag}", exact=True)).to_be_visible()
    assert sorted(one["id"] for one in get_transaction(tx_id)["tags"]) == sorted([hotel, trip])


def test_a_refusal_stands_at_its_field(page: Page, base_url: str) -> None:
    """A transfer to the account it leaves is refused at "To Account", and nothing is saved."""
    tag = _tag()
    account_name = f"PKO Same Form {tag}"
    account_id = seed_account(account_name)

    form = open_new_form(page, base_url)
    form.choose("Type", "Transfer")
    form.choose("Account", account_name)
    form.choose("To Account", account_name)
    form.fill_amount("50.00")
    form.save_button.click()

    to_account = form.dialog.get_by_role("combobox", name="To Account", exact=True)
    expect(to_account).to_have_attribute("aria-invalid", "true", timeout=10000)
    expect(form.shown("To Account")).to_contain_text(
        "A transfer moves money between two different accounts."
    )
    expect(form.dialog).to_be_visible()
    assert count_transactions(account_id) == 0
