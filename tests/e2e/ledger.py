# SPDX-License-Identifier: AGPL-3.0-or-later
"""Helpers for driving the transactions ledger (the SPA screen, artboard 2a) from e2e tests.

Each filter is a chip whose control opens in a menu over the table, so a test
that types into one opens it first and closes it before touching the rows.
The transaction form is one dialog for add and edit; ``TransactionForm`` holds
its selectors.
"""

from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect


def filter_chip(page: Page, field: str) -> Locator:
    """The chip of one filter, named by its words: "Account", or "Account: PKO" when set."""
    return page.get_by_role("button", name=re.compile(rf"^{re.escape(field)}(:|$)"))


def open_filter(page: Page, field: str) -> Locator:
    """Open a filter's menu from its chip and return the menu."""
    chip = filter_chip(page, field)
    expect(chip).to_be_visible(timeout=15000)
    chip.click()
    menu = page.locator(".q-menu").last
    expect(menu).to_be_visible(timeout=5000)
    return menu


def close_menus(page: Page) -> None:
    """Escape out of every open menu, so that the rows under them can be touched."""
    for _ in range(3):
        if page.locator(".q-menu").count() == 0:
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(50)
    expect(page.locator(".q-menu")).to_have_count(0, timeout=10000)


def search_ledger(page: Page, text: str) -> None:
    """Filter the ledger by description through the search chip.

    Returns once the chip shows the search: the ledger has then asked for the
    rows it filters, and a test's next ``expect`` waits for them.
    """
    menu = open_filter(page, "Search description")
    search = menu.get_by_role("textbox", name="Search description")
    search.fill(text)
    close_menus(page)
    expect(filter_chip(page, "Search description")).to_have_accessible_name(
        re.compile(re.escape(f"Search: {text.strip()}")), timeout=10000
    )


def labelled_select(scope: Locator, label: str) -> Locator:
    """The select in *scope* whose floating label is exactly *label*.

    A substring filter on the whole field also matches a neighbour whose label,
    value or hint holds the word: "Account" is in "To Account", and "Type" is
    in the payee field's "Type a new name" hint.
    """
    field_label = scope.page.locator(".q-field__label").get_by_text(label, exact=True)
    return scope.locator(".q-select").filter(has=field_label)


def _scroll_menu(menu: Locator, *, to_top: bool = False) -> bool:
    """Scroll a Quasar menu's list down one step, or back to its top.

    Returns whether the list moved, so a caller can tell the bottom apart from
    a long list.
    """
    return bool(
        menu.evaluate(
            """(el, toTop) => {
              const scroller =
                el.querySelector('.q-virtual-scroll__content')?.parentElement
                || el.querySelector('.scroll')
                || el;
              const before = scroller.scrollTop;
              scroller.scrollTop = toTop ? 0 : scroller.scrollTop + 220;
              return scroller.scrollTop !== before;
            }""",
            to_top,
        )
    )


def pick_open_menu_option(page: Page, option: str) -> None:
    """Pick an option from the open Quasar menu, scrolling virtual lists if needed.

    A select the suite has filled with dozens of rows renders only the slice
    in view, so an option that exists is not necessarily in the DOM yet.
    """
    menu = page.locator(".q-menu").last
    expect(menu).to_be_visible(timeout=3000)
    target = menu.get_by_text(option, exact=True)
    # A select with a value opens its menu scrolled to that value, so an option
    # sorted above it is out of reach of the downward scan below. Start at the top.
    _scroll_menu(menu, to_top=True)
    # Until the list stops moving, not a fixed number of steps: after the
    # whole suite has run, a select can hold hundreds of accounts. A cap still
    # bounds a list that keeps growing under the scan.
    stalled = 0
    for _ in range(1000):
        if target.count() > 0:
            # Dispatch rather than click: an option can be rendered in the
            # virtual list's off-screen buffer, and the scroll-into-view an
            # actionability click does makes the list re-render and detach
            # it — every retry again, until the click times out.
            target.first.dispatch_event("click")
            return
        # One more look after the last step: the virtual list renders the
        # slice it scrolled to a moment later. A list that did not move is the
        # bottom only if it stays still for about two seconds: under a loaded
        # e2e run Quasar can take that long to draw the next slice, and three
        # quick looks gave up on options that were there (two flaky failures).
        stalled = 0 if _scroll_menu(menu) else stalled + 1
        if stalled > 8:
            break
        page.wait_for_timeout(40 if stalled == 0 else 250)
    raise AssertionError(f"Select option not found after scrolling: {option!r}")


def filter_ledger_by_account(page: Page, account_name: str) -> None:
    """Narrow the ledger to one account through the accounts chip."""
    menu = open_filter(page, "Account")
    menu.get_by_role("combobox", name="Account").click()
    # Typed, as a member with many accounts would: the list keeps only what matches.
    # The keyboard, not the field: its own option list is now the last menu.
    page.keyboard.type(account_name)
    pick_open_menu_option(page, account_name)
    close_menus(page)
    expect(filter_chip(page, "Account")).to_have_accessible_name(
        re.compile(re.escape(account_name)), timeout=10000
    )


def ledger_rows(page: Page) -> Locator:
    """The rows of the ledger, recorded and planned; not the bands between them."""
    return page.locator("tbody tr.ledger-row")


def ledger_row(page: Page, text: str) -> Locator:
    """The ledger row that holds *text*."""
    return ledger_rows(page).filter(has_text=text)


def open_new_form(page: Page, base_url: str) -> TransactionForm:
    """Open the add form from ``?new=1``, the address the shell's Alt+N goes to."""
    page.goto(f"{base_url}/transactions?new=1")
    form = TransactionForm(page)
    expect(form.dialog).to_be_visible(timeout=15000)
    return form


def open_edit_form(page: Page, text: str) -> TransactionForm:
    """Open the form of the row that holds *text* through its Edit button."""
    ledger_row(page, text).get_by_role("button", name="Edit", exact=True).click()
    form = TransactionForm(page)
    expect(form.dialog.get_by_role("heading", name="Edit Transaction")).to_be_visible(timeout=10000)
    return form


class TransactionForm:
    """The add and edit form of the ledger (``TransactionForm.vue``)."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.dialog = page.get_by_role("dialog")

    @property
    def amount(self) -> Locator:
        # In split mode each line has an "Amount" too; the total comes first.
        return self.dialog.get_by_role("textbox", name="Amount", exact=True).first

    @property
    def description(self) -> Locator:
        return self.dialog.get_by_role("textbox", name="Description (optional)")

    @property
    def notes(self) -> Locator:
        return self.dialog.get_by_role("textbox", name="Notes (optional)")

    @property
    def payee(self) -> Locator:
        return self.dialog.get_by_role("combobox", name="Payee (optional)")

    @property
    def category(self) -> Locator:
        return self.dialog.get_by_role("combobox", name="Category", exact=True)

    @property
    def account(self) -> Locator:
        return self.dialog.get_by_role("combobox", name="Account", exact=True)

    @property
    def date(self) -> Locator:
        return self.dialog.get_by_role("textbox", name="Date", exact=True)

    @property
    def split_switch(self) -> Locator:
        return self.dialog.get_by_role("switch", name="Split")

    @property
    def split_lines(self) -> Locator:
        return self.dialog.locator("[data-testid=split-editor] .split-line")

    @property
    def remainder(self) -> Locator:
        """What the split lines leave of the total ("14.50 remaining"), or "Balanced"."""
        return self.dialog.get_by_test_id("split-balance")

    @property
    def save_button(self) -> Locator:
        return self.dialog.get_by_role("button", name="Save", exact=True)

    def shown(self, field: str) -> Locator:
        """The whole field of the select labelled *field*: its text is the choice it shows.

        A select draws its choice beside its combobox, not in it.
        """
        combobox = self.page.get_by_role("combobox", name=field, exact=True)
        return self.dialog.locator("label.q-field").filter(has=combobox)

    def choose(self, field: str, option: str) -> None:
        """Pick *option* in the select labelled *field* ("Type", "Account", "To Account").

        By typing its name, as a member can on any Quasar select: the select's own
        keyboard search moves to the option and scrolls the list there. Scrolling
        the account list by hand, after the suite has filled it, sometimes never
        drew the option under a loaded ``-n 4`` run (as in the categories test).
        """
        self.dialog.get_by_role("combobox", name=field, exact=True).click()
        expect(self.page.get_by_role("option").first).to_be_visible(timeout=5000)
        self.page.keyboard.type(option)
        wanted = self.page.get_by_role("option", name=option, exact=True)
        try:
            expect(wanted.first).to_have_class(
                re.compile(r"q-manual-focusable--focused"), timeout=3000
            )
            self.page.keyboard.press("Enter")
        except AssertionError:
            # Quasar's search forgets what was typed after a pause between two keys,
            # which a loaded run can make; the list is then scrolled to the option.
            pick_open_menu_option(self.page, option)
        expect(self.page.locator(".q-menu")).to_have_count(0, timeout=5000)

    def pick_category(self, name: str, field: Locator | None = None) -> None:
        """Type into a category picker and take the option named *name*."""
        picker = field if field is not None else self.category
        picker.click()
        picker.fill(name)
        menu = self.page.locator(".q-menu").last
        menu.get_by_role("option", name=name, exact=True).click()
        expect(picker).to_have_value(name, timeout=5000)

    def fill_amount(self, value: str, field: Locator | None = None) -> None:
        target = field if field is not None else self.amount
        target.click(click_count=3)
        target.fill(value)

    def split_line(self, index: int) -> Locator:
        return self.split_lines.nth(index)

    def fill_split_line(self, index: int, category: str, amount: str | None = None) -> None:
        line = self.split_line(index)
        self.pick_category(category, line.get_by_role("combobox", name="Category"))
        if amount is not None:
            self.fill_amount(amount, line.get_by_role("textbox", name="Amount"))

    def save(self) -> None:
        """Save once the form allows it (it waits while split lines do not add up)."""
        expect(self.save_button).to_be_enabled(timeout=10000)
        self.save_button.click()

    def save_and_close(self) -> None:
        self.save()
        expect(self.dialog).to_have_count(0, timeout=10000)
