# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: the import page is readable in dark mode, and again in light.

Covers: KAL-CSV-012

"Readable" is measured, not eyeballed: the WCAG contrast ratio of each text
against the colour actually behind it (its own translucent tint laid over
whatever is beneath), at least 4.5:1, the AA level for body text.

A browser of its own: the theme is kept per browser session, so toggling it
in the shared login would leak into the tests that run after this one.
Page URL: /import (Upload step for the mBank banner, Preview step for the chips)
"""

from __future__ import annotations

import uuid

from playwright.sync_api import Browser, Locator, Page, expect

from tests.e2e.conftest import login
from tests.e2e.import_wizard import (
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
from tests.e2e.seed_helpers import seed_account, seed_category, seed_income_category

#: WCAG 2 AA for normal-size text.
AA_BODY_TEXT = 4.5

#: The contrast of an element's text against what is painted behind it. Each
#: ancestor's background is laid over the one beneath it, from the first
#: opaque one (or white) up to the element, as the browser composites them.
_CONTRAST_JS = """
(el) => {
  const parse = (c) => {
    const m = c.match(/rgba?\\(([^)]+)\\)/);
    const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number);
    return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1];
  };
  const layers = [];
  for (let node = el; node; node = node.parentElement) {
    const bg = parse(getComputedStyle(node).backgroundColor);
    if (bg[3] > 0) layers.push(bg);
    if (bg[3] >= 1) break;
  }
  let base = [255, 255, 255];
  for (const [r, g, b, a] of layers.reverse()) {
    base = [r * a + base[0] * (1 - a), g * a + base[1] * (1 - a), b * a + base[2] * (1 - a)];
  }
  const fg = parse(getComputedStyle(el).color);
  const ink = [0, 1, 2].map((i) => fg[i] * fg[3] + base[i] * (1 - fg[3]));
  const lum = (c) => {
    const s = c.map((v) => {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * s[0] + 0.7152 * s[1] + 0.0722 * s[2];
  };
  const [hi, lo] = [lum(ink), lum(base)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
"""


def _contrast(locator: Locator) -> float:
    return float(locator.evaluate(_CONTRAST_JS))


def _assert_readable(page: Page, mode: str) -> None:
    """The mBank banner on Upload and the three chips on Preview."""
    step(page, STEP_UPLOAD)
    banner = page.locator(".k-info-banner").filter(has_text="Testowy Klient E2E")
    expect(banner).to_be_visible(timeout=5000)
    # Every label and value of the banner's grid: client, account, period...
    cells = banner.locator(".nicegui-grid > *")
    expect(cells).to_have_count(12)
    for index in range(cells.count()):
        cell = cells.nth(index)
        ratio = _contrast(cell)
        assert ratio >= AA_BODY_TEXT, f"{mode}: banner {cell.inner_text()!r} contrast {ratio:.2f}"

    step(page, STEP_PREVIEW)
    for kind in ("expense", "income", "transfer"):
        chip = page.locator(f".k-stat-chip--{kind}")
        expect(chip).to_be_visible(timeout=5000)
        ratio = _contrast(chip)
        assert ratio >= AA_BODY_TEXT, f"{mode}: {kind} chip contrast {ratio:.2f}"


def test_import_page_is_readable_in_dark_and_light_mode(browser: Browser, base_url: str) -> None:
    """Covers: KAL-CSV-012"""
    tag = uuid.uuid4().hex[:8]
    account = f"AAA Dark {tag}"
    expense, income = f"AAA Dark Expense {tag}", f"AAA Dark Income {tag}"
    seed_account(account)
    seed_category(expense)
    seed_income_category(income)
    filename = f"dark-{tag}.csv"

    context = browser.new_context()
    page = context.new_page()
    try:
        login(page, base_url)
        page.goto(f"{base_url}/import")
        toggle = page.get_by_role("button", name="Toggle dark mode")
        toggle.click()
        expect(page.locator("body.body--dark")).to_have_count(1, timeout=10000)

        step(page, STEP_UPLOAD)
        upload(
            page,
            mbank_statement(
                filename,
                number=invented_account_number(),
                rows=[
                    "2017-05-03;2017-05-03;Zakup;Sklep Ciemny;;;-21.30",
                    "2017-05-08;2017-05-08;Wpływ;Zwrot Ciemny;;;40.00",
                ],
            ),
        )
        wait_for_file(page, filename)
        step(page, STEP_SETTINGS)
        pick(page, "Target account", account_option(account))
        pick(page, "Default expense category", expense)
        pick(page, "Default income category", income)

        _assert_readable(page, "dark")

        toggle.click()
        expect(page.locator("body.body--dark")).to_have_count(0, timeout=10000)
        _assert_readable(page, "light")
    finally:
        context.close()
