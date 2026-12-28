# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E for Feature: Planned and Recurring Transactions — payee and target on edit.

Covers: KAL-PLN-029, KAL-PLN-030

The edit dialog had no payee field, and the update ignored a payee and a
target account. Now the dialog shows both, and saving an edit sends what the
plan already has, so a transfer keeps its second account.
"""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.planned_page import PlannedPage
from tests.e2e.seed_helpers import get_or_seed_payee, seed_account, seed_planned_transaction


def test_edit_sets_a_plans_payee(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-029"""
    acc_id = seed_account("PKO Czynsz Konto")
    get_or_seed_payee("Spółdzielnia Pod Lipami")
    seed_planned_transaction(name="Czynsz Payee Edit", amount=640, account_id=acc_id)

    planned = PlannedPage(page, base_url)
    dialog = planned.open_edit("Czynsz Payee Edit")
    planned.choose("Payee (optional)", "Spółdzielnia Pod Lipami")
    planned.save()
    expect(page.get_by_text("Planned transaction updated")).to_be_visible(timeout=5000)
    expect(dialog).to_be_hidden(timeout=5000)

    dialog = PlannedPage(page, base_url).open_edit("Czynsz Payee Edit")
    # The payee field takes typed input, so its value sits in the input box.
    payee_input = dialog.get_by_role("combobox", name="Payee (optional)")
    expect(payee_input).to_have_value("Spółdzielnia Pod Lipami")


def test_editing_a_transfer_keeps_its_target_account(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-030"""
    main_id = seed_account("PKO Planned Source")
    savings_id = seed_account("Konto Oszczędnościowe Cel")
    seed_planned_transaction(
        name="Przelew Cel Edit",
        amount=300,
        account_id=main_id,
        tx_type="transfer",
        target_account_id=savings_id,
    )

    planned = PlannedPage(page, base_url)
    dialog = planned.open_edit("Przelew Cel Edit")
    expect(planned.select("To Account")).to_contain_text("Konto Oszczędnościowe Cel")
    amount_field = dialog.get_by_label("Amount")
    amount_field.click(click_count=3)
    amount_field.fill("350")
    planned.save()
    expect(page.get_by_text("Planned transaction updated")).to_be_visible(timeout=5000)

    planned = PlannedPage(page, base_url)
    planned.open_edit("Przelew Cel Edit")
    expect(planned.select("To Account")).to_contain_text("Konto Oszczędnościowe Cel")
