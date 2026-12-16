# SPDX-License-Identifier: AGPL-3.0-or-later
"""Merging duplicate transactions must carry a duplicate's links to the keeper.

A duplicate may be the row that carries a fund-item link
(``irregular_item_id``), a planned-occurrence link
(``planned_transaction_id``) or a gift link (``gift_id``) the keeper lacks.
Deleting the duplicate must not drop that link.

Covers: KAL-DUP-001, KAL-DUP-002, KAL-DUP-003
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import AccountType
from kaleta.models.gift import GiftCell, GiftOccasion, GiftPerson
from kaleta.models.holding import Holding, HoldingPurchase, InstrumentKind
from kaleta.models.irregular_item import IrregularItem
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.reserve_fund import ReserveFund, ReserveFundKind
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.account import AccountCreate
from kaleta.services import AccountService, DedupeService

DATE = datetime.date(2026, 4, 10)


async def _account(session: AsyncSession) -> int:
    created = await AccountService(session).create(
        AccountCreate(name="Checking", type=AccountType.CHECKING, balance=Decimal("0.00"))
    )
    return created.id


async def _fund(session: AsyncSession) -> int:
    fund = ReserveFund(
        name="Wydatki nieregularne",
        kind=ReserveFundKind.IRREGULAR,
        target_amount=Decimal("0.00"),
    )
    session.add(fund)
    await session.commit()
    await session.refresh(fund)
    return fund.id


async def _irregular_item(session: AsyncSession, fund_id: int, name: str) -> int:
    item = IrregularItem(fund_id=fund_id, name=name, yearly_amount=Decimal("1200.00"))
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return item.id


async def _gift(session: AsyncSession) -> int:
    person, occasion = GiftPerson(name="Anna"), GiftOccasion(name="Urodziny")
    session.add_all([person, occasion])
    await session.flush()
    gift = GiftCell(
        year=2026, person_id=person.id, occasion_id=occasion.id, amount=Decimal("150.00")
    )
    session.add(gift)
    await session.commit()
    await session.refresh(gift)
    return gift.id


async def _planned(session: AsyncSession, account_id: int) -> int:
    plan = PlannedTransaction(
        name="Ubezpieczenie",
        amount=Decimal("-50.00"),
        type=TransactionType.EXPENSE,
        account_id=account_id,
        frequency=RecurrenceFrequency.YEARLY,
        start_date=DATE,
    )
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    return plan.id


async def _tx(
    session: AsyncSession,
    *,
    account_id: int,
    irregular_item_id: int | None = None,
    planned_transaction_id: int | None = None,
    gift_id: int | None = None,
    date: datetime.date = DATE,
    planned_occurrence_date: datetime.date | None = None,
) -> Transaction:
    tx = Transaction(
        account_id=account_id,
        type=TransactionType.EXPENSE,
        amount=Decimal("-50.00"),
        date=date,
        planned_occurrence_date=planned_occurrence_date,
        description="UBEZPIECZENIE",
        irregular_item_id=irregular_item_id,
        planned_transaction_id=planned_transaction_id,
        gift_id=gift_id,
    )
    session.add(tx)
    await session.commit()
    await session.refresh(tx)
    return tx


class TestMergeKeepsLinks:
    """Covers: KAL-DUP-001"""

    async def test_keeper_inherits_fund_and_plan_links_from_duplicate(self, session: AsyncSession):
        acc = await _account(session)
        fund_id = await _fund(session)
        item_id = await _irregular_item(session, fund_id, "Ubezpieczenie OC")
        plan_id = await _planned(session, acc)
        # Keeper has no links; the duplicate carries both.
        keeper = await _tx(session, account_id=acc)
        dupe = await _tx(
            session,
            account_id=acc,
            irregular_item_id=item_id,
            planned_transaction_id=plan_id,
        )
        keeper_id, dupe_id = keeper.id, dupe.id

        deleted = await DedupeService(session).merge_transactions(
            keeper_id=keeper_id, other_ids=[dupe_id]
        )

        assert deleted == 1
        session.expire_all()
        remaining = (await session.execute(select(Transaction.id))).scalars().all()
        assert keeper_id in remaining
        assert dupe_id not in remaining
        refreshed = await session.get(Transaction, keeper_id)
        assert refreshed is not None
        assert refreshed.irregular_item_id == item_id
        assert refreshed.planned_transaction_id == plan_id

    async def test_keeper_inherits_the_occurrence_a_late_duplicate_settled(
        self, session: AsyncSession
    ):
        """A payment a day late settles DATE; merging it away must not reopen DATE."""
        acc = await _account(session)
        plan_id = await _planned(session, acc)
        late = DATE + datetime.timedelta(days=1)
        keeper = await _tx(session, account_id=acc, date=late)
        dupe = await _tx(
            session,
            account_id=acc,
            date=late,
            planned_transaction_id=plan_id,
            planned_occurrence_date=DATE,
        )
        keeper_id = keeper.id

        await DedupeService(session).merge_transactions(keeper_id=keeper_id, other_ids=[dupe.id])

        session.expire_all()
        refreshed = await session.get(Transaction, keeper_id)
        assert refreshed is not None
        assert refreshed.planned_transaction_id == plan_id
        assert refreshed.planned_occurrence_date == DATE


class TestMergeDoesNotOverwriteKeeperLink:
    """Covers: KAL-DUP-002"""

    async def test_keeper_keeps_its_own_fund_link(self, session: AsyncSession):
        acc = await _account(session)
        fund_id = await _fund(session)
        keeper_item_id = await _irregular_item(session, fund_id, "Keeper item")
        dupe_item_id = await _irregular_item(session, fund_id, "Dupe item")
        keeper = await _tx(session, account_id=acc, irregular_item_id=keeper_item_id)
        dupe = await _tx(session, account_id=acc, irregular_item_id=dupe_item_id)
        keeper_id, dupe_id = keeper.id, dupe.id

        deleted = await DedupeService(session).merge_transactions(
            keeper_id=keeper_id, other_ids=[dupe_id]
        )

        assert deleted == 1
        session.expire_all()
        refreshed = await session.get(Transaction, keeper_id)
        assert refreshed is not None
        assert refreshed.irregular_item_id == keeper_item_id
        remaining = (await session.execute(select(Transaction.id))).scalars().all()
        assert dupe_id not in remaining


class TestMergeTieBreakLowestId:
    """Covers: KAL-DUP-001

    When several duplicates carry conflicting links and the keeper has none,
    the lowest-id duplicate wins (duplicates are iterated in ascending id).
    """

    async def test_lowest_id_duplicate_wins_on_conflict(self, session: AsyncSession):
        acc = await _account(session)
        fund_id = await _fund(session)
        first_item_id = await _irregular_item(session, fund_id, "First dupe item")
        second_item_id = await _irregular_item(session, fund_id, "Second dupe item")
        # Keeper has no link; two duplicates each carry a different fund item.
        keeper = await _tx(session, account_id=acc)
        first_dupe = await _tx(session, account_id=acc, irregular_item_id=first_item_id)
        second_dupe = await _tx(session, account_id=acc, irregular_item_id=second_item_id)
        keeper_id = keeper.id
        first_dupe_id, second_dupe_id = first_dupe.id, second_dupe.id
        assert first_dupe_id < second_dupe_id  # created first, so lower id

        deleted = await DedupeService(session).merge_transactions(
            keeper_id=keeper_id, other_ids=[second_dupe_id, first_dupe_id]
        )

        assert deleted == 2
        session.expire_all()
        refreshed = await session.get(Transaction, keeper_id)
        assert refreshed is not None
        # Lowest-id duplicate's link wins, regardless of other_ids ordering.
        assert refreshed.irregular_item_id == first_item_id
        remaining = (await session.execute(select(Transaction.id))).scalars().all()
        assert first_dupe_id not in remaining
        assert second_dupe_id not in remaining


class TestMergeKeepsGiftLink:
    """Covers: KAL-DUP-003"""

    async def test_keeper_inherits_gift_link_from_duplicate(self, session: AsyncSession):
        acc = await _account(session)
        gift_id = await _gift(session)
        # Keeper settles no gift; the duplicate carries the gift link.
        keeper = await _tx(session, account_id=acc)
        dupe = await _tx(session, account_id=acc, gift_id=gift_id)
        keeper_id, dupe_id = keeper.id, dupe.id
        assert keeper.gift_id is None

        deleted = await DedupeService(session).merge_transactions(
            keeper_id=keeper_id, other_ids=[dupe_id]
        )

        assert deleted == 1
        session.expire_all()
        remaining = (await session.execute(select(Transaction.id))).scalars().all()
        assert keeper_id in remaining
        assert dupe_id not in remaining
        refreshed = await session.get(Transaction, keeper_id)
        assert refreshed is not None
        assert refreshed.gift_id == gift_id


class TestMergeKeepsContributionLink:
    """A duplicate that paid for a holding purchase hands the link to the keeper."""

    async def _purchase(self, session: AsyncSession, transaction_id: int | None) -> int:
        holding = Holding(name="Fundusz akcji", kind=InstrumentKind.FUND, currency="PLN")
        session.add(holding)
        await session.flush()
        purchase = HoldingPurchase(
            holding_id=holding.id,
            purchased_on=DATE,
            units=Decimal("1"),
            unit_price=Decimal("50.00"),
            transaction_id=transaction_id,
        )
        session.add(purchase)
        await session.commit()
        return purchase.id

    async def test_keeper_inherits_contribution_link(self, session: AsyncSession):
        acc = await _account(session)
        keeper = await _tx(session, account_id=acc)
        dupe = await _tx(session, account_id=acc)
        keeper_id, dupe_id = keeper.id, dupe.id
        purchase_id = await self._purchase(session, dupe_id)

        await DedupeService(session).merge_transactions(keeper_id=keeper_id, other_ids=[dupe_id])

        session.expire_all()
        purchase = await session.get(HoldingPurchase, purchase_id)
        assert purchase is not None
        assert purchase.transaction_id == keeper_id

    async def test_keeper_own_contribution_link_wins(self, session: AsyncSession):
        acc = await _account(session)
        keeper = await _tx(session, account_id=acc)
        dupe = await _tx(session, account_id=acc)
        keeper_id, dupe_id = keeper.id, dupe.id
        keeper_purchase = await self._purchase(session, keeper_id)
        dupe_purchase = await self._purchase(session, dupe_id)

        await DedupeService(session).merge_transactions(keeper_id=keeper_id, other_ids=[dupe_id])

        session.expire_all()
        kept = await session.get(HoldingPurchase, keeper_purchase)
        orphaned = await session.get(HoldingPurchase, dupe_purchase)
        assert kept is not None
        assert kept.transaction_id == keeper_id
        assert orphaned is not None
        assert orphaned.transaction_id is None
