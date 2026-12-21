# SPDX-License-Identifier: AGPL-3.0-or-later
"""The month-by-month split of net worth into assets and liabilities, over a real ledger."""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.transaction import TransactionType
from kaleta.schemas.account import AccountCreate, AccountType
from kaleta.schemas.category import CategoryCreate, CategoryType
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services import (
    AccountService,
    CategoryService,
    NetWorthService,
    TransactionService,
)
from kaleta.services.net_worth_service import balance_sheet_split


def _last_ended_march() -> int:
    """The year of the last March that is over; 13 months of history always reach it."""
    today = datetime.date.today()
    return today.year if today.month > 3 else today.year - 1


async def _account(
    session: AsyncSession, name: str, account_type: AccountType, balance: Decimal
) -> int:
    account = await AccountService(session).create(
        AccountCreate(name=name, type=account_type, balance=balance, currency="PLN")
    )
    return account.id


@pytest.mark.asyncio
async def test_net_worth_history_counts_an_overpaid_card_as_an_asset(
    session: AsyncSession,
) -> None:
    """A card overpaid at the end of March owes nothing that month.

    Covers: KAL-DSH-015
    """
    year = _last_ended_march()
    await _account(session, "Checking", AccountType.CHECKING, Decimal("1000.00"))
    card_id = await _account(session, "Card", AccountType.CREDIT, Decimal("-300.00"))
    categories = CategoryService(session)
    refund = await categories.create(CategoryCreate(name="Refund", type=CategoryType.INCOME))
    shopping = await categories.create(CategoryCreate(name="Shopping", type=CategoryType.EXPENSE))
    # -300.00 + 325.00 leaves the card 25.00 over in March; April's 125.00
    # puts it back into debt.
    for category_id, amount, kind, date in (
        (refund.id, Decimal("325.00"), TransactionType.INCOME, datetime.date(year, 3, 10)),
        (shopping.id, Decimal("125.00"), TransactionType.EXPENSE, datetime.date(year, 4, 1)),
    ):
        await TransactionService(session).create(
            TransactionCreate(
                account_id=card_id,
                category_id=category_id,
                amount=amount,
                type=kind,
                date=date,
                description="",
            )
        )

    summary = await NetWorthService(session).get_summary(history_months=13)
    months = {(entry.year, entry.month): entry for entry in summary.history}

    march = months[(year, 3)]
    assert march.total_liabilities == Decimal("0.00")
    assert march.total_assets == Decimal("1025.00")
    assert march.net_worth == Decimal("1025.00")

    april = months[(year, 4)]
    assert april.total_liabilities == Decimal("100.00")
    assert april.total_assets == Decimal("1000.00")
    assert april.net_worth == Decimal("900.00")


@pytest.mark.asyncio
async def test_net_worth_history_agrees_with_the_summary_and_the_bar_when_overpaid(
    session: AsyncSession,
) -> None:
    """The chart's last point, today's totals and the bar split the sheet alike.

    Covers: KAL-DSH-015
    """
    await _account(session, "Checking", AccountType.CHECKING, Decimal("775.00"))
    await _account(session, "Overpaid card", AccountType.CREDIT, Decimal("25.00"))
    await _account(session, "Card", AccountType.CREDIT, Decimal("-200.00"))

    summary = await NetWorthService(session).get_summary(history_months=1)
    split = balance_sheet_split(summary)

    for totals in (summary, summary.history[-1]):
        assert totals.total_assets == Decimal("800.00")
        assert totals.total_liabilities == Decimal("200.00")
        assert totals.net_worth == Decimal("600.00")
    assert split is not None
    assert split.accounts == pytest.approx(80.0)
    assert split.liabilities == pytest.approx(20.0)
