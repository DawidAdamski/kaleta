# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a ledger row holds, read back from a real DB."""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import AccountType
from kaleta.models.category import CategoryType
from kaleta.models.transaction import TransactionType
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.tag import TagCreate
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services import AccountService, CategoryService, TagService, TransactionService

pytestmark = pytest.mark.asyncio


async def test_a_rows_tags_are_listed_by_name(session: AsyncSession) -> None:
    """Covers: KAL-TXN-023, KAL-TAG-009"""
    account = await AccountService(session).create(
        AccountCreate(name="Example account", type=AccountType.CHECKING)
    )
    category = await CategoryService(session).create(
        CategoryCreate(name="Streaming", type=CategoryType.EXPENSE)
    )
    tags = [
        await TagService(session).create(TagCreate(name=name))
        for name in ("online", "Subscription", "Card")
    ]
    await TransactionService(session).create(
        TransactionCreate(
            account_id=account.id,
            category_id=category.id,
            amount=Decimal("35.00"),
            type=TransactionType.EXPENSE,
            date=datetime.date(2026, 3, 3),
            tag_ids=[tag.id for tag in tags],
        )
    )
    session.expire_all()

    [row] = TransactionService.build_table_rows(await TransactionService(session).list(), "none")

    assert [tag["name"] for tag in row["tags_data"]] == ["Card", "online", "Subscription"]
    # KAL-TAG-009: none of them has a colour of its own.
    assert {tag["color"] for tag in row["tags_data"]} == {"#42A5F5"}
