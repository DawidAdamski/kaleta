# SPDX-License-Identifier: AGPL-3.0-or-later
"""Walking the import wizard, and the hand-made statements its tests upload.

The statements are invented: an mBank CSV export's shape (header block, then
``;``-separated rows) with made-up client, numbers and rows. A number is drawn
per call, so a rerun on the shared e2e database never meets an account an
earlier attempt numbered.
"""

from __future__ import annotations

import re
import uuid

from playwright.sync_api import FilePayload, Locator, Page, expect

from tests.e2e.ledger import pick_open_menu_option

STEP_FORMAT = 1
STEP_UPLOAD = 2
STEP_SETTINGS = 4
STEP_PREVIEW = 5
STEP_CONFIRM = 6


def invented_account_number() -> str:
    """A 26-digit account number, grouped as mBank prints it, made up per call."""
    tail = f"{uuid.uuid4().int % 10**10:010d}"
    digits = f"99114020040000{tail[:2]}{tail}"
    return " ".join([digits[:2], *(digits[i : i + 4] for i in range(2, 26, 4))])


def mbank_statement(
    filename: str,
    *,
    number: str,
    rows: list[str],
    currency: str = "PLN",
) -> FilePayload:
    """An mBank CSV export named *filename*: the header block, then *rows*."""
    lines = [
        "#Numer rachunku",
        number,
        "#Rodzaj rachunku",
        "EKONTO",
        "#Waluta",
        currency,
        "#Klient",
        "Testowy Klient E2E",
        "#Za okres:",
        "2017-05-01;2017-05-31",
        (
            "#Data operacji;#Data księgowania;#Opis operacji;#Tytuł;"
            "#Nadawca/Odbiorca;#Numer rachunku;#Kwota"
        ),
        *rows,
    ]
    return {
        "name": filename,
        "mimeType": "text/csv",
        "buffer": ("\n".join(lines) + "\n").encode("utf-8"),
    }


def account_option(name: str, currency: str = "PLN") -> str:
    return f"{name} ({currency})"


def step(page: Page, number: int) -> None:
    """Walk to step *number* by its node on the progress line, once it is reachable."""
    page.keyboard.press("Escape")
    node = page.locator(f'[data-step="{number}"]')
    expect(node).to_have_class(re.compile(r"cursor-pointer"), timeout=5000)
    node.click()
    expect(page.locator(f'[data-step-panel="{number}"]')).to_be_visible(timeout=5000)


def pick(page: Page, label: str, option: str) -> None:
    """Choose *option* in the select labelled *label*, scrolling a long list."""
    page.keyboard.press("Escape")
    page.locator(".q-select").filter(has_text=label).click()
    pick_open_menu_option(page, option)


def upload(page: Page, *files: FilePayload) -> None:
    page.locator('input[type="file"]').set_input_files(list(files))


def wait_for_file(page: Page, filename: str) -> None:
    """The header eyebrow names the file the wizard is now about."""
    expect(page.locator("[data-page-eyebrow]")).to_contain_text(filename, timeout=10000)


def queue_row(page: Page, filename: str) -> Locator:
    return page.locator(f'[data-queue-row="{filename}"]')
