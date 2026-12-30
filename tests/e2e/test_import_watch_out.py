# SPDX-License-Identifier: AGPL-3.0-or-later
"""Characterisation of the import page's "Watch out for" items.

``docs/architecture/screens/import.md`` lists behaviours of the NiceGUI page
that a port could change by accident. These tests pin what the page does
today, so wave A can move its rules into services without moving them, and
wave B can decide each one on purpose. A behaviour that is a bug says so in a
``# Today: … (chore)`` comment; it is pinned, not fixed.

Page URL: /import
"""

from __future__ import annotations

import uuid

from playwright.sync_api import Locator, Page, expect

from tests.e2e.import_wizard import (
    STEP_FORMAT,
    STEP_SETTINGS,
    STEP_UPLOAD,
    account_option,
    invented_account_number,
    mbank_statement,
    pick,
    queue_row,
    step,
    upload,
    wait_for_file,
)
from tests.e2e.seed_helpers import (
    seed_account,
    seed_account_with_external,
    seed_category,
    seed_income_category,
)

ROWS = [
    "2017-05-03;2017-05-03;Zakup;Sklep Charakteryzacja;;;-21.30",
    "2017-05-08;2017-05-08;Wpływ;Zwrot Charakteryzacja;;;40.00",
]


def _tag() -> str:
    return uuid.uuid4().hex[:8]


def _target_account(page: Page) -> Locator:
    return page.locator(".q-select").filter(has_text="Target account")


def test_ambiguous_statement_number_on_upload(page: Page, base_url: str) -> None:
    """An mBank number two own accounts end in: the upload handler stops half way.

    ``resolve_account`` raises ``ConflictError``; ``handle_upload`` does not
    catch it, and by then the file is already in the queue.
    """
    tag = _tag()
    number = invented_account_number()
    tail = number.replace(" ", "")[-10:]
    seed_account_with_external(f"AAA Ambiguous One {tag}", f"11109010140000{tail[:2]}{tail}")
    seed_account_with_external(f"AAA Ambiguous Two {tag}", f"22124010370000{tail[:2]}{tail}")
    filename = f"ambiguous-{tag}.csv"

    page.goto(f"{base_url}/import")
    step(page, STEP_UPLOAD)
    upload(page, mbank_statement(filename, number=number, rows=ROWS))

    # Today: the ConflictError escapes handle_upload after the file joined the
    # queue. Nothing tells the reader, the queue is not redrawn and the page
    # stays on "No file yet", as if the upload had not happened (chore).
    expect(page.locator(f'[data-step-panel="{STEP_UPLOAD}"]')).to_contain_text(
        filename, timeout=10000
    )
    # What follows asserts an absence; give the server's handler, which a
    # normal upload finishes well inside this, time to have run.
    page.wait_for_timeout(2000)
    expect(
        page.get_by_text("Drop one or more files above to build the import queue.")
    ).to_be_visible()
    expect(queue_row(page, filename)).to_have_count(0)
    expect(page.locator("[data-page-eyebrow]")).to_contain_text("No file yet", ignore_case=True)
    expect(page.get_by_text("More than one account matches that account number.")).to_have_count(0)

    # The file was queued all the same: the next upload's redraw shows it,
    # parsed and without an account.
    other = f"plain-{tag}.csv"
    upload(
        page,
        {
            "name": other,
            "mimeType": "text/csv",
            "buffer": b"date,amount,description\n2017-05-04,-3.50,Plain row\n",
        },
    )
    step(page, STEP_UPLOAD)
    expect(queue_row(page, other)).to_be_visible(timeout=10000)
    stuck = queue_row(page, filename)
    expect(stuck).to_be_visible()
    expect(stuck).to_contain_text("Loaded 2 rows")
    expect(stuck).not_to_contain_text("(PLN)")
    # The first upload's handler has long finished, and still said nothing.
    expect(page.get_by_text("More than one account matches that account number.")).to_have_count(0)


def test_settings_are_inherited_before_the_first_parse(page: Page, base_url: str) -> None:
    """A second statement of the same mBank account gets the categories, not the account.

    ``inherit_queue_settings`` runs on upload before the file is parsed, so
    the new file has no statement number yet and the "same mBank account"
    branch, which would copy the account, cannot fire. Only the "same
    profile" branch does, and it copies the categories alone.
    """
    tag = _tag()
    account = f"AAA Inherit {tag}"
    expense = f"AAA Inherit Expense {tag}"
    income = f"AAA Inherit Income {tag}"
    seed_account(account)
    seed_category(expense)
    seed_income_category(income)
    number = invented_account_number()
    first, second = f"inherit-a-{tag}.csv", f"inherit-b-{tag}.csv"

    page.goto(f"{base_url}/import")
    page.locator(f'[data-step-panel="{STEP_FORMAT}"] .k-format-chip').filter(
        has_text="mBank"
    ).click()
    step(page, STEP_UPLOAD)
    upload(page, mbank_statement(first, number=number, rows=ROWS))
    wait_for_file(page, first)
    step(page, STEP_SETTINGS)
    pick(page, "Target account", account_option(account))
    pick(page, "Default expense category", expense)
    pick(page, "Default income category", income)

    step(page, STEP_UPLOAD)
    upload(page, mbank_statement(second, number=number, rows=ROWS))
    wait_for_file(page, second)

    step(page, STEP_UPLOAD)
    expect(queue_row(page, first)).to_contain_text(account_option(account), timeout=5000)
    # Today: the second statement of the same account number gets no account,
    # because inheritance ran before its number was parsed (chore).
    expect(queue_row(page, second)).to_be_visible()
    expect(queue_row(page, second)).not_to_contain_text(account_option(account))
    step(page, STEP_SETTINGS)
    expect(_target_account(page)).not_to_contain_text(account)
    expect(page.locator(".q-select").filter(has_text="Default expense category")).to_contain_text(
        expense
    )
    expect(page.locator(".q-select").filter(has_text="Default income category")).to_contain_text(
        income
    )


def test_bulk_account_change_after_a_statement_number_match(page: Page, base_url: str) -> None:
    """The number replaces the batch account, but the file still counts as bulk-filled."""
    tag = _tag()
    cash, other = f"AAA Bulk Cash {tag}", f"AAA Bulk Other {tag}"
    matched = f"AAA Bulk Matched {tag}"
    seed_account(cash)
    seed_account(other)
    number = invented_account_number()
    seed_account_with_external(matched, number)
    filename = f"bulk-number-{tag}.csv"

    page.goto(f"{base_url}/import")
    step(page, STEP_UPLOAD)
    pick(page, "Default account for this batch", account_option(cash))
    upload(page, mbank_statement(filename, number=number, rows=ROWS))
    wait_for_file(page, filename)

    # The statement's own number wins over the batch default on upload...
    step(page, STEP_UPLOAD)
    row = queue_row(page, filename)
    expect(row).to_contain_text(account_option(matched), timeout=5000)

    # ...but from_bulk_default stays true. Today: a later batch choice moves
    # the file off the account its own number found (chore).
    pick(page, "Default account for this batch", account_option(other))
    expect(row).to_contain_text(account_option(other), timeout=5000)
    expect(row).not_to_contain_text(account_option(matched))


def test_format_changed_by_hand_to_mbank(page: Page, base_url: str) -> None:
    """A file switched to mBank after upload is re-parsed, but not matched by number."""
    tag = _tag()
    matched = f"AAA Switched {tag}"
    number = invented_account_number()
    seed_account_with_external(matched, number)
    filename = f"switched-{tag}.csv"

    page.goto(f"{base_url}/import")
    # Wise first: the mBank file is not a Wise file, so it is read as generic.
    page.locator(f'[data-step-panel="{STEP_FORMAT}"] .k-format-chip').filter(
        has_text="Wise"
    ).click()
    step(page, STEP_UPLOAD)
    upload(page, mbank_statement(filename, number=number, rows=ROWS))
    wait_for_file(page, filename)

    step(page, STEP_FORMAT)
    chip = page.locator(f'[data-step-panel="{STEP_FORMAT}"] .k-format-chip').filter(
        has_text="mBank"
    )
    chip.click()
    step(page, STEP_SETTINGS)
    # The re-parse read the statement: the file is mBank and ready for settings.
    expect(page.locator('[data-step-panel="4"]')).to_be_visible()

    # Today: the account-number match runs only on upload, so the account its
    # number names is not chosen, and Remember this mapping stays ticked
    # (chore).
    expect(_target_account(page)).not_to_contain_text(matched)
    expect(page.get_by_role("checkbox", name="Remember this mapping")).to_have_attribute(
        "aria-checked", "true"
    )
    step(page, STEP_UPLOAD)
    expect(queue_row(page, filename)).not_to_contain_text(account_option(matched))
