# SPDX-License-Identifier: AGPL-3.0-or-later
"""Helpers for driving the transactions ledger from e2e tests.

The filters became chips (artboard 2a): each control now lives in a menu that
opens from its chip and overlays the table, so a test that wants to type into
one has to open it first and close it before touching the rows underneath.
"""

from __future__ import annotations

from playwright.sync_api import Locator, Page, expect


def search_ledger(page: Page, text: str) -> None:
    """Filter the ledger by description through the search chip."""
    chip = page.locator(".k-chip-search")
    expect(chip).to_be_visible(timeout=10000)
    chip.click()
    # Exact: each chip's clear icon is labelled "Clear <field>", which a
    # substring match would also pick up.
    search = page.get_by_label("Search description", exact=True)
    expect(search).to_be_visible(timeout=5000)
    search.click(click_count=3)
    search.fill(text)
    page.keyboard.press("Escape")
    # The chip's menu overlays the table it filtered. A test that clicks a row
    # straight after typing can land on the menu instead and wait out the
    # actionability timeout, so the rows are not touchable until it is gone.
    expect(page.locator(".q-menu")).to_have_count(0, timeout=10000)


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
        # slice it scrolled to a moment later.
        stalled = 0 if _scroll_menu(menu) else stalled + 1
        if stalled > 2:
            break
        page.wait_for_timeout(40)
    raise AssertionError(f"Select option not found after scrolling: {option!r}")


def filter_ledger_by_account(page: Page, account_name: str) -> None:
    """Narrow the ledger to one account through the accounts chip."""
    chip = page.locator(".k-chip-accounts")
    expect(chip).to_be_visible(timeout=10000)
    chip.click()
    page.locator(".q-menu").last.locator(".q-select").click()
    pick_open_menu_option(page, account_name)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
