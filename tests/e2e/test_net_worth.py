# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the Net Worth page (artboard 3b).

Covers: KAL-NWT-001

``NetWorthPage`` holds every selector. The investments on this page are
tested in ``test_investments.py`` (KAL-INV-003).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

#: The assets of these tests. The suite shares one family, so only they are removed.
PREFIX = "NW e2e "


def _remove_our_assets() -> None:
    """Delete the physical assets these tests add, through the service layer."""
    from sqlalchemy import delete

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.asset import Asset
    from kaleta.services.asset_service import AssetService
    from tests.e2e.seed_helpers import _run_async_worker

    async def _clear() -> None:
        async with AsyncSessionFactory() as session:
            ours = [a.id for a in await AssetService(session).list() if a.name.startswith(PREFIX)]
            if ours:
                await session.execute(delete(Asset).where(Asset.id.in_(ours)))
                await session.commit()

    _run_async_worker(_clear)


@pytest.fixture(autouse=True)
def none_of_our_assets(base_url: str) -> Iterator[None]:
    _remove_our_assets()
    yield
    _remove_our_assets()


class NetWorthPage:
    """The Net Worth page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/net-worth")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add asset")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def asset_row(self, name: str) -> Locator:
        return self.page.locator(".k-asset-row").filter(has_text=name)

    def fill_asset(self, name: str, kind: str, value: str, note: str | None = None) -> None:
        self.dialog.get_by_label("Name", exact=True).fill(name)
        self.dialog.get_by_label("Type", exact=True).click()
        self.page.get_by_role("option", name=kind, exact=True).click()
        self.dialog.get_by_label("Current value", exact=False).fill(value)
        if note is not None:
            self.dialog.get_by_label("Note (optional)", exact=True).fill(note)

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def add_asset(self, name: str, kind: str, value: str, note: str | None = None) -> None:
        self.add_button.click()
        self.fill_asset(name, kind, value, note)
        self.save()
        expect(self.asset_row(name)).to_be_visible(timeout=10000)

    def edit_asset(self, name: str) -> None:
        self.asset_row(name).get_by_role("button", name="Edit").click()
        expect(self.dialog.get_by_label("Name", exact=True)).to_have_value(name)

    def delete_asset(self, name: str) -> None:
        self.asset_row(name).get_by_role("button", name="Delete").click()
        self.dialog.get_by_role("button", name="Delete").click()


def test_a_physical_asset_is_added_edited_and_deleted(page: Page, base_url: str) -> None:
    """Covers: KAL-NWT-001

    A flat worth 350000.00 is added, its value changed to 360000.00 and its
    name changed, and then it is deleted.
    """
    sheet = NetWorthPage(page, base_url)
    flat = f"{PREFIX}Mieszkanie"
    sheet.add_asset(flat, "Real Estate", "350000", note="Kupione w 2019")
    row = sheet.asset_row(flat)
    expect(row).to_contain_text("Real Estate")
    expect(row).to_contain_text("350 000.00")

    sheet.edit_asset(flat)
    sheet.dialog.get_by_label("Name", exact=True).fill(f"{flat} na Woli")
    sheet.dialog.get_by_label("Current value", exact=False).fill("360000")
    sheet.save()
    renamed = sheet.asset_row(f"{flat} na Woli")
    expect(renamed).to_contain_text("360 000.00", timeout=10000)

    sheet.delete_asset(f"{flat} na Woli")
    expect(renamed).to_have_count(0, timeout=10000)
